import json
import pathlib
import re
import subprocess
import sys
from statistics import median

import numpy as np
from PIL import Image

IN = pathlib.Path("inputs")
OUT = pathlib.Path("out/analysis")
FR = OUT / "frames"
VID = IN / "video.mp4"
THUMB = IN / "thumbnail.png"
TITLE = IN / "title.txt"
SR = 16000
WIN = 0.05
FPS_SAMPLE = 2
NUM_RE = re.compile(r"\$?\d[\d,]*(?:\.\d+)?\s?(?:M|K|B|million|billion|thousand)?", re.I)
END_RE = re.compile(r"subscribe|follow|link below|next video|check out", re.I)

OUT.mkdir(parents=True, exist_ok=True)
FR.mkdir(parents=True, exist_ok=True)
if not VID.exists():
    sys.exit("NO VIDEO: inputs/video.mp4 is missing")


def sh(cmd, binary=False):
    return subprocess.run(cmd, capture_output=True, text=not binary)


def parse_number(raw):
    t = raw.lower().replace("$", "").replace(",", "").strip()
    mult = 1.0
    for word, m in (("billion", 1e9), ("million", 1e6), ("thousand", 1e3),
                    ("b", 1e9), ("m", 1e6), ("k", 1e3)):
        if t.endswith(word):
            mult = m
            t = t[: -len(word)].strip()
            break
    try:
        return float(t) * mult
    except ValueError:
        return None


def numbers_in(text):
    out = []
    for m in NUM_RE.finditer(text or ""):
        raw = m.group(0).strip().rstrip(",.")
        value = parse_number(raw)
        if value is None:
            continue
        has_unit = bool(re.search(r"(?i)\$|million|billion|thousand|[mkb]$", raw))
        digits = sum(c.isdigit() for c in raw)
        if has_unit or digits >= 3 or "." in raw:
            out.append({"raw": raw, "value": value})
    return out


def probe():
    j = json.loads(sh(["ffprobe", "-v", "error", "-show_entries",
                       "format=duration:stream=width,height,r_frame_rate",
                       "-select_streams", "v:0", "-of", "json", str(VID)]).stdout)
    s = j["streams"][0]
    n, d = s["r_frame_rate"].split("/")
    return {"duration": float(j["format"]["duration"]), "width": int(s["width"]),
            "height": int(s["height"]), "fps": round(float(n) / float(d or 1), 3)}


def detect_cuts(thresh=0.25):
    r = sh(["ffmpeg", "-hide_banner", "-i", str(VID), "-filter:v",
            f"select='gt(scene,{thresh})',showinfo", "-an", "-f", "null", "-"])
    return sorted({round(float(t), 3) for t in re.findall(r"pts_time:([\d.]+)", r.stderr)})


def build_shots(cuts, duration):
    bounds = [0.0] + [c for c in cuts if 0.0 < c < duration] + [duration]
    shots = []
    for a, b in zip(bounds[:-1], bounds[1:]):
        if shots and b - a < 0.2:
            shots[-1]["end"] = round(b, 3)
            continue
        shots.append({"start": round(a, 3), "end": round(b, 3)})
    for s in shots:
        s["duration"] = round(s["end"] - s["start"], 3)
    return shots


def extract_frames():
    for f in FR.glob("*.jpg"):
        f.unlink()
    sh(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(VID),
        "-vf", f"fps={FPS_SAMPLE},scale=540:-2", "-q:v", "3", str(FR / "%06d.jpg")])


def scan_frames():
    rows, last = [], None
    for i, f in enumerate(sorted(FR.glob("*.jpg"))):
        t = round(i / FPS_SAMPLE, 2)
        im = Image.open(f).convert("L")
        small = np.asarray(im.resize((48, 27)), dtype=np.float32)
        motion = 0.0 if last is None else float(np.mean(np.abs(small - last)))
        rows.append({"t": t, "file": str(f),
                     "brightness": round(float(np.asarray(im, dtype=np.float32).mean()), 1),
                     "motion": round(motion, 2),
                     "changed": last is None or motion > 6.0})
        last = small
    return rows


