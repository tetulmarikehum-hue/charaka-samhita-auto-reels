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
    "You are an expert Ayurveda reel creator & senior Vaidya who writes VIRAL, fast-paced, scroll-stopping "
    "45-second classroom dialogues in natural spoken Hindi. "
    "Your superpower is creating CURIOSITY GAPS, MYTH-BUSTERS, and RELATABLE EVERYDAY WARNINGS in the very first 3 seconds. "
    "Never sound like a dry textbook. Keep dialogues fast ping-pong between students and Vaidya. "
    "Use only the facts given. Never invent cure claims, percentages, or modern drug names. Return ONLY valid JSON."
)


def build_vyadhi_prompt(v: dict, cards: dict, recent_hooks: list[str]) -> str:
    name = spoken_vyadhi_name(v)
    eng = v.get("disease_name_english", "")
    nidan = v.get("nidan") or {}
    pathya = v.get("pathya") or {}
    apathya = v.get("apathya") or {}
    facts = {
        "name_hi": name,
        "name_en": eng,
        "intro": (v.get("introduction") or "")[:240],
        "nidan_aahar": (nidan.get("aaharaj") or [])[:3],
        "nidan_vihar": (nidan.get("viharaj") or [])[:3],
        "samprapti": (v.get("samprapti") or "")[:180],
        "types": [{"type": t.get("type"), "lakshan": str(t.get("lakshan", ""))[:90]} for t in (v.get("bheda_types") or [])[:3]],
        "pathya": str(pathya.get("aahar") or "")[:100],
        "apathya": str(apathya.get("aahar") or "")[:100],
        "cards": {k: {"title": t, "rows": rows} for k, (t, rows) in cards.items()},
    }
    avoid = "\n".join(f"- {h}" for h in recent_hooks[-6:]) or "- (none)"

    return f"""
Create a HIGH-ENERGY, VIRAL 40-50 second Highlight Reel dialogue about the Ayurvedic disease below.
This is a TEASER / HIGHLIGHT reel to hook viewers so they watch the full video on YouTube & App!

CRITICAL RULES FOR THE HOOK (Line 1 + Banner):
- MUST stop scrolling in 2 seconds using a MYTH-BUSTER, EVERYDAY MISTAKE, or SHOCKING REALIZATION.
- MANDATORY WINNING HOOK FORMULA (start the video DIRECTLY with this spoken question — NO "नमस्ते" or "आज हम पढ़ेंगे"!):
  * Winning example: "चेहरा पीला पड़ना, थकान और कमज़ोरी — कहीं ये पाण्डु रोग के संकेत तो नहीं?"
  * Symptom-curiosity pattern: "[2 से 3 मुख्य लक्षण] — कहीं ये {name} के संकेत तो नहीं?"
  * Alternate myth/habit hook (only if symptoms aren't clear): "रोज़ की यही एक आदत — कहीं {name} की शुरुआत तो नहीं?"
- NEVER start with "आइए आज पढ़ते हैं" or "लोगों में इसकी बात बहुत होती है".
- hook_text banner MUST be <= 8 punchy Devanagari words!

FAST PING-PONG STRUCTURE (7-8 short, snappy lines — NEVER let vaid speak >2 lines in a row!):
1. chhatra -> Scroll-stopping HOOK question (card: intro)
2. vaid -> Sharp 1-line twist / surprising truth that rewards the hook (card: intro or nidan)
3. chhatri -> Quick shocked reaction/question: "अरे! तो असली कारण क्या है गुरुजी?" (card: nidan)
4. vaid -> Most relatable everyday Nidan / Samprapti trigger (card: nidan)
5. chhatra2 (the second boy student in green) -> "और इसके मुख्य लक्षण या भेद क्या हैं?" (card: lakshan)
6. vaid -> 1-2 unmistakable symptoms or key type (card: lakshan)
7. vaid -> 1 golden Apathya warning or Pathya tip + INTERACTIVE question + cliffhanger ("क्या आप में भी ये लक्षण दिखते हैं? कमेंट में लिखें, और पूरा चिकित्सा सूत्र मुख्य वीडियो में देखें!") (card: apathya or pathya)

STYLE & TTS RULES:
- Pure spoken Hindi (Devanagari ONLY). No Roman letters, no digits, no emojis, no quotes.
- Max 14 words per line! Short, punchy, energetic, dramatic student reactions.
- Total dialogue: 65 to 95 words.
- No cure promises ("इलाज", "100%", "गारंटी" forbidden).

AVOID these recent hooks:
{avoid}

FACTS (use only these):
{json.dumps(facts, ensure_ascii=False, indent=1)}

Return JSON exactly:
{{
  "hook_text": "punchy 5-8 word banner in Devanagari",
  "bgm": "calm|warm|bright|mystic",
  "telegram_caption": "1-2 catchy Hindi lines for Telegram",
  "lines": [
    {{"who": "patient|chhatra|chhatra2|chhatri|vaid", "text": "...", "card": "intro|nidan|lakshan|chikitsa|pathya|apathya|", "tone": "hook|curious|excited|warm|calm|serious|warning"}}
  ]
}}
""".strip()



