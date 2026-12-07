import asyncio
import base64
import json
import math
import os
import re
import subprocess
import time
import urllib.parse
from pathlib import Path

import edge_tts
import requests
from PIL import Image, ImageDraw, ImageFont, features

ROOT = Path(__file__).parent
CHAPTERS_FILE = ROOT / "chapters.json"
HISTORY_FILE = ROOT / "history.json"
WORK_DIR = ROOT / "build"
APP_ASSETS_DIR = ROOT / "assets" / "app"
WORK_DIR.mkdir(exist_ok=True)

TTS_VOICE = os.getenv("TTS_VOICE", "hi-IN-SwaraNeural")
TTS_RATE = os.getenv("TTS_RATE", "+0%")  # "+0%" = normal speed, "-5%" = slower
CAPTION_FONT = os.getenv("CAPTION_FONT", "").strip()  # optional path to a Devanagari .ttf
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free")
EDIT_PASS = os.getenv("EDIT_PASS", "1") != "0"  # second LLM pass that polishes the Hindi
DRY_RUN = os.getenv("DRY_RUN", "") == "1"  # build the video, skip Telegram and history

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "").strip()
POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY", "").strip()
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
CUSTOM_TEXT = os.getenv("CUSTOM_TEXT", "").strip()

MAX_VOICE_SECONDS = 32.0  # voice longer than this is re-spoken slightly faster
SCENE_COUNT = 6


def load_json(path: Path) -> dict | list:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict | list) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def extract_json_block(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"No JSON found in LLM response:\n{text}")
    return json.loads(cleaned[start : end + 1])


# ---------------------------------------------------------------------------
# 1. Script: LLM call, Hindi cleanup, validation
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = (
    "You are a senior Ayurveda teacher who has studied the Charaka Samhita in Sanskrit and who writes "
    "voice-over scripts in natural, spoken Hindi for a text-to-speech voice. You never invent verses, "
    "numbers or claims. Return ONLY valid JSON."
)


def call_gemini(prompt: str, system: str) -> dict:
    models = [GEMINI_MODEL]
    for m in ("gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-2.0-flash"):
        if m not in models:
            models.append(m)
    last_exc = None
    for model_name in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7},
        }
        resp = requests.post(url, headers={"x-goog-api-key": GEMINI_API_KEY}, json=payload, timeout=90)
        if resp.status_code in (404, 429, 503):
            last_exc = requests.HTTPError(f"{resp.status_code} for {model_name}")
            continue
        resp.raise_for_status()
        return extract_json_block(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
    raise last_exc


def call_openrouter(prompt: str, system: str) -> dict:
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/ayurveda-auto-reels",
        "X-Title": "Charaka Sutrasthana Auto Reels",
    }
    payload = {
        "model": OPENROUTER_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        "temperature": 0.7,
    }
    resp = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload, timeout=90)
    resp.raise_for_status()
    return extract_json_block(resp.json()["choices"][0]["message"]["content"])


def call_llm(prompt: str, system: str = SYSTEM_PROMPT) -> dict:
    """Gemini first (much better Hindi), OpenRouter free model only as a fallback."""
    providers = []
    if GEMINI_API_KEY:
        providers.append(("Gemini", call_gemini))
    if OPENROUTER_API_KEY:
        providers.append(("OpenRouter", call_openrouter))
    if not providers:
        raise RuntimeError("Set GEMINI_API_KEY (recommended) or OPENROUTER_API_KEY.")
    last = None
    for name, fn in providers:
        try:
            print(f"Calling {name}...")
            return fn(prompt, system)
        except Exception as exc:  # noqa: BLE001
            print(f"{name} failed: {exc}")
            last = exc
    raise RuntimeError(f"All LLM providers failed: {last}")


# English / roman words the model sometimes leaves in the script. A Hindi TTS voice reads these badly,
# so they are replaced by Devanagari before speaking. Anything still in Latin letters is rejected.
LATIN_TO_DEVANAGARI = {
    "ayurveda": "आयुर्वेद", "ayurvedic": "आयुर्वेदिक", "charaka": "चरक", "charak": "चरक",
    "samhita": "संहिता", "sutrasthana": "सूत्रस्थान", "vata": "वात", "pitta": "पित्त", "kapha": "कफ",
    "dosha": "दोष", "doshas": "दोष", "agni": "अग्नि", "ojas": "ओज", "dhatu": "धातु",
    "panchakarma": "पंचकर्म", "triphala": "त्रिफला", "ghee": "घी", "tulsi": "तुलसी",
    "ashwagandha": "अश्वगंधा", "amla": "आंवला", "haldi": "हल्दी", "vaidya": "वैद्य",
    "dinacharya": "दिनचर्या", "ritucharya": "ऋतुचर्या", "yavagu": "यवागू", "sneha": "स्नेह",
    "time": "समय", "diet": "आहार", "body": "शरीर", "health": "स्वास्थ्य", "tip": "सुझाव",
    "daily": "रोज़", "digestion": "पाचन", "sleep": "नींद", "water": "पानी",
}

