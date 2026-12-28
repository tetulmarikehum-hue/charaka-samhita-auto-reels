"""Ayurveda auto-reels (Dravya + Vyadhi).

One reel per day at 16:00 IST. The type alternates every day:
  • Dravya (drug) from drugs.json  →  next day  →  Vyadhi (disease) from vyadhis.json  →  ...

Each reel is a classroom scene: vaid + 3 students, lip-sync, gestures, info board, strong hook, app CTA.
Telegram delivery + optional on-demand triggers (drug / vyadhi name) via Cloudflare Worker.
"""
import base64
import difflib
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.parse
import wave
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import requests
from PIL import Image

import animator
import audiomix
import visuals as V
from characters import build_all as build_characters

ROOT = Path(__file__).parent
DRUGS_FILE = ROOT / "drugs.json"
VYADHIS_FILE = ROOT / "vyadhis.json"
MCQ_DIR = ROOT / "data" / "mcq"
HISTORY_FILE = ROOT / "history.json"
WORK_DIR = ROOT / "build"
ASSETS = ROOT / "assets"
APP_ASSETS_DIR = ASSETS / "app"
BG_DIR = ASSETS / "backgrounds"
HERB_DIR = ASSETS / "herbs"
CHAR_DIR = ASSETS / "characters"
for _d in (WORK_DIR, BG_DIR, HERB_DIR):
    _d.mkdir(parents=True, exist_ok=True)

import vyadhi as VY
import mcq as MCQ

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free")
EDIT_PASS = os.getenv("EDIT_PASS", "1") != "0"
DRY_RUN = os.getenv("DRY_RUN", "") == "1"  # build the video, skip Telegram and history
OFFLINE_DEMO = os.getenv("OFFLINE_DEMO", "") == "1"  # dev only: no LLM, no AI images, synthetic voice
SKIP_DELIVERY = DRY_RUN or OFFLINE_DEMO

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "").strip()
POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY", "").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
CUSTOM_TEXT = os.getenv("CUSTOM_TEXT", "").strip()
PLAY_STORE_URL = os.getenv("PLAY_STORE_URL", "https://play.google.com/store/apps/details?id=com.theayurveda.app")
YOUTUBE_CHANNEL_URL = (os.getenv("YOUTUBE_CHANNEL_URL", "").strip() or "https://youtube.com/@ayur07verse")
VIDEO_MODE = os.getenv("VIDEO_MODE", "both").strip().lower()  # both | highlight | full

# Edge TTS voices. Only two Hindi voices exist, so the boy student is the male voice with a higher pitch.
VOICES = {
    "vaid": (os.getenv("TTS_VOICE_VAID", "hi-IN-MadhurNeural"), os.getenv("TTS_RATE_VAID", "-4%"), "-2Hz"),
    "chhatra": (os.getenv("TTS_VOICE_CHHATRA", "hi-IN-MadhurNeural"), "+5%", "+14Hz"),
    "chhatra2": (os.getenv("TTS_VOICE_CHHATRA2", "hi-IN-MadhurNeural"), "+3%", "+8Hz"),
    "chhatri": (os.getenv("TTS_VOICE_CHHATRI", "hi-IN-SwaraNeural"), "+4%", "+2Hz"),
    "patient": (os.getenv("TTS_VOICE_PATIENT", "hi-IN-MadhurNeural"), "+1%", "-6Hz"),
}
# AI Voice Director prosody offsets: (rate_delta_pct, pitch_delta_hz)
TONE_PROSODY = {
    "hook": (6, 6),
    "curious": (4, 5),
    "excited": (8, 8),
    "warm": (-2, 0),
    "calm": (-4, -2),
    "serious": (-6, -4),
    "warning": (-7, -5),
}
ALLOWED_TONES = set(TONE_PROSODY)
ALLOWED_BGM = {"calm", "warm", "bright", "mystic"}
SR = 24000
LEAD_IN, GAP, TAIL = 0.45, 0.28, 0.9
MAX_REEL_SECONDS = 58.0
CTA_TEXT_DRUG_HIGHLIGHT = "इस द्रव्य की पूरी जानकारी के लिए यूट्यूब चैनल और आयुर्वर्स, आयुर्वेद का मल्टीवर्स ऐप देखें।"
CTA_TEXT_VYADHI_HIGHLIGHT = "इस व्याधि की पूरी और विस्तृत जानकारी के लिए यूट्यूब चैनल और आयुर्वर्स, आयुर्वेद का मल्टीवर्स ऐप देखें।"
CTA_TEXT_DRUG_FULL = "AIAPGET रिवीज़न के लिए इसे सेव करें और फॉलो करें — पूरे नोट्स और क्विज़ बायो के आयुर्वर्स ऐप लिंक में!"
CTA_TEXT_VYADHI_FULL = "AIAPGET रिवीज़न के लिए इसे सेव करें और फॉलो करें — पूरे नोट्स और क्विज़ बायो के आयुर्वर्स ऐप लिंक में!"
CTA_TEXT = CTA_TEXT_DRUG_HIGHLIGHT  # default, overridden per reel type


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. Drugs: names, lookup, info cards
# ---------------------------------------------------------------------------
def split_name(dravya_naam: str) -> tuple[str, str]:
    m = re.match(r"^(.*)\(([^()]*)\)\s*$", dravya_naam.strip())
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return dravya_naam.strip(), ""


def spoken_name(drug: dict) -> str:
    hi, _ = split_name(drug["dravya_naam"])
    return re.sub(r"\s*-\s*", ", ", hi).replace("(", "").replace(")", "").strip()


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "drug"


def _norm(s: str) -> str:
    return re.sub(r"[\s\-_.()/,]+", "", s.lower().strip())


def drug_keys(d: dict) -> list[str]:
    hi, lat = split_name(d["dravya_naam"])
    keys = [d["dravya_naam"], hi, lat] + re.split(r"[/,]", d.get("hindi_naam", "")) + list(d.get("synonyms", []))
    return [k for k in (_norm(k) for k in keys) if k]


def find_drug(drugs: list, query: str) -> int | None:
    q = _norm(query)
    if len(q) < 2:
        return None
    keys = [drug_keys(d) for d in drugs]
    for i, ks in enumerate(keys):
        if q in ks:
            return i
    for i, ks in enumerate(keys):
        if any(k.startswith(q) for k in ks):
            return i
    if len(q) >= 3:
        for i, ks in enumerate(keys):
            if any(q in k for k in ks):
                return i
    flat = [(k, i) for i, ks in enumerate(keys) for k in ks]
    close = difflib.get_close_matches(q, [k for k, _ in flat], n=1, cutoff=0.72)
    if close:
        return next(i for k, i in flat if k == close[0])
    return None


def _join(v) -> str:
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v if str(x).strip())
    return str(v or "").strip()


def build_cards(d: dict) -> dict[str, tuple[str, list[str]]]:
    rp = d.get("ras_panchak", {}) or {}
    yog = d.get("visesh_yog") or d.get("vis_yog") or []
    cards = {}
    intro = []
    if d.get("hindi_naam"):
        intro.append(f"हिंदी नाम: {d['hindi_naam']}")
    if d.get("synonyms"):
        intro.append(f"पर्याय: {_join(d['synonyms'][:3])}")
    if d.get("projyang"):
        intro.append(f"उपयोगी अंग: {_join(d['projyang'])}")
    if intro:
        cards["intro"] = ("परिचय", intro)
    pk = []
    for label, key in (("रस", "ras"), ("गुण", "guna"), ("वीर्य", "virya"), ("विपाक", "vipak")):
        if rp.get(key):
            pk.append(f"{label}: {_join(rp[key])}")
    if pk:
        cards["panchak"] = ("रस पंचक", pk)
    if d.get("karma"):
        cards["karma"] = ("कर्म", [str(k) for k in d["karma"][:4]])
    if d.get("aamik_prayog"):
        cards["prayog"] = ("आमयिक प्रयोग", [str(k) for k in d["aamik_prayog"][:3]])
    if yog:
        cards["yog"] = ("विशेष योग", [str(k) for k in yog[:4]])
    if d.get("identification"):
        cards["pehchan"] = ("पहचान", [str(d["identification"])])
    return cards


# ---------------------------------------------------------------------------
# 2. Script: LLM, Hindi cleanup, validation
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = (
    "You are a senior Ayurveda (Dravyaguna) teacher who writes short classroom dialogues in natural spoken Hindi for "
    "text-to-speech voices. You only use facts that are given to you and never invent verses, numbers or claims. "
    "Return ONLY valid JSON."
)


def extract_json_block(text: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*", "", text.strip())
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"No JSON found in LLM response:\n{text[:300]}")
    return json.loads(cleaned[start: end + 1])


