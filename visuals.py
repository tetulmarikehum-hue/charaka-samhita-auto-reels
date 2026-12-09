"""Static visual layers: text (Devanagari via Pillow+raqm), info cards, board frame, hook banner, fallback art."""
import glob
import math
import os
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

W, H = 1080, 1920
CAPTION_FONT = os.getenv("CAPTION_FONT", "").strip()

_font_cache: dict = {}


def _engine():
    return ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC


def find_font(kind: str = "deva") -> str:
    """deva = bold Devanagari, latin = italic Latin."""
    if kind == "deva":
        if CAPTION_FONT and Path(CAPTION_FONT).exists():
            return CAPTION_FONT
        try:
            res = subprocess.run(["fc-match", "-f", "%{file}", "Noto Sans Devanagari:bold"],
                                 capture_output=True, text=True, check=True)
            if "Devanagari" in res.stdout:
                return res.stdout.strip()
        except Exception:  # noqa: BLE001
            pass
        for pattern in ("/usr/share/fonts/**/NotoSansDevanagari-Bold.ttf", "/usr/share/fonts/**/NotoSansDevanagari*.ttf",
                        "/usr/share/fonts/**/Lohit-Devanagari.ttf"):
            hits = glob.glob(pattern, recursive=True)
            if hits:
                return hits[0]
        raise RuntimeError("No Devanagari font found. Install fonts-noto-core or set CAPTION_FONT.")
    for pattern in ("/usr/share/fonts/**/NotoSans-Italic.ttf", "/usr/share/fonts/**/DejaVuSans-Oblique.ttf",
                    "/usr/share/fonts/**/DejaVuSans.ttf", "/usr/share/fonts/**/*.ttf"):
        hits = glob.glob(pattern, recursive=True)
        if hits:
            return hits[0]
    return find_font("deva")


def font(size: int, kind: str = "deva") -> ImageFont.FreeTypeFont:
    key = (size, kind)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(find_font(kind), size, layout_engine=_engine())
    return _font_cache[key]