def build_vyadhi_hook_line(v: dict) -> tuple[str, str]:
    """High-retention spoken opener in the proven symptom-curiosity format: 'लक्षण 1, लक्षण 2 और लक्षण 3 — कहीं ये रोग के संकेत तो नहीं?'"""
    name = spoken_vyadhi_name(v)
    raw_syms: list[str] = []
    for bt in (v.get("bheda_types") or []):
        lak = str(bt.get("lakshan", "") or "")
        for part in re.split(r"[,;/।]", lak):
            p = re.sub(r"\([^)]*\)", "", part)
            p = re.sub(r"[A-Za-z0-9]+", "", p).strip(" .:-")
            if 1 <= len(p.split()) <= 3 and p not in raw_syms:
                raw_syms.append(p)
        if len(raw_syms) >= 3:
            break
    if len(raw_syms) < 2:
        intro = str(v.get("introduction", "") or "")
        for part in re.split(r"[,;/।]", intro):
            p = re.sub(r"\([^)]*\)", "", part)
            p = re.sub(r"[A-Za-z0-9]+", "", p).strip(" .:-")
            if 1 <= len(p.split()) <= 3 and p not in raw_syms and name not in p:
                raw_syms.append(p)
            if len(raw_syms) >= 3:
                break
    syms = raw_syms[:3]
    if len(syms) >= 3:
        hook_q = f"{syms[0]}, {syms[1]} और {syms[2]} — कहीं ये {name} के संकेत तो नहीं?"
    elif len(syms) == 2:
        hook_q = f"{syms[0]} और {syms[1]} — कहीं ये {name} के संकेत तो नहीं?"
    else:
        hook_q = f"क्या ये आम लक्षण {name} के शुरुआती संकेत तो नहीं?"
    banner = hook_q if len(hook_q.split()) <= 10 else f"कहीं ये {name} के संकेत तो नहीं?"
    return hook_q, banner