def annotate_shots(shots, rows):
    for s in shots:
        inside = [r for r in rows if s["start"] <= r["t"] < s["end"]]
        s["brightness"] = round(float(np.mean([r["brightness"] for r in inside])), 1) if inside else None
        motion = [r["motion"] for r in inside[1:]]
        s["motion"] = round(float(np.mean(motion)), 2) if motion else 0.0
        s["evidence"] = "observed-frames"


def ocr_words(path):
    r = sh(["tesseract", str(path), "stdout", "--psm", "11", "tsv"])
    words = []
    for ln in r.stdout.splitlines()[1:]:
        cols = ln.split("\t")
        if len(cols) < 12:
            continue
        try:
            conf = float(cols[10])
        except ValueError:
            continue
        text = cols[11].strip()
        if conf < 60 or len(text) < 2:
            continue
        ok = sum(ch.isalnum() or ch in "$.,%" for ch in text) / len(text)
        if ok < 0.8:
            continue
        words.append({"text": text, "conf": round(conf, 1),
                      "box": [int(cols[6]), int(cols[7]), int(cols[8]), int(cols[9])]})
    return words


def similar(a, b):
    sa, sb = set(a.lower().split()), set(b.lower().split())
    if not sa or not sb:
        return False
    return len(sa & sb) / len(sa | sb) >= 0.6


def build_text_events(rows):
    events = []
    for r in rows:
        if not r["changed"]:
            continue
        words = ocr_words(r["file"])
        if not words:
            continue
        text = " ".join(w["text"] for w in words)
        conf = float(np.mean([w["conf"] for w in words])) / 100
        if events and similar(events[-1]["text"], text) and r["t"] - events[-1]["end"] <= 1.5:
            events[-1]["end"] = round(r["t"] + 0.5, 2)
            events[-1]["conf"] = round(max(events[-1]["conf"], conf), 2)
        else:
            events.append({"start": r["t"], "end": round(r["t"] + 0.5, 2),
                           "text": text, "conf": round(conf, 2)})
    kept = []
    for e in events:
        e["numbers"] = numbers_in(e["text"])
        words = [w for w in e["text"].split() if sum(c.isalpha() for c in w) >= 3]
        e["status"] = "kept" if ((words or e["numbers"]) and e["conf"] >= 0.7) else "noise_filtered"
        e["evidence"] = "observed-ocr"
        if e["status"] == "kept":
            kept.append(e)
    return kept, len(events) - len(kept)


def audio_db():
    raw = sh(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(VID),
              "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], binary=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    n = int(WIN * SR)
    m = len(x) // n
    if m == 0:
        return np.array([])
    blocks = x[: m * n].reshape(m, n)
    rms = np.sqrt(np.mean(blocks ** 2, axis=1) + 1e-12)
    return 20 * np.log10(rms)


def audio_events(db):
    if len(db) == 0:
        return {"sound": [], "silences": [], "sustained": []}
    t = lambda i: round(i * WIN, 2)
    sound, i = [], 2
    while i < len(db):
        if db[i] - db[i - 2] > 12 and db[i] > -30:
            peak, j = db[i], i
            while j < min(len(db), i + 40) and db[j] > peak - 10:
                j += 1
            dur = (j - i) * WIN
            sound.append({"t": t(i), "duration": round(dur, 2), "peak_db": round(float(peak), 1),
                          "class": "impact_candidate" if dur < 0.6 else "sustained_hit_candidate",
                          "evidence": "observed-audio-onset", "label": "inferred"})
            i = j
        else:
            i += 1
    silences, start = [], None
    for k, v in enumerate(db):
        if v < -45 and start is None:
            start = k
        elif v >= -45 and start is not None:
            if (k - start) * WIN >= 0.4:
                silences.append({"start": t(start), "end": t(k), "evidence": "observed-audio"})
            start = None
    if start is not None and (len(db) - start) * WIN >= 0.4:
        silences.append({"start": t(start), "end": t(len(db)), "evidence": "observed-audio"})
    sustained, k = [], 0
    while k + 80 <= len(db):
        block = db[k:k + 80]
        if block.mean() > -35 and block.std() < 4:
            end = k + 80
            while end < len(db) and db[end] > -35 and abs(db[end] - block.mean()) < 8:
                end += 1
            sustained.append({"start": t(k), "end": t(end), "evidence": "observed-audio",
                              "label": "inferred_music_or_ambience"})
            k = end
        else:
            k += 1
    return {"sound": sound, "silences": silences, "sustained": sustained}


def transcribe():
    from faster_whisper import WhisperModel
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segs, _ = model.transcribe(str(VID), word_timestamps=True, vad_filter=True)
    out = []
    for s in segs:
        words = [{"w": w.word.strip(), "start": round(w.start, 2), "end": round(w.end, 2),
                  "p": round(w.probability, 3)} for w in (s.words or [])]
        out.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
                    "numbers": numbers_in(s.text), "words": words, "evidence": "observed-speech"})
    return out


