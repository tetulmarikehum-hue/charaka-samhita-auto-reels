"""Second asset pack: 8 backgrounds (2 replace the old plain ones), 14 props, 5 decor pieces and 4 drifting effects.

Run: python generate_more_assets.py
Writes into assets/backgrounds, assets/props, assets/decor and assets/effects.
Everything is drawn with Pillow, so no API key or internet is needed.
The animator rotates through these automatically (a different look every day).
"""
import math
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from generate_extra_assets import (BG, DECOR, EFFECTS, OUTLINE, PROPS, SS, canvas, ell, fin, line, poly, rrect, s)

W, H = 1080, 1920


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vgrad(w, h, top, bottom):
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=mix(top, bottom, y / max(1, h - 1)))
    return im


# =========================================================================
# BACKGROUNDS
# =========================================================================
ARCH_X = (180, 540, 900)


def _arch_mask(cx, top=100, bottom=640, half=170):
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    d.ellipse([cx - half, top, cx + half, top + 2 * half], fill=255)
    d.rectangle([cx - half, top + half, cx + half, bottom], fill=255)
    return m


def arch_hall(wall_top, wall_bot, floor_top, floor_bot, sky_top, sky_bot, pillar, trim, window_art=None):
    """Classroom hall with three arched windows. window_art(img) paints the view outside."""
    im = vgrad(W, H, wall_top, wall_bot)
    d = ImageDraw.Draw(im)
    # outside view, painted once and masked into the three arches
    view = vgrad(W, H, sky_top, sky_bot)
    if window_art:
        window_art(view)
    mask = Image.new("L", (W, H), 0)
    for cx in ARCH_X:
        mask = ImageChops.lighter(mask, _arch_mask(cx))
    im.paste(view, (0, 0), mask)
    d = ImageDraw.Draw(im)
    for cx in ARCH_X:
        d.arc([cx - 170, 100, cx + 170, 440], 180, 360, fill=trim, width=14)
        d.line([(cx - 170, 270), (cx - 170, 640)], fill=trim, width=14)
        d.line([(cx + 170, 270), (cx + 170, 640)], fill=trim, width=14)
        d.rectangle([cx - 190, 636, cx + 190, 662], fill=mix(trim, (0, 0, 0), 0.25))
    # pillars
    for x in (20, 360, 720, 1030):
        d.rectangle([x, 160, x + 34, 1520], fill=pillar)
        d.rectangle([x - 8, 150, x + 42, 190], fill=mix(pillar, (255, 255, 255), 0.12))
        d.rectangle([x - 8, 1490, x + 42, 1530], fill=mix(pillar, (0, 0, 0), 0.2))
    # floor with perspective lines
    floor = vgrad(W, H - 1550, floor_top, floor_bot)
    im.paste(floor, (0, 1550))
    d = ImageDraw.Draw(im)
    for i in range(-200, W + 200, 90):
        d.line([(i, 1550), (int(W / 2 + (i - W / 2) * 1.5), H)], fill=mix(floor_top, (0, 0, 0), 0.25), width=2)
    d.rectangle([0, 1540, W, 1556], fill=mix(floor_top, (0, 0, 0), 0.3))
    return im


def _glow(im, boxes, color, alpha, blur=40):
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for b in boxes:
        od.ellipse(b, fill=(*color, alpha))
    ov = ov.filter(ImageFilter.GaussianBlur(blur))
    return Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")


def bg_gurukul_warm():
    """Main classroom (replaces the old plain one): warm afternoon light through three arches."""
    def art(v):
        d = ImageDraw.Draw(v)
        d.ellipse([440, 360, 640, 560], fill=(255, 226, 150))
        for cx, base, col in ((140, 560, (150, 120, 70)), (560, 580, (134, 108, 64)), (940, 560, (150, 120, 70))):
            d.ellipse([cx - 330, base - 100, cx + 330, base + 400], fill=col)
    im = arch_hall((104, 66, 38), (66, 40, 22), (96, 58, 32), (62, 36, 20),
                   (255, 204, 120), (214, 160, 100), (124, 80, 44), (170, 116, 58), art)
    return _glow(im, [(-120, -60, 640, 640), (600, 20, 1200, 560)], (255, 190, 100), 45, 70)


