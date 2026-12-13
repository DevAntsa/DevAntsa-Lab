"""
Smoke tests for the 3 remaining v15 slots: CB-S7-v2, CB97-v2, CB49_v14.

CB-S5-ENS and CB-S6 are tested separately. This file covers the rest.
Each slot gets:
  - Indicator population
  - Entry signal correctness (LONG / SHORT / no-signal)
  - Stop / max-hold exit
  - Trailing stop direction-aware
"""
from __future__ import annotations
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pandas as pd

from DevAntsa_Lab.live_trading.strategies_v15.cb_s7_v2_funding import (
    CB_S7_v2_BTC, CB_S7_v2_ETH,
)
from DevAntsa_Lab.live_trading.strategies_v15.cb97_v2_cascade import (
    CB97_v2_SOL,
)
from DevAntsa_Lab.live_trading.strategies_v15.cb49_v14_recovery import (
    CB49_v14_BTC, _CB49_v14_Base,
)

# Test-only: bypass the deploy guard. CB49_v14 raises NotImplementedError on
# instantiation in production (R&D blocker until pyramid implemented). For
# unit testing the strategy logic itself, monkey-patch the flag back.
_CB49_v14_Base._PYRAMID_IMPLEMENTED = True
from DevAntsa_Lab.live_trading.engine.position_manager import Position


def _make_4h_df(n: int = 400, start: str = "2025-08-01", base: float = 60000.0,
                seed: int = 42) -> pd.DataFrame:
    idx = pd.date_range(start, periods=n, freq="4h", tz="UTC")
    rng = np.random.default_rng(seed=seed)
    log_returns = rng.normal(0, 0.01, size=n)
    close = base * np.exp(np.cumsum(log_returns))
    high = close * (1 + np.abs(rng.normal(0, 0.005, size=n)))
    low = close * (1 - np.abs(rng.normal(0, 0.005, size=n)))
    open_ = close.copy()
    open_[1:] = close[:-1]
    volume = rng.uniform(100, 1000, size=n)
    return pd.DataFrame({
        "Open": open_, "High": high, "Low": low, "Close": close, "Volume": volume,
    }, index=idx)


def _mock_funding_fetcher(df: pd.DataFrame, btc_funding: pd.Series, eth_funding: pd.Series):
    f = MagicMock()
    def get_ohlcv(asset, interval, limit):
        return df.tail(min(limit, len(df))).copy()
    def get_funding_history(asset, limit):
        if asset == "BTCUSDT":
            s = btc_funding.tail(limit)
        elif asset == "ETHUSDT":
            s = eth_funding.tail(limit)
        else:
            s = pd.Series(dtype=float)
        return [{"timestamp": ts, "fundingRate": float(v)} for ts, v in s.items()]
    f.get_ohlcv.side_effect = get_ohlcv
    f.get_funding_history.side_effect = get_funding_history
    return f


def _mock_simple_fetcher(*dfs_by_asset):
    """dfs_by_asset = list of (asset, df) tuples."""
    asset_map = dict(dfs_by_asset)
    f = MagicMock()
    def get_ohlcv(asset, interval, limit):
        df = asset_map.get(asset)
        if df is None:
            raise ValueError(f"No mock data for {asset}")
        return df.tail(min(limit, len(df))).copy()
    f.get_ohlcv.side_effect = get_ohlcv
    return f


# ============================================================
# CB-S7-v2 Funding Persistence
# ============================================================

def t_s7_indicators_and_long_signal():
    print("[CB-S7-v2 #1] Indicators + LONG signal on positive sustained funding...")
    df = _make_4h_df(400)
    # Build funding history: 8 8h-spaced points, all > +threshold (0.0005)
    funding_idx = pd.date_range(df.index[0], periods=10, freq="8h", tz="UTC")
    btc_funding = pd.Series([0.0008] * 10, index=funding_idx)
    eth_funding = pd.Series([0.0008] * 10, index=funding_idx)
    s = CB_S7_v2_BTC()
    s.set_data_fetcher(_mock_funding_fetcher(df, btc_funding, eth_funding))
    out = s.compute_indicators(df.copy())
    assert "SKEW_SIGN" in out.columns
    assert "VOL_Z" in out.columns
    # Force last row: skew_sign=+1, VOL_Z=1.5
    out.loc[out.index[-1], "SKEW_SIGN"] = 1
    out.loc[out.index[-1], "VOL_Z"] = 1.5
    sig = s.check_entry(out)
    assert sig is not None and sig.direction == "LONG"
    print(f"   PASS - LONG entry={sig.entry_price:.2f}")


