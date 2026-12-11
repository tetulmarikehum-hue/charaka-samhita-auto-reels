"""Audio mixing for the reel bot: voice + ducked BGM loop + SFX.  numpy + ffmpeg only.

Never raises on missing files / ffmpeg problems: the affected layer is skipped.
"""
import glob
import os
import random
import subprocess

import numpy as np

REPO = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR = os.path.join(REPO, "assets", "audio")
_FFMPEG = "/usr/local/bin/ffmpeg" if os.path.exists("/usr/local/bin/ffmpeg") else "ffmpeg"
_CACHE = {}

_MYSTIC_FORMS = {"rasa", "parpati", "pishti", "bhasma", "mandura", "lauha"}


def _decode(path, sr):
    key = (path, int(sr))
    if key in _CACHE:
        return _CACHE[key]
    arr = None
    try:
        r = subprocess.run([_FFMPEG, "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(int(sr)), "-"],
                           capture_output=True, timeout=120)
        if r.returncode == 0 and len(r.stdout) >= 4:
            arr = np.frombuffer(r.stdout, dtype="<f4").astype(np.float32)
            arr = np.nan_to_num(arr)
    except Exception:
        arr = None
    _CACHE[key] = arr
    return arr


def _find(prefix, name):
    for ext in ("mp3", "ogg", "wav", "m4a", "flac"):
        p = os.path.join(AUDIO_DIR, f"{prefix}_{name}.{ext}")
        if os.path.exists(p):
            return p
    hits = sorted(glob.glob(os.path.join(AUDIO_DIR, f"{prefix}_{name}.*")))
    return hits[0] if hits else None


def pick_bgm(kind, form=None, seed=0):
    rng = random.Random(seed)
    kind = (kind or "").lower()
    form = (form or "").lower() if form else None
    if kind == "tips":
        return rng.choice(["warm", "bright"])
    if kind == "yog" and form in _MYSTIC_FORMS:
        return "mystic"
    return rng.choice(["calm", "warm"])


def _duck_curve(voice, sr, speech_env, env_fps, n):
    """Smoothed 0..1 speech-presence curve at sr (attack ~150 ms, release ~400 ms)."""
    cr = 200.0                                   # coarse rate for the smoother
    nc = int(np.ceil(n / sr * cr)) + 1
    tc = np.arange(nc) / cr
    if speech_env is not None and len(speech_env) > 0:
        e = np.clip(np.nan_to_num(np.asarray(speech_env, dtype=np.float64)), 0, 1)
        raw = np.interp(tc, (np.arange(len(e)) + 0.5) / float(env_fps), e)
    else:                                        # derive from the voice itself
        w = max(1, int(0.03 * sr))
        pw = np.convolve(voice.astype(np.float64) ** 2, np.ones(w) / w, mode="same")
        rms = np.sqrt(pw)
        e = np.clip(rms / 0.02, 0, 1)
        raw = np.interp(tc, np.arange(n) / sr, e)
    a_att = 1 - np.exp(-1.0 / (0.15 * cr))
    a_rel = 1 - np.exp(-1.0 / (0.40 * cr))
    out = np.empty(nc)
    y = 0.0
    for i, x in enumerate(raw.tolist()):
        y += (a_att if x > y else a_rel) * (x - y)
        out[i] = y
    return np.interp(np.arange(n) / sr, tc, out)


def mix_reel(voice, sr, bgm="calm", sfx_events=(), speech_env=None, env_fps=24, bgm_gain=0.16, duck=0.6, seed=0):
    voice = np.nan_to_num(np.asarray(voice, dtype=np.float32).reshape(-1))
    n = len(voice)
    sr = int(sr)
    out = voice.astype(np.float64).copy()
    if n == 0:
        return voice

    # ---- BGM
    try:
        path = _find("bgm", bgm) if bgm else None
        loop = _decode(path, sr) if path else None
        if loop is not None and len(loop) > sr:
            rng = np.random.default_rng(seed)
            start = int(rng.integers(0, len(loop)))
            idx = (start + np.arange(n)) % len(loop)
            b = loop[idx].astype(np.float64)
            env = _duck_curve(voice, sr, speech_env, env_fps, n)
            gain = float(bgm_gain) * (1.0 - float(duck) * env)
            fi, fo = min(n, int(0.8 * sr)), min(n, int(1.5 * sr))
            fade = np.ones(n)
            fade[:fi] *= np.linspace(0, 1, fi)
            fade[n - fo:] *= np.linspace(1, 0, fo)
            out += b * gain * fade
    except Exception:
        pass

    # ---- SFX
    for ev in sfx_events or ():
        try:
            t, name, g = ev[0], ev[1], (ev[2] if len(ev) > 2 else 0.5)
            p = _find("sfx", name)
            s = _decode(p, sr) if p else None
            if s is None:
                continue
            a = int(round(float(t) * sr))
            if a >= n or a + len(s) <= 0:
                continue
            s0, e0 = max(0, -a), min(len(s), n - a)
            out[a + s0:a + e0] += s[s0:e0].astype(np.float64) * float(g)
        except Exception:
            continue

    out = np.nan_to_num(out)
    pk = float(np.max(np.abs(out)))
    if pk > 0.95:
        out *= 0.95 / pk
    return out.astype(np.float32)
