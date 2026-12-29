#!/usr/bin/env python3
"""Four requests that show how the footwear listing loads. Saves raw replies to raw/probe/."""
import json, re, urllib.parse
from academy.client import ROOT, Blocked, Client
from academy.parse import page_skus, store_stock, walk

SITE = "https://www.academy.com"
CATEGORY = SITE + "/c/footwear/athletic-shoes-sneakers/running-shoes"
STOCK = SITE + "/api/product/inventoryaware?" + urllib.parse.urlencode({
    "productPartNumber": "153319266", "storeId": 33, "storeEligibility": 1, "bopisEnabled": "true",
    "isSTSEnabled": "true", "isClearanceEnabled": "true", "storeState": "TX"})
JOBS = [
    ("category_plain", CATEGORY, {}),
    ("category_browser", CATEGORY, {"executeJS": True, "captureXHR": True}),
    ("product_plain", SITE + "/p/nike-mens-club-pullover-fleece-hoodie-153319266", {}),
    ("store_stock", STOCK, {}),
]
COUNT_KEYS = re.compile(r"^(nbHits|nbPages|hitsPerPage|page|pageSize|total\w*|num\w*|record\w*|limit|offset)$", re.I)


def as_json(value):
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return None


def describe(name, envelope):
    body = envelope.get("data")
    text = body if isinstance(body, str) else json.dumps(body)
    print(f"  {len(text):,} characters")
    print(f"  color/size records: {len(page_skus(text))}   'inventory_pick' appears {text.count('inventory_pick')} times")
    print(f"  product links: {len(set(re.findall(r'/p/[a-z0-9-]+', text)))}")
    print(f"  paging hints: {sorted(set(re.findall(r'[?&](?:page|start|beginIndex|offset)[A-Za-z_]*=?[0-9]*', text)))[:8]}")
    if name == "store_stock":
        rows = store_stock(as_json(body))
        print(f"  stock rows: {len(rows)}, with units: {sum(r['store_units'] is not None for r in rows)}")
    for x in envelope.get("xhr") or []:
        url = urllib.parse.urlsplit(x["request"]["url"])
        reply = as_json((x.get("response") or {}).get("body") or "")
        if reply is None:
            continue
        dicts = list(walk(reply))
        products = sum("inventory_pick" in d or "partNumber" in d or "objectID" in d for d in dicts)
        counts = {k: v for d in dicts for k, v in d.items() if COUNT_KEYS.match(k) and isinstance(v, int)}
        if products or "academy.com/api" in url.netloc + url.path:
            print(f"  call {x['request']['method']} {url.netloc}{url.path}  products: {products}  {dict(list(counts.items())[:8])}")


def main():
    out = ROOT / "raw" / "probe"
    out.mkdir(parents=True, exist_ok=True)
    client = Client(tries=2, ledger=out / "requests.jsonl")
    for name, url, options in JOBS:
        print(f"\n{name}")
        try:
            envelope = client.fetch(url, **options)
        except Blocked as e:
            print(f"  FAILED: {e}")
            continue
        (out / f"{name}.json").write_text(json.dumps(envelope))
        describe(name, envelope)
    print(f"\nSaved to {out}")


if __name__ == "__main__":
    main()
