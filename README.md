# Ayurveda Auto-Reels (Dravya + Vyadhi)

Roz **2 reel** (8 ghante ke antar: 08:00 AM aur 04:00 PM IST):

| Time (IST) | Type | Source |
|------------|------|--------|
| 08:00 AM | **Dravya** (herb/drug) | `drugs.json` (271 entries) |
| 04:00 PM | **Vyadhi** (disease) | `vyadhis.json` (150 entries) |

System automatically alternates. You can also force type via Telegram.

## Reel format

### Common
- **Hook (first 3s):** big curiosity banner
- 2D characters (vaid + 3 students) with lip-sync + gestures
- Info cards on board
- Captions, progress bar, app CTA

### Dravya reel
Cards: परिचय, रस पंचक, कर्म, प्रयोग, योग, पहचान

### Vyadhi reel (extra hooky)
Cards: परिचय, मुख्य कारण, लक्षण/भेद, चिकित्सा सूत्र, पथ्य, अपथ्य  
Hook is designed so the viewer stops scrolling (real-life problem framing, not textbook).

## Telegram commands
- `अश्वगंधा` / `/drug अश्वगंधा` → that drug reel
- `/vyadhi श्वास` / `/vyadhi next` → disease reel
- `/next` → automatic next (alternates drug ↔ vyadhi)
- `/script <hindi>` → custom script

## Setup
1. Push this folder to GitHub.
2. Secrets: `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (required).  
   Optional: `OPENROUTER_API_KEY`, `CF_ACCOUNT_ID`, `CF_API_TOKEN`, `POLLINATIONS_API_KEY`.
3. Deploy `cloudflare-worker/worker.js` and point Telegram webhook to it.
4. Test: Actions → **Ayurveda Dravya + Vyadhi Reels** → Run workflow.

## Local test
```bash
# Drug reel
OFFLINE_DEMO=1 CUSTOM_TEXT=अश्वगंधा python main.py

# Vyadhi reel
OFFLINE_DEMO=1 CUSTOM_TEXT="/vyadhi श्वास" python main.py

# Force type
REEL_TYPE=vyadhi OFFLINE_DEMO=1 python main.py
```

## Notes
- One reel ≈ 3–6 min render time.
- `history.json` tracks both `next_drug_index` and `next_vyadhi_index`.
- Educational only – not medical advice.