def call_gemini(prompt: str, system: str) -> dict:
    models = [GEMINI_MODEL] + [m for m in ("gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash") if m != GEMINI_MODEL]
    last_exc = None
    for model_name in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8},
        }
        resp = requests.post(url, headers={"x-goog-api-key": GEMINI_API_KEY}, json=payload, timeout=90)
        if resp.status_code in (404, 429, 500, 503):
            last_exc = requests.HTTPError(f"{resp.status_code} for {model_name}")
            continue
        resp.raise_for_status()
        return extract_json_block(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
    raise last_exc


def call_openrouter(prompt: str, system: str) -> dict:
    headers = {"Authorization": f"Bearer {OPENROUTER_API_KEY}", "Content-Type": "application/json",
               "HTTP-Referer": "https://github.com/ayurveda-auto-reels", "X-Title": "Dravyaguna Auto Reels"}
    payload = {"model": OPENROUTER_MODEL, "temperature": 0.8,
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    resp = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload, timeout=90)
    resp.raise_for_status()
    return extract_json_block(resp.json()["choices"][0]["message"]["content"])


def call_llm(prompt: str, system: str = SYSTEM_PROMPT) -> dict:
    providers = []
    if GEMINI_API_KEY:
        providers.append(("Gemini", call_gemini))
    if OPENROUTER_API_KEY:
        providers.append(("OpenRouter", call_openrouter))
    if not providers:
        raise RuntimeError("Set GEMINI_API_KEY (primary) or OPENROUTER_API_KEY.")
    last = None
    for name, fn in providers:
        try:
            print(f"Calling {name}...")
            return fn(prompt, system)
        except Exception as exc:  # noqa: BLE001
            print(f"{name} failed: {exc}")
            last = exc
    raise RuntimeError(f"All LLM providers failed: {last}")


LATIN_TO_DEVANAGARI = {
    "ayurveda": "आयुर्वेद", "ayurvedic": "आयुर्वेदिक", "charaka": "चरक", "charak": "चरक", "samhita": "संहिता",
    "vata": "वात", "pitta": "पित्त", "kapha": "कफ", "dosha": "दोष", "agni": "अग्नि", "ojas": "ओज", "dhatu": "धातु",
    "ras": "रस", "rasa": "रस", "guna": "गुण", "virya": "वीर्य", "vipak": "विपाक", "vipaka": "विपाक",
    "karma": "कर्म", "nidan": "निदान", "samprapti": "सम्प्राप्ति", "lakshan": "लक्षण", "chikitsa": "चिकित्सा",
    "pathya": "पथ्य", "apathya": "अपथ्य", "dravya": "द्रव्य", "vyadhi": "व्याधि",
    "ghee": "घी", "tulsi": "तुलसी", "amla": "आंवला", "haldi": "हल्दी", "vaidya": "वैद्य", "app": "ऐप",
    "youtube": "यूट्यूब", "video": "वीडियो", "ok": "ठीक", "wow": "वाह", "guru": "गुरु", "ji": "जी",
}
# wording that sounds like a cure or a guarantee. Rejected so the model rewrites it.
CLAIM_PATTERNS = ["इलाज", "ठीक हो", "ठीक कर", "दूर भगा", "जड़ से", "गारंटी", "कैंसर", "रामबाण", "चमत्कार", "100%"]
HINDI_0_99 = [
    "शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ",
    "दस", "ग्यारह", "बारह", "तेरह", "चौदह", "पंद्रह", "सोलह", "सत्रह", "अठारह", "उन्नीस",
    "बीस", "इक्कीस", "बाईस", "तेईस", "चौबीस", "पच्चीस", "छब्बीस", "सत्ताईस", "अट्ठाईस", "उनतीस",
    "तीस", "इकतीस", "बत्तीस", "तैंतीस", "चौंतीस", "पैंतीस", "छत्तीस", "सैंतीस", "अड़तीस", "उनतालीस",
    "चालीस", "इकतालीस", "बयालीस", "तैंतालीस", "चौवालीस", "पैंतालीस", "छियालीस", "सैंतालीस", "अड़तालीस", "उनचास",
    "पचास", "इक्यावन", "बावन", "तिरेपन", "चौवन", "पचपन", "छप्पन", "सत्तावन", "अट्ठावन", "उनसठ",
    "साठ", "इकसठ", "बासठ", "तिरेसठ", "चौंसठ", "पैंसठ", "छियासठ", "सड़सठ", "अड़सठ", "उनहत्तर",
    "सत्तर", "इकहत्तर", "बहत्तर", "तिहत्तर", "चौहत्तर", "पचहत्तर", "छिहत्तर", "सतहत्तर", "अठहत्तर", "उनासी",
    "अस्सी", "इक्यासी", "बयासी", "तिरासी", "चौरासी", "पचासी", "छियासी", "सत्तासी", "अट्ठासी", "नवासी",
    "नब्बे", "इक्यानवे", "बानवे", "तिरानवे", "चौरानवे", "पचानवे", "छियानवे", "सत्तानवे", "अट्ठानवे", "निन्यानवे",
]
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def digits_to_hindi(t: str) -> str:
    t = t.translate(DEVANAGARI_DIGITS)

    def repl(m):
        n = m.group(0)
        val = int(n)
        if val == 100:
            return "सौ"
        if 0 <= val < 100:
            return HINDI_0_99[val]
        return " ".join(HINDI_0_99[int(c)] for c in n)
    return re.sub(r"\d+", repl, t)


# Phonetic adjustments applied ONLY to TTS input (captions keep pure Sanskrit/Hindi spelling)
_TTS_PRONOUNCE = (
    ("विशेषतः", "विशेषतह"),
    ("सामान्यतः", "सामान्यतह"),
    ("प्रायः", "प्रायह"),
    ("अंततः", "अंततह"),
    ("पुनः", "पुनह"),
    ("दुःख", "दुख"),
    ("निः", "निह "),
    ("हृदय", "ह्रिदय"),
    ("हृद्य", "ह्रिद्य"),
    ("हृद्रोग", "ह्रिद्रोग"),
    ("गृध्रसी", "ग्रिध्रसी"),
    ("घृत", "घ्रित"),
    ("कृमि", "क्रिमि"),
    ("वृष्य", "व्रिश्य"),
    ("वृद्धि", "व्रिद्धि"),
    ("मृदु", "म्रिदु"),
    ("तृष्णा", "त्रिष्णा"),
    ("ऋतु", "रितु"),
    ("ऋषि", "रिषि"),
)


def tts_pronounce(text: str) -> str:
    t = text.replace("॰", "").replace("ऽ", "")
    for src, dst in _TTS_PRONOUNCE:
        t = t.replace(src, dst)
    # Clean remaining visarga so TTS does not swallow or glitch on it
    t = re.sub(r"ः(?=\s|[।?!,]|$)", "ह", t)
    t = t.replace("ः", "")
    return t


def normalize_for_tts(text: str) -> str:
    t = digits_to_hindi(text.replace("|", "।"))
    for src, dst in LATIN_TO_DEVANAGARI.items():
        t = re.sub(rf"\b{re.escape(src)}\b", dst, t, flags=re.IGNORECASE)
    # drop emoji, zero-width and variation-selector characters the TTS voice would stumble on
    t = re.sub("[\u200b\u200c\u200d\u2060\ufeff\ufe0f\u2600-\u27bf\U0001f000-\U0001faff]", "", t)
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


def validate_line(text: str, check_claims: bool = True) -> None:
    latin = re.findall(r"[A-Za-z]+", text)
    if latin:
        raise ValueError(f"line still has Roman/English words {latin[:5]}. Use Devanagari only")
    for sentence in re.split(r"[।?!]", text):
        if len(sentence.split()) > 20:
            raise ValueError("a sentence is longer than 20 words. Use short spoken sentences")
    hits = [p for p in CLAIM_PATTERNS if p in text]
    if check_claims and hits:
        raise ValueError(f"contains cure/guarantee wording {hits}. Say 'ग्रंथों में बताया गया है' instead")


ALLOWED_WHO = {"vaid", "chhatra", "chhatra2", "chhatri"}


def _clean_tone(raw_tone: str, who: str, idx: int) -> str:
    t = str(raw_tone or "").strip().lower()
    if t in ALLOWED_TONES:
        return t
    if idx == 0:
        return "hook"
    return "warm" if who == "vaid" else "curious"


def clean_dialogue(data: dict, cards: dict) -> dict:
    lines = data.get("lines")
    if not isinstance(lines, list) or not 5 <= len(lines) <= 11:
        raise ValueError("'lines' must be a list of 5 to 11 dialogue lines")
    out, words = [], 0
    for i, ln in enumerate(lines):
        who = str(ln.get("who", "")).strip().lower()
        if who not in ALLOWED_WHO:
            raise ValueError(f"line {i + 1}: 'who' must be one of vaid, chhatra, chhatra2, chhatri")
        text = normalize_for_tts(str(ln.get("text", "")))
        if len(text.split()) < 2:
            raise ValueError(f"line {i + 1} is empty")
        validate_line(text)
        card = str(ln.get("card", "")).strip().lower()
        tone = _clean_tone(ln.get("tone", ""), who, i)
        out.append({"who": who, "text": text, "card": card if card in cards else "", "tone": tone})
        words += len(text.split())
    if out[0]["who"] != "chhatra":
        raise ValueError("line 1 must be the student (chhatra) asking the hook question")
    if not any(l["who"] == "vaid" for l in out):
        raise ValueError("need vaid lines")
    if not 50 <= words <= 105:
        raise ValueError(f"dialogue has {words} words, it must be 60 to 95")
    hook = normalize_for_tts(str(data.get("hook_text", ""))) or out[0]["text"]
    if re.search(r"[A-Za-z]", hook) or len(hook.split()) > 10:
        hook = out[0]["text"]
    bgm = str(data.get("bgm", "")).strip().lower()
    return {"lines": out, "hook_text": hook, "bgm": bgm if bgm in ALLOWED_BGM else "", "telegram_caption": str(data.get("telegram_caption", "")).strip()}


def build_prompt(drug: dict, cards: dict, avoid_hooks: list[str]) -> str:
    facts = {k: v for k, v in drug.items() if k not in ("botanical_name", "family")}
    return f"""
DRUG DATA (the ONLY facts you may use, from an Ayurveda Dravyaguna textbook):
{json.dumps(facts, ensure_ascii=False, indent=1)}

Spoken name of the drug in Devanagari: {spoken_name(drug)}
Cards available on the classroom board (use these keys in "card"): {", ".join(cards.keys())}

Task: write a short classroom scene for a vertical reel. A vaid (teacher) teaches students. Speakers:
  "chhatra" = first curious boy student, "chhatra2" = second boy student (green shirt), "chhatri" = girl student, "vaid" = the teacher.
The viewers are Ayurveda students and learners. The reel must make them WANT to listen to the end.

STRUCTURE (8 to 10 snappy lines, 70 to 98 words in total — FAST PING-PONG, HIGH RETENTION):
1. chhatra: a SCROLL-STOPPING SPOKEN HOOK right at the start (NO greeting like "नमस्ते" or "आज हम पढ़ेंगे"!).
   ALWAYS follow this proven high-retention curiosity formula using THIS drug's real synonyms + main karma from the data:
   - Example style: "ग्रंथों में सरस्वती और वयस्था नाम से प्रसिद्ध ब्राह्मी को मेध्य रसायन क्यों कहा गया है?"
   - Or: "ग्रंथों में [पर्याय 1] और [पर्याय 2] नाम से प्रसिद्ध [द्रव्य] को [मुख्य कर्म] क्यों कहा गया है?"
   Keep it natural, dramatic, and easy to speak aloud (one crisp question, <= 18 words).
2. vaid: drops a crisp 1-line twist that rewards the hook and makes viewers keep watching (card "intro" or "pehchan").
3. chhatra2: quick curious nudge (4 to 8 words) keeping the pace lively — e.g. "अरे वाह! इसके गुण और रस क्या हैं?"
4. vaid: smooth flowing ras, guna, virya, vipak (card "panchak").
5. vaid: key karma in everyday relatable language (card "karma").
6. chhatri: excited reaction + quick question (4 to 8 words) — e.g. "तो इसे किन कामों में उपयोगी माना गया है?"
7. vaid: 1-2 textbook uses or famous yog (card "prayog" or "yog").
8. vaid: catchy memory trick + INTERACTIVE COMMENT PROMPT asking viewers directly (e.g. "क्या आपने इसे कभी देखा या इस्तेमाल किया है? कमेंट में हाँ या ना ज़रूर लिखें!"). (Do NOT mention any app; that line is added later.)

LANGUAGE & SPOKEN FLOW RULES (read aloud by a Hindi voice):
- Pure spoken Hindi in Devanagari only. No Roman letters, no digits, no emojis, no quotes, no brackets.
- Sound like a charismatic, natural Hindi teacher — NEVER like a choppy textbook list!
- BAD (choppy): "रस तिक्त है। गुण लघु है। वीर्य उष्ण है।"
- GOOD (flowing): "इसका रस पंचक है, तिक्त मधुर कटु रस, लघु स्निग्ध गुण, उष्ण वीर्य, और मधुर विपाक।"
- NEVER repeat "है।" or "माना गया है" back-to-back. Use natural connectors ("और", "तो", "साथ ही") and commas for smooth rhythm.
- Student lines must feel genuinely curious/excited (e.g., "वाह गुरुजी! तो इसका आमयिक प्रयोग किसमें होता है?"), not robotic.
- Use "गुरुजी" for the vaid. Sanskrit terms in Devanagari (रस, गुण, वीर्य, विपाक, कफ, वात, पित्त).
CONTENT RULES:
- Use ONLY the data above. If unsure, speak in general. Never invent a verse, number, dose or statistic.
- Say "ग्रंथों में" or "द्रव्यगुण के अनुसार". Never say it cures, treats or removes any disease; say "उपयोगी माना गया है".
- No doses and no advice to stop any medicine.
{"- Hooks already used, do not repeat them: " + " | ".join(avoid_hooks[-6:]) if avoid_hooks else ""}

VOICE & DELIVERY DIRECTION (you are also the Voice Director):
- Pick "bgm" mood for this drug: "calm" | "warm" | "bright" | "mystic".
- For EVERY line, pick "tone" to control speaking speed & pitch:
  "hook" (punchy fast opener), "curious" (questioning), "excited" (energetic reaction),
  "warm" (friendly teaching), "calm" (steady explanation), "serious" (important clinical fact), "warning" (caution).

Return strictly valid JSON with exactly these keys:
{{
  "hook_text": "the hook as a punchy on-screen line, max 9 words, Devanagari",
  "bgm": "calm|warm|bright|mystic",
  "lines": [{{"who": "chhatra", "text": "...", "card": "intro", "tone": "hook"}}, ...],
  "telegram_caption": "2 short lines in simple Hindi about this drug"
}}
"""



def build_dravya_hook_line(drug: dict) -> str:
    """High-retention spoken opener in the proven Grantha-synonym + main-karma curiosity format."""
    name = spoken_name(drug)
    syns = [
        re.sub(r"\s*\([^)]*\)", "", str(x)).strip()
        for x in (drug.get("synonyms") or [])
        if str(x).strip()
    ]
    syns = [s for s in syns if s and s != name and name not in s and not re.search(r"[A-Za-z]", s)]
    karmas = [
        re.sub(r"\s*\([^)]*\)", "", str(k)).strip()
        for k in (drug.get("karma") or [])
        if str(k).strip()
    ]
    karmas = [k for k in karmas if k and "शामक" not in k and "नाशक" not in k and not re.search(r"[A-Za-z]", k)]
    if not karmas:
        karmas = [
            re.sub(r"\s*\([^)]*\)", "", str(k)).strip()
            for k in (drug.get("karma") or [])
            if str(k).strip() and not re.search(r"[A-Za-z]", str(k))
        ]
    main_karma = karmas[0] if karmas else "इतना ख़ास"
    if len(syns) >= 2:
        return f"ग्रंथों में {syns[0]} और {syns[1]} नाम से प्रसिद्ध {name} को {main_karma} क्यों कहा गया है?"
    if len(syns) == 1:
        return f"ग्रंथों में {syns[0]} नाम से प्रसिद्ध {name} को {main_karma} क्यों कहा गया है?"
    return f"आख़िर ग्रंथों में {name} को {main_karma} क्यों कहा गया है?"


def template_dialogue(drug: dict, cards: dict) -> dict:
    """Facts-only fallback script built straight from the data, used if the LLM is down or keeps failing."""
    name = spoken_name(drug)
    rp = drug.get("ras_panchak", {}) or {}
    lines = []

    def add(who, text, card=""):
        text = normalize_for_tts(text)
        try:
            validate_line(text)
        except ValueError:
            return
        lines.append({"who": who, "text": text, "card": card if card in cards else ""})

    ident = drug.get("identification")
    add("chhatra", build_dravya_hook_line(drug), "intro")
    syn = [x for x in drug.get("synonyms", []) if x.strip() and x.strip() not in name][:3]
    add("vaid", f"शाबाश! {name} को {_join(syn)} नामों से भी जाना जाता है।" if syn else f"शाबाश! आज हम {name} को समझेंगे।", "intro")
    if ident:
        add("vaid", f"पहचान सुनिए, {ident}", "pehchan")
    pk = [f"रस {_join(rp['ras'])}" if rp.get("ras") else "", f"गुण {_join(rp['guna'])}" if rp.get("guna") else "",
          f"वीर्य {_join(rp['virya'])}" if rp.get("virya") else "", f"विपाक {_join(rp['vipak'])}" if rp.get("vipak") else ""]
    pk = [p for p in pk if p]
    if pk:
        add("vaid", "इसका रस पंचक है, " + ", ".join(pk) + "।", "panchak")
    if drug.get("karma"):
        add("chhatra2", "गुरुजी, इसके मुख्य कर्म क्या बताए गए हैं?", "karma")
        add("vaid", "इसके कर्म हैं, " + _join(drug["karma"][:3]) + "।", "karma")
    add("chhatri", "वाह गुरुजी, कितना रोचक है!")
    for p in (drug.get("aamik_prayog") or [])[:2]:
        add("vaid", f"ग्रंथों में बताया गया है, {p}।" if "उपयोगी" in p else f"ग्रंथों में इसे {p} उपयोगी माना गया है।", "prayog")
        if any(l["card"] == "prayog" for l in lines):
            break
    add("vaid", f"याद रखिए, {name} का रस पंचक और कर्म, बस यही कुंजी है।", "panchak")
    if len(lines) < 5:
        raise RuntimeError("Not enough data to build a fallback script")
    return {"lines": lines, "hook_text": lines[0]["text"], "telegram_caption": f"आज का द्रव्य, {name}। पूरे नोट्स और क्विज़ के लिए डाउनलोड करें AyurVerse — आयुर्वेद का मल्टीवर्स!"}


def get_dialogue(drug: dict, cards: dict, history: dict) -> dict:
    if OFFLINE_DEMO:
        return template_dialogue(drug, cards)
    prompt = build_prompt(drug, cards, history.get("recent_hooks", []))
    feedback, draft = "", None
    for attempt in range(1, 4):
        try:
            draft = clean_dialogue(call_llm(prompt + feedback), cards)
            break
        except ValueError as exc:
            print(f"Draft {attempt} rejected: {exc}")
            feedback = f"\n\nYour previous answer was rejected because: {exc}. Fix this and return the full JSON again."
        except RuntimeError as exc:
            print(f"LLM unavailable: {exc}")
            break
        except Exception as exc:  # noqa: BLE001
            print(f"Draft {attempt} error: {exc}")
            time.sleep(3)
    if draft is None:
        print("Using the facts-only template script.")
        return template_dialogue(drug, cards)
    if EDIT_PASS:
        try:
            edit_prompt = (
                "Below is a classroom dialogue for Hindi text-to-speech voices. Act as a native Hindi voice director & editor. "
                "Rewrite choppy 'X है। Y है। Z है।' or repeated 'माना गया है' textbook clauses into smooth, natural comma-separated spoken Hindi "
                "(e.g., 'तिक्त मधुर कटु रस, लघु स्निग्ध गुण, उष्ण वीर्य, और मधुर विपाक।'). Keep high energy in the hook and student reactions. Keep the "
                "same speakers, same order, same number of lines and the same facts. Keep all rules: Devanagari only, no digits, "
                "no cure claims.\nReturn the SAME JSON keys.\n\n" + json.dumps(draft, ensure_ascii=False, indent=1))
            edited = clean_dialogue(call_llm(edit_prompt), cards)
            if [l["who"] for l in edited["lines"]] == [l["who"] for l in draft["lines"]]:
                for a, b in zip(edited["lines"], draft["lines"]):
                    a["card"] = b["card"]
                    if not a.get("tone"):
                        a["tone"] = b.get("tone", "warm")
                edited["bgm"] = edited.get("bgm") or draft.get("bgm", "")
                edited["telegram_caption"] = edited["telegram_caption"] or draft["telegram_caption"]
                print("Editor pass applied.")
                return edited
        except Exception as exc:  # noqa: BLE001
            print(f"Editor pass skipped: {exc}")
    return draft



def build_full_cards(d: dict) -> dict[str, tuple[str, list[str]]]:
    """Build granular board cards covering ALL information of the drug."""
    rp = d.get("ras_panchak", {}) or {}
    yog = d.get("visesh_yog") or d.get("vis_yog") or []
    cards: dict[str, tuple[str, list[str]]] = {}

    intro = []
    if d.get("hindi_naam"):
        intro.append(f"हिंदी नाम: {d['hindi_naam']}")
    if d.get("synonyms"):
        intro.append(f"पर्याय: {_join(d['synonyms'][:5])}")
    if d.get("projyang"):
        intro.append(f"प्रयोज्यांग: {_join(d['projyang'])}")
    if intro:
        cards["intro"] = ("परिचय", intro)

    if d.get("identification"):
        cards["pehchan"] = ("पहचान", [str(d["identification"])[:110]])

    pk = []
    for label, key in (("रस", "ras"), ("गुण", "guna"), ("वीर्य", "virya"), ("विपाक", "vipak")):
        if rp.get(key):
            pk.append(f"{label}: {_join(rp[key])}")
    if pk:
        cards["panchak"] = ("रस पंचक", pk)

    karma = [str(k) for k in (d.get("karma") or []) if str(k).strip()]
    for i in range(0, len(karma), 4):
        part = (i // 4) + 1
        key = "karma" if part == 1 else f"karma_{part}"
        title = "कर्म" if part == 1 else f"कर्म ({part})"
        cards[key] = (title, karma[i: i + 4])

    prayog = [str(p) for p in (d.get("aamik_prayog") or []) if str(p).strip()]
    for i in range(0, len(prayog), 3):
        part = (i // 3) + 1
        key = "prayog" if part == 1 else f"prayog_{part}"
        title = "आमयिक प्रयोग" if part == 1 else f"आमयिक प्रयोग ({part})"
        cards[key] = (title, prayog[i: i + 3])

    yogs = [str(y) for y in yog if str(y).strip()]
    for i in range(0, len(yogs), 4):
        part = (i // 4) + 1
        key = "yog" if part == 1 else f"yog_{part}"
        title = "विशेष योग" if part == 1 else f"विशेष योग ({part})"
        cards[key] = (title, yogs[i: i + 4])

    return cards


def _clean_sentence_length(text: str, max_words: int = 18) -> str:
    """Split overly long sentences at commas or word boundaries so TTS & validate_line stay happy."""
    out = []
    for sent in re.split(r"(?<=[।?!])\s*", text):
        sent = sent.strip()
        if not sent:
            continue
        words = sent.split()
        if len(words) <= max_words:
            out.append(sent)
        else:
            for i in range(0, len(words), max_words):
                chunk = " ".join(words[i: i + max_words]).strip(" ,")
                if chunk and chunk[-1] not in "।?!":
                    chunk += "।"
                out.append(chunk)
    return " ".join(out)


def clean_full_dialogue(data: dict, cards: dict) -> dict:
    """Validation for multi-minute full videos (no line/word upper cap)."""
    lines = data.get("lines")
    if not isinstance(lines, list) or len(lines) < 6:
        raise ValueError("'lines' must have at least 6 dialogue lines for full video")
    out = []
    for i, ln in enumerate(lines):
        who = str(ln.get("who", "")).strip().lower()
        if who not in ALLOWED_WHO:
            raise ValueError(f"line {i + 1}: 'who' must be one of vaid, chhatra, chhatra2, chhatri")
        text = _clean_sentence_length(normalize_for_tts(str(ln.get("text", ""))), max_words=18)
        if len(text.split()) < 2:
            continue
        validate_line(text)
        card = str(ln.get("card", "")).strip().lower()
        tone = _clean_tone(ln.get("tone", ""), who, i)
        out.append({"who": who, "text": text, "card": card if card in cards else "", "tone": tone})
    if len(out) < 6:
        raise ValueError("too few valid lines after cleanup")
    if not any(l["who"] == "vaid" for l in out):
        raise ValueError("need vaid lines")
    hook = normalize_for_tts(str(data.get("hook_text", ""))) or out[0]["text"]
    if re.search(r"[A-Za-z]", hook) or len(hook.split()) > 12:
        hook = out[0]["text"]
    bgm = str(data.get("bgm", "")).strip().lower()
    return {"lines": out, "hook_text": hook, "bgm": bgm if bgm in ALLOWED_BGM else "", "telegram_caption": str(data.get("telegram_caption", "")).strip()}


def build_full_prompt(drug: dict, cards: dict, avoid_hooks: list[str]) -> str:
    facts = {k: v for k, v in drug.items() if k not in ("botanical_name", "family")}
    card_keys = ", ".join(cards.keys())
    return f"""
DRUG DATA (the ONLY facts you may use, from an Ayurveda Dravyaguna textbook):
{json.dumps(facts, ensure_ascii=False, indent=1)}

Spoken name of the drug in Devanagari: {spoken_name(drug)}
Available board card keys (use these in "card"): {card_keys}

Task: write a COMPLETE, IN-DEPTH classroom teaching session (no time limit — 14 to 26 lines) covering EVERY SINGLE fact in the drug data above.
Speakers: "chhatra" (boy 1), "chhatra2" (boy 2, green shirt), "chhatri" (girl), "vaid" (senior teacher).

STRUCTURE (Complete 90-120s Dravyaguna Lecture — NO facts skipped, lively ping-pong!):
1. chhatra: SCROLL-STOPPING SPOKEN HOOK right in line 1 (NO "नमस्ते" / "आज विस्तार से बताइए" opener!).
   ALWAYS use the proven Grantha-synonym + main-karma curiosity formula from THIS drug's real data (card: intro):
   - Winning example: "ग्रंथों में सरस्वती और वयस्था नाम से प्रसिद्ध ब्राह्मी को मेध्य रसायन क्यों कहा गया है?"
   - Pattern: "ग्रंथों में [दो प्रमुख पर्याय] नाम से प्रसिद्ध [द्रव्य नाम] को [प्रमुख कर्म] क्यों कहा गया है?"
   Start the video DIRECTLY with this question spoken clearly and energetically.
2. vaid: Hindi name, identification (पहचान), and useful part (प्रयोज्यांग) in natural story-like Hindi (card: pehchan).
3. vaid: ALL key synonyms (पर्याय) from the data (card: intro).
4. chhatra2: excited curiosity nudge asking for full Ras Panchak & Karma (card: panchak).
5. vaid: complete Ras Panchak — रस, गुण, वीर्य, विपाक — plus dosha karma (card: panchak).
6. vaid: ALL Karma actions clearly in natural flowing sentences (cards: karma / karma_2).
7. chhatri: enthusiastic reaction asking about clinical uses (आमयिक प्रयोग) & famous formulations (योग) (card: prayog).
8. vaid: ALL Aamik Prayog items clearly without skipping any (cards: prayog / prayog_2).
9. chhatri: quick follow-up asking for the famous yog (card: yog).
10. vaid: ALL Visesh Yog formulations from the data (cards: yog / yog_2).
11. vaid: catchy rhyming MEMORY TRICK + direct interactive comment question (e.g., "क्या आपने कभी इसका उपयोग किया है? कमेंट में हाँ या ना ज़रूर लिखें!"). (Educational disclaimer + YouTube/App CTA is added automatically at the end.)

LANGUAGE RULES:
- Pure spoken Hindi in Devanagari ONLY. No Roman letters, no digits, no emojis, no quotes, no brackets.
- Short spoken sentences (<= 16 words per sentence) ending with । or ?.
- Say "ग्रंथों में" or "द्रव्यगुण के अनुसार". Never say it cures/treats; say "उपयोगी माना गया है".
{"- Hooks already used, do not repeat: " + " | ".join(avoid_hooks[-6:]) if avoid_hooks else ""}

VOICE & DELIVERY DIRECTION:
- Pick "bgm": "calm" | "warm" | "bright" | "mystic".
- For EVERY line, pick "tone": "hook" | "curious" | "excited" | "warm" | "calm" | "serious" | "warning".

Return strictly valid JSON:
{{
  "hook_text": "punchy title/hook in Devanagari (max 10 words)",
  "bgm": "calm|warm|bright|mystic",
  "lines": [{{"who": "chhatra", "text": "...", "card": "intro", "tone": "hook"}}, ...],
  "telegram_caption": "2-line Hindi summary of this complete video"
}}
"""


def template_full_dialogue(drug: dict, cards: dict) -> dict:
    """Complete facts-only fallback for the full Dravya video."""
    name = spoken_name(drug)
    rp = drug.get("ras_panchak", {}) or {}
    lines = []

    def add(who, text, card=""):
        text = re.sub(r"\([^)]*[A-Za-z][^)]*\)", "", str(text or ""))
        text = re.sub(r"[A-Za-z]+", "", text)
        text = _clean_sentence_length(normalize_for_tts(text), max_words=18)
        try:
            validate_line(text)
        except ValueError:
            return
        lines.append({"who": who, "text": text, "card": card if card in cards else ""})

    add("chhatra", build_dravya_hook_line(drug), "intro")
    syn = [x for x in drug.get("synonyms", []) if x.strip() and x.strip() not in name]
    proj = _join(drug.get("projyang", []))
    intro_msg = f"बहुत बढ़िया, आज हम {name} का पूरा द्रव्यगुण अध्ययन करेंगे।"
    if syn:
        intro_msg += f" इसके प्रमुख पर्याय हैं, {_join(syn[:5])}।"
    if proj:
        intro_msg += f" इसका प्रयोज्यांग है, {proj}।"
    add("vaid", intro_msg, "intro")

    if drug.get("identification"):
        add("vaid", f"इसकी पहचान सुनिए, {drug['identification']}।", "pehchan")

    pk = [f"रस {_join(rp['ras'])}" if rp.get("ras") else "", f"गुण {_join(rp['guna'])}" if rp.get("guna") else "",
          f"वीर्य {_join(rp['virya'])}" if rp.get("virya") else "", f"विपाक {_join(rp['vipak'])}" if rp.get("vipak") else ""]
    pk = [x for x in pk if x]
    if pk:
        add("chhatri", "गुरुजी, इसका रस पंचक क्या होता है?", "panchak")
        add("vaid", "इसका रस पंचक है, " + ", ".join(pk) + "।", "panchak")

    karma = [str(k) for k in (drug.get("karma") or []) if str(k).strip()]
    if karma:
        add("chhatra2", "और इसके मुख्य कर्म क्या बताए गए हैं?", "karma")
        for i in range(0, len(karma), 4):
            ckey = "karma" if i == 0 else f"karma_{(i // 4) + 1}"
            add("vaid", "इसके प्रमुख कर्म हैं, " + _join(karma[i: i + 4]) + "।", ckey)

    prayog = [str(x) for x in (drug.get("aamik_prayog") or []) if str(x).strip()]
    if prayog:
        add("chhatri", "द्रव्यगुण के अनुसार इसके आमयिक प्रयोग कौन-कौन से हैं?", "prayog")
        for i in range(0, len(prayog), 3):
            ckey = "prayog" if i == 0 else f"prayog_{(i // 3) + 1}"
            add("vaid", "ग्रंथों के अनुसार यह " + _join(prayog[i: i + 3]) + " में उपयोगी माना गया है।", ckey)

    yogs = [str(y) for y in (drug.get("visesh_yog") or drug.get("vis_yog") or []) if str(y).strip()]
    if yogs:
        add("chhatra2", "गुरुजी, इसके प्रमुख विशेष योग भी बताइए।", "yog")
        for i in range(0, len(yogs), 4):
            ckey = "yog" if i == 0 else f"yog_{(i // 4) + 1}"
            add("vaid", "इसके प्रमुख विशेष योग हैं, " + _join(yogs[i: i + 4]) + "।", ckey)

    add("vaid", f"इस प्रकार {name} का रस पंचक, कर्म, प्रयोग और विशेष योग परीक्षा के लिए अत्यंत महत्वपूर्ण हैं।", "intro")
    return {"lines": lines, "hook_text": f"{name} की संपूर्ण जानकारी", "telegram_caption": f"🌿 {name} — संपूर्ण परिचय, रस पंचक, कर्म, प्रयोग व विशेष योग।"}



def load_preloaded_script(kind: str, key: str, cards: dict) -> dict | None:
    """Load verified pre-written script from data/scripts_drugs.json or data/scripts_vyadhis.json."""
    fname = "scripts_drugs.json" if kind == "drug" else "scripts_vyadhis.json"
    path = Path(__file__).parent / "data" / fname
    if not path.exists():
        return None
    try:
        bank = json.loads(path.read_text(encoding="utf-8"))
        raw = bank.get(key)
        if not raw or not raw.get("lines"):
            return None
        lines = []
        for l in raw["lines"]:
            ck = l.get("card", "")
            lines.append({
                "who": l.get("who", "vaid"),
                "text": l.get("text", ""),
                "card": ck if ck in cards else "",
                "tone": l.get("tone", "warm"),
            })
        return {
            "lines": lines,
            "hook_text": raw.get("hook_text") or lines[0]["text"],
            "bgm": raw.get("bgm", "warm"),
            "telegram_caption": raw.get("telegram_caption", ""),
        }
    except Exception as exc:  # noqa: BLE001
        print(f"Preloaded script load failed ({fname}/{key}): {exc}")
        return None


def get_full_dialogue(drug: dict, cards: dict, history: dict) -> dict:
    pre = load_preloaded_script("drug", drug.get("dravya_naam", ""), cards)
    if pre:
        print(f"Using preloaded script for drug: {drug.get('dravya_naam', '')} ({len(pre['lines'])} lines)")
        return pre
    if OFFLINE_DEMO:
        return template_full_dialogue(drug, cards)
    prompt = build_full_prompt(drug, cards, history.get("recent_hooks", []))
    feedback, draft = "", None
    for attempt in range(1, 4):
        try:
            draft = clean_full_dialogue(call_llm(prompt + feedback), cards)
            break
        except ValueError as exc:
            print(f"Full drug draft {attempt} rejected: {exc}")
            feedback = f"\n\nPrevious answer rejected: {exc}. Fix and return full JSON."
        except RuntimeError as exc:
            print(f"LLM unavailable: {exc}")
            break
        except Exception as exc:  # noqa: BLE001
            print(f"Full drug draft {attempt} error: {exc}")
            time.sleep(3)
    if draft is None:
        print("Using full drug template script.")
        return template_full_dialogue(drug, cards)
    return draft


# ---------------------------------------------------------------------------
# 3. AI assets (generated once, cached in the repo)
# ---------------------------------------------------------------------------
def _valid_image(path: Path) -> bool:
    try:
        with Image.open(path) as im:
            im.verify()
        return path.stat().st_size > 5000
    except Exception:  # noqa: BLE001
        return False


def generate_image_cloudflare(prompt: str, out_path: Path) -> bool:
    if not (CF_ACCOUNT_ID and CF_API_TOKEN):
        return False
    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    resp = requests.post(url, headers={"Authorization": f"Bearer {CF_API_TOKEN}"}, json={"prompt": prompt[:2000], "steps": 6}, timeout=120)
    if resp.status_code != 200:
        print(f"Cloudflare AI HTTP {resp.status_code}: {resp.text[:200]}")
        return False
    if "application/json" in resp.headers.get("Content-Type", ""):
        b64 = resp.json().get("result", {}).get("image")
        if not b64:
            return False
        out_path.write_bytes(base64.b64decode(b64))
    else:
        out_path.write_bytes(resp.content)
    return _valid_image(out_path)


def generate_image_pollinations(prompt: str, out_path: Path, seed: int, w: int, h: int) -> bool:
    enc = urllib.parse.quote(prompt)
    if POLLINATIONS_API_KEY:
        url = f"https://gen.pollinations.ai/image/{enc}?model=flux&width={w}&height={h}&seed={seed}"
        headers = {"Authorization": f"Bearer {POLLINATIONS_API_KEY}"}
    else:
        url = f"https://image.pollinations.ai/prompt/{enc}?width={w}&height={h}&seed={seed}&nologo=true"
        headers = {}
    resp = requests.get(url, headers=headers, timeout=120)
    if resp.status_code != 200:
        print(f"Pollinations HTTP {resp.status_code}: {resp.text[:160]}")
        return False
    out_path.write_bytes(resp.content)
    return _valid_image(out_path)


def ai_image(prompt: str, out_path: Path, seed: int, w: int, h: int) -> bool:
    """Try Cloudflare FLUX, then Pollinations. Returns True and leaves the file at out_path on success."""
    tmp = out_path.with_suffix(".tmp.png")
    for name, fn in (("Cloudflare", lambda: generate_image_cloudflare(prompt, tmp)),
                     ("Pollinations", lambda: generate_image_pollinations(prompt, tmp, seed, w, h))):
        try:
            if fn():
                tmp.replace(out_path)
                print(f"AI image saved: {out_path.relative_to(ROOT)} ({name})")
                return True
        except Exception as exc:  # noqa: BLE001
            print(f"{name} image error: {exc}")
    tmp.unlink(missing_ok=True)
    return False


def get_background(variant: int = 0) -> Image.Image:
    """Pick today's background from the rotation (see animator.LOOKS); fall back if a file is missing."""
    order = [animator.background_name_for(variant), "gurukul_warm.png", "gurukul_evening.png", "gurukul.png", "simple_warm.png"]
    for name in order:
        path = BG_DIR / name
        if path.exists() and _valid_image(path):
            print(f"Background: {name}")
            return Image.open(path).convert("RGB")
    path = BG_DIR / "gurukul.png"
    if not OFFLINE_DEMO:
        prompt = ("Flat 2D cartoon illustration, interior of a traditional Indian Ayurveda gurukul classroom, warm golden sunlight "
                  "through an arched window, wooden shelves with herb jars, hanging marigold garlands, terracotta floor, cozy, "
                  "colourful, EMPTY room with no people, no text, no letters, vertical 9:16 composition")
        if ai_image(prompt, path, 11, 720, 1280):
            return Image.open(path).convert("RGB")
    print("Using the built-in gurukul background.")
    if hasattr(V, "make_fallback_bg"):
        return V.make_fallback_bg()
    return V.procedural_background() if hasattr(V, "procedural_background") else V.make_fallback_bg()


def get_herb(idx: int, drug: dict) -> Image.Image:
    hi, lat = split_name(drug["dravya_naam"])
    path = HERB_DIR / f"{idx:03d}_{slugify(lat or hi)}.png"
    if path.exists() and _valid_image(path):
        return Image.open(path).convert("RGB")
    if not OFFLINE_DEMO:
        prompt = (f"Beautiful flat 2D vector illustration of the Ayurvedic medicinal plant {drug.get('botanical_name', '')} "
                  f"({lat}), showing its leaves, flowers and the useful part, on a warm cream parchment background, clean outlines, "
                  f"rich natural colours, the plant centered and small with wide empty margins around it, no text, no letters")
        if ai_image(prompt, path, 100 + idx, 1024, 768):
            return Image.open(path).convert("RGB")
    print("Using the built-in herb badge.")
    return V.procedural_herb(hi, idx)


def get_app_images() -> list[Image.Image]:
    if not APP_ASSETS_DIR.exists():
        return []
    files = sorted(p for p in APP_ASSETS_DIR.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})
    return [Image.open(p).convert("RGB") for p in files]


# ---------------------------------------------------------------------------
# 4. Voice (one file per line), timeline, lip-sync envelope
# ---------------------------------------------------------------------------
def probe_duration(path: Path) -> float:
    res = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1",
                          str(path)], capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def decode_pcm(path: Path) -> np.ndarray:
    res = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True)
    return np.frombuffer(res.stdout, dtype=np.int16).astype(np.float32) / 32768.0


async def _speak(text: str, path: Path, voice: str, rate: str, pitch: str) -> None:
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(path))


