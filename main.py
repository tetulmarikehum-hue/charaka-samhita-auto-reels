import asyncio
import base64
import json
import os
import re
import subprocess
import time
import urllib.parse
from pathlib import Path

import edge_tts
import requests
from PIL import Image, ImageDraw

ROOT = Path(__file__).parent
CHAPTERS_FILE = ROOT / "chapters.json"
HISTORY_FILE = ROOT / "history.json"
WORK_DIR = ROOT / "build"
WORK_DIR.mkdir(exist_ok=True)

TTS_VOICE = os.getenv("TTS_VOICE", "hi-IN-SwaraNeural")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "").strip()
POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY", "").strip()
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()


def load_json(path: Path) -> dict | list:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict | list) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def extract_json_block(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"No JSON found in LLM response:\n{text}")
    return json.loads(cleaned[start : end + 1])


def generate_script_openrouter(prompt: str) -> dict:
    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/ayurveda-auto-reels",
        "X-Title": "Charaka Sutrasthana Auto Reels",
    }
    payload = {
        "model": "openrouter/free",
        "messages": [
            {"role": "system", "content": "You are an authentic Ayurveda educator. Return ONLY valid JSON."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return extract_json_block(content)


def generate_script_gemini(prompt: str) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7},
    }
    resp = requests.post(url, json=payload, timeout=60)
    resp.raise_for_status()
    content = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    return extract_json_block(content)


def get_daily_content(chapter_info: dict, previously_covered: list[str]) -> dict:
    avoid_str = ", ".join(previously_covered) if previously_covered else "None"
    prompt = f"""
Pick ONE fascinating, practical, relatable topic from Charaka Samhita Sutrasthana:
Chapter {chapter_info['chapter']}: {chapter_info['name']} ({chapter_info['chatushka']} Chatushka)
Core Themes: {chapter_info['themes']}
Already covered topics to AVOID: {avoid_str}

Create a crisp 10 to 15-second vertical short video script in natural conversational Hinglish (Devanagari Hindi mixed with simple English words, easy for TTS pronunciation).
Return strictly valid JSON with these exact keys:
{{
  "topic": "Short English+Sanskrit topic title",
  "hook": "3-6 word catchy Hinglish hook for the first 2 seconds",
  "script": "22 to 28 words of spoken Hinglish/Hindi narration (10-14 seconds when read aloud). No emojis, no hashtags, no brackets.",
  "pexels_query": "2-3 word English stock photo keyword like ayurveda herbs tea",
  "scenes": [
    "Detailed vertical 9:16 illustration prompt 1 matching the hook, warm ancient Indian Ayurveda aesthetic, botanical art, soft golden lighting, NO text or words in image",
    "Detailed vertical 9:16 illustration prompt 2 matching the core tip, clean Ayurvedic visual, warm studio lighting, NO text or words in image",
    "Detailed vertical 9:16 illustration prompt 3 matching the takeaway, peaceful morning wellness mood, NO text or words in image"
  ],
  "telegram_caption": "2-line engaging Hinglish summary mentioning Charaka Samhita Sutrasthana Ch. {chapter_info['chapter']} ({chapter_info['name']}) + short educational disclaimer."
}}
"""
    if OPENROUTER_API_KEY:
        try:
            print("Generating script via OpenRouter (openrouter/free)...")
            return generate_script_openrouter(prompt)
        except Exception as exc:
            print(f"OpenRouter failed: {exc}")

    if GEMINI_API_KEY:
        print("Falling back to Google Gemini API...")
        return generate_script_gemini(prompt)

    raise RuntimeError("Neither OPENROUTER_API_KEY nor GEMINI_API_KEY succeeded.")


def generate_image_cloudflare(prompt: str, out_path: Path) -> bool:
    if not (CF_ACCOUNT_ID and CF_API_TOKEN):
        return False
    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    headers = {"Authorization": f"Bearer {CF_API_TOKEN}"}
    payload = {"prompt": prompt[:2000], "steps": 6}
    resp = requests.post(url, headers=headers, json=payload, timeout=90)
    if resp.status_code != 200:
        print(f"Cloudflare AI HTTP {resp.status_code}: {resp.text[:200]}")
        return False
    content_type = resp.headers.get("Content-Type", "")
    if "application/json" in content_type:
        b64 = resp.json().get("result", {}).get("image")
        if not b64:
            return False
        out_path.write_bytes(base64.b64decode(b64))
    else:
        out_path.write_bytes(resp.content)
    return out_path.exists() and out_path.stat().st_size > 1000


def generate_image_pollinations(prompt: str, out_path: Path, seed: int) -> bool:
    encoded = urllib.parse.quote(prompt)
    if POLLINATIONS_API_KEY:
        url = f"https://gen.pollinations.ai/image/{encoded}?model=flux&width=720&height=1280&seed={seed}"
        headers = {"Authorization": f"Bearer {POLLINATIONS_API_KEY}"}
    else:
        url = f"https://image.pollinations.ai/prompt/{encoded}?width=720&height=1280&seed={seed}&nologo=true"
        headers = {}
    resp = requests.get(url, headers=headers, timeout=90)
    if resp.status_code != 200:
        print(f"Pollinations HTTP {resp.status_code}: {resp.text[:160]}")
        return False
    out_path.write_bytes(resp.content)
    return out_path.exists() and out_path.stat().st_size > 1000


def fetch_image_pexels(query: str, out_path: Path, idx: int) -> bool:
    if not PEXELS_API_KEY:
        return False
    url = f"https://api.pexels.com/v1/search?query={urllib.parse.quote(query)}&orientation=portrait&per_page=5"
    resp = requests.get(url, headers={"Authorization": PEXELS_API_KEY}, timeout=30)
    if resp.status_code != 200:
        return False
    photos = resp.json().get("photos", [])
    if not photos:
        return False
    photo_url = photos[(idx - 1) % len(photos)]["src"]["large2x"]
    img_resp = requests.get(photo_url, timeout=60)
    if img_resp.status_code != 200:
        return False
    out_path.write_bytes(img_resp.content)
    return True


def generate_fallback_card(title: str, out_path: Path, idx: int) -> None:
    palettes = [((24, 52, 42), (48, 92, 70)), ((62, 44, 28), (112, 78, 46)), ((28, 46, 62), (56, 86, 110))]
    c1, c2 = palettes[(idx - 1) % len(palettes)]
    img = Image.new("RGB", (720, 1280))
    draw = ImageDraw.Draw(img)
    for y in range(1280):
        t = y / 1279
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (720, y)], fill=(r, g, b))
    draw.ellipse([160, 440, 560, 840], outline=(218, 185, 115), width=4)
    img.save(out_path, "PNG")


