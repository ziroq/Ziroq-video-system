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
ADD_LABELS = ["Add to cart", "Add to Cart", "Add to Bag", "Add to basket", "Add", "Buy now"]
CHECKOUT_LABELS = ["Checkout", "Check out", "Proceed to checkout", "Continue to checkout"]
TOTAL_SEL = ["[data-testid=order-total]", "[data-test=order-total]", ".order-total",
             ".cart-total", ".grand-total", "text=/^\\s*(Order )?Total/i"]
BLOCKED_TEXT = ["place order", "pay now", "submit payment", "complete purchase"]


def amount(s):
    return float(s.replace(",", ""))


def click_first(page, labels):
    for label in labels:
        loc = page.get_by_role("button", name=re.compile(label, re.I))
        if loc.count() and loc.first.is_visible():
            loc.first.click(timeout=15000)
            return label
    for label in labels:
        loc = page.get_by_role("link", name=re.compile(label, re.I))
        if loc.count() and loc.first.is_visible():
            loc.first.click(timeout=15000)
            return label
    return None


def probe(page, rung_id):
    text = page.inner_text("body")[:4000]
    buttons = page.eval_on_selector_all(
        "button, a[role=button], input[type=submit]",
        "els => els.map(e => (e.innerText || e.value || e.getAttribute('aria-label') || '').trim()).filter(Boolean)")
    (OUT / f"probe_{rung_id}.txt").write_text(
        "URL: " + page.url + "\n\nBUTTONS:\n" + "\n".join(buttons[:80]) +
        "\n\nBODY (first 4000 chars):\n" + text, encoding="utf-8")
    page.screenshot(path=str(OUT / f"probe_{rung_id}.png"), full_page=True)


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


def find_lines(page):
    rows = []
    for line in page.inner_text("body").splitlines():
        m = list(MONEY.finditer(line))
        if m:
            label = line[:m[-1].start()].strip(" :-")
            if 0 < len(label) < 40:
                rows.append([label, amount(m[-1].group(1))])
    seen, out = set(), []
    for r in rows:
        if r[0].lower() not in seen:
            seen.add(r[0].lower())
            out.append(r)
    return out


def run(p, r):
    browser = p.chromium.launch()
    rec = OUT / r["id"]
    rec.mkdir(exist_ok=True)
    ctx = browser.new_context(viewport={"width": 1080, "height": 1920},
                              record_video_dir=str(rec),
                              record_video_size={"width": 540, "height": 960})
    page = ctx.new_page()
    try:
        page.goto(r["product_url"], timeout=60000)
        page.wait_for_timeout(3000)
        if not click_first(page, ADD_LABELS):
            probe(page, r["id"])
            return {"id": r["id"], "status": "BLOCKED",
                    "reason": "no add-to-cart control found; see probe file"}
        page.wait_for_timeout(2000)
        if not click_first(page, CHECKOUT_LABELS):
            page.goto(r["cart_url"], timeout=60000) if r.get("cart_url") else None
            page.wait_for_timeout(2000)
            if not click_first(page, CHECKOUT_LABELS):
                probe(page, r["id"])
                return {"id": r["id"], "status": "BLOCKED",
                        "reason": "no checkout control found; see probe file"}
        page.wait_for_timeout(3000)
        body = page.inner_text("body").lower()
        if any(t in body for t in BLOCKED_TEXT):
            page.wait_for_timeout(500)
        total = find_total(page)
        lines = find_lines(page)
        probe(page, r["id"])
        video = page.video
        ctx.close()
        browser.close()
        mp4 = OUT / f"{r['id']}_clip.mp4"
        subprocess.run(["ffmpeg", "-y", "-i", video.path(), "-an", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-r", "30", str(mp4)], check=True, capture_output=True)
        if total is None or not lines:
            return {"id": r["id"], "status": "BLOCKED",
                    "reason": f"total or line items not found (total={total}, lines={len(lines)})"}
        return {"id": r["id"], "status": "OK", "label": r["label"], "total": total,
                "lines": lines, "item_price": lines[0][1], "payment": r["payment"],
                "clip": str(mp4)}
    except Exception as e:
        probe(page, r["id"]) if not (OUT / f"probe_{r['id']}.txt").exists() else None
        return {"id": r["id"], "status": "BLOCKED", "reason": str(e)[:300]}
    finally:
        try:
            ctx.close()
            browser.close()
        except Exception:
            pass


if __name__ == "__main__":
    results = []
    with sync_playwright() as p:
        for r in RUNGS:
            res = run(p, r)
            print(res["id"], res["status"], res.get("reason", ""), res.get("total", ""))
            results.append(res)
    ok = [r for r in results if r["status"] == "OK"]
    (OUT / "capture.json").write_text(json.dumps({"rungs": ok, "all": results}, indent=2), encoding="utf-8")
    print("CAPTURED", len(ok), "of", len(results))
    if len(ok) < 3:
        print("NOT ENOUGH RUNGS: fix the BLOCKED rungs before building; see probe files")
        sys.exit(1)