def fake_speech(text: str, who: str) -> np.ndarray:
    """Dev-only voice: syllable-like bursts so the lip-sync can be tested offline."""
    n_syll = max(3, len(text.replace(" ", "")) // 2)
    dur_s = 0.17
    out = []
    rnd = np.random.default_rng(len(text))
    base = {"vaid": 140, "chhatra": 210, "chhatra2": 185, "chhatri": 250}[who]
    for _ in range(n_syll):
        t = np.arange(int(SR * dur_s)) / SR
        env = np.sin(np.pi * t / dur_s) ** 2 * rnd.uniform(0.35, 0.9)
        out.append(0.5 * env * np.sin(2 * np.pi * base * rnd.uniform(0.9, 1.2) * t))
        if rnd.random() < 0.15:
            out.append(np.zeros(int(SR * 0.12)))
    return np.concatenate(out).astype(np.float32)


GEMINI_TTS_VOICES = {"vaid": "Orus", "chhatra": "Puck", "chhatra2": "Fenrir", "chhatri": "Leda"}


def _gemini_tts(text: str, who: str, tone: str = "") -> np.ndarray | None:
    if not GEMINI_API_KEY:
        return None
    vname = GEMINI_TTS_VOICES.get(who, "Orus")
    style_hint = f"Speak in a {tone} Hindi tone: " if tone else ""
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent"
    payload = {
        "contents": [{"parts": [{"text": f"{style_hint}{text}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": vname}}},
        },
    }
    try:
        r = requests.post(url, headers={"x-goog-api-key": GEMINI_API_KEY}, json=payload, timeout=45)
        if r.status_code != 200:
            print(f"Gemini TTS HTTP {r.status_code}: {r.text[:140]}")
            return None
        b64 = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
        import base64 as _b64
        pcm = np.frombuffer(_b64.b64decode(b64), dtype=np.int16).astype(np.float32) / 32768.0
        return pcm if len(pcm) > 1000 else None
    except Exception as exc:  # noqa: BLE001
        print(f"Gemini TTS failed ({who}): {exc}")
        return None


def _gtts_fallback(text: str, who: str, path: Path, rate_val: int) -> np.ndarray:
    from gtts import gTTS
    raw_mp3 = path.with_suffix(".gtts.mp3")
    gTTS(text=text, lang="hi").save(str(raw_mp3))
    # Subtle per-speaker pitch & tempo shift via ffmpeg so characters remain distinct
    pitch_mul = {"vaid": 0.94, "chhatra": 1.12, "chhatra2": 1.05, "chhatri": 1.18}.get(who, 1.0)
    tempo = max(0.8, min(1.5, (1.0 + rate_val / 100.0) / pitch_mul))
    af = f"asetrate={SR}*{pitch_mul:.3f},aresample={SR},atempo={tempo:.3f}"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw_mp3), "-af", af, str(path)],
        check=True,
    )
    raw_mp3.unlink(missing_ok=True)
    return decode_pcm(path)


