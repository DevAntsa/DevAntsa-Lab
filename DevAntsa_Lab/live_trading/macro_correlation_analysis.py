"""
Macro Correlation Analysis — Portfolio v12 vs External Data
===========================================================
Correlates 1,028 backtest trades with 5 macro factors to find
which market conditions produce the best P&L.

Usage:
    C:/Users/user/miniconda3/envs/tflow/python.exe DevAntsa_Lab/live_trading/macro_correlation_analysis.py
"""

import requests
import pandas as pd
import numpy as np
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

DATA_DIR = os.path.join(
    os.path.expanduser("~"), "MoneyGlich", "moon-dev-ai-agents",
    "DevAntsa_Lab", "RBI_Agents", "RBI_FullData", "rbi_full_data",
)

def load_data():
    trades = pd.read_csv(
        os.path.join(os.path.dirname(__file__), "data", "portfolio_trades_v12.csv"),
        parse_dates=["entry_time", "exit_time"],
    )
    trades["entry_date"] = trades["entry_time"].dt.date

    btc = pd.read_csv(os.path.join(DATA_DIR, "BTC-USD-4h.csv"), parse_dates=["datetime"])
    eth = pd.read_csv(os.path.join(DATA_DIR, "ETH-USD-4h.csv"), parse_dates=["datetime"])
    sol = pd.read_csv(os.path.join(DATA_DIR, "SOL-USD-4h.csv"), parse_dates=["datetime"])

    btc_daily = btc.set_index("datetime").resample("1D")["Close"].last().dropna().reset_index()
    btc_daily.columns = ["datetime", "close"]
    btc_daily["date"] = btc_daily["datetime"].dt.date
    btc_daily["returns"] = btc_daily["close"].pct_change()

    eth_daily = eth.set_index("datetime").resample("1D")["Close"].last().dropna().reset_index()
    eth_daily.columns = ["datetime", "eth_close"]
    eth_daily["date"] = eth_daily["datetime"].dt.date

    btc_vol_daily = btc.set_index("datetime").resample("1D")["Volume"].sum().dropna().reset_index()
    btc_vol_daily.columns = ["datetime", "volume"]
    btc_vol_daily["date"] = btc_vol_daily["datetime"].dt.date

    return trades, btc_daily, eth_daily, btc_vol_daily


def print_bucket(name, trades_df, col, bins, labels):
    trades_df["_bucket"] = pd.cut(trades_df[col], bins=bins, labels=labels, include_lowest=True)
    print(f"\n{'-' * 90}")
    print(name)
    print("-" * 90)
    for label in labels:
        subset = trades_df[trades_df["_bucket"] == label]
        if len(subset) < 5:
            continue
        wins = (subset["pnl"] > 0).sum()
        wr = wins / len(subset) * 100
        total = subset["pnl"].sum()
        avg = subset["pnl"].mean()
        bar = "#" * max(0, int(total / 8000))
        print(f"  {label:>15s}: {len(subset):4d} trades  WR: {wr:5.1f}%  Avg: ${avg:+8,.0f}  Total: ${total:+10,.0f}  {bar}")
    trades_df.drop(columns=["_bucket"], inplace=True)