def bg_gurukul_evening():
    def art(v):
        d = ImageDraw.Draw(v)
        for cx, base, col in ((120, 570, (70, 46, 90)), (520, 590, (60, 40, 84)), (920, 570, (70, 46, 90))):
            d.ellipse([cx - 330, base - 100, cx + 330, base + 400], fill=col)
        d.ellipse([500, 420, 620, 540], fill=(255, 176, 120))
    im = arch_hall((74, 44, 70), (44, 26, 48), (74, 44, 46), (44, 26, 30),
                   (108, 72, 140), (224, 130, 120), (96, 58, 84), (150, 100, 110), art)
    return _glow(im, [(0, 780, 360, 1180), (720, 700, 1080, 1100)], (255, 150, 70), 45, 70)


def bg_gurukul_morning():
    def art(v):
        d = ImageDraw.Draw(v)
        d.ellipse([440, 330, 640, 530], fill=(255, 236, 170))
        for cx, base, col in ((100, 520, (110, 150, 110)), (400, 540, (90, 135, 100)), (800, 520, (100, 145, 105))):
            d.ellipse([cx - 320, base - 120, cx + 320, base + 400], fill=col)
    im = arch_hall((135, 92, 58), (96, 62, 38), (122, 78, 44), (84, 52, 28),
                   (250, 214, 150), (168, 200, 214), (150, 100, 58), (190, 140, 76), art)
    return _glow(im, [(-100, -100, 700, 600)], (255, 220, 140), 55, 60)


def bg_gurukul_garden():
    def art(v):
        d = ImageDraw.Draw(v)
        random.seed(4)
        for cx in (100, 540, 980):
            d.rectangle([cx - 18, 380, cx + 18, 700], fill=(88, 60, 36))
            for _ in range(9):
                ox, oy = random.randint(-110, 110), random.randint(-60, 60)
                r = random.randint(70, 110)
                d.ellipse([cx + ox - r, 260 + oy - r, cx + ox + r, 260 + oy + r],
                          fill=(random.randint(40, 70), random.randint(110, 150), random.randint(50, 80)))
        d.rectangle([0, 560, W, 700], fill=(70, 130, 70))
    im = arch_hall((92, 118, 74), (60, 86, 52), (128, 120, 96), (88, 80, 64),
                   (188, 224, 230), (222, 238, 214), (120, 100, 70), (176, 150, 92), art)
    d = ImageDraw.Draw(im)
    random.seed(9)
    for _ in range(40):  # hanging creepers
        x = random.randint(0, W)
        ln = random.randint(40, 140)
        d.line([(x, 0), (x, ln)], fill=(52, 104, 52), width=4)
        d.ellipse([x - 9, ln - 6, x + 9, ln + 10], fill=(70, 130, 62))
    return _glow(im, [(300, 0, 1100, 500)], (255, 250, 200), 40, 70)


def bg_gurukul_sunset():
    def art(v):
        d = ImageDraw.Draw(v)
        d.ellipse([430, 440, 650, 660], fill=(255, 190, 90))
        for cx, base, col in ((120, 560, (96, 56, 86)), (520, 590, (80, 46, 78)), (900, 560, (96, 56, 86))):
            d.ellipse([cx - 340, base - 110, cx + 340, base + 420], fill=col)
    im = arch_hall((120, 62, 60), (70, 36, 48), (98, 52, 44), (60, 30, 32),
                   (232, 120, 80), (250, 190, 110), (122, 66, 56), (200, 120, 70), art)
    return _glow(im, [(-200, 300, 600, 900), (600, 300, 1300, 900)], (255, 140, 70), 40, 80)


def bg_gurukul_night():
    def art(v):
        d = ImageDraw.Draw(v)
        random.seed(11)
        for _ in range(140):
            x, y = random.randint(0, W), random.randint(80, 620)
            r = random.choice((1, 1, 2, 3))
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 250, 215))
        d.ellipse([470, 190, 610, 330], fill=(250, 244, 214))
        d.ellipse([505, 180, 645, 320], fill=(24, 30, 64))
    im = arch_hall((44, 40, 78), (24, 22, 48), (52, 36, 40), (30, 20, 24),
                   (16, 20, 52), (38, 50, 96), (70, 56, 80), (118, 100, 140), art)
    return _glow(im, [(0, 760, 360, 1160), (700, 700, 1080, 1100), (300, 1380, 800, 1700)], (255, 160, 70), 60, 70)


