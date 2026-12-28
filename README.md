# Ayurveda Auto-Reels (Dravya + Vyadhi)

> **Current schedule:** daily 04:00 PM IST: one quiz video (3 AIAPGET MCQs), then one Dravya/Vyadhi video.
> Nothing repeats. A finished list stops and sends one Telegram notice. Add entries to resume.
> The older schedule notes below are outdated.

Roz **sirf 1 reel**, **04:00 PM IST** par. Type roz badalta hai (alternate):

| Din | Type | Source |
|-----|------|--------|
| Aaj | **Dravya** (herb/drug) | `drugs.json` (90 heavy-weight entries) |
| Kal | **Vyadhi** (disease) | `vyadhis.json` (50 heavy-weight entries) |
| Parso | Dravya ... | aur aise hi chalta rahega |

Telegram se naam bhejkar banwayi gayi reel is alternate order ko disturb nahi karti.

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

## Setup
1. Push this folder to GitHub.
2. Secrets: `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (required).  
   Optional: `OPENROUTER_API_KEY`, `CF_ACCOUNT_ID`, `CF_API_TOKEN`, `POLLINATIONS_API_KEY`.
3. Deploy `cloudflare-worker/worker.js` (optional, only for on-demand reels) and point Telegram webhook to it.
4. Test: Actions → **Ayurveda Dravya + Vyadhi Reels** → Run workflow.

## Local test
```bash
# Drug reel
OFFLINE_DEMO=1 CUSTOM_TEXT=अश्वगंधा python main.py

# Vyadhi reel
OFFLINE_DEMO=1 CUSTOM_TEXT="/vyadhi श्वास" python main.py

# Force type
REEL_TYPE=vyadhi OFFLINE_DEMO=1 python main.py

# Regenerate all art assets (only needed if you edit them)
python generate_extra_assets.py && python generate_more_assets.py
```

## Notes
- One reel ≈ 3–6 min render time.
- **Daily look rotation:** 7 looks (background + props + falling petals / leaves / fireflies / sparkles) cycle automatically, so no two days in a row look alike. Defined in `LOOKS` in `animator.py`.
- Assets: 8 backgrounds, 24 props, 12 decor pieces, 10 effects (all drawn by `generate_extra_assets.py` + `generate_more_assets.py`).
- `history.json` tracks both `next_drug_index` and `next_vyadhi_index`.
- Educational only – not medical advice.

## Dual-Video Output (Highlight + Full Complete Info)
- By default (`VIDEO_MODE=both`), every run produces and sends **two** videos to Telegram for the same topic:
  1. **Highlight Reel** (`*_highlight.mp4`, ≤ 58s): crisp hooky reel pointing to the full video on YouTube & App.
  2. **Full Main Video** (`*_full.mp4`, unlimited duration): complete, in-depth info covering all fields/cards, ending with a YouTube channel & App CTA.
- Optional secret/env: `YOUTUBE_CHANNEL_URL` to include your channel link in Telegram captions.
