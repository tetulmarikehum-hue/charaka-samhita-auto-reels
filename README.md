Charaka Samhita Sutrasthana Auto-Reels (100% Free Pipeline)
Har din Charaka Samhita ke Sutrasthana (Chapters 1–30) se ek naya, interesting Ayurveda topic pick karke 10–15 second ka animated vertical video (Hindi/Hinglish voiceover + captions) banata hai aur seedha aapke Telegram par bhejta hai.
Free Stack Used
Script & Prompts: Google Gemini (pehle try hota hai, Hindi ke liye behtar) with OpenRouter fallback
Images (9:16): Cloudflare Workers AI (FLUX.1-schnell) with Pollinations.ai zero-key fallback
Voiceover & Captions: Python edge-tts (hi-IN-SwaraNeural)
Video Assembly: FFmpeg (Ken Burns zoom/pan + burned-in subtitles)
Automation & Memory: GitHub Actions + history.json
Delivery: Telegram Bot API (sendVideo)
5-Minute Setup Guide
GitHub Repo Banayein: Is folder ki saari files (.github/workflows/daily_video.yml samet) ek GitHub repository mein push karein.
Telegram Bot Banayein:
Telegram par @BotFather ko /newbot bhejein aur Bot Token copy karein.
Apne naye bot ko /start bhejein, phir @userinfobot se apna numeric Chat ID lein.
Free API Keys Lein:
Google AI Studio (recommended): aistudio.google.com se free Gemini API key.
(Optional Backup) OpenRouter: openrouter.ai par free account banakar API key.
(Optional Fast Images) Cloudflare: Workers AI se CF_ACCOUNT_ID aur CF_API_TOKEN (agar nahi daalenge toh bot automatically free Pollinations.ai use karega!).
GitHub Secrets Add Karein: Repo ke Settings → Secrets and variables → Actions → New repository secret mein ye add karein:
GEMINI_API_KEY
TELEGRAM_BOT_TOKEN
TELEGRAM_CHAT_ID
OPENROUTER_API_KEY (optional fallback)
CF_ACCOUNT_ID & CF_API_TOKEN (optional, Pollinations fallback built-in hai)
Test Run Karein: Repo ke Actions tab mein jakar Daily Charaka Ayurveda Video → Run workflow par click karein. 1–2 minute mein video aapke Telegram par aa jayega!
Script aur Hindi voice kaise sudhri (v2)
Gemini pehle, OpenRouter free model sirf backup. Free random model ki Hindi kamzor thi.
Pure Devanagari Hindi script. Prompt me saaf rules hain: koi English/Roman word nahi, koi digit nahi, chhote bolchaal ke vakya, Sanskrit shabd Devanagari me. Isse voice galat uchcharan nahi karti.
Code khud check karta hai (validate_script_text): Roman letters, digits, 32-42 words se bahar, lambe vakya, aur "इलाज / ठीक हो / गारंटी" jaise medical-claim wale shabd mile to script reject hoke dobara likhwai jaati hai (3 tries).
Editor pass: dusre LLM call me script ko "bolne layak" banaya jaata hai. Band karna ho to env EDIT_PASS=0.
Koi shloka ya number nahi gadha jaata. Prompt me aisa karna mana hai, kyunki LLM galat shloka bana deta hai.
Voice 12-14 sec: agar bolne me 14 sec se zyada lage to apne aap thodi tez dobara bolwai jaati hai. Speed ke liye TTS_RATE, awaaz ke liye TTS_VOICE (hi-IN-MadhurNeural male).
Captions Pillow se bante hain (Noto Sans Devanagari), isliye matra aur conjuncts sahi dikhte hain. Pehle DejaVu font me Devanagari hota hi nahi tha.
Testing ke liye DRY_RUN=1 python main.py video banata hai par Telegram aur history.json ko nahi chhuta.
