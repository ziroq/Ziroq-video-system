import array
import json
import math
import pathlib
import subprocess
import wave

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 720, 1280, 30
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
OUT = pathlib.Path("out")
SC = OUT / "scenes"
SC.mkdir(parents=True, exist_ok=True)
CAP = json.loads((OUT / "capture/capture.json").read_text(encoding="utf-8"))["rungs"]

# ---- validation: the build stops on any broken promise ----
totals = [r["total"] for r in CAP]
assert totals == sorted(totals), "rungs must rise in price"
top = CAP[-1]
assert top["total"] >= 100000, "top rung must be at least $100,000"
for r in CAP:
    s = round(r["item_price"] + sum(a for _, a in r["lines"]), 2)
    assert abs(s - r["total"]) < 0.01, f"{r['id']}: lines add to {s}, total is {r['total']}"
print("CHECK totals rise, top is at least $100,000, lines add to totals")

TITLE = f"${CAP[0]['item_price']:,.0f} vs ${top['total']:,.0f} Checkout Experience!"
GAP = top["total"] - CAP[0]["item_price"]
print("TITLE", TITLE)


def font(sz):
    return ImageFont.truetype(FONT, sz)


def center(d, s, y, sz, fill=(255, 255, 255), sw=6):
    f = font(sz)
    w = d.textlength(s, font=f)
    d.text(((W - w) / 2, y), s, font=f, fill=fill, stroke_width=sw, stroke_fill=(0, 0, 0))


def mascot(expr, path):
    img = Image.new("RGBA", (220, 260), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    arrow = [(20, 10), (20, 200), (70, 160), (105, 240), (140, 225), (105, 150), (170, 150)]
    d.polygon(arrow, fill=(255, 122, 0), outline=(0, 0, 0), width=6)
    if expr == "shocked":
        d.ellipse((50, 90, 74, 114), fill=(0, 0, 0))
        d.ellipse((92, 90, 116, 114), fill=(0, 0, 0))
        d.ellipse((76, 130, 94, 148), outline=(0, 0, 0), width=5)
    elif expr == "smug":
        d.line((48, 100, 76, 96), fill=(0, 0, 0), width=6)
        d.line((90, 96, 118, 100), fill=(0, 0, 0), width=6)
        d.arc((70, 118, 110, 146), 0, 180, fill=(0, 0, 0), width=5)
    elif expr == "flat":
        d.line((50, 104, 74, 104), fill=(0, 0, 0), width=6)
        d.line((92, 104, 116, 104), fill=(0, 0, 0), width=6)
        d.line((74, 138, 92, 138), fill=(0, 0, 0), width=5)
    else:
        d.ellipse((52, 94, 70, 112), fill=(0, 0, 0))
        d.ellipse((96, 94, 114, 112), fill=(0, 0, 0))
        d.line((72, 134, 94, 134), fill=(0, 0, 0), width=5)
    img.save(path)
    return path


MASCOT = {e: mascot(e, SC / f"click_{e}.png") for e in ["neutral", "shocked", "smug", "flat"]}


def card_png(text_lines, path):
    img = Image.new("RGB", (W, H), (11, 11, 16))
    d = ImageDraw.Draw(img)
    y = 420
    for txt, sz, col in text_lines:
        center(d, txt, y, sz, fill=col)
        y += int(sz * 1.25)
    img.save(path)
    return path


def sfx_wav(kind, dur, path):
    rate, n = 44100, int(dur * 44100)
    samples = array.array("h")
    for i in range(n):
        t = i / rate
        if kind == "boom":
            v = math.sin(2 * math.pi * (60 - 30 * t) * t) * math.exp(-t * 6)
        elif kind == "thud":
            v = math.sin(2 * math.pi * 80 * t) * math.exp(-t * 20)
        elif kind == "pop":
            v = math.sin(2 * math.pi * 900 * t) * math.exp(-t * 60)
        elif kind == "shutter":
            v = math.sin(2 * math.pi * 1800 * t) * math.exp(-t * 200)
        elif kind == "fail":
            v = math.sin(2 * math.pi * (300 - 200 * t) * t) * math.exp(-t * 4)
        elif kind == "whoosh":
            v = math.sin(2 * math.pi * (200 + 800 * t / dur) * t) * math.sin(math.pi * t / dur)
        else:
            v = math.sin(2 * math.pi * 1000 * t) * math.exp(-t * 15)
        samples.append(int(max(-1, min(1, v * 0.5)) * 32767))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())
    return path


