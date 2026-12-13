"""
Collect funding rates, open interest, and long/short ratio from Bybit V5 API.
Paginate backwards from most recent to 2021-01-01.
Save to CSV files for backtesting.
"""

import requests
import pandas as pd
import time
import os
from datetime import datetime, timezone

BASE_URL = "https://api.bybit.com"
DATA_DIR = os.path.dirname(os.path.abspath(__file__))

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
START_TS = int(datetime(2021, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
END_TS = int(datetime(2026, 3, 1, tzinfo=timezone.utc).timestamp() * 1000)


def fetch_funding_history(symbol, start_ms, end_ms):
    """Fetch funding rate history. Bybit returns max 200 per page, newest first."""
    all_rows = []
    cursor_end = end_ms

    while cursor_end > start_ms:
        params = {
            "category": "linear",
            "symbol": symbol,
            "startTime": start_ms,
            "endTime": cursor_end,
            "limit": 200
        }
        resp = requests.get(f"{BASE_URL}/v5/market/funding/history", params=params, timeout=30)
        data = resp.json()

        if data.get("retCode") != 0:
            print(f"  ERROR funding {symbol}: {data.get('retMsg')}")
            break

        rows = data.get("result", {}).get("list", [])
        if not rows:
            break

        for r in rows:
            all_rows.append({
                "timestamp": pd.to_datetime(int(r["fundingRateTimestamp"]), unit="ms", utc=True),
                "symbol": r["symbol"],
                "fundingRate": float(r["fundingRate"])
            })

        # Move cursor before the oldest row in this batch
        oldest_ts = min(int(r["fundingRateTimestamp"]) for r in rows)
        if oldest_ts >= cursor_end:
            break  # no progress
        cursor_end = oldest_ts - 1

        time.sleep(0.15)  # rate limit

    return all_rows


def fetch_open_interest(symbol, start_ms, end_ms):
    """Fetch open interest history. intervalTime=4h, max 200 per page."""
    all_rows = []
    cursor_end = end_ms

    while cursor_end > start_ms:
        params = {
            "category": "linear",
            "symbol": symbol,
            "intervalTime": "4h",
            "startTime": start_ms,
            "endTime": cursor_end,
            "limit": 200
        }
        resp = requests.get(f"{BASE_URL}/v5/market/open-interest", params=params, timeout=30)
        data = resp.json()

        if data.get("retCode") != 0:
            print(f"  ERROR OI {symbol}: {data.get('retMsg')}")
            break

        rows = data.get("result", {}).get("list", [])
        if not rows:
            break

        for r in rows:
            all_rows.append({
                "timestamp": pd.to_datetime(int(r["timestamp"]), unit="ms", utc=True),
                "symbol": symbol,
                "openInterest": float(r["openInterest"])
            })

        oldest_ts = min(int(r["timestamp"]) for r in rows)
        if oldest_ts >= cursor_end:
            break
        cursor_end = oldest_ts - 1

        time.sleep(0.15)

    return all_rows


def fetch_long_short_ratio(symbol, start_ms, end_ms):
    """Fetch account long/short ratio. period=4h."""
    all_rows = []
    cursor_end = end_ms

    while cursor_end > start_ms:
        params = {
            "category": "linear",
            "symbol": symbol,
            "period": "4h",
            "limit": 200
        }
        resp = requests.get(f"{BASE_URL}/v5/market/account-ratio", params=params, timeout=30)
        data = resp.json()

        if data.get("retCode") != 0:
            print(f"  ERROR LS ratio {symbol}: {data.get('retMsg')} (may not be available)")
            break

        rows = data.get("result", {}).get("list", [])
        if not rows:
            break

        for r in rows:
            ts = int(r["timestamp"])
            if ts < start_ms:
                continue
            all_rows.append({
                "timestamp": pd.to_datetime(ts, unit="ms", utc=True),
                "symbol": symbol,
                "buyRatio": float(r["buyRatio"]),
                "sellRatio": float(r["sellRatio"])
            })

        oldest_ts = min(int(r["timestamp"]) for r in rows)
        if oldest_ts >= cursor_end:
            break
        cursor_end = oldest_ts - 1

        time.sleep(0.15)

    return all_rows


if __name__ == "__main__":
    print("=" * 70)
    print("BYBIT V5 ALT DATA COLLECTOR")
    print(f"Symbols: {SYMBOLS}")
    print(f"Range: 2021-01-01 to 2026-03-01")
    print(f"Output: {DATA_DIR}")
    print("=" * 70)

    # -- FUNDING RATES --
    for sym in SYMBOLS:
        print(f"\n[FUNDING] {sym}...")
        rows = fetch_funding_history(sym, START_TS, END_TS)
        if rows:
            df = pd.DataFrame(rows).sort_values("timestamp").drop_duplicates("timestamp")
            outfile = os.path.join(DATA_DIR, f"funding_{sym}.csv")
            df.to_csv(outfile, index=False)
            print(f"  Saved {len(df)} rows to {outfile}")
            print(f"  Range: {df['timestamp'].iloc[0]} to {df['timestamp'].iloc[-1]}")
        else:
            print(f"  No data returned for {sym}")

    # -- OPEN INTEREST --
    for sym in SYMBOLS:
        print(f"\n[OI] {sym}...")
        rows = fetch_open_interest(sym, START_TS, END_TS)
        if rows:
            df = pd.DataFrame(rows).sort_values("timestamp").drop_duplicates("timestamp")
            outfile = os.path.join(DATA_DIR, f"oi_{sym}.csv")
            df.to_csv(outfile, index=False)
            print(f"  Saved {len(df)} rows to {outfile}")
            print(f"  Range: {df['timestamp'].iloc[0]} to {df['timestamp'].iloc[-1]}")
        else:
            print(f"  No data returned for {sym}")

    # -- LONG/SHORT RATIO --
    for sym in SYMBOLS:
        print(f"\n[LS RATIO] {sym}...")
        rows = fetch_long_short_ratio(sym, START_TS, END_TS)
        if rows:
            df = pd.DataFrame(rows).sort_values("timestamp").drop_duplicates("timestamp")
            outfile = os.path.join(DATA_DIR, f"lsratio_{sym}.csv")
            df.to_csv(outfile, index=False)
            print(f"  Saved {len(df)} rows to {outfile}")
            print(f"  Range: {df['timestamp'].iloc[0]} to {df['timestamp'].iloc[-1]}")
        else:
            print(f"  No data (or endpoint not available) for {sym}")

    print("\n" + "=" * 70)
    print("DATA COLLECTION COMPLETE")
    print("=" * 70)
