#!/usr/bin/env python3
"""Turn data/<date>/ into one self-contained page, site/index.html. No requests."""
import collections, datetime as dt, json, sys
from academy.client import ROOT
from collect import read


def build(day):
    data = ROOT / "data" / day
    listing, filled, stock = (read(data / f"{n}.csv.gz") for n in ("listing", "filled", "stock"))
    stores = json.loads((ROOT / "config/stores.json").read_text())
    shoes, where = {}, collections.defaultdict(set)
    for r in filled + listing:
        shoes[r["product_id"]] = r
        where[r["product_id"]].add(int(r["store_id"]))
    # Only each store's own main list, so every store is counted the same way.
    main = {(r["product_id"], int(r["store_id"])) for r in listing}
    units, pool, asked = collections.Counter(), collections.Counter(), set()
    for r in stock:
        key = r["product_id"], int(r["store_id"])
        if key in main:
            asked.add(key)
            units[key] += int(r["store_units"] or 0)
            pool[key[1]] += int(r["ship_to_store_units"] or 0)
    ids = [s["store_id"] for s in stores]
    out = {"day": day, "site": sum(c["site_total"] for c in json.loads((data / "coverage.json").read_text())),
           "stores": [{"name": f"{s['city']}, {s['state']}", "pool": pool[s["store_id"]]} for s in stores],
           # name, brand, lowest price, highest price, then units per store (null: not counted there)
           "shoes": [[shoes[p]["name"], shoes[p]["brand"], shoes[p]["price_min"], shoes[p]["price_max"],
                      [units[p, s] if (p, s) in asked else None for s in ids], [i for i, s in enumerate(ids) if s in where[p]]]
                     for p in sorted(shoes, key=lambda p: (-sum(units[p, s] for s in ids), shoes[p]["name"]))]}
    text = json.dumps(out, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    page = ROOT / "site" / "index.html"
    page.parent.mkdir(exist_ok=True)
    page.write_text((ROOT / "page_template.html").read_text().replace("/*DATA*/null", text))
    print(f"{page} ({page.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat())
