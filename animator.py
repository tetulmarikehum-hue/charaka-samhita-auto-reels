"""Frame-by-frame scene renderer: rigged 2D characters, lip-sync from the audio, board, captions, hook, CTA."""
import math
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import visuals as V
from characters import CAST

FPS = 24
W, H = V.W, V.H
CHAR_DIR = Path(__file__).parent / "assets" / "characters"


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
        c = CAST[name]
        self.standing = c["standing"]
        s = scale
        self.legs = _load(f"{name}_legs.png", s)
        self.torso = _load(f"{name}_torso.png", s)
        self.head = _load(f"{name}_head.png", s)
        self.eyes = {k: _load(f"{name}_eyes_{k}.png", s) for k in ("open", "closed", "wow")}
        self.mouths = [_load(f"{name}_mouth_{i}.png", s) for i in range(6)]
        arm = _load(f"{name}_arm.png", s)
        self.arm, self.arm_r = pad_pivot(arm, (32 * s, 26 * s))
        self.fore = {}
        for hand in ("open", "point", "fist", "pen"):
            f = _load(f"{name}_fore_{hand}.png", s)
            self.fore[hand] = pad_pivot(f, (55 * s, 21 * s))
        self.l1 = 118 * s  # shoulder -> elbow
        self.notebook = _load("notebook.png", s)
        self.mouth_y = 160 if c["beard"] else 186
        self.eye_y = 128 if c["kind"] == "vaid" else 118
        lw, lh = self.legs.size
        tw, th = self.torso.size
        self.lh, self.th, self.tw = lh, th, tw
        self.torso_dy = -lh + int(40 * s) - th  # torso top relative to origin
        self.head_dy = self.torso_dy + int(60 * s) - self.head.height  # head top relative to origin
        self.top = self.head_dy - int(30 * s)

    def height(self) -> int:
        return -self.top

    def _head_img(self, p: dict) -> Image.Image:
        s, pad = self.s, int(24 * self.s)
        hw, hh = self.head.size
        comp = Image.new("RGBA", (hw + 2 * pad, hh + 2 * pad), (0, 0, 0, 0))
        comp.paste(self.head, (pad, pad), self.head)
        ey = self.eyes[p.get("eyes", "open")]
        comp.paste(ey, (pad + int((hw - ey.width) / 2), pad + int(self.eye_y * s)), ey)
        mo = self.mouths[p.get("mouth", 0)]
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
# Pose logic (all driven by audio activity so it never looks random)
# ---------------------------------------------------------------------------
def sm(x):  # 0..1 smooth
    return 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, x)))


def mouth_state(e: float) -> int:
    if e < 0.14:
        return 0
    if e < 0.38:
        return 1
    if e < 0.68:
        return 2
    return 3


def blink(t: float, offset: float) -> bool:
    return ((t + offset) % 3.4) < 0.13


def teacher_pose(t, speaking, a, e, board_active):
    ph = t * 2 * math.pi
    act = a if speaking else 0.0
    # free hand: open-palm explaining gestures that grow while he speaks
    l1 = -(16 + 34 * act * (0.55 + 0.45 * math.sin(ph * 0.55)))
    l2 = -(20 + 85 * act * (0.5 + 0.5 * math.sin(ph * 0.8 + 1.0))) + 4 * math.sin(ph * 0.3)
    # board arm: points at the board and taps
    if board_active:
        r1 = 78 + 8 * math.sin(ph * 0.4) + 6 * e * (1 if speaking else 0)
        r2 = 92 + 10 * math.sin(ph * 1.1) + 12 * e * (1 if speaking else 0)
        rh = "point"
    else:
        r1 = 20 + 20 * act * (0.5 + 0.5 * math.sin(ph * 0.6 + 2))
        r2 = 10 + 70 * act * (0.5 + 0.5 * math.sin(ph * 0.9))
        rh = "open"
    return {
        "arms": {"l": (l1, l2, "open"), "r": (r1, r2, rh)},
        "head_rot": 2.2 * math.sin(ph * 0.35) * (0.4 + act),
        "head_dy": -5 * e if speaking else 1.5 * math.sin(ph * 0.5),
        "head_dx": 0,
    }


def student_pose(name, t, speaking, a, e, state):
    ph = t * 2 * math.pi
    nod = math.sin(ph * 0.9 + (sum(map(ord, name)) % 7)) * (1.8 if not speaking else 0.8)
    p = {"head_rot": nod, "head_dy": 1.5 * math.sin(ph * 0.9 + 1), "head_dx": 0, "notebook": False}
    # default: listening, both hands resting
    l = (-10, 25, "open")
    r = (10, -25, "open")
    if state == "write":
        p["notebook"] = True
        l = (-8, 35, "open")
        r = (12, -38 + 6 * math.sin(ph * 4.2), "pen")  # pen hand scribbling on the notebook
    elif state == "raise":
        l = (-158 + 8 * math.sin(ph * 1.3), -164 + 12 * math.sin(ph * 1.6), "open")  # hand up, waving a little
        r = (10, -25, "open")
    elif state == "talk":
        l = (-20 - 18 * a, -30 - 40 * a * (0.5 + 0.5 * math.sin(ph * 0.9)), "open")
        r = (14, -20, "open")
    elif state == "cheer":
        l = (-150 + 12 * math.sin(ph * 2.2), -160 + 14 * math.sin(ph * 2.6), "fist")
        r = (150 - 12 * math.sin(ph * 2.2), 160 - 14 * math.sin(ph * 2.6), "fist")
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
    phrases: list = field(default_factory=list)  # (t0, t1, text)


