"""Premium 2D character rig – procedural sprites with better anatomy, brows, and hands.

Every part is drawn once at 3x size, shrunk with LANCZOS and saved as PNG sprites.
Run `python characters.py` to (re)generate all sprites.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).parent / "assets" / "characters"
SS = 3  # supersampling factor

SKIN_TONES = {
    "vaid": (222, 168, 120),
    "boy": (205, 150, 105),
    "girl": (232, 180, 135),
    "boy2": (190, 135, 95),
}
OUTLINE = (58, 36, 24, 255)


def _canvas(w, h):
    return Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))


def _fin(img, w, h):
    return img.resize((w, h), Image.LANCZOS)


def _s(v):
    return [int(x * SS) for x in v]


def _ell(d, box, fill, outline=None, width=0):
    d.ellipse(_s(box), fill=fill, outline=outline, width=width * SS)


def _rrect(d, box, r, fill, outline=None, width=0):
    d.rounded_rectangle(_s(box), radius=r * SS, fill=fill, outline=outline, width=width * SS)


def _poly(d, pts, fill, outline=None):
    d.polygon([(int(x * SS), int(y * SS)) for x, y in pts], fill=fill, outline=outline)


def _line(d, pts, fill, width):
    d.line([(int(x * SS), int(y * SS)) for x, y in pts], fill=fill, width=int(width * SS), joint="curve")


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c[:3]) + (255,)


# ---------------------------------------------------------------------------
# Sprite definitions
# ---------------------------------------------------------------------------
HEAD_W, HEAD_H = 260, 300


def head_sprite(kind: str, skin, hair, beard=False):
    """Head without eyes, mouth or brows (those are separate animated sprites)."""
    w, h = HEAD_W, HEAD_H
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    # ears
    _ell(d, (14, 150, 52, 205), skin, OUTLINE, 3)
    _ell(d, (208, 150, 246, 205), skin, OUTLINE, 3)
    if kind == "vaid" and beard:
        _ell(d, (22, 40, 238, 290), (236, 236, 232, 255), OUTLINE, 3)
    # face
    _ell(d, (32, 40, 228, 285), skin, OUTLINE, 4)
    if beard:
        white = (240, 240, 236, 255)
        _poly(d, [(40, 170), (70, 215), (95, 262), (130, 292), (165, 262), (190, 215), (220, 170),
                  (222, 215), (195, 275), (130, 300), (65, 275), (38, 215)], white, OUTLINE)
        _ell(d, (78, 178, 182, 208), white, None)  # moustache
        _ell(d, (88, 186, 172, 204), skin, None)   # opening for mouth
        _ell(d, (60, 170, 130, 196), white, OUTLINE, 2)
        _ell(d, (130, 170, 200, 196), white, OUTLINE, 2)
    # hair / headgear
    if kind == "vaid":
        _poly(d, [(36, 120), (50, 55), (130, 22), (210, 55), (224, 120), (206, 90), (130, 66), (54, 90)],
              (240, 240, 236, 255), OUTLINE)
        _rrect(d, (40, 30, 220, 82), 26, (238, 130, 36, 255), OUTLINE, 3)
        _ell(d, (110, 36, 150, 70), (250, 190, 70, 255), OUTLINE, 2)
    elif kind == "girl":
        _ell(d, (24, 24, 236, 170), hair, OUTLINE, 3)
        _rrect(d, (22, 90, 60, 260), 18, hair, OUTLINE, 3)
        _rrect(d, (200, 90, 238, 260), 18, hair, OUTLINE, 3)
        _ell(d, (44, 72, 216, 282), skin, OUTLINE, 3)
        _poly(d, [(48, 100), (130, 60), (212, 100), (200, 118), (130, 88), (60, 118)], hair)
        _ell(d, (120, 90, 140, 108), (230, 60, 90, 255))  # bindi
    else:
        _ell(d, (30, 18, 230, 150), hair, OUTLINE, 3)
        _poly(d, [(34, 110), (60, 92), (130, 70), (200, 92), (226, 110), (226, 70), (130, 28), (34, 70)], hair)
        if kind == "boy":
            _ell(d, (118, 96, 142, 112), (200, 50, 50, 255))
    if kind == "vaid":
        _rrect(d, (122, 92, 138, 138), 6, (190, 40, 40, 255))
        _rrect(d, (100, 100, 160, 106), 3, (250, 245, 235, 255))
    return _fin(im, w, h)


def eyes_sprite(open_=True, w=170, h=60, brow_raise=0, glasses=False, look_x=0):
    """look_x: -1 left … 0 center … +1 right (pupil offset)."""
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    pupil_shift = int(look_x * 7)
    for cx in (38, 132):
        if open_:
            _ell(d, (cx - 24, 14, cx + 24, 52), (255, 255, 255, 255), OUTLINE, 3)
            # iris
            _ell(d, (cx - 11 + pupil_shift, 20, cx + 11 + pupil_shift, 46), (50, 30, 20, 255))
            # highlight
            _ell(d, (cx - 4 + pupil_shift, 24, cx + 2 + pupil_shift, 30), (255, 255, 255, 255))
        else:
            _line(d, [(cx - 22, 34), (cx, 42), (cx + 22, 34)], OUTLINE, 5)
        by = 6 - brow_raise
        _line(d, [(cx - 26, by + 8), (cx, by), (cx + 26, by + 8)], (70, 50, 40, 255), 6)
    if glasses:
        for cx in (38, 132):
            _ell(d, (cx - 30, 10, cx + 30, 56), None, (60, 40, 30, 255), 4)
        _line(d, [(68, 32), (102, 32)], (60, 40, 30, 255), 4)
    return _fin(im, w, h)


def brows_sprite(raise_amt=0, w=170, h=40):
    """Independent brow layer. raise_amt 0=neutral, positive=raised, negative=furrowed."""
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    base_y = 22 - raise_amt
    for cx in (38, 132):
        # thicker, more expressive brow
        _line(d, [(cx - 28, base_y + 6), (cx - 8, base_y - 2), (cx + 8, base_y - 2), (cx + 28, base_y + 6)],
              (55, 38, 28, 255), 7)
    return _fin(im, w, h)


MOUTH_W, MOUTH_H = 90, 70


def mouth_sprite(state: int, mustache=False):
    """Expanded visemes:
    0 closed, 1 small, 2 medium, 3 wide, 4 O-surprise, 5 smile, 6 ee (wide flat), 7 oo (round small)
    """
    w, h = MOUTH_W, MOUTH_H
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    lip = (150, 60, 60, 255)
    inside = (90, 20, 30, 255)
    cx = w / 2
    if state == 0:
        _line(d, [(cx - 22, 28), (cx, 34), (cx + 22, 28)], lip, 6)
    elif state == 5:
        _line(d, [(cx - 26, 24), (cx - 10, 38), (cx + 10, 38), (cx + 26, 24)], lip, 6)
    elif state == 4:
        _ell(d, (cx - 15, 14, cx + 15, 58), inside, lip, 5)
        _ell(d, (cx - 9, 36, cx + 9, 54), (210, 90, 100, 255))
    elif state == 6:  # ee – wide flat
        _ell(d, (cx - 32, 26, cx + 32, 42), inside, lip, 4)
        _rrect(d, (cx - 26, 28, cx + 26, 34), 2, (250, 250, 245, 255))
    elif state == 7:  # oo – small round
        _ell(d, (cx - 12, 18, cx + 12, 52), inside, lip, 5)
        _ell(d, (cx - 7, 34, cx + 7, 48), (210, 90, 100, 255))
    else:
        hh = {1: 14, 2: 28, 3: 44}.get(state, 28)
        ww = {1: 24, 2: 30, 3: 34}.get(state, 30)
        _ell(d, (cx - ww, 22, cx + ww, 22 + hh), inside, lip, 4)
        if state >= 2:
            _rrect(d, (cx - ww + 8, 24, cx + ww - 8, 32), 3, (250, 250, 245, 255))
            _ell(d, (cx - 14, 22 + hh - 16, cx + 14, 22 + hh - 2), (215, 95, 105, 255))
    return _fin(im, w, h)


def torso_sprite(kind: str, cloth, accent, w=320, h=360):
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    _rrect(d, (62, 10, 258, h - 4), 52, cloth, OUTLINE, 4)
    # simple shading – darker right side
    shade_layer = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade_layer)
    sd.rectangle(_s([180, 10, 258, h - 4]), fill=(0, 0, 0, 35))
    im = Image.alpha_composite(im, shade_layer)
    d = ImageDraw.Draw(im)

    if kind == "vaid":
        _poly(d, [(62, 40), (110, 10), (140, 10), (258, 250), (258, 330), (220, 346)], accent, OUTLINE)
        _line(d, [(160, 20), (150, 340)], shade(cloth, 0.8), 3)
        _line(d, [(190, 30), (180, 330)], shade(cloth, 0.85), 2)
    else:
        # collar / neckline
        _ell(d, (120, 0, 200, 50), shade(cloth, 0.85), OUTLINE, 2)
        if kind == "girl":
            # simple necklace
            _ell(d, (140, 40, 180, 70), (250, 200, 80, 255), OUTLINE, 2)
            _ell(d, (152, 52, 168, 68), (230, 60, 90, 255))
    return _fin(im, w, h)


def legs_sprite(cloth, sitting=True, w=280, h=220):
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    if sitting:
        # seated pose – thighs + lower legs folded
        _rrect(d, (20, 20, 130, 110), 30, cloth, OUTLINE, 3)
        _rrect(d, (150, 20, 260, 110), 30, cloth, OUTLINE, 3)
        _rrect(d, (30, 90, 120, 200), 24, cloth, OUTLINE, 3)
        _rrect(d, (160, 90, 250, 200), 24, cloth, OUTLINE, 3)
        # feet
        _ell(d, (25, 175, 115, 215), (80, 50, 30, 255), OUTLINE, 2)
        _ell(d, (165, 175, 255, 215), (80, 50, 30, 255), OUTLINE, 2)
    else:
        # standing – dhoti style
        _poly(d, [(40, 10), (100, 10), (120, 200), (20, 200)], cloth, OUTLINE)
        _poly(d, [(160, 10), (220, 10), (240, 200), (140, 200)], cloth, OUTLINE)
        _ell(d, (30, 180, 110, 215), (80, 50, 30, 255), OUTLINE, 2)
        _ell(d, (150, 180, 230, 215), (80, 50, 30, 255), OUTLINE, 2)
    return _fin(im, w, h)


def arm_sprite(cloth, skin, w=90, h=160):
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    # upper arm
    _rrect(d, (18, 10, 72, 140), 28, cloth, OUTLINE, 3)
    return _fin(im, w, h)


def forearm_sprite(skin, cloth, hand="open", w=120, h=130):
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    # forearm
    _rrect(d, (35, 8, 85, 70), 22, cloth, OUTLINE, 3)
    cx, hy = 60, 68

    if hand == "open":
        # better palm + fingers
        _ell(d, (cx - 28, hy, cx + 28, hy + 52), skin, OUTLINE, 3)
        for i, ox in enumerate((-22, -8, 6, 20)):
            length = 62 if i in (1, 2) else 54
            _rrect(d, (cx + ox - 5, hy + 35, cx + ox + 10, hy + length), 7, skin, OUTLINE, 2)
        # thumb
        _rrect(d, (cx - 42, hy + 12, cx - 18, hy + 42), 9, skin, OUTLINE, 2)
    elif hand == "point":
        _ell(d, (cx - 24, hy, cx + 24, hy + 46), skin, OUTLINE, 3)
        _rrect(d, (cx - 8, hy + 30, cx + 8, hy + 78), 7, skin, OUTLINE, 2)  # index
        for ox in (-20, 12, 24):
            _rrect(d, (cx + ox - 5, hy + 32, cx + ox + 8, hy + 55), 6, skin, OUTLINE, 2)
        _rrect(d, (cx - 40, hy + 14, cx - 18, hy + 40), 8, skin, OUTLINE, 2)
    elif hand == "fist":
        _ell(d, (cx - 26, hy + 4, cx + 26, hy + 56), skin, OUTLINE, 3)
        _rrect(d, (cx - 22, hy + 8, cx + 22, hy + 38), 10, shade(skin, 0.92), OUTLINE, 2)
        _rrect(d, (cx - 38, hy + 18, cx - 16, hy + 42), 8, skin, OUTLINE, 2)
    elif hand == "pen":
        _ell(d, (cx - 22, hy, cx + 22, hy + 48), skin, OUTLINE, 3)
        _rrect(d, (cx - 6, hy + 28, cx + 6, hy + 58), 5, skin, OUTLINE, 2)
        # pen
        _rrect(d, (cx + 4, hy + 20, cx + 12, hy + 78), 3, (40, 40, 50, 255), OUTLINE, 1)
        _ell(d, (cx + 3, hy + 74, cx + 13, hy + 86), (180, 40, 40, 255))
    return _fin(im, w, h)


def notebook_sprite(w=150, h=110):
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    _rrect(d, (6, 6, w - 6, h - 6), 8, (250, 244, 225, 255), OUTLINE, 3)
    for y in (30, 52, 74):
        _line(d, [(22, y), (w - 22, y)], (140, 160, 200, 255), 3)
    return _fin(im, w, h)


# ---------------------------------------------------------------------------
CAST = {
    "vaid": dict(kind="vaid", skin=SKIN_TONES["vaid"], hair=(240, 240, 236, 255), beard=True,
                 cloth=(247, 244, 235, 255), accent=(238, 130, 36, 255), glasses=True, standing=True),
    "chhatra": dict(kind="boy", skin=SKIN_TONES["boy"], hair=(30, 22, 20, 255), beard=False,
                    cloth=(66, 140, 200, 255), accent=(250, 200, 60, 255), glasses=False, standing=False),
    "chhatri": dict(kind="girl", skin=SKIN_TONES["girl"], hair=(28, 18, 22, 255), beard=False,
                    cloth=(214, 78, 120, 255), accent=(250, 215, 90, 255), glasses=False, standing=False),
    "chhatra2": dict(kind="boy", skin=SKIN_TONES["boy2"], hair=(50, 30, 20, 255), beard=False,
                     cloth=(88, 170, 110, 255), accent=(250, 200, 60, 255), glasses=False, standing=False),
}


# 6 rotating Patient archetypes (5th character for Vyadhi Mini-Clinic Case Studies)
PATIENTS = {
    "patient_0": dict(kind="boy", skin=(212, 165, 128, 255), hair=(32, 24, 20, 255), beard=False,
                      cloth=(46, 125, 130, 255), accent=(235, 198, 110, 255), glasses=False, standing=True),
    "patient_1": dict(kind="boy", skin=(188, 136, 98, 255), hair=(48, 40, 38, 255), beard=True,
                      cloth=(168, 92, 54, 255), accent=(242, 212, 140, 255), glasses=True, standing=True),
    "patient_2": dict(kind="girl", skin=(214, 166, 126, 255), hair=(28, 20, 22, 255), beard=False,
                      cloth=(142, 46, 78, 255), accent=(248, 208, 92, 255), glasses=False, standing=True),
    "patient_3": dict(kind="vaid", skin=(202, 152, 116, 255), hair=(232, 232, 226, 255), beard=True,
                      cloth=(116, 124, 88, 255), accent=(235, 220, 185, 255), glasses=True, standing=True),
    "patient_4": dict(kind="girl", skin=(222, 178, 142, 255), hair=(40, 26, 22, 255), beard=False,
                      cloth=(108, 76, 152, 255), accent=(245, 214, 125, 255), glasses=False, standing=True),
    "patient_5": dict(kind="boy", skin=(196, 146, 108, 255), hair=(26, 22, 20, 255), beard=True,
                      cloth=(188, 142, 48, 255), accent=(250, 238, 200, 255), glasses=False, standing=True),
}


def build_all(out: Path = OUT) -> None:
    out.mkdir(parents=True, exist_ok=True)
    roster = {**CAST, **PATIENTS}
    for name, c in roster.items():
        head_sprite(c["kind"], c["skin"], c["hair"], c["beard"]).save(out / f"{name}_head.png")
        # eyes with slight look variants (center is default)
        eyes_sprite(True, glasses=c["glasses"], look_x=0).save(out / f"{name}_eyes_open.png")
        eyes_sprite(False, glasses=c["glasses"]).save(out / f"{name}_eyes_closed.png")
        eyes_sprite(True, brow_raise=10, glasses=c["glasses"]).save(out / f"{name}_eyes_wow.png")
        # independent brows
        brows_sprite(0).save(out / f"{name}_brows_neutral.png")
        brows_sprite(8).save(out / f"{name}_brows_raised.png")
        brows_sprite(-4).save(out / f"{name}_brows_furrow.png")
        # expanded mouths
        for st in range(8):
            mouth_sprite(st).save(out / f"{name}_mouth_{st}.png")
        torso_sprite(c["kind"], c["cloth"], c["accent"]).save(out / f"{name}_torso.png")
        arm_sprite(c["cloth"], c["skin"]).save(out / f"{name}_arm.png")
        for hand in ("open", "point", "fist", "pen"):
            forearm_sprite(c["skin"], c["cloth"], hand=hand).save(out / f"{name}_fore_{hand}.png")
        legs_sprite(shade(c["cloth"], 0.9) if c["kind"] != "vaid" else (250, 248, 240, 255),
                    sitting=not c["standing"]).save(out / f"{name}_legs.png")
    notebook_sprite().save(out / "notebook.png")
    print(f"Saved premium character sprites to {out}")


if __name__ == "__main__":
    build_all()
