# Ayurveda Dravya Reels (100% free pipeline)

Roz **2 reel** (8 ghante ke antar par: 08:00 AM aur 04:00 PM IST) `drugs.json` ke dravyon par banti hain aur seedha Telegram par aati hain.

## Reel me kya hota hai
- **Hook (pehle 3 second):** ek chhatra gurujee se curiosity wala sawal puchta hai (dravya ke asli fact par), screen par bada hook banner.
- **2D characters:** ek vaid (guru) + 3 students. Vaid ka **muh awaaz ke hisaab se khulta hai (lip-sync)**, dono **haath gesture karte hain**, board ki taraf point karta hai. Students ke muh bhi bolte waqt khulte hain, ek student haath uthakar sawal puchta hai, ek notes likhta hai, end me sab cheer karte hain.
- **Board:** dravya ki AI-generated tasveer + info card (परिचय, रस पंचक, कर्म, प्रयोग, योग, पहचान) jo `drugs.json` se aate hain. LLM sirf bolne ki script likhta hai, facts data se hi lete hain.
- **Captions** (har speaker ka alag rang), progress bar, aur aakhri line me app ka CTA.

## Assets kaise bante hain
| Asset | Kaise | Kahan save hota hai |
|---|---|---|
| Gurukul background | AI (Cloudflare FLUX, fir Pollinations) pehli baar me | `assets/backgrounds/gurukul.png` (GitHub me commit) |
| Har dravya ki tasveer | AI, jab us dravya ka reel bane | `assets/herbs/<no>_<naam>.png` (GitHub me commit) |
| Vaid + students (sprites) | Code se draw hote hain (`characters.py`) taaki muh/haath hamesha sahi hilen | `assets/characters/*.png` (already included) |

AI image na bane to built-in background / herb badge lagta hai, reel phir bhi ban jaati hai, aur agli baar AI dobara try hota hai.
Characters badalne hon to `characters.py` edit karke `python characters.py` chalaiye.

## Setup
1. Is folder ki saari files GitHub repo (`tetulmarikehum-hue/charaka-samhita-auto-reels`) me push karein (purani `chapters.json`, `scripts.json` ki ab zaroorat nahi).
2. Repo -> Settings -> Secrets and variables -> Actions: `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (zaroori); `OPENROUTER_API_KEY`, `CF_ACCOUNT_ID`, `CF_API_TOKEN`, `POLLINATIONS_API_KEY` (optional).
3. Cloudflare Worker me `cloudflare-worker/worker.js` paste karein. Secrets: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GITHUB_TOKEN` (Actions: write wala token). Telegram webhook us worker URL par set karein.
4. Actions tab -> **Ayurveda Dravya Reels** -> Run workflow se test karein.

## Telegram commands
- `अगुरू` / `Agaru` / `/drug अश्वगंधा`: us dravya ki reel
- `/next`: sequence ka agla dravya
- `/script <hindi script>`: apni script par reel (vaid bolega)

## Dhyan dene wali baatein
- Scheduled GitHub Actions kabhi 5-15 minute late chalte hain, yeh GitHub ka normal behaviour hai.
- Dravya sequence `history.json` (`next_drug_index`) se chalta hai; 271 dravya poore hone par dobara shuru.
- Ek reel banne me lagbhag 3-5 minute lagte hain (frame-by-frame render).
- Hindi me sirf do edge-tts voices hain (Madhur, Swara). Ladke student ki awaaz Madhur ka high-pitch version hai. Env `TTS_VOICE_*` se badal sakte hain.
- Local test (bina internet/keys): `OFFLINE_DEMO=1 CUSTOM_TEXT=अश्वगंधा python main.py` (nakli awaaz, `build/` me video).
