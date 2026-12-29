import contextlib, io, json, pathlib, re, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import collect
from academy import client


def html(store, page, products, total, pages, flt=True, brands=None):
    return ('{"searchMetadata":' + json.dumps({"page": page - 1, "nbHits": total, "nbPages": pages}) + ',"products":' + json.dumps(products)
            + ',"filters":' + json.dumps([{"facetValue": "facet_Brand", "data": [{"title": b, "count": n} for b, n in (brands or {}).items()]}])
            + (f',"x":[{{"deliveryFilter":"inventory_pick:{store}"}}]' if flt else "") + "}")


def prod(i, ad=False):
    return {"parentPartNumber": str(i), "facet_Brand": "Nike", "name": "Shoe", "skuIds": "['1', '2']", **({"isSponsoredProductAd": True} if ad else {})}


class Collect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.tmp.name)
        (self.root / "config").mkdir()
        (self.root / "config/stores.json").write_text(json.dumps([{"store_id": 33, "state": "TX", "city": "Katy"}, {"store_id": 7, "state": "TX", "city": "X"}]))
        (self.root / "config/footwear_categories.json").write_text(json.dumps(["/c/footwear", "/c/footwear/boots", "/c/footwear/boots/work-boots"]))
        self.old = collect.ROOT, client.Client._post; collect.ROOT = self.root
        self.owner = None; self.sessions = []; self.calls, self.total, self.flt, self.units, self.newest = [], 4, True, 3, [[1, 2, 5], [6, 7]]
        me = self

        def post(_, payload):
            url = payload["url"]; me.calls.append(url); me.sessions.append(payload.get("sessionId"))
            if "/c/footwear" in url:
                store = re.search("storeid=(\\d+)", url)[1]; page = int((re.search(r"page_(\d+)", url) or [0, 1])[1])
                if "inventory_lsi" in url:
                    body = html(store, page, [prod(1), prod(5), prod(8)], 3, 1).replace("inventory_pick", "inventory_lsi" if me.flt else "x")
                elif "orderBy=newArrival" in url:
                    body = html(store, page, [prod(i) for i in me.newest[page - 1]] + [prod(77, True)], 5, 2)
                elif "/c/footwear/boots" in url:
                    body = html(store, page, [prod(1), prod(5)], 2, 1)
                else:
                    body = html(store, page, [prod(1), prod(2), prod(9, True)] if page == 1 else [prod(3), prod(4), {"targetURL": "x"}], me.total, 2, me.flt, {"Nike": 8})
            elif "/p/" in url:
                body = '{"sKUs":' + json.dumps([{"itemId": str(i), "parentPartNumber": me.owner or url.split("/p/")[1], "defining_attribute": [{"name": "Shoe Size", "value": str(8 + i)}, {"name": "Shoe Width", "value": "None"}, {"name": "Color", "value": "Black"}]} for i in (1, 2)]) + "}"
            else:
                body = json.dumps({"online": {str(i): {"partNumber": str(i), "skuId": str(i), "availableQuantity": "1.0", "inventoryStatus": "IN_STOCK",
                        "deliveryMessage": {"storeDeliveryMessage": {"key": "AVAILABLE", "storeInvType": "BOPIS", **({"availableQuantity": f"{me.units}.0"} if i == 1 else {})}}} for i in (1, 2)}})
            return {"statusCode": 200, "data": body}
        client.Client._post = post
        import os; os.environ["STRING_API_KEY"] = "test"

    def tearDown(self):
        collect.ROOT, client.Client._post = self.old; self.tmp.cleanup()

    def go(self, *a):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            collect.main([*a, "--gap", "0", *([] if "--date" in a else ["--date", "2026-01-01"])])
        return out.getvalue()

    def test_full_run_restart_and_compare(self):
        out = self.go("list"); self.assertEqual(out.count(" complete"), 2); self.assertIn("10 shoe/store pairs, 5 different", out)
        n = len(self.calls); self.assertIn("5/5 shoes asked (of 5 listed), 15 units in store", self.go("stock")); self.assertEqual(len(self.calls), n + 10)
        self.go("stock"); self.assertEqual(len(self.calls), n + 10)
        self.assertIn("in  2 stores: 5", self.go("report")); self.assertIn("likely: checked 0", self.go("audit"))
        self.units = 1; self.go("list", "--date", "2026-01-02"); self.go("stock", "--date", "2026-01-02")
        self.assertIn("Units down: 20", self.go("compare", "2026-01-01", "2026-01-02"))

    def test_sample_is_shared_and_repeatable(self):
        self.go("list"); n = len(self.calls)
        out = self.go("stock", "--shared", "2", "--own", "1"); self.assertIn("2/2 shoes asked (of 5 listed)", out)
        asked = [re.findall(r"productPartNumber=(\d+)&storeId=(\d+)", u)[0] for u in self.calls[n:]]
        by = {s: {p for p, x in asked if x == s} for s in ("33", "7")}
        self.assertGreaterEqual(len(by["33"] & by["7"]), 2)
        self.go("stock", "--shared", "2", "--own", "1"); self.assertEqual(len(self.calls), n + 4)
        self.go("stock", "--shared", "4"); self.assertEqual(len(self.calls), n + 8)  # pays only for the 2 extra shoes

    def test_main_adds_the_rest_of_the_main_list_but_not_the_second(self):
        self.go("list"); self.go("fill"); self.go("stock", "--shared", "1", "--own", "0"); n = len(self.calls)
        self.assertIn("5/5 shoes asked (of 7 listed)", self.go("stock", "--shared", "1", "--own", "0", "--main"))
        asked = [re.findall(r"productPartNumber=(\d+)", u)[0] for u in self.calls[n:]]
        self.assertEqual(len(asked), 8); self.assertNotIn("8", asked)

    def test_hidden_asks_only_the_store_that_does_not_list_it(self):
        self.go("list")
        path = self.root / "data/2026-01-01/listing.csv.gz"
        collect.write(path, [r for r in collect.read(path) if (r["store_id"], r["product_id"]) not in {("7", "3"), ("7", "4"), ("33", "4")}])
        n = len(self.calls); out = self.go("hidden", "--listed-at", "1")
        self.assertIn("1 of 1 hidden shoes had units in store, 3 units", out); self.assertEqual(len(self.calls), n + 1)

    def test_plan_ends_with_every_shoe(self):
        self.go("list"); self.go("stock", "--main"); n = len(self.calls)
        self.assertIn("100% of units: top 5 shoes, 10 calls", self.go("plan")); self.assertEqual(len(self.calls), n)

    def test_stock_from_a_list_asks_exactly_that_list(self):
        path = self.root / "track.csv"; path.write_text("\ufeffstore_id,store,product_id\n33,\"Katy, TX\",5\n7,X,6\n7,X,6\n")
        self.assertIn("2 shoe/store pairs", self.go("stock", "--from", str(path)))
        self.assertEqual({re.findall(r"productPartNumber=(\d+)&storeId=(\d+)", u)[0] for u in self.calls}, {("5", "33"), ("6", "7")})
        first = self.root / "data/2026-01-01/stock.csv.gz"; self.units = 1; n = len(self.calls)
        self.go("stock", "--from", str(first), "--date", "2026-01-02"); self.assertEqual(len(self.calls), n + 2)
        self.assertIn("Units down: 4", self.go("compare", "2026-01-01", "2026-01-02"))
        with self.assertRaises(SystemExit): self.go("stock", "--from", "missing.csv")

    def test_sizes_are_named_and_a_wrong_page_stops_after_one(self):
        self.go("list"); self.go("stock", "--main")
        path = self.root / "data/2026-01-01/listing.csv.gz"; collect.write(path, [{**r, "url": f"/p/{r['product_id']}"} for r in collect.read(path)])
        self.owner = "other"; n = len(self.calls); self.assertIn("first page did not work", self.go("sizes")); self.assertEqual(len(self.calls), n + 1)
        self.owner = None; self.go("sizes")
        rows = collect.read(self.root / "data/2026-01-01/stock_by_size.csv.gz"); self.assertEqual({(r["shoe"], r["size"], r["width"], r["color"], r["units"]) for r in rows}, {("Shoe", "9", "", "Black", "3")})

    def test_audit_catches_a_hidden_shoe(self):
        self.go("list")
        path = self.root / "data/2026-01-01/listing.csv.gz"
        collect.write(path, [r for r in collect.read(path) if (r["store_id"], r["product_id"]) != ("7", "3")])
        self.assertIn("random: checked 1 shoes their store did not list, 1 had units in store anyway", self.go("audit"))

    def test_fill_adds_only_real_results(self):
        self.go("list"); n = len(self.calls); out = self.go("fill", "--views", "categories,newest")
        self.assertIn("5 -> 8 shoes", out); self.assertIn("still short 0", out); self.assertEqual(len(self.calls), n + 6)
        self.assertIn("16 calls", out); self.assertIn("8 different shoes", self.go("report"))
        self.go("fill", "--views", "categories,newest"); self.assertEqual(len(self.calls), n + 6)

    def test_fill_from_second_list_keeps_earlier_finds(self):
        self.go("list"); self.go("fill", "--views", "categories"); self.assertIn("6 -> 7 shoes", self.go("fill"))
        self.assertIn("7 different shoes", self.go("report"))

    def test_fill_keeps_one_visitor_per_store(self):
        self.go("list"); n = len(self.calls); self.go("fill")
        self.assertEqual(set(self.sessions[n:]), {"footwear-2026-01-01-33", "footwear-2026-01-01-7"})
        self.go("fill", "--only", "7")
        kept = json.loads((self.root / "data/2026-01-01/coverage_by_brand.json").read_text())
        self.assertEqual({x["store_id"] for x in kept}, {33, 7})

    def test_fill_one_view_reports_what_is_still_missing(self):
        self.go("list"); self.assertIn("still short 2", self.go("fill", "--views", "categories"))

    def test_short_listing_is_flagged(self):
        self.total = 50; self.assertEqual(self.go("list").count("INCOMPLETE"), 2)

    def test_lost_store_filter_is_rejected(self):
        self.flt = False; self.assertIn("store filter missing", self.go("list"))
        self.flt = True; self.assertEqual(self.go("list").count(" complete"), 2)

    def test_budget_stops_the_run(self):
        self.go("list"); self.assertIn("stopped early", self.go("stock", "--budget", "0.024")); self.assertLessEqual(len(self.calls), 10)


if __name__ == "__main__":
    unittest.main()