def bg_herb_shop():
    im = vgrad(W, H, (104, 66, 36), (66, 40, 22))
    d = ImageDraw.Draw(im)
    random.seed(21)
    palette = [(176, 70, 50), (70, 130, 80), (200, 160, 60), (90, 110, 160), (150, 90, 130), (210, 190, 140)]
    for row, y in enumerate(range(260, 1500, 250)):
        d.rectangle([0, y + 150, W, y + 178], fill=(138, 88, 44))
        d.rectangle([0, y + 178, W, y + 190], fill=(60, 36, 18))
        x = 14
        while x < W - 80:
            jw = random.randint(70, 118)
            jh = random.randint(100, 144)
            col = random.choice(palette)
            top = y + 150 - jh
            d.rounded_rectangle([x, top, x + jw, y + 150], radius=14, fill=col, outline=(40, 22, 10), width=3)
            d.rectangle([x + 10, top - 16, x + jw - 10, top], fill=(150, 100, 56), outline=(40, 22, 10), width=3)
            d.rectangle([x + 14, top + 24, x + jw - 14, top + 24 + 40], fill=(240, 226, 188))
            for k in range(3):
                d.line([(x + 22, top + 36 + k * 10), (x + jw - 22, top + 36 + k * 10)], fill=(110, 80, 50), width=2)
            x += jw + random.randint(8, 22)
    d.rectangle([0, 1550, W, H], fill=(80, 48, 26))
    for i in range(-200, W + 200, 90):
        d.line([(i, 1550), (int(W / 2 + (i - W / 2) * 1.5), H)], fill=(60, 34, 18), width=2)
    dim = Image.new("RGBA", (W, H), (20, 8, 0, 90))  # push the shelves back so the board and captions stay readable
    im = Image.alpha_composite(im.convert("RGBA"), dim).convert("RGB")
    return _glow(im, [(100, 100, 900, 700)], (255, 190, 100), 40, 80)


def bg_temple_hall():
    im = vgrad(W, H, (112, 36, 36), (66, 20, 26))
    d = ImageDraw.Draw(im)
    for x in (30, 330, 690, 1000):  # carved pillars
        d.rectangle([x, 120, x + 50, 1540], fill=(150, 90, 50))
        for y in range(180, 1500, 90):
            d.rectangle([x + 4, y, x + 46, y + 18], fill=(196, 142, 70))
            d.ellipse([x + 14, y + 26, x + 36, y + 48], fill=(120, 70, 36))
    for cx in (200, 540, 880):  # scalloped temple arches
        d.arc([cx - 190, 90, cx + 190, 500], 180, 360, fill=(218, 168, 78), width=12)
        d.arc([cx - 160, 130, cx + 160, 470], 180, 360, fill=(170, 120, 56), width=5)
        for k in range(7):
            ang = math.pi + k * math.pi / 6
            x2, y2 = cx + 180 * math.cos(ang), 300 + 190 * math.sin(ang)
            d.ellipse([x2 - 11, y2 - 11, x2 + 11, y2 + 11], fill=(236, 190, 90))
    # hanging bells
    for x in range(110, W, 200):
        d.line([(x, 0), (x, 90)], fill=(200, 160, 70), width=3)
        d.polygon([(x - 18, 120), (x + 18, 120), (x + 10, 90), (x - 10, 90)], fill=(220, 170, 60))
    d.rectangle([0, 1550, W, H], fill=(118, 70, 40))
    for i in range(0, W, 120):
        d.rectangle([i, 1550, i + 60, H], fill=(104, 60, 34))
    return _glow(im, [(240, 300, 840, 900)], (255, 190, 90), 45, 90)


# =========================================================================
# PROPS
# =========================================================================
def prop_herb_jar():
    w, h = 110, 150
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    rrect(d, (14, 34, 96, 142), 14, (220, 235, 225, 235), OUTLINE, 3)
    rrect(d, (22, 8, 88, 38), 6, (170, 112, 60, 255), OUTLINE, 3)
    for i in range(6):
        x = 30 + i * 11
        line(d, [(x, 136), (x + (i % 3 - 1) * 6, 84)], (60, 130, 66, 255), 5)
        ell(d, (x - 8, 74, x + 8, 92), (88, 164, 80, 255))
    rrect(d, (28, 62, 82, 100), 6, (244, 232, 196, 255), OUTLINE, 2)
    line(d, [(36, 76), (74, 76)], (120, 80, 50, 255), 3)
    line(d, [(36, 88), (66, 88)], (120, 80, 50, 255), 3)
    return fin(im, w, h)


