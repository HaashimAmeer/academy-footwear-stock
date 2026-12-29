#!/usr/bin/env python3
"""Turn data/<date>/ into one self-contained page, site/index.html. No requests."""
import collections, datetime as dt, json, sys
from academy.client import ROOT
from academy.budget import WORST_CASE_USD
from academy.kinds import brand, is_shoe
from collect import read


def build(day):
    data = ROOT / "data" / day
    listing, filled, stock, hidden = (read(data / f"{n}.csv.gz") for n in ("listing", "filled", "stock", "hidden"))
    stores = json.loads((ROOT / "config/stores.json").read_text())
    at = {s["store_id"]: i for i, s in enumerate(stores)}
    shoes, where, extras = {}, collections.defaultdict(set), set()
    for r in filled + listing:
        if is_shoe(r["name"], r["brand"]):
            shoes[r["product_id"]] = r
            where[r["product_id"]].add(at[int(r["store_id"])])
    # Only each store's own main list, so every store is counted the same way.
    main = {(r["product_id"], at[int(r["store_id"])]) for r in listing}
    units, sizes, stocked, pool, extra_units = collections.Counter(), collections.Counter(), collections.Counter(), [0] * len(stores), 0
    for r in stock:
        key, n = (r["product_id"], at[int(r["store_id"])]), int(r["store_units"] or 0)
        if key not in main:
            continue
        if key[0] not in shoes:
            extras.add(key[0])
            extra_units += n
            continue
        units[key] += n
        sizes[key] += 1
        stocked[key] += n > 0
        pool[key[1]] += int(r["ship_to_store_units"] or 0)
    asked = collections.defaultdict(list)
    for r in hidden:
        if r["product_id"] in shoes:
            asked[r["product_id"]].append([at[int(r["store_id"])], int(r["store_units"])])
    total = lambda p: sum(units[p, i] for i in at.values())
    out = {"day": day, "call": WORST_CASE_USD, "listed": len(listing), "extras": [len(extras), extra_units],
           "site": sum(c["site_total"] for c in json.loads((data / "coverage.json").read_text())),
           "stores": [{"id": s["store_id"], "name": f"{s['city']}, {s['state']}", "pool": pool[i]} for i, s in enumerate(stores)],
           # u: units per store (null = not on its main list), k: sizes and colors in stock, z: sizes and colors listed,
           # w: stores listing it anywhere, h: [store, units] where we asked although the store does not list it
           "shoes": [{"id": p, "name": s["name"], "brand": brand(s["brand"]), "lo": s["price_min"], "hi": s["price_max"], "url": s["url"],
                      "u": [units[p, i] if (p, i) in sizes else None for i in at.values()], "k": [stocked[p, i] for i in at.values()],
                      "z": [sizes[p, i] for i in at.values()], "w": sorted(where[p]), "h": asked[p]}
                     for p, s in sorted(shoes.items(), key=lambda x: (-total(x[0]), x[1]["name"]))]}
    text = json.dumps(out, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    page = ROOT / "site" / "index.html"
    page.parent.mkdir(exist_ok=True)
    page.write_text((ROOT / "page_template.html").read_text().replace("/*DATA*/null", text))
    print(f"{page} ({page.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat())
