"""Vyadhi (disease) reel logic – strong-hook educational classroom format.

Design goals for the user:
- First 3 seconds must grab attention (curiosity / fear / recognition)
- Never feel like a textbook dump
- Keep interest with student reactions + surprising facts
- Practical takeaway (pathya / simple remedy awareness) at the end
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Card builder – only the most engaging / useful slices of the disease data
# ---------------------------------------------------------------------------

def _join(v) -> str:
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v if str(x).strip())
    return str(v or "").strip()


def build_vyadhi_cards(v: dict) -> dict[str, tuple[str, list[str]]]:
    """Return board cards that feel useful, not academic."""
    cards: dict[str, tuple[str, list[str]]] = {}

    # परिचय – one sharp line
    intro_bits = []
    if v.get("introduction"):
        # first sentence only, trimmed
        first = re.split(r"[।.]", v["introduction"])[0].strip()
        if first:
            intro_bits.append(first[:110] + ("…" if len(first) > 110 else ""))
    eng = v.get("disease_name_english", "")
    if eng:
        intro_bits.append(f"आधुनिक नाम: {eng}")
    if intro_bits:
        cards["intro"] = ("परिचय", intro_bits[:2])

    # कारण (Nidan) – pick the most relatable everyday causes
    nidan = v.get("nidan") or {}
    causes = []
    for key in ("aaharaj", "viharaj", "other"):
        for item in (nidan.get(key) or [])[:2]:
            causes.append(str(item)[:80])
            if len(causes) >= 3:
                break
        if len(causes) >= 3:
            break
    if causes:
        cards["nidan"] = ("मुख्य कारण", causes)

    # लक्षण / भेद – most dramatic type or key lakshan
    types = v.get("bheda_types") or []
    if types:
        # pick the first 2 types with short lakshan
        rows = []
        for t in types[:2]:
            name = t.get("type", "")
            lak = str(t.get("lakshan", ""))[:90]
            if name:
                rows.append(f"{name}: {lak}" if lak else name)
        if rows:
            cards["lakshan"] = ("लक्षण / भेद", rows)

    # चिकित्सा – practical, not a long list
    chikitsa = v.get("saman_chikitsa") or {}
    remedies = []
    for key in ("ekal_aushadhi", "churna", "vati", "kwath_asav_arishta", "ras_aushadhi"):
        for item in (chikitsa.get(key) or [])[:2]:
            remedies.append(str(item))
            if len(remedies) >= 3:
                break
        if len(remedies) >= 3:
            break
    # also add one shodhan if present
    for s in (v.get("sanshodhan_chikitsa") or [])[:1]:
        remedies.append(f"शोधन: {s}")
    if remedies:
        cards["chikitsa"] = ("चिकित्सा सूत्र", remedies[:4])

    # पथ्य – the most actionable part for reels
    pathya = v.get("pathya") or {}
    pathya_rows = []
    if pathya.get("aahar"):
        pathya_rows.append(f"आहार: {str(pathya['aahar'])[:90]}")
    if pathya.get("vihar"):
        pathya_rows.append(f"विहार: {str(pathya['vihar'])[:90]}")
    if pathya_rows:
        cards["pathya"] = ("पथ्य (क्या करें)", pathya_rows)

    # अपथ्य – fear/avoidance hook
    apathya = v.get("apathya") or {}
    apathya_rows = []
    if apathya.get("aahar"):
        apathya_rows.append(f"न खाएँ: {str(apathya['aahar'])[:90]}")
    if apathya.get("vihar"):
        apathya_rows.append(f"न करें: {str(apathya['vihar'])[:90]}")
    if apathya_rows:
        cards["apathya"] = ("अपथ्य (क्या न करें)", apathya_rows)

    return cards


def spoken_vyadhi_name(v: dict) -> str:
    name = v.get("disease_name_hindi") or v.get("disease_name_english") or "यह व्याधि"
    # drop long parentheticals for speech
    name = re.sub(r"\s*\([^)]*\)", "", name)
    name = re.sub(r"\s*[-–].*$", "", name)
    return name.strip() or "यह व्याधि"


# ---------------------------------------------------------------------------
# Strong-hook dialogue generation
# ---------------------------------------------------------------------------

VYADHI_SYSTEM = (
    "You are a senior Ayurveda teacher who creates SHORT, highly engaging classroom reels in natural spoken Hindi. "
    "Your speciality is the HOOK: the first student question must make any listener stop scrolling. "
    "Use only the facts given. Never invent cure claims, percentages, or modern drug names. "
    "Return ONLY valid JSON."
)


def build_vyadhi_prompt(v: dict, cards: dict, recent_hooks: list[str]) -> str:
    name = spoken_vyadhi_name(v)
    eng = v.get("disease_name_english", "")
    facts = {
        "name_hi": name,
        "name_en": eng,
        "intro": (v.get("introduction") or "")[:280],
        "samprapti": (v.get("samprapti") or "")[:200],
        "cards": {k: {"title": t, "rows": rows} for k, (t, rows) in cards.items()},
        "types": [{"type": t.get("type"), "lakshan": str(t.get("lakshan", ""))[:100]} for t in (v.get("bheda_types") or [])[:3]],
        "modern": (v.get("latest_developments") or "")[:180],
    }
    avoid = "\n".join(f"- {h}" for h in recent_hooks[-6:]) or "- (none)"

    return f"""
Create a 45-55 second classroom dialogue about the Ayurvedic disease below.