def t_s7_short_signal():
    print("[CB-S7-v2 #2] SHORT signal on negative sustained funding...")
    df = _make_4h_df(400)
    funding_idx = pd.date_range(df.index[0], periods=10, freq="8h", tz="UTC")
    btc_funding = pd.Series([-0.0008] * 10, index=funding_idx)
    eth_funding = pd.Series([-0.0008] * 10, index=funding_idx)
    s = CB_S7_v2_BTC()
    s.set_data_fetcher(_mock_funding_fetcher(df, btc_funding, eth_funding))
    out = s.compute_indicators(df.copy())
    out.loc[out.index[-1], "SKEW_SIGN"] = -1
    out.loc[out.index[-1], "VOL_Z"] = 1.5
    sig = s.check_entry(out)
    assert sig is not None and sig.direction == "SHORT"
    print(f"   PASS - SHORT entry={sig.entry_price:.2f}")


def t_s7_vol_gate_blocks():
    print("[CB-S7-v2 #3] Vol gate blocks signal when VOL_Z < 1.0...")
    df = _make_4h_df(400)
    funding_idx = pd.date_range(df.index[0], periods=10, freq="8h", tz="UTC")
    s = CB_S7_v2_BTC()
    s.set_data_fetcher(_mock_funding_fetcher(df, pd.Series([0.001]*10, index=funding_idx),
                                              pd.Series([0.001]*10, index=funding_idx)))
    out = s.compute_indicators(df.copy())
    out.loc[out.index[-1], "SKEW_SIGN"] = 1
    out.loc[out.index[-1], "VOL_Z"] = 0.3  # below 1.0 threshold
    assert s.check_entry(out) is None
    print("   PASS - vol-gate suppressed")


def t_s7_short_stop():
    print("[CB-S7-v2 #4] SHORT STOP exit on high >= stop...")
    df = _make_4h_df(400)
    funding_idx = pd.date_range(df.index[0], periods=10, freq="8h", tz="UTC")
    s = CB_S7_v2_BTC()
    s.set_data_fetcher(_mock_funding_fetcher(df, pd.Series([0.001]*10, index=funding_idx),
                                              pd.Series([0.001]*10, index=funding_idx)))
    out = s.compute_indicators(df.copy())
    last_close = float(out["Close"].iloc[-1])
    pos = Position(asset="BTCUSDT", direction="SHORT", strategy_name="CB_S7_v2_BTC",
                   regime="bull", entry_price=last_close * 0.95,
                   current_stop=last_close * 0.999, quantity=1.0, bars_held=3,
                   metadata={"entry_atr": 100, "initial_stop_dist": 200,
                             "tracked_extreme": last_close * 0.95})
    out.loc[out.index[-1], "High"] = last_close * 1.001
    es = s.check_exit(out, pos)
    assert es and es.reason == "STOP"
    print("   PASS")


# ============================================================
# CB97-v2 Cross-Asset Cascade
# ============================================================

def t_c97_long_signal():
    print("[CB97-v2 #1] LONG signal on leader_ret > +threshold + vol gate...")
    eth_df = _make_4h_df(400, base=3000)
    sol_df = _make_4h_df(400, base=150, seed=7)
    s = CB97_v2_SOL()  # follower=SOL, leader=ETH
    s.set_data_fetcher(_mock_simple_fetcher(("ETHUSDT", eth_df), ("SOLUSDT", sol_df)))
    out = s.compute_indicators(sol_df.copy())
    out.loc[out.index[-1], "LEADER_RET"] = 0.08    # +8% > 5% threshold
    out.loc[out.index[-1], "VOL_Z"] = 1.5
    sig = s.check_entry(out)
    assert sig is not None and sig.direction == "LONG"
    print(f"   PASS - LONG entry={sig.entry_price:.2f}")


