#!/usr/bin/env python3
"""Health check for a stock run, safe to use while it is going. Reads saved replies, makes no requests."""
import collections, datetime as dt, gzip, json, re, sys
from academy.client import ROOT, Client
from academy.parse import store_stock
from collect import read, stock_url


def main(day):
    raw, stores = ROOT / "raw" / day, {s["store_id"]: s for s in json.loads((ROOT / "config/stores.json").read_text())}
    goal = {(int(r["store_id"]), r["product_id"]): int(r["sku_count"]) for r in read(ROOT / "data" / day / "listing.csv.gz")}
    client, log = Client(key="unused", cache=raw / "cache"), [json.loads(x) for x in open(raw / "requests.jsonl")]
    calls = [r for r in log if "inventoryaware" in r["url"]]
    recent = calls[-200:]
    per, sizes_ok, blank, big = collections.defaultdict(list), 0, 0, []
    for (sid, product), sizes in goal.items():
        saved = client._cache_file(client._payload(stock_url(product, stores[sid]), {}))
        if not saved.exists():
            continue
        body = json.load(gzip.open(saved, "rt"))["data"]
        rows = store_stock(json.loads(body) if isinstance(body, str) else body)
        units = [r["store_units"] or 0 for r in rows]
        per[sid].append(sum(units))
        sizes_ok += len(rows) >= sizes
        blank += not any(units)
        big += [u for u in units if u > 50]
    done = sum(map(len, per.values()))
    if not calls or not done:
        return print("No stock calls yet")
    ok = sum(r["result"] == "ok" for r in recent)
    age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(calls[-1]["at"].replace("Z", "+00:00"))).total_seconds()
    tests = [("Last request was under 5 minutes ago", age < 300, f"{age / 60:.0f} min ago"),
             ("Recent requests are working", ok >= 0.95 * len(recent), f"{ok} of last {len(recent)}"),
             ("Shoes come back with every size", sizes_ok >= 0.95 * done, f"{sizes_ok:,} of {done:,}"),
             ("Listed shoes have units in store", blank <= 0.10 * done, f"{done - blank:,} of {done:,}"),
             ("No warehouse-sized numbers", len(big) <= 0.001 * done, f"{len(big)} sizes over 50 units")]
    print(f"{done:,} of {len(goal):,} main-list counts saved ({done / len(goal):.0%})")
    for name, good, detail in tests:
        print(f"  {'ok   ' if good else 'CHECK'} {name}: {detail}")
    for sid, v in per.items():
        print(f"  {stores[sid]['city']:<12} {len(v):>5,} shoes  {sum(v):>7,} units  {sum(v) / len(v):5.1f} per shoe")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat())
