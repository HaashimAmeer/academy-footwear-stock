#!/usr/bin/env python3
"""What String actually charged for academy.com today and yesterday (UTC)."""
import datetime as dt, json, urllib.parse, urllib.request
from academy.client import api_key


def main():
    today = dt.datetime.now(dt.timezone.utc).date()
    q = urllib.parse.urlencode({"start": today - dt.timedelta(days=1), "end": today + dt.timedelta(days=1), "granularity": "day"})
    req = urllib.request.Request("https://request.usestring.ai/v1/usage?" + q, headers={"Authorization": f"Bearer {api_key()}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    print(f"Total spend: ${data['total']['spend']}")
    for d in data.get("domains", []):
        if "academy.com" in d["domain"]:
            print(d["domain"], json.dumps(d.get("billing", {}), indent=1))


if __name__ == "__main__":
    main()
