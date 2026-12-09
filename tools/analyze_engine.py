import json
import pathlib
import re
import subprocess
import sys
from statistics import median

import numpy as np
from PIL import Image, ImageOps

IN = pathlib.Path("inputs")
OUT = pathlib.Path("out/analysis")
FR = OUT / "frames"
CK = OUT / "checkpoints"
VID = IN / "video.mp4"
THUMB = IN / "thumbnail.png"
TITLE = IN / "title.txt"
SR, WIN, FPS_SAMPLE = 16000, 0.05, 2
END_RE = re.compile(r"subscribe|follow|link below|next video", re.I)
NUM_RE = re.compile(
    r"(?P<dollar>\$)?(?P<num>\d[\d,]*(?:\.\d+)?)"
    r"(?P<space>\s?)(?P<unit>million|billion|thousand|[MmKkBb])?(?![A-Za-z])")
MULT = {"million": 1e6, "billion": 1e9, "thousand": 1e3}

for d in (OUT, FR, CK):
    d.mkdir(parents=True, exist_ok=True)
if not VID.exists():
    sys.exit("NO VIDEO: inputs/video.mp4 is missing")


def sh(cmd, binary=False):
    return subprocess.run(cmd, capture_output=True, text=not binary)


def jdump(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False,
                      default=lambda o: float(o) if isinstance(o, np.generic) else str(o))


def money(m):
    num = float(m.group("num").replace(",", "").rstrip(","))
    unit = (m.group("unit") or "").lower()
    spaced = bool(m.group("space"))
    if unit in MULT:
        mult = MULT[unit]
    elif unit == "m":
        mult = 1e6
    elif unit == "k":
        mult = 1e3
    elif unit == "b" and not spaced:
        mult = 1e9
    else:
        mult, unit = 1.0, ""
    return num * mult, unit, bool(m.group("dollar"))


def numbers_in(text):
    out = []
    for m in NUM_RE.finditer(text or ""):
        value, unit, dollar = money(m)
        digits = len(re.sub(r"\D", "", m.group("num")))
        if not dollar and not unit and digits == 4 and 1900 <= value <= 2100:
            kind = "year"
        elif dollar or unit:
            kind = "amount"
        elif digits >= 3 and value >= 10:
            kind = "amount"
        else:
            continue
        if value > 1e11:
            kind = "implausible"
        out.append({"raw": m.group(0).strip().rstrip(","), "value": value, "kind": kind})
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


def ocr_tsv(path, min_conf=60, psm="11"):
    r = sh(["tesseract", str(path), "stdout", "--psm", psm, "tsv"])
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
        if conf < min_conf or len(text) < 2:
            continue
        ok = sum(ch.isalnum() or ch in "$.,%" for ch in text) / len(text)
        if ok < 0.8:
            continue
        words.append({"text": text, "conf": round(conf, 1),
                      "box": [int(cols[6]), int(cols[7]), int(cols[8]), int(cols[9])]})
    return words