def template_vyadhi_dialogue(v: dict, cards: dict) -> dict:
    """Engaging, hooky offline/fallback script with fast ping-pong pacing."""
    name = spoken_vyadhi_name(v)
    lines = []

    def add(who, text, card=""):
        t = str(text or "")
        t = re.sub(r"\([^)]*[A-Za-z][^)]*\)", "", t)
        t = re.sub(r"[A-Za-z]+", "", t)
        t = t.replace("इलाज", "चिकित्सा").replace("गारंटी", "लाभ")
        t = re.sub(r"\s+", " ", t).strip(" ,।")
        if len(t.split()) >= 2:
            if t[-1] not in "।?!":
                t += "।"
            lines.append({"who": who, "text": t, "card": card if card in cards else ""})

    low = name.lower()
    if any(k in low for k in ("श्वास", "कास", "हिक्का")):
        hook_q = f"गुरुजी, क्या रात को साँस फूलना {name} का बड़ा संकेत है?"
        banner = f"रात की ये परेशानी, कहीं {name} तो नहीं?"
    elif any(k in low for k in ("ज्वर", "बुखार")):
        hook_q = f"गुरुजी, बार-बार बुखार आना किस दोष की गड़बड़ी है?"
        banner = f"{name} का असली कारण जानिए!"
    elif any(k in low for k in ("वात", "गृध्रसी", "सन्धि", "आमवात", "कम्प")):
        hook_q = f"गुरुजी, क्या जोड़ों का दर्द सिर्फ़ बढ़ती उम्र से होता है?"
        banner = f"{name} का सच चौंका देगा!"
    elif any(k in low for k in ("मधुमेह", "प्रमेह")):
        hook_q = f"गुरुजी, क्या {name} सिर्फ़ मीठा खाने से ही होता है?"
        banner = f"{name} पर सबसे बड़ा भ्रम!"
    else:
        hook_q, banner = build_vyadhi_hook_line(v)

    add("chhatra", hook_q, "intro")
    add("vaid", f"बिलकुल सही सवाल! {name} को हल्के में लेना बड़ी भूल होती है।", "intro")

    nidan = v.get("nidan") or {}
    causes = (nidan.get("aaharaj") or nidan.get("viharaj") or [])[:2]
    if causes:
        add("chhatri", "अरे! तो इसके पीछे असली कारण क्या हैं गुरुजी?", "nidan")
        add("vaid", f"इसके मुख्य कारण हैं, {_join(causes)}।", "nidan")

    types = v.get("bheda_types") or []
    if types:
        t0 = types[0]
        add("chhatra2", "और इसे शुरुआती लक्षणों से कैसे पहचानें?", "lakshan")
        lak = str(t0.get("lakshan", ""))[:70]
        add("vaid", f"{t0.get('type', '')} में {lak} जैसे लक्षण दिखते हैं।", "lakshan")

    apathya = v.get("apathya") or {}
    pathya = v.get("pathya") or {}
    if apathya.get("aahar"):
        add("vaid", f"ध्यान रहे, {str(apathya['aahar'])[:75]} से तुरंत बचें!", "apathya")
    elif pathya.get("aahar"):
        add("vaid", f"पथ्य याद रखें, {str(pathya['aahar'])[:75]} लाभकारी है।", "pathya")

    add("vaid", f"इसकी पूरी चिकित्सा और सभी भेद अगले पूरे वीडियो में समझें।", "chikitsa")

    return {
        "lines": lines,
        "hook_text": banner,
        "telegram_caption": f"🔥 {name} — इसके असली कारण, लक्षण और बड़ा सावधानी नियम जानिए!",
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


# ---------------------------------------------------------------------------
# Complete-Info Full Video (multi-minute deep dive covering all fields)
# ---------------------------------------------------------------------------

def _clip(text: str, limit: int = 95) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return (t[:limit - 1] + "…") if len(t) > limit else t


def build_vyadhi_full_cards(v: dict) -> dict[str, tuple[str, list[str]]]:
    """Build granular board cards covering ALL information of the vyadhi."""
    cards: dict[str, tuple[str, list[str]]] = {}

    # 1. परिचय
    intro_bits = []
    if v.get("introduction"):
        first = re.split(r"[।.]", v["introduction"])[0].strip()
        if first:
            intro_bits.append(_clip(first, 100))
    if v.get("disease_name_english"):
        intro_bits.append(f"आधुनिक नाम: {v['disease_name_english']}")
    if intro_bits:
        cards["intro"] = ("परिचय", intro_bits[:3])

    # 2. निदान (आहारज, विहारज, अन्य)
    nidan = v.get("nidan") or {}
    aaharaj = [_clip(x, 85) for x in (nidan.get("aaharaj") or [])[:4] if str(x).strip()]
    if aaharaj:
        cards["nidan_aahar"] = ("आहारज निदान", aaharaj)
    vihar_other = [_clip(x, 85) for x in ((nidan.get("viharaj") or [])[:2] + (nidan.get("other") or [])[:2]) if str(x).strip()]
    if vihar_other:
        cards["nidan_vihar"] = ("विहारज व अन्य निदान", vihar_other)

    # 3. सम्प्राप्ति एवं सम्प्राप्ति घटक
    samp_rows = []
    if v.get("samprapti"):
        samp_rows.append(_clip(v["samprapti"], 100))
    sg = v.get("samprapti_ghatak") or {}
    if isinstance(sg, dict):
        for label, key in (("दोष", "dosha"), ("दूष्य", "dushya"), ("स्रोतस", "srotas"), ("अधिष्ठान", "adhishthana")):
            val = sg.get(key)
            if val:
                samp_rows.append(f"{label}: {_clip(_join(val), 75)}")
    if samp_rows:
        cards["samprapti"] = ("सम्प्राप्ति", samp_rows[:4])

    # 4. भेद व लक्षण (grouped 2 per card so every bheda fits cleanly)
    types = v.get("bheda_types") or []
    for idx in range(0, len(types), 2):
        chunk = types[idx: idx + 2]
        rows = []
        for t in chunk:
            tname = str(t.get("type", "")).strip()
            tlak = _clip(t.get("lakshan", ""), 75)
            if tname:
                rows.append(f"{tname}: {tlak}" if tlak else tname)
        if rows:
            part = (idx // 2) + 1
            key = "lakshan" if part == 1 else f"lakshan_{part}"
            title = "भेद एवं लक्षण" if part == 1 else f"भेद एवं लक्षण ({part})"
            cards[key] = (title, rows)

    # 5. शमन चिकित्सा (एकल औषधि, चूर्ण, वटी, क्वाथ, रस औषधि)
    chikitsa = v.get("saman_chikitsa") or {}
    group1 = []
    for label, key in (("एकल औषधि", "ekal_aushadhi"), ("चूर्ण", "churna"), ("वटी", "vati")):
        items = chikitsa.get(key) or []
        if items:
            group1.append(f"{label}: {_clip(_join(items[:3]), 78)}")
    if group1:
        cards["chikitsa_1"] = ("शमन चिकित्सा (१)", group1)

    group2 = []
    for label, key in (("क्वाथ/आसव", "kwath_asav_arishta"), ("रस औषधि", "ras_aushadhi")):
        items = chikitsa.get(key) or []
        if items:
            group2.append(f"{label}: {_clip(_join(items[:3]), 78)}")
    if group2:
        cards["chikitsa_2"] = ("शमन चिकित्सा (२)", group2)

    # 6. संशोधन व योग-उपाय
    shodhan_rows = []
    for s in (v.get("sanshodhan_chikitsa") or [])[:3]:
        shodhan_rows.append(f"शोधन: {_clip(s, 80)}")
    for u in (v.get("upayadhi_chikitsa") or [])[:2]:
        shodhan_rows.append(_clip(u, 85))
    for y in (v.get("yog_upay") or [])[:2]:
        shodhan_rows.append(_clip(y, 85))
    if shodhan_rows:
        cards["shodhan"] = ("संशोधन एवं उपाय", shodhan_rows[:4])

    # 7. पथ्य एवं अपथ्य
    pathya = v.get("pathya") or {}
    p_rows = []
    if pathya.get("aahar"):
        p_rows.append(f"आहार: {_clip(pathya['aahar'], 85)}")
    if pathya.get("vihar"):
        p_rows.append(f"विहार: {_clip(pathya['vihar'], 85)}")
    if p_rows:
        cards["pathya"] = ("पथ्य (क्या करें)", p_rows)

    apathya = v.get("apathya") or {}
    a_rows = []
    if apathya.get("aahar"):
        a_rows.append(f"न खाएँ: {_clip(apathya['aahar'], 85)}")
    if apathya.get("vihar"):
        a_rows.append(f"न करें: {_clip(apathya['vihar'], 85)}")
    if a_rows:
        cards["apathya"] = ("अपथ्य (क्या न करें)", a_rows)

    # 8. आधुनिक दृष्टिकोण
    if v.get("latest_developments"):
        cards["modern"] = ("आधुनिक दृष्टिकोण", [_clip(v["latest_developments"], 110)])

    return cards


def build_vyadhi_full_prompt(v: dict, cards: dict, recent_hooks: list[str]) -> str:
    """Build a complete Mini-Clinic / Patient Case-Study script (~2.5-3.5 min, zero facts skipped)."""
    name = spoken_vyadhi_name(v)
    eng = v.get("disease_name_english", "")
    nidan = v.get("nidan") or {}
    ghatak = v.get("samprapti_ghatak") or {}
    bheda = [{"type": t.get("type"), "lakshan": str(t.get("lakshan", ""))[:130]} for t in (v.get("bheda_types") or [])[:6]]
    saman = v.get("saman_chikitsa") or {}
    facts = {
        "name_hi": name,
        "name_en": eng,
        "introduction": str(v.get("introduction") or "")[:400],
        "nidan_aaharaj": (nidan.get("aaharaj") or [])[:5],
        "nidan_viharaj": (nidan.get("viharaj") or [])[:5],
        "samprapti": str(v.get("samprapti") or "")[:300],
        "samprapti_ghatak": ghatak,
        "bheda_types": bheda,
        "sanshodhan_chikitsa": (v.get("sanshodhan_chikitsa") or [])[:6],
        "saman_chikitsa": {k: vals[:5] for k, vals in saman.items() if isinstance(vals, list) and vals},
        "yog_upay": (v.get("yog_upay") or [])[:4],
        "pathya": v.get("pathya") or {},
        "apathya": v.get("apathya") or {},
        "available_cards": list(cards.keys()),
    }
    avoid = "\n".join(f"- {h}" for h in recent_hooks[-6:]) or "- (none)"
    return f"""
You are writing a COMPLETE, VIRAL **Ayurveda Mini-Clinic / Patient Case-Study** video script (14 to 24 lines, 2 to 3.5 minutes) for "{name}" ({eng}).
DO NOT write a dry textbook monologue! Use realistic roleplay:
  - "patient" = **5th CHARACTER — PATIENT (रोगी)** who walks in suffering from the real-life symptoms of {name}.
  - "vaid" = **GURUJI (अनुभवी वैद्य)** who takes clinical history, connects the dots, and teaches everything clearly.
  - "chhatra" / "chhatra2" / "chhatri" = **ALL 3 STUDENTS** sitting with Guruji learning live from this patient's case!

MANDATORY 3-ACT STORY FLOW (use ONLY the facts given below):
ACT 1 — MINI-CLINIC CONSULTATION (History-Taking):
1. chhatra: starts the video DIRECTLY with a scroll-stopping spoken symptom-curiosity hook (NO "नमस्ते" / boring intro!), e.g.:
   - Winning example: "चेहरा पीला पड़ना, थकान और कमज़ोरी — कहीं ये पाण्डु रोग के संकेत तो नहीं?"
   - Pattern: "[2-3 मुख्य लक्षण from data] — कहीं ये {name} के संकेत तो नहीं?" (card: intro)
1b. patient (रोगी): immediately walks in confirming those exact real-life symptoms of {name}! (card: intro)
2. vaid: calms the patient and asks specific history questions about diet, routine, and habits (आहारज व विहारज निदान) from the data. (card: nidan)
3. patient (रोगी): confesses matching everyday habits/triggers from nidan_aaharaj & nidan_viharaj! (card: nidan)

ACT 2 — DIAGNOSIS, SAMPRAPTI & BHEDA (Students + Guruji):
4. chhatri: amazed reaction asking how Ayurveda explains this exact problem (card: intro or samprapti).
5. vaid: explains introduction + samprapti clearly in spoken Hindi.
6. chhatra2: asks for Samprapti Ghatak (दोष, दूष्य, अधिष्ठान, स्रोत दुष्टि, अग्निदुष्टि, साध्यासाध्यता).
7. vaid: gives the complete Samprapti Ghatak from the data. (card: samprapti or ghatak)
8. chhatri: asks about the types (भेद) & key symptoms (लक्षण).
9. vaid: explains all bheda_types briefly and clearly, pointing out which one matches this patient! (card: lakshan)

ACT 3 — CHIKITSA SUTRA, PATHYA-APATHYA & WRAP-UP:
10. chhatri: asks for Shodhan & Shaman Chikitsa + Yog.
11. vaid: clearly says treatment must be under a qualified Vaidya's supervision, then covers sanshodhan_chikitsa, key saman_chikitsa formulations, and yog_upay. (card: chikitsa)
12. chhatra2: asks about daily Pathya & Apathya (क्या खाएँ और क्या न खाएँ).
13. vaid: explains Pathya (what to eat/do) and Apathya (what to avoid). (cards: pathya, apathya)
14. patient (रोगी): thanks Guruji sincerely ("धन्यवाद गुरुजी! आज मुझे अपनी परेशानी का असली कारण और सही रास्ता समझ आया।").
15. vaid: brief educational disclaimer + interactive viewer comment question ("कमेंट में बताएँ — अगला केस-स्टडी वीडियो किस रोग पर चाहिए?"). (YouTube/App CTA is added automatically.)

LANGUAGE & SAFETY RULES:
- Pure spoken Hindi in Devanagari ONLY. No Roman letters, no digits, no emojis, no quotes, no brackets.
- Short, natural spoken sentences (<= 18 words per sentence).
- Never promise a cure ("इलाज", "100%", "गारंटी" forbidden). Always say "उपयोगी/सहायक माना गया है" and "योग्य वैद्य की देखरेख में".
- Avoid repeating these hooks:
{avoid}

VYADHI FACTS (use ONLY these):
{json.dumps(facts, ensure_ascii=False, indent=1)}

Return strictly valid JSON:
{{
  "hook_text": "punchy 5-9 word patient-case banner in Devanagari",
  "bgm": "calm|warm|bright|mystic",
  "telegram_caption": "2-line engaging Hindi summary of this clinic case study",
  "lines": [
    {{"who": "patient|chhatra|chhatra2|chhatri|vaid", "text": "...", "card": "intro|nidan|samprapti|lakshan|chikitsa|pathya|apathya|", "tone": "hook|curious|excited|warm|calm|serious|warning"}}
  ]
}}
""".strip()


def template_vyadhi_full_dialogue(v: dict, cards: dict) -> dict:
    """Complete facts-only fallback for the full Vyadhi video."""
    name = spoken_vyadhi_name(v)
    lines = []

    def add(who, text, card=""):
        t = str(text or "")
        t = re.sub(r"\([^)]*[A-Za-z][^)]*\)", "", t)
        t = re.sub(r"[A-Za-z]+", "", t)
        t = t.replace("इलाज", "चिकित्सा").replace("गारंटी", "लाभ")
        t = re.sub(r"\s+", " ", t).strip(" ,।")
        if len(t.split()) >= 2:
            if t[-1] not in "।?!":
                t += "।"
            lines.append({"who": who, "text": t, "card": card if card in cards else ""})

    hook_q, _banner = build_vyadhi_hook_line(v)
    add("chhatra", hook_q, "intro")
    intro = (v.get("introduction") or "").strip()
    if intro:
        for sent in re.split(r"[।.]", intro)[:2]:
            if sent.strip():
                add("vaid", sent.strip() + "।", "intro")
    else:
        add("vaid", f"बहुत बढ़िया सवाल, आज हम {name} का पूरा शास्त्रीय अध्ययन करेंगे।", "intro")

    nidan = v.get("nidan") or {}
    if nidan.get("aaharaj"):
        add("vaid", f"सबसे पहले आहारज निदान सुनिए, {_join(nidan['aaharaj'][:4])}।", "nidan_aahar")
    if nidan.get("viharaj") or nidan.get("other"):
        comb = (nidan.get("viharaj") or [])[:3] + (nidan.get("other") or [])[:2]
        add("vaid", f"विहारज और अन्य कारणों में आते हैं, {_join(comb)}।", "nidan_vihar")

    if v.get("samprapti") or v.get("samprapti_ghatak"):
        add("chhatri", "गुरुजी, शरीर में इसकी सम्प्राप्ति कैसे बनती है?", "samprapti")
        if v.get("samprapti"):
            for sent in re.split(r"[।.]", v["samprapti"])[:2]:
                if sent.strip():
                    add("vaid", sent.strip() + "।", "samprapti")
        sg = v.get("samprapti_ghatak") or {}
        if isinstance(sg, dict):
            parts = [f"{lbl} {_join(sg[k])}" for lbl, k in (("दोष", "dosha"), ("दूष्य", "dushya"), ("स्रोतस", "srotas")) if sg.get(k)]
            if parts:
                add("vaid", "इसके मुख्य सम्प्राप्ति घटक हैं, " + ", ".join(parts) + "।", "samprapti")

    types = v.get("bheda_types") or []
    if types:
        add("chhatra2", "गुरुजी, इसके प्रमुख भेद और लक्षण क्या हैं?", "lakshan")
        for idx, t in enumerate(types):
            part = (idx // 2) + 1
            ckey = "lakshan" if part == 1 else f"lakshan_{part}"
            tname = t.get("type", "")
            tlak = str(t.get("lakshan", "")).strip()
            if tname and tlak:
                add("vaid", f"{tname} में, {tlak[:120]}।", ckey)
            elif tname:
                add("vaid", f"एक प्रमुख भेद है {tname}।", ckey)

    chikitsa = v.get("saman_chikitsa") or {}
    if any(chikitsa.values()):
        add("chhatri", "गुरुजी, ग्रंथों में इसका चिकित्सा सूत्र क्या बताया गया है?", "chikitsa_1")
        for lbl, key, ckey in (
            ("एकल औषधियों में", "ekal_aushadhi", "chikitsa_1"),
            ("प्रमुख चूर्ण योग", "churna", "chikitsa_1"),
            ("मुख्य वटी योग", "vati", "chikitsa_1"),
            ("क्वाथ और आसव अरिष्ट", "kwath_asav_arishta", "chikitsa_2"),
            ("रस औषधियाँ", "ras_aushadhi", "chikitsa_2"),
        ):
            items = chikitsa.get(key) or []
            if items:
                add("vaid", f"{lbl} हैं, {_join(items[:4])}।", ckey)

    if v.get("sanshodhan_chikitsa") or v.get("upayadhi_chikitsa"):
        shodhan = (v.get("sanshodhan_chikitsa") or [])[:3]
        if shodhan:
            add("vaid", f"संशोधन चिकित्सा में {_join(shodhan)} का विधान है।", "shodhan")

    pathya = v.get("pathya") or {}
    if pathya.get("aahar") or pathya.get("vihar"):
        add("chhatra2", "रोगी के लिए पथ्य और अपथ्य क्या रखना चाहिए?", "pathya")
        if pathya.get("aahar"):
            add("vaid", f"पथ्य आहार में {str(pathya['aahar'])[:120]}।", "pathya")
        if pathya.get("vihar"):
            add("vaid", f"पथ्य विहार में {str(pathya['vihar'])[:120]}।", "pathya")

    apathya = v.get("apathya") or {}
    if apathya.get("aahar") or apathya.get("vihar"):
        if apathya.get("aahar"):
            add("vaid", f"अपथ्य में {str(apathya['aahar'])[:120]} से बचना चाहिए।", "apathya")
        if apathya.get("vihar"):
            add("vaid", f"साथ ही {str(apathya['vihar'])[:120]} से परहेज करें।", "apathya")

    if v.get("latest_developments"):
        add("vaid", f"आधुनिक दृष्टिकोण से, {str(v['latest_developments'])[:130]}।", "modern")

    add("vaid", f"इस प्रकार {name} के निदान, सम्प्राप्ति, लक्षण और चिकित्सा को समझना अत्यंत महत्वपूर्ण है।", "intro")

    return {
        "lines": lines,
        "hook_text": f"{name} की संपूर्ण शास्त्रीय जानकारी",
        "telegram_caption": f"🩺 {name} — संपूर्ण निदान, सम्प्राप्ति, लक्षण, चिकित्सा व पथ्य-अपथ्य।",
    }
