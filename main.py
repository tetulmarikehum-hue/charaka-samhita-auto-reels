"""Ayurveda auto-reels (Dravya + Vyadhi).

Two reels per day:
  • Morning (08:00 IST) → one Dravya (drug) from drugs.json
  • Evening (16:00 IST) → one Vyadhi (disease) from vyadhis.json

Each reel is a classroom scene: vaid + 3 students, lip-sync, gestures, info board, strong hook, app CTA.
Telegram delivery + optional on-demand triggers via Cloudflare Worker.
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
import visuals as V
from characters import build_all as build_characters

ROOT = Path(__file__).parent
DRUGS_FILE = ROOT / "drugs.json"
VYADHIS_FILE = ROOT / "vyadhis.json"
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

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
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

# Edge TTS voices. Only two Hindi voices exist, so the boy student is the male voice with a higher pitch.
VOICES = {
    "vaid": (os.getenv("TTS_VOICE_VAID", "hi-IN-MadhurNeural"), os.getenv("TTS_RATE_VAID", "-3%"), "-2Hz"),
    "chhatra": (os.getenv("TTS_VOICE_CHHATRA", "hi-IN-MadhurNeural"), "+8%", "+32Hz"),
    "chhatri": (os.getenv("TTS_VOICE_CHHATRI", "hi-IN-SwaraNeural"), "+6%", "+0Hz"),
}
SR = 24000
LEAD_IN, GAP, TAIL = 0.45, 0.28, 0.9
MAX_REEL_SECONDS = 58.0
CTA_TEXT_DRUG = "ऐसे ही और द्रव्य सीखिए, हमारे आयुर्वेद ऐप में।"
CTA_TEXT_VYADHI = "ऐसी ही और व्याधियाँ समझिए, हमारे आयुर्वेद ऐप में।"
CTA_TEXT = CTA_TEXT_DRUG  # default, overridden per reel type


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
    models = [GEMINI_MODEL] + [m for m in ("gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash") if m != GEMINI_MODEL]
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


LATIN_TO_DEVANAGARI = {
    "ayurveda": "आयुर्वेद", "ayurvedic": "आयुर्वेदिक", "charaka": "चरक", "charak": "चरक", "samhita": "संहिता",
    "vata": "वात", "pitta": "पित्त", "kapha": "कफ", "dosha": "दोष", "agni": "अग्नि", "ojas": "ओज", "dhatu": "धातु",
    "ghee": "घी", "tulsi": "तुलसी", "amla": "आंवला", "haldi": "हल्दी", "vaidya": "वैद्य", "app": "ऐप",
    "ok": "ठीक", "wow": "वाह", "guru": "गुरु", "ji": "जी",
}
# wording that sounds like a cure or a guarantee. Rejected so the model rewrites it.
CLAIM_PATTERNS = ["इलाज", "ठीक हो", "ठीक कर", "दूर भगा", "जड़ से", "गारंटी", "कैंसर", "रामबाण", "चमत्कार", "100%"]
HINDI_NUMS = {"0": "शून्य", "1": "एक", "2": "दो", "3": "तीन", "4": "चार", "5": "पाँच", "6": "छह", "7": "सात", "8": "आठ",
              "9": "नौ", "10": "दस", "12": "बारह", "15": "पंद्रह", "20": "बीस", "24": "चौबीस", "30": "तीस", "100": "सौ"}
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def digits_to_hindi(t: str) -> str:
    t = t.translate(DEVANAGARI_DIGITS)

    def repl(m):
        n = m.group(0)
        return HINDI_NUMS.get(n) or " ".join(HINDI_NUMS.get(c, c) for c in n)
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


ALLOWED_WHO = {"vaid", "chhatra", "chhatri"}


def clean_dialogue(data: dict, cards: dict) -> dict:
    lines = data.get("lines")
    if not isinstance(lines, list) or not 5 <= len(lines) <= 11:
        raise ValueError("'lines' must be a list of 5 to 11 dialogue lines")
    out, words = [], 0
    for i, ln in enumerate(lines):
        who = str(ln.get("who", "")).strip().lower()
        if who not in ALLOWED_WHO:
            raise ValueError(f"line {i + 1}: 'who' must be one of vaid, chhatra, chhatri")
        text = normalize_for_tts(str(ln.get("text", "")))
        if len(text.split()) < 2:
            raise ValueError(f"line {i + 1} is empty")
        validate_line(text)
        card = str(ln.get("card", "")).strip().lower()
        out.append({"who": who, "text": text, "card": card if card in cards else ""})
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
    return {"lines": out, "hook_text": hook, "telegram_caption": str(data.get("telegram_caption", "")).strip()}


def build_prompt(drug: dict, cards: dict, avoid_hooks: list[str]) -> str:
    facts = {k: v for k, v in drug.items() if k not in ("botanical_name", "family")}
    return f"""
