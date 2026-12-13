"""
Quick Bybit connectivity test — verifies API keys, balance, and market data.
Run locally before starting the live loop.
"""
import sys
import os

# Load .env
from pathlib import Path
env_path = Path(__file__).parent / ".env"
if env_path.exists():
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, val = line.split("=", 1)
            os.environ.setdefault(key.strip(), val.strip())

from DevAntsa_Lab.live_trading.execution.bybit_executor import BybitExecutor

def main():
    print("=" * 60)
    print("BYBIT CONNECTIVITY TEST")
    print("=" * 60)

    # 1. Connect
    print("\n[1] Connecting to Bybit V5 (live)...")
    try:
        ex = BybitExecutor()
        print("    OK — connected")
    except Exception as e:
        print(f"    FAILED: {e}")
        sys.exit(1)

    # 2. Balance
    print("\n[2] Fetching account equity...")
    try:
        equity = ex.get_equity()
        print(f"    Equity: ${equity:.2f} USDT")
        if equity < 10:
            print("    WARNING: Very low balance. Transfer USDT to Derivatives wallet.")
    except Exception as e:
        print(f"    FAILED: {e}")
        sys.exit(1)

    # 3. Positions
    print("\n[3] Checking open positions...")
    try:
        positions = ex.get_all_positions()
        open_pos = [p for p in positions if float(p.get("positionAmt", 0)) != 0]
        print(f"    Open positions: {len(open_pos)}")
        for p in open_pos:
            print(f"      {p['symbol']} {p.get('_bybit_side','?')} qty={p.get('_bybit_size','?')}")
    except Exception as e:
        print(f"    FAILED: {e}")

    # 4. Market data
    print("\n[4] Fetching market data (SOL, BTC, ETH 4h candles)...")
    for symbol in ["SOLUSDT", "BTCUSDT", "ETHUSDT"]:
        try:
            df = ex.get_ohlcv(symbol, "240", limit=5)
            last = df.iloc[-1]
            print(f"    {symbol}: last close=${last['Close']:.2f}, {len(df)} candles OK")
        except Exception as e:
            print(f"    {symbol}: FAILED — {e}")

    # 5. Config summary
    from DevAntsa_Lab.live_trading.config import (
        EXCHANGE, GLOBAL_RISK_SCALE, ACCOUNT_MODE, BYBIT_TESTNET, BYBIT_BASE_URL
    )
    print("\n[5] Config summary:")
    print(f"    EXCHANGE       = {EXCHANGE}")
    print(f"    RISK_SCALE     = {GLOBAL_RISK_SCALE}")
    print(f"    ACCOUNT_MODE   = {ACCOUNT_MODE}")
    print(f"    BYBIT_TESTNET  = {BYBIT_TESTNET}")
    print(f"    BYBIT_BASE_URL = {BYBIT_BASE_URL}")

    print("\n" + "=" * 60)
    if equity >= 50:
        print("ALL GOOD — ready to start the local Bybit test loop.")
    else:
        print(f"BALANCE LOW (${equity:.2f}). Transfer USDT to Derivatives account first.")
    print("=" * 60)


if __name__ == "__main__":
    main()
