"""Premium static visual layers: refined cards, glow, better captions, polished board."""
import glob
import math
import os
import random
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance, features

W, H = 1080, 1920
CAPTION_FONT = os.getenv("CAPTION_FONT", "").strip()

_font_cache: dict = {}


def _engine():
    return ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC


def find_font(kind: str = "deva") -> str:
    if kind == "deva":
        if CAPTION_FONT and Path(CAPTION_FONT).exists():
            return CAPTION_FONT
        try:
            res = subprocess.run(["fc-match", "-f", "%{file}", "Noto Sans Devanagari:bold"],
                                 capture_output=True, text=True, check=True)
            if "Devanagari" in res.stdout:
                return res.stdout.strip()
        except Exception:
            pass
        for pattern in ("/usr/share/fonts/**/NotoSansDevanagari-Bold.ttf",
                        "/usr/share/fonts/**/NotoSansDevanagari*.ttf",
                        "/usr/share/fonts/**/Lohit-Devanagari.ttf"):
            hits = glob.glob(pattern, recursive=True)
            if hits:
                return hits[0]
        raise RuntimeError("No Devanagari font found. Install fonts-noto-core or set CAPTION_FONT.")
    if kind == "latin_up":  # upright Latin for text mixed into Hindi
        for pattern in ("/usr/share/fonts/**/NotoSans-Bold.ttf", "/usr/share/fonts/**/DejaVuSans-Bold.ttf"):
            hits = glob.glob(pattern, recursive=True)
            if hits:
                return hits[0]
    for pattern in ("/usr/share/fonts/**/NotoSans-Italic.ttf",
                    "/usr/share/fonts/**/DejaVuSans-Oblique.ttf",
                    "/usr/share/fonts/**/DejaVuSans.ttf",
                    "/usr/share/fonts/**/*.ttf"):
        hits = glob.glob(pattern, recursive=True)
        if hits:
            return hits[0]
    return find_font("deva")


def font(size: int, kind: str = "deva") -> ImageFont.FreeTypeFont:
    key = (size, kind)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(find_font(kind), size, layout_engine=_engine())
    return _font_cache[key]


_DEVA_RUN = re.compile(r"([\u0900-\u097F\u200c\u200d]+(?: +[\u0900-\u097F\u200c\u200d]+)*)")


def _runs(text: str, fnt):
    """Split text so Devanagari and Latin/symbols each use a font that has the glyphs."""
    for i, seg in enumerate(_DEVA_RUN.split(text)):
        if seg:
            yield seg, font(int(fnt.size), "deva" if i % 2 else "latin_up")


def tlen(draw, text: str, fnt) -> float:
    return sum(draw.textlength(s, font=f) for s, f in _runs(text, fnt))


def dtext(draw, xy, text: str, font=None, **kw) -> None:
    x, y = xy
    base = y + font.getmetrics()[0]  # one shared baseline for both scripts
    for seg, f in _runs(text, font):
        draw.text((x, base), seg, font=f, anchor="ls", **kw)
        x += draw.textlength(seg, font=f)