DRUG DATA (the ONLY facts you may use, from an Ayurveda Dravyaguna textbook):
{json.dumps(facts, ensure_ascii=False, indent=1)}

Spoken name of the drug in Devanagari: {spoken_name(drug)}
Cards available on the classroom board (use these keys in "card"): {", ".join(cards.keys())}

Task: write a short classroom scene for a vertical reel. A vaid (teacher) teaches students. Speakers:
  "chhatra" = a curious boy student, "chhatri" = a girl student, "vaid" = the teacher.
The viewers are Ayurveda students and learners. The reel must make them WANT to listen to the end.

STRUCTURE (7 to 9 lines, 65 to 90 words in total):
1. chhatra: a HOOK question, 6 to 12 words, that creates curiosity about THIS drug using one surprising or unusual fact that
   is really in the data (an identification test, a strange synonym, an unusual ras-guna combination, a special yog, an
   unexpected karma). Start with a strong word. Example style, other topic: "गुरुजी, यह जड़ी पानी में डूबे तो असली क्यों मानी जाती है?"
2. vaid: answers the hook in a surprising, story-like way (card "intro" or "pehchan").
3. vaid: ras, guna, virya, vipak (card "panchak"). 4. vaid: karma (card "karma").
5. chhatri: a 3 to 7 word excited reaction. 6. vaid: one or two textbook uses (card "prayog" or "yog").
7. vaid: a catchy one-line memory trick so students remember the drug. (Do NOT mention any app. That line is added later.)
Optionally add one more chhatra or chhatri question in the middle to keep it lively.

LANGUAGE RULES (read aloud by a Hindi voice):
- Pure spoken Hindi in Devanagari only. No Roman letters, no digits, no emojis, no quotes, no brackets.
- Short sentences of 4 to 10 words ending with । or ?. Warm, energetic and friendly, like a good teacher. Use "गुरुजी" for the vaid.
- Sanskrit terms in Devanagari (रस, गुण, वीर्य, विपाक, कफ, वात, पित्त). Use common words, avoid long compounds.
CONTENT RULES:
- Use ONLY the data above. If unsure, speak in general. Never invent a verse, number, dose or statistic.
- Say "ग्रंथों में" or "द्रव्यगुण के अनुसार". Never say it cures, treats or removes any disease; say "उपयोगी माना गया है".
- No doses and no advice to stop any medicine.
{"- Hooks already used, do not repeat them: " + " | ".join(avoid_hooks[-6:]) if avoid_hooks else ""}