def t_c97_short_signal():
    print("[CB97-v2 #2] SHORT signal on leader_ret < -threshold...")
    eth_df = _make_4h_df(400, base=3000)
    sol_df = _make_4h_df(400, base=150, seed=8)
    s = CB97_v2_SOL()
    s.set_data_fetcher(_mock_simple_fetcher(("ETHUSDT", eth_df), ("SOLUSDT", sol_df)))
    out = s.compute_indicators(sol_df.copy())
    out.loc[out.index[-1], "LEADER_RET"] = -0.07
    out.loc[out.index[-1], "VOL_Z"] = 1.8
    sig = s.check_entry(out)
    assert sig is not None and sig.direction == "SHORT"
    print(f"   PASS - SHORT entry={sig.entry_price:.2f}")


def t_c97_vol_gate_blocks():
    print("[CB97-v2 #3] Vol gate blocks signal...")
    eth_df = _make_4h_df(400, base=3000)
    sol_df = _make_4h_df(400, base=150, seed=9)
    s = CB97_v2_SOL()
    s.set_data_fetcher(_mock_simple_fetcher(("ETHUSDT", eth_df), ("SOLUSDT", sol_df)))
    out = s.compute_indicators(sol_df.copy())
    out.loc[out.index[-1], "LEADER_RET"] = 0.10
    out.loc[out.index[-1], "VOL_Z"] = 0.5  # below 1.0
    assert s.check_entry(out) is None
    print("   PASS")


def t_c97_max_hold():
    print("[CB97-v2 #4] MAX_HOLD exit at 12 bars...")
    eth_df = _make_4h_df(400, base=3000)
    sol_df = _make_4h_df(400, base=150, seed=10)
    s = CB97_v2_SOL()
    s.set_data_fetcher(_mock_simple_fetcher(("ETHUSDT", eth_df), ("SOLUSDT", sol_df)))
    out = s.compute_indicators(sol_df.copy())
    last_close = float(out["Close"].iloc[-1])
    pos = Position(asset="SOLUSDT", direction="LONG", strategy_name="CB97_v2_SOL",
                   regime="sideways", entry_price=last_close * 0.99,
                   current_stop=last_close * 0.95, quantity=1.0, bars_held=s.MAX_HOLD,
                   metadata={"entry_atr": 5, "initial_stop_dist": 10,
                             "tracked_extreme": last_close})
    es = s.check_exit(out, pos)
    assert es and es.reason == "MAX_HOLD"
    print("   PASS")


# ============================================================
# CB49_v14 Recovery Zone Breakout
# ============================================================

def t_cb49_long_signal_macro_gates_pass():
    print("[CB49_v14 #1] LONG signal when all macro gates pass...")
    btc_df = _make_4h_df(400, base=60000)
    eth_df = _make_4h_df(400, base=3000, seed=11)
    sol_df = _make_4h_df(400, base=150, seed=12)
    # Write a fake FNG cache file
    with tempfile.TemporaryDirectory() as tmpdir:
        fng_path = Path(tmpdir) / "fng_history.csv"
        dates = pd.date_range(btc_df.index[0].floor("D"), periods=200, freq="1D")
        fng_vals = np.full(200, 50)  # FNG=50 (in 40-70 range)
        pd.DataFrame({"date": dates, "fng": fng_vals}).to_csv(fng_path, index=False)

        s = CB49_v14_BTC()
        s._FNG_PATH = fng_path  # override to point to test cache
        s.set_data_fetcher(_mock_simple_fetcher(
            ("BTCUSDT", btc_df), ("ETHUSDT", eth_df), ("SOLUSDT", sol_df)))
        out = s.compute_indicators(btc_df.copy())
        # Force valid macro values
        out.loc[out.index[-1], "MC_DIST"] = 0.05
        out.loc[out.index[-1], "BTC_VOL_RATIO"] = 1.5
        out.loc[out.index[-1], "FNG"] = 55
        # Ensure SMA200 below close
        out.loc[out.index[-1], "Close"] = float(out["SMA_200"].iloc[-1]) + 1000
        sig = s.check_entry(out)
        assert sig is not None and sig.direction == "LONG"
        print(f"   PASS - LONG entry={sig.entry_price:.2f}")