CRITICAL RULES FOR THE HOOK (first student line):
- It must create INSTANT curiosity or recognition.
- Good patterns: "Guru ji, meri ____ problem hai, kya yeh ____ ho sakta hai?", 
  "Log kehte hain ____ sirf budhe logo ko hota hai, kya yeh galat hai?",
  "Raat ko ____ badh jaata hai, Ayurveda me iska kya kaaran hai?"
- NEVER start with "Aaj hum ____ padhenge" or textbook tone.
- The hook must feel like a real worried / curious student.

DIALOGUE STRUCTURE (6-9 short lines):
1. chhatra or chhatri → powerful HOOK question (card: intro)
2. vaid → one surprising / clarifying answer that rewards the hook (card: intro or nidan)
3. vaid → main cause or samprapti in simple words (card: nidan)
4. chhatri or chhatra → short reaction or follow-up ("Matlab agar main yeh karta/karti rahoon to?")
5. vaid → 1-2 key symptoms or important type (card: lakshan)
6. vaid → one practical pathya or simple awareness point (card: pathya or chikitsa)
7. optional short student "Wah!" or "Yaad rakhna hai"
8. vaid → memorable closing line (not a lecture)

STYLE:
- Pure spoken Hindi (Devanagari), short sentences, easy for TTS.
- Energy and warmth. Students can be a little dramatic.
- No cure promises, no "ilaj", no "100%", no modern drug names.
- Max 18 words per line.

AVOID these recent hooks:
{avoid}

FACTS (use only these):
{json.dumps(facts, ensure_ascii=False, indent=1)}

Return JSON exactly:
{{
  "hook_text": "the exact first student question (for the big banner)",
  "telegram_caption": "1-2 line Hindi caption for Telegram, ending with app CTA hint",
  "lines": [
    {{"who": "chhatra|chhatri|vaid", "text": "...", "card": "intro|nidan|lakshan|chikitsa|pathya|apathya|"}}
  ]
}}
""".strip()


def template_vyadhi_dialogue(v: dict, cards: dict) -> dict:
    """Offline / fallback – still tries to be hooky."""
    name = spoken_vyadhi_name(v)
    lines = []

    def add(who, text, card=""):
        lines.append({"who": who, "text": text, "card": card if card in cards else ""})

    # Strong template hooks by disease keyword
    low = name.lower()
    if any(k in low for k in ("श्वास", "कास", "हिक्का")):
        add("chhatra", f"गुरुजी, रात को साँस फूलने लगती है, क्या यह {name} हो सकता है?", "intro")
    elif any(k in low for k in ("ज्वर", "बुखार")):
        add("chhatri", f"गुरुजी, बार-बार बुखार आ रहा है, आयुर्वेद में {name} कब कहते हैं?", "intro")
    elif any(k in low for k in ("वात", "गृध्रसी", "सन्धि", "पक्षाघात")):
        add("chhatra", f"गुरुजी, जोड़ों में दर्द और जकड़न हो तो क्या {name} मानें?", "intro")
    elif any(k in low for k in ("मधुमेह", "प्रमेह")):
        add("chhatri", f"गुरुजी, प्यास बहुत लगती है और थकान रहती है, क्या {name} की शुरुआत हो सकती है?", "intro")
    else:
        add("chhatra", f"गुरुजी, लोगों में {name} की बात बहुत होती है, असल में यह होता क्या है?", "intro")

    intro = (v.get("introduction") or "")[:120]
    if intro:
        add("vaid", f"बहुत सही सवाल! सुनो, {intro}।", "intro")
    else:
        add("vaid", f"शाबाश! आज {name} को सरल भाषा में समझते हैं।", "intro")

    nidan = v.get("nidan") or {}
    causes = (nidan.get("aaharaj") or nidan.get("viharaj") or [])[:2]
    if causes:
        add("vaid", f"मुख्य कारण हैं, {_join(causes)}।", "nidan")

    types = v.get("bheda_types") or []
    if types:
        t0 = types[0]
        add("vaid", f"एक महत्वपूर्ण भेद है {t0.get('type', '')}, जिसमें {str(t0.get('lakshan', ''))[:70]}।", "lakshan")

    pathya = v.get("pathya") or {}
    if pathya.get("aahar"):
        add("chhatri", "तो गुरुजी, रोज़मर्रा में क्या ध्यान रखें?")
        add("vaid", f"पथ्य याद रखो, {str(pathya['aahar'])[:90]}।", "pathya")

    add("vaid", f"{name} को समय पर पहचानना और पथ्य अपनाना, यही सबसे बड़ी कुंजी है।", "pathya")

    return {
        "lines": lines,
        "hook_text": lines[0]["text"],
        "telegram_caption": f"आज की व्याधि: {name}। लक्षण, कारण और पथ्य – आयुर्वेद ऐप में और जानें।",
    }


def find_vyadhi(vyadhis: list, query: str) -> int | None:
    from difflib import get_close_matches

    def norm(s: str) -> str:
        return re.sub(r"[\s\-_.()/,]+", "", s.lower().strip())

    q = norm(query)
    if len(q) < 2:
        return None
    keys = []
    for i, v in enumerate(vyadhis):
        ks = [v.get("disease_name_hindi", ""), v.get("disease_name_english", ""), v.get("id", "")]
        keys.append([norm(k) for k in ks if k])
    for i, ks in enumerate(keys):
        if any(q in k or k in q for k in ks):
            return i
    flat = [(k, i) for i, ks in enumerate(keys) for k in ks]
    close = get_close_matches(q, [k for k, _ in flat], n=1, cutoff=0.65)
    if close:
        return next(i for k, i in flat if k == close[0])
    return None
