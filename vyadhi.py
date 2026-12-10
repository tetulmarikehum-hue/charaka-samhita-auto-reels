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
    name = spoken_vyadhi_name(v)
    eng = v.get("disease_name_english", "")
    facts = {
        "name_hi": name,
        "name_en": eng,
        "introduction": v.get("introduction") or "",
        "nidan": v.get("nidan") or {},
        "samprapti": v.get("samprapti") or "",
        "samprapti_ghatak": v.get("samprapti_ghatak") or {},
        "bheda_types": v.get("bheda_types") or [],
        "saman_chikitsa": v.get("saman_chikitsa") or {},
        "sanshodhan_chikitsa": v.get("sanshodhan_chikitsa") or [],
        "upayadhi_chikitsa": v.get("upayadhi_chikitsa") or [],
        "yog_upay": v.get("yog_upay") or [],
        "pathya": v.get("pathya") or {},
        "apathya": v.get("apathya") or {},
        "latest_developments": v.get("latest_developments") or "",
    }
    card_keys = ", ".join(cards.keys())
    avoid = "\n".join(f"- {h}" for h in recent_hooks[-6:]) or "- (none)"

    return f"""
Create a COMPLETE, IN-DEPTH classroom teaching session (no time limit — cover EVERY detail thoroughly, typically 18 to 32 dialogue lines) about the Ayurvedic disease below.

GOAL: This is the FULL MAIN VIDEO for serious Ayurveda students (BAMS / AIAPGET) and learners. Do NOT skip any section from the facts!
Cover in clear sequence:
1. Hook question by chhatra (curious, engaging) + teacher intro & modern correlation (card: intro)
2. Complete Nidan — Aaharaj, Viharaj, and other causes (cards: nidan_aahar, nidan_vihar)
3. Samprapti & Samprapti Ghatak — Dosha, Dushya, Srotas, Adhishthana (card: samprapti)
4. All Bheda (types) & their key Lakshan — use student follow-up questions between types so it feels like a live class (cards: {card_keys})
5. Complete Chikitsa Sutra — Shaman Chikitsa (Ekal Aushadhi, Churna, Vati, Kwath/Asava, Ras Aushadhi) + Sanshodhan Chikitsa + Upayadhi/Yog (cards: chikitsa_1, chikitsa_2, shodhan)
6. Pathya (what to eat & do) and Apathya (what to avoid) (cards: pathya, apathya)
7. Modern / latest perspective if present in facts (card: modern)
8. Closing summary line by vaid (Do NOT mention YouTube or app — that CTA is added automatically at the end).

STYLE & TTS RULES:
- Pure spoken Hindi in Devanagari ONLY. No Roman/English letters, no digits (write numbers in Hindi words), no emojis, no brackets, no quotes.
- Every sentence MUST be <= 18 words so TTS sounds crisp and natural.
- Keep students active with short curious questions or reactions ("गुरुजी, इसके मुख्य भेद कौन-कौन से हैं?", "तो चिकित्सा में कौन-सी औषधियाँ श्रेष्ठ हैं?").
- No cure promises or guarantees ("इलाज", "100%", "गारंटी" forbidden; say "ग्रंथों में बताया गया है" or "चिकित्सा सूत्र में वर्णित है").
- Use ONLY the available card keys: {card_keys}

AVOID repeating these recent hooks:
{avoid}

COMPLETE FACTS (cover all of these):
{json.dumps(facts, ensure_ascii=False, indent=1)}

Return strictly valid JSON:
{{
  "hook_text": "punchy hook question in Devanagari (max 10 words)",
  "telegram_caption": "2-line Hindi summary of this complete video",
  "lines": [
    {{"who": "chhatra|chhatri|vaid", "text": "...", "card": "<card_key>"}}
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

    add("chhatra", f"गुरुजी, आज {name} के बारे में पूरी और विस्तृत जानकारी समझाइए।", "intro")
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
        add("chhatra", "गुरुजी, इसके प्रमुख भेद और लक्षण क्या हैं?", "lakshan")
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
        add("chhatra", "रोगी के लिए पथ्य और अपथ्य क्या रखना चाहिए?", "pathya")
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
