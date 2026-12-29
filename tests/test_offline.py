import http.server, importlib, json, os, pathlib, sys, tempfile, threading, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from build_page import size_order
from academy.kinds import is_shoe
from academy import budget, client, parse

SKUS = [{"itemId": "1", "inventory_pick": ["33", "007"], "name": 'a "b"'}, {"itemId": "2", "inventory_pick": []}]


def item(pn, qty=None, key="NOT AVAILABLE", online="5.0", kind="BOPIS"):
    store = {"key": key, "storeInvType": kind}
    if qty is not None:
        store["availableQuantity"] = qty
    return {"partNumber": pn, "availableQuantity": online, "inventoryStatus": "IN_STOCK",
            "deliveryMessage": {"storeDeliveryMessage": store, "onlineDeliveryMessage": {"availableQuantity": online}}}


class Parse(unittest.TestCase):
    def test_skus_plain_and_escaped(self):
        plain = "<script>window.X={" + '"sKUs":' + json.dumps(SKUS) + "}</script>"
        escaped = "<script>JSON.parse(" + json.dumps(json.dumps({"sKUs": SKUS}, separators=(",", ":"))) + ")</script>"
        for html in (plain, escaped):
            self.assertEqual([s["itemId"] for s in parse.page_skus(html)], ["1", "2"])
        self.assertEqual(parse.listed_stores(SKUS[0]), {33, 7})

    def test_store_numbers(self):
        self.assertEqual({parse.store_number(x) for x in ("0033", "033", 33, "store-33", "store-0033")}, {33})

    def test_missing_units_stay_unknown(self):
        rows = {r["item_id"]: r for r in parse.store_stock({"online": {"a": item("a", "12.0", "AVAILABLE"), "b": item("b")}})}
        self.assertEqual(rows["a"]["store_units"], 12)
        self.assertIsNone(rows["b"]["store_units"])
        self.assertEqual(rows["b"]["online_units"], 5)


    def test_ship_to_store_pool_is_not_store_stock(self):
        row, = parse.store_stock({"a": item("a", "356.0", "AVAILABLE", kind="STS")})
        self.assertEqual((row["store_units"], row["ship_to_store_units"]), (None, 356))

    def test_in_store_only_stock_counts(self):
        row, = parse.store_stock({"a": item("a", "2.0", "AVAILABLE_IN_STORE", kind="LSI")})
        self.assertEqual((row["store_units"], row["ship_to_store_units"]), (2, None))

    def test_sizes_sort_the_way_a_shop_would(self):
        order = lambda name, sizes: sorted(sizes, key=size_order(name))
        self.assertEqual(order("Nike Kids' Preschool Shoes", ["1", "13", "2.5", "10.5"]), ["10.5", "13", "1", "2.5"])
        self.assertEqual(order("Ariat Men's Cowboy Boots", ["10", "7.5", "9"]), ["7.5", "9", "10"])
        self.assertEqual(order("Slippers", ["X Large", "Small", "Medium (2/3)"]), ["Small", "Medium (2/3)", "X Large"])

    def test_accessories_are_not_shoes(self):
        for name, brand in [("Crocs Bluey Jibbitz 5-Pack", "Crocs"), ("Ariat Men's Work Crew Socks 2 Pack", "Ariat"), ("Sof Sole Boot Flat Premium Laces", "Sof Sole"), ("Powerstep Low Arch Shoe Insoles", "")]:
            self.assertFalse(is_shoe(name, brand), name)
        for name, brand in [("O'Rageous Aqua Sock II Water Shoes", "O'Rageous"), ("Converse Leopard Laces High Top Shoes", "Converse"), ("Nike Adults' Zoom Rival Sprint Track Spikes", "Nike"), ("HEYDUDE Wally Stretch Sox Shoes", "HEYDUDE")]:
            self.assertTrue(is_shoe(name, brand), name)


class Http(unittest.TestCase):
    def run_with(self, replies, **kw):
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                status, body = replies[min(len(seen), len(replies)) - 1]
                self.send_response(status); self.send_header("Retry-After", "0"); self.end_headers()
                self.wfile.write(json.dumps(body).encode())
            def log_message(self, *a): pass

        server = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        old, client.ENDPOINT = client.ENDPOINT, f"http://127.0.0.1:{server.server_port}"
        try:
            return client.Client(key="k", **kw).fetch("https://x"), seen
        finally:
            client.ENDPOINT = old; server.shutdown(); server.server_close()

    def test_retries_rate_limit_and_leaves_captchas_unsolved(self):
        envelope, seen = self.run_with([(429, {}), (200, {"statusCode": 200, "data": "ok"})])
        self.assertEqual((envelope["data"], len(seen), seen[0]["solveCaptcha"]), ("ok", 2, False))

    def test_offline_stops_at_once_and_is_not_counted(self):
        import socket, urllib.error
        class Down(client.Client):
            tried = 0
            def _post(self, payload):
                Down.tried += 1
                raise urllib.error.URLError(socket.gaierror(8, "not known"))
        b = budget.Budget(1)
        with self.assertRaises(client.Offline):
            Down(key="k", budget=b).fetch("https://x")
        self.assertEqual((Down.tried, b.attempts), (1, 0))

    def test_refused_requests_cost_the_small_rate(self):
        b = budget.Budget(1)
        self.run_with([(502, {}), (200, {"statusCode": 200, "data": "ok"})], budget=b)
        self.assertEqual((b.attempts, b.refused), (1, 1))
        self.assertAlmostEqual(b.spent, 0.0024 + 0.00025)

    def test_stops_when_the_site_keeps_refusing(self):
        with self.assertRaises(client.Refusing):
            self.run_with([(502, {})], tries=20)

    def test_gap_spaces_requests(self):
        import time
        c, start = client.Client(key="k", gap=0.05), time.time()
        for _ in range(4):
            c._wait_turn()
        self.assertGreaterEqual(time.time() - start, 0.14)

    def test_block_pages_and_empty_200_raise(self):
        for bad in ({"statusCode": 200, "data": ""}, {"statusCode": 403, "data": "x"},
                    {"statusCode": 200, "data": "<title>Access Denied</title>"},
                    {"statusCode": 200, "data": "x", "finalUrl": "https://www.academy.com/captcha/a"}):
            with self.assertRaises(client.Blocked):
                self.run_with([(200, bad)], tries=1)

    def test_cache_pays_once_and_budget_stops(self):
        ok = [(200, {"statusCode": 200, "data": "ok"})]
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            b = budget.Budget(budget.WORST_CASE_USD, d / "spend.json")
            self.assertEqual(len(self.run_with(ok, budget=b, cache=d / "c")[1]), 1)
            self.assertEqual(len(self.run_with(ok, budget=b, cache=d / "c")[1]), 0)
            restarted = budget.Budget(budget.WORST_CASE_USD, d / "spend.json")
            with self.assertRaises(budget.BudgetReached):
                self.run_with(ok, budget=restarted)


if __name__ == "__main__":
    unittest.main()
