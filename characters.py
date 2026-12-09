"""2D character rig drawn in code (no AI needed, so mouth and hands always animate correctly).

Every part is drawn once at 3x size, shrunk with LANCZOS (smooth edges) and saved as a PNG sprite in
assets/characters/. main.py/animator.py load those sprites and move them every frame.
Run `python characters.py` to (re)generate all sprites.
"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).parent / "assets" / "characters"
SS = 3  # supersampling factor

SKIN_TONES = {"vaid": (222, 168, 120), "boy": (205, 150, 105), "girl": (232, 180, 135), "boy2": (190, 135, 95)}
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
# Sprite definitions. Sizes are the final pixel sizes (before main-scene scaling).
# ---------------------------------------------------------------------------
HEAD_W, HEAD_H = 260, 300


def head_sprite(kind: str, skin, hair, beard=False):
    """Head without eyes and mouth (those are separate, animated sprites)."""
    w, h = HEAD_W, HEAD_H
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    # ears
    _ell(d, (14, 150, 52, 205), skin, OUTLINE, 3)
    _ell(d, (208, 150, 246, 205), skin, OUTLINE, 3)
    if kind == "vaid":
        # long white hair behind + beard
        _ell(d, (22, 40, 238, 290), (236, 236, 232, 255), OUTLINE, 3) if beard else None
    # face
    _ell(d, (32, 40, 228, 285), skin, OUTLINE, 4)
    if beard:
        white = (240, 240, 236, 255)
        # beard wraps jaw, leaves a space for the mouth sprite
        _poly(d, [(40, 170), (70, 215), (95, 262), (130, 292), (165, 262), (190, 215), (220, 170),
                  (222, 215), (195, 275), (130, 300), (65, 275), (38, 215)], white, OUTLINE)
        _ell(d, (78, 178, 182, 208), white, None)  # moustache
        _ell(d, (88, 186, 172, 204), skin, None)  # opening where the mouth lives
        _ell(d, (60, 170, 130, 196), white, OUTLINE, 2)
        _ell(d, (130, 170, 200, 196), white, OUTLINE, 2)
    # hair / headgear
    if kind == "vaid":
        _poly(d, [(36, 120), (50, 55), (130, 22), (210, 55), (224, 120), (206, 90), (130, 66), (54, 90)],
              (240, 240, 236, 255), OUTLINE)
        # saffron pagdi band
        _rrect(d, (40, 30, 220, 82), 26, (238, 130, 36, 255), OUTLINE, 3)
        _ell(d, (110, 36, 150, 70), (250, 190, 70, 255), OUTLINE, 2)
    elif kind == "girl":
        _ell(d, (24, 24, 236, 170), hair, OUTLINE, 3)  # hair top
        _rrect(d, (22, 90, 60, 260), 18, hair, OUTLINE, 3)  # side hair left
        _rrect(d, (200, 90, 238, 260), 18, hair, OUTLINE, 3)  # side hair right
        # face re-drawn so hair frames it
        _ell(d, (44, 72, 216, 282), skin, OUTLINE, 3)
        _poly(d, [(48, 100), (130, 60), (212, 100), (200, 118), (130, 88), (60, 118)], hair)
        _ell(d, (120, 90, 140, 108), (230, 60, 90, 255))  # bindi on forehead
    else:
        _ell(d, (30, 18, 230, 150), hair, OUTLINE, 3)
        _poly(d, [(34, 110), (60, 92), (130, 70), (200, 92), (226, 110), (226, 70), (130, 28), (34, 70)], hair)
        _ell(d, (118, 96, 142, 112), (200, 50, 50, 255)) if kind == "boy" else None
    if kind == "vaid":
        # tilak
        _rrect(d, (122, 92, 138, 138), 6, (190, 40, 40, 255))
        _rrect(d, (100, 100, 160, 106), 3, (250, 245, 235, 255))
    return _fin(im, w, h)


def eyes_sprite(open_=True, w=170, h=60, brow_raise=0, glasses=False):
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    for cx in (38, 132):
        if open_:
            _ell(d, (cx - 24, 14, cx + 24, 52), (255, 255, 255, 255), OUTLINE, 3)
            _ell(d, (cx - 11, 20, cx + 11, 46), (50, 30, 20, 255))
            _ell(d, (cx - 4, 24, cx + 2, 30), (255, 255, 255, 255))
        else:
            _line(d, [(cx - 22, 34), (cx, 42), (cx + 22, 34)], OUTLINE, 5)
        by = 6 - brow_raise
        _line(d, [(cx - 26, by + 8), (cx, by), (cx + 26, by + 8)], (70, 50, 40, 255), 6)
    if glasses:
        for cx in (38, 132):
            _ell(d, (cx - 30, 10, cx + 30, 56), None, (60, 40, 30, 255), 4)
        _line(d, [(68, 32), (102, 32)], (60, 40, 30, 255), 4)
    return _fin(im, w, h)


MOUTH_W, MOUTH_H = 90, 70


def mouth_sprite(state: int, mustache=False):
    """state 0 closed, 1 small, 2 medium, 3 wide open, 4 'O' surprise, 5 smile."""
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
    else:
        hh = {1: 14, 2: 28, 3: 44}[state]
        ww = {1: 24, 2: 30, 3: 34}[state]
        _ell(d, (cx - ww, 22, cx + ww, 22 + hh), inside, lip, 4)
        if state >= 2:
            _rrect(d, (cx - ww + 8, 24, cx + ww - 8, 32), 3, (250, 250, 245, 255))  # teeth
            _ell(d, (cx - 14, 22 + hh - 16, cx + 14, 22 + hh - 2), (215, 95, 105, 255))  # tongue
    return _fin(im, w, h)


def torso_sprite(kind: str, cloth, accent, w=320, h=360):
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    _rrect(d, (62, 10, 258, h - 4), 52, cloth, OUTLINE, 4)
    if kind == "vaid":
        # white kurta, saffron angavastra across the chest, dhoti folds
        _poly(d, [(62, 40), (110, 10), (140, 10), (258, 250), (258, 330), (220, 346)], accent, OUTLINE)
        _line(d, [(160, 20), (150, 340)], shade(cloth, 0.8), 3)
        _ell(d, (140, 20, 190, 60), shade(cloth, 0.85), OUTLINE, 3)  # neck gap shadow
        # rudraksha mala
        for i in range(11):
            t = i / 10
            x = 100 + t * 120
            y = 40 + 70 * (1 - (2 * t - 1) ** 2)
            _ell(d, (x - 7, y - 7, x + 7, y + 7), (110, 60, 30, 255), OUTLINE, 2)
    else:
        _rrect(d, (118, 8, 202, 50), 22, shade(cloth, 0.8), OUTLINE, 3)  # collar
        _line(d, [(160, 50), (160, h - 10)], shade(cloth, 0.8), 3)
        if kind == "girl":
            _rrect(d, (62, 230, 258, h - 4), 30, accent, OUTLINE, 3)  # dupatta band
    return _fin(im, w, h)


def arm_sprite(cloth, skin, length=170, thick=44, bare=False):
    """Upper arm: pivot at the shoulder = top-centre of the sprite."""
    w, h = thick + 20, length
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    _rrect(d, (10, 4, w - 10, h - 4), thick // 2, cloth if not bare else skin, OUTLINE, 3)
    return _fin(im, w, h)


def forearm_sprite(skin, cloth, length=150, thick=38, hand="open"):
    """Forearm + hand. Pivot at the elbow = top-centre. hand: open palm, point, fist, namaste."""
    w, h = 110, length + 70
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    cx = w / 2
    _rrect(d, (cx - thick / 2, 2, cx + thick / 2, length + 8), thick // 2, cloth, OUTLINE, 3)
    hy = length - 6
    if hand == "open":
        _ell(d, (cx - 26, hy, cx + 26, hy + 58), skin, OUTLINE, 3)  # palm
        for i, ox in enumerate((-24, -10, 4, 18)):  # fingers
            _rrect(d, (cx + ox - 2, hy + 38, cx + ox + 11, hy + 70 - (i in (0, 3)) * 8), 6, skin, OUTLINE, 2)
        _rrect(d, (cx - 38, hy + 10, cx - 20, hy + 40), 8, skin, OUTLINE, 2)  # thumb
    elif hand == "point":
        _ell(d, (cx - 24, hy, cx + 24, hy + 48), skin, OUTLINE, 3)
        _rrect(d, (cx - 7, hy + 30, cx + 7, hy + 70), 6, skin, OUTLINE, 2)  # index finger out
        _rrect(d, (cx - 38, hy + 8, cx - 20, hy + 34), 8, skin, OUTLINE, 2)
    elif hand == "fist":
        _ell(d, (cx - 26, hy, cx + 26, hy + 50), skin, OUTLINE, 3)
        for ox in (-16, -2, 12):
            _line(d, [(cx + ox, hy + 22), (cx + ox, hy + 46)], OUTLINE, 2)
    else:  # namaste / pen hand
        _ell(d, (cx - 22, hy, cx + 22, hy + 54), skin, OUTLINE, 3)
        _rrect(d, (cx - 5, hy + 20, cx + 5, hy + 80), 3, (40, 80, 160, 255), OUTLINE, 2)  # pen
    return _fin(im, w, h)


def legs_sprite(cloth, w=360, h=150, sitting=True):
    if not sitting:
        h = 230
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    if sitting:  # crossed legs on the mat
        _rrect(d, (10, 40, w - 10, h - 6), 50, cloth, OUTLINE, 4)
        _ell(d, (30, 90, 150, 146), cloth, OUTLINE, 3)
        _ell(d, (210, 90, 330, 146), cloth, OUTLINE, 3)
    else:  # standing: dhoti + feet
        _poly(d, [(70, 0), (290, 0), (320, h - 40), (40, h - 40)], cloth, OUTLINE)
        _line(d, [(180, 0), (180, h - 44)], shade(cloth, 0.82), 3)
        _ell(d, (50, h - 52, 150, h - 8), (120, 80, 50, 255), OUTLINE, 3)
        _ell(d, (210, h - 52, 310, h - 8), (120, 80, 50, 255), OUTLINE, 3)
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


def build_all(out: Path = OUT) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, c in CAST.items():
        head_sprite(c["kind"], c["skin"], c["hair"], c["beard"]).save(out / f"{name}_head.png")
        eyes_sprite(True, glasses=c["glasses"]).save(out / f"{name}_eyes_open.png")
        eyes_sprite(False, glasses=c["glasses"]).save(out / f"{name}_eyes_closed.png")
        eyes_sprite(True, brow_raise=10, glasses=c["glasses"]).save(out / f"{name}_eyes_wow.png")
        for st in range(6):
            mouth_sprite(st).save(out / f"{name}_mouth_{st}.png")
        torso_sprite(c["kind"], c["cloth"], c["accent"]).save(out / f"{name}_torso.png")
        bare = c["kind"] == "vaid"
        arm_sprite(c["cloth"], c["skin"]).save(out / f"{name}_arm.png")
        for hand in ("open", "point", "fist", "pen"):
            forearm_sprite(c["skin"], c["cloth"] if not bare else c["cloth"], hand=hand).save(out / f"{name}_fore_{hand}.png")
        legs_sprite(shade(c["cloth"], 0.9) if c["kind"] != "vaid" else (250, 248, 240, 255),
                    sitting=not c["standing"]).save(out / f"{name}_legs.png")
    notebook_sprite().save(out / "notebook.png")
    print(f"Saved character sprites to {out}")


if __name__ == "__main__":
    build_all()
