"""Interactive AIAPGET + Health Programme MCQ Reel Generator (TV Quiz Studio Theme).

Rules enforced:
- Strictly excludes Match-the-Following, Assertion-Reason, Statement I/II,
  ordering/sequence, image-based, and missing-text questions.
- Every reel has 5 questions: 4 AIAPGET PYQs + 1 Health Programme question.
- Interactive Guruji + 3 Students TV Quiz Studio flow per question:
    1) Guruji reads the question (lip-synced, spotlight halo).
    2) 3.0-second user think timer (live countdown bar + 3-2-1 badge + tick SFX).
    3) A student buzzes in (desk buzzer glows amber) and answers — sometimes right, sometimes wrong!
    4) Guruji praises ("शाबाश! बिल्कुल सही...") or corrects ("नहीं, गलत जवाब! सही उत्तर है...")
       with expressive reactions, live scoreboard update, and emerald/red buzzer + option highlight.
    5) Final CTA screen showcases the Ayurveda App + explicitly asks to subscribe on YouTube
       and download the Ayurveda App from Play Store.
"""
from __future__ import annotations

import json
import math
import os
import random
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import animator
import audiomix

W, H = 1080, 1920
FPS = 30
THINK_SECONDS = 3.0

# ---------------------------------------------------------------------------
# Strict Question Filtering
# ---------------------------------------------------------------------------
_EXCLUDE_KEYWORDS = (
    "सूची", "सुमेलित", "मिलान", "अभिकथन", "कारण (r)", "कारण:",
    "कथन i", "कथन ii", "कथन 1", "कथन 2", "कथन-i", "कथन-ii",
    "सही क्रम", "व्यवस्थित कीजिए", "विचार कीजिए", "निम्नलिखित कथनों",
    "चित्र आधारित", "लुप्त थे", "केवल (a)", "(a) और (b)", "(a), (b)",
    "match the", "match list", "list-i", "list i", "list-1", "column i",
    "assertion", "reason (r)", "statement i", "statement ii",
    "arrange in", "chronological", "diagram", "figure", "image based",
)

_SOURCE_LABELS = {
    "aiapget_21.json": "AIAPGET",
    "aiapget_22.json": "AIAPGET",
    "aiapget_23.json": "AIAPGET",
    "aiapget_24.json": "AIAPGET",
    "aiapget_25.json": "AIAPGET",
    "aiapget_26.json": "AIAPGET",
    "ayush_gk.json": "AYUSH GK",
    "health_programme.json": "HEALTH PROGRAMME",
}

_WHO_LABELS = {
    "vaid": "गुरुजी",
    "chhatra": "छात्र 1",
    "chhatri": "छात्रा",
    "chhatra2": "छात्र 2",
}


def is_clean_mcq(q: dict) -> bool:
    """Return True only if q is a clean, self-contained 4-option single-choice MCQ."""
    if not isinstance(q, dict) or q.get("isHidden"):
        return False
    qtext = str(q.get("question") or "").strip()
    if not qtext or len(qtext) > 240:
        return False

    ans = str(q.get("correctAnswer") or "").strip().upper()
    if ans not in ("A", "B", "C", "D"):
        return False

    opts = q.get("options")
    if not isinstance(opts, dict):
        return False
    for k in ("A", "B", "C", "D"):
        ov = str(opts.get(k) or "").strip()
        if not ov or len(ov) > 110:
            return False

    blob = (qtext + " " + " ".join(str(opts.get(k, "")) for k in ("A", "B", "C", "D"))).lower()
    for kw in _EXCLUDE_KEYWORDS:
        if kw in blob:
            return False
    return True


def load_mcq_pools(mcq_dir: Path) -> tuple[list[dict], list[dict], list[dict]]:
    """Load and return (aiapget_pool, gk_pool, health_programme_pool) of clean MCQs."""
    aiapget_pool: list[dict] = []
    gk_pool: list[dict] = []
    health_pool: list[dict] = []

    for fname in ("aiapget_21.json", "aiapget_22.json", "aiapget_23.json",
                  "aiapget_24.json", "aiapget_25.json", "aiapget_26.json"):
        fp = mcq_dir / fname
        if fp.exists():
            data = json.loads(fp.read_text(encoding="utf-8"))
            src_lbl = _SOURCE_LABELS[fname]
            for q in data.get("questions", []):
                if is_clean_mcq(q):
                    item = dict(q)
                    item["_source"] = src_lbl
                    aiapget_pool.append(item)

    gk = mcq_dir / "ayush_gk.json"
    if gk.exists():
        data = json.loads(gk.read_text(encoding="utf-8"))
        src_lbl = _SOURCE_LABELS["ayush_gk.json"]
        for q in data.get("questions", []):
            if is_clean_mcq(q):
                item = dict(q)
                item["_source"] = src_lbl
                gk_pool.append(item)

    hp = mcq_dir / "health_programme.json"
    if hp.exists():
        data = json.loads(hp.read_text(encoding="utf-8"))
        src_lbl = _SOURCE_LABELS["health_programme.json"]
        for q in data.get("questions", []):
            if is_clean_mcq(q):
                item = dict(q)
                item["_source"] = src_lbl
                health_pool.append(item)

    return aiapget_pool, gk_pool, health_pool