def speak_line(text: str, who: str, path: Path, rate_bump: int = 0, tone: str = "") -> np.ndarray:
    if OFFLINE_DEMO:
        return fake_speech(text, who)
    pcm = _gemini_tts(text, who, tone)
    if pcm is not None:
        return pcm
    text = tts_pronounce(text)
    import asyncio
    voice, rate, pitch = VOICES[who]
    mr = re.match(r"^([+-]?\d+)%$", rate)
    mp_ = re.match(r"^([+-]?\d+)Hz$", pitch)
    dr, dp = TONE_PROSODY.get(str(tone or "").lower(), (0, 0))
    rate_val = max(-25, min(35, (int(mr.group(1)) if mr else 0) + rate_bump + dr))
    pitch_val = max(-20, min(25, (int(mp_.group(1)) if mp_ else 0) + dp))
    pitch_str = f"{pitch_val:+d}Hz"
    attempts = [(voice, f"{rate_val:+d}%", pitch_str), (voice, f"{rate_val:+d}%", pitch_str), (voice, "+0%", "+0Hz")]
    for retry, (v, r, p) in enumerate(attempts, 1):
        try:
            asyncio.run(_speak(text, path, v, r, p))
            if path.exists() and path.stat().st_size > 1000:
                return decode_pcm(path)
        except Exception as exc:  # noqa: BLE001
            print(f"edge-tts error (try {retry}): {exc}")
            time.sleep(2 * retry)
    print(f"edge-tts unavailable for '{who}', falling back to gTTS...")
    try:
        return _gtts_fallback(text, who, path, rate_val)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Both edge-tts and gTTS failed: {exc}") from exc