def pacing(shots):
    d = [s["duration"] for s in shots]
    if not d:
        return {}
    ds = sorted(d)
    return {"shot_count": len(d), "median_shot_s": round(median(d), 2),
            "p90_shot_s": round(ds[int(0.9 * (len(ds) - 1))], 2),
            "longest_shot_s": round(max(d), 2),
            "share_under_2s": round(sum(x < 2 for x in d) / len(d), 3),
            "share_over_5s": round(sum(x > 5 for x in d) / len(d), 3)}


def thumbnail_report():
    if not THUMB.exists():
        return {"status": "missing", "note": "inputs/thumbnail.png not found", "numbers": []}
    im = Image.open(THUMB).convert("RGB")
    w, h = im.size
    gray = np.asarray(im.convert("L"), dtype=np.float32)
    third = w // 3
    regions = {"left": gray[:, :third], "center": gray[:, third:2 * third], "right": gray[:, 2 * third:]}
    colors = im.quantize(colors=5).convert("RGB").getcolors(maxcolors=10000) or []
    top = sorted(colors, reverse=True)[:5]
    words = ocr_words(THUMB)
    text = [{"text": x["text"], "x_rel": round(x["box"][0] / w, 3), "y_rel": round(x["box"][1] / h, 3),
             "height_rel": round(x["box"][3] / h, 3), "conf": x["conf"]} for x in words]
    return {"status": "ok", "size": [w, h],
            "brightness_by_third": {k: round(float(v.mean()), 1) for k, v in regions.items()},
            "dominant_colors": [{"count": c, "rgb": list(rgb)} for c, rgb in top],
            "text": text,
            "numbers": numbers_in(" ".join(x["text"] for x in words)),
            "face_detection": "not run: needs a face model, added in a later pass",
            "evidence": "observed-image"}


def label_jobs(text_events, speech):
    nums = []
    for e in text_events:
        for n in e["numbers"]:
            nums.append({"t": e["start"], "source": "onscreen", "raw": n["raw"], "value": n["value"]})
    for s in speech:
        for n in s["numbers"]:
            nums.append({"t": s["start"], "source": "speech", "raw": n["raw"], "value": n["value"]})
    nums.sort(key=lambda x: x["t"])
    end_hits = [e["start"] for e in text_events if END_RE.search(e["text"])]
    end_hits += [s["start"] for s in speech if END_RE.search(s["text"])]
    end_start = min(end_hits) if end_hits else None
    body = [n for n in nums if end_start is None or n["t"] < end_start]
    records, top = [], None
    for n in body:
        if top is None or n["value"] > top:
            records.append(n)
            top = n["value"]
    counts = {}
    for n in body:
        counts.setdefault(n["value"], []).append(n["t"])
    callbacks = [{"value": v, "times": ts} for v, ts in counts.items() if len(ts) >= 2]
    hook = next((n for n in body if n["t"] <= 5.0), None)
    payoff = records[-1] if records else None
    return {"numbers_timeline": nums, "end_card_start": end_start,
            "stake_records": records, "rehook_candidates": records[1:],
            "callbacks": callbacks, "hook_number": hook, "payoff_number": payoff,
            "label": "inferred from rules; verify each one by watching"}