def fetch_scene_images(scenes: list[str], pexels_query: str, topic: str) -> list[Path]:
    paths = []
    for idx, scene_prompt in enumerate(scenes[:3], start=1):
        out_path = WORK_DIR / f"scene_{idx}.png"
        ok = False
        try:
            ok = generate_image_cloudflare(scene_prompt, out_path)
        except Exception as exc:
            print(f"Cloudflare error on scene {idx}: {exc}")

        if not ok:
            print(f"Trying Pollinations for scene {idx}...")
            try:
                ok = generate_image_pollinations(scene_prompt, out_path, seed=100 + idx)
                if ok:
                    time.sleep(4)
            except Exception as exc:
                print(f"Pollinations error on scene {idx}: {exc}")

        if not ok:
            print(f"Trying Pexels stock photo for scene {idx}...")
            try:
                ok = fetch_image_pexels(pexels_query or "ayurveda herbs", out_path, idx)
            except Exception as exc:
                print(f"Pexels error on scene {idx}: {exc}")

        if not ok:
            print(f"Generating warm Ayurvedic gradient fallback for scene {idx}...")
            generate_fallback_card(topic, out_path, idx)

        paths.append(out_path)
    return paths


def fmt_srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    hrs, ms = divmod(ms, 3600000)
    mins, ms = divmod(ms, 60000)
    secs, ms = divmod(ms, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def build_fallback_srt(text: str, duration: float, srt_path: Path) -> None:
    words = text.split()
    if not words:
        return
    chunk_size = 4
    chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]
    step = duration / len(chunks)
    lines = []
    for i, chunk in enumerate(chunks, start=1):
        start_t = fmt_srt_time((i - 1) * step)
        end_t = fmt_srt_time(i * step)
        lines.append(f"{i}\n{start_t} --> {end_t}\n{chunk}\n")
    srt_path.write_text("\n".join(lines), encoding="utf-8")