def pick_five_questions(
    aiapget_pool: list[dict],
    gk_pool: list[dict],
    health_pool: list[dict],
    history: dict,
    seed: int | None = None,
) -> list[dict]:
    """Viral 3-Question format: 2 AIAPGET PYQs + 1 Bonus (AYUSH GK <-> Health Programme alt).

    Q1: Easy warm-up (answer revealed)
    Q2: Tricky AIAPGET PYQ (student wrong, answer revealed)
    Q3: Bonus Comment-Trap (answer HIDDEN in video -> viewer comments & follows!)
    """
    used = set(history.get("used_mcq_ids") or [])
    rng = random.Random(seed)

    avail_a = [q for q in aiapget_pool if q["id"] not in used]
    if len(avail_a) < 2:
        a_ids = {q["id"] for q in aiapget_pool}
        used -= a_ids
        avail_a = list(aiapget_pool)

    last_bonus = str(history.get("last_mcq_bonus") or "health").lower()
    use_gk = (last_bonus != "gk")
    bonus_pool = gk_pool if use_gk else health_pool
    avail_b = [q for q in bonus_pool if q["id"] not in used]
    if not avail_b:
        alt_pool = health_pool if use_gk else gk_pool
        avail_b = [q for q in alt_pool if q["id"] not in used] or list(bonus_pool)

    chosen_a = rng.sample(avail_a, min(2, len(avail_a)))
    chosen_b = rng.sample(avail_b, 1)
    history["_chosen_bonus_type"] = "gk" if use_gk else "health"
    return chosen_a[:2] + chosen_b


# ---------------------------------------------------------------------------
# Mixed-Script Font Resolver & Text Renderer (Zero Tofu Boxes)
# ---------------------------------------------------------------------------
_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}

_DEV_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
]
_DEV_REG_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Regular.ttf",
    "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
]
_LATIN_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
_LATIN_REG_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]
_SYMBOL_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansSymbols2-Regular.ttf",
]


def _pick_path(candidates: list[str]) -> str:
    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[-1]


def _get_font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    if kind == "dev_bold":
        path = _pick_path(_DEV_BOLD_CANDIDATES)
    elif kind == "dev_reg":
        path = _pick_path(_DEV_REG_CANDIDATES)
    elif kind == "lat_bold":
        path = _pick_path(_LATIN_BOLD_CANDIDATES)
    elif kind == "lat_reg":
        path = _pick_path(_LATIN_REG_CANDIDATES)
    else:
        path = _pick_path(_SYMBOL_CANDIDATES)
    try:
        font = ImageFont.truetype(path, size)
    except Exception:
        font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def _char_script(ch: str) -> str:
    cp = ord(ch)
    if (0x0900 <= cp <= 0x097F) or (0xA8E0 <= cp <= 0xA8FF) or (0x1CD0 <= cp <= 0x1CFF):
        return "dev"
    if ch in ("✓", "✔", "✕", "✖", "•", "→", "★"):
        return "sym"
    return "lat"


def _split_runs(text: str, bold: bool = True) -> list[tuple[str, str, str]]:
    if not text:
        return []
    runs: list[tuple[str, str]] = []
    cur = []
    cur_sc = _char_script(text[0])
    for ch in text:
        sc = "dev" if (ch == " " and cur_sc == "dev") else _char_script(ch)
        if sc == cur_sc:
            cur.append(ch)
        else:
            runs.append(("".join(cur), cur_sc))
            cur = [ch]
            cur_sc = sc
    if cur:
        runs.append(("".join(cur), cur_sc))

    out = []
    for seg, sc in runs:
        if sc == "dev":
            fk = "dev_bold" if bold else "dev_reg"
        elif sc == "sym":
            fk = "sym"
        else:
            fk = "lat_bold" if bold else "lat_reg"
        out.append((seg, fk, sc))
    return out


def _measure_mixed(text: str, size: int, bold: bool = True) -> int:
    total = 0
    for seg, fk, _ in _split_runs(text, bold=bold):
        f = _get_font(fk, size)
        try:
            total += int(math.ceil(f.getlength(seg)))
        except Exception:
            bb = f.getbbox(seg)
            total += (bb[2] - bb[0]) if bb else 0
    return total


def _wrap_mixed(text: str, max_w: int, size: int, bold: bool = True) -> list[str]:
    words = text.replace("\n", " \n ").split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        if w == "\n":
            if cur:
                lines.append(cur)
                cur = ""
            continue
        if not w:
            continue
        cand = f"{cur} {w}".strip() if cur else w
        if _measure_mixed(cand, size, bold=bold) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
                cur = w
            else:
                lines.append(w)
                cur = ""
    if cur:
        lines.append(cur)
    return lines or [""]