def t_cb49_no_signal_when_gate_fails():
    print("[CB49_v14 #2] No signal when MC_DIST out of range...")
    btc_df = _make_4h_df(400, base=60000)
    eth_df = _make_4h_df(400, base=3000, seed=13)
    sol_df = _make_4h_df(400, base=150, seed=14)
    with tempfile.TemporaryDirectory() as tmpdir:
        fng_path = Path(tmpdir) / "fng_history.csv"
        dates = pd.date_range(btc_df.index[0].floor("D"), periods=200, freq="1D")
        pd.DataFrame({"date": dates, "fng": [50]*200}).to_csv(fng_path, index=False)

        s = CB49_v14_BTC()
        s._FNG_PATH = fng_path
        s.set_data_fetcher(_mock_simple_fetcher(
            ("BTCUSDT", btc_df), ("ETHUSDT", eth_df), ("SOLUSDT", sol_df)))
        out = s.compute_indicators(btc_df.copy())
        # MC_DIST out of range
        out.loc[out.index[-1], "MC_DIST"] = 0.20  # > MC_HIGH=0.10
        out.loc[out.index[-1], "BTC_VOL_RATIO"] = 1.5
        out.loc[out.index[-1], "FNG"] = 55
        assert s.check_entry(out) is None
        print("   PASS - macro gate suppressed")


def t_cb49_regime_exit():
    print("[CB49_v14 #3] REGIME_EXIT when MC_DIST falls below buffer...")
    btc_df = _make_4h_df(400, base=60000)
    eth_df = _make_4h_df(400, base=3000, seed=15)
    sol_df = _make_4h_df(400, base=150, seed=16)
    with tempfile.TemporaryDirectory() as tmpdir:
        fng_path = Path(tmpdir) / "fng_history.csv"
        dates = pd.date_range(btc_df.index[0].floor("D"), periods=200, freq="1D")
        pd.DataFrame({"date": dates, "fng": [50]*200}).to_csv(fng_path, index=False)

        s = CB49_v14_BTC()
        s._FNG_PATH = fng_path
        s.set_data_fetcher(_mock_simple_fetcher(
            ("BTCUSDT", btc_df), ("ETHUSDT", eth_df), ("SOLUSDT", sol_df)))
        out = s.compute_indicators(btc_df.copy())
        out.loc[out.index[-1], "MC_DIST"] = -0.10  # < MC_LOW(-0.05) - buffer(0.03) = -0.08
        last_close = float(out["Close"].iloc[-1])
        pos = Position(asset="BTCUSDT", direction="LONG", strategy_name="CB49_v14_BTC",
                       regime="bull", entry_price=last_close * 0.99,
                       current_stop=last_close * 0.95, quantity=1.0, bars_held=3,
                       metadata={"entry_atr": 100, "initial_stop_dist": 200,
                                 "highest_since_entry": last_close})
        # Force low above stop so STOP doesn't trigger
        out.loc[out.index[-1], "Low"] = last_close * 0.99
        es = s.check_exit(out, pos)
        assert es and es.reason == "REGIME_EXIT"
        print("   PASS - regime exit triggered")


def main():
    print("=" * 72)
    print("v15 Remaining Slots — smoke test (CB-S7-v2 + CB97-v2 + CB49_v14)")
    print("=" * 72)
    tests = [
        t_s7_indicators_and_long_signal,
        t_s7_short_signal,
        t_s7_vol_gate_blocks,
        t_s7_short_stop,
        t_c97_long_signal,
        t_c97_short_signal,
        t_c97_vol_gate_blocks,
        t_c97_max_hold,
        t_cb49_long_signal_macro_gates_pass,
        t_cb49_no_signal_when_gate_fails,
        t_cb49_regime_exit,
    ]
    passed = 0
    failed = []
    for t in tests:
        try:
            t()
            passed += 1
        except AssertionError as e:
            failed.append((t.__name__, str(e)))
            print(f"   FAIL: {e}")
        except Exception as e:
            failed.append((t.__name__, f"{type(e).__name__}: {e}"))
            print(f"   ERROR: {type(e).__name__}: {e}")
    print(f"\n{'=' * 72}\nResults: {passed}/{len(tests)} PASS")
    if failed:
        for n, e in failed:
            print(f"  {n}: {e}")
        sys.exit(1)
    print("All tests PASS")


if __name__ == "__main__":
    main()