def build_audio(lines: list[dict], rate_bump: int = 0):
    """Speak every line, place them on a timeline, return (wav path, LineT list, duration, per-frame envelope)."""
    segs = [speak_line(l["text"], l["who"], WORK_DIR / f"line_{i}.mp3", rate_bump, l.get("tone", "")) for i, l in enumerate(lines)]
    timeline, chunks = [], []
    total = int(SR * LEAD_IN)
    chunks.append(np.zeros(total, dtype=np.float32))
    for i, (l, seg) in enumerate(zip(lines, segs)):
        start = total / SR
        chunks.append(seg)
        total += len(seg)
        end = total / SR
        timeline.append((l, start, end))
        gap = np.zeros(int(SR * (TAIL if i == len(lines) - 1 else GAP)), dtype=np.float32)
        chunks.append(gap)
        total += len(gap)
    audio = np.concatenate(chunks)
    peak = float(np.abs(audio).max()) or 1.0
    audio = audio / peak * 0.92
    duration = len(audio) / SR
    # per-frame loudness for the mouth. Normalised to the loud syllables of the whole reel.
    win = SR // animator.FPS
    n = int(math.ceil(duration * animator.FPS))
    rms = np.array([np.sqrt(np.mean(audio[i * win: (i + 1) * win] ** 2)) if i * win < len(audio) else 0.0 for i in range(n)])
    speech = rms[rms > 0.02]
    ref = float(np.percentile(speech, 90)) if len(speech) else 1.0
    env = np.clip(rms / max(ref, 1e-4), 0, 1)
    env = np.convolve(env, np.array([0.25, 0.5, 0.25]), mode="same")
    return audio, timeline, duration, env


