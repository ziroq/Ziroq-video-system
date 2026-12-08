import json
import pathlib
import re
import subprocess
import sys

from playwright.sync_api import sync_playwright

OUT = pathlib.Path("out/capture")
OUT.mkdir(parents=True, exist_ok=True)
RUNGS = json.loads(pathlib.Path("data/rungs.json").read_text(encoding="utf-8"))["rungs"]
MONEY = re.compile(r"\$\s?([\d,]+\.\d{2})")
TOTAL_SEL = ["[data-testid=order-total]", "[data-test=order-total]", ".order-total",
             ".cart-total", ".grand-total", "text=/^\\s*(Order )?Total/i"]
BLOCKED_TEXT = ["place order", "pay now", "submit payment", "complete purchase"]


def amount(s):
    return float(s.replace(",", ""))


def find_total(page):
    for sel in TOTAL_SEL:
        try:
            el = page.locator(sel).first
            if el.count() and el.is_visible():
                m = MONEY.search(el.inner_text())
                if m:
                    return amount(m.group(1))
        except Exception:
            continue
    return None


def find_lines(page, summary_sel):
    rows = []
    for el in page.locator(summary_sel).all()[:3]:
        for line in el.inner_text().splitlines():
            m = list(MONEY.finditer(line))
            if m:
                label = line[:m[-1].start()].strip(" :-")
                if label and len(label) < 40:
                    rows.append((label, amount(m[-1].group(1))))
    seen, out = set(), []
    for r in rows:
        if r[0] not in seen:
            seen.add(r[0])
            out.append(list(r))
    return out


def run(p, r):
    browser = p.chromium.launch()
    rec = OUT / r["id"]
    rec.mkdir(exist_ok=True)
    ctx = browser.new_context(viewport={"width": 1080, "height": 1920},
                              record_video_dir=str(rec),
                              record_video_size={"width": 540, "height": 960})
    page = ctx.new_page()
    page.goto(r["product_url"], timeout=60000)
    for step in r["steps"]:
        if step["do"] == "click":
            page.locator(step["sel"]).first.click(timeout=20000)
        elif step["do"] == "wait":
            page.wait_for_timeout(step["ms"])
        body = page.inner_text("body").lower()
        if any(t in body for t in BLOCKED_TEXT):
            raise RuntimeError(f"{r['id']}: reached a payment step, stopping")
    page.wait_for_timeout(1500)
    total = find_total(page)
    lines = find_lines(page, r["summary_sel"])
    shot = OUT / f"{r['id']}_checkout.png"
    page.screenshot(path=str(shot))
    video = page.video
    ctx.close()
    browser.close()
    webm = video.path()
    mp4 = OUT / f"{r['id']}_clip.mp4"
    subprocess.run(["ffmpeg", "-y", "-i", str(webm), "-an", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-r", "30", str(mp4)], check=True, capture_output=True)
    if total is None or not lines:
        raise RuntimeError(f"{r['id']}: total or line items not found; total={total} lines={lines}")
    return {"id": r["id"], "label": r["label"], "total": total, "lines": lines,
            "item_price": lines[0][1], "payment": r["payment"],
            "clip": str(mp4), "shot": str(shot)}


if __name__ == "__main__":
    results = []
    with sync_playwright() as p:
        for r in RUNGS:
            try:
                res = run(p, r)
                print("CAPTURED", res["id"], "total", res["total"], "lines", res["lines"])
                results.append(res)
            except Exception as e:
                print("FAILED", r["id"], str(e)[:300])
                sys.exit(1)
    (OUT / "capture.json").write_text(json.dumps({"rungs": results}, indent=2), encoding="utf-8")
    print("CAPTURE OK", len(results), "rungs")