# Hindi phrases that read as a medical promise. Rejected so the model rewrites them.
CLAIM_PATTERNS = ["इलाज", "ठीक हो", "ठीक कर", "दूर भगा", "जड़ से", "गारंटी", "कैंसर", "डायबिटीज", "शुगर", "रामबाण", "चमत्कार"]



HINDI_NUMS = {
    "0": "शून्य", "1": "एक", "2": "दो", "3": "तीन", "4": "चार",
    "5": "पाँच", "6": "छह", "7": "सात", "8": "आठ", "9": "नौ",
    "10": "दस", "11": "ग्यारह", "12": "बारह", "13": "तेरह", "14": "चौदह",
    "15": "पंद्रह", "20": "बीस", "24": "चौबीस", "30": "तीस", "50": "पचास", "100": "सौ",
}
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def digits_to_hindi(t: str) -> str:
    t = t.translate(DEVANAGARI_DIGITS)
    t = re.sub(r"(?:^|\s)(\d+)[.)]\s*", lambda m: f" {HINDI_NUMS.get(m.group(1), m.group(1))} ", t)
    def repl(m):
        num = m.group(0)
        if num in HINDI_NUMS:
            return HINDI_NUMS[num]
        return " ".join(HINDI_NUMS.get(d, d) for d in num)
    return re.sub(r"\d+", repl, t)