def prop_tulsi_pot():
    w, h = 130, 170
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    for ang, ln in ((-50, 70), (-25, 90), (0, 100), (25, 90), (50, 70)):
        x2 = 65 + ln * math.sin(math.radians(ang)) * 0.8
        y2 = 100 - ln * math.cos(math.radians(ang)) * 0.9
        line(d, [(65, 102), (x2, y2)], (52, 110, 52, 255), 5)
        for k in range(3):
            tx, ty = 65 + (x2 - 65) * (0.4 + k * 0.3), 102 + (y2 - 102) * (0.4 + k * 0.3)
            ell(d, (tx - 11, ty - 8, tx + 11, ty + 8), (74, 150, 70, 255), (40, 90, 40, 255), 1)
    poly(d, [(26, 100), (104, 100), (94, 160), (36, 160)], (190, 96, 56, 255), OUTLINE)
    rrect(d, (20, 94, 110, 112), 6, (210, 118, 70, 255), OUTLINE, 3)
    line(d, [(40, 130), (90, 130)], (150, 70, 40, 255), 3)
    return fin(im, w, h)


def prop_lotus():
    w, h = 170, 120
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    ell(d, (10, 84, 160, 116), (50, 120, 70, 255), (30, 80, 44, 255), 3)
    for ang in (-62, -36, 36, 62):
        cx = 85 + ang * 0.9
        poly(d, [(85, 94), (cx - 16, 52), (cx, 18), (cx + 16, 52)], (244, 150, 180, 255), (150, 60, 90, 255))
    for ang in (-20, 20):
        cx = 85 + ang * 1.0
        poly(d, [(85, 94), (cx - 15, 46), (cx, 6), (cx + 15, 46)], (250, 176, 200, 255), (150, 60, 90, 255))
    poly(d, [(85, 94), (68, 40), (85, 0), (102, 40)], (255, 206, 222, 255), (150, 60, 90, 255))
    ell(d, (76, 60, 94, 74), (250, 200, 70, 255))
    return fin(im, w, h)


def prop_kalash():
    w, h = 120, 170
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    for ang in (-40, -20, 0, 20, 40):
        x2 = 60 + 46 * math.sin(math.radians(ang))
        y2 = 52 - 38 * math.cos(math.radians(ang))
        poly(d, [(60, 54), (x2 - 8, y2 + 10), (x2, y2 - 6), (x2 + 8, y2 + 10)], (56, 130, 62, 255), (30, 80, 40, 255))
    ell(d, (38, 20, 82, 62), (150, 100, 52, 255), OUTLINE, 3)
    line(d, [(46, 30), (74, 52)], (120, 76, 36, 255), 3)
    poly(d, [(36, 62), (84, 62), (104, 116), (84, 160), (36, 160), (16, 116)], (222, 168, 54, 255), OUTLINE)
    rrect(d, (30, 58, 90, 72), 5, (240, 196, 80, 255), OUTLINE, 3)
    line(d, [(26, 112), (94, 112)], (176, 60, 50, 255), 6)
    line(d, [(30, 128), (90, 128)], (176, 60, 50, 255), 4)
    ell(d, (48, 82, 72, 106), (188, 40, 40, 255))
    return fin(im, w, h)


def prop_brass_thali():
    w, h = 200, 90
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    ell(d, (6, 30, 194, 84), (190, 130, 40, 255), OUTLINE, 3)
    ell(d, (20, 38, 180, 76), (232, 176, 64, 255))
    for i in range(9):
        x = 40 + i * 15
        ell(d, (x - 9, 36, x + 9, 54), (255, 150, 30, 255), (190, 90, 10, 255), 1)
    for i in range(5):
        x = 56 + i * 20
        ell(d, (x - 8, 52, x + 8, 66), (255, 196, 40, 255), (200, 130, 10, 255), 1)
    ell(d, (84, 14, 116, 46), (214, 104, 54, 255), OUTLINE, 2)
    ell(d, (94, 0, 106, 24), (255, 190, 60, 240))
    return fin(im, w, h)


