#!/usr/bin/env python3
"""Fifth probe: Academy keeps two store lists per size, inventory_pick and inventory_lsi. How big is
the second one, and does the stock call give units for shoes that are only on it? 3 requests, $0.008."""
import datetime as dt, json
import collect
from academy.budget import Budget
from academy.client import ROOT, Blocked, Client
from academy.parse import listing, store_stock

KATY = {"store_id": 33, "state": "TX"}
AQUA_SOCK = "152895042"   # O'Rageous Boys' Aqua Sock II: on Katy's lsi list, not its pick list


def main():
    out = ROOT / "raw" / "probe5"
    out.mkdir(parents=True, exist_ok=True)
    client = Client(tries=1, ledger=out / "requests.jsonl", cache=ROOT / "raw" / dt.date.today().isoformat() / "cache",
                    budget=Budget(0.03, out / "spend.json"))
    for path in ("/c/footwear/watershoes", "/c/footwear"):
        for kind in ("pick", "lsi"):
            url = collect.page_url(33, 1, path).replace("inventory_pick", f"inventory_{kind}")
            try:
                meta, products = listing(client.fetch(url)["data"])
            except Blocked as e:
                print(f"{path} {kind}: FAILED {str(e)[:150]}")
                continue
            print(f"{path} {kind}: site total {meta.get('nbHits')}, shown on page 1: {sum(not p['sponsored'] for p in products)}")
    try:
        body = client.fetch(collect.stock_url(AQUA_SOCK, KATY))["data"]
        rows = store_stock(json.loads(body) if isinstance(body, str) else body)
        print(f"Aqua Sock at Katy: {len(rows)} sizes, {sum(r['store_units'] is not None for r in rows)} with units, "
              f"statuses {sorted({str(r['store_status']) for r in rows})}")
    except Blocked as e:
        print(f"Aqua Sock: FAILED {str(e)[:150]}")
    print(f"Worst-case cost: ${client.budget.spent:.3f}")


if __name__ == "__main__":
    main()