def normalize_for_tts(text: str) -> str:
    t = digits_to_hindi(text.replace("|", "।"))
    for src, dst in LATIN_TO_DEVANAGARI.items():
        t = re.sub(rf"\b{re.escape(src)}\b", dst, t, flags=re.IGNORECASE)
    t = re.sub(r"[​‌‍]", "", t)
    for ch in ("…", "...", "—", "–", ":", ";"):
        t = t.replace(ch, ", ")
    t = re.sub(r"[\"'“”‘’()\[\]{}*_#`~/\\<>@]", "", t)
    t = t.replace("\n", " ")
    t = re.sub(r"(?<=[ऀ-ॿ])\.(?=\s|$)", "।", t)
    t = re.sub(r"\s*,\s*", ", ", t)
    t = re.sub(r"(,\s*){2,}", ", ", t)
    t = re.sub(r"\s+([।?!,])", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip(" ,")
    if t and t[-1] not in "।?!":
        t += "।"
    return t


def validate_script_text(script: str) -> None:
    latin = re.findall(r"[A-Za-z]+", script)
    if latin:
        raise ValueError(f"script still has Roman/English words {latin[:5]}. Write them in Devanagari or use Hindi words")
    if re.search(r"[0-9]", script):
        raise ValueError("script has digits. Write numbers as Hindi words")
    words = script.split()
    if not 15 <= len(words) <= 130:
        raise ValueError(f"script has {len(words)} words, it must be 70 to 95")
    for sentence in re.split(r"[।?!]", script):
        if len(sentence.split()) > 22:
            raise ValueError("a sentence is longer than 14 words. Use short spoken sentences")
    hits = [p for p in CLAIM_PATTERNS if p in script]
    if hits:
        raise ValueError(f"script contains medical-claim wording {hits}. Say 'चरक के अनुसार' / 'परंपरा में' instead")


def clean_content(data: dict, strict: bool = True) -> dict:
    for key in ("topic", "script", "scenes", "telegram_caption"):
        if not data.get(key):
            raise ValueError(f"missing key '{key}'")
    data["script"] = normalize_for_tts(str(data["script"]))
    if strict:
        validate_script_text(data["script"])
    else:
        latin = re.findall(r"[A-Za-z]+", data["script"])
        if latin:
            raise ValueError(f"script still has Roman/English words {latin[:5]}.")
    scenes = [str(s).strip() for s in data["scenes"] if str(s).strip()]
    if len(scenes) < SCENE_COUNT:
        raise ValueError(f"need {SCENE_COUNT} scene prompts, got {len(scenes)}")
    data["scenes"] = scenes[:SCENE_COUNT]
    data.setdefault("pexels_query", "ayurveda herbs")
    return data


def build_prompt(chapter_info: dict, previously_covered: list[str]) -> str:
    avoid_str = ", ".join(previously_covered) if previously_covered else "None"
    return f"""
Chapter {chapter_info['chapter']}: {chapter_info['name']} ({chapter_info['chatushka']} Chatushka) of Charaka Samhita Sutrasthana.
Core themes of this chapter: {chapter_info['themes']}
Topics already covered, do NOT repeat: {avoid_str}

Task: choose ONE real teaching from these themes that an ordinary person can relate to, and write a 28 to 32 second
vertical-video voice-over about it.

LANGUAGE RULES (the script is read aloud by a Hindi text-to-speech voice):
1. Pure, simple, spoken Hindi in Devanagari only. No Roman letters, no digits, no emojis, no brackets, no quotes.
2. No English words at all. Use the Hindi word (समय, आहार, पानी, नींद). Sanskrit terms go in Devanagari with the standard
   spelling: आयुर्वेद, चरक संहिता, वात, पित्त, कफ, अग्नि, दोष, धातु, पंचकर्म, ओज.
3. Short sentences of 5 to 10 words, each ending with । (or ? for the hook). Use a comma where a speaker would breathe.
4. Prefer common words. Avoid long Sanskrit compounds and rare conjunct-heavy words that a voice may mispronounce.
5. Tone: a calm, friendly vaidya talking to one person. Not a lecture, not hype.

CONTENT RULES:
1. Structure: (a) hook question the viewer relates to, (b) what Charaka Samhita says about it, (c) one simple safe habit to try
   today, (d) a one-line takeaway.
2. 75 to 90 words in total (enough for a 28 to 32 second voice-over).
3. Only state what the text of this chapter actually teaches. If you are unsure about a detail, speak at the level of the
   general principle. NEVER quote or invent a shloka, verse number or statistic.
4. Say "चरक संहिता के अनुसार" or "आयुर्वेद की परंपरा में". Never say a herb or habit cures, treats or prevents any disease.
   No doses, no medicines, no "stop your medicine" advice.

STYLE REFERENCE ONLY (different topic, do not reuse its sentences):
क्या आप भूख लगे बिना ही खा लेते हैं? चरक संहिता कहती है, पिछला भोजन पचने के बाद ही अगला भोजन करना चाहिए। इससे अग्नि संतुलित रहती है। आज सिर्फ एक बार, भूख का इंतज़ार करके खाइए।

Return strictly valid JSON with exactly these keys:
{{
  "topic": "Short topic title in English + Sanskrit, e.g. 'Agni and mealtime (Matrashitiya)'",
  "script": "the Hindi voice-over, first sentence is the hook",
  "pexels_query": "2-3 word English stock photo keyword like ayurveda herbs tea",
  "scenes": [
    "6 English illustration prompts, one per ~5 seconds of the script, in order: hook, teaching, habit, takeaway. Each: warm ancient Indian Ayurveda botanical art style, soft golden light, one clear subject, NO text or words in the image"
  ],
  "telegram_caption": "2 short lines in simple Hindi (Devanagari) about the idea, plus a one-line educational disclaimer"
}}
"""


def build_edit_prompt(draft: dict) -> str:
    return f"""
Below is a draft voice-over for a Hindi text-to-speech voice. Act as a native Hindi voice-over editor.
Make the "script" sound like a real person speaking: natural word order, everyday words, short sentences, easy to
pronounce, with commas where a speaker pauses. Keep the same idea, keep it 75 to 90 words, and keep every rule:
Devanagari only, no English or Roman letters, no digits, no quotes, no medical claims, no invented verses.
Do not make it more dramatic. Fix anything factually shaky by making it more general.
Return the SAME JSON with the same keys. Only "script" (and "telegram_caption" if it needs it) may change.

DRAFT JSON:
{json.dumps(draft, ensure_ascii=False, indent=2)}
"""


def get_daily_content(chapter_info: dict, previously_covered: list[str]) -> dict:
    base_prompt = build_prompt(chapter_info, previously_covered)
    feedback = ""
    draft = None
    for attempt in range(1, 4):
        try:
            draft = clean_content(call_llm(base_prompt + feedback))
            break
        except ValueError as exc:
            print(f"Draft {attempt} rejected: {exc}")
            feedback = f"\n\nYour previous answer was rejected because: {exc}. Fix this and return the full JSON again."
        except RuntimeError:
            raise
        except Exception as exc:  # noqa: BLE001
            print(f"Draft {attempt} error: {exc}")
            time.sleep(3)
    if draft is None:
        raise RuntimeError("Could not get a valid script from the LLM after 3 tries.")

    if EDIT_PASS:
        try:
            edited = clean_content(call_llm(build_edit_prompt(draft)))
            edited["scenes"] = draft["scenes"]
            edited["pexels_query"] = draft.get("pexels_query", edited.get("pexels_query"))
            edited["topic"] = draft["topic"]
            print("Editor pass applied.")
            return edited
        except Exception as exc:  # noqa: BLE001
            print(f"Editor pass skipped, keeping the first draft: {exc}")
    return draft


# ---------------------------------------------------------------------------
# 2. Images
# ---------------------------------------------------------------------------
def generate_image_cloudflare(prompt: str, out_path: Path) -> bool:
    if not (CF_ACCOUNT_ID and CF_API_TOKEN):
        return False
    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    headers = {"Authorization": f"Bearer {CF_API_TOKEN}"}
    payload = {"prompt": prompt[:2000], "steps": 6}
    resp = requests.post(url, headers=headers, json=payload, timeout=90)
    if resp.status_code != 200:
        print(f"Cloudflare AI HTTP {resp.status_code}: {resp.text[:200]}")
        return False
    content_type = resp.headers.get("Content-Type", "")
    if "application/json" in content_type:
        b64 = resp.json().get("result", {}).get("image")
        if not b64:
            return False
        out_path.write_bytes(base64.b64decode(b64))
    else:
        out_path.write_bytes(resp.content)
    return out_path.exists() and out_path.stat().st_size > 1000


def generate_image_pollinations(prompt: str, out_path: Path, seed: int) -> bool:
    encoded = urllib.parse.quote(prompt)
    if POLLINATIONS_API_KEY:
        url = f"https://gen.pollinations.ai/image/{encoded}?model=flux&width=720&height=1280&seed={seed}"
        headers = {"Authorization": f"Bearer {POLLINATIONS_API_KEY}"}
    else:
        url = f"https://image.pollinations.ai/prompt/{encoded}?width=720&height=1280&seed={seed}&nologo=true"
        headers = {}
    resp = requests.get(url, headers=headers, timeout=90)
    if resp.status_code != 200:
        print(f"Pollinations HTTP {resp.status_code}: {resp.text[:160]}")
        return False
    out_path.write_bytes(resp.content)
    return out_path.exists() and out_path.stat().st_size > 1000


def fetch_image_pexels(query: str, out_path: Path, idx: int) -> bool:
    if not PEXELS_API_KEY:
        return False
    url = f"https://api.pexels.com/v1/search?query={urllib.parse.quote(query)}&orientation=portrait&per_page=5"
    resp = requests.get(url, headers={"Authorization": PEXELS_API_KEY}, timeout=30)
    if resp.status_code != 200:
        return False
    photos = resp.json().get("photos", [])
    if not photos:
        return False
    photo_url = photos[(idx - 1) % len(photos)]["src"]["large2x"]
    img_resp = requests.get(photo_url, timeout=60)
    if img_resp.status_code != 200:
        return False
    out_path.write_bytes(img_resp.content)
    return True


def generate_fallback_card(title: str, out_path: Path, idx: int) -> None:
    palettes = [((24, 52, 42), (48, 92, 70)), ((62, 44, 28), (112, 78, 46)), ((28, 46, 62), (56, 86, 110))]
    c1, c2 = palettes[(idx - 1) % len(palettes)]
    img = Image.new("RGB", (720, 1280))
    draw = ImageDraw.Draw(img)
    for y in range(1280):
        t = y / 1279
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (720, y)], fill=(r, g, b))
    draw.ellipse([160, 440, 560, 840], outline=(218, 185, 115), width=4)
    img.save(out_path, "PNG")




