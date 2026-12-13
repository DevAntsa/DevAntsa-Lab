"""
Collect historical funding rate + open interest data from Bybit V5 API.
Public endpoints — no API key required.

Funding: every 8h (00:00, 08:00, 16:00 UTC)
OI: 4h intervals to align with OHLCV data
"""
import requests
import pandas as pd
import time
import os
from datetime import datetime

DATA_DIR = r"C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data"
os.makedirs(DATA_DIR, exist_ok=True)

BASE_URL = "https://api.bybit.com"

SYMBOLS = ["SOLUSDT", "BTCUSDT", "ETHUSDT"]

# Date range
START_TS = int(datetime(2021, 1, 1).timestamp() * 1000)
END_TS   = int(datetime(2026, 3, 1).timestamp() * 1000)


def collect_funding_rates(symbol: str):
    """Paginate through /v5/market/funding/history"""
    all_rows = []
    end_time = END_TS
    page = 0

    while True:
        params = {
            "category": "linear",
            "symbol": symbol,
            "limit": 200,
            "endTime": end_time,
        }
        if page == 0:
            params["startTime"] = START_TS

        resp = requests.get(f"{BASE_URL}/v5/market/funding/history", params=params)
        data = resp.json()

        if data["retCode"] != 0:
            print(f"  ERROR: {data['retMsg']}")
            break

        rows = data["result"]["list"]
        if not rows:
            break

        for r in rows:
            all_rows.append({
                "timestamp": pd.to_datetime(int(r["fundingRateTimestamp"]), unit="ms"),
                "symbol": r["symbol"],
                "fundingRate": float(r["fundingRate"]),
            })

        # Bybit returns newest first, paginate backwards
        oldest_ts = int(rows[-1]["fundingRateTimestamp"])
        if oldest_ts <= START_TS:
            break
        end_time = oldest_ts - 1
        page += 1
        time.sleep(0.15)  # rate limit

        if page % 50 == 0:
            print(f"  {symbol} funding: {page} pages, {len(all_rows)} rows, oldest={all_rows[-1]['timestamp']}")

    df = pd.DataFrame(all_rows)
    if len(df) > 0:
        df = df.sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
    return df


def collect_open_interest(symbol: str):
    """Paginate through /v5/market/open-interest (4h intervals)"""
    all_rows = []
    cursor = ""
    page = 0

    # Bybit OI endpoint uses cursor-based pagination
    # and startTime/endTime for range
    # We'll paginate in chunks
    chunk_size = 30 * 24 * 3600 * 1000  # 30 days in ms
    current_start = START_TS

    while current_start < END_TS:
        current_end = min(current_start + chunk_size, END_TS)

        params = {
            "category": "linear",
            "symbol": symbol,
            "intervalTime": "4h",
            "limit": 200,
            "startTime": current_start,
            "endTime": current_end,
        }

        try:
            resp = requests.get(f"{BASE_URL}/v5/market/open-interest", params=params)
            data = resp.json()
        except Exception as e:
            print(f"  ERROR request: {e}")
            time.sleep(1)
            continue

        if data["retCode"] != 0:
            print(f"  OI ERROR: {data['retMsg']} (start={current_start})")
            # Move forward anyway
            current_start = current_end
            time.sleep(0.15)
            continue

        rows = data["result"]["list"]
        for r in rows:
            all_rows.append({
                "timestamp": pd.to_datetime(int(r["timestamp"]), unit="ms"),
                "symbol": symbol,
                "openInterest": float(r["openInterest"]),
            })

        # Check if there's a next page cursor
        next_cursor = data["result"].get("nextPageCursor", "")
        if next_cursor and len(rows) == 200:
            # There might be more data in this chunk, but let's move forward
            pass

        current_start = current_end
        page += 1
        time.sleep(0.15)

        if page % 20 == 0:
            print(f"  {symbol} OI: {page} chunks, {len(all_rows)} rows")

    df = pd.DataFrame(all_rows)
    if len(df) > 0:
        df = df.sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
    return df


def main():
    # == Funding Rates ==
    for sym in SYMBOLS:
        print(f"Collecting funding rates for {sym}...")
        df = collect_funding_rates(sym)
        fname = os.path.join(DATA_DIR, f"funding_{sym}.csv")
        df.to_csv(fname, index=False)
        print(f"  Saved {len(df)} rows to {fname}")
        if len(df) > 0:
            print(f"  Range: {df['timestamp'].min()} to {df['timestamp'].max()}")
            print(f"  Mean funding: {df['fundingRate'].mean():.6f}")
            print(f"  Min funding:  {df['fundingRate'].min():.6f}")
            print(f"  Max funding:  {df['fundingRate'].max():.6f}")
        print()

    # == Open Interest ==
    for sym in SYMBOLS:
        print(f"Collecting open interest for {sym}...")
        df = collect_open_interest(sym)
        fname = os.path.join(DATA_DIR, f"oi_{sym}.csv")
        df.to_csv(fname, index=False)
        print(f"  Saved {len(df)} rows to {fname}")
        if len(df) > 0:
            print(f"  Range: {df['timestamp'].min()} to {df['timestamp'].max()}")
            print(f"  Mean OI: {df['openInterest'].mean():.2f}")
        print()


if __name__ == "__main__":
    main()
