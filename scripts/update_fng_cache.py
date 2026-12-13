#!/usr/bin/env python3
"""
Update FNG history cache from alternative.me.

Writes /root/trading/DevAntsa_Lab/live_trading/data/fng_history.csv
in (date, fng) format. CB49_v14 reads this file as its regime gate; if
stale, CB49 forward-fills the last known value and gates on outdated data.

Cron: 0 2 * * *  (daily 02:00 UTC — FNG publishes ~01:00 UTC)
"""

import csv
import datetime as dt
import os
import sys
from pathlib import Path

import requests


FNG_API = "https://api.alternative.me/fng/?limit=0&format=json"
OUT_PATH = Path("/root/trading/DevAntsa_Lab/live_trading/data/fng_history.csv")


def fetch_history() -> list:
    """Return list of (date_str, fng_int) tuples sorted ascending."""
    resp = requests.get(FNG_API, timeout=20)
    resp.raise_for_status()
    rows = resp.json().get("data", [])
    out = []
    for r in rows:
        ts = int(r["timestamp"])
        date = dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).strftime("%Y-%m-%d")
        out.append((date, int(r["value"])))
    out.sort(key=lambda x: x[0])
    return out


def write_csv(rows: list, path: Path) -> None:
    tmp = path.with_suffix(".csv.tmp")
    with tmp.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "fng"])
        w.writerows(rows)
    tmp.replace(path)  # atomic rename


def main() -> int:
    try:
        rows = fetch_history()
    except Exception as e:
        print(f"FNG fetch failed: {e}", file=sys.stderr)
        return 1
    if len(rows) < 100:
        print(f"FNG fetch returned only {len(rows)} rows — refusing to overwrite", file=sys.stderr)
        return 2
    write_csv(rows, OUT_PATH)
    latest = rows[-1]
    print(f"FNG cache updated: {len(rows)} rows, latest {latest[0]} = {latest[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
