import json
import pathlib
import re
import subprocess
import sys

VID = pathlib.Path("inputs/video.mp4")
OUT = pathlib.Path("out/analysis")
FRAMES = OUT / "frames"
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)

if not VID.exists():
    sys.exit("NO VIDEO: inputs/video.mp4 is missing")


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


meta = json.loads(run(["ffprobe", "-v", "error", "-show_entries",
                       "format=duration:stream=width,height", "-of", "json", str(VID)]).stdout)
duration = float(meta["format"]["duration"])
width = meta["streams"][0]["width"]
height = meta["streams"][0]["height"]
print("VIDEO seconds", round(duration, 1), "size", width, height)

# 1. Cuts: every shot change
sc = run(["ffmpeg", "-hide_banner", "-i", str(VID), "-filter:v",
          "select='gt(scene,0.3)',showinfo", "-an", "-f", "null", "-"])
cuts = [float(t) for t in re.findall(r"pts_time:([\d.]+)", sc.stderr)]

# 2. Silences longer than 1.5 seconds
sil = run(["ffmpeg", "-hide_banner", "-i", str(VID), "-af", "silencedetect=noise=-30dB:d=1.5",
           "-vn", "-f", "null", "-"])
starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", sil.stderr)]
ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", sil.stderr)]
silences = list(zip(starts, ends))

# 3. On-screen text: one frame every 2 seconds, read with OCR
run(["ffmpeg", "-y", "-hide_banner", "-i", str(VID), "-vf", "fps=0.5,scale=960:-2",
     str(FRAMES / "%05d.png")])
ocr = []
for i, f in enumerate(sorted(FRAMES.glob("*.png"))):
    text = " ".join(run(["tesseract", str(f), "stdout", "--psm", "11"]).stdout.split())
    if text:
        ocr.append({"t": i * 2.0, "text": text, "numbers": re.findall(r"\$?\d[\d,\.]*", text)})

# 4. Speech: spoken words with timestamps
from faster_whisper import WhisperModel
model = WhisperModel("tiny", device="cpu", compute_type="int8")
segments, _ = model.transcribe(str(VID), word_timestamps=True, vad_filter=True)
speech = []
for s in segments:
    speech.append({"t": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
                   "numbers": re.findall(r"\$?\d[\d,\.]*", s.text)})

# 5. One timeline of everything that happens, in order
events = [{"t": c, "type": "cut"} for c in cuts]
events += [{"type": "speech", **s} for s in speech]
events += [{"type": "onscreen", **o} for o in ocr]
events += [{"t": a, "type": "silence", "end": b} for a, b in silences]
events.sort(key=lambda e: e.get("t", 0))

skeleton = {
    "duration": round(duration, 2),
    "cut_count": len(cuts),
    "cuts_per_minute": round(len(cuts) / duration * 60, 2) if duration else 0,
    "silences_over_1_5s": len(silences),
    "numbers_in_order": [n for e in events for n in e.get("numbers", [])],
    "events": events,
}
(OUT / "skeleton.json").write_text(json.dumps(skeleton, indent=2, ensure_ascii=False), encoding="utf-8")
print("CUTS", len(cuts), "CUTS_PER_MIN", skeleton["cuts_per_minute"])
print("SILENCES", len(silences), "SPEECH_LINES", len(speech), "ONSCREEN_FRAMES", len(ocr))
print("NUMBERS", skeleton["numbers_in_order"][:40])
