#!/usr/bin/env python3
"""Footwear stock at the stores in config/stores.json.

  collect.py list      find every shoe each store has, check against the site's totals, price the next step
  collect.py fill      the pickup list leaves shoes out; read each store again another way (--views):
                       lsi = the site's second in-stock list, categories, newest = newest first
  collect.py audit     spot-check shoes a store did NOT list, to test the store filter
  collect.py stock     unit counts, one call per shoe per store: the same --shared shoes at every
                       store plus --own others picked at random per store (--all for everything)
  collect.py stock --from LIST.csv   count exactly the shoes in a list: the page's tracking list, or
                       an earlier day's stock.csv.gz to count the same shoes again
  collect.py sizes     name each size and color, one product page per shoe, most-stocked shoes first
  collect.py hidden    ask a store about shoes that nearly every other store lists and it does not
  collect.py plan      cheapest set of shoes that covers most of the stock (no requests)
  collect.py report    totals, coverage and overlap between stores (no requests)
  collect.py compare A B   unit changes between two dates (no requests)

--budget is the most the whole day may cost, across all commands and restarts.
"""
import argparse, collections, concurrent.futures as cf, csv, datetime as dt, gzip, hashlib, json, pathlib, random, urllib.parse
from academy.kinds import is_shoe
from academy.budget import WORST_CASE_USD, Budget, BudgetReached
from academy.client import ROOT, Blocked, Client, Stop
from academy.parse import filter_counts, listing, listing_sizes, product_sizes, store_stock

SITE = "https://www.academy.com"


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]) if rows else ["empty"])
        w.writeheader()
        w.writerows(rows)


def read(path):
    if not path.exists():
        return []
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def page_url(store, page, path="/c/footwear", order=None, kind="pick"):
    facet = urllib.parse.quote(f"inventory_{kind}:{store}", safe="")
    url = f"{SITE}{path}?facet=deliveryFilter:{facet}&storeid={store}&bopisEligible=1"
    if order:
        url += f"&orderBy={order}"
    return url if page == 1 else f"{url}&page_{page}"


def stock_url(product, store):
    return f"{SITE}/api/product/inventoryaware?" + urllib.parse.urlencode({
        "productPartNumber": product, "storeId": store["store_id"], "storeEligibility": 1, "bopisEnabled": "true",
        "isSTSEnabled": "true", "isClearanceEnabled": "true", "storeState": store["state"]})