def get_app_screenshots() -> list[Path]:
    if not APP_ASSETS_DIR.exists():
        return []
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    files = sorted(p for p in APP_ASSETS_DIR.iterdir() if p.is_file() and p.suffix.lower() in exts)
    if not files:
        return []
    selected = [files[i % len(files)] for i in range(SCENE_COUNT)]
    print(f"Using {len(files)} app screenshot(s) from assets/app/...")
    return selected

def fetch_scene_images(scenes: list[str], pexels_query: str, topic: str) -> list[Path]:
    paths = []
    for idx, scene_prompt in enumerate(scenes[:SCENE_COUNT], start=1):
        out_path = WORK_DIR / f"scene_{idx}.png"
        ok = False
        try:
            ok = generate_image_cloudflare(scene_prompt, out_path)
        except Exception as exc:
            print(f"Cloudflare error on scene {idx}: {exc}")

        if not ok:
            print(f"Trying Pollinations for scene {idx}...")
            try:
                ok = generate_image_pollinations(scene_prompt, out_path, seed=100 + idx)
                if ok:
                    time.sleep(4)
            except Exception as exc:
                print(f"Pollinations error on scene {idx}: {exc}")

        if not ok:
            print(f"Trying Pexels stock photo for scene {idx}...")
            try:
                ok = fetch_image_pexels(pexels_query or "ayurveda herbs", out_path, idx)
            except Exception as exc:
                print(f"Pexels error on scene {idx}: {exc}")

        if not ok:
            print(f"Generating warm Ayurvedic gradient fallback for scene {idx}...")
            generate_fallback_card(topic, out_path, idx)

        paths.append(out_path)
    return paths