def write_wav(path: Path, audio: np.ndarray) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())


def sfx_plan(timeline):
    ev = [(0.05, "whoosh", 0.45), (0.35, "ding", 0.4)]
    last_card = None
    for i, (l, start, _end) in enumerate(timeline):
        c = l.get("card") or ""
        if i == len(timeline) - 1:
            ev.append((start - 0.1, "chime", 0.5))
        elif c and c != last_card and i > 0:
            ev.append((start - 0.05, "swipe", 0.35))
            ev.append((start + 0.25, "pop", 0.25))
        if c:
            last_card = c
        if l["who"] in ("chhatri", "chhatra2") and i > 0:
            ev.append((start + 0.02, "sparkle", 0.25))
    return ev


FUNCTION_WORDS = {"में", "को", "से", "के", "की", "का", "ने", "पर", "है", "हैं", "हो", "भी", "ही", "तो", "या"}


def split_into_phrases(text: str, max_words: int = 4) -> list[str]:
    phrases = []
    for part in re.split(r"(?<=[।?!,])\s+", text):
        words = part.strip(" ।?!,").split()
        if not words:
            continue
        k = math.ceil(len(words) / max_words)
        size = math.ceil(len(words) / k)
        chunks = [words[i: i + size] for i in range(0, len(words), size)]
        for a, b in zip(chunks, chunks[1:]):
            while len(b) > 1 and b[0] in FUNCTION_WORDS:
                a.append(b.pop(0))
        phrases.extend(" ".join(c) for c in chunks if c)
    return phrases


def plan_phrases(text: str, start: float, end: float) -> list[tuple[float, float, str]]:
    phrases = split_into_phrases(text)
    if not phrases:
        return []
    end = max(end - 0.03, start + 0.3)
    weights = [max(len(p.replace(" ", "")), 1) for p in phrases]
    total, t, plan = sum(weights), start, []
    for p, w in zip(phrases, weights):
        span = (end - start) * w / total
        plan.append((t, t + span, p))
        t += span
    return plan


# ---------------------------------------------------------------------------
# 5. Telegram
# ---------------------------------------------------------------------------
def send_message(text: str) -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        return
    try:
        requests.post(f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
                      json={"chat_id": TELEGRAM_CHAT_ID, "text": text[:4000]}, timeout=30)
    except Exception as exc:  # noqa: BLE001
        print(f"Telegram message failed: {exc}")


def send_to_telegram(video_path: Path, caption: str) -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID.")
    size_mb = video_path.stat().st_size / (1024 * 1024)
    print(f"Uploading {video_path.name} ({size_mb:.1f} MB) to Telegram...")
    attempts = [
        ("sendVideo", "video", {"chat_id": TELEGRAM_CHAT_ID, "caption": caption[:1024],
                                "supports_streaming": True, "width": V.W, "height": V.H}, 0),
        ("sendVideo", "video", {"chat_id": TELEGRAM_CHAT_ID, "caption": caption[:1024],
                                "supports_streaming": True, "width": V.W, "height": V.H}, 8),
        ("sendDocument", "document", {"chat_id": TELEGRAM_CHAT_ID, "caption": caption[:1024]}, 15),
    ]
    last_exc = None
    for i, (method, field, data, wait_s) in enumerate(attempts, 1):
        if wait_s:
            print(f"Retrying Telegram upload in {wait_s}s ({method}, attempt {i}/{len(attempts)})...")
            time.sleep(wait_s)
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"
        try:
            with open(video_path, "rb") as vf:
                resp = requests.post(url, data=data, files={field: vf}, timeout=(30, 600))
            if resp.status_code in (429, 500, 502, 503, 504):
                last_exc = requests.HTTPError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                print(f"Telegram temporary error ({method}): {last_exc}")
                continue
            resp.raise_for_status()
            print(f"Sent video to Telegram successfully via {method}!")
            return
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError, requests.exceptions.RequestException) as exc:
            last_exc = exc
            print(f"Telegram upload failed ({method}, attempt {i}/{len(attempts)}): {exc}")
    raise last_exc


# ---------------------------------------------------------------------------
# 6. Main – supports both Dravya (drug) and Vyadhi (disease) reels
# ---------------------------------------------------------------------------
def ensure_characters() -> None:
    if not (CHAR_DIR / "vaid_head.png").exists():
        print("Character sprites missing, generating them...")
        build_characters(CHAR_DIR)


def _next_topic_type(history: dict) -> str:
    """Alternate topic reels between Dravya ('drug') and Vyadhi ('vyadhi')."""
    last = str(history.get("last_topic_type") or "").strip().lower()
    if not last:
        topics = [m.get("type") for m in (history.get("made") or []) if m.get("mode") == "next" and m.get("type") in ("drug", "vyadhi")]
        last = topics[-1] if topics else ""
    return "vyadhi" if last == "drug" else "drug"


def topic_left(history: dict, kind: str, total: int) -> bool:
    return int(history.get(f"next_{kind}_index", 0)) < total