async def synthesize_voice_and_subtitles(text: str, audio_path: Path, srt_path: Path) -> None:
    communicate = edge_tts.Communicate(text, TTS_VOICE, rate="+8%")
    submaker = edge_tts.SubMaker()
    with open(audio_path, "wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)
    srt_text = submaker.get_srt().strip()
    if srt_text:
        srt_path.write_text(srt_text + "\n", encoding="utf-8")


def get_audio_duration(audio_path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def render_video(images: list[Path], audio_path: Path, srt_path: Path, script_text: str, out_video: Path) -> None:
    duration = max(get_audio_duration(audio_path), 10.0)
    if not srt_path.exists() or srt_path.stat().st_size < 10:
        print("Building timed fallback subtitles...")
        build_fallback_srt(script_text, duration, srt_path)

    seg_dur = duration / len(images)
    fps = 30
    frames_per_seg = int(seg_dur * fps) + 10

    filter_parts = []
    concat_inputs = []
    for i in range(len(images)):
        if i % 2 == 0:
            z_expr = "min(zoom+0.0012,1.15)"
        else:
            z_expr = "if(eq(on,1),1.15,max(zoom-0.0012,1.0))"
        filter_parts.append(
            f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,"
            f"zoompan=z='{z_expr}':d={frames_per_seg}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps},"
            f"trim=duration={seg_dur:.3f},setpts=PTS-STARTPTS,setsar=1[v{i}]"
        )
        concat_inputs.append(f"[v{i}]")

    if srt_path.exists() and srt_path.stat().st_size >= 10:
        rel_srt = srt_path.relative_to(ROOT).as_posix()
        filter_parts.append(
            f"{''.join(concat_inputs)}concat=n={len(images)}:v=1:a=0,"
            f"subtitles={rel_srt}:force_style='FontName=DejaVu Sans,FontSize=14,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=65'[vout]"
        )
    else:
        filter_parts.append(f"{''.join(concat_inputs)}concat=n={len(images)}:v=1:a=0[vout]")

    cmd = ["ffmpeg", "-y"]
    for img in images:
        cmd.extend(["-loop", "1", "-t", f"{seg_dur + 0.5:.3f}", "-i", str(img)])
    cmd.extend(["-i", str(audio_path)])
    cmd.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]",
        "-map", f"{len(images)}:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-shortest",
        str(out_video),
    ])
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def send_to_telegram(video_path: Path, caption: str) -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID.")
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendVideo"
    with open(video_path, "rb") as vf:
        resp = requests.post(
            url,
            data={"chat_id": TELEGRAM_CHAT_ID, "caption": caption[:1024], "supports_streaming": True},
            files={"video": vf},
            timeout=120,
        )
    resp.raise_for_status()
    print("Sent video to Telegram successfully!")


def main() -> None:
    chapters = load_json(CHAPTERS_FILE)
    history = load_json(HISTORY_FILE)

    next_ch_num = (int(history.get("last_chapter", 0)) % len(chapters)) + 1
    chapter_info = next(c for c in chapters if c["chapter"] == next_ch_num)
    covered = history.get("covered_topics", {}).get(str(next_ch_num), [])

    print(f"Selected Chapter {next_ch_num}: {chapter_info['name']}")
    content = get_daily_content(chapter_info, covered)
    print(f"Topic: {content['topic']}")

    images = fetch_scene_images(
        content["scenes"],
        content.get("pexels_query", "ayurveda herbs"),
        content["topic"],
    )

    audio_path = WORK_DIR / "voiceover.mp3"
    srt_path = WORK_DIR / "captions.srt"
    if srt_path.exists():
        srt_path.unlink()
    asyncio.run(synthesize_voice_and_subtitles(content["script"], audio_path, srt_path))

    out_video = WORK_DIR / f"charaka_ch{next_ch_num}.mp4"
    render_video(images, audio_path, srt_path, content["script"], out_video)

    caption = (
        f"🌿 {content['topic']}\n"
        f"📖 Charaka Samhita • Sutrasthana Ch. {next_ch_num} ({chapter_info['name']})\n\n"
        f"{content['telegram_caption']}"
    )
    send_to_telegram(out_video, caption)

    history["last_chapter"] = next_ch_num
    history.setdefault("covered_topics", {}).setdefault(str(next_ch_num), []).append(content["topic"])
    save_json(HISTORY_FILE, history)
    print("Updated history.json.")


if __name__ == "__main__":
    main()