class Run:
    def __init__(self, args):
        self.args, self.day = args, args.date
        self.data, raw = ROOT / "data" / self.day, ROOT / "raw" / self.day
        raw.mkdir(parents=True, exist_ok=True)
        self.stores = json.loads((ROOT / "config/stores.json").read_text())[: args.stores]
        if args.only:
            self.stores = [s for s in self.stores if s["store_id"] in args.only]
        self.budget = Budget(args.budget, raw / "spend.json")
        self.make_client = lambda: Client(ledger=raw / "requests.jsonl", cache=raw / "cache", budget=self.budget,
                                          gap=args.gap if args.gap is not None else 2 if args.command in ("fill", "sizes") else 1)
        self._client = None

    @property
    def client(self):
        self._client = self._client or self.make_client()
        return self._client

    def get(self, url, parse, **options):
        try:
            return parse(self.client.fetch(url, **options)["data"])
        except (ValueError, KeyError):
            self.client.forget(url, **options)
            raise

    def many(self, fn, jobs):
        """Run jobs in parallel. Returns {job: result}, {job: error}, and whether the budget ran out."""
        done, failed, stopped = {}, {}, False
        with cf.ThreadPoolExecutor(self.args.workers) as pool:
            futures = {pool.submit(fn, j): j for j in jobs}
            for f in cf.as_completed(futures):
                try:
                    done[futures[f]] = f.result()
                except cf.CancelledError:
                    pass
                except (BudgetReached, Stop) as e:
                    if not stopped:
                        print(f"  stopping: {e}")
                    stopped = True
                    pool.shutdown(wait=False, cancel_futures=True)
                except (Blocked, ValueError, KeyError) as e:
                    failed[futures[f]] = str(e)[:200]
                n = len(done) + len(failed)
                if n % 200 == 0 and n < len(jobs):
                    print(f"  {dt.datetime.now():%H:%M}  {n:,} of {len(jobs):,}, {len(failed)} failed, ${self.budget.spent:.2f} counted today", flush=True)
        return done, failed, stopped

    # ---- list ----
    def list(self):
        rows, coverage = [], []
        for s in self.stores:
            sid = s["store_id"]

            def parse(n, html):
                meta, products = listing(html)
                if meta.get("page") != n - 1:
                    raise ValueError(f"asked for page {n}, got {meta.get('page')}")
                if f'"deliveryFilter":"inventory_pick:{sid}"' not in html:
                    raise ValueError("store filter missing from reply")
                return meta, products

            def page(n):
                return self.get(page_url(sid, n), lambda html: parse(n, html))
            first, failed, stopped = self.many(page, [1])
            if stopped or failed:
                print(f"store {sid}: {'budget reached' if stopped else failed[1]}")
                if stopped:
                    break
                coverage.append({**s, "site_total": None, "complete": False, "failed_pages": [1]})
                continue
            total, pages = first[1][0]["nbHits"], first[1][0]["nbPages"]
            rest, failed, stopped = self.many(page, range(2, pages + 1))
            got = {**first, **rest}
            organic, sponsored = {}, {}
            for n in sorted(got):
                for p in got[n][1]:
                    (sponsored if p["sponsored"] else organic).setdefault(p["product_id"], p)
            ads = {k: v for k, v in sponsored.items() if k not in organic}
            totals = sorted({m["nbHits"] for m, _ in got.values()})
            # An ad can hide the same product's normal entry, so ads stay as candidates.
            c = {**s, "site_total": total, "totals_seen": totals, "pages": pages, "pages_read": len(got),
                 "found": len(organic), "sponsored_only": len(ads), "failed_pages": sorted(failed),
                 "complete": len(got) == pages and len(organic) + len(ads) >= max(totals)}
            coverage.append(c)
            rows += [{"store_id": sid, **p} for p in [*organic.values(), *ads.values()]]
            print(f"store {sid:>3} {s['city']}, {s['state']}: site says {total}, found {len(organic)} + {len(ads)} sponsored, "
                  f"pages {len(got)}/{pages}, {'complete' if c['complete'] else 'INCOMPLETE'}")
            if stopped:
                print("budget reached")
                break
        write(self.data / "listing.csv.gz", rows)
        (self.data / "coverage.json").write_text(json.dumps(coverage, indent=1))
        print(f"\n{len(rows):,} shoe/store pairs, {len({r['product_id'] for r in rows}):,} different shoes")
        n = sum(len(v) for v in self.pick(rows).values())
        print(f"'stock' would make {n:,} calls, ${n * WORST_CASE_USD:.2f}. With --all: ${len(rows) * WORST_CASE_USD:.2f}. "
              f"Counted so far today: ${self.budget.spent:.2f}")

    def pick(self, rows):
        """{store: {product: row}} to get units for: --shared shoes sold at every store, plus
        --own shoes per store that are not sold everywhere. Each shoe has a fixed random rank,
        so a bigger batch always contains the smaller one and nothing is paid for twice."""
        have = collections.defaultdict(dict)
        for r in rows:
            have[int(r["store_id"])][r["product_id"]] = r
        if self.args.all or not have:
            return have

        def rank(product):
            return hashlib.sha256(f"academy-footwear {product}".encode()).hexdigest()
        everywhere = set.intersection(*(set(v) for v in have.values()))
        shared = sorted(everywhere, key=rank)[: self.args.shared]
        want = {sid: {p: products[p] for p in shared + sorted(set(products) - everywhere, key=rank)[: self.args.own]}
                for sid, products in have.items()}
        if self.args.main:   # the sample, plus everything on each store's own pickup list
            for r in read(self.data / "listing.csv.gz"):
                want[int(r["store_id"])].setdefault(r["product_id"], r)
        return want

    def tracked(self):
        """The shoe/store pairs in --from, each once."""
        path, pairs = pathlib.Path(self.args.source), {}
        if not path.exists():
            raise SystemExit(f"{path} not found")
        rows = read(path)
        if not rows or not {"store_id", "product_id"} <= set(rows[0]):
            raise SystemExit(f"{path} needs store_id and product_id columns")
        for r in rows:
            pairs.setdefault((r["store_id"], r["product_id"]), {"store_id": r["store_id"], "product_id": r["product_id"], "sku_count": 0})
        return list(pairs.values())

    def listed(self):
        """Every shoe/store pair found, by the plain list or by brand."""
        rows, seen = [], set()
        for r in read(self.data / "listing.csv.gz") + read(self.data / "filled.csv.gz"):
            key = r["store_id"], r["product_id"]
            if key not in seen:
                seen.add(key)
                rows.append(r)
        return rows

    # ---- fill ----
    def fill(self):
        """Adding a brand filter to the store filter makes the site return nothing, so the extra
        passes use views that do work with the store filter: sub-categories and sort order."""
        have = collections.defaultdict(dict)
        for r in self.listed():
            have[int(r["store_id"])][r["product_id"]] = r
        paths = [p for p in json.loads((ROOT / "config/footwear_categories.json").read_text()) if p.count("/") == 3]
        views = [("/c/footwear", None, "lsi")] if "lsi" in self.args.views else []
        views += [(p, None, "pick") for p in paths] if "categories" in self.args.views else []
        views += [("/c/footwear", "newArrival", "pick")] if "newest" in self.args.views else []
        added, report, stopped = read(self.data / "filled.csv.gz"), [], False
        for s in self.stores:
            sid = s["store_id"]
            if not have[sid]:
                continue
            site = self.get(page_url(sid, 1), lambda html: filter_counts(html, "facet_Brand"))

            def parse(n, kind, html):
                meta, products = listing(html)
                if f'"deliveryFilter":"inventory_{kind}:{sid}"' not in html:
                    raise ValueError("store filter missing from reply")
                if n > 1 and meta.get("page") != n - 1:
                    raise ValueError(f"asked for page {n}, got {meta.get('page')}")
                return meta, products

            def page(job):
                (path, order, kind), n = job
                # The site tailors its list to the visitor's location. Without a session each page
                # comes from a different one, so pages overlap and totals disagree.
                return self.get(page_url(sid, n, path, order, kind), lambda html: parse(n, kind, html),
                                sessionId=f"footwear-{self.day}-{sid}", privateSession=True)
            start, detail, errors = len(have[sid]), [], 0
            print(f"store {sid} {s['city']}: starting from {start:,}")
            for view in views:
                label = "lsi" if view[2] == "lsi" else view[1] or view[0].split("/")[-1]
                got, failed, stopped = self.many(page, [(view, 1)])
                pages = max([m.get("nbPages") or 0 for m, _ in got.values()], default=0)
                if not stopped and pages > 1:
                    more, bad, stopped = self.many(page, [(view, n) for n in range(2, pages + 1)])
                    got.update(more), failed.update(bad)
                # Ads ignore the store filter, so only ordinary results count.
                results = [p for _, ps in got.values() for p in ps if not p["sponsored"]]
                shown = {p["product_id"]: p for p in results}
                new = [p for i, p in shown.items() if i not in have[sid]]
                for p in new:
                    have[sid][p["product_id"]] = {"store_id": sid, **p}
                    added.append({"store_id": sid, **p})
                errors += len(failed)
                totals = sorted({m.get("nbHits") or 0 for m, _ in got.values()})
                detail.append({"view": label, "site_totals": totals, "shown": len(shown), "repeats": len(results) - len(shown), "new": len(new),
                               "requests": len(got), "failed_pages": sorted(n for _, n in failed)})
                print(f"  {label:<28} site total {'/'.join(map(str, totals)):>9}  shown {len(shown):>5}  repeats {len(results) - len(shown):>3}  new {len(new):>4}  requests {len(got):>3}  failed {len(failed)}")
                if stopped:
                    break
            ours = collections.Counter((p["brand"] or "").lower() for p in have[sid].values())
            gaps = {b: [n, ours[b.lower()]] for b, n in site.items() if ours[b.lower()] < n}
            short = sum(a - o for a, o in gaps.values())
            report.append({**s, "site_by_brand": sum(site.values()), "before": start, "after": len(have[sid]),
                           "still_short": short, "gaps_site_vs_ours": gaps, "views": detail})
            print(f"  {start:,} -> {len(have[sid]):,} shoes. Site's brand counts add to {sum(site.values()):,}; still short {short}. {errors} failed")
            if stopped:
                print("stopped early; what arrived is saved, so run again to carry on (raise --budget if that was the reason)")
                break
        write(self.data / "filled.csv.gz", added)
        path = self.data / "coverage_by_brand.json"
        kept = [x for x in (json.loads(path.read_text()) if path.exists() else []) if x["store_id"] not in {y["store_id"] for y in report}]
        path.write_text(json.dumps(kept + report, indent=1))
        n = len(self.listed())
        print(f"Counted so far today: ${self.budget.spent:.2f}. 'stock --all' would be {n:,} calls, ${n * WORST_CASE_USD:.2f}")

    # ---- stock ----
    def _stock(self, job):
        sid, product = job
        store = next(s for s in self.stores if s["store_id"] == sid)

        def parse(body):
            rows = store_stock(json.loads(body) if isinstance(body, str) else body)
            if not rows:
                raise ValueError("no sizes in reply")
            return rows
        return self.get(stock_url(product, store), parse)

    def stock(self):
        listed = self.tracked() if self.args.source else self.listed()
        if not listed:
            raise SystemExit("Run 'list' first.")
        if self.args.source:
            want = collections.defaultdict(dict)
            for r in listed:
                want[int(r["store_id"])][r["product_id"]] = r
            print(f"{len(listed):,} shoe/store pairs in the list; at most ${len(listed) * WORST_CASE_USD:.2f}")
        else:
            want = self.pick(listed)
        sizes = collections.Counter(int(r["store_id"]) for r in listed)
        out, summary = [], []
        for s in self.stores:
            sid = s["store_id"]
            if sid not in want:
                continue
            done, failed, stopped = self.many(self._stock, [(sid, p) for p in want[sid]])
            short = [p for (_, p), rows in done.items() if len(rows) < int(want[sid][p]["sku_count"])]
            empty = sum(all(r["store_units"] is None for r in rows) for rows in done.values())
            out += [{"date": self.day, "store_id": sid, "product_id": p, **r} for (_, p), rows in done.items() for r in rows]
            units = sum(r["store_units"] or 0 for rows in done.values() for r in rows)
            summary.append({**s, "listed": sizes[sid], "asked": len(want[sid]), "answered": len(done), "failed": failed and {p: e for (_, p), e in failed.items()},
                            "fewer_sizes_than_listed": short, "listed_but_no_units": empty, "units": units,
                            "every_shoe": len(done) == sizes[sid]})
            print(f"store {sid:>3}: {len(done)}/{len(want[sid])} shoes asked (of {sizes[sid]:,} listed), {units:,} units in store, {empty} listed with no units in store, {len(failed)} failed")
            if stopped:
                print("stopped early; what arrived is saved, so run again to carry on (raise --budget if that was the reason)")
                break
        write(self.data / "stock.csv.gz", out)
        (self.data / "stock_summary.json").write_text(json.dumps(summary, indent=1))
        print(f"Counted so far today: ${self.budget.spent:.2f}")

    # ---- sizes ----
    def sizes(self):
        """The stock call gives item numbers, not sizes. A product page names all of a shoe's sizes and
        colors at once, for every store, so one page per shoe is enough."""
        main = {(r["store_id"], r["product_id"]) for r in read(self.data / "listing.csv.gz")}
        path, stock = self.data / "sizes.csv.gz", [r for r in read(self.data / "stock.csv.gz") if (r["store_id"], r["product_id"]) in main]
        if not stock:
            raise SystemExit("Run 'list' and 'stock' first.")
        owner = {r["item_id"]: r["product_id"] for r in stock}
        names = {r["item_id"]: {k: r[k] for k in ("size", "width", "color")} for r in read(path)}
        if not names:   # category pages we already have name a few
            for f in (ROOT / "raw" / self.day / "cache").glob("*.gz"):
                with gzip.open(f, "rt") as h:
                    text = h.read()
                if "definingAttributes" in text:
                    names.update({i: v for i, v in listing_sizes(json.loads(text)["data"]).items() if i in owner})
        shoes = {r["product_id"]: r for r in self.listed() if is_shoe(r["name"], r["brand"])}
        units, unnamed = collections.Counter(), set()
        for r in stock:
            if r["store_units"] and r["product_id"] in shoes:
                units[r["product_id"]] += int(r["store_units"])
                if r["item_id"] not in names:
                    unnamed.add(r["product_id"])
        jobs = [p for p, _ in units.most_common(self.args.top) if p in unnamed]
        print(f"{len(jobs):,} of the top {self.args.top:,} shoes still need size names; at most ${len(jobs) * WORST_CASE_USD:.2f}", flush=True)

        def page(product):
            def parse(html):
                found = product_sizes(html, product)
                if not found:
                    raise ValueError("no sizes for this shoe on its page")
                return found
            return self.get(SITE + shoes[product]["url"], parse)
        done, failed, stopped = self.many(page, jobs[:1])   # try one before paying for the rest
        if done:
            more, bad, stopped = self.many(page, jobs[1:])
            done.update(more), failed.update(bad)
        elif jobs:
            print("the first page did not work, so the rest were not requested")
        for found in done.values():
            names.update({i: v for i, v in found.items() if i in owner})
        write(path, [{"product_id": owner[i], "item_id": i, **names[i]} for i in sorted(names) if i in owner])
        self.by_size(stock, names)
        total = sum(units.values())
        named = sum(int(r["store_units"]) for r in stock if r["store_units"] and r["product_id"] in shoes and r["item_id"] in names)
        print(f"{len(done):,} pages read, {len(failed)} failed{', stopped early; run again to carry on' if stopped else ''}. "
              f"Size known for {named:,} of {total:,} units ({named / total if total else 0:.0%}). Counted that day: ${self.budget.spent:.2f}")
        for p, e in list(failed.items())[:5]:
            print(f"  {p} {shoes[p]['name']}: {e}")

    def by_size(self, stock, names):
        """What is on the shelf, readable without looking anything up. Blank size = not known yet."""
        info = {r["product_id"]: r for r in self.listed()}
        city = {str(s["store_id"]): f"{s['city']}, {s['state']}" for s in json.loads((ROOT / "config/stores.json").read_text())}
        blank = {"size": "", "width": "", "color": ""}
        write(self.data / "stock_by_size.csv.gz", [
            {"store_id": r["store_id"], "store": city.get(r["store_id"], ""), "brand": info[r["product_id"]]["brand"], "shoe": info[r["product_id"]]["name"],
             **names.get(r["item_id"], blank), "units": r["store_units"], "product_id": r["product_id"], "item_id": r["item_id"]}
            for r in stock if int(r["store_units"] or 0) and r["product_id"] in info and is_shoe(info[r["product_id"]]["name"], info[r["product_id"]]["brand"])])

    def audit(self):
        """Ask for units on shoes a store did NOT list. 'likely' ones are sold at most of the
        other stores; 'random' ones are any other shoe we know about."""
        have = collections.defaultdict(set)
        for r in self.listed():
            have[int(r["store_id"])].add(r["product_id"])
        shops = collections.Counter(p for v in have.values() for p in v)
        rng, group = random.Random(self.day), {}
        for sid in (s["store_id"] for s in self.stores if have[s["store_id"]]):
            absent = sorted(p for p in shops if p not in have[sid])
            likely = [p for p in absent if shops[p] >= 0.8 * len(have)]
            for name, pool in (("likely", likely), ("random", [p for p in absent if p not in set(likely)])):
                group.update({(sid, p): name for p in rng.sample(pool, min(self.args.sample, len(pool)))})
        done, failed, stopped = self.many(self._stock, list(group))
        result = {}
        for name in ("likely", "random"):
            asked = [j for j in done if group[j] == name]
            hit = [j for j in asked if any(x["store_units"] for x in done[j])]
            result[name] = {"checked": len(asked), "had_units": hit}
            print(f"{name}: checked {len(asked)} shoes their store did not list, {len(hit)} had units in store anyway")
        (self.data / "audit.json").write_text(json.dumps({**result, "failed": len(failed)}, indent=1))
        print(f"{len(failed)} failed{', budget reached' if stopped else ''}. Counted so far today: ${self.budget.spent:.2f}")

    def hidden(self):
        """Ask a store about every shoe that at least --listed-at stores list and it does not."""
        listed, where, info = self.listed(), collections.defaultdict(set), {}
        for r in listed:
            where[r["product_id"]].add(int(r["store_id"]))
            info[r["product_id"]] = r
        jobs = [(s["store_id"], p) for p, v in sorted(where.items()) if len(v) >= self.args.listed_at
                for s in self.stores if s["store_id"] not in v]
        print(f"{len(jobs):,} shoes listed at {self.args.listed_at} or more stores but not at this one; at most ${len(jobs) * WORST_CASE_USD:.2f}")
        done, failed, stopped = self.many(self._stock, jobs)
        units = {j: sum(r["store_units"] or 0 for r in rows) for j, rows in done.items()}
        write(self.data / "hidden.csv.gz", [{"store_id": s, "product_id": p, "name": info[p]["name"], "brand": info[p]["brand"],
              "listed_at": len(where[p]), "store_units": units[s, p]} for s, p in sorted(done)])
        write(self.data / "hidden_stock.csv.gz", [{"date": self.day, "store_id": s, "product_id": p, **r} for s, p in sorted(done) for r in done[s, p]])
        for s in self.stores:
            mine = [units[j] for j in done if j[0] == s["store_id"]]
            print(f"  {s['city']:<12} {sum(u > 0 for u in mine):>3} of {len(mine):>3} had units in store, {sum(mine):>5,} units")
        found = sum(u > 0 for u in units.values())
        print(f"{found:,} of {len(done):,} hidden shoes had units in store, {sum(units.values()):,} units. {len(failed)} failed{', stopped early; run again to carry on' if stopped else ''}. Counted that day: ${self.budget.spent:.2f}")

    # ---- offline ----
    def plan(self):
        """What a daily count would cost if it only followed the shoes holding most of the stock. No accessories."""
        main = {(r["store_id"], r["product_id"]) for r in read(self.data / "listing.csv.gz") if is_shoe(r["name"], r["brand"])}
        units, shops = collections.Counter(), collections.Counter(p for _, p in main)
        for r in read(self.data / "stock.csv.gz"):
            if (r["store_id"], r["product_id"]) in main:
                units[r["product_id"]] += int(r["store_units"] or 0)
        total, held, calls, rows = sum(units.values()), 0, 0, []
        marks = [0.5, 0.8, 0.9, 1]
        for n, (p, u) in enumerate(units.most_common(), 1):
            held, calls = held + u, calls + shops[p]
            while marks and (n == len(units) if marks[0] == 1 else held >= marks[0] * total):
                rows.append({"share_of_units": marks.pop(0), "shoes": n, "calls_per_day": calls, "usd_per_day": round(calls * WORST_CASE_USD, 2)})
                print(f"{rows[-1]['share_of_units']:>4.0%} of units: top {n:,} shoes, {calls:,} calls, ${rows[-1]['usd_per_day']:.2f} a day")
        (self.data / "daily_plan.json").write_text(json.dumps(rows, indent=1))

    def report(self):
        rows = self.listed()
        shops, info = collections.defaultdict(set), {}
        for r in rows:
            shops[r["product_id"]].add(r["store_id"])
            info[r["product_id"]] = r
        n = len({r["store_id"] for r in rows})
        spread = collections.Counter(len(v) for v in shops.values())
        print(f"{len(shops):,} different shoes across {n} stores")
        for k in sorted(spread):
            print(f"  in {k:>2} store{'s' if k > 1 else ' '}: {spread[k]:,}")
        write(self.data / "overlap.csv.gz", [{"product_id": p, "name": info[p]["name"], "stores": len(v),
              "store_ids": " ".join(sorted(v, key=int))} for p, v in sorted(shops.items(), key=lambda x: (len(x[1]), x[0]))])

    def compare(self):
        def load(day):
            path = ROOT / "data" / day / "stock.csv.gz"
            return {(r["store_id"], r["product_id"], r["item_id"]): int(r["store_units"]) if r["store_units"] else None for r in read(path)}
        a, b = load(self.args.days[0]), load(self.args.days[1])
        rows = [{"store_id": k[0], "product_id": k[1], "item_id": k[2], "before": a[k], "after": b[k],
                 "change": None if None in (a[k], b[k]) else b[k] - a[k]} for k in sorted(a.keys() & b.keys()) if a[k] != b[k]]
        write(ROOT / "data" / self.args.days[1] / f"change_since_{self.args.days[0]}.csv.gz", rows)
        known = [r["change"] for r in rows if r["change"] is not None]
        print(f"Sizes seen both days: {len(a.keys() & b.keys()):,}")
        print(f"Units down: {-sum(c for c in known if c < 0):,} (rough guide to sales)   units up: {sum(c for c in known if c > 0):,} (deliveries, returns)")
        # Most sizes have 1 or 2 units, so a sale often leaves a blank rather than a lower number.
        gone = [r["before"] for r in rows if r["after"] is None]
        came = [r["after"] for r in rows if r["before"] is None]
        print(f"Went blank: {len(gone):,} sizes that had {sum(gone):,} units (sold, if blank means sold out)")
        print(f"Came back from blank: {len(came):,} sizes, now {sum(came):,} units")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["list", "fill", "audit", "stock", "sizes", "hidden", "report", "plan", "compare"])
    p.add_argument("days", nargs="*")
    p.add_argument("--budget", type=float, default=1.20)
    p.add_argument("--stores", type=int, default=None, help="only the first N stores")
    p.add_argument("--only", type=int, nargs="+", help="only these store numbers")
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--gap", type=float, help="seconds between requests (default 2 for fill, 1 otherwise)")
    p.add_argument("--views", default="lsi", help="fill: which extra passes to make")
    p.add_argument("--shared", type=int, default=120, help="stock: shoes sold at every store, asked at all of them")
    p.add_argument("--own", type=int, default=30, help="stock: other shoes per store, picked at random")
    p.add_argument("--all", action="store_true", help="stock: every listed shoe")
    p.add_argument("--main", action="store_true", help="stock: the sample plus every shoe on each store's main (pickup) list")
    p.add_argument("--from", dest="source", help="stock: count exactly the store_id and product_id pairs in this file")
    p.add_argument("--top", type=int, default=423, help="sizes: how many of the most-stocked shoes to name")
    p.add_argument("--listed-at", type=int, default=9, help="hidden: ask about shoes this many stores list")
    p.add_argument("--sample", type=int, default=3, help="audit: shoes per store in each of the two groups")
    p.add_argument("--date", default=dt.date.today().isoformat())
    args = p.parse_args(argv)
    getattr(Run(args), args.command)()


if __name__ == "__main__":
    main()