def prop_palm_manuscript():
    w, h = 220, 90
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    for i in range(3):
        y = 8 + i * 25
        rrect(d, (8, y, 212, y + 22), 6, (226, 196, 128, 255), OUTLINE, 2)
        for k in range(14):
            line(d, [(20 + k * 13, y + 8), (28 + k * 13, y + 8)], (110, 70, 36, 255), 2)
            line(d, [(20 + k * 13, y + 14), (30 + k * 13, y + 14)], (110, 70, 36, 255), 2)
    line(d, [(60, 4), (60, 86)], (180, 40, 40, 255), 4)
    line(d, [(160, 4), (160, 86)], (180, 40, 40, 255), 4)
    return fin(im, w, h)


def prop_honey_pot():
    w, h = 120, 130
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    line(d, [(86, 4), (70, 56)], (140, 96, 50, 255), 6)
    ell(d, (80, 0, 96, 12), (250, 190, 40, 255))
    poly(d, [(24, 40), (96, 40), (110, 84), (92, 124), (28, 124), (10, 84)], (190, 100, 56, 255), OUTLINE)
    ell(d, (20, 32, 100, 52), (250, 190, 40, 255), OUTLINE, 3)
    line(d, [(34, 52), (34, 74)], (250, 190, 40, 255), 7)
    line(d, [(60, 52), (60, 66)], (250, 190, 40, 255), 6)
    line(d, [(26, 96), (94, 96)], (240, 200, 90, 255), 4)
    return fin(im, w, h)


def prop_neem_branch():
    w, h = 160, 190
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    cx0 = 80
    line(d, [(cx0 + 2, 186), (cx0, 10)], (96, 66, 36, 255), 5)
    for i in range(7):
        y = 160 - i * 22
        for side in (-1, 1):
            ex, ey = cx0 + side * 34, y - 14
            line(d, [(cx0, y), (ex, ey)], (96, 66, 36, 255), 3)
            poly(d, [(ex, ey), (ex + side * 14, ey - 18), (ex + side * 28, ey - 6), (ex + side * 16, ey + 10)],
                 (70, 150, 74, 255), (36, 96, 40, 255))
    poly(d, [(cx0, 14), (cx0 - 10, 0), (cx0 + 10, 0)], (80, 164, 80, 255))
    return fin(im, w, h)


def prop_turmeric_roots():
    w, h = 164, 84
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    for (x, y) in ((16, 40), (44, 26), (70, 44), (96, 30)):
        rrect(d, (x, y, x + 56, y + 26), 12, (232, 150, 30, 255), (150, 84, 14, 255), 2)
        for k in range(1, 4):
            line(d, [(x + k * 13, y + 3), (x + k * 13 + 2, y + 23)], (180, 106, 20, 255), 2)
    return fin(im, w, h)


def prop_mala_beads():
    w, h = 100, 170
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    line(d, [(12, 18), (50, 0), (88, 18)], (190, 150, 60, 255), 2)
    for k in range(18):
        t = k / 17
        ang = math.pi * t  # U-shaped hanging loop
        x = 50 - 38 * math.cos(ang)
        y = 20 + 86 * math.sin(ang)
        ell(d, (x - 7, y - 7, x + 7, y + 7), (130, 78, 40, 255), OUTLINE, 1)
        ell(d, (x - 3, y - 4, x, y - 1), (200, 150, 90, 220))
    ell(d, (42, 112, 58, 128), (190, 40, 40, 255), OUTLINE, 2)
    for i in range(3):
        line(d, [(50, 128), (44 + i * 6, 156)], (190, 40, 40, 255), 3)
    return fin(im, w, h)


def prop_hanging_bell():
    w, h = 80, 160
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    line(d, [(40, 0), (40, 50)], (180, 130, 50, 255), 4)
    poly(d, [(14, 118), (66, 118), (58, 70), (50, 54), (30, 54), (22, 70)], (224, 168, 52, 255), OUTLINE)
    ell(d, (28, 46, 52, 62), (240, 190, 70, 255), OUTLINE, 2)
    rrect(d, (10, 112, 70, 126), 6, (240, 190, 70, 255), OUTLINE, 3)
    ell(d, (34, 120, 46, 134), (150, 96, 40, 255), OUTLINE, 2)
    line(d, [(24, 88), (56, 88)], (176, 120, 36, 255), 3)
    return fin(im, w, h)