# ---------------------------------------------------------------------------
# 3. Voice and captions
# ---------------------------------------------------------------------------
def get_audio_duration(audio_path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


async def _speak(text: str, audio_path: Path, rate: str) -> None:
    await edge_tts.Communicate(text, TTS_VOICE, rate=rate).save(str(audio_path))


def synthesize_voice(text: str, audio_path: Path, max_secs: float = MAX_VOICE_SECONDS) -> float:
    """Speak the script. If it runs longer than MAX_VOICE_SECONDS, speak it again slightly faster."""
    m = re.match(r"^([+-]?\d+)%$", TTS_RATE.strip())
    rate = int(m.group(1)) if m else 0
    duration = 0.0
    for attempt in range(1, 5):
        spoken = False
        for retry in range(3):
            try:
                asyncio.run(_speak(text, audio_path, f"{rate:+d}%"))
                spoken = audio_path.exists() and audio_path.stat().st_size > 1000
                if spoken:
                    break
            except Exception as exc:  # noqa: BLE001
                print(f"edge-tts error (try {retry + 1}): {exc}")
                time.sleep(3)
        if not spoken:
            raise RuntimeError("edge-tts could not produce audio")
        duration = get_audio_duration(audio_path)
        print(f"Voice: {duration:.1f}s at rate {rate:+d}%")
        if duration <= max_secs or rate >= 25:
            break
        rate = min(25, rate + int((duration / max_secs - 1) * 100) + 3)
    return duration


FUNCTION_WORDS = {"में", "को", "से", "के", "की", "का", "ने", "पर", "है", "हैं", "हो", "भी", "ही", "तो", "और", "या"}


def split_into_phrases(text: str, max_words: int = 5) -> list[str]:
    """Break the script at commas and sentence ends, then into even chunks of at most max_words.
    A chunk never starts with a small linking word (में, को, से...), it stays with the word before it."""
    phrases = []
    for part in re.split(r"(?<=[।?!,])\s+", text):
        words = part.strip(" ।?!,").split()
        if not words:
            continue
        k = math.ceil(len(words) / max_words)
        size = math.ceil(len(words) / k)
        chunks = [words[i : i + size] for i in range(0, len(words), size)]
        for a, b in zip(chunks, chunks[1:]):
            while len(b) > 1 and b[0] in FUNCTION_WORDS and b[0] not in {"और", "या"}:
                a.append(b.pop(0))
        phrases.extend(" ".join(c) for c in chunks if c)
    return phrases


def plan_captions(text: str, audio_duration: float) -> list[tuple[float, float, str]]:
    """Caption timing is shared out by phrase length over the real audio length."""
    phrases = split_into_phrases(text)
    if not phrases:
        return []
    start, end = 0.15, max(audio_duration - 0.2, 1.0)
    weights = [max(len(p.replace(" ", "")), 1) for p in phrases]
    total = sum(weights)
    t = start
    plan = []
    for phrase, w in zip(phrases, weights):
        span = (end - start) * w / total
        plan.append((t, t + span, phrase))
        t += span
    return plan


def find_caption_font() -> str:
    if CAPTION_FONT and Path(CAPTION_FONT).exists():
        return CAPTION_FONT
    try:
        res = subprocess.run(["fc-match", "-f", "%{file}", "Noto Sans Devanagari:bold"],
                             capture_output=True, text=True, check=True)
        if "Devanagari" in res.stdout:
            return res.stdout.strip()
    except Exception:  # noqa: BLE001
        pass
    import glob

    for pattern in (
        "/usr/share/fonts/**/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/**/NotoSansDevanagari*.ttf",
        "/usr/share/fonts/**/Lohit-Devanagari.ttf",
        "/usr/share/fonts/**/FreeSansBold.ttf",
    ):
        hits = glob.glob(pattern, recursive=True)
        if hits:
            return hits[0]
    raise RuntimeError("No Devanagari font found. Install fonts-noto-core or set CAPTION_FONT.")


def make_caption_png(phrase: str, out_path: Path) -> None:
    """Transparent 1080x420 strip with outlined white text. Pillow + raqm shapes Devanagari correctly."""
    if not features.check("raqm"):
        print("WARNING: Pillow has no raqm, Hindi letters may be joined wrongly. apt install libraqm0 libfribidi0")
    engine = ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC
    path = find_caption_font()
    layer = Image.new("RGBA", (1080, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for size in (84, 76, 68, 60):
        font = ImageFont.truetype(path, size, layout_engine=engine)
        lines, cur = [], ""
        for word in phrase.split():
            trial = f"{cur} {word}".strip()
            if d.textlength(trial, font=font) <= 940:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
        if len(lines) <= 2:
            break
    lh = int(size * 1.45)
    y = (420 - lh * len(lines)) // 2
    for line in lines:
        tw = d.textlength(line, font=font)
        d.text(((1080 - tw) / 2, y), line, font=font, fill=(255, 255, 255, 255),
               stroke_width=5, stroke_fill=(0, 0, 0, 255))
        y += lh
    layer.save(out_path)


# ---------------------------------------------------------------------------
# 4. Video
# ---------------------------------------------------------------------------
def render_video(images: list[Path], audio_path: Path, captions: list[tuple[float, float, str]], out_video: Path) -> float:
    audio_dur = get_audio_duration(audio_path)
    duration = audio_dur + 0.5
    seg_dur = duration / len(images)
    fps = 30
    frames_per_seg = max(int(round(seg_dur * fps)), 1)
    step = 0.15 / frames_per_seg  # zoom between 1.00 and 1.15 over one scene

    filter_parts = []
    concat_inputs = []
    fade_dur = 0.45
    n = len(images)
    # Add overlap time for smooth xfade transitions between scenes
    seg_with_fade = seg_dur + (fade_dur if n > 1 else 0.0)
    frames_per_seg = max(int(round(seg_with_fade * fps)), 1)
    step = 0.12 / frames_per_seg

    for i in range(n):
        if i % 2 == 0:
            z_expr = f"min(zoom+{step:.6f},1.12)"
        else:
            z_expr = f"if(lte(on,1),1.12,max(zoom-{step:.6f},1.0))"
        # Upscale 3x (3240x5760) before zoompan so sub-pixel rounding eliminates shaky/jittery motion
        filter_parts.append(
            f"[{i}:v]scale=3240:5760:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop=3240:5760,"
            f"zoompan=z='{z_expr}':d={frames_per_seg}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps},"
            f"setsar=1,format=yuv420p[v{i}]"
        )

    if n == 1:
        filter_parts.append("[v0]copy[vbase]")
    else:
        prev = "v0"
        for i in range(1, n):
            offset = i * seg_dur - fade_dur
            out_lbl = "vbase" if i == n - 1 else f"xf{i}"
            filter_parts.append(
                f"[{prev}][v{i}]xfade=transition=fade:duration={fade_dur:.2f}:offset={max(offset, 0.1):.3f}[{out_lbl}]"
            )
            prev = out_lbl

    caption_pngs = []
    for k, (_, _, phrase) in enumerate(captions):
        png = WORK_DIR / f"caption_{k}.png"
        make_caption_png(phrase, png)
        caption_pngs.append(png)

    last = "vbase"
    for k, (t0, t1, _) in enumerate(captions):
        idx = n + 1 + k  # inputs: n images, 1 audio, then caption strips
        nxt = f"vc{k}"
        filter_parts.append(f"[{last}][{idx}:v]overlay=0:1380:enable='between(t,{t0:.3f},{t1:.3f})'[{nxt}]")
        last = nxt
    filter_parts.append(f"[{last}]format=yuv420p[vout]")
    filter_parts.append(f"[{n}:a]apad=pad_dur=0.5[aout]")

    cmd = ["ffmpeg", "-y"]
    for img in images:
        cmd.extend(["-i", str(img)])  # one frame per image; zoompan makes the frames
    cmd.extend(["-i", str(audio_path)])
    for png in caption_pngs:
        cmd.extend(["-i", str(png)])
    cmd.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        "-t", f"{duration:.3f}",
        str(out_video),
    ])
    subprocess.run(cmd, cwd=str(ROOT), check=True)
    return duration


# ---------------------------------------------------------------------------
# 5. Telegram and main

def fetch_latest_telegram_request(last_update_id: int) -> tuple[int, str | None]:
    """Read newest text message sent by the owner (TELEGRAM_CHAT_ID) to the bot."""
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        return last_update_id, None
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    params = {"offset": last_update_id + 1, "timeout": 5}
    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        updates = resp.json().get("result", [])
    except Exception as exc:  # noqa: BLE001
        print(f"Telegram getUpdates skipped: {exc}")
        return last_update_id, None

    latest_id = last_update_id
    chosen_text = None
    for upd in updates:
        uid = int(upd.get("update_id", 0))
        if uid > latest_id:
            latest_id = uid
        msg = upd.get("message") or upd.get("channel_post") or {}
        chat_id = str(msg.get("chat", {}).get("id", ""))
        text = (msg.get("text") or "").strip()
        if chat_id == str(TELEGRAM_CHAT_ID) and text and not text.startswith("/start"):
            chosen_text = text
    return latest_id, chosen_text


def build_from_custom_input(user_text: str) -> dict:
    """Turn a user-sent Telegram script, /topic, or /promo into a full video payload."""
    is_promo = user_text.lower().startswith("/promo")
    is_topic_only = user_text.lower().startswith("/topic ")
    if is_promo:
        raw = re.sub(r"^/promo\s*", "", user_text, flags=re.I).strip() or "आयुर्वेद और चरक संहिता का सरल ज्ञान अब आपके फोन में"
    elif is_topic_only:
        raw = user_text[7:].strip()
    else:
        raw = re.sub(r"^/script\s+", "", user_text, flags=re.I).strip()

    if is_promo and len(raw.split()) < 14:
        prompt = f"""
Create a warm, trustworthy 28 to 32 second (75-90 words) spoken Hindi promotional Reel script for an Indian Ayurveda mobile app with these highlights: "{raw}".
Rules: Pure Devanagari Hindi only, NO English/Roman letters, NO digits, NO fake claims, short spoken sentences.
Return strictly valid JSON:
{{
  "topic": "The Ayurveda App Promo",
  "script": "75-90 words spoken Devanagari Hindi",
  "pexels_query": "smartphone wellness tea",
  "scenes": [
    "6 vertical 9:16 warm Indian Ayurveda wellness lifestyle and herbal illustration prompts, NO text or words"
  ],
  "telegram_caption": "2 short Hindi lines introducing the app + download link"
}}
"""
        data = clean_content(call_llm(prompt))
        data["is_promo"] = True
        return data

    if is_topic_only or len(raw.split()) < 14:
        prompt = f"""
User requested an Ayurveda/wellness short video on this topic: "{raw}"
Write a clear, natural spoken Hindi (Devanagari only, 75-90 words, ~28-32s) voice-over script with a hook, clear explanation, and safe daily takeaway.
No English letters, no digits, no medical cure claims.
Return strictly valid JSON:
{{
  "topic": "Short title",
  "script": "75-90 words spoken Devanagari Hindi",
  "pexels_query": "2-3 word English stock photo keyword",
  "scenes": [
    "6 vertical 9:16 warm Indian Ayurveda illustration prompts matching the script, NO text or words"
  ],
  "telegram_caption": "2 short Hindi lines + educational disclaimer"
}}
"""
        return clean_content(call_llm(prompt))

    # User sent the full script themselves: keep their exact script (normalized for TTS) & ask LLM only for 4 matching visual scenes
    prompt = f"""
The user wrote this exact Hindi voice-over script for a short video:
"{raw}"

Generate 6 matching vertical 9:16 visual illustration prompts (in English, warm Indian Ayurveda aesthetic, NO text or words in image), a 2-3 word pexels_query, a short topic title, and a 2-line telegram_caption.
Return strictly valid JSON with keys: topic, pexels_query, scenes (6 items), telegram_caption.
"""
    try:
        meta = call_llm(prompt)
    except Exception as exc:  # noqa: BLE001
        print(f"Scene generation fallback ({exc})")
        meta = {
            "topic": "Custom Ayurveda Reel",
            "pexels_query": "ayurveda herbs",
            "scenes": [
                "Vertical 9:16 warm Indian Ayurveda herbs and brass mortar in golden morning light, NO text or words",
                "Vertical 9:16 traditional copper vessel with herbal infusion and fresh tulsi leaves, NO text or words",
                "Vertical 9:16 peaceful sunlit Indian wellness scene with natural spices and wooden bowl, NO text or words",
                "Vertical 9:16 serene golden sunrise over green herbal garden, calm mood, NO text or words",
                "Vertical 9:16 traditional Indian kitchen with brass pots and warm turmeric milk, NO text or words",
                "Vertical 9:16 peaceful morning meditation by sunlit window with green plants, NO text or words",
            ],
            "telegram_caption": raw[:180] + " — शैक्षिक जानकारी के लिए, चिकित्सकीय सलाह नहीं।",
        }
    meta["script"] = raw
    meta["is_promo"] = is_promo
    return clean_content(meta, strict=False)

# ---------------------------------------------------------------------------
def send_to_telegram(video_path: Path, caption: str) -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID.")
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendVideo"
    with open(video_path, "rb") as vf:
        resp = requests.post(
            url,
            data={"chat_id": TELEGRAM_CHAT_ID, "caption": caption[:1024], "supports_streaming": True},
            files={"video": vf},
            timeout=120,
        )
    resp.raise_for_status()
    print("Sent video to Telegram successfully!")


def main() -> None:
    chapters = load_json(CHAPTERS_FILE)
    history = load_json(HISTORY_FILE)

    last_uid = int(history.get("last_telegram_update_id", 0))
    if CUSTOM_TEXT:
        new_uid, tg_text = last_uid, CUSTOM_TEXT
    else:
        new_uid, tg_text = fetch_latest_telegram_request(last_uid)

    if tg_text:
        print(f"Found custom Telegram message (update_id={new_uid}): {tg_text[:80]}...")
        content = build_from_custom_input(tg_text)
        next_ch_num = int(history.get("last_chapter", 0))
        chapter_info = {"name": "Custom Telegram Script"}
        is_custom = True
    else:
        next_ch_num = (int(history.get("last_chapter", 0)) % len(chapters)) + 1
        chapter_info = next(c for c in chapters if c["chapter"] == next_ch_num)
        covered = history.get("covered_topics", {}).get(str(next_ch_num), [])
        print(f"No new Telegram script. Selected Chapter {next_ch_num}: {chapter_info['name']}")
        content = get_daily_content(chapter_info, covered)
        is_custom = False
    print(f"Topic: {content['topic']}")
    print(f"Script: {content['script']}")
    save_json(WORK_DIR / "script.json", content)

    app_imgs = get_app_screenshots() if content.get("is_promo") else []
    images = app_imgs or fetch_scene_images(
        content["scenes"],
        content.get("pexels_query", "ayurveda herbs"),
        content["topic"],
    )

    audio_path = WORK_DIR / "voiceover.mp3"
    target_max = max(MAX_VOICE_SECONDS, len(content["script"].split()) * 0.55) if is_custom else MAX_VOICE_SECONDS
    audio_dur = synthesize_voice(content["script"], audio_path, max_secs=target_max)
    captions = plan_captions(content["script"], audio_dur)

    out_video = WORK_DIR / f"charaka_ch{next_ch_num}.mp4"
    total = render_video(images, audio_path, captions, out_video)
    print(f"Video ready: {out_video.name} ({total:.1f}s)")

    if DRY_RUN:
        print("DRY_RUN=1: skipping Telegram and history.")
        return

    if content.get("is_promo"):
        caption = (
            f"📱 {content['topic']}\n"
            f"📲 Download on Play Store: https://play.google.com/store/apps/details?id=com.theayurveda.app\n\n"
            f"{content['telegram_caption']}"
        )
    else:
        caption = (
            f"🌿 {content['topic']}\n"
            f"📖 Charaka Samhita • Sutrasthana Ch. {next_ch_num} ({chapter_info['name']})\n\n"
            f"{content['telegram_caption']}"
        )
    send_to_telegram(out_video, caption)

    history["last_telegram_update_id"] = new_uid
    if not is_custom:
        history["last_chapter"] = next_ch_num
        history.setdefault("covered_topics", {}).setdefault(str(next_ch_num), []).append(content["topic"])
    save_json(HISTORY_FILE, history)
    print("Updated history.json.")


if __name__ == "__main__":
    main()