def _draw_mixed_line(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    size: int,
    fill: tuple[int, int, int] | tuple[int, int, int, int],
    bold: bool = True,
    center_w: int | None = None,
) -> None:
    x, y = xy
    if center_w is not None:
        tw = _measure_mixed(text, size, bold=bold)
        x = x + max(0, (center_w - tw) // 2)
    cur_x = x
    for seg, fk, sc in _split_runs(text, bold=bold):
        f = _get_font(fk, size)
        dy = 0 if sc == "dev" else int(size * 0.04)
        draw.text((cur_x, y + dy), seg, font=f, fill=fill)
        try:
            cur_x += int(math.ceil(f.getlength(seg)))
        except Exception:
            bb = f.getbbox(seg)
            cur_x += (bb[2] - bb[0]) if bb else 0


# ---------------------------------------------------------------------------
# TV Quiz Studio Themes (Dual Spotlights, Bokeh & Stage Arch)
# ---------------------------------------------------------------------------
_GURUKUL_BGS = [
    "gurukul.png",
    "gurukul_morning.png",
    "gurukul_garden.png",
    "gurukul_evening.png",
    "gurukul_sunset.png",
    "temple_hall.png",
    "gurukul_warm.png",
]

QUIZ_THEMES = [
    {   # 0: Gurukul Sandalwood & Saffron Gold
        "name": "Gurukul Sandalwood",
        "bg_file": "gurukul.png",
        "accent": (251, 191, 36),
        "gold": (250, 204, 21),
        "card_bg": (34, 20, 10, 218),
        "card_border": (245, 180, 65, 185),
        "opt_bg": (46, 28, 14, 222),
        "opt_border": (212, 160, 80, 150),
        "desk_bg": (30, 16, 8, 242),
    },
    {   # 1: Gurukul Morning & Warm Teak
        "name": "Gurukul Morning",
        "bg_file": "gurukul_morning.png",
        "accent": (253, 224, 71),
        "gold": (251, 191, 36),
        "card_bg": (32, 22, 12, 218),
        "card_border": (245, 180, 65, 185),
        "opt_bg": (44, 30, 16, 222),
        "opt_border": (212, 160, 80, 150),
        "desk_bg": (28, 18, 10, 242),
    },
    {   # 2: Gurukul Garden & Emerald Gold
        "name": "Gurukul Garden",
        "bg_file": "gurukul_garden.png",
        "accent": (110, 231, 183),
        "gold": (250, 204, 21),
        "card_bg": (18, 34, 24, 218),
        "card_border": (110, 231, 183, 170),
        "opt_bg": (24, 46, 32, 222),
        "opt_border": (134, 239, 172, 140),
        "desk_bg": (22, 18, 10, 242),
    },
    {   # 3: Temple Hall & Sacred Saffron
        "name": "Gurukul Temple Hall",
        "bg_file": "temple_hall.png",
        "accent": (251, 146, 60),
        "gold": (250, 204, 21),
        "card_bg": (38, 18, 14, 220),
        "card_border": (251, 146, 60, 180),
        "opt_bg": (50, 24, 18, 222),
        "opt_border": (217, 119, 6, 150),
        "desk_bg": (30, 14, 10, 242),
    },
]


def _make_arena_background(variant: int) -> Image.Image:
    th = QUIZ_THEMES[variant % len(QUIZ_THEMES)]
    bg_dir = Path(__file__).parent / "assets" / "backgrounds"
    bg_name = _GURUKUL_BGS[variant % len(_GURUKUL_BGS)]
    bg_path = bg_dir / bg_name
    if not bg_path.exists():
        bg_path = bg_dir / "gurukul.png"

    if bg_path.exists():
        raw = Image.open(bg_path).convert("RGBA")
        # Cover-crop to 1080x1920 cleanly
        scale = max(W / raw.width, H / raw.height)
        nw, nh = int(round(raw.width * scale)), int(round(raw.height * scale))
        resized = raw.resize((nw, nh), Image.Resampling.LANCZOS)
        left = max(0, (nw - W) // 2)
        top = max(0, (nh - H) // 2)
        img = resized.crop((left, top, left + W, top + H))
    else:
        img = Image.new("RGBA", (W, H), (34, 20, 10, 255))

    # Warm translucent Gurukul scrim so cards stay crisp while Gurukul scenery shows clearly
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    sd.rectangle([0, 0, W, 1350], fill=(18, 10, 4, 110))
    sd.rectangle([0, 1350, W, H], fill=(18, 10, 4, 55))
    img = Image.alpha_composite(img, scrim)
    return img


# ---------------------------------------------------------------------------
# Question & Options Base Card + Live Scoreboard
# ---------------------------------------------------------------------------
def _draw_question_base(
    bg: Image.Image,
    th: dict,
    q: dict,
    q_idx: int,
    total_q: int,
    score: int = 0,
    mode: str = "neutral",  # "neutral" | "student_guess" | "reveal"
    picked_key: str | None = None,
) -> Image.Image:
    """Render top header (with live scoreboard), question card, and 4 option pills."""
    frame = bg.copy()
    draw = ImageDraw.Draw(frame)

    # 1. Top Header Brand + Live Scoreboard + Progress Pills
    draw.rounded_rectangle([48, 48, W - 48, 138], radius=24, fill=(10, 14, 34, 220), outline=(*th["gold"], 120), width=2)
    _draw_mixed_line(draw, (74, 72), "AYUSH & HEALTH QUIZ", 26, th["gold"], bold=True)

    # Live scoreboard pill in center-right
    draw.rounded_rectangle([470, 66, 695, 120], radius=16, fill=(22, 34, 68, 240), outline=(*th["accent"], 160), width=2)
    _draw_mixed_line(draw, (470, 77), f"स्कोर: {score}/{total_q}", 26, (255, 255, 255), bold=True, center_w=225)

    pill_w, pill_gap = 40, 9
    start_px = W - 74 - (total_q * pill_w + (total_q - 1) * pill_gap)
    for i in range(total_q):
        px = start_px + i * (pill_w + pill_gap)
        p_fill = (16, 185, 129) if i < q_idx else (th["gold"] if i == q_idx else (55, 65, 95))
        draw.rounded_rectangle([px, 84, px + pill_w, 102], radius=9, fill=p_fill)

    # 2. Question Number + Source Tag
    src_label = q.get("_source", "AIAPGET PYQ")
    is_hp = "HEALTH" in src_label.upper()
    badge_bg = (234, 88, 12) if is_hp else th["accent"]
    badge_fg = (255, 255, 255) if is_hp else (10, 16, 36)
    draw.rounded_rectangle([48, 154, 300, 208], radius=16, fill=th["gold"])
    _draw_mixed_line(draw, (48, 164), f"प्रश्न {q_idx + 1} / {total_q}", 28, (15, 20, 38), bold=True, center_w=252)

    draw.rounded_rectangle([318, 154, W - 48, 208], radius=16, fill=badge_bg)
    _draw_mixed_line(draw, (318, 165), src_label, 26, badge_fg, bold=True, center_w=(W - 48 - 318))

    # 3. Question Card (y = 224..515)
    qtext = str(q["question"]).strip()
    q_size = 38 if len(qtext) <= 105 else (32 if len(qtext) <= 165 else 28)
    q_lines = _wrap_mixed(qtext, W - 160, q_size, bold=True)[:5]
    line_h = int(q_size * 1.34)
    q_top = 224
    q_bot = min(518, max(392, q_top + len(q_lines) * line_h + 54))

    draw.rounded_rectangle([48, q_top, W - 48, q_bot], radius=26, fill=th["card_bg"], outline=th["card_border"], width=3)
    ty = q_top + max(22, (q_bot - q_top - len(q_lines) * line_h) // 2)
    for ln in q_lines:
        _draw_mixed_line(draw, (82, ty), ln, q_size, (248, 250, 252), bold=True)
        ty += line_h

    # 4. Four Option Pills (A..D, fitting cleanly above y=1210)
    ans = str(q["correctAnswer"]).strip().upper()
    opts = q["options"]
    opt_top = q_bot + 18
    opt_gap = 15
    avail_h = 1205 - opt_top - 3 * opt_gap
    opt_h = max(118, min(156, avail_h // 4))

    for idx_o, key in enumerate(("A", "B", "C", "D")):
        oy1 = opt_top + idx_o * (opt_h + opt_gap)
        oy2 = oy1 + opt_h
        otext = str(opts[key]).strip()
        is_correct = (key == ans)
        is_picked = (key == picked_key)

        if mode == "reveal" and is_correct:
            fill_c = (16, 185, 129, 245)
            border_c = (167, 243, 208, 255)
            bw = 5
            badge_c = (255, 255, 255)
            badge_t = (6, 95, 70)
            txt_c = (255, 255, 255)
        elif mode == "reveal" and is_picked and not is_correct:
            fill_c = (185, 28, 28, 225)
            border_c = (252, 165, 165, 235)
            bw = 4
            badge_c = (254, 202, 202)
            badge_t = (127, 29, 29)
            txt_c = (255, 235, 235)
        elif mode == "student_guess" and is_picked:
            fill_c = (217, 119, 6, 235)
            border_c = (253, 224, 71, 255)
            bw = 4
            badge_c = (255, 255, 255)
            badge_t = (146, 64, 14)
            txt_c = (255, 255, 255)
        elif mode == "reveal":
            fill_c = (18, 24, 46, 190)
            border_c = (70, 82, 115, 90)
            bw = 2
            badge_c = (55, 65, 95)
            badge_t = (170, 180, 200)
            txt_c = (165, 175, 195)
        else:
            fill_c = th["opt_bg"]
            border_c = th["opt_border"]
            bw = 3
            badge_c = th["accent"]
            badge_t = (10, 16, 36)
            txt_c = (241, 245, 249)

        draw.rounded_rectangle([48, oy1, W - 48, oy2], radius=22, fill=fill_c, outline=border_c, width=bw)

        cx, cy = 104, (oy1 + oy2) // 2
        r = 30
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=badge_c)
        _draw_mixed_line(draw, (cx - r, cy - 18), key, 30, badge_t, bold=True, center_w=2 * r)

        o_size = 31 if len(otext) <= 44 else (26 if len(otext) <= 75 else 23)
        o_max_w = W - 48 - 160 - 70
        o_lines = _wrap_mixed(otext, o_max_w, o_size, bold=True)[:3]
        olh = int(o_size * 1.28)
        oty = oy1 + max(14, (opt_h - len(o_lines) * olh) // 2)
        for ln in o_lines:
            _draw_mixed_line(draw, (156, oty), ln, o_size, txt_c, bold=True)
            oty += olh

        if mode == "reveal" and is_correct:
            _draw_mixed_line(draw, (W - 115, (oy1 + oy2) // 2 - 24), "✓", 42, (255, 255, 255), bold=True)
        elif mode == "reveal" and is_picked and not is_correct:
            _draw_mixed_line(draw, (W - 115, (oy1 + oy2) // 2 - 22), "✕", 38, (255, 220, 220), bold=True)

    return frame


def _draw_status_bar(
    img: Image.Image,
    th: dict,
    rem_sec: float | None = None,
    status_text: str | None = None,
    status_kind: str = "info",  # "info" | "guess" | "correct" | "wrong"
) -> None:
    draw = ImageDraw.Draw(img)
    y1, y2 = 1225, 1340

    if rem_sec is not None:
        frac = max(0.0, min(1.0, rem_sec / THINK_SECONDS))
        sec_num = max(1, int(math.ceil(rem_sec)))
        bar_col = (34, 211, 238) if frac > 0.66 else ((250, 204, 21) if frac > 0.33 else (248, 113, 113))
        draw.rounded_rectangle([48, y1, W - 48, y2], radius=22, fill=(15, 23, 48, 235), outline=(*bar_col, 220), width=3)
        _draw_mixed_line(draw, (82, y1 + 20), "जवाब सोचिए... (3 सेकंड)", 30, (248, 250, 252), bold=True)
        trk_x1, trk_y1, trk_x2, trk_y2 = 82, y1 + 72, W - 185, y1 + 96
        draw.rounded_rectangle([trk_x1, trk_y1, trk_x2, trk_y2], radius=12, fill=(40, 52, 82))
        fx2 = trk_x1 + int((trk_x2 - trk_x1) * frac)
        if fx2 > trk_x1 + 10:
            draw.rounded_rectangle([trk_x1, trk_y1, fx2, trk_y2], radius=12, fill=bar_col)
        cx, cy, cr = W - 114, (y1 + y2) // 2, 44
        draw.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=bar_col)
        _draw_mixed_line(draw, (cx - cr, cy - 26), str(sec_num), 46, (10, 16, 36), bold=True, center_w=2 * cr)
        return

    if status_kind == "correct":
        bg_c, bd_c, fg_c = (6, 95, 70, 240), (52, 211, 153, 255), (255, 255, 255)
    elif status_kind == "wrong":
        bg_c, bd_c, fg_c = (127, 29, 29, 235), (248, 113, 113, 255), (255, 240, 240)
    elif status_kind == "guess":
        bg_c, bd_c, fg_c = (146, 64, 14, 235), (251, 191, 36, 255), (255, 250, 235)
    else:
        bg_c, bd_c, fg_c = (15, 23, 48, 225), (*th["accent"], 140), th["accent"]

    draw.rounded_rectangle([48, y1, W - 48, y2], radius=22, fill=bg_c, outline=bd_c, width=3)
    _draw_mixed_line(draw, (48, y1 + 36), status_text or "प्रश्न ध्यान से पढ़ें...", 31, fg_c, bold=True, center_w=W - 96)


# ---------------------------------------------------------------------------
# Interactive Guruji + 3 Students Studio Stage (y = 1355..1860)
# ---------------------------------------------------------------------------
_RIGS: dict[str, animator.Rig] | None = None


def _get_rigs() -> dict[str, animator.Rig]:
    global _RIGS
    if _RIGS is None:
        _RIGS = {
            "vaid": animator.Rig("vaid", 0.48),
            "chhatra": animator.Rig("chhatra", 0.46),
            "chhatri": animator.Rig("chhatri", 0.46),
            "chhatra2": animator.Rig("chhatra2", 0.46),
        }
    return _RIGS


_STAGE_POS = {
    "vaid": (195, 1830),
    "chhatra": (510, 1838),
    "chhatri": (715, 1838),
    "chhatra2": (915, 1838),
}


def _draw_stage(
    img: Image.Image,
    th: dict,
    active_who: str,
    mouth_open: int,
    t: float,
    stage_mode: str = "info",  # "info" | "think" | "guess" | "correct" | "wrong"
    react_who: str | None = None,
) -> None:
    rigs = _get_rigs()
    draw = ImageDraw.Draw(img)

    # Stage backdrop + spotlight halo under active speaker
    draw.rounded_rectangle([48, 1360, W - 48, 1855], radius=28, fill=(24, 14, 6, 95), outline=(*th["gold"], 140), width=2)
    if active_who in _STAGE_POS:
        sx, sy = _STAGE_POS[active_who]
        halo_col = (16, 185, 129, 55) if stage_mode == "correct" else (
            (248, 113, 113, 55) if stage_mode == "wrong" else (*th["gold"], 45)
        )
        draw.ellipse([sx - 115, sy - 410, sx + 115, sy - 60], fill=halo_col)

    blink = (int(t * 2.1) % 7 == 0) and ((t * 2.1) % 1.0 < 0.14)
    for who, (ax, ay) in _STAGE_POS.items():
        rig = rigs[who]
        is_speaker = (who == active_who)
        is_reactor = (who == react_who)
        bob = math.sin(t * 7.5) * 3.0 if (is_speaker and mouth_open > 0) else math.sin(t * 2.0 + ax) * 1.5

        brows = "neutral"
        eyes = "open"
        if stage_mode == "wrong" and is_reactor:
            brows = "furrow"
            eyes = "wow"
        elif stage_mode == "correct" and is_reactor:
            brows = "raised"
        elif is_speaker:
            brows = "raised"
        elif stage_mode == "think" and who != "vaid":
            brows = "furrow"

        if is_speaker and who != "vaid":
            l_arm = (-30, -54, "point")
        elif stage_mode == "correct" and is_reactor:
            l_arm = (-28, -48, "point")
        elif is_speaker:
            l_arm = (-18, -30, "point")
        else:
            l_arm = (8, 14, "open")

        r_arm = (18, -24, "open") if (who == "vaid" and is_speaker) else (8, 14, "open")
        pose = {
            "mouth": mouth_open if is_speaker else 0,
            "blink": blink and not is_speaker and eyes != "wow",
            "brows": brows,
            "eyes": eyes,
            "head_dy": bob,
            "tilt": math.sin(t * 6.0) * 2.5 if (is_speaker and mouth_open > 0) else 0.0,
            "arms": {"l": l_arm, "r": r_arm},
        }
        rig.draw(img, ax, ay, pose)

    # Quiz Podium Bar + Interactive Desk Buzzer Lights
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([54, 1776, W - 54, 1852], radius=18, fill=th["desk_bg"], outline=(*th["gold"], 160), width=2)
    for who, (ax, _) in _STAGE_POS.items():
        lbl = _WHO_LABELS[who]
        is_spk = (who == active_who)
        is_rct = (who == react_who)

        # Desk buzzer light dot above label
        if stage_mode == "guess" and is_spk:
            bz_col = (251, 191, 36)
        elif stage_mode == "correct" and (is_spk or is_rct):
            bz_col = (16, 185, 129)
        elif stage_mode == "wrong" and is_rct:
            bz_col = (239, 68, 68)
        elif is_spk:
            bz_col = th["accent"]
        else:
            bz_col = (60, 72, 105)

        draw.rounded_rectangle([ax - 55, 1784, ax + 55, 1794], radius=5, fill=bz_col)
        col = th["gold"] if is_spk else (195, 210, 235)
        _draw_mixed_line(draw, (ax - 70, 1805), lbl, 24, col, bold=True, center_w=140)

    _draw_mixed_line(draw, (48, 1868), "AyurVerse - आयुर्वेद का मल्टीवर्स  |  Interactive Quiz", 24, (190, 205, 235), bold=True, center_w=W - 96)


def _make_cta_frame(bg: Image.Image, th: dict) -> Image.Image:
    frame = bg.copy()
    draw = ImageDraw.Draw(frame)
    draw.rounded_rectangle([64, 240, W - 64, 1640], radius=36, fill=th["card_bg"], outline=(*th["gold"], 210), width=4)
    _draw_mixed_line(draw, (64, 305), "Q3 का जवाब कमेंट में लिखें!", 46, th["gold"], bold=True, center_w=W - 128)
    _draw_mixed_line(draw, (64, 390), "सही उत्तर पिन कमेंट में मिलेगा!", 36, (248, 250, 252), bold=True, center_w=W - 128)
    _draw_mixed_line(draw, (64, 448), "Daily PYQ के लिए Follow करें!", 38, th["accent"], bold=True, center_w=W - 128)

    # Showcase Ayurveda App screenshots if available
    app_dir = Path(__file__).parent / "assets" / "app"
    pics = sorted(app_dir.glob("*.png"))[:2] if app_dir.exists() else []
    if pics:
        px_slots = [190, 560] if len(pics) >= 2 else [375]
        for idx_p, p_path in enumerate(pics):
            try:
                im = Image.open(p_path).convert("RGBA")
                im.thumbnail((330, 560), Image.Resampling.LANCZOS)
                px = px_slots[idx_p]
                py = 535
                draw.rounded_rectangle(
                    [px - 8, py - 8, px + im.width + 8, py + im.height + 8],
                    radius=22, fill=(10, 14, 34, 240), outline=(*th["accent"], 180), width=3,
                )
                frame.paste(im, (px, py), im)
            except Exception:
                pass

    draw.rounded_rectangle([120, 1145, W - 120, 1265], radius=24, fill=th["gold"])
    _draw_mixed_line(draw, (120, 1183), "Play Store से Ayurveda App डाउनलोड करें", 33, (10, 16, 36), bold=True, center_w=W - 240)

    draw.rounded_rectangle([120, 1295, W - 120, 1405], radius=24, fill=(220, 38, 38))
    _draw_mixed_line(draw, (120, 1329), "YouTube चैनल सब्सक्राइब करें", 34, (255, 255, 255), bold=True, center_w=W - 240)

    _draw_mixed_line(draw, (64, 1470), "रोज़ाना AYUSH GK + Health Quiz & Notes", 32, (203, 213, 225), bold=True, center_w=W - 128)
    _draw_mixed_line(draw, (64, 1530), "Save & Share with BAMS Friends!", 30, th["accent"], bold=True, center_w=W - 128)
    return frame


# ---------------------------------------------------------------------------
# TTS Text Cleanup + Interactive Audio & Video Assembly
# ---------------------------------------------------------------------------
def _tts_friendly(text: str) -> str:
    t = re.sub(r"…+|\.{3,}", " खाली स्थान ", str(text))
    t = re.sub(r"[‘’'\"`()\[\]{}]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


@dataclass
class _QTimeline:
    q_idx: int
    read_start: float
    think_start: float
    student_start: float
    reveal_start: float
    end: float
    student_who: str
    student_pick: str
    is_right: bool
    student_bubble: str
    guru_bubble: str
    score_before: int
    score_after: int


def render_mcq_reel(
    questions: list[dict],
    out_video: Path,
    work_dir: Path,
    variant: int,
    speak_fn,
    write_wav_fn,
    sr: int = 24000,
    crf: int = 20,
    student_plan: list[tuple[str, str, bool]] | None = None,
) -> tuple[float, str]:
    """Build interactive audio + render 1080x1920 Quiz Studio MP4 with Guruji & 3 Students."""
    work_dir.mkdir(parents=True, exist_ok=True)
    th = QUIZ_THEMES[variant % len(QUIZ_THEMES)]
    bg = _make_arena_background(variant)
    rng = random.Random(variant + 101)

    students = ["chhatra", "chhatri", "chhatra2"]
    right_flags = [True, False, False]  # Q1 right, Q2 wrong, Q3 unanswered comment-trap

    chunks: list[np.ndarray] = []
    sfx_events: list[tuple[float, str, float]] = [(0.05, "whoosh", 0.45)]
    q_timelines: list[_QTimeline] = []

    lead = np.zeros(int(sr * 0.25), dtype=np.float32)
    chunks.append(lead)
    cur_t = len(lead) / sr
    day_num = int(variant) + 1
    intro_hook = rng.choice([
        f"AIAPGET चैलेंज डे {day_num}! तीन में से दो भी सही कर दिए तो तैयारी पक्की है। आख़िरी सवाल का जवाब आपको देना है!",
        f"डे {day_num} लाइव क्विज़! क्या आप आज के तीनों सवाल क्रैक कर पाएंगे? तीसरे सवाल का जवाब कमेंट में लिखना है!",
        f"रुकिए! डे {day_num} का सबसे बड़ा टेस्ट। पहले दो के जवाब यहाँ मिलेंगे, और तीसरा सवाल आपके लिए चैलेंज है!",
    ])
    intro_wav = speak_fn(intro_hook, "vaid", work_dir / "mcq_intro.mp3", 14, "hook")
    sfx_events.append((cur_t + 0.02, "rise", 0.45))
    chunks.append(intro_wav)
    cur_t += len(intro_wav) / sr
    gap_after_intro = np.zeros(int(sr * 0.20), dtype=np.float32)
    chunks.append(gap_after_intro)
    cur_t += len(gap_after_intro) / sr
    running_score = 0

    for idx, q in enumerate(questions):
        q_num = idx + 1
        ans_key = str(q["correctAnswer"]).strip().upper()
        ans_text = _tts_friendly(q["options"][ans_key])

        if student_plan is not None and idx < len(student_plan):
            stu_who, stu_pick, is_right = student_plan[idx]
        else:
            stu_who = students[idx % len(students)]
            is_right = right_flags[idx]
            stu_pick = ans_key if is_right else rng.choice([k for k in ("A", "B", "C", "D") if k != ans_key])

        score_before = running_score
        if is_right:
            running_score += 1
            stu_speech = rng.choice([
                f"गुरुजी, मुझे पक्का यक़ीन है विकल्प {stu_pick} सही है!",
                f"बज़र दब गया सर! इसका जवाब विकल्प {stu_pick} होगा!",
                f"सर, बिना शक विकल्प {stu_pick} सही उत्तर है!",
            ])
            guru_speech = rng.choice([
                f"शाबाश! बिल्कुल सही, विकल्प {ans_key}, {ans_text}.",
                f"बहुत बढ़िया! सही उत्तर है विकल्प {ans_key}, {ans_text}.",
            ])
            stu_bubble = f"{_WHO_LABELS[stu_who]}: विकल्प {stu_pick}!"
            guru_bubble = f"गुरुजी: शाबाश! सही उत्तर विकल्प {ans_key}"
        else:
            stu_speech = rng.choice([
                f"गुरुजी, शायद इसका उत्तर विकल्प {stu_pick} है।",
                f"सर, मुझे लगता है विकल्प {stu_pick} सही है।",
            ])
            guru_speech = rng.choice([
                f"नहीं, गलत जवाब! सही उत्तर है विकल्प {ans_key}, {ans_text}.",
                f"ध्यान दें, {stu_pick} गलत है। सही उत्तर है विकल्प {ans_key}, {ans_text}.",
            ])
            stu_bubble = f"{_WHO_LABELS[stu_who]}: शायद विकल्प {stu_pick}?"
            guru_bubble = f"गुरुजी: गलत! सही उत्तर विकल्प {ans_key}"

        is_bonus_trap = (idx == len(questions) - 1)
        if is_bonus_trap:
            stu_speech = "गुरुजी, ये तो बहुत पेचीदा सवाल है! आप इसका जवाब न बताएँ, दर्शक बताएँगे।"
            guru_speech = "बिल्कुल! इस तीसरे सवाल का सही जवाब सिर्फ़ कमेंट में लिखें। सही उत्तर पिन कमेंट में मिलेगा। रोज़ाना प्रैक्टिस के लिए अभी फॉलो करें!"
            stu_bubble = "चैलेंज सवाल! अपना जवाब गेस करें 👇"
            guru_bubble = "सही जवाब कमेंट में लिखें! (Pinned Comment)"

        q_speech = _tts_friendly(f"प्रश्न {q_num}. {q['question']}")
        q_wav = speak_fn(q_speech, "vaid", work_dir / f"mcq_q_{idx}.mp3", 14, "warm")
        s_wav = speak_fn(stu_speech, stu_who, work_dir / f"mcq_s_{idx}.mp3", 14, "curious")
        g_wav = speak_fn(guru_speech, "vaid", work_dir / f"mcq_g_{idx}.mp3", 14, "hook" if is_bonus_trap else ("bright" if is_right else "serious"))

        read_start = cur_t
        sfx_events.append((read_start + 0.02, "pop", 0.35))
        chunks.append(q_wav)
        cur_t += len(q_wav) / sr

        think_start = cur_t
        sfx_events.append((think_start + 0.02, "tick", 0.55))
        sfx_events.append((think_start + 1.00, "tick", 0.55))
        sfx_events.append((think_start + 2.00, "tick", 0.60))
        think_sil = np.zeros(int(sr * THINK_SECONDS), dtype=np.float32)
        chunks.append(think_sil)
        cur_t += len(think_sil) / sr

        student_start = cur_t
        sfx_events.append((student_start + 0.02, "pop", 0.45))
        chunks.append(s_wav)
        cur_t += len(s_wav) / sr
        chunks.append(np.zeros(int(sr * 0.18), dtype=np.float32))
        cur_t += 0.18

        reveal_start = cur_t
        if not is_right:
            sfx_events.append((reveal_start + 0.02, "thump", 0.50))
            sfx_events.append((reveal_start + 0.35, "chime", 0.55))
        else:
            sfx_events.append((reveal_start + 0.02, "chime", 0.60))
        chunks.append(g_wav)
        cur_t += len(g_wav) / sr

        gap = np.zeros(int(sr * 0.35), dtype=np.float32)
        chunks.append(gap)
        cur_t += len(gap) / sr

        q_timelines.append(_QTimeline(
            q_idx=idx,
            read_start=read_start,
            think_start=think_start,
            student_start=student_start,
            reveal_start=reveal_start,
            end=cur_t,
            student_who=stu_who,
            student_pick=stu_pick,
            is_right=is_right,
            student_bubble=stu_bubble,
            guru_bubble=guru_bubble,
            score_before=score_before,
            score_after=running_score,
        ))

    # CTA outro (explicitly mentions YouTube subscribe + Play Store Ayurveda App download!)
    cta_start = cur_t
    cta_wav = speak_fn(
        "अपना Q3 उत्तर और स्कोर कमेंट में ज़रूर लिखें! रोज़ाना AIAPGET प्रैक्टिस के लिए फॉलो करें, और पूरे नोट्स और क्विज़ के लिए आज ही डाउनलोड करें आयुर्वर्स, आयुर्वेद का मल्टीवर्स ऐप!",
        "vaid",
        work_dir / "mcq_cta.mp3",
        10,
        "warm",
    )
    sfx_events.append((cta_start + 0.05, "sparkle", 0.45))
    chunks.append(cta_wav)
    chunks.append(np.zeros(int(sr * 0.5), dtype=np.float32))

    voice = np.concatenate(chunks)
    peak = float(np.abs(voice).max()) or 1.0
    voice = voice / peak * 0.92
    duration = len(voice) / sr

    win = sr // FPS
    n_frames = int(math.ceil(duration * FPS))
    rms = np.array(
        [np.sqrt(np.mean(voice[i * win:(i + 1) * win] ** 2)) if i * win < len(voice) else 0.0 for i in range(n_frames)],
        dtype=np.float32,
    )
    speech = rms[rms > 0.02]
    ref = float(np.percentile(speech, 90)) if len(speech) else 1.0
    env = np.clip(rms / max(ref, 1e-4), 0, 1)

    bgm_name = audiomix.pick_bgm("gyan", seed=variant)
    mixed = audiomix.mix_reel(
        voice, sr, bgm=bgm_name, sfx_events=sfx_events,
        speech_env=env, env_fps=FPS, bgm_gain=0.10, seed=variant,
    )
    wav_path = work_dir / "mcq_mixed.wav"
    write_wav_fn(wav_path, mixed)

    # Pre-render card layers per question
    neutral_bases = [
        _draw_question_base(bg, th, q, i, len(questions), score=q_timelines[i].score_before, mode="neutral")
        for i, q in enumerate(questions)
    ]
    guess_bases = [
        _draw_question_base(bg, th, q, i, len(questions), score=q_timelines[i].score_before, mode="neutral" if i == len(questions) - 1 else "student_guess", picked_key="" if i == len(questions) - 1 else q_timelines[i].student_pick)
        for i, q in enumerate(questions)
    ]
    reveal_bases = [
        _draw_question_base(bg, th, q, i, len(questions), score=q_timelines[i].score_after,
                            mode="neutral" if i == len(questions) - 1 else "reveal",
                            picked_key="" if i == len(questions) - 1 else q_timelines[i].student_pick)
        for i, q in enumerate(questions)
    ]
    cta_bytes = _make_cta_frame(bg, th).convert("RGB").tobytes()

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
        "-i", str(wav_path),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", "-shortest", str(out_video),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        for f_idx in range(n_frames):
            t = f_idx / FPS
            if t >= cta_start:
                proc.stdin.write(cta_bytes)
                continue

            qt = q_timelines[-1]
            for s in q_timelines:
                if t < s.end:
                    qt = s
                    break

            loud = float(env[min(f_idx, len(env) - 1)])
            mouth_open = min(7, int(loud * 8)) if loud > 0.08 else 0

            if t < qt.think_start:
                frm = neutral_bases[qt.q_idx].copy()
                _draw_status_bar(frm, th, status_text="गुरुजी का प्रश्न ध्यान से सुनें...", status_kind="info")
                _draw_stage(frm, th, "vaid", mouth_open, t, stage_mode="info")
            elif t < qt.student_start:
                frm = neutral_bases[qt.q_idx].copy()
                rem = qt.student_start - t
                _draw_status_bar(frm, th, rem_sec=rem)
                _draw_stage(frm, th, "vaid", 0, t, stage_mode="think")
            elif t < qt.reveal_start:
                frm = guess_bases[qt.q_idx].copy()
                _draw_status_bar(frm, th, status_text=qt.student_bubble, status_kind="guess")
                _draw_stage(frm, th, qt.student_who, mouth_open, t, stage_mode="guess", react_who=qt.student_who)
            else:
                frm = reveal_bases[qt.q_idx].copy()
                if qt.is_right:
                    _draw_status_bar(frm, th, status_text=f"✓ {qt.guru_bubble}", status_kind="correct")
                    _draw_stage(frm, th, "vaid", mouth_open, t, stage_mode="correct", react_who=qt.student_who)
                else:
                    _draw_status_bar(frm, th, status_text=f"✕ {qt.guru_bubble}", status_kind="wrong")
                    _draw_stage(frm, th, "vaid", mouth_open, t, stage_mode="wrong", react_who=qt.student_who)

            proc.stdin.write(frm.convert("RGB").tobytes())
    finally:
        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed with exit code {rc}")

    hook = f"AIAPGET Challenge Day {day_num} (3 Qs): {questions[0]['question'][:60]}"
    return duration, hook