def prop_ginger_root():
    w, h = 130, 90
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    rrect(d, (14, 34, 106, 62), 13, (214, 170, 100, 255), (130, 90, 44, 255), 3)
    rrect(d, (22, 12, 52, 44), 12, (214, 170, 100, 255), (130, 90, 44, 255), 3)
    rrect(d, (66, 8, 98, 44), 12, (214, 170, 100, 255), (130, 90, 44, 255), 3)
    rrect(d, (84, 52, 122, 80), 12, (214, 170, 100, 255), (130, 90, 44, 255), 3)
    for x in (34, 54, 74, 94):
        line(d, [(x, 40), (x + 2, 58)], (160, 116, 60, 255), 2)
    return fin(im, w, h)


def prop_diya_pair():
    w, h = 180, 80
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    for cx in (50, 130):
        poly(d, [(cx - 34, 44), (cx + 34, 44), (cx + 22, 74), (cx - 22, 74)], (196, 104, 56, 255), OUTLINE)
        ell(d, (cx - 36, 38, cx + 36, 54), (214, 120, 66, 255), OUTLINE, 2)
        ell(d, (cx - 8, 6, cx + 8, 40), (255, 176, 40, 235))
        ell(d, (cx - 4, 16, cx + 4, 38), (255, 236, 140, 255))
    return fin(im, w, h)


def prop_stool():
    w, h = 130, 110
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    rrect(d, (8, 18, 122, 44), 10, (150, 96, 50, 255), OUTLINE, 3)
    for x in (22, 98):
        line(d, [(x, 44), (x - 6, 104)], (120, 74, 36, 255), 9)
    line(d, [(26, 82), (98, 82)], (120, 74, 36, 255), 6)
    rrect(d, (30, 4, 100, 22), 6, (176, 56, 52, 255), OUTLINE, 2)
    return fin(im, w, h)


# =========================================================================
# DECOR
# =========================================================================
def decor_rangoli(size=220):
    c = size * SS
    im = Image.new("RGBA", (c, c), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = cy = c // 2
    cols = [(236, 72, 80), (255, 170, 30), (250, 232, 120), (70, 170, 120), (90, 140, 230), (240, 120, 190)]
    for ring, (rad, n) in enumerate(((0.39, 16), (0.28, 12), (0.17, 8))):
        for k in range(n):
            a = 2 * math.pi * k / n
            px, py = cx + c * rad * math.cos(a), cy + c * rad * math.sin(a)
            pr = c * (0.066 - ring * 0.01)
            d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(*cols[(k + ring) % len(cols)], 215))
            x2, y2 = cx + c * (rad - 0.09) * math.cos(a), cy + c * (rad - 0.09) * math.sin(a)
            d.line([(px, py), (x2, y2)], fill=(255, 255, 255, 150), width=SS * 2)
    d.ellipse([cx - c * 0.07, cy - c * 0.07, cx + c * 0.07, cy + c * 0.07], fill=(255, 250, 220, 235))
    d.ellipse([cx - c * 0.49, cy - c * 0.49, cx + c * 0.49, cy + c * 0.49], outline=(255, 235, 190, 170), width=SS * 3)
    return fin(im, size, size)


def decor_lotus_divider():
    w, h = 420, 70
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    gold = (240, 196, 90, 235)
    line(d, [(8, 40), (150, 40)], gold, 3)
    line(d, [(270, 40), (412, 40)], gold, 3)
    for ang, hh in ((-40, 38), (40, 38), (-20, 52), (20, 52)):
        cx = 210 + ang * 1.6
        poly(d, [(210, 62), (cx - 14, 36), (cx, 62 - hh - 4), (cx + 14, 36)], (244, 150, 180, 245), (150, 60, 90, 255))
    poly(d, [(210, 62), (196, 34), (210, 4), (224, 34)], (255, 206, 222, 255), (150, 60, 90, 255))
    for x in (150, 270):
        ell(d, (x - 6, 34, x + 6, 46), gold)
    return fin(im, w, h)


def decor_paisley_border():
    w, h = W, 46
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    gold = (232, 184, 76, 210)
    line(d, [(0, 23), (w, 23)], (232, 184, 76, 120), 2)
    for x in range(30, w, 70):
        ell(d, (x - 14, 8, x + 14, 38), gold)
        ell(d, (x - 8, 14, x + 8, 32), (130, 40, 40, 235))
        ell(d, (x - 3, 20, x + 3, 26), gold)
        poly(d, [(x + 10, 10), (x + 26, 4), (x + 18, 18)], gold)
    return fin(im, w, h)


