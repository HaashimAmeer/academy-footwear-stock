"""Hard spending limit. Every attempt is counted at the dearest plain-fetch price before it is
sent. One String could not complete is recounted at the small rate it charges for those, and one
that never left this computer is handed back. Timeouts stay counted in full."""
import json, threading

WORST_CASE_USD = 0.0024   # String premium fetch, Free/Starter plan, per request
REFUSED_USD = 0.00025       # what String charged for each request the site refused, from /v1/usage


class BudgetReached(Exception):
    pass


class Budget:
    def __init__(self, limit_usd, path=None):
        self.limit, self.path, self.lock = limit_usd, path, threading.Lock()
        saved = json.loads(path.read_text()) if path and path.exists() else {}
        self.attempts, self.refused = saved.get("attempts", 0), saved.get("refused", 0)

    @property
    def spent(self):
        return self.attempts * WORST_CASE_USD + self.refused * REFUSED_USD

    def take(self):
        with self.lock:
            if self.spent + WORST_CASE_USD > self.limit + 1e-9:
                raise BudgetReached(f"stopped at ${self.spent:.2f} of ${self.limit:.2f}")
            self.attempts += 1
            self._save()

    def refund(self, refused=False):
        with self.lock:
            self.attempts -= 1
            self.refused += refused
            self._save()

    def _save(self):
        if self.path:
            self.path.write_text(json.dumps({"attempts": self.attempts, "refused": self.refused, "worst_case_usd": round(self.spent, 4)}))