def make_card(name, lines, dur, sfx, mood, caption=None):
    base = card_png(lines, SC / f"{name}_base.png")
    wav = sfx_wav(sfx, dur, SC / f"{name}.wav")
    mp4 = SC / f"{name}.mp4"
    cmd = ["ffmpeg", "-y", "-loop", "1", "-i", str(base), "-i", str(MASCOT[mood]),
           "-i", str(wav), "-filter_complex",
           "[0:v][1:v]overlay=W-w-24:H-h-120[v]" +
           (f";[v]drawtext=fontfile={FONT}:text='{caption}':fontcolor=white:fontsize=40"
            f":box=1:boxcolor=black@0.5:x=(w-text_w)/2:y=h*0.80[v]" if caption else ""),
           "-map", "[v]", "-map", "2:a", "-t", f"{dur:.2f}", "-r", str(FPS),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(mp4)]
    subprocess.run(cmd, check=True, capture_output=True)
    return mp4


def make_capture(name, clip, label, dur, sfx, mood):
    wav = sfx_wav(sfx, dur, SC / f"{name}.wav")
    mp4 = SC / f"{name}.mp4"
    cap_text = f"{label}  (payment step not submitted)"
    cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", clip, "-loop", "1",
           "-i", str(MASCOT[mood]), "-i", str(wav), "-filter_complex",
           f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}[bg];"
           f"[bg][1:v]overlay=W-w-24:H-h-120[ov];"
           f"[ov]drawtext=fontfile={FONT}:text='{cap_text}':fontcolor=white:fontsize=36"
           f":box=1:boxcolor=black@0.5:x=(w-text_w)/2:y=h*0.08[v]",
           "-map", "[v]", "-map", "2:a", "-t", f"{dur:.2f}", "-r", str(FPS),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(mp4)]
    subprocess.run(cmd, check=True, capture_output=True)
    return mp4


# ---- the cut list ----
scenes = []
scenes.append(make_card("s00_title", [(TITLE, 60, (255, 230, 0))], 2.0, "boom", "shocked",
                        caption="CHECKOUT EXPERIENCE"))
for i, r in enumerate(CAP):
    scenes.append(make_card(f"s{i+1:02d}_intro", [(r["label"].upper(), 72, (255, 255, 255))],
                            1.5, "pop", "neutral"))
    scenes.append(make_capture(f"s{i+1:02d}_proof", r["clip"], r["label"], 4.0, "shutter", "neutral"))
    run = r["item_price"]
    scenes.append(make_card(f"s{i+1:02d}_item", [("ITEM", 56, (160, 160, 170)),
                            (f"${r['item_price']:,.2f}", 110, (255, 255, 255))],
                            1.5, "thud", "flat"))
    for j, (label, amt) in enumerate(r["lines"][1:], 1):
        run += amt
        scenes.append(make_card(f"s{i+1:02d}_line{j}", [(label.upper(), 48, (160, 160, 170)),
                                (f"+${amt:,.2f}", 96, (255, 255, 255))],
                                1.5, "thud", "smug"))
    scenes.append(make_card(f"s{i+1:02d}_total", [("TOTAL", 56, (160, 160, 170)),
                            (f"${r['total']:,.2f}", 120, (255, 60, 60))],
                            2.0, "fail", "shocked", caption=f"PAID {r['payment'].upper()} METHOD"))
scenes.append(make_card("s99_gap", [("GAP", 56, (160, 160, 170)),
                        (f"${GAP:,.2f}", 110, (255, 230, 0))], 2.0, "whoosh", "shocked"))
scenes.append(make_card("s99_end", [(TITLE, 48, (255, 255, 255))], 2.0, "pop", "neutral",
                        caption="8 STORES. 1 CART. GO AGAIN?"))

# ---- join and export ----
listing = SC / "list.txt"
listing.write_text("".join(f"file '{s.resolve()}'\n" for s in scenes), encoding="utf-8")
subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                "-c", "copy", str(OUT / "episode.mp4")], check=True, capture_output=True)
total_dur = sum(float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "csv=p=0", str(s)], capture_output=True, text=True).stdout) for s in scenes)
print("TIMELINE", len(scenes), "scenes,", round(total_dur, 1), "seconds")

# ---- thumbnail: the promise the title makes ----
thumb = Image.new("RGB", (1080, 1920), (11, 11, 16))
d = ImageDraw.Draw(thumb)
center(d, "8 STORES", 180, 150, fill=(255, 255, 255), sw=10)
center(d, f"${CAP[0]['item_price']:,.0f} vs ${top['total']:,.0f}", 600, 120, fill=(255, 230, 0), sw=10)
center(d, "CHECKOUT", 800, 110, fill=(255, 255, 255), sw=10)
mimg = Image.open(MASCOT["shocked"]).resize((440, 520))
thumb.paste(mimg, (540, 1100), mimg)
thumb.save(OUT / "thumbnail.png")
print("EPISODE out/episode.mp4 and out/thumbnail.png")
