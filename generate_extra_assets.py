"""Generate a large set of premium visual assets for the reels.

Run: python generate_extra_assets.py
Creates sprites in assets/props, assets/effects, assets/decor, assets/backgrounds
and extra character expression variants.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
import math
import random

ROOT = Path(__file__).parent / "assets"
PROPS = ROOT / "props"
EFFECTS = ROOT / "effects"
DECOR = ROOT / "decor"
BG = ROOT / "backgrounds"
CHARS = ROOT / "characters"
for d in (PROPS, EFFECTS, DECOR, BG, CHARS):
    d.mkdir(parents=True, exist_ok=True)

SS = 2  # supersample


def canvas(w, h):
    return Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))


def fin(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def s(v):
    return [int(x * SS) for x in v]


def ell(d, box, fill, outline=None, width=0):
    d.ellipse(s(box), fill=fill, outline=outline, width=width * SS)


def rrect(d, box, r, fill, outline=None, width=0):
    d.rounded_rectangle(s(box), radius=r * SS, fill=fill, outline=outline, width=width * SS)


def poly(d, pts, fill, outline=None):
    d.polygon([(int(x * SS), int(y * SS)) for x, y in pts], fill=fill, outline=outline)


def line(d, pts, fill, width):
    d.line([(int(x * SS), int(y * SS)) for x, y in pts], fill=fill, width=int(width * SS), joint="curve")


OUTLINE = (50, 30, 18, 255)


# =========================================================================
# PROPS
# =========================================================================
def prop_oil_lamp():
    w, h = 120, 160
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    # base
    rrect(d, (25, 100, 95, 150), 12, (180, 120, 40, 255), OUTLINE, 3)
    rrect(d, (35, 90, 85, 110), 8, (200, 140, 50, 255), OUTLINE, 2)
    # flame
    ell(d, (48, 30, 72, 95), (255, 180, 40, 220))
    ell(d, (52, 40, 68, 85), (255, 230, 120, 240))
    ell(d, (55, 50, 65, 75), (255, 255, 220, 255))
    # glow
    glow = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse(s([20, 10, 100, 110]), fill=(255, 160, 40, 40))
    im = Image.alpha_composite(im, glow)
    return fin(im, w, h)


def prop_book_stack():
    w, h = 160, 100
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    colors = [(140, 60, 40), (50, 80, 120), (80, 100, 50), (120, 70, 30)]
    y = 70
    for i, c in enumerate(colors):
        rrect(d, (15 + i * 3, y - 18, 145 - i * 2, y), 4, (*c, 255), OUTLINE, 2)
        y -= 16
    return fin(im, w, h)


def prop_scroll():
    w, h = 140, 180
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    # paper
    rrect(d, (20, 20, 120, 160), 6, (245, 230, 195, 255), OUTLINE, 3)
    # lines
    for yy in range(40, 150, 18):
        line(d, [(35, yy), (105, yy)], (160, 130, 90, 180), 2)
    # rollers
    ell(d, (15, 10, 125, 35), (120, 80, 40, 255), OUTLINE, 2)
    ell(d, (15, 150, 125, 175), (120, 80, 40, 255), OUTLINE, 2)
    return fin(im, w, h)


def prop_mortar_pestle():
    w, h = 140, 120
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    # mortar
    ell(d, (20, 50, 120, 110), (160, 130, 90, 255), OUTLINE, 3)
    ell(d, (30, 55, 110, 95), (200, 170, 120, 255))
    # pestle
    rrect(d, (90, 15, 115, 80), 10, (140, 100, 60, 255), OUTLINE, 2)
    ell(d, (85, 5, 120, 30), (160, 120, 70, 255), OUTLINE, 2)
    return fin(im, w, h)


def prop_herb_bundle():
    w, h = 100, 140
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    # stems
    for i, ox in enumerate((-15, 0, 15, -8, 8)):
        line(d, [(50 + ox, 120), (50 + ox + (i - 2) * 3, 40)], (60, 100, 40, 255), 4)
    # leaves
    for i, (lx, ly) in enumerate([(30, 35), (50, 25), (70, 35), (40, 55), (60, 50)]):
        ell(d, (lx - 12, ly - 8, lx + 12, ly + 18), (70, 130, 50, 230), OUTLINE, 2)
    # tie
    rrect(d, (35, 100, 65, 112), 4, (180, 100, 40, 255), OUTLINE, 1)
    return fin(im, w, h)


def prop_water_pot():
    w, h = 110, 140
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    # body
    ell(d, (15, 40, 95, 130), (180, 100, 50, 255), OUTLINE, 3)
    # neck
    rrect(d, (35, 20, 75, 50), 8, (190, 110, 55, 255), OUTLINE, 2)
    # rim
    ell(d, (30, 12, 80, 35), (200, 120, 60, 255), OUTLINE, 2)
    # highlight
    ell(d, (25, 55, 45, 95), (255, 200, 120, 80))
    return fin(im, w, h)


def prop_pointer_stick():
    w, h = 40, 220
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    rrect(d, (14, 10, 26, 200), 4, (140, 90, 40, 255), OUTLINE, 2)
    # tip
    poly(d, [(8, 200), (20, 215), (32, 200)], (100, 60, 30, 255), OUTLINE)
    return fin(im, w, h)


def prop_flower_garland():
    w, h = 200, 60
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    colors = [(220, 60, 60), (240, 180, 40), (220, 80, 120), (255, 200, 60)]
    for i in range(10):
        cx = 15 + i * 18
        c = colors[i % len(colors)]
        ell(d, (cx - 10, 15, cx + 10, 45), (*c, 230), OUTLINE, 1)
        ell(d, (cx - 4, 25, cx + 4, 35), (255, 240, 100, 255))
    return fin(im, w, h)


def prop_incense():
    w, h = 60, 160
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    # stick
    rrect(d, (26, 40, 34, 150), 2, (160, 120, 60, 255), OUTLINE, 1)
    # smoke
    for i in range(5):
        yy = 30 - i * 8
        ell(d, (20 + i, yy, 40 - i, yy + 15), (200, 200, 200, 40 + i * 15))
    # tip glow
    ell(d, (24, 35, 36, 48), (255, 100, 40, 200))
    return fin(im, w, h)


def prop_chalk():
    w, h = 50, 20
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    rrect(d, (2, 4, 48, 16), 4, (240, 240, 230, 255), OUTLINE, 1)
    return fin(im, w, h)


# =========================================================================
# EFFECTS
# =========================================================================
def effect_dust_motes(seed=0):
    random.seed(seed)
    w, h = 1080, 1920
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for _ in range(80):
        x, y = random.randint(0, w), random.randint(0, h)
        r = random.randint(1, 3)
        a = random.randint(20, 70)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 230, 180, a))
    return im.filter(ImageFilter.GaussianBlur(radius=0.8))


def effect_light_rays():
    w, h = 1080, 900
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = 200, -50
    for i in range(12):
        ang = -0.6 + i * 0.18
        length = 900
        x2 = cx + length * math.sin(ang)
        y2 = cy + length * math.cos(ang)
        # draw thick translucent ray as polygon
        width = 40 + i * 3
        dx = width * math.cos(ang)
        dy = -width * math.sin(ang)
        pts = [(cx - dx, cy - dy), (cx + dx, cy + dy), (x2 + dx * 0.3, y2 + dy * 0.3), (x2 - dx * 0.3, y2 - dy * 0.3)]
        d.polygon(pts, fill=(255, 200, 100, 12))
    return im.filter(ImageFilter.GaussianBlur(radius=15))


def effect_soft_glow(color=(255, 180, 60), size=200):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i in range(10, 0, -1):
        a = int(30 * (i / 10))
        r = int(size * i / 10 / 2)
        d.ellipse([size // 2 - r, size // 2 - r, size // 2 + r, size // 2 + r],
                  fill=(*color, a))
    return im.filter(ImageFilter.GaussianBlur(radius=8))


def effect_sparkle():
    w, h = 40, 40
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = 20, 20
    d.line([(cx, 2), (cx, 38)], fill=(255, 240, 150, 220), width=2)
    d.line([(2, cy), (38, cy)], fill=(255, 240, 150, 220), width=2)
    d.line([(8, 8), (32, 32)], fill=(255, 240, 150, 120), width=1)
    d.line([(32, 8), (8, 32)], fill=(255, 240, 150, 120), width=1)
    d.ellipse([16, 16, 24, 24], fill=(255, 255, 220, 255))
    return im


def effect_card_glow():
    w, h = 560, 280
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for expand, alpha in ((20, 25), (12, 45), (6, 70)):
        d.rounded_rectangle([expand, expand, w - expand, h - expand],
                            radius=30, fill=(255, 190, 60, alpha))
    return im.filter(ImageFilter.GaussianBlur(radius=10))


def effect_vignette_overlay():
    w, h = 1080, 1920
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = im.load()
    cx, cy = w / 2, h / 2
    max_d = math.hypot(cx, cy)
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            d = math.hypot(x - cx, y - cy) / max_d
            a = int(200 * max(0, (d - 0.5) / 0.5) ** 1.5)
            if a > 0:
                px[x, y] = (12, 4, 0, a)
                if x + 1 < w:
                    px[x + 1, y] = (12, 4, 0, a)
                if y + 1 < h:
                    px[x, y + 1] = (12, 4, 0, a)
                    if x + 1 < w:
                        px[x + 1, y + 1] = (12, 4, 0, a)
    return im.filter(ImageFilter.GaussianBlur(radius=20))


# =========================================================================
# DECOR
# =========================================================================
def decor_mandala(size=200):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = cy = size // 2
    for r in range(20, size // 2, 15):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 200, 80, 60), width=2)
    for i in range(12):
        ang = i * math.pi / 6
        x2 = cx + int((size // 2 - 10) * math.cos(ang))
        y2 = cy + int((size // 2 - 10) * math.sin(ang))
        d.line([(cx, cy), (x2, y2)], fill=(255, 190, 60, 40), width=1)
    d.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=(255, 200, 80, 100))
    return im


def decor_om_symbol():
    w, h = 120, 120
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    # simplified decorative circle with ॐ-like mark
    ell(d, (10, 10, 110, 110), (255, 200, 80, 30), (255, 190, 60, 180), 4)
    # abstract curves approximating om
    line(d, [(40, 70), (55, 40), (75, 55), (70, 80)], (255, 210, 100, 220), 6)
    ell(d, (70, 30, 90, 50), None, (255, 210, 100, 220), 4)
    line(d, [(50, 85), (80, 90)], (255, 210, 100, 200), 4)
    return fin(im, w, h)


def decor_leaf_border_h():
    w, h = 1080, 40
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i in range(0, w, 30):
        d.ellipse([i, 8, i + 22, 32], fill=(80, 140, 60, 100))
        d.ellipse([i + 5, 12, i + 17, 28], fill=(100, 170, 70, 80))
    return im


def decor_corner_flourish():
    w, h = 120, 120
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.arc([5, 5, 115, 115], 180, 270, fill=(255, 190, 60, 160), width=4)
    d.arc([20, 20, 100, 100], 180, 270, fill=(255, 190, 60, 80), width=2)
    d.ellipse([8, 8, 22, 22], fill=(255, 200, 80, 180))
    return im


# =========================================================================
# BACKGROUNDS
# =========================================================================
def bg_gurukul_warm():
    w, h = 1080, 1920
    im = Image.new("RGB", (w, h), (55, 32, 18))
    d = ImageDraw.Draw(im)
    # vertical gradient
    for y in range(h):
        t = y / h
        r = int(70 - 20 * t)
        g = int(40 - 15 * t)
        b = int(22 - 8 * t)
        d.line([(0, y), (w, y)], fill=(r, g, b))
    # arches
    for cx in (180, 540, 900):
        d.arc([cx - 200, 40, cx + 200, 520], 0, 180, fill=(100, 65, 35), width=10)
        d.arc([cx - 170, 80, cx + 170, 480], 0, 180, fill=(80, 50, 28), width=4)
    # pillars
    for x in (40, 360, 700, 1020):
        d.rectangle([x, 200, x + 30, 1500], fill=(90, 55, 30))
        d.rectangle([x - 5, 190, x + 35, 220], fill=(110, 70, 40))
    # floor
    d.rectangle([0, 1550, w, h], fill=(70, 40, 22))
    for i in range(0, w, 80):
        d.line([(i, 1550), (i + 40, h)], fill=(60, 35, 18), width=2)
    # window light
    for i in range(8):
        a = 18 - i
        d.ellipse([-100 - i * 40, -200 - i * 20, 500 + i * 50, 700 + i * 30],
                  outline=None, fill=(255, 180, 80, ))
    # soft overlay
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for i in range(12):
        od.ellipse([-150 - i * 30, -250 - i * 20, 550 + i * 40, 650 + i * 25],
                   fill=(255, 170, 70, 8))
    im = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")
    return im


def bg_gurukul_evening():
    w, h = 1080, 1920
    im = Image.new("RGB", (w, h), (40, 25, 35))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / h
        r = int(55 - 15 * t)
        g = int(28 - 10 * t)
        b = int(40 - 5 * t)
        d.line([(0, y), (w, y)], fill=(r, g, b))
    for cx in (200, 540, 880):
        d.arc([cx - 180, 50, cx + 180, 480], 0, 180, fill=(90, 50, 60), width=8)
    # warm lamp glow areas
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.ellipse([50, 600, 350, 1000], fill=(255, 140, 60, 25))
    od.ellipse([700, 500, 1000, 900], fill=(255, 140, 60, 20))
    im = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")
    return im


def bg_simple_warm():
    w, h = 1080, 1920
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / h
        r = int(90 - 30 * t)
        g = int(55 - 20 * t)
        b = int(30 - 10 * t)
        d.line([(0, y), (w, y)], fill=(r, g, b))
    return im


# =========================================================================
# EXTRA CHARACTER EXPRESSIONS
# =========================================================================
def extra_eyes_look(name_prefix, glasses=False):
    """Generate look-left and look-right eye variants."""
    from characters import eyes_sprite
    for look, tag in ((-0.8, "look_left"), (0.8, "look_right")):
        eyes_sprite(True, glasses=glasses, look_x=look).save(CHARS / f"{name_prefix}_eyes_{tag}.png")


def extra_mouth_smirk(name_prefix):
    from characters import mouth_sprite, _canvas, _fin, _ell, _line, MOUTH_W, MOUTH_H, OUTLINE
    # soft smirk (state-like)
    w, h = MOUTH_W, MOUTH_H
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    lip = (150, 60, 60, 255)
    cx = w / 2
    _line(d, [(cx - 24, 30), (cx - 5, 38), (cx + 18, 28)], lip, 6)
    im = _fin(im, w, h)
    im.save(CHARS / f"{name_prefix}_mouth_smirk.png")


# =========================================================================
# MAIN
# =========================================================================
def main():
    print("Generating props...")
    prop_oil_lamp().save(PROPS / "oil_lamp.png")
    prop_book_stack().save(PROPS / "book_stack.png")
    prop_scroll().save(PROPS / "scroll.png")
    prop_mortar_pestle().save(PROPS / "mortar_pestle.png")
    prop_herb_bundle().save(PROPS / "herb_bundle.png")
    prop_water_pot().save(PROPS / "water_pot.png")
    prop_pointer_stick().save(PROPS / "pointer_stick.png")
    prop_flower_garland().save(PROPS / "flower_garland.png")
    prop_incense().save(PROPS / "incense.png")
    prop_chalk().save(PROPS / "chalk.png")

    print("Generating effects...")
    effect_dust_motes(1).save(EFFECTS / "dust_motes_1.png")
    effect_dust_motes(2).save(EFFECTS / "dust_motes_2.png")
    effect_dust_motes(3).save(EFFECTS / "dust_motes_3.png")
    effect_light_rays().save(EFFECTS / "light_rays.png")
    effect_soft_glow().save(EFFECTS / "soft_glow_warm.png")
    effect_soft_glow((100, 180, 255), 160).save(EFFECTS / "soft_glow_cool.png")
    effect_sparkle().save(EFFECTS / "sparkle.png")
    effect_card_glow().save(EFFECTS / "card_glow.png")
    effect_vignette_overlay().save(EFFECTS / "vignette.png")

    print("Generating decor...")
    decor_mandala(180).save(DECOR / "mandala.png")
    decor_mandala(120).save(DECOR / "mandala_sm.png")
    decor_om_symbol().save(DECOR / "om_symbol.png")
    decor_leaf_border_h().save(DECOR / "leaf_border.png")
    decor_corner_flourish().save(DECOR / "corner_flourish.png")
    # mirror corner
    decor_corner_flourish().transpose(Image.FLIP_LEFT_RIGHT).save(DECOR / "corner_flourish_r.png")

    print("Generating backgrounds...")
    bg_gurukul_warm().save(BG / "gurukul_warm.png")
    bg_gurukul_evening().save(BG / "gurukul_evening.png")
    bg_simple_warm().save(BG / "simple_warm.png")

    print("Generating extra character expressions...")
    try:
        for name, glasses in (("vaid", True), ("chhatra", False), ("chhatri", False), ("chhatra2", False)):
            extra_eyes_look(name, glasses=glasses)
            extra_mouth_smirk(name)
    except Exception as e:
        print(f"  (expression extras partial: {e})")

    # count
    total = 0
    for folder in (PROPS, EFFECTS, DECOR, BG):
        n = len(list(folder.glob("*.png")))
        total += n
        print(f"  {folder.name}: {n} files")
    print(f"Done. {total}+ new asset files created.")


if __name__ == "__main__":
    main()
