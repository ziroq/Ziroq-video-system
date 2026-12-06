"""Stage 1 pipeline: script -> narration, timing, and browser capture."""
import asyncio
import json
import pathlib
import subprocess
import sys

import edge_tts

ROOT = pathlib.Path(__file__).resolve().parent.parent
PUB = ROOT / "public"
SRC = ROOT / "src"
BUILD = ROOT / "build"
FPS = 30
PAD_SECONDS = 0.35


def run(cmd):
    subprocess.run(cmd, check=True)


def duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


async def speak(text, voice, path):
    await edge_tts.Communicate(text, voice).save(str(path))


def record_capture():
    from playwright.sync_api import sync_playwright

    rec_dir = BUILD / "rec"
    rec_dir.mkdir(parents=True, exist_ok=True)
    page_url = (ROOT / "site" / "store.html").resolve().as_uri()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(
            viewport={"width": 1080, "height": 900},
            record_video_dir=str(rec_dir),
            record_video_size={"width": 1080, "height": 900},
        )
        page = ctx.new_page()
        page.goto(page_url)
        page.wait_for_timeout(1000)
        page.click("#add")
        page.wait_for_timeout(1500)
        page.click("#checkout")
        page.wait_for_timeout(1000)
        page.evaluate("document.getElementById('fee').classList.add('flag')")
        page.wait_for_timeout(4000)
        video = page.video
        ctx.close()
        browser.close()
        webm = video.path()

    run(["ffmpeg", "-y", "-i", str(webm), "-an", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-r", str(FPS), str(PUB / "capture.mp4")])


def build(script_path):
    script = json.loads(pathlib.Path(script_path).read_text(encoding="utf-8"))
    voice = script.get("voice", "en-US-AndrewNeural")
    PUB.mkdir(exist_ok=True)
    SRC.mkdir(exist_ok=True)
    seg_dir = BUILD / "segs"
    seg_dir.mkdir(parents=True, exist_ok=True)

    segments, wavs, cursor = [], [], 0
    for i, seg in enumerate(script["segments"]):
        raw = seg_dir / f"{i}.mp3"
        padded = seg_dir / f"{i}.wav"
        asyncio.run(speak(seg["voice"], voice, raw))
        run(["ffmpeg", "-y", "-i", str(raw),
             "-af", f"apad=pad_dur={PAD_SECONDS}",
             "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(padded)])
        frames = round(duration(padded) * FPS)
        segments.append({
            "start": cursor,
            "frames": frames,
            "visual": seg.get("visual", "card"),
            "text": seg.get("text", ""),
            "label": seg.get("label", ""),
            "expression": seg.get("expression", "neutral"),
            "pose": seg.get("pose", "point"),
        })
        wavs.append(padded)
        cursor += frames

    listing = seg_dir / "list.txt"
    listing.write_text("".join(f"file '{w.resolve()}'\n" for w in wavs),
                       encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-c", "copy", str(PUB / "voiceover.wav")])

    if any(s["visual"] == "capture" for s in segments):
        record_capture()

    timing = {"fps": FPS, "totalFrames": cursor, "segments": segments}
    (SRC / "timing.ts").write_text(
        "export const timing = " + json.dumps(timing, indent=2) + ";\n",
        encoding="utf-8")
    print(f"Built {cursor / FPS:.1f} seconds of video")


if __name__ == "__main__":
    build(sys.argv[1])
