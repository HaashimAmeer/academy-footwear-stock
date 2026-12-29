#!/usr/bin/env python3
"""Credit left on the String account."""
import json, urllib.request
from academy.client import api_key


def main():
    req = urllib.request.Request("https://request.usestring.ai/v1/account/balance", headers={"Authorization": f"Bearer {api_key()}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        print(json.dumps(json.load(r), indent=1))


if __name__ == "__main__":
    main()
