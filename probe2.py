#!/usr/bin/env python3
"""Second probe: size of the category, store filter, and whether stock calls can be batched.
At most 9 requests and $0.03."""
import json, re, urllib.parse
import usage
from academy.budget import Budget
from academy.client import ROOT, Blocked, Client
from academy.parse import store_stock, walk

SITE, D = "https://www.academy.com", json.JSONDecoder()
Q = lambda **k: urllib.parse.urlencode(k)


def listing(text):
    meta = re.search(r'"searchMetadata":(\{[^{}]*\})', text)
    ids = list(dict.fromkeys(re.findall(r'"parentPartNumber":"(\d+)"', text)))
    return (json.loads(meta.group(1)) if meta else {}), ids


def main():
    out = ROOT / "raw" / "probe2"
    out.mkdir(parents=True, exist_ok=True)
    client = Client(tries=1, ledger=out / "requests.jsonl", cache=out / "cache", budget=Budget(0.03, out / "spend.json"))

    def get(name, url):
        print(f"\n{name}")
        try:
            body = client.fetch(url)["data"]
        except Blocked as e:
            print(f"  FAILED: {e}")
            return ""
        text = body if isinstance(body, str) else json.dumps(body)
        (out / f"{name}.txt").write_text(text)
        return text

    def show(name, url):
        meta, ids = listing(get(name, url))
        print(" ", {k: meta.get(k) for k in ("nbHits", "nbPages", "hitsPerPage", "page", "filteredView")}, "products:", len(ids), ids[:3])
        return ids

    root = SITE + "/c/footwear"
    show("footwear", root)
    show("footwear_page_2", root + "?page_2")
    pick = "facet=deliveryFilter:" + urllib.parse.quote("inventory_pick:33", safe="") + "&storeid=33&bopisEligible=1"
    ids = show("footwear_store_33", f"{root}?{pick}")
    show("footwear_store_33_page_2", f"{root}?{pick}&page_2")

    ids = ids or listing((ROOT / "raw/probe/category_plain.json").read_text().replace('\\"', '"'))[1]
    two = ids[:2]
    base = dict(storeEligibility=1, bopisEnabled="true", isSTSEnabled="true", isClearanceEnabled="true")
    stock = SITE + "/api/product/inventoryaware?"
    for name, url in [
        ("stock_one_product", stock + Q(productPartNumber=two[0], storeId=33, storeState="TX", **base)),
        ("stock_two_products", stock + Q(productPartNumber=",".join(two), storeId=33, storeState="TX", **base)),
        ("stock_two_stores", stock + Q(productPartNumber=two[0], storeId="33,162", storeState="TX", **base)),
    ]:
        text = get(name, url)
        if text:
            try:
                rows = store_stock(json.loads(text))
                print(f"  rows: {len(rows)}  with units: {sum(r['store_units'] is not None for r in rows)}  units: {sum(r['store_units'] or 0 for r in rows)}")
            except ValueError:
                print("  not JSON:", text[:200])
    text = get("stores_with_products", SITE + "/api/stores?" + Q(lat=29.78, lon=-95.82, rad=49, bopisEnabledFlag="true",
               products=two[0], startIndex=0, endIndex=9, flyout="true", nearByStoreRad=20))
    if text:
        keys = sorted({k for d in walk(json.loads(text)) for k in d if re.search("invent|quant|avail|stock", k, re.I)}) if text[:1] in "{[" else []
        print("  stock-like fields:", keys)
    print(f"\nWorst-case cost: ${client.budget.spent:.3f}. Saved to {out}")
    try:
        usage.main()
    except Exception as e:
        print(f"Usage lookup failed: {e}")


if __name__ == "__main__":
    main()