def pick_topic_type(history: dict, n_drugs: int, n_vyadhis: int) -> str | None:
    """Alternate Dravya/Vyadhi; skip a list that is finished; None when both are finished."""
    first = _next_topic_type(history)
    for kind in (first, "vyadhi" if first == "drug" else "drug"):
        if topic_left(history, kind, n_drugs if kind == "drug" else n_vyadhis):
            return kind
    return None


def notify_once(history: dict, key: str, text: str) -> None:
    done = history.setdefault("notified", [])
    if key in done:
        return
    print(text)
    if not SKIP_DELIVERY:
        send_message(text)
        done.append(key)
        save_json(HISTORY_FILE, history)


def parse_request(text: str, drugs: list, vyadhis: list, history: dict):
    """Returns (reel_type, mode, payload).
    reel_type: daily | mcq | drug | vyadhi
    mode: next | named | invalid
    """
    t = (text or "").strip()
    low = t.lower()

    if low.startswith("/mcq") or low.startswith("/quiz") or low.startswith("/aiapget") or low in ("mcq", "quiz"):
        return "mcq", "next", None

    if low.startswith("/vyadhi") or low.startswith("/disease") or low.startswith("/व्याधि"):
        q = t.split(maxsplit=1)[1] if " " in t else ""
        if not q or q.lower() in ("next", "/next"):
            return "vyadhi", "next", None
        idx = VY.find_vyadhi(vyadhis, q)
        return ("vyadhi", "named", idx) if idx is not None else ("vyadhi", "invalid", q)

    if low.startswith("/drug") or low.startswith("/dravya") or low.startswith("/द्रव्य"):
        q = t.split(maxsplit=1)[1] if " " in t else ""
        if not q or q.lower() in ("next", "/next"):
            return "drug", "next", None
        idx = find_drug(drugs, q)
        return ("drug", "named", idx) if idx is not None else ("drug", "invalid", q)

    if low.startswith("/next") or not t:
        forced = os.getenv("REEL_TYPE", "").strip().lower()
        if forced in ("mcq", "quiz", "aiapget"):
            return "mcq", "next", None
        if forced in ("drug", "dravya"):
            return "drug", "next", None
        if forced in ("vyadhi", "disease"):
            return "vyadhi", "next", None
        if forced == "topic":
            return "topic", "next", None
        return "daily", "next", None

    if t.startswith("/"):
        return "drug", "invalid", t

    idx = find_drug(drugs, t)
    if idx is not None:
        return "drug", "named", idx
    idx = VY.find_vyadhi(vyadhis, t)
    if idx is not None:
        return "vyadhi", "named", idx
    return "drug", "invalid", t


def get_vyadhi_dialogue(v: dict, cards: dict, history: dict) -> dict:
    if OFFLINE_DEMO:
        return VY.template_vyadhi_dialogue(v, cards)
    prompt = VY.build_vyadhi_prompt(v, cards, history.get("recent_hooks", []))
    feedback, draft = "", None
    for attempt in range(1, 4):
        try:
            raw = call_llm(prompt + feedback, system=VY.VYADHI_SYSTEM)
            lines = raw.get("lines") or []
            if len(lines) < 4:
                raise ValueError("too few lines")
            for idx_l, ln in enumerate(lines):
                ln["text"] = normalize_for_tts(ln.get("text", ""))
                validate_line(ln["text"])
                ln["tone"] = _clean_tone(ln.get("tone", ""), ln.get("who", "vaid"), idx_l)
            raw["hook_text"] = normalize_for_tts(raw.get("hook_text") or lines[0]["text"])
            raw["telegram_caption"] = normalize_for_tts(raw.get("telegram_caption") or "")
            draft = raw
            break
        except ValueError as exc:
            print(f"Vyadhi draft {attempt} rejected: {exc}")
            feedback = f"\n\nPrevious answer rejected: {exc}. Fix and return full JSON."
        except Exception as exc:  # noqa: BLE001
            print(f"Vyadhi draft {attempt} error: {exc}")
            time.sleep(2)
    if draft is None:
        print("Using vyadhi template script.")
        return VY.template_vyadhi_dialogue(v, cards)
    return draft


def get_vyadhi_full_dialogue(v: dict, cards: dict, history: dict) -> dict:
    pre = load_preloaded_script("vyadhi", v.get("id") or v.get("disease_name_hindi", ""), cards)
    if pre:
        print(f"Using preloaded script for vyadhi: {v.get('disease_name_hindi', '')} ({len(pre['lines'])} lines)")
        return pre
    if OFFLINE_DEMO:
        return clean_full_dialogue(VY.template_vyadhi_full_dialogue(v, cards), cards)
    prompt = VY.build_vyadhi_full_prompt(v, cards, history.get("recent_hooks", []))
    feedback, draft = "", None
    for attempt in range(1, 4):
        try:
            raw = call_llm(prompt + feedback, system=VY.VYADHI_SYSTEM)
            draft = clean_full_dialogue(raw, cards)
            break
        except ValueError as exc:
            print(f"Vyadhi full draft {attempt} rejected: {exc}")
            feedback = f"\n\nPrevious answer rejected: {exc}. Fix and return full JSON."
        except Exception as exc:  # noqa: BLE001
            print(f"Vyadhi full draft {attempt} error: {exc}")
            time.sleep(2)
    if draft is None:
        print("Using vyadhi full template script.")
        return clean_full_dialogue(VY.template_vyadhi_full_dialogue(v, cards), cards)
    return draft


def _ensure_telegram_size(video_path: Path, max_mb: float = 48.0) -> None:
    """Re-encode at higher CRF if a very long full video exceeds Telegram's 50 MB bot limit."""
    limit = int(max_mb * 1024 * 1024)
    if not video_path.exists() or video_path.stat().st_size <= limit:
        return
    tmp = video_path.with_suffix(".compressed.mp4")
    print(f"Compressing {video_path.name} ({video_path.stat().st_size / 1e6:.1f} MB) for Telegram...")
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(video_path),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(tmp),
    ], check=True)
    tmp.replace(video_path)
    print(f"Compressed size: {video_path.stat().st_size / 1e6:.1f} MB")


def _render_variant(
    *,
    kind: str,  # "highlight" | "full"
    reel_type: str,
    topic_key: str,
    topic_name: str,
    title_hi: str,
    title_sub: str,
    title_family: str,
    cards: dict,
    dialogue: dict,
    cta_text: str,
    board_pic: Image.Image,
    app_imgs: list[Image.Image],
    variant: int,
    patient_id: str = "",
) -> tuple[Path, float]:
    is_highlight = (kind == "highlight")
    print(f"\n--- Rendering {kind.upper()} ({reel_type}: {topic_name}) ---")
    for l in dialogue["lines"]:
        print(f"  {l['who']:8s} [{l.get('card') or '-':10s}] {l['text']}")

    lines = list(dialogue["lines"]) + [{"who": "vaid", "text": cta_text, "card": "cta"}]
    save_json(WORK_DIR / f"script_{kind}.json", {
        "type": reel_type,
        "kind": kind,
        "topic": topic_name,
        "lines": lines,
        "hook_text": dialogue["hook_text"],
    })

    audio, timeline, duration, env = build_audio(lines, rate_bump=6 if is_highlight else 0)
    if is_highlight and duration > MAX_REEL_SECONDS:
        print(f"Highlight is {duration:.1f}s, speaking a bit faster...")
        audio, timeline, duration, env = build_audio(lines, rate_bump=14)
    ai_bgm = str(dialogue.get("bgm", "")).strip().lower()
    bgm_name = ai_bgm if ai_bgm in ALLOWED_BGM else audiomix.pick_bgm("yog" if reel_type == "drug" else "gyan", seed=variant)
    mixed = audiomix.mix_reel(
        audio, SR, bgm=bgm_name, sfx_events=sfx_plan(timeline),
        speech_env=env, env_fps=animator.FPS, bgm_gain=0.10, seed=variant,
    )
    wav_path = WORK_DIR / f"voice_{kind}.wav"
    write_wav(wav_path, mixed)
    print(f"Audio ready ({kind}, bgm={bgm_name}): {duration:.1f}s")

    line_objs = [
        animator.LineT(
            who=l["who"], start=start, end=end,
            card=l.get("card", ""), phrases=plan_phrases(l["text"], start, end),
        )
        for (l, start, end) in timeline
    ]

    card_imgs = {k: V.make_card(title, rows) for k, (title, rows) in cards.items()}
    if "intro" not in card_imgs:
        card_imgs["intro"] = V.make_card("आज का पाठ", [title_hi])

    if is_highlight:
        cta_card = V.make_card("AyurVerse - आयुर्वेद का मल्टीवर्स", ["पूरा वीडियो देखें", "यूट्यूब चैनल व AyurVerse ऐप पर"])
    else:
        cta_card = V.make_card("AyurVerse - आयुर्वेद का मल्टीवर्स", ["पूरे नोट्स और क्विज़ एक जगह", "यूट्यूब चैनल सब्सक्राइब करें", "प्ले स्टोर से AyurVerse डाउनलोड करें"])

    brand = "AyurVerse  |  व्याधि" if reel_type == "vyadhi" else "AyurVerse  |  द्रव्यगुण"
    scene = animator.Scene(
        lines=line_objs, envelope=env, duration=duration, variant=variant,
        background=get_background(variant), herb=board_pic,
        title_layer=V.make_title(re.sub(r"\s*-\s*", " - ", title_hi), title_sub, title_family),
        hook_layer=V.make_hook_banner(dialogue["hook_text"]), cards=card_imgs,
        cta_images=app_imgs or [board_pic], cta_card=cta_card, cta_start=timeline[-1][1],
        brand=brand, patient_id=patient_id,
    )

    out_video = WORK_DIR / f"reel_{topic_key}_{kind}.mp4"
    t0 = time.time()
    animator.render_video(scene, wav_path, out_video, crf=20 if is_highlight else 24)
    if not is_highlight:
        _ensure_telegram_size(out_video)
    print(f"Video ready: {out_video.name} ({duration:.1f}s, rendered in {time.time() - t0:.0f}s)")
    return out_video, duration