@dataclass
class Scene:
    lines: list
    envelope: np.ndarray  # per-frame speech energy 0..1 (already smoothed)
    duration: float
    background: Image.Image
    herb: Image.Image
    title_layer: Image.Image
    hook_layer: Image.Image
    cards: dict  # key -> RGBA card image
    cta_images: list  # PIL images shown on the board in the CTA line
    cta_card: Image.Image
    cta_start: float = 1e9
    brand: str = "आयुर्वेद ऐप  |  द्रव्यगुण"


CAPTION_COLORS = {"vaid": (255, 255, 255, 255), "chhatra": (255, 224, 90, 255), "chhatri": (255, 160, 205, 255)}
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


def render_video(scene: Scene, audio_path: Path, out_video: Path) -> float:
    n_frames = int(math.ceil(scene.duration * FPS))
    teacher = Rig("vaid", 0.82)
    students = {k: Rig(k, 0.55) for k in STUDENT_POS}

    bg = scene.background.convert("RGB").resize((W, H), Image.LANCZOS)
    # dark gradient at the top and bottom so text stays readable
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for y in range(0, 420):
        sd.line([(0, y), (W, y)], fill=(25, 10, 4, int(150 * (1 - y / 420))))
    for y in range(H - 360, H):
        sd.line([(0, y), (W, y)], fill=(25, 10, 4, int(170 * ((y - (H - 360)) / 360))))
    bg = Image.alpha_composite(bg.convert("RGBA"), shade).convert("RGB")
    base = bg.copy()
    # mat under the students
    md = ImageDraw.Draw(base, "RGBA")
    md.rounded_rectangle([40, 1520, W - 40, 1720], radius=60, fill=(150, 40, 40, 235), outline=(250, 200, 80, 255), width=8)
    md.rounded_rectangle([70, 1546, W - 70, 1694], radius=42, outline=(250, 200, 80, 150), width=3)
    # board
    board = V.make_board_base()
    pic = V.make_board_picture(scene.herb)
    board.paste(pic, (20, 20), pic)
    base.paste(board, BOARD_POS, board)
    base.paste(scene.title_layer, (0, 150), scene.title_layer)
    # brand strip
    bd = ImageDraw.Draw(base)
    bf = V.font(40)
    tw = bd.textlength(scene.brand, font=bf)
    bd.text(((W - tw) / 2, 1770), scene.brand, font=bf, fill=(255, 226, 150), stroke_width=4, stroke_fill=(30, 10, 0))

    cta_pics = [V.make_board_picture(im) for im in scene.cta_images]
    caption_cache = {}
    fps = FPS

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-i", str(audio_path),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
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

        # --- board card (changes with the line being spoken)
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
        board_active = who == "vaid" and not in_cta or in_cta
        tp = teacher_pose(t, who == "vaid", a, e, board_active and who == "vaid")
        tp["mouth"] = mouth_state(e) if who == "vaid" else 5 if who in ("chhatra", "chhatri") else 0
        tp["eyes"] = "closed" if blink(t, 0.0) else "open"
        teacher.draw(frame, TEACHER_POS[0], TEACHER_POS[1], tp)

        for name, rig in students.items():
            speaking = who == name
            state = "listen"
            if name == "chhatra2":
                state = "write"
            if name == "chhatra" and (speaking or t < hook_line.end + 0.1):
                state = "raise" if t < hook_line.end + 0.1 else "talk"
            if speaking and name != "chhatra":
                state = "talk"
            if name == "chhatra" and speaking:
                state = "raise" if ln is hook_line else "talk"
            if in_cta:
                state = "cheer" if name != "chhatra2" else "write"
            if name == "chhatri" and who == "vaid" and ln and ln.card == "panchak":
                state = "write"
            sp = student_pose(name, t, speaking, a, e, state)
            if speaking:
                sp["mouth"] = mouth_state(e)
                sp["eyes"] = "open"
            else:
                reaction = who == "chhatri" and name != "chhatri"
                wow = (ln is not None and ln is scene.lines[1] and (t - ln.start) < 0.9 and name != "chhatra")
                sp["mouth"] = 4 if wow else (5 if (reaction or in_cta) else 0)
                sp["eyes"] = "wow" if wow else ("closed" if blink(t, (sum(map(ord, name)) % 5) * 0.6) else "open")
            rig.draw(frame, STUDENT_POS[name][0], STUDENT_POS[name][1], sp)

        # --- hook banner (pops in while the opening question is spoken) + captions
        in_hook = t < hook_line.end + 0.25
        if in_hook:
            k = min(1.0, t / 0.28)
            pop = 0.72 + 0.28 * (1 - (1 - k) ** 3) + 0.012 * math.sin(t * 9)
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
                    frame.paste(cap, (0, 930), cap)
                    break

        # --- progress bar (keeps viewers watching)
        pd = ImageDraw.Draw(frame)
        pd.rectangle([0, 0, int(W * t / scene.duration), 12], fill=(255, 196, 64))

        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding the reel")
    return scene.duration