def wrap(draw, text: str, fnt, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if tlen(draw, trial, fnt) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def fit_text(draw, text: str, max_w: int, max_lines: int, sizes, kind="deva"):
    for size in sizes:
        f = font(size, kind)
        lines = wrap(draw, text, f, max_w)
        if len(lines) <= max_lines:
            return f, lines, size
    f = font(sizes[-1], kind)
    lines = wrap(draw, text, f, max_w)[:max_lines]
    if lines:
        lines[-1] = lines[-1].rstrip(" ,।") + "…"
    return f, lines, sizes[-1]


# ---------------------------------------------------------------------------
# Captions & Hook
# ---------------------------------------------------------------------------
def make_caption(phrase: str, color=(255, 255, 255, 255)) -> Image.Image:
    layer = Image.new("RGBA", (W, 330), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f, lines, size = fit_text(d, phrase, 960, 2, (92, 84, 76, 68, 60))
    lh = int(size * 1.4)
    y = (330 - lh * len(lines)) // 2
    for line in lines:
        tw = tlen(d, line, f)
        # stronger multi-layer shadow for premium readability
        for dx, dy in ((0, 4), (0, 3), (2, 2), (-2, 2)):
            dtext(d, ((W - tw) / 2 + dx, y + dy), line, font=f, fill=(10, 5, 0, 180))
        dtext(d, ((W - tw) / 2, y), line, font=f, fill=color, stroke_width=5, stroke_fill=(20, 10, 5, 255))
        y += lh
    return layer


def make_hook_banner(text: str) -> Image.Image:
    layer = Image.new("RGBA", (W, 760), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    tag = "रुकिए! क्या आप जानते हैं?"
    tf = font(52)
    tw = tlen(d, tag, tf)
    # glowing red pill
    for expand, alpha in ((16, 40), (10, 70), (0, 255)):
        d.rounded_rectangle(
            [(W - tw) / 2 - 44 - expand, 20 - expand // 2, (W + tw) / 2 + 44 + expand, 118 + expand // 2],
            radius=50 + expand // 2,
            fill=(214, 40, 40, alpha) if expand else (214, 40, 40, 255),
            outline=(255, 255, 255, 255) if expand == 0 else None,
            width=6 if expand == 0 else 0,
        )
    dtext(d, ((W - tw) / 2, 28), tag, font=tf, fill=(255, 255, 255, 255))

    f, lines, size = fit_text(d, text, 920, 4, (104, 96, 88, 80, 72))
    lh = int(size * 1.38)
    box_h = lh * len(lines) + 70
    top = 150
    # outer glow
    for expand, alpha in ((14, 50), (8, 90)):
        d.rounded_rectangle(
            [40 - expand, top - expand, W - 40 + expand, top + box_h + expand],
            radius=44 + expand // 2,
            fill=(255, 180, 40, alpha),
        )
    d.rounded_rectangle([40, top, W - 40, top + box_h], radius=44,
                        fill=(30, 14, 6, 225), outline=(255, 196, 64, 255), width=8)
    y = top + 34
    for line in lines:
        tw = tlen(d, line, f)
        dtext(d, ((W - tw) / 2, y), line, font=f, fill=(255, 220, 70, 255),
               stroke_width=5, stroke_fill=(0, 0, 0, 255))
        y += lh
    return layer.crop((0, 0, W, min(760, top + box_h + 30)))


# ---------------------------------------------------------------------------
# Title, cards, board
# ---------------------------------------------------------------------------
def make_title(name_hi: str, botanical: str, family: str) -> Image.Image:
    layer = Image.new("RGBA", (W, 190), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # soft outer glow
    d.rounded_rectangle([34, 2, W - 34, 188], radius=44, fill=(255, 180, 60, 40))
    d.rounded_rectangle([40, 8, W - 40, 182], radius=40, fill=(60, 30, 12, 230),
                        outline=(255, 196, 64, 255), width=6)
    f, lines, size = fit_text(d, name_hi, 900, 1, (96, 84, 72, 60))
    tw = tlen(d, lines[0], f)
    dtext(d, ((W - tw) / 2, 12), lines[0], font=f, fill=(255, 226, 120, 255),
           stroke_width=3, stroke_fill=(30, 10, 0, 255))
    sub = botanical if not family else f"{botanical}  •  {family}"
    sf = font(32, "latin")
    for s in (32, 28, 24):
        sf = font(s, "latin")
        if tlen(d, sub, sf) <= 900:
            break
    tw = tlen(d, sub, sf)
    dtext(d, ((W - tw) / 2, 126), sub, font=sf, fill=(255, 240, 210, 255))
    return layer


CARD_W, CARD_H = 520, 250


def make_card(title: str, lines: list[str]) -> Image.Image:
    im = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # soft shadow / depth
    d.rounded_rectangle([4, 6, CARD_W - 1, CARD_H - 1], radius=26, fill=(0, 0, 0, 50))
    d.rounded_rectangle([0, 0, CARD_W - 5, CARD_H - 7], radius=26,
                        fill=(252, 240, 208, 255), outline=(150, 96, 48, 255), width=5)
    # inner highlight line
    d.rounded_rectangle([6, 6, CARD_W - 11, CARD_H - 13], radius=20,
                        outline=(255, 250, 230, 120), width=2)

    tf = font(34)
    tw = tlen(d, title, tf)
    # title pill with slight glow
    d.rounded_rectangle([(CARD_W - tw) / 2 - 26, 8, (CARD_W + tw) / 2 + 26, 64],
                        radius=24, fill=(224, 112, 24, 255))
    dtext(d, ((CARD_W - tw) / 2, 12), title, font=tf, fill=(255, 255, 255, 255))

    body_top, body_h = 74, CARD_H - 74 - 12
    for size in (36, 33, 30, 27, 24, 22):
        f = font(size)
        rows = []
        for ln in lines:
            for i, w_ in enumerate(wrap(d, ln, f, CARD_W - 84)):
                rows.append((i == 0, w_))
        lh = int(size * 1.42)
        if lh * len(rows) <= body_h:
            break
    rows = rows[: max(1, body_h // lh)]
    y = body_top + (body_h - lh * len(rows)) // 2
    for first, r in rows:
        if first:
            cy = y + lh * 0.52
            d.ellipse([24, cy - 6, 36, cy + 6], fill=(224, 112, 24, 255))
        dtext(d, (50, y), r, font=f, fill=(66, 34, 14, 255))
        y += lh
    return im


BOARD_W, BOARD_H = 560, 640
IMG_W, IMG_H = 520, 340


def make_board_base() -> Image.Image:
    im = Image.new("RGBA", (BOARD_W, BOARD_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # outer wood frame with depth
    d.rounded_rectangle([0, 0, BOARD_W - 1, BOARD_H - 1], radius=28,
                        fill=(92, 52, 22, 255), outline=(40, 20, 8, 255), width=4)
    d.rounded_rectangle([10, 10, BOARD_W - 11, BOARD_H - 11], radius=22,
                        fill=(120, 70, 30, 255))
    # inner chalkboard area
    d.rounded_rectangle([18, 18, BOARD_W - 19, BOARD_H - 19], radius=18,
                        fill=(34, 52, 38, 255))
    # subtle top highlight on frame
    d.rounded_rectangle([12, 12, BOARD_W - 13, 36], radius=10, fill=(180, 120, 60, 40))
    return im


def make_board_picture(img: Image.Image) -> Image.Image:
    target = Image.new("RGBA", (IMG_W, IMG_H), (20, 30, 22, 255))
    if img is None:
        return target
    src = img.convert("RGBA")
    src.thumbnail((IMG_W - 16, IMG_H - 16), Image.LANCZOS)
    x = (IMG_W - src.width) // 2
    y = (IMG_H - src.height) // 2
    target.paste(src, (x, y), src)
    # soft inner border
    d = ImageDraw.Draw(target)
    d.rounded_rectangle([2, 2, IMG_W - 3, IMG_H - 3], radius=12,
                        outline=(255, 220, 140, 90), width=3)
    return target


def make_fallback_herb(name: str = "द्रव्य") -> Image.Image:
    im = Image.new("RGBA", (IMG_W, IMG_H), (40, 70, 45, 255))
    d = ImageDraw.Draw(im)
    # decorative leaf shapes
    for i in range(5):
        cx = 80 + i * 90
        d.ellipse([cx - 40, 80, cx + 40, 220], fill=(60, 120, 70, 180))
        d.ellipse([cx - 25, 100, cx + 25, 200], fill=(90, 160, 90, 160))
    f = font(48)
    tw = tlen(d, name[:12], f)
    dtext(d, ((IMG_W - tw) / 2, 250), name[:12], font=f, fill=(255, 240, 200, 255))
    return im


def make_fallback_bg() -> Image.Image:
    im = Image.new("RGB", (W, H), (45, 28, 18))
    d = ImageDraw.Draw(im)
    # warm gradient
    for y in range(H):
        r = int(55 + 30 * (1 - y / H))
        g = int(32 + 15 * (1 - y / H))
        b = int(18 + 8 * (1 - y / H))
        d.line([(0, y), (W, y)], fill=(r, g, b))
    # simple architectural suggestion (arches)
    for cx in (200, 540, 880):
        d.arc([cx - 160, 80, cx + 160, 480], 0, 180, fill=(80, 50, 30), width=8)
    return im


def procedural_background() -> Image.Image:
    """Alias used by main.py."""
    return make_fallback_bg()


def procedural_herb(name: str = "द्रव्य", idx: int = 0) -> Image.Image:
    return make_fallback_herb(name)
