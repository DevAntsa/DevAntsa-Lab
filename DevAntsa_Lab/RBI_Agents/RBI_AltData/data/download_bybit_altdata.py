"""
Download alternative data from Bybit V5 API:
1. Funding rates (8h intervals)
2. Open Interest (4h intervals)
3. Long/Short ratio (if available)

Bybit V5 API is public (no auth needed for market data).
"""
import requests
import pandas as pd
import time
import os
from datetime import datetime, timezone

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_URL = "https://api.bybit.com"

SYMBOLS = ["SOLUSDT", "BTCUSDT", "ETHUSDT"]

# Target range
START_TS = int(datetime(2021, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
END_TS = int(datetime(2026, 3, 1, tzinfo=timezone.utc).timestamp() * 1000)


def download_funding_rates(symbol):
    """Download funding rate history. Bybit returns max 200 per page."""
    outfile = os.path.join(DATA_DIR, f"{symbol}_funding.csv")
    if os.path.exists(outfile):
        df = pd.read_csv(outfile)
        print(f"  {symbol} funding: already exists ({len(df)} rows)")
        return df

    print(f"  Downloading {symbol} funding rates...")
    all_rows = []
    end_time = END_TS
    page = 0

    while True:
        params = {
            "category": "linear",
            "symbol": symbol,
            "endTime": end_time,
            "limit": 200,
        }
        resp = requests.get(f"{BASE_URL}/v5/market/funding/history", params=params)
        data = resp.json()

        if data["retCode"] != 0:
            print(f"    API error: {data['retMsg']}")
            break

        rows = data["result"]["list"]
        if not rows:
            break

        for r in rows:
            all_rows.append({
                "timestamp": int(r["fundingRateTimestamp"]),
                "datetime": datetime.fromtimestamp(int(r["fundingRateTimestamp"]) / 1000, tz=timezone.utc).isoformat(),
                "symbol": r["symbol"],
                "funding_rate": float(r["fundingRate"]),
            })

        oldest = min(int(r["fundingRateTimestamp"]) for r in rows)
        if oldest <= START_TS:
            break

        end_time = oldest - 1
        page += 1
        if page % 10 == 0:
            print(f"    Page {page}, oldest: {datetime.fromtimestamp(oldest/1000, tz=timezone.utc).date()}")
        time.sleep(0.15)  # rate limit

    if all_rows:
        df = pd.DataFrame(all_rows)
        df = df.sort_values("timestamp").reset_index(drop=True)
        # Filter to target range
        df = df[df["timestamp"] >= START_TS].reset_index(drop=True)
        df.to_csv(outfile, index=False)
        print(f"    Saved {len(df)} rows to {outfile}")
        print(f"    Date range: {df['datetime'].iloc[0]} to {df['datetime'].iloc[-1]}")
        return df
    else:
        print(f"    No data returned for {symbol}")
        return pd.DataFrame()


def download_open_interest(symbol):
    """Download OI history. Bybit returns max 200 per page, 4h intervals."""
    outfile = os.path.join(DATA_DIR, f"{symbol}_oi.csv")
    if os.path.exists(outfile):
        df = pd.read_csv(outfile)
        print(f"  {symbol} OI: already exists ({len(df)} rows)")
        return df

    print(f"  Downloading {symbol} open interest...")
    all_rows = []
    cursor = ""
    page = 0

    # Bybit OI endpoint uses cursor pagination
    while True:
        params = {
            "category": "linear",
            "symbol": symbol,
            "intervalTime": "4h",
            "startTime": START_TS,
            "endTime": END_TS,
            "limit": 200,
        }
        if cursor:
            params["cursor"] = cursor

        resp = requests.get(f"{BASE_URL}/v5/market/open-interest", params=params)
        data = resp.json()

        if data["retCode"] != 0:
            print(f"    API error: {data['retMsg']}")
            break

        rows = data["result"]["list"]
        if not rows:
            break

        for r in rows:
            all_rows.append({
                "timestamp": int(r["timestamp"]),
                "datetime": datetime.fromtimestamp(int(r["timestamp"]) / 1000, tz=timezone.utc).isoformat(),
                "symbol": symbol,
                "open_interest": float(r["openInterest"]),
            })

        cursor = data["result"].get("nextPageCursor", "")
        if not cursor:
            break

        page += 1
        if page % 10 == 0:
            latest = max(int(r["timestamp"]) for r in rows)
            print(f"    Page {page}, latest: {datetime.fromtimestamp(latest/1000, tz=timezone.utc).date()}")
        time.sleep(0.15)

    if all_rows:
        df = pd.DataFrame(all_rows)
        df = df.sort_values("timestamp").reset_index(drop=True)
        df.to_csv(outfile, index=False)
        print(f"    Saved {len(df)} rows to {outfile}")
        print(f"    Date range: {df['datetime'].iloc[0]} to {df['datetime'].iloc[-1]}")
        return df
    else:
        print(f"    No data returned for {symbol}")
        return pd.DataFrame()


def download_ls_ratio(symbol):
    """Download long/short account ratio. Bybit /v5/market/account-ratio."""
    outfile = os.path.join(DATA_DIR, f"{symbol}_lsratio.csv")
    if os.path.exists(outfile):
        df = pd.read_csv(outfile)
        print(f"  {symbol} L/S ratio: already exists ({len(df)} rows)")
        return df

    print(f"  Downloading {symbol} long/short ratio...")
    all_rows = []
    cursor = ""
    page = 0

    while True:
        params = {
            "category": "linear",
            "symbol": symbol,
            "period": "4h",
            "limit": 200,
        }
        if cursor:
            params["cursor"] = cursor

        resp = requests.get(f"{BASE_URL}/v5/market/account-ratio", params=params)
        data = resp.json()

        if data["retCode"] != 0:
            print(f"    API error: {data['retMsg']}")
            break

        rows = data["result"]["list"]
        if not rows:
            break

        for r in rows:
            all_rows.append({
                "timestamp": int(r["timestamp"]),
                "datetime": datetime.fromtimestamp(int(r["timestamp"]) / 1000, tz=timezone.utc).isoformat(),
                "symbol": symbol,
                "buy_ratio": float(r["buyRatio"]),
                "sell_ratio": float(r["sellRatio"]),
            })

        cursor = data["result"].get("nextPageCursor", "")
        if not cursor:
            break

        page += 1
        if page % 10 == 0:
            print(f"    Page {page}")
        time.sleep(0.15)

    if all_rows:
        df = pd.DataFrame(all_rows)
        df = df.sort_values("timestamp").reset_index(drop=True)
        df.to_csv(outfile, index=False)
        print(f"    Saved {len(df)} rows to {outfile}")
        print(f"    Date range: {df['datetime'].iloc[0]} to {df['datetime'].iloc[-1]}")
        return df
    else:
        print(f"    No data returned for {symbol}")
        return pd.DataFrame()


if __name__ == "__main__":
    print("=" * 60)
    print("  BYBIT V5 ALTERNATIVE DATA DOWNLOAD")
    print("=" * 60)

    for sym in SYMBOLS:
        print(f"\n--- {sym} ---")
        download_funding_rates(sym)
        download_open_interest(sym)
        download_ls_ratio(sym)

    print("\n\nDone! Checking all files:")
    for f in sorted(os.listdir(DATA_DIR)):
        if f.endswith(".csv"):
            path = os.path.join(DATA_DIR, f)
            df = pd.read_csv(path)
            print(f"  {f}: {len(df)} rows, {df['datetime'].iloc[0][:10]} to {df['datetime'].iloc[-1][:10]}")
