"""Premium frame-by-frame scene renderer with improved motion, lighting, camera and faces."""
import math
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import visuals as V
from characters import CAST, PATIENTS

FPS = 24
W, H = V.W, V.H
CHAR_DIR = Path(__file__).parent / "assets" / "characters"
PROPS_DIR = Path(__file__).parent / "assets" / "props"
EFFECTS_DIR = Path(__file__).parent / "assets" / "effects"
DECOR_DIR = Path(__file__).parent / "assets" / "decor"
BG_DIR = Path(__file__).parent / "assets" / "backgrounds"


# ---------------------------------------------------------------------------
# Easing
# ---------------------------------------------------------------------------
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def smoothstep(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out_cubic(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in_out_sine(x):
    x = clamp(x)
    return -(math.cos(math.pi * x) - 1) / 2


def lerp(a, b, t):
    return a + (b - a) * t


# ---------------------------------------------------------------------------
# Optional premium assets (props / effects / decor)
# ---------------------------------------------------------------------------
_prop_cache = {}


def _prop(name: str, scale: float = 1.0) -> Image.Image | None:
    key = (name, scale)
    if key in _prop_cache:
        return _prop_cache[key]
    path = PROPS_DIR / name
    if not path.exists():
        path = EFFECTS_DIR / name
    if not path.exists():
        path = DECOR_DIR / name
    if not path.exists():
        _prop_cache[key] = None
        return None
    im = Image.open(path).convert("RGBA")
    if abs(scale - 1.0) > 0.01:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)
    _prop_cache[key] = im
    return im


def _effect(name: str, size: tuple[int, int] | None = None) -> Image.Image | None:
    path = EFFECTS_DIR / name
    if not path.exists():
        return None
    im = Image.open(path).convert("RGBA")
    if size is not None and im.size != size:
        im = im.resize(size, Image.Resampling.LANCZOS)
    return im


# ---------------------------------------------------------------------------
# Daily look rotation: (background file, props, drifting effect). Free spots only:
# left strip x<170, right strip below the board (x>860, y 1000-1500), top banner.
# ---------------------------------------------------------------------------
LOOKS = [
    {   # 0 classic gurukul
        "bg": "gurukul_warm.png", "effect": "",
        "props": [("oil_lamp.png", (40, 780), 0.85), ("water_pot.png", (45, 1060), 0.6),
                  ("book_stack.png", (30, 1170), 0.7), ("scroll.png", (920, 1020), 0.55),
                  ("mortar_pestle.png", (890, 1150), 0.65), ("incense.png", (150, 900), 0.55),
                  ("flower_garland.png", (440, 280), 0.9),
                  ("corner_flourish.png", (8, 8), 1.0), ("corner_flourish_r.png", (W - 128, 8), 1.0),
                  ("om_symbol.png", (W // 2 - 50, 70), 0.7), ("mandala_sm.png", (30, 400), 0.5)],
    },
    {   # 1 morning light, falling petals
        "bg": "gurukul_morning.png", "effect": "petals_drift.png",
        "props": [("marigold_string.png", (0, 0), 1.0), ("kalash.png", (30, 760), 0.9),
                  ("lotus.png", (15, 980), 0.7), ("tulsi_pot.png", (30, 1090), 0.85),
                  ("herb_jar.png", (920, 1000), 0.85), ("honey_pot.png", (930, 1130), 0.8),
                  ("rangoli_sm.png", (10, 400), 0.7), ("om_symbol.png", (W // 2 - 50, 70), 0.7)],
    },
    {   # 2 garden courtyard, drifting leaves
        "bg": "gurukul_garden.png", "effect": "leaves_drift.png",
        "props": [("corner_vine.png", (0, 0), 1.0), ("corner_vine_r.png", (W - 150, 0), 1.0),
                  ("neem_branch.png", (10, 760), 0.95), ("tulsi_pot.png", (40, 1090), 0.8),
                  ("ginger_root.png", (900, 1010), 0.9), ("turmeric_roots.png", (880, 1110), 0.85)],
    },
    {   # 3 sunset, white jasmine petals
        "bg": "gurukul_sunset.png", "effect": "petals_white_drift.png",
        "props": [("hanging_bell.png", (60, 700), 0.9), ("incense.png", (150, 900), 0.55),
                  ("diya_pair.png", (20, 1150), 0.85), ("palm_manuscript.png", (850, 1010), 0.75),
                  ("brass_thali.png", (860, 1110), 0.8), ("paisley_border.png", (0, 12), 1.0),
                  ("mandala_sm.png", (30, 400), 0.5)],
    },
    {   # 4 night with lamps, fireflies
        "bg": "gurukul_night.png", "effect": "fireflies_drift.png",
        "props": [("oil_lamp.png", (40, 780), 0.9), ("mala_beads.png", (60, 1000), 0.8),
                  ("book_stack.png", (30, 1170), 0.7), ("oil_lamp.png", (930, 1000), 0.8),
                  ("diya_pair.png", (880, 1150), 0.8), ("om_symbol.png", (W // 2 - 50, 70), 0.7)],
    },
    {   # 5 herb shop, sparkles
        "bg": "herb_shop.png", "effect": "sparkle_drift.png",
        "props": [("honey_pot.png", (30, 770), 0.8), ("herb_jar.png", (30, 1100), 0.9),
                  ("ginger_root.png", (900, 1010), 0.85), ("turmeric_roots.png", (870, 1100), 0.85),
                  ("mortar_pestle.png", (890, 1160), 0.65), ("lotus_divider.png", (330, 60), 0.9)],
    },
    {   # 6 temple hall, petals
        "bg": "temple_hall.png", "effect": "petals_drift.png",
        "props": [("marigold_string.png", (0, 0), 1.0), ("kalash.png", (30, 800), 0.9),
                  ("mala_beads.png", (60, 1000), 0.8), ("diya_pair.png", (20, 1150), 0.85),
                  ("hanging_bell.png", (940, 1000), 0.9), ("rangoli_sm.png", (880, 1120), 0.8)],
    },
]
DRIFT_SPEED = {"petals_drift.png": 70, "petals_white_drift.png": 55, "leaves_drift.png": 50,
               "fireflies_drift.png": -35, "sparkle_drift.png": -20}


def look_for(variant: int) -> dict:
    return LOOKS[variant % len(LOOKS)]


def background_name_for(variant: int) -> str:
    return look_for(variant)["bg"]


# ---------------------------------------------------------------------------
# Rig
# ---------------------------------------------------------------------------
def _load(name: str, s: float) -> Image.Image:
    im = Image.open(CHAR_DIR / name).convert("RGBA")
    if abs(s - 1) > 1e-3:
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    return im


def pad_pivot(img: Image.Image, pivot: tuple[float, float]):
    r = int(math.ceil(max(math.hypot(x - pivot[0], y - pivot[1]) for x in (0, img.width) for y in (0, img.height)))) + 2
    out = Image.new("RGBA", (2 * r, 2 * r), (0, 0, 0, 0))
    out.paste(img, (int(r - pivot[0]), int(r - pivot[1])))
    return out, r


class Rig:
    """One character. Origin (ax, ay) = bottom-centre of the legs."""

    def __init__(self, name: str, scale: float):
        self.name, self.s = name, scale
        c = CAST.get(name) or PATIENTS[name]
        self.standing = c["standing"]
        s = scale
        self.legs = _load(f"{name}_legs.png", s)
        self.torso = _load(f"{name}_torso.png", s)
        self.head = _load(f"{name}_head.png", s)
        self.eyes = {k: _load(f"{name}_eyes_{k}.png", s) for k in ("open", "closed", "wow")}
        self.mouths = [_load(f"{name}_mouth_{i}.png", s) for i in range(8)]
        # brows (fallback to neutral if missing)
        try:
            self.brows = {
                "neutral": _load(f"{name}_brows_neutral.png", s),
                "raised": _load(f"{name}_brows_raised.png", s),
                "furrow": _load(f"{name}_brows_furrow.png", s),
            }
        except Exception:
            self.brows = None
        arm = _load(f"{name}_arm.png", s)
        self.arm, self.arm_r = pad_pivot(arm, (32 * s, 26 * s))
        self.fore = {}
        for hand in ("open", "point", "fist", "pen"):
            f = _load(f"{name}_fore_{hand}.png", s)
            self.fore[hand] = pad_pivot(f, (55 * s, 21 * s))
        self.l1 = 118 * s
        self.notebook = _load("notebook.png", s)
        self.mouth_y = 160 if c["beard"] else 186
        self.eye_y = 128 if c["kind"] == "vaid" else 118
        self.brow_y = self.eye_y - 28
        lw, lh = self.legs.size
        tw, th = self.torso.size
        self.lh, self.th, self.tw = lh, th, tw
        self.torso_dy = -lh + int(40 * s) - th
        self.head_dy = self.torso_dy + int(60 * s) - self.head.height
        self.top = self.head_dy - int(30 * s)
        # soft shadow template
        sw = int(self.legs.width * 1.15)
        sh = int(28 * s)
        shadow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        sd.ellipse([0, 0, sw - 1, sh - 1], fill=(0, 0, 0, 90))
        self.shadow = shadow.filter(ImageFilter.GaussianBlur(radius=6 * s))

    def height(self) -> int:
        return -self.top

    def _head_img(self, p: dict) -> Image.Image:
        s, pad = self.s, int(24 * self.s)
        hw, hh = self.head.size
        comp = Image.new("RGBA", (hw + 2 * pad, hh + 2 * pad), (0, 0, 0, 0))
        comp.paste(self.head, (pad, pad), self.head)
        # eyes
        ey = self.eyes[p.get("eyes", "open")]
        comp.paste(ey, (pad + int((hw - ey.width) / 2), pad + int(self.eye_y * s)), ey)
        # brows
        if self.brows:
            bk = p.get("brows", "neutral")
            br = self.brows.get(bk, self.brows["neutral"])
            comp.paste(br, (pad + int((hw - br.width) / 2), pad + int(self.brow_y * s)), br)
        # mouth
        mo = self.mouths[min(p.get("mouth", 0), 7)]
        comp.paste(mo, (pad + int((hw - mo.width) / 2), pad + int(self.mouth_y * s)), mo)
        rot = p.get("head_rot", 0.0)
        if abs(rot) > 0.05:
            comp = comp.rotate(rot, resample=Image.BICUBIC, center=(comp.width / 2, pad + hh))
        return comp

    def _arm(self, canvas, shoulder, th1, th2, hand):
        ax_, ay_ = shoulder
        arm, r = self.arm, self.arm_r
        rot_arm = arm.rotate(th1, resample=Image.BICUBIC)
        canvas.paste(rot_arm, (int(ax_ - r), int(ay_ - r)), rot_arm)
        ex = ax_ + self.l1 * math.sin(math.radians(th1))
        ey = ay_ + self.l1 * math.cos(math.radians(th1))
        fore, fr = self.fore[hand]
        rot = fore.rotate(th2, resample=Image.BICUBIC)
        canvas.paste(rot, (int(ex - fr), int(ey - fr)), rot)

    def draw(self, canvas: Image.Image, ax: int, ay: int, p: dict) -> None:
        s = self.s
        # soft ground shadow
        sh = self.shadow
        canvas.paste(sh, (int(ax - sh.width / 2), int(ay - sh.height * 0.35)), sh)

        canvas.paste(self.legs, (int(ax - self.legs.width / 2), int(ay - self.lh)), self.legs)
        ty = ay + self.torso_dy
        tx = int(ax - self.tw / 2)
        canvas.paste(self.torso, (tx, ty), self.torso)
        if p.get("notebook"):
            nb = self.notebook
            canvas.paste(nb, (int(ax - nb.width / 2), int(ay - self.lh * 0.95)), nb)
        head = self._head_img(p)
        hx = int(ax - head.width / 2 + p.get("head_dx", 0))
        hy = int(ay + self.head_dy - int(24 * s) + p.get("head_dy", 0))
        canvas.paste(head, (hx, hy), head)
        sh_l = (tx + 80 * s, ty + 44 * s)
        sh_r = (tx + 240 * s, ty + 44 * s)
        for sh, key in ((sh_l, "l"), (sh_r, "r")):
            th1, th2, hand = p["arms"][key]
            self._arm(canvas, sh, th1, th2, hand)


# ---------------------------------------------------------------------------
# Pose logic
# ---------------------------------------------------------------------------
def mouth_state(e: float) -> int:
    if e < 0.12:
        return 0
    if e < 0.32:
        return 1
    if e < 0.55:
        return 2
    if e < 0.78:
        return 3
    return 3


def blink(t: float, offset: float) -> bool:
    # occasional double blink
    cycle = (t + offset) % 4.1
    if cycle < 0.12:
        return True
    if 0.22 < cycle < 0.32:  # second blink
        return True
    return False


def teacher_pose(t, speaking, a, e, board_active, prev_act=0.0):
    """Improved teacher pose with anticipation and eased motion."""
    ph = t * 2 * math.pi
    act = a if speaking else 0.0
    # smooth the activity
    act = lerp(prev_act, act, 0.35)

    # free hand – explanatory gestures
    # slight anticipation: dip before rising
    ant = -6 * act * math.sin(ph * 0.4)
    l1 = -(14 + 38 * act * (0.5 + 0.5 * math.sin(ph * 0.5))) + ant
    l2 = -(18 + 90 * act * ease_in_out_sine(0.5 + 0.5 * math.sin(ph * 0.75 + 1.0))) + 5 * math.sin(ph * 0.28)

    if board_active:
        r1 = 76 + 10 * math.sin(ph * 0.35) + 8 * e * (1 if speaking else 0)
        r2 = 90 + 12 * math.sin(ph * 1.05) + 14 * e * (1 if speaking else 0)
        rh = "point"
    else:
        r1 = 18 + 22 * act * (0.5 + 0.5 * math.sin(ph * 0.55 + 2))
        r2 = 8 + 75 * act * (0.5 + 0.5 * math.sin(ph * 0.85))
        rh = "open"

    return {
        "arms": {"l": (l1, l2, "open"), "r": (r1, r2, rh)},
        "head_rot": 2.4 * math.sin(ph * 0.32) * (0.35 + act),
        "head_dy": -6 * e if speaking else 1.8 * math.sin(ph * 0.48),
        "head_dx": 0,
        "brows": "raised" if (speaking and e > 0.55) else ("furrow" if (speaking and e > 0.3) else "neutral"),
    }


def student_pose(name, t, speaking, a, e, state):
    ph = t * 2 * math.pi
    seed = (sum(map(ord, name)) % 7) * 0.37
    nod = math.sin(ph * 0.85 + seed) * (1.9 if not speaking else 0.7)
    p = {
        "head_rot": nod,
        "head_dy": 1.6 * math.sin(ph * 0.9 + 1.1 + seed),
        "head_dx": 0,
        "notebook": False,
        "brows": "neutral",
    }
    l = (-10, 25, "open")
    r = (10, -25, "open")

    if state == "write":
        p["notebook"] = True
        l = (-8, 35, "open")
        r = (12, -38 + 7 * math.sin(ph * 4.0), "pen")
        p["brows"] = "furrow"
    elif state == "raise":
        # anticipation then raise
        raise_amt = ease_out_cubic(min(1.0, (t % 8) / 0.4)) if speaking else 1.0
        l = (-158 * raise_amt + 8 * math.sin(ph * 1.2), -164 * raise_amt + 12 * math.sin(ph * 1.5), "open")
        r = (10, -25, "open")
        p["brows"] = "raised"
    elif state == "talk":
        l = (-18 - 20 * a, -28 - 45 * a * (0.5 + 0.5 * math.sin(ph * 0.85)), "open")
        r = (14, -20, "open")
        p["brows"] = "raised" if e > 0.4 else "neutral"
    elif state == "cheer":
        l = (-150 + 14 * math.sin(ph * 2.1), -160 + 16 * math.sin(ph * 2.5), "fist")
        r = (150 - 14 * math.sin(ph * 2.1), 160 - 16 * math.sin(ph * 2.5), "fist")
        p["brows"] = "raised"
        p["head_dy"] = -4 + 3 * math.sin(ph * 2.0)

    p["arms"] = {"l": l, "r": r}
    return p


# ---------------------------------------------------------------------------
# Timeline + render
# ---------------------------------------------------------------------------
@dataclass
class LineT:
    who: str
    start: float
    end: float
    card: str = ""
    phrases: list = field(default_factory=list)


@dataclass
class Scene:
    lines: list
    envelope: np.ndarray
    duration: float
    background: Image.Image
    herb: Image.Image
    title_layer: Image.Image
    hook_layer: Image.Image
    cards: dict
    cta_images: list
    cta_card: Image.Image
    cta_start: float = 1e9
    brand: str = "AyurVerse  |  आयुर्वेद का मल्टीवर्स"
    patient_id: str = ""
    variant: int = 0  # picks the prop layout + drifting effect, so every day's reel looks different


CAPTION_COLORS = {"vaid": (255, 255, 255, 255), "patient": (255, 195, 120, 255), "chhatra": (255, 224, 90, 255), "chhatri": (255, 160, 205, 255), "chhatra2": (160, 240, 175, 255)}
PATIENT_POS = (335, 1275)
BOARD_POS = (490, 340)
TEACHER_POS = (250, 985)
STUDENT_POS = {"chhatra": (190, 1650), "chhatri": (540, 1650), "chhatra2": (890, 1650)}


def _line_at(lines, t):
    for ln in lines:
        if ln.start <= t < ln.end + 0.05:
            return ln
    return None


def _speaker_active(lines, t):
    for ln in lines:
        if ln.start <= t <= ln.end:
            return ln.who
    return None


def make_vignette(w, h, strength=0.45):
    """Soft radial vignette."""
    vig = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = vig.load()
    cx, cy = w / 2, h / 2
    max_d = math.hypot(cx, cy)
    for y in range(h):
        for x in range(0, w, 2):  # step 2 for speed
            d = math.hypot(x - cx, y - cy) / max_d
            a = int(255 * strength * smoothstep((d - 0.55) / 0.45))
            if a > 0:
                px[x, y] = (15, 5, 0, a)
                if x + 1 < w:
                    px[x + 1, y] = (15, 5, 0, a)
    return vig.filter(ImageFilter.GaussianBlur(radius=12))


def make_warm_grade(w, h):
    """Subtle warm light from top-left."""
    grade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(grade)
    for i in range(18):
        alpha = int(18 * (1 - i / 18))
        d.ellipse([-200 - i * 30, -300 - i * 20, 700 + i * 40, 600 + i * 30],
                  fill=(255, 180, 80, alpha))
    return grade


def render_video(scene: Scene, audio_path: Path, out_video: Path, crf: int = 20) -> float:
    n_frames = int(math.ceil(scene.duration * FPS))
    teacher = Rig("vaid", 0.82)
    patient_rig = Rig(scene.patient_id, 0.68) if (scene.patient_id and scene.patient_id in PATIENTS) else None
    students = {k: Rig(k, 0.55) for k in STUDENT_POS}

    bg = scene.background.convert("RGB").resize((W, H), Image.LANCZOS)
    # atmospheric gradients
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for y in range(0, 420):
        sd.line([(0, y), (W, y)], fill=(25, 10, 4, int(140 * (1 - y / 420))))
    for y in range(H - 360, H):
        sd.line([(0, y), (W, y)], fill=(25, 10, 4, int(160 * ((y - (H - 360)) / 360))))
    bg = Image.alpha_composite(bg.convert("RGBA"), shade).convert("RGB")

    # warm grade + vignette (precomputed)
    warm = make_warm_grade(W, H)
    vignette = make_vignette(W, H, strength=0.38)

    base = bg.copy()
    # mat under students
    md = ImageDraw.Draw(base, "RGBA")
    md.rounded_rectangle([40, 1520, W - 40, 1720], radius=60, fill=(150, 40, 40, 235),
                         outline=(250, 200, 80, 255), width=8)
    md.rounded_rectangle([70, 1546, W - 70, 1694], radius=42, outline=(250, 200, 80, 150), width=3)

    # --- premium props & decor ---
    def paste_prop(name, xy, scale=1.0):
        im = _prop(name, scale)
        if im is not None:
            base.paste(im, (int(xy[0]), int(xy[1])), im)

    look = look_for(scene.variant)
    for name, xy, sc in look["props"]:
        if name in DRIFT_SPEED:  # effects listed as props are drawn per frame, not pasted
            continue
        paste_prop(name, xy, sc)

    # board
    board = V.make_board_base()
    pic = V.make_board_picture(scene.herb)
    board.paste(pic, (20, 20), pic)
    base.paste(board, BOARD_POS, board)
    base.paste(scene.title_layer, (0, 150), scene.title_layer)
    # brand
    bd = ImageDraw.Draw(base)
    bf = V.font(40)
    tw = bd.textlength(scene.brand, font=bf)
    bd.text(((W - tw) / 2, 1770), scene.brand, font=bf, fill=(255, 226, 150),
            stroke_width=4, stroke_fill=(30, 10, 0))

    cta_pics = [V.make_board_picture(im) for im in scene.cta_images]
    caption_cache = {}
    fps = FPS
    prev_act = 0.0

    # pre-load effects for per-frame use (normalized to frame size W x H)
    dust_frames = [
        e for e in (_effect(f"dust_motes_{i}.png", (W, H)) for i in (1, 2, 3)) if e is not None
    ]
    light_rays = _effect("light_rays.png", (W, H))
    card_glow_img = _effect("card_glow.png")
    sparkle_img = _effect("sparkle.png")
    baked_vig = _effect("vignette.png", (W, H))
    drift_name = look["effect"]
    drift_img = _effect(drift_name, (W, H)) if drift_name else None
    drift_speed = DRIFT_SPEED.get(drift_name, 0)

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-i", str(audio_path),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
        "-t", f"{scene.duration:.3f}", "-shortest", str(out_video),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    env = scene.envelope
    hook_line = scene.lines[0]

    for i in range(n_frames):
        t = i / fps
        e = float(env[min(i, len(env) - 1)])
        a = float(env[max(0, i - 6): i + 6].mean()) if len(env) else 0.0
        a = min(1.0, a * 2.2)
        who = _speaker_active(scene.lines, t)
        ln = _line_at(scene.lines, t)
        frame = base.copy()

        # --- gentle camera (Ken Burns style)
        # slow zoom 1.0 -> 1.04 over the reel + tiny pan
        progress = t / max(scene.duration, 0.01)
        zoom = 1.0 + 0.035 * ease_in_out_sine(progress)
        # extra push-in on hook and CTA
        if t < 3.0:
            zoom += 0.025 * ease_out_cubic(t / 3.0)
        if t >= scene.cta_start:
            zoom += 0.02 * ease_out_cubic(min(1.0, (t - scene.cta_start) / 2.0))
        pan_x = int(8 * math.sin(progress * math.pi))
        pan_y = int(-6 * progress)

        # --- board card
        card_key = ln.card if ln and ln.card else None
        in_cta = t >= scene.cta_start
        if in_cta:
            k = int((t - scene.cta_start) / 1.6) % max(1, len(cta_pics))
            if cta_pics:
                frame.paste(cta_pics[k], (BOARD_POS[0] + 20, BOARD_POS[1] + 20), cta_pics[k])
            card_img = scene.cta_card
        else:
            card_img = scene.cards.get(card_key) or scene.cards.get("intro")
        if card_img is not None:
            frame.paste(card_img, (BOARD_POS[0] + 20, BOARD_POS[1] + 20 + V.IMG_H + 10), card_img)

        # --- characters
        board_active = (who == "vaid" and not in_cta) or in_cta
        tp = teacher_pose(t, who == "vaid", a, e, board_active and who == "vaid", prev_act)
        prev_act = a if who == "vaid" else prev_act * 0.92
        tp["mouth"] = mouth_state(e) if who == "vaid" else (5 if who in ("chhatra", "chhatri", "chhatra2", "patient") else 0)
        tp["eyes"] = "closed" if blink(t, 0.0) else "open"
        teacher.draw(frame, TEACHER_POS[0], TEACHER_POS[1], tp)
        if patient_rig is not None:
            p_speaking = (who == "patient")
            p_pose = student_pose(scene.patient_id, t, p_speaking, a, e, "cheer" if in_cta else ("talk" if p_speaking else "listen"))
            p_pose["mouth"] = mouth_state(e) if p_speaking else (5 if in_cta else 0)
            p_pose["eyes"] = "open" if p_speaking else ("closed" if blink(t, 1.3) else "open")
            patient_rig.draw(frame, PATIENT_POS[0], PATIENT_POS[1], p_pose)

        for name, rig in students.items():
            speaking = who == name
            state = "listen"
            if name == "chhatra2" and not speaking:
                state = "write"
            if name == "chhatra" and (speaking or t < hook_line.end + 0.1):
                state = "raise" if t < hook_line.end + 0.1 else "talk"
            if speaking and name != "chhatra":
                state = "talk"
            if name == "chhatra" and speaking:
                state = "raise" if ln is hook_line else "talk"
            if in_cta:
                state = "cheer"
            if name == "chhatri" and who == "vaid" and ln and ln.card == "panchak":
                state = "write"
            sp = student_pose(name, t, speaking, a, e, state)
            if speaking:
                sp["mouth"] = mouth_state(e)
                sp["eyes"] = "open"
            else:
                reaction = who in ("chhatri", "chhatra2") and name != who
                wow = (ln is not None and ln is scene.lines[1] and (t - ln.start) < 0.9 and name != "chhatra")
                sp["mouth"] = 4 if wow else (5 if (reaction or in_cta) else 0)
                sp["eyes"] = "wow" if wow else ("closed" if blink(t, (sum(map(ord, name)) % 5) * 0.6) else "open")
            rig.draw(frame, STUDENT_POS[name][0], STUDENT_POS[name][1], sp)

        # --- hook banner
        in_hook = t < hook_line.end + 0.25
        if in_hook:
            k = min(1.0, t / 0.28)
            pop = 0.72 + 0.28 * ease_out_cubic(k) + 0.012 * math.sin(t * 9)
            hb = scene.hook_layer
            nw, nh = int(hb.width * pop), int(hb.height * pop)
            hb2 = hb.resize((nw, nh), Image.BILINEAR)
            frame.paste(hb2, ((W - nw) // 2, 560 + (hb.height - nh) // 2), hb2)
        elif ln:
            for (t0, t1, text) in ln.phrases:
                if t0 <= t < t1:
                    key = (text, ln.who)
                    if key not in caption_cache:
                        caption_cache[key] = V.make_caption(text, CAPTION_COLORS.get(ln.who, (255, 255, 255, 255)))
                    cap = caption_cache[key]
                    # subtle scale pop on caption start
                    age = t - t0
                    scale = 1.0 + 0.04 * (1 - ease_out_cubic(min(1.0, age / 0.18)))
                    if abs(scale - 1.0) > 0.005:
                        cw, ch = int(cap.width * scale), int(cap.height * scale)
                        cap = cap.resize((cw, ch), Image.BILINEAR)
                        frame.paste(cap, ((W - cw) // 2, 930 + (330 - ch) // 2), cap)
                    else:
                        frame.paste(cap, (0, 930), cap)
                    break

        # --- progress bar (elegant gold with glow tip)
        pd = ImageDraw.Draw(frame)
        bar_w = int(W * t / scene.duration)
        pd.rectangle([0, 0, bar_w, 10], fill=(255, 196, 64))
        if bar_w > 8:
            # glowing tip
            pd.ellipse([bar_w - 8, -2, bar_w + 6, 12], fill=(255, 230, 140))

        # --- atmosphere overlays + premium effects
        frame = frame.convert("RGBA")
        # light rays (static soft)
        if light_rays is not None:
            frame = Image.alpha_composite(frame, light_rays)
        # floating dust (cycles)
        if dust_frames:
            dust = dust_frames[i % len(dust_frames)]
            frame = Image.alpha_composite(frame, dust)
        # drifting petals / leaves / fireflies (tileable layer scrolled with time)
        if drift_img is not None:
            off = int(t * drift_speed) % H
            sway = int(14 * math.sin(t * 0.9))
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            layer.paste(drift_img, (sway, off))
            layer.paste(drift_img, (sway, off - H))
            frame = Image.alpha_composite(frame, layer)
        # card soft glow behind active card area
        if card_glow_img is not None and not in_cta:
            gx = BOARD_POS[0] + 10
            gy = BOARD_POS[1] + 20 + V.IMG_H
            frame.paste(card_glow_img, (gx - 20, gy - 15), card_glow_img)
        # occasional sparkles near board during hook
        if sparkle_img is not None and in_hook and (i % 7 == 0):
            frame.paste(sparkle_img, (BOARD_POS[0] + 40 + (i * 13) % 200, BOARD_POS[1] + 30), sparkle_img)
            frame.paste(sparkle_img, (BOARD_POS[0] + 300 + (i * 7) % 150, BOARD_POS[1] + 80), sparkle_img)

        frame = Image.alpha_composite(frame, warm)
        if baked_vig is not None:
            frame = Image.alpha_composite(frame, baked_vig)
        else:
            frame = Image.alpha_composite(frame, vignette)
        frame = frame.convert("RGB")

        # apply camera zoom + pan
        if abs(zoom - 1.0) > 0.002 or pan_x or pan_y:
            nw, nh = int(W * zoom), int(H * zoom)
            zoomed = frame.resize((nw, nh), Image.BILINEAR)
            left = (nw - W) // 2 + pan_x
            top = (nh - H) // 2 + pan_y
            frame = zoomed.crop((left, top, left + W, top + H))

        proc.stdin.write(frame.convert("RGB").tobytes())

    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding the reel")
    return scene.duration