Return strictly valid JSON with exactly these keys:
{{
  "hook_text": "the hook as a punchy on-screen line, max 9 words, Devanagari",
  "lines": [{{"who": "chhatra", "text": "...", "card": "intro"}}, ...],
  "telegram_caption": "2 short lines in simple Hindi about this drug"
}}
"""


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
    add("chhatra", f"गुरुजी, द्रव्यगुण में {name} इतना ख़ास क्यों माना गया है?", "intro")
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
        add("vaid", "इसके कर्म हैं, " + _join(drug["karma"][:3]) + "।", "karma")
    add("chhatri", "वाह गुरुजी, कितना रोचक है!")
    for p in (drug.get("aamik_prayog") or [])[:2]:
        add("vaid", f"ग्रंथों में बताया गया है, {p}।" if "उपयोगी" in p else f"ग्रंथों में इसे {p} उपयोगी माना गया है।", "prayog")
        if any(l["card"] == "prayog" for l in lines):
            break
    add("vaid", f"याद रखिए, {name} का रस पंचक और कर्म, बस यही कुंजी है।", "panchak")
    if len(lines) < 5:
        raise RuntimeError("Not enough data to build a fallback script")
    return {"lines": lines, "hook_text": lines[0]["text"], "telegram_caption": f"आज का द्रव्य, {name}। द्रव्यगुण की पूरी जानकारी हमारे ऐप में।"}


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
                "Below is a classroom dialogue for Hindi text-to-speech voices. Act as a native Hindi editor. Make every line sound "
                "like real speech: everyday words, short sentences, easy to pronounce, with a bit more energy in the hook. Keep the "
                "same speakers, same order, same number of lines and the same facts. Keep all rules: Devanagari only, no digits, "
                "no cure claims.\nReturn the SAME JSON keys.\n\n" + json.dumps(draft, ensure_ascii=False, indent=1))
            edited = clean_dialogue(call_llm(edit_prompt), cards)
            if [l["who"] for l in edited["lines"]] == [l["who"] for l in draft["lines"]]:
                for a, b in zip(edited["lines"], draft["lines"]):
                    a["card"] = b["card"]
                edited["telegram_caption"] = edited["telegram_caption"] or draft["telegram_caption"]
                print("Editor pass applied.")
                return edited
        except Exception as exc:  # noqa: BLE001
            print(f"Editor pass skipped: {exc}")
    return draft


def custom_script_dialogue(raw: str) -> dict:
    text = normalize_for_tts(raw)
    sentences = [s.strip() + "।" for s in re.split(r"[।?!]", text) if s.strip()]
    if not sentences:
        raise ValueError("empty script")
    lines = [{"who": "vaid", "text": sentences[0], "card": ""}]
    rest = sentences[1:]
    for i in range(0, len(rest), 2):
        lines.append({"who": "vaid", "text": " ".join(rest[i: i + 2]), "card": ""})
    return {"lines": lines, "hook_text": sentences[0], "telegram_caption": raw[:200]}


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


def get_background() -> Image.Image:
    # Prefer rich pre-made backgrounds, then AI, then procedural
    for name in ("gurukul_warm.png", "gurukul_evening.png", "gurukul.png", "simple_warm.png"):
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
    # fallbacks from visuals
    if hasattr(V, "make_fallback_bg"):
        return V.make_fallback_bg()
    return V.procedural_background() if hasattr(V, "procedural_background") else V.make_fallback_bg()


def get_herb(idx: int, drug: dict) -> Image.Image:
    hi, lat = split_name(drug["dravya_naam"])
    path = HERB_DIR / f"{idx:03d}_{slugify(lat or hi)}.png"
    if path.exists() and _valid_image(path):
        return Image.open(path).convert("RGB")
    if not OFFLINE_DEMO:
        parts = _join(drug.get("projyang", []))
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
    base = {"vaid": 140, "chhatra": 210, "chhatri": 250}[who]
    for _ in range(n_syll):
        t = np.arange(int(SR * dur_s)) / SR
        env = np.sin(np.pi * t / dur_s) ** 2 * rnd.uniform(0.35, 0.9)
        out.append(0.5 * env * np.sin(2 * np.pi * base * rnd.uniform(0.9, 1.2) * t))
        if rnd.random() < 0.15:
            out.append(np.zeros(int(SR * 0.12)))
    return np.concatenate(out).astype(np.float32)


def speak_line(text: str, who: str, path: Path, rate_bump: int = 0) -> np.ndarray:
    if OFFLINE_DEMO:
        return fake_speech(text, who)
    import asyncio
    voice, rate, pitch = VOICES[who]
    m = re.match(r"^([+-]?\d+)%$", rate)
    rate_val = (int(m.group(1)) if m else 0) + rate_bump
    for retry in range(4):
        try:
            asyncio.run(_speak(text, path, voice, f"{rate_val:+d}%", pitch))
            if path.exists() and path.stat().st_size > 1000:
                return decode_pcm(path)
        except Exception as exc:  # noqa: BLE001
            print(f"edge-tts error (try {retry + 1}): {exc}")
            time.sleep(3)
    raise RuntimeError("edge-tts could not produce audio")


def build_audio(lines: list[dict], rate_bump: int = 0):
    """Speak every line, place them on a timeline, return (wav path, LineT list, duration, per-frame envelope)."""
    segs = [speak_line(l["text"], l["who"], WORK_DIR / f"line_{i}.mp3", rate_bump) for i, l in enumerate(lines)]
    t = LEAD_IN
    timeline, chunks, cursor = [], [], 0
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
    wav_path = WORK_DIR / "voice.wav"
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((audio * 32767).astype(np.int16).tobytes())
    duration = len(audio) / SR
    # per-frame loudness for the mouth. Normalised to the loud syllables of the whole reel.
    win = SR // animator.FPS
    n = int(math.ceil(duration * animator.FPS))
    rms = np.array([np.sqrt(np.mean(audio[i * win: (i + 1) * win] ** 2)) if i * win < len(audio) else 0.0 for i in range(n)])
    speech = rms[rms > 0.02]
    ref = float(np.percentile(speech, 90)) if len(speech) else 1.0
    env = np.clip(rms / max(ref, 1e-4), 0, 1)
    env = np.convolve(env, np.array([0.25, 0.5, 0.25]), mode="same")
    return wav_path, timeline, duration, env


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
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendVideo"
    with open(video_path, "rb") as vf:
        resp = requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "caption": caption[:1024], "supports_streaming": True,
                                        "width": V.W, "height": V.H}, files={"video": vf}, timeout=300)
    resp.raise_for_status()
    print("Sent video to Telegram successfully!")


# ---------------------------------------------------------------------------
# 6. Main – supports both Dravya (drug) and Vyadhi (disease) reels
# ---------------------------------------------------------------------------
def ensure_characters() -> None:
    if not (CHAR_DIR / "vaid_head.png").exists():
        print("Character sprites missing, generating them...")
        build_characters(CHAR_DIR)


def decide_reel_type(history: dict) -> str:
    """Alternate: morning-ish run → drug, evening-ish → vyadhi.
    Also respects explicit CUSTOM_TEXT commands.
    """
    # If user forced a type via env
    forced = os.getenv("REEL_TYPE", "").strip().lower()
    if forced in ("drug", "dravya", "vyadhi", "disease"):
        return "vyadhi" if forced in ("vyadhi", "disease") else "drug"

    # Look at last made item
    made = history.get("made") or []
    if not made:
        return "drug"
    last = made[-1]
    last_type = last.get("type") or ("vyadhi" if last.get("vyadhi") else "drug")
    return "vyadhi" if last_type == "drug" else "drug"


def parse_request(text: str, drugs: list, vyadhis: list, history: dict):
    """Returns (reel_type, mode, payload).
    reel_type: drug | vyadhi
    mode: next | named | script | invalid
    """
    t = (text or "").strip()
    low = t.lower()

    # Explicit type prefixes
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

    if low.startswith("/script"):
        return "drug", "script", t[7:].strip()

    if low.startswith("/next") or not t:
        # automatic alternation
        rtype = decide_reel_type(history)
        return rtype, "next", None

    if t.startswith("/"):
        return "drug", "invalid", t

    # Try drug name first, then vyadhi
    idx = find_drug(drugs, t)
    if idx is not None:
        return "drug", "named", idx
    idx = VY.find_vyadhi(vyadhis, t)
    if idx is not None:
        return "vyadhi", "named", idx

    if len(t.split()) >= 14:
        return "drug", "script", t
    return "drug", "invalid", t


def get_vyadhi_dialogue(v: dict, cards: dict, history: dict) -> dict:
    if OFFLINE_DEMO:
        return VY.template_vyadhi_dialogue(v, cards)
    prompt = VY.build_vyadhi_prompt(v, cards, history.get("recent_hooks", []))
    feedback, draft = "", None
    for attempt in range(1, 4):
        try:
            raw = call_llm(prompt + feedback, system=VY.VYADHI_SYSTEM)
            # reuse clean_dialogue style validation lightly
            lines = raw.get("lines") or []
            if len(lines) < 4:
                raise ValueError("too few lines")
            for ln in lines:
                ln["text"] = normalize_for_tts(ln.get("text", ""))
                validate_line(ln["text"])
            raw["hook_text"] = normalize_for_tts(raw.get("hook_text") or lines[0]["text"])
            raw["telegram_caption"] = normalize_for_tts(raw.get("telegram_caption") or "")
            draft = raw
            break
        except ValueError as exc:
            print(f"Vyadhi draft {attempt} rejected: {exc}")
            feedback = f"\n\nPrevious answer rejected: {exc}. Fix and return full JSON."
        except Exception as exc:
            print(f"Vyadhi draft {attempt} error: {exc}")
            time.sleep(2)
    if draft is None:
        print("Using vyadhi template script.")
        return VY.template_vyadhi_dialogue(v, cards)
    return draft


def main() -> None:
    ensure_characters()
    drugs = load_json(DRUGS_FILE)
    vyadhis_raw = load_json(VYADHIS_FILE)
    vyadhis = vyadhis_raw["chapters"] if isinstance(vyadhis_raw, dict) else vyadhis_raw

    history = load_json(HISTORY_FILE) if HISTORY_FILE.exists() else {}
    history.setdefault("next_drug_index", 0)
    history.setdefault("next_vyadhi_index", 0)
    history.setdefault("made", [])
    history.setdefault("recent_hooks", [])

    reel_type, mode, payload = parse_request(CUSTOM_TEXT, drugs, vyadhis, history)

    if mode == "invalid":
        print(f"Could not understand request: {payload}")
        send_message(
            f"⚠️ '{payload}' samajh nahi aaya.\n"
            f"• Dravya: नाम भेजें या /drug अश्वगंधा\n"
            f"• Vyadhi: /vyadhi श्वास या /vyadhi next\n"
            f"• /next → automatic next (drug/vyadhi alternate)\n"
            f"• /script <text> → custom script"
        )
        return

    # ------------------------------------------------------------------
    # Build content for the chosen type
    # ------------------------------------------------------------------
    if mode == "script":
        dialogue = custom_script_dialogue(payload)
        title_hi, title_sub, title_family = "आयुर्वेद ज्ञान", "Ayurveda", ""
        cards = {}
        herb_idx = 999
        topic_name = "आयुर्वेद ज्ञान"
        cta_text = CTA_TEXT_DRUG
        topic_key = "custom"
        idx = None
    elif reel_type == "vyadhi":
        idx = int(history["next_vyadhi_index"]) % len(vyadhis) if mode == "next" else int(payload)
        v = vyadhis[idx]
        cards = VY.build_vyadhi_cards(v)
        dialogue = get_vyadhi_dialogue(v, cards, history)
        title_hi = VY.spoken_vyadhi_name(v)
        title_sub = v.get("disease_name_english", "")
        title_family = ""
        herb_idx = 9000 + (idx % 50)  # separate namespace so drug herb images are not mixed
        topic_name = title_hi
        cta_text = CTA_TEXT_VYADHI
        topic_key = f"vyadhi_{idx}"
        print(f"Vyadhi [{idx}]: {v.get('disease_name_hindi')}")
    else:  # drug
        idx = int(history["next_drug_index"]) % len(drugs) if mode == "next" else int(payload)
        drug = drugs[idx]
        cards = build_cards(drug)
        dialogue = get_dialogue(drug, cards, history)
        title_hi, title_sub = split_name(drug["dravya_naam"])
        title_family = drug.get("family", "")
        herb_idx = idx
        topic_name = title_hi
        cta_text = CTA_TEXT_DRUG
        topic_key = f"drug_{idx}"
        print(f"Drug [{idx}]: {drug['dravya_naam']}")

    for l in dialogue["lines"]:
        print(f"  {l['who']:8s} [{l.get('card') or '-':8s}] {l['text']}")

    # CTA always appended by code
    lines = list(dialogue["lines"]) + [{"who": "vaid", "text": cta_text, "card": "cta"}]
    save_json(WORK_DIR / "script.json", {
        "type": reel_type if mode != "script" else "script",
        "topic": topic_name,
        "lines": lines,
        "hook_text": dialogue["hook_text"],
    })

    wav_path, timeline, duration, env = build_audio(lines)
    if duration > MAX_REEL_SECONDS:
        print(f"Reel is {duration:.1f}s, speaking a bit faster...")
        wav_path, timeline, duration, env = build_audio(lines, rate_bump=12)
    print(f"Voice timeline ready: {duration:.1f}s")

    line_objs = []
    for (l, start, end) in timeline:
        line_objs.append(animator.LineT(
            who=l["who"], start=start, end=end,
            card=l.get("card", ""), phrases=plan_phrases(l["text"], start, end),
        ))

    card_imgs = {k: V.make_card(title, rows) for k, (title, rows) in cards.items()}
    if "intro" not in card_imgs:
        card_imgs["intro"] = V.make_card("आज का पाठ", [title_hi])

    app_imgs = get_app_images()
    if reel_type == "vyadhi":
        cta_card = V.make_card("आयुर्वेद ऐप", ["और व्याधियाँ समझिए", "प्ले स्टोर से ऐप डाउनलोड करें"])
        # For vyadhi we still show a board picture – use fallback herb art or a simple badge
        board_pic = get_herb(herb_idx, {"dravya_naam": title_hi, "botanical_name": title_sub})
    else:
        cta_card = V.make_card("आयुर्वेद ऐप", ["और भी द्रव्य सीखिए", "प्ले स्टोर से ऐप डाउनलोड करें"])
        board_pic = get_herb(herb_idx, drugs[idx] if idx is not None and reel_type == "drug" else {"dravya_naam": title_hi})

    scene = animator.Scene(
        lines=line_objs, envelope=env, duration=duration,
        background=get_background(), herb=board_pic,
        title_layer=V.make_title(re.sub(r"\s*-\s*", " - ", title_hi), title_sub, title_family),
        hook_layer=V.make_hook_banner(dialogue["hook_text"]), cards=card_imgs,
        cta_images=app_imgs or [board_pic], cta_card=cta_card, cta_start=timeline[-1][1],
    )

    out_video = WORK_DIR / f"reel_{topic_key}.mp4"
    t0 = time.time()
    animator.render_video(scene, wav_path, out_video)
    print(f"Video ready: {out_video.name} ({duration:.1f}s, rendered in {time.time() - t0:.0f}s)")

    if SKIP_DELIVERY:
        print("Dry run: skipping Telegram and history.")
        return

    if reel_type == "vyadhi":
        caption = (
            f"🩺 {title_hi}\n{dialogue['telegram_caption']}\n\n"
            f"📲 ऐप: {PLAY_STORE_URL}\n\n#आयुर्वेद #व्याधि #Ayurveda\n"
            f"ℹ️ शैक्षिक जानकारी, चिकित्सकीय सलाह नहीं।"
        )
    else:
        caption = (
            f"🌿 {title_hi}\n{dialogue['telegram_caption']}\n\n"
            f"📲 ऐप: {PLAY_STORE_URL}\n\n#आयुर्वेद #द्रव्यगुण #Ayurveda\n"
            f"ℹ️ शैक्षिक जानकारी, चिकित्सकीय सलाह नहीं।"
        )
    send_to_telegram(out_video, caption)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    entry = {"type": reel_type if mode != "script" else "script", "index": idx,
             "topic": topic_name, "mode": mode, "utc": stamp}
    history["made"] = (history["made"] + [entry])[-80:]
    if mode != "script":
        history["recent_hooks"] = (history["recent_hooks"] + [dialogue["hook_text"]])[-16:]
    if mode == "next":
        if reel_type == "vyadhi":
            history["next_vyadhi_index"] = (idx + 1) % len(vyadhis)
        else:
            history["next_drug_index"] = (idx + 1) % len(drugs)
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