def decor_corner_vine():
    w = h = 150
    im = canvas(w, h)
    d = ImageDraw.Draw(im)
    pts = [(8, 8), (30, 40), (44, 80), (80, 112), (140, 128)]
    line(d, pts, (70, 140, 70, 235), 5)
    for (x, y) in pts[1:]:
        ell(d, (x - 14, y - 7, x + 14, y + 7), (90, 170, 80, 240), (40, 100, 44, 255), 1)
    pts2 = [(8, 8), (40, 30), (80, 44), (112, 80), (128, 140)]
    line(d, pts2, (70, 140, 70, 235), 5)
    for (x, y) in pts2[1:]:
        ell(d, (x - 7, y - 14, x + 7, y + 14), (90, 170, 80, 240), (40, 100, 44, 255), 1)
    for (x, y) in ((24, 24), (60, 70)):
        for k in range(5):
            a = k * 2 * math.pi / 5
            ell(d, (x + 8 * math.cos(a) - 5, y + 8 * math.sin(a) - 5, x + 8 * math.cos(a) + 5, y + 8 * math.sin(a) + 5),
                (255, 196, 60, 255))
        ell(d, (x - 3, y - 3, x + 3, y + 3), (190, 80, 30, 255))
    return fin(im, w, h)


def decor_marigold_string():
    w, h = W, 130
    c = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(c)
    n = 36
    for k in range(n + 1):
        t = k / n
        x = t * w
        y = 22 + 40 * math.sin(math.pi * t * 3) ** 2 * 0.9
        col = (255, 150, 20) if k % 3 else (255, 196, 40)
        for a in range(8):
            ang = a * math.pi / 4
            px, py = x + 7 * math.cos(ang), y + 7 * math.sin(ang)
            d.ellipse([(px - 6) * SS, (py - 6) * SS, (px + 6) * SS, (py + 6) * SS], fill=(*col, 255))
        d.ellipse([(x - 5) * SS, (y - 5) * SS, (x + 5) * SS, (y + 5) * SS], fill=(190, 80, 10, 255))
        if k % 6 == 0:
            d.line([(x * SS, y * SS), (x * SS, (y + 36) * SS)], fill=(60, 130, 60, 255), width=3 * SS)
            d.ellipse([(x - 8) * SS, (y + 30) * SS, (x + 8) * SS, (y + 48) * SS], fill=(74, 150, 70, 255))
    return fin(c, w, h)


# =========================================================================
# DRIFTING EFFECTS (tileable vertically; the animator scrolls them)
# =========================================================================
def _wrap_draw(draw_fn, x, y, h):
    for dy in (-h, 0, h):
        draw_fn(x, y + dy)


def effect_petals_drift(seed=1, colors=((255, 150, 190), (255, 190, 120), (255, 120, 140)), n=22):
    random.seed(seed)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for _ in range(n):
        x, y = random.randint(20, W - 20), random.randint(0, H)
        r = random.randint(9, 17)
        col = random.choice(colors)
        a = random.uniform(0, math.pi)

        def petal(px, py, r=r, col=col, a=a):
            pts = []
            for k in range(14):
                t = k / 13 * 2 * math.pi
                ex, ey = r * math.cos(t), r * 0.55 * math.sin(t)
                pts.append((px + ex * math.cos(a) - ey * math.sin(a), py + ex * math.sin(a) + ey * math.cos(a)))
            d.polygon(pts, fill=(*col, 205))
        _wrap_draw(petal, x, y, H)
    return im.filter(ImageFilter.GaussianBlur(0.7))


def effect_leaves_drift(seed=2, n=16):
    random.seed(seed)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for _ in range(n):
        x, y = random.randint(20, W - 20), random.randint(0, H)
        r = random.randint(14, 22)
        a = random.uniform(0, math.pi)
        col = random.choice(((90, 170, 80), (130, 190, 90), (60, 140, 70)))

        def leaf(px, py, r=r, a=a, col=col):
            tip = (px + r * 1.5 * math.cos(a), py + r * 1.5 * math.sin(a))
            tail = (px - r * 1.5 * math.cos(a), py - r * 1.5 * math.sin(a))
            nx, ny = -math.sin(a) * r * 0.7, math.cos(a) * r * 0.7
            d.polygon([tail, (px + nx, py + ny), tip, (px - nx, py - ny)], fill=(*col, 200))
            d.line([tail, tip], fill=(40, 100, 44, 200), width=2)
        _wrap_draw(leaf, x, y, H)
    return im.filter(ImageFilter.GaussianBlur(0.6))


