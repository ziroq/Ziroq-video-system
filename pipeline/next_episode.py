"""Pick the next category, fill its title and script, validate, and log it."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
POOL = ROOT / "pool" / "categories.json"
LEDGER = ROOT / "pool" / "ledger.json"
FACTS = ROOT / "data" / "facts.json"
OUT = ROOT / "scripts" / "next.json"

EXPRESSIONS = {"neutral", "suspicious", "shocked", "smug", "sad"}
POSES = {"point", "hold_card", "shrug", "hands_up"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def derive(facts):
    cart = float(facts["cart_total"])
    fee = float(facts["fee"])
    orders = int(facts["orders_per_week"])
    yearly = fee * orders * 52
    return {
        "cart_total_s": f"${cart:,.2f}",
        "checkout_total_s": f"${cart + fee:,.2f}",
        "fee_s": f"${fee:,.2f}",
        "fee_pct_s": f"{fee / cart * 100:.1f}%",
        "yearly_s": f"${yearly:,.0f}",
        "orders_per_week": orders,
    }


def pick(categories, ledger):
    done = {e["category"] for e in ledger["episodes"]}
    last_rung = ledger["episodes"][-1]["rung"] if ledger["episodes"] else 0
    eligible = [c for c in categories
                if c["id"] not in done and c["rung"] > last_rung and c["risk"] == "low"]
    if not eligible:
        sys.exit(f"No unused low-risk category above rung {last_rung}. "
                 "Add one to pool/categories.json.")
    return min(eligible, key=lambda c: c["rung"])


def build_script(cat, values):
    def fill(text):
        return text.format(**values)

    return {
        "title": fill(cat["title"]),
        "voice": "en-US-AndrewNeural",
        "segments": [
            {"voice": fill(cat["hook"]), "visual": "card",
             "text": values["checkout_total_s"],
             "label": "TOTAL " + values["checkout_total_s"],
             "expression": "shocked", "pose": "hands_up"},
            {"voice": "Watch this. Add to cart, then go to checkout.",
             "visual": "capture", "label": "CHECKOUT",
             "expression": "suspicious", "pose": "point"},
            {"voice": fill(cat["fee_line"]), "visual": "card",
             "text": values["fee_s"] + " FEE",
             "label": "FEE " + values["fee_s"],
             "expression": "smug", "pose": "hold_card"},
            {"voice": fill(cat["stake_line"]), "visual": "card",
             "text": fill(cat["stake_card"]),
             "label": fill(cat["stake_card"]),
             "expression": "sad", "pose": "shrug"},
        ],
    }


def validate(script, cat, values):
    errors = []
    head = values[cat["headline_key"]]
    if head not in script["title"]:
        errors.append(f"title is missing the headline number {head}")
    if head not in script["segments"][0]["voice"]:
        errors.append(f"hook does not state the headline number {head}")
    if not any(s["visual"] == "capture" for s in script["segments"]):
        errors.append("no capture segment")
    for i, s in enumerate(script["segments"], 1):
        if not s["voice"].strip():
            errors.append(f"segment {i} has no narration")
        if s["expression"] not in EXPRESSIONS:
            errors.append(f"segment {i}: expression '{s['expression']}' is not in Bill's set")
        if s["pose"] not in POSES:
            errors.append(f"segment {i}: pose '{s['pose']}' is not in Bill's set")
    if errors:
        sys.exit("Validation failed:\n- " + "\n- ".join(errors))


def main():
    categories = load(POOL)["categories"]
    ledger = load(LEDGER)
    values = derive(load(FACTS))
    cat = pick(categories, ledger)
    script = build_script(cat, values)
    validate(script, cat, values)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(script, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    ledger["episodes"].append({"category": cat["id"], "rung": cat["rung"],
                               "title": script["title"]})
    LEDGER.write_text(json.dumps(ledger, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Next episode:", script["title"])


if __name__ == "__main__":
    main()