def main():
    print("=" * 90)
    print("TIER 1 MACRO CORRELATION ANALYSIS — Portfolio v12 vs External Data")
    print("=" * 90)

    trades, btc_daily, eth_daily, btc_vol_daily = load_data()
    print(f"Loaded {len(trades)} backtest trades")

    # ── 1. FEAR & GREED INDEX ──
    print("\nFetching Fear & Greed index...")
    resp = requests.get("https://api.alternative.me/fng/?limit=0&format=json", timeout=15)
    fng_data = resp.json()["data"]
    fng = pd.DataFrame(fng_data)
    fng["value"] = fng["value"].astype(int)
    fng["date"] = pd.to_datetime(fng["timestamp"].astype(int), unit="s").dt.date
    fng = fng[["date", "value"]].sort_values("date")

    m1 = trades.merge(fng, left_on="entry_date", right_on="date", how="left").dropna(subset=["value"])
    print_bucket(
        "1. FEAR & GREED INDEX vs Portfolio P&L",
        m1, "value",
        [0, 15, 25, 40, 55, 75, 100],
        ["Extreme Fear 0-15", "Fear 15-25", "Mild Fear 25-40", "Neutral 40-55", "Greed 55-75", "Extreme Greed 75-100"],
    )

    # ── 2. ETH/BTC RATIO (20-day ROC) ──
    btc_eth = btc_daily.merge(eth_daily[["date", "eth_close"]], on="date", how="inner")
    btc_eth["eth_btc"] = btc_eth["eth_close"] / btc_eth["close"]
    btc_eth["eth_btc_roc20"] = btc_eth["eth_btc"].pct_change(20) * 100

    m2 = trades.merge(btc_eth[["date", "eth_btc_roc20"]], left_on="entry_date", right_on="date", how="left").dropna(subset=["eth_btc_roc20"])
    print_bucket(
        "2. ETH/BTC 20-DAY MOMENTUM vs Portfolio P&L (alt-performance proxy)",
        m2, "eth_btc_roc20",
        [-100, -20, -10, -5, 0, 5, 10, 20, 100],
        ["<-20%", "-20 to -10", "-10 to -5", "-5 to 0", "0 to +5", "+5 to +10", "+10 to +20", ">+20%"],
    )

    # ── 3. BTC 30-DAY REALIZED VOLATILITY ──
    btc_daily["vol30"] = btc_daily["returns"].rolling(30).std() * np.sqrt(365) * 100

    m3 = trades.merge(btc_daily[["date", "vol30"]], left_on="entry_date", right_on="date", how="left").dropna(subset=["vol30"])
    print_bucket(
        "3. BTC 30-DAY REALIZED VOLATILITY vs Portfolio P&L",
        m3, "vol30",
        [0, 30, 50, 70, 90, 120, 200],
        ["<30%", "30-50%", "50-70%", "70-90%", "90-120%", ">120%"],
    )

    # ── 4. BTC DISTANCE FROM SMA200 ──
    btc_daily["sma200"] = btc_daily["close"].rolling(200).mean()
    btc_daily["sma200_dist"] = (btc_daily["close"] - btc_daily["sma200"]) / btc_daily["sma200"] * 100

    m4 = trades.merge(btc_daily[["date", "sma200_dist"]], left_on="entry_date", right_on="date", how="left").dropna(subset=["sma200_dist"])
    print_bucket(
        "4. BTC DISTANCE FROM SMA200 vs Portfolio P&L (trend strength)",
        m4, "sma200_dist",
        [-100, -30, -15, -5, 0, 10, 25, 50, 100, 200],
        ["<-30%", "-30 to -15", "-15 to -5", "-5 to 0", "0 to +10", "+10 to +25", "+25 to +50", "+50 to +100", ">+100%"],
    )

    # ── 5. BTC VOLUME REGIME ──
    btc_vol_daily["vol_sma50"] = btc_vol_daily["volume"].rolling(50).mean()
    btc_vol_daily["vol_ratio"] = btc_vol_daily["volume"] / btc_vol_daily["vol_sma50"]

    m5 = trades.merge(btc_vol_daily[["date", "vol_ratio"]], left_on="entry_date", right_on="date", how="left").dropna(subset=["vol_ratio"])
    print_bucket(
        "5. BTC VOLUME REGIME (vs 50-day avg) vs Portfolio P&L",
        m5, "vol_ratio",
        [0, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 10.0],
        ["<0.5x", "0.5-0.75x", "0.75-1.0x", "1.0-1.25x", "1.25-1.5x", "1.5-2.0x", ">2.0x"],
    )

    # ── 6. BTC 30-DAY MOMENTUM ──
    btc_daily["btc_roc30"] = btc_daily["close"].pct_change(30) * 100

    m6 = trades.merge(btc_daily[["date", "btc_roc30"]], left_on="entry_date", right_on="date", how="left").dropna(subset=["btc_roc30"])
    print_bucket(
        "6. BTC 30-DAY MOMENTUM vs Portfolio P&L",
        m6, "btc_roc30",
        [-100, -30, -15, -5, 0, 5, 15, 30, 100],
        ["<-30%", "-30 to -15", "-15 to -5", "-5 to 0", "0 to +5", "+5 to +15", "+15 to +30", ">+30%"],
    )

    # ── SUMMARY ──
    print("\n" + "=" * 90)
    print("ANALYSIS COMPLETE — 6 macro factors correlated with backtest trades")
    print("=" * 90)


if __name__ == "__main__":
    main()