def effect_fireflies_drift(seed=3, n=30):
    random.seed(seed)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for _ in range(n):
        x, y = random.randint(20, W - 20), random.randint(0, H)
        r = random.randint(3, 6)
        for dy in (-H, 0, H):
            g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            gd = ImageDraw.Draw(g)
            gd.ellipse([x - r * 4, y + dy - r * 4, x + r * 4, y + dy + r * 4], fill=(255, 220, 90, 60))
            g = g.filter(ImageFilter.GaussianBlur(r * 1.6))
            im = Image.alpha_composite(im, g)
            cd = ImageDraw.Draw(im)
            cd.ellipse([x - r, y + dy - r, x + r, y + dy + r], fill=(255, 246, 170, 255))
    return im


def effect_sparkle_drift(seed=5, n=40):
    random.seed(seed)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for _ in range(n):
        x, y = random.randint(20, W - 20), random.randint(0, H)
        r = random.randint(5, 11)

        def star(px, py, r=r):
            d.line([(px - r, py), (px + r, py)], fill=(255, 240, 170, 210), width=2)
            d.line([(px, py - r), (px, py + r)], fill=(255, 240, 170, 210), width=2)
            d.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(255, 255, 230, 255))
        _wrap_draw(star, x, y, H)
    return im.filter(ImageFilter.GaussianBlur(0.5))


# =========================================================================
def main():
    print("Backgrounds...")
    for name, fn in (("gurukul_warm", bg_gurukul_warm), ("gurukul_evening", bg_gurukul_evening),
                     ("gurukul_morning", bg_gurukul_morning), ("gurukul_garden", bg_gurukul_garden),
                     ("gurukul_sunset", bg_gurukul_sunset), ("gurukul_night", bg_gurukul_night),
                     ("herb_shop", bg_herb_shop), ("temple_hall", bg_temple_hall)):
        fn().save(BG / f"{name}.png")
        print(f"  {name}.png")

    print("Props...")
    for name, fn in (("herb_jar", prop_herb_jar), ("tulsi_pot", prop_tulsi_pot), ("lotus", prop_lotus),
                     ("kalash", prop_kalash), ("brass_thali", prop_brass_thali),
                     ("palm_manuscript", prop_palm_manuscript), ("honey_pot", prop_honey_pot),
                     ("neem_branch", prop_neem_branch), ("turmeric_roots", prop_turmeric_roots),
                     ("mala_beads", prop_mala_beads), ("hanging_bell", prop_hanging_bell),
                     ("ginger_root", prop_ginger_root), ("diya_pair", prop_diya_pair), ("stool", prop_stool)):
        fn().save(PROPS / f"{name}.png")
        print(f"  {name}.png")

    print("Decor...")
    decor_rangoli().save(DECOR / "rangoli.png")
    decor_rangoli(150).transpose(Image.FLIP_LEFT_RIGHT).save(DECOR / "rangoli_sm.png")
    decor_lotus_divider().save(DECOR / "lotus_divider.png")
    decor_paisley_border().save(DECOR / "paisley_border.png")
    decor_corner_vine().save(DECOR / "corner_vine.png")
    decor_corner_vine().transpose(Image.FLIP_LEFT_RIGHT).save(DECOR / "corner_vine_r.png")
    decor_marigold_string().save(DECOR / "marigold_string.png")

    print("Drifting effects...")
    effect_petals_drift(1).save(EFFECTS / "petals_drift.png")
    effect_petals_drift(7, colors=((255, 255, 255), (255, 236, 240), (255, 222, 200)), n=26).save(EFFECTS / "petals_white_drift.png")
    effect_leaves_drift().save(EFFECTS / "leaves_drift.png")
    effect_fireflies_drift().save(EFFECTS / "fireflies_drift.png")
    effect_sparkle_drift().save(EFFECTS / "sparkle_drift.png")
    print("Done.")


if __name__ == "__main__":
    main()