def _build_caption(reel_type: str, kind: str, title_hi: str, tg_summary: str) -> str:
    if reel_type == "mcq":
        icon = "🧠"
        tag = "#AIAPGET #Ayurveda #BAMS #MCQ #आयुर्वेद"
    else:
        icon = "🩺" if reel_type == "vyadhi" else "🌿"
        tag = "#आयुर्वेद #व्याधि #Ayurveda" if reel_type == "vyadhi" else "#आयुर्वेद #द्रव्यगुण #Ayurveda"
    badge = "🔥 HIGHLIGHT" if kind == "highlight" else "🎬 FULL VIDEO (Complete Info)"
    yt_line = f"📺 YouTube: {YOUTUBE_CHANNEL_URL}\n" if YOUTUBE_CHANNEL_URL else "📺 हमारे यूट्यूब चैनल पर भी उपलब्ध!\n"
    return (
        f"{badge} | {icon} {title_hi}\n{tg_summary}\n\n"
        f"{yt_line}"
        f"📲 ऐप: {PLAY_STORE_URL}\n\n{tag}\n"
        f"ℹ️ शैक्षिक जानकारी, चिकित्सकीय सलाह नहीं।"
    )


def main() -> None:
    ensure_characters()
    drugs = load_json(DRUGS_FILE)
    vyadhis_raw = load_json(VYADHIS_FILE)
    vyadhis = vyadhis_raw["chapters"] if isinstance(vyadhis_raw, dict) else vyadhis_raw

    history = load_json(HISTORY_FILE) if HISTORY_FILE.exists() else {}
    history.setdefault("next_drug_index", 0)
    history.setdefault("next_vyadhi_index", 0)
    history.setdefault("last_topic_type", "")
    history.setdefault("made", [])
    history.setdefault("recent_hooks", [])

    reel_type, mode, payload = parse_request(CUSTOM_TEXT, drugs, vyadhis, history)

    if mode == "invalid":
        print(f"Could not understand request: {payload}")
        send_message(
            f"⚠️ '{payload}' samajh nahi aaya.\n"
            f"• Dravya: नाम भेजें या /drug अश्वगंधा\n"
            f"• MCQ Quiz: /mcq ya /quiz\n"
            f"• /vyadhi <naam> → disease reel\n"
            f"• /next → आज का पूरा सेट (3 MCQ quiz + 1 Dravya/Vyadhi)"
        )
        return

    history.setdefault("reel_count", len(history["made"]))

    if reel_type in ("mcq", "topic", "daily"):
        errors = []
        if reel_type in ("mcq", "daily"):
            try:
                run_mcq(history, mode)
            except Exception as exc:  # noqa: BLE001  - a quiz failure must not block the topic reel
                if reel_type == "mcq":
                    raise
                import traceback
                traceback.print_exc()
                errors.append(f"quiz: {exc}")
        if reel_type in ("topic", "daily"):
            kind = pick_topic_type(history, len(drugs), len(vyadhis))
            for name, total, label in (("drug", len(drugs), "Dravya"), ("vyadhi", len(vyadhis), "Vyadhi")):
                if not topic_left(history, name, total):
                    notify_once(history, name, f"ℹ️ {label} की सारी reels बन चुकी हैं। अब ये बंद है।")
                elif name in history.get("notified", []):
                    history["notified"].remove(name)  # new entries were added
            if kind:
                run_topic(history, kind, "next", None, drugs, vyadhis)
        if errors:
            raise RuntimeError("; ".join(errors))
        return

    if mode == "next" and not topic_left(history, reel_type, len(drugs) if reel_type == "drug" else len(vyadhis)):
        notify_once(history, reel_type, f"ℹ️ {reel_type} की सारी reels बन चुकी हैं।")
        return
    run_topic(history, reel_type, mode, payload, drugs, vyadhis)


def run_mcq(history: dict, mode: str) -> None:
        history.setdefault("used_mcq_ids", [])
        aiapget_pool, gk_pool, health_pool = MCQ.load_mcq_pools(MCQ_DIR)
        day_num = int(history.get("mcq_day", 1))
        variant = day_num - 1
        questions = MCQ.pick_questions(aiapget_pool, history, 3, seed=day_num + int(time.time()) % 10000)
        if not questions:
            notify_once(history, "mcq", "ℹ️ AIAPGET के नए सवाल खत्म हो गए हैं। अब quiz बंद है।")
            return
        out_video = WORK_DIR / f"reel_mcq_{variant}.mp4"
        t0 = time.time()
        duration, hook = MCQ.render_mcq_reel(
            questions=questions,
            out_video=out_video,
            work_dir=WORK_DIR,
            variant=variant,
            speak_fn=speak_line,
            write_wav_fn=write_wav,
            sr=SR,
            crf=20,
        )
        print(f"MCQ Video ready: {out_video.name} ({duration:.1f}s, rendered in {time.time() - t0:.0f}s)")
        if SKIP_DELIVERY:
            print("Dry run: skipping Telegram and history.")
            return
        q3 = questions[-1]
        q3_ans = str(q3.get("correctAnswer", "")).strip().upper()
        q3_opt = str((q3.get("options") or {}).get(q3_ans, "")).strip()
        q_summary = (
            f"🎯 Day #{day_num} | 3 AIAPGET PYQ\n"
            f"💬 Q3 Answer (Pin in Comments!): ({q3_ans}) {q3_opt}"
        )
        caption = _build_caption("mcq", "highlight", f"AIAPGET PYQ Challenge • Day #{day_num}", q_summary)
        send_to_telegram(out_video, caption)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        entry = {"type": "mcq", "index": variant, "topic": "AIAPGET MCQ", "mode": mode, "utc": stamp}
        history["made"] = (history["made"] + [entry])[-80:]
        history["recent_hooks"] = (history["recent_hooks"] + [hook])[-16:]
        used_set = set(history.get("used_mcq_ids") or [])
        for q in questions:
            used_set.add(q["id"])
        history["used_mcq_ids"] = list(used_set)
        history["mcq_day"] = day_num + 1
        history["reel_count"] += 1
        save_json(HISTORY_FILE, history)
        print("Updated history.json with MCQ IDs.")
        return

def run_topic(history: dict, reel_type: str, mode: str, payload, drugs: list, vyadhis: list) -> None:
    if reel_type == "vyadhi":
        idx = int(history["next_vyadhi_index"]) if mode == "next" else int(payload)
        v = vyadhis[idx]
        title_hi = VY.spoken_vyadhi_name(v)
        title_sub = v.get("disease_name_english", "")
        title_family = ""
        herb_idx = 9000 + (idx % 50)
        topic_name = title_hi
        topic_key = f"vyadhi_{idx}"
        board_pic = get_herb(herb_idx, {"dravya_naam": title_hi, "botanical_name": title_sub})
        print(f"Vyadhi [{idx}]: {v.get('disease_name_hindi')}")
    else:
        idx = int(history["next_drug_index"]) if mode == "next" else int(payload)
        drug = drugs[idx]
        title_hi, title_sub = split_name(drug["dravya_naam"])
        title_family = drug.get("family", "")
        herb_idx = idx
        topic_name = title_hi
        topic_key = f"drug_{idx}"
        board_pic = get_herb(herb_idx, drug)
        print(f"Drug [{idx}]: {drug['dravya_naam']}")

    app_imgs = get_app_images()
    variant = int(history["reel_count"])
    print(f"Look #{variant % len(animator.LOOKS)} ({animator.look_for(variant)['bg']})")

    # Always produce the COMPLETE, zero-facts-skipped Full Video by default
    # (matches Shatavari complete sample & Shvasa mini-clinic full case study).
    if VIDEO_MODE == "both":
        kinds = ["highlight", "full"]
    elif VIDEO_MODE in ("highlight", "full"):
        kinds = [VIDEO_MODE]
    else:
        kinds = ["full"]
    produced = []

    for kind in kinds:
        if reel_type == "vyadhi":
            if kind == "highlight":
                cards = VY.build_vyadhi_cards(v)
                dialogue = get_vyadhi_dialogue(v, cards, history)
                cta = CTA_TEXT_VYADHI_HIGHLIGHT
            else:
                cards = VY.build_vyadhi_full_cards(v)
                dialogue = get_vyadhi_full_dialogue(v, cards, history)
                cta = CTA_TEXT_VYADHI_FULL
        else:
            if kind == "highlight":
                cards = build_cards(drug)
                dialogue = get_dialogue(drug, cards, history)
                cta = CTA_TEXT_DRUG_HIGHLIGHT
            else:
                cards = build_full_cards(drug)
                dialogue = get_full_dialogue(drug, cards, history)
                cta = CTA_TEXT_DRUG_FULL

        out_video, duration = _render_variant(
            kind=kind, reel_type=reel_type, topic_key=topic_key, topic_name=topic_name,
            title_hi=title_hi, title_sub=title_sub, title_family=title_family,
            cards=cards, dialogue=dialogue, cta_text=cta,
            board_pic=board_pic, app_imgs=app_imgs, variant=variant,
            patient_id=(f"patient_{idx % 6}" if reel_type == "vyadhi" else ""),
        )
        produced.append((kind, out_video, dialogue))

    if SKIP_DELIVERY:
        print("Dry run: skipping Telegram and history.")
        return

    for kind, out_video, dialogue in produced:
        caption = _build_caption(reel_type, kind, title_hi, dialogue.get("telegram_caption", ""))
        send_to_telegram(out_video, caption)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    entry = {"type": reel_type, "index": idx, "topic": topic_name, "mode": mode, "utc": stamp}
    history["made"] = (history["made"] + [entry])[-80:]
    first_hook = produced[0][2]["hook_text"]
    history["recent_hooks"] = (history["recent_hooks"] + [first_hook])[-16:]
    if mode == "next":
        if reel_type == "vyadhi":
            history["next_vyadhi_index"] = idx + 1
            history["last_topic_type"] = "vyadhi"
        else:
            history["next_drug_index"] = idx + 1
            history["last_topic_type"] = "drug"
    history["reel_count"] += 1
    save_json(HISTORY_FILE, history)
    print("Updated history.json.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(f"FATAL: {exc}")
        import traceback
        traceback.print_exc()
        try:
            send_message(f"⚠️ Reel banate waqt error: {str(exc)[:300]}")
        except Exception:
            pass
        raise