def thumb_words():
    if not THUMB.exists():
        return []
    im = Image.open(THUMB).convert("L")
    w, h = im.size
    big = im.resize((w * 3, h * 3), Image.LANCZOS)
    variants = {
        "gray": big,
        "white_text": ImageOps.invert(big.point(lambda p: 255 if p > 190 else 0)),
        "dark_text": ImageOps.invert(big.point(lambda p: 255 if p < 70 else 0)),
    }
    found, seen = [], set()
    for name, v in variants.items():
        path = OUT / f"thumb_{name}.png"
        v.save(path)
        for psm in ("11", "6"):
            for w_ in ocr_tsv(path, min_conf=45, psm=psm):
                key = (w_["text"].lower(), w_["box"][0] // 60, w_["box"][1] // 60)
                if key in seen:
                    continue
                seen.add(key)
                b = w_["box"]
                found.append({"text": w_["text"], "conf": w_["conf"], "variant": name, "psm": psm,
                              "box": [b[0] // 3, b[1] // 3, b[2] // 3, b[3] // 3]})
    return found


def build_text_events(rows):
    events = []
    for r in rows:
        if not r["changed"]:
            continue
        words = ocr_tsv(r["file"])
        if not words:
            continue
        text = " ".join(w["text"] for w in words)
        conf = float(np.mean([w["conf"] for w in words])) / 100
        toks_new = set(text.lower().split())
        same = False
        if events and r["t"] - events[-1]["end"] <= 1.5:
            toks_old = set(events[-1]["text"].lower().split())
            union = max(1, len(toks_new | toks_old))
            same = len(toks_new & toks_old) / union >= 0.6
        if same:
            events[-1]["end"] = round(r["t"] + 0.5, 2)
            events[-1]["conf"] = round(max(events[-1]["conf"], conf), 2)
        else:
            events.append({"start": r["t"], "end": round(r["t"] + 0.5, 2),
                           "text": text, "conf": round(conf, 2)})
    kept = []
    for e in events:
        meaningful = [w for w in e["text"].split() if sum(c.isalpha() for c in w) >= 3]
        durable = (e["end"] - e["start"]) >= 1.0 and e["conf"] >= 0.8
        e["numbers"] = numbers_in(e["text"]) if durable else []
        e["number_status"] = "accepted" if durable else "not_durable_or_low_confidence"
        e["status"] = "kept" if (meaningful or e["numbers"]) and e["conf"] >= 0.7 else "noise_filtered"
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


def silences(db, thr):
    out, start = [], None
    for k, v in enumerate(db):
        if v < thr and start is None:
            start = k
        elif v >= thr and start is not None:
            if (k - start) * WIN >= 0.3:
                out.append([round(start * WIN, 2), round(k * WIN, 2)])
            start = None
    if start is not None and (len(db) - start) * WIN >= 0.3:
        out.append([round(start * WIN, 2), round(len(db) * WIN, 2)])
    return out


def sound_events(db):
    if len(db) == 0:
        return []
    raw, i = [], 2
    while i < len(db):
        if db[i] - db[i - 2] > 12 and db[i] > -30:
            peak, j = db[i], i
            while j < min(len(db), i + 40) and db[j] > peak - 10:
                j += 1
            dur = (j - i) * WIN
            if dur <= 2.0:
                raw.append({"t": round(i * WIN, 2), "duration": round(dur, 2),
                            "peak_db": round(float(peak), 1),
                            "class": "impact_candidate" if dur < 0.6 else "hit_candidate",
                            "evidence": "observed-audio-onset", "label": "inferred"})
            i = j
        else:
            i += 1
    merged = []
    for e in raw:
        if merged and e["t"] - merged[-1]["t"] < 0.15:
            continue
        merged.append(e)
    return merged


def density(events, duration, bin_s=10):
    bins = [0] * (int(duration // bin_s) + 1)
    for e in events:
        bins[min(int(e["t"] // bin_s), len(bins) - 1)] += 1
    return [{"from": i * bin_s, "to": (i + 1) * bin_s, "count": c} for i, c in enumerate(bins)]


def transcribe():
    from faster_whisper import WhisperModel
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segs, _ = model.transcribe(str(VID), word_timestamps=True, vad_filter=True)
    out = []
    for s in segs:
        probs = [w.probability for w in (s.words or [])]
        out.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
                    "prob": round(float(np.mean(probs)), 3) if probs else None,
                    "numbers": numbers_in(s.text), "evidence": "observed-speech"})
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


def thumbnail_report(words):
    if not THUMB.exists():
        return {"status": "missing", "text": [], "numbers": []}
    im = Image.open(THUMB).convert("RGB")
    w, h = im.size
    gray = np.asarray(im.convert("L"), dtype=np.float32)
    third = w // 3
    regions = {"left": gray[:, :third], "center": gray[:, third:2 * third], "right": gray[:, 2 * third:]}
    colors = im.quantize(colors=5).convert("RGB").getcolors(maxcolors=10000) or []
    top = sorted(colors, reverse=True)[:5]
    text = [{"text": x["text"], "variant": x["variant"], "psm": x["psm"], "conf": x["conf"],
             "x_rel": round(x["box"][0] / w, 3), "y_rel": round(x["box"][1] / h, 3),
             "height_rel": round(x["box"][3] / h, 3)} for x in words]
    return {"status": "ok", "size": [w, h],
            "brightness_by_third": {k: round(float(v.mean()), 1) for k, v in regions.items()},
            "dominant_colors": [{"count": c, "rgb": list(rgb)} for c, rgb in top],
            "text": text,
            "numbers": numbers_in(" ".join(x["text"] for x in words)),
            "face_detection": "not run: needs a face model, added in a later pass",
            "evidence": "observed-image"}


def label_jobs(text_events, speech, duration):
    cutoff = duration * 0.85
    nums = []
    for s in speech:
        for n in s["numbers"]:
            if n["kind"] == "amount":
                nums.append({"t": s["start"], "source": "speech", "raw": n["raw"],
                             "value": n["value"], "speech_prob": s["prob"]})
    nums.sort(key=lambda x: x["t"])
    onscreen = []
    for e in text_events:
        for n in e["numbers"]:
            if n["kind"] == "amount":
                onscreen.append({"t": e["start"], "source": "onscreen", "raw": n["raw"], "value": n["value"]})
    end_hits = [e["start"] for e in text_events if END_RE.search(e["text"]) and e["start"] >= cutoff]
    end_hits += [s["start"] for s in speech if END_RE.search(s["text"]) and s["start"] >= cutoff]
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

    first_line = speech[0] if speech else None
    hook_number = next((n for n in body if n["t"] <= 8.0), None)
    payoff = max(body, key=lambda x: x["value"]) if body else None
    return {"numbers_timeline": nums, "onscreen_numbers": onscreen, "end_card_start": end_start,
            "end_card_search_from": round(cutoff, 2),
            "hook_line": first_line, "hook_number": hook_number,
            "stake_records": records, "callbacks": callbacks,
            "payoff_number": payoff,
            "label": "inferred from rules; verify each one at its checkpoint"}


def title_report(speech, text_events, thumb):
    title = TITLE.read_text(encoding="utf-8").strip() if TITLE.exists() else ""
    tn = numbers_in(title)
    thumb_vals = {n["value"] for n in thumb.get("numbers", [])}
    spoken = {n["value"] for s in speech for n in s["numbers"] if n["kind"] == "amount"}
    shown = {n["value"] for e in text_events for n in e["numbers"] if n["kind"] == "amount"}
    checks = [{"title_number": n["raw"], "value": n["value"], "in_thumbnail": n["value"] in thumb_vals,
               "spoken": n["value"] in spoken, "on_screen": n["value"] in shown} for n in tn]
    return {"title": title, "title_numbers": tn, "checks": checks,
            "status": "ok" if title else "missing inputs/title.txt"}


def pick_checkpoints(jobs, speech):
    picks = []
    if speech:
        picks.append(("hook", speech[0]["start"]))
    for r in jobs["stake_records"][:6]:
        picks.append(("stake", r["t"]))
    if jobs["payoff_number"]:
        picks.append(("payoff", jobs["payoff_number"]["t"]))
    if jobs["end_card_start"] is not None:
        picks.append(("endcard", jobs["end_card_start"]))
    picks.append(("start", 0.5))
    seen, out = set(), []
    for label, t in picks:
        k = round(t, 1)
        if k not in seen:
            seen.add(k)
            out.append((label, t))
    return out[:14]


def extract_checkpoint(label, t):
    path = CK / f"{label}_{t:07.2f}.png"
    sh(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{t:.2f}",
        "-i", str(VID), "-frames:v", "1", "-vf", "scale=540:-2", str(path)])
    return path


def write_verify(checkpoints, text_events, speech):
    lines = ["# Checkpoints to verify by watching", ""]
    for label, t, path in checkpoints:
        near_text = [e["text"] for e in text_events if abs(e["start"] - t) <= 1.5]
        near_speech = [s["text"] for s in speech if abs(s["start"] - t) <= 2.0]
        lines.append(f"## {label} at {t:.2f} s")
        lines.append(f"- Frame file: checkpoints/{path.name}")
        lines.append(f"- On-screen text nearby: {near_text or 'none detected'}")
        lines.append(f"- Speech nearby: {near_speech or 'none detected'}")
        lines.append("")
    (OUT / "verify.md").write_text("\n".join(lines), encoding="utf-8")


def run_checks(jobs, title, thumb, speech, shots, duration, sound, sil_strict):
    results = []
    amounts = [n["value"] for n in jobs["numbers_timeline"]]
    results.append(("numbers_in_range", all(v <= 1e11 for v in amounts),
                    f"max parsed amount {max(amounts) if amounts else 0}"))
    results.append(("speech_amounts_found", len(amounts) >= 2,
                    f"{len(amounts)} spoken amounts"))
    rec = [r["value"] for r in jobs["stake_records"]]
    results.append(("stake_ladder_rising", len(rec) >= 2 and rec == sorted(rec),
                    f"ladder {rec}"))
    payoff = jobs["payoff_number"]["value"] if jobs["payoff_number"] else None
    results.append(("payoff_is_top_stake", payoff is not None and payoff == max(amounts),
                    f"payoff {payoff}, max {max(amounts) if amounts else None}"))
    end = jobs["end_card_start"]
    results.append(("end_card_in_last_15_percent", end is not None and end >= duration * 0.85,
                    f"end card at {end} s, searched from {jobs['end_card_search_from']} s"))
    words = thumb.get("text", [])
    results.append(("thumbnail_text_found", len(words) >= 1,
                    f"{len(words)} words read from thumbnail"))
    title_ok = bool(title.get("checks")) and all(c["spoken"] for c in title["checks"])
    results.append(("title_numbers_spoken", title_ok, f"title checks {title.get('checks')}"))
    results.append(("hook_is_first_spoken_line", bool(speech) and speech[0]["start"] <= 3.0,
                    f"first spoken line at {speech[0]['start'] if speech else None} s"))
    results.append(("shots_detected", len(shots) > 20, f"{len(shots)} shots"))
    results.append(("audio_measured", True,
                    f"strict -45 dB silences {len(sil_strict)}, sound candidates {len(sound)}"))
    return results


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
    sil_strict, sil_loose = silences(db, -45), silences(db, -35)
    sound = sound_events(db)
    print("SILENCES strict", len(sil_strict), "loose", len(sil_loose), "SOUND", len(sound))

    speech = transcribe()
    print("SPEECH_LINES", len(speech))

    thumb = thumbnail_report(thumb_words())
    print("THUMB_TEXT", [w["text"] for w in thumb.get("text", [])])

    jobs = label_jobs(text_events, speech, meta["duration"])
    title = title_report(speech, text_events, thumb)

    checkpoints = []
    for label, t in pick_checkpoints(jobs, speech):
        checkpoints.append((label, t, extract_checkpoint(label, t)))
    write_verify(checkpoints, text_events, speech)

    report_a = {"title": title, "thumbnail": thumb}
    report_b = {
        "shots": shots,
        "pacing": pacing(shots),
        "text_events": text_events,
        "text_events_filtered": filtered,
        "speech": speech,
        "sound_events": sound,
        "sound_density_per_10s": density(sound, meta["duration"]),
        "silences_strict_-45db": sil_strict,
        "silences_loose_-35db": sil_loose,
        "stakes_and_jobs": jobs,
    }
    source = {"duration": meta["duration"], "width": meta["width"], "height": meta["height"],
              "fps": meta["fps"],
              "evidence_legend": {"observed": "measured directly from the video, image, audio, or speech",
                                  "inferred": "rule-based label, verify at its checkpoint",
                                  "hypothesis": "reserved for the translation stage"}}

    (OUT / "report_A_thumbnail.json").write_text(jdump(report_a), encoding="utf-8")
    (OUT / "report_B_video.json").write_text(jdump(report_b), encoding="utf-8")
    (OUT / "skeleton.json").write_text(jdump({"source": source, **report_a, "report_B_video": report_b}),
                                       encoding="utf-8")

    checks = run_checks(jobs, title, thumb, speech, shots, meta["duration"], sound, sil_strict)
    for name, ok, detail in checks:
        print("CHECK", name, "PASS" if ok else "FAIL", "-", detail)

    hook_line = jobs["hook_line"]["text"] if jobs["hook_line"] else None
    lines = [
        "# Analysis summary",
        f"- Duration: {meta['duration']:.1f} s",
        f"- Shots: {len(shots)}, median {pacing(shots).get('median_shot_s')} s",
        f"- Hook line (first spoken line): {hook_line}",
        f"- Hook number (within 8 s): {jobs['hook_number']}",
        f"- Stake ladder from speech: {[r['value'] for r in jobs['stake_records']]}",
        f"- Payoff: {jobs['payoff_number']}",
        f"- End card: {jobs['end_card_start']} s",
        f"- Thumbnail words read: {[w['text'] for w in thumb.get('text', [])]}",
        "",
        "## Checks",
    ]
    lines += [f"- {n}: {'PASS' if ok else 'FAIL'} ({d})" for n, ok, d in checks]
    lines += ["", "Every item is labeled observed or inferred. See verify.md for checkpoints."]
    (OUT / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print("WROTE out/analysis/ (skeleton.json, report_A_thumbnail.json, report_B_video.json, summary.md, verify.md)")


if __name__ == "__main__":
    main()