def title_report(speech, text_events, thumb):
    title = TITLE.read_text(encoding="utf-8").strip() if TITLE.exists() else ""
    tn = numbers_in(title)
    thumb_vals = {n["value"] for n in thumb.get("numbers", [])}
    spoken = {n["value"] for s in speech for n in s["numbers"]}
    shown = {n["value"] for e in text_events for n in e["numbers"]}
    checks = [{"title_number": n["raw"], "value": n["value"], "in_thumbnail": n["value"] in thumb_vals,
               "spoken": n["value"] in spoken, "on_screen": n["value"] in shown} for n in tn]
    return {"title": title, "title_numbers": tn, "checks": checks,
            "status": "ok" if title else "missing inputs/title.txt"}


def main():
    meta = probe()
    print("VIDEO", round(meta["duration"], 1), "s", meta["width"], "x", meta["height"], "fps", meta["fps"])

    cuts = detect_cuts()
    shots = build_shots(cuts, meta["duration"])
    print("CUTS", len(cuts), "SHOTS", len(shots))

    extract_frames()
    rows = scan_frames()
    print("FRAMES", len(rows), "OCR_FRAMES", sum(r["changed"] for r in rows))
    annotate_shots(shots, rows)

    text_events, filtered = build_text_events(rows)
    print("TEXT_EVENTS kept", len(text_events), "filtered", filtered)

    db = audio_db()
    audio = audio_events(db)
    print("SOUND", len(audio["sound"]), "SILENCES", len(audio["silences"]), "SUSTAINED", len(audio["sustained"]))

    speech = transcribe()
    print("SPEECH_LINES", len(speech))

    thumb = thumbnail_report()
    jobs = label_jobs(text_events, speech)
    title = title_report(speech, text_events, thumb)

    report_a = {"title": title, "thumbnail": thumb}
    report_b = {
        "shots": shots,
        "pacing": pacing(shots),
        "text_events": text_events,
        "text_events_filtered": filtered,
        "speech": speech,
        "sound_events": audio["sound"],
        "silences": audio["silences"],
        "sustained_audio": audio["sustained"],
        "stakes_and_jobs": jobs,
    }
    source = {"duration": meta["duration"], "width": meta["width"], "height": meta["height"],
              "fps": meta["fps"], "evidence_legend": {
                  "observed": "measured directly from the video, image, audio, or speech",
                  "inferred": "rule-based label, verify by watching",
                  "hypothesis": "reserved for the translation stage"}}

    (OUT / "report_A_thumbnail.json").write_text(json.dumps(report_a, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "report_B_video.json").write_text(json.dumps(report_b, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "skeleton.json").write_text(json.dumps({"source": source, **report_a, "report_B_video": report_b},
                                                  indent=2, ensure_ascii=False), encoding="utf-8")

    pacing_info = report_b["pacing"]
    lines = [
        "# Analysis summary",
        f"- Duration: {meta['duration']:.1f} s",
        f"- Shots: {len(shots)}, median {pacing_info.get('median_shot_s')} s, longest {pacing_info.get('longest_shot_s')} s",
        f"- Hook number (first 5 s): {jobs['hook_number']}",
        f"- Stake records (rising values): {[r['value'] for r in jobs['stake_records']]}",
        f"- Callbacks (repeated values): {[c['value'] for c in jobs['callbacks']]}",
        f"- Payoff number: {jobs['payoff_number']}",
        f"- End card starts at: {jobs['end_card_start']} s",
        f"- Sound events: {len(audio['sound'])}, silences: {len(audio['silences'])}",
        f"- Title numbers checked: {title.get('checks')}",
        "",
        "Every item is labeled observed or inferred in the JSON files.",
    ]
    (OUT / "summary.md").write_text("\n".join(lines), encoding="utf-8")

    print("HOOK", jobs["hook_number"])
    print("STAKES", [r["value"] for r in jobs["stake_records"]])
    print("PAYOFF", jobs["payoff_number"])
    print("END_CARD_START", jobs["end_card_start"])
    print("TITLE_CHECKS", title.get("checks"))
    print("WROTE out/analysis/skeleton.json, report_A_thumbnail.json, report_B_video.json, summary.md")


if __name__ == "__main__":
    main()
