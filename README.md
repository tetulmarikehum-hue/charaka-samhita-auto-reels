# Charaka Samhita Sutrasthana Auto-Reels (100% Free Pipeline)

Har din **Charaka Samhita ke Sutrasthana** (Chapters 1–30) se ek naya, interesting Ayurveda topic pick karke 10–15 second ka animated vertical video (Hindi/Hinglish voiceover + captions) banata hai aur seedha aapke **Telegram** par bhejta hai.

## Free Stack Used
- **Script & Prompts:** OpenRouter (`openrouter/free`) with Google Gemini API fallback
- **Images (9:16):** Cloudflare Workers AI (`FLUX.1-schnell`) with Pollinations.ai zero-key fallback
- **Voiceover & Captions:** Python `edge-tts` (`hi-IN-SwaraNeural`)
- **Video Assembly:** `FFmpeg` (Ken Burns zoom/pan + burned-in subtitles)
- **Automation & Memory:** GitHub Actions + `history.json`
- **Delivery:** Telegram Bot API (`sendVideo`)

## 5-Minute Setup Guide

1. **GitHub Repo Banayein:** Is folder ki saari files (`.github/workflows/daily_video.yml` samet) ek GitHub repository mein push karein.
2. **Telegram Bot Banayein:**
   - Telegram par `@BotFather` ko `/newbot` bhejein aur **Bot Token** copy karein.
   - Apne naye bot ko `/start` bhejein, phir `@userinfobot` se apna numeric **Chat ID** lein.
3. **Free API Keys Lein:**
   - **OpenRouter:** `openrouter.ai` par free account banakar API key lein.
   - *(Optional Backup)* **Google AI Studio:** `aistudio.google.com` se free Gemini API key.
   - *(Optional Fast Images)* **Cloudflare:** Workers AI se `CF_ACCOUNT_ID` aur `CF_API_TOKEN` (agar nahi daalenge toh bot automatically free **Pollinations.ai** use karega!).
4. **GitHub Secrets Add Karein:**
   Repo ke **Settings → Secrets and variables → Actions → New repository secret** mein ye add karein:
   - `OPENROUTER_API_KEY`
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
   - `GEMINI_API_KEY` *(optional fallback)*
   - `CF_ACCOUNT_ID` & `CF_API_TOKEN` *(optional, Pollinations fallback built-in hai)*
5. **Test Run Karein:**
   Repo ke **Actions** tab mein jakar **Daily Charaka Ayurveda Video → Run workflow** par click karein. 1–2 minute mein video aapke Telegram par aa jayega!
