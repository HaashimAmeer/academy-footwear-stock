#!/usr/bin/env python3
"""Third probe. (1) Does the multi-store call return units when given sizes instead of a product?
(2) How many shoes does each candidate store have? At most 27 requests, $0.07.
Store pages are saved where collect.py looks, so 'list' won't pay for them again."""
import argparse, datetime as dt, json, urllib.parse
import collect, usage
from academy.budget import Budget
from academy.client import ROOT, Blocked, Client
from academy.parse import listing, store_stock, walk

NEAR_KATY = [165, 195, 321, 7, 10, 239, 12, 116, 115]


def main():
    day = ROOT / "raw" / dt.date.today().isoformat()
    out = ROOT / "raw" / "probe3"
    out.mkdir(parents=True, exist_ok=True)
    day.mkdir(parents=True, exist_ok=True)
    client = Client(tries=1, ledger=out / "requests.jsonl", cache=day / "cache", budget=Budget(0.07, out / "spend.json"))

    # Sizes known to be in stock at Katy (store 33), so an empty answer means the format is wrong.
    rows = [r for r in store_stock(json.loads((ROOT / "raw/probe2/stock_one_product.txt").read_text())) if r["store_units"]]
    items, skus = [r["item_id"] for r in rows], [str(r["sku_id"]) for r in rows]
    print(f"Katy truth: item {items[0]} / sku {skus[0]} has {rows[0]['store_units']} units")
    for name, value in [("one_item", items[0]), ("one_sku", skus[0]), ("two_items", ",".join(items[:2])),
                        ("two_skus", ",".join(skus[:2])), ("item_qty", items[0] + ":1"), ("sku_qty", skus[0] + ":1")]:
        url = collect.SITE + "/api/stores?" + urllib.parse.urlencode({
            "lat": 29.78, "lon": -95.82, "rad": 49, "bopisEnabledFlag": "true", "products": value,
            "startIndex": 0, "endIndex": 9, "flyout": "true", "nearByStoreRad": 20})
        try:
            body = client.fetch(url)["data"]
        except Blocked as e:
            print(f"{name}: FAILED {str(e)[:120]}")
            continue
        text = body if isinstance(body, str) else json.dumps(body)
        (out / f"{name}.txt").write_text(text)
        try:
            found = [d["inventory"] for d in walk(json.loads(text)) if isinstance(d.get("inventory"), dict)]
        except ValueError:
            print(f"{name}: not JSON")
            continue
        filled = [i for i in found if any(v for v in i.values())]
        print(f"{name}: {len(found)} stores, {len(filled)} with stock data {json.dumps(filled[:1])[:260]}")

    print("\nShoes in stock per store")
    chosen = [s["store_id"] for s in json.loads((ROOT / "config/stores.json").read_text())]
    sizes = {}
    for sid in dict.fromkeys(chosen + NEAR_KATY):
        try:
            sizes[sid] = listing(client.fetch(collect.page_url(sid, 1))["data"])[0].get("nbHits")
        except Blocked as e:
            sizes[sid] = None
        print(f"  store {sid:>3} {'near Katy' if sid in NEAR_KATY else 'chosen   '} {sizes[sid]}")
    (out / "sizes.json").write_text(json.dumps(sizes))
    print(f"\nWorst-case cost: ${client.budget.spent:.3f}")
    try:
        usage.main()
    except Exception as e:
        print(f"Usage lookup failed: {e}")


if __name__ == "__main__":
    main()
