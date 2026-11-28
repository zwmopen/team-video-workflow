#!/usr/bin/env python3
"""Read Cloudflare account telemetry and signal a daily budget threshold."""
import argparse
from datetime import datetime, timezone
import json
import os
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, required=True, help="Confirmed account daily event budget")
    parser.add_argument("--threshold", type=float, default=0.75)
    args = parser.parse_args()
    if args.limit < 1 or not 0 < args.threshold <= 1:
        parser.error("invalid limit or threshold")
    account = os.getenv("CF_OBSERVABILITY_ACCOUNT_ID", "")
    token = os.getenv("CF_OBSERVABILITY_READ_TOKEN", "")
    if not re.fullmatch(r"[a-fA-F0-9]{32}", account) or not token:
        parser.error("set CF_OBSERVABILITY_ACCOUNT_ID and CF_OBSERVABILITY_READ_TOKEN")
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    query = urlencode({"from": int(start.timestamp() * 1000), "to": int(now.timestamp() * 1000), "tz": "UTC"})
    endpoint = f"https://api.cloudflare.com/client/v4/accounts/{account}/workers/observability/usage?{query}"
    req = Request(endpoint, headers={"Authorization": "Bearer " + token})
    with urlopen(req, timeout=15) as response:
        payload = json.load(response)
    result = payload.get("result") if payload.get("success") else None
    if not isinstance(result, dict) or not isinstance(result.get("events"), int):
        raise SystemExit("Cloudflare usage response has no confirmed event count")
    used = result["events"]
    services = {}
    for item in result.get("breakdown", []):
        name = item.get("service") or "(unknown)"
        services[name] = services.get(name, 0) + item["count"]
    print(json.dumps({
        "windowStartUtc": start.isoformat(), "checkedAtUtc": now.isoformat(),
        "events": used, "limit": args.limit, "ratio": round(used / args.limit, 4),
        "threshold": args.threshold, "services": services,
    }, ensure_ascii=False))
    return 2 if used >= args.limit * args.threshold else 0


if __name__ == "__main__":
    raise SystemExit(main())