"""Thin client for String's POST /v1/fetch. Standard library only."""
import errno, gzip, hashlib, json, os, pathlib, socket, threading, time, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENDPOINT = os.environ.get("STRING_ENDPOINT", "https://request.usestring.ai/v1/fetch")


class Blocked(Exception):
    """The site refused the request. Never record this as 'out of stock'."""


class Stop(Exception):
    """No point carrying on with this run."""


class Offline(Stop):
    """This computer has no connection."""


class Refusing(Stop):
    """The site is turning everything away. Leave it alone for a while."""


REFUSALS_BEFORE_STOPPING = 6


def is_offline(error):
    reason = getattr(error, "reason", error)
    return isinstance(reason, socket.gaierror) or getattr(reason, "errno", None) in (
        errno.ENETUNREACH, errno.ENETDOWN, errno.EHOSTUNREACH)


def api_key():
    key = os.environ.get("STRING_API_KEY", "")
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("STRING_API_KEY="):
                key = line.split("=", 1)[1].strip().strip("\"'")
    if not key:
        raise SystemExit("Set STRING_API_KEY in .env (see README.md).")
    return key


def check_blocked(envelope):
    status, final = envelope.get("statusCode"), envelope.get("finalUrl") or ""
    body = envelope.get("data")
    head = body[:3000] if isinstance(body, str) else ""
    if "/captcha/" in final or "/captcha/" in head or "<title>Access Denied" in head:
        raise Blocked(f"challenge or denial page (status {status})")
    if status != 200:
        raise Blocked(f"site returned {status}")
    if body in (None, "", {}, []):
        raise Blocked("empty 200")


class Client:
    def __init__(self, key=None, solve_captcha=False, tries=3, ledger=None,
                 budget=None, cache=None, gap=0):
        self.key, self.solve, self.tries = key or api_key(), solve_captcha, tries
        self.ledger, self.lock = ledger, threading.Lock()
        self.budget, self.cache = budget, cache
        self.gap, self.next_start, self.refusals = gap, 0.0, 0

    def _post(self, payload):
        req = urllib.request.Request(
            ENDPOINT, json.dumps(payload).encode(),
            {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as r:
            return json.load(r)

    def _payload(self, url, options):
        return {"url": url, "countryCode": "US", "solveCaptcha": self.solve, **options}

    def forget(self, url, **options):
        """Drop a saved reply that turned out to be wrong, so a rerun asks again."""
        saved = self._cache_file(self._payload(url, options))
        if saved:
            saved.unlink(missing_ok=True)

    def _wait_turn(self):
        """Space requests out, however many workers there are."""
        with self.lock:
            now = time.time()
            start = max(now, self.next_start)
            self.next_start = start + self.gap
        time.sleep(start - now)

    def _count_refusal(self):
        with self.lock:
            self.refusals += 1
            if self.refusals >= REFUSALS_BEFORE_STOPPING:
                raise Refusing(f"the site refused {self.refusals} requests in a row; wait a while before trying again")

    def fetch(self, url, **options):
        payload = self._payload(url, options)
        saved = self._cache_file(payload)
        if saved and saved.exists():
            with gzip.open(saved, "rt") as f:
                return json.load(f)
        error = None
        for attempt in range(1, self.tries + 1):
            self._wait_turn()
            if self.refusals >= REFUSALS_BEFORE_STOPPING:
                raise Refusing("the site is refusing requests")
            if self.budget:
                self.budget.take()
            start = time.time()
            try:
                envelope = self._post(payload)
                check_blocked(envelope)
                self._log(url, attempt, start, "ok")
                self.refusals = 0
                if saved:
                    part = saved.with_suffix(f".{threading.get_ident()}.part")
                    with gzip.open(part, "wt") as f:
                        json.dump(envelope, f)
                    part.replace(saved)
                return envelope
            except urllib.error.HTTPError as e:
                if self.budget:
                    self.budget.refund(refused=True)
                error = f"String {e.code}: {e.read()[:300].decode('utf8', 'replace')}"
                self._log(url, attempt, start, error)
                if e.code in (400, 401, 402, 403):
                    break
                if e.code == 502:   # the site turned it away, so ease off rather than push
                    self._count_refusal()
                wait = float(e.headers.get("Retry-After") or (15 * attempt if e.code == 502 else 2 ** attempt))
            except (Blocked, OSError, ValueError) as e:
                error, wait = str(e), 2 ** attempt
                self._log(url, attempt, start, error)
                if is_offline(e):
                    if self.budget:
                        self.budget.refund()   # never reached String
                    raise Offline("no internet connection") from None
            if attempt < self.tries:
                time.sleep(min(wait, 30))
        raise Blocked(error)

    def _cache_file(self, payload):
        """One file per distinct request, so a restart never pays twice."""
        if not self.cache:
            return None
        self.cache.mkdir(parents=True, exist_ok=True)
        name = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24]
        return self.cache / f"{name}.json.gz"

    def _log(self, url, attempt, start, result):
        if self.ledger:
            row = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(start)), "url": url,
                   "attempt": attempt, "seconds": round(time.time() - start, 2), "result": result}
            with self.lock, open(self.ledger, "a") as f:
                f.write(json.dumps(row) + "\n")