def wrap(draw, text: str, fnt, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=fnt) <= max_w:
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
# Captions (word-group strip) and hook banner
# ---------------------------------------------------------------------------
def make_caption(phrase: str, color=(255, 255, 255, 255)) -> Image.Image:
    layer = Image.new("RGBA", (W, 330), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f, lines, size = fit_text(d, phrase, 960, 2, (92, 84, 76, 68, 60))
    lh = int(size * 1.4)
    y = (330 - lh * len(lines)) // 2
    for line in lines:
        tw = d.textlength(line, font=f)
        d.text(((W - tw) / 2, y), line, font=f, fill=color, stroke_width=6, stroke_fill=(20, 10, 5, 255))
        y += lh
    return layer


def make_hook_banner(text: str) -> Image.Image:
    """Big attention banner shown while the hook question is spoken."""
    layer = Image.new("RGBA", (W, 760), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # red pill with a teaser
    tag = "रुकिए! क्या आप जानते हैं?"
    tf = font(52)
    tw = d.textlength(tag, font=tf)
    d.rounded_rectangle([(W - tw) / 2 - 44, 20, (W + tw) / 2 + 44, 118], radius=50, fill=(214, 40, 40, 255),
                        outline=(255, 255, 255, 255), width=6)
    d.text(((W - tw) / 2, 28), tag, font=tf, fill=(255, 255, 255, 255))
    # hook text
    f, lines, size = fit_text(d, text, 920, 4, (104, 96, 88, 80, 72))
    lh = int(size * 1.38)
    box_h = lh * len(lines) + 70
    top = 150
    d.rounded_rectangle([40, top, W - 40, top + box_h], radius=44, fill=(30, 14, 6, 215),
                        outline=(255, 196, 64, 255), width=8)
    y = top + 34
    for line in lines:
        tw = d.textlength(line, font=f)
        d.text(((W - tw) / 2, y), line, font=f, fill=(255, 220, 70, 255), stroke_width=5, stroke_fill=(0, 0, 0, 255))
        y += lh
    return layer.crop((0, 0, W, min(760, top + box_h + 20)))


# ---------------------------------------------------------------------------
# Title, cards, board
# ---------------------------------------------------------------------------
def make_title(name_hi: str, botanical: str, family: str) -> Image.Image:
    layer = Image.new("RGBA", (W, 190), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([40, 8, W - 40, 182], radius=40, fill=(60, 30, 12, 225), outline=(255, 196, 64, 255), width=6)
    f, lines, size = fit_text(d, name_hi, 900, 1, (96, 84, 72, 60))
    tw = d.textlength(lines[0], font=f)
    d.text(((W - tw) / 2, 12), lines[0], font=f, fill=(255, 226, 120, 255), stroke_width=3, stroke_fill=(30, 10, 0, 255))
    sub = botanical if not family else f"{botanical}  •  {family}"
    sf = font(32, "latin")
    for s in (32, 28, 24):
        sf = font(s, "latin")
        if d.textlength(sub, font=sf) <= 900:
            break
    tw = d.textlength(sub, font=sf)
    d.text(((W - tw) / 2, 126), sub, font=sf, fill=(255, 240, 210, 255))
    return layer


CARD_W, CARD_H = 520, 250


def make_card(title: str, lines: list[str]) -> Image.Image:
    im = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, CARD_W - 1, CARD_H - 1], radius=26, fill=(252, 240, 208, 255), outline=(150, 96, 48, 255),
                        width=5)
    tf = font(34)
    tw = d.textlength(title, font=tf)
    d.rounded_rectangle([(CARD_W - tw) / 2 - 24, 10, (CARD_W + tw) / 2 + 24, 62], radius=24, fill=(224, 112, 24, 255))
    d.text(((CARD_W - tw) / 2, 12), title, font=tf, fill=(255, 255, 255, 255))
    # lay out bullet lines; shrink until everything fits in the body area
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
        if first:  # the bullet is drawn, because the Devanagari font has no bullet glyph
            cy = y + lh * 0.52
            d.ellipse([24, cy - 6, 36, cy + 6], fill=(224, 112, 24, 255))
        d.text((50, y), r, font=f, fill=(66, 34, 14, 255))
        y += lh
    return im


BOARD_W, BOARD_H = 560, 640
IMG_W, IMG_H = 520, 340


def make_board_base() -> Image.Image:
    """Wooden frame with an empty parchment panel. Herb picture and info card are pasted on top each frame."""
    im = Image.new("RGBA", (BOARD_W, BOARD_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, BOARD_W - 1, BOARD_H - 1], radius=34, fill=(110, 66, 30, 255), outline=(60, 32, 12, 255),
                        width=6)
    d.rounded_rectangle([14, 14, BOARD_W - 15, BOARD_H - 15], radius=26, fill=(36, 62, 48, 255), outline=(214, 160, 70, 255),
                        width=4)
    return im


def cover_crop(img: Image.Image, w: int, h: int) -> Image.Image:
    img = img.convert("RGB")
    r = max(w / img.width, h / img.height)
    img = img.resize((int(img.width * r) + 1, int(img.height * r) + 1), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def rounded_mask(w: int, h: int, r: int) -> Image.Image:
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=255)
    return m


def make_board_picture(img: Image.Image) -> Image.Image:
    pic = cover_crop(img, IMG_W, IMG_H).convert("RGBA")
    pic.putalpha(rounded_mask(IMG_W, IMG_H, 22))
    return pic


# ---------------------------------------------------------------------------
# Fallback art (used when AI image generation is unavailable)
# ---------------------------------------------------------------------------
def procedural_background() -> Image.Image:
    """Warm gurukul: arched window, beam, marigold garland, stone floor."""
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(H):
        t = y / H
        c = (int(246 - 40 * t), int(214 - 52 * t), int(160 - 50 * t))
        d.line([(0, y), (W, y)], fill=c)
    # plaster texture
    rnd = random.Random(7)
    for _ in range(260):
        x, y, r = rnd.randint(0, W), rnd.randint(0, 1100), rnd.randint(30, 90)
        d.ellipse([x - r, y - r // 2, x + r, y + r // 2], fill=(240, 206, 150))
    # arched window
    wx0, wx1, wy0, wy1 = 360, 720, 250, 640
    d.rounded_rectangle([wx0 - 20, wy0 - 20, wx1 + 20, wy1 + 20], radius=190, fill=(120, 70, 34))
    for y in range(wy0, wy1):
        t = (y - wy0) / (wy1 - wy0)
        d.line([(wx0, y), (wx1, y)], fill=(int(150 + 90 * t), int(205 + 30 * t), int(240 - 20 * t)))
    d.rounded_rectangle([wx0, wy0, wx1, wy1], radius=170, outline=(120, 70, 34), width=10)
    d.line([(540, wy0), (540, wy1)], fill=(120, 70, 34), width=10)
    d.ellipse([480, 330, 600, 450], fill=(255, 236, 160))
    # ceiling beam
    d.rectangle([0, 0, W, 130], fill=(96, 56, 26))
    for x in range(0, W, 90):
        d.rectangle([x, 0, x + 12, 130], fill=(80, 46, 20))
    # marigold garland
    for k in range(3):
        base = 135 + k * 4
        pts = [(x, base + 70 * math.sin(math.pi * ((x % 360) / 360))) for x in range(0, W + 1, 12)]
        d.line(pts, fill=(60, 120, 50), width=4)
        for x, y in pts[::2]:
            c = (255, 150, 20) if (x // 24) % 2 else (255, 190, 40)
            d.ellipse([x - 12, y - 4, x + 12, y + 20], fill=c, outline=(200, 90, 10))
    # shelf with jars on the left wall
    d.rectangle([40, 700, 330, 716], fill=(110, 66, 30))
    for i, x in enumerate(range(60, 300, 62)):
        col = [(176, 96, 52), (96, 140, 92), (200, 150, 70), (130, 100, 70)][i % 4]
        d.rounded_rectangle([x, 640, x + 48, 700], radius=10, fill=col, outline=(70, 40, 20), width=3)
        d.rectangle([x + 8, 630, x + 40, 642], fill=(70, 40, 20))
    # floor
    d.rectangle([0, 1000, W, H], fill=(176, 108, 66))
    for y in range(1000, H, 70):
        d.line([(0, y), (W, y)], fill=(150, 86, 50), width=3)
    for x in range(-200, W + 200, 160):
        d.line([(x, 1000), (x + (x - 540) * 0.9, H)], fill=(150, 86, 50), width=3)
    # soft vignette
    vig = Image.new("L", (W, H), 0)
    vd = ImageDraw.Draw(vig)
    vd.ellipse([-300, -200, W + 300, H + 200], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(160))
    dark = Image.new("RGB", (W, H), (50, 24, 8))
    return Image.blend(im, Image.composite(im, dark, vig), 0.9)


def procedural_herb(label: str, seed: int = 1) -> Image.Image:
    """Green leaf badge used if the AI herb picture could not be generated."""
    s = 768
    im = Image.new("RGB", (s, s), (246, 232, 196))
    d = ImageDraw.Draw(im)
    rnd = random.Random(seed)
    d.ellipse([60, 60, s - 60, s - 60], fill=(226, 206, 150), outline=(150, 96, 48), width=8)
    cx, cy = s / 2, s * 0.82
    d.line([(cx, cy), (cx, s * 0.3)], fill=(70, 120, 50), width=14)
    for i in range(9):
        t = i / 8
        y = cy - (cy - s * 0.3) * t
        side = -1 if i % 2 else 1
        ang = 0.6 + 0.3 * rnd.random()
        ln = 190 - 60 * t
        ex, ey = cx + side * ln * math.cos(ang), y - ln * math.sin(ang) * 0.7
        mx, my = (cx + ex) / 2, (y + ey) / 2
        nx, ny = -(ey - y), ex - cx
        n = math.hypot(nx, ny) or 1
        w_ = 42 - 12 * t
        d.polygon([(cx, y), (mx + nx / n * w_, my + ny / n * w_), (ex, ey), (mx - nx / n * w_, my - ny / n * w_)],
                  fill=(86 + int(40 * t), 150 + int(30 * t), 70), outline=(40, 90, 40))
    return im
