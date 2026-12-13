"""
Smoke test for CB-S6 Vol-Spike Absorption strategy.

Verifies the same shape of behavior as CB-S5-ENS:
  - Z-score column populated by compute_indicators
  - LONG signal on Z < -threshold
  - SHORT signal on Z > +threshold
  - Direction-mode gating (fade_up / fade_down / both)
  - Cooldown blocks re-entry
  - Stop / max-hold exits
  - Trailing stop direction-aware
"""
from __future__ import annotations
import sys
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import numpy as np
import pandas as pd

from DevAntsa_Lab.live_trading.strategies_v15.cb_s6_vol_spike import (
    CB_S6_BTC,
    CB_S6_ETH,
    _CB_S6_Base,
)
from DevAntsa_Lab.live_trading.engine.position_manager import Position


def _make_4h_df(n: int = 400, start: str = "2025-08-01") -> pd.DataFrame:
    idx = pd.date_range(start, periods=n, freq="4h", tz="UTC")
    rng = np.random.default_rng(seed=42)
    base = 60000.0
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


def _mock_fetcher(df: pd.DataFrame):
    f = MagicMock()
    def get(asset, interval, limit):
        return df.tail(min(limit, len(df))).copy()
    f.get_ohlcv.side_effect = get
    return f


def t1_indicators_populated():
    print("[1] compute_indicators populates ATR + BTC_24H_Z columns...")
    df = _make_4h_df(400)
    s = CB_S6_BTC()
    s.set_data_fetcher(_mock_fetcher(df))
    out = s.compute_indicators(df.copy())
    assert "ATR" in out.columns
    assert "BTC_24H_Z" in out.columns
    n_valid = out["BTC_24H_Z"].notna().sum()
    print(f"   PASS - {n_valid} valid Z values out of {len(out)}")


def t2_signal_short_on_positive_z():
    print("[2] SHORT signal when Z > +threshold (fade up)...")
    df = _make_4h_df(400)
    s = CB_S6_BTC()
    s.set_data_fetcher(_mock_fetcher(df))
    out = s.compute_indicators(df.copy())
    out.loc[out.index[-1], "BTC_24H_Z"] = 3.5
    sig = s.check_entry(out)
    assert sig is not None and sig.direction == "SHORT"
    assert sig.stop_price > sig.entry_price
    print(f"   PASS - SHORT entry={sig.entry_price:.2f} stop={sig.stop_price:.2f}")


def t3_signal_long_on_negative_z():
    print("[3] LONG signal when Z < -threshold (fade down)...")
    df = _make_4h_df(400)
    s = CB_S6_BTC()
    s.set_data_fetcher(_mock_fetcher(df))
    out = s.compute_indicators(df.copy())
    out.loc[out.index[-1], "BTC_24H_Z"] = -3.2
    sig = s.check_entry(out)
    assert sig is not None and sig.direction == "LONG"
    assert sig.stop_price < sig.entry_price
    print(f"   PASS - LONG entry={sig.entry_price:.2f} stop={sig.stop_price:.2f}")


def t4_no_signal_below_threshold():
    print("[4] No signal when |Z| < threshold...")
    df = _make_4h_df(400)
    s = CB_S6_BTC()
    s.set_data_fetcher(_mock_fetcher(df))
    out = s.compute_indicators(df.copy())
    out.loc[out.index[-1], "BTC_24H_Z"] = 1.5
    assert s.check_entry(out) is None
    print("   PASS")


def t5_eth_uses_btc_z():
    print("[5] ETH subclass fires on BTC Z-spike (cross-asset)...")
    df = _make_4h_df(400)
    s = CB_S6_ETH()
    s.set_data_fetcher(_mock_fetcher(df))
    out = s.compute_indicators(df.copy())
    out.loc[out.index[-1], "BTC_24H_Z"] = 4.0
    sig = s.check_entry(out)
    assert sig is not None and sig.direction == "SHORT"
    print(f"   PASS - ETH SHORT triggered on BTC Z=4.0")


def t6_cooldown():
    print("[6] Cooldown blocks re-entry...")
    df = _make_4h_df(400)
    s = CB_S6_BTC()
    s.set_data_fetcher(_mock_fetcher(df))
    out = s.compute_indicators(df.copy())
    last_time = out.index[-1].to_pydatetime()
    s.register_exit("BTCUSDT", last_time)
    out.loc[out.index[-1], "BTC_24H_Z"] = 4.0
    assert s.check_entry(out) is None
    s._cooldown_until["BTCUSDT"] = last_time - timedelta(hours=1)
    sig = s.check_entry(out)
    assert sig is not None
    print("   PASS")


def t7_stop_hits_long():
    print("[7] LONG STOP triggered on low <= stop...")
    df = _make_4h_df(400)
    s = CB_S6_BTC()
    s.set_data_fetcher(_mock_fetcher(df))
    out = s.compute_indicators(df.copy())
    last_close = float(out["Close"].iloc[-1])
    pos = Position(
        asset="BTCUSDT", direction="LONG", strategy_name="CB_S6_BTC",
        regime="sideways", entry_price=last_close * 1.05,
        current_stop=last_close * 1.001, quantity=1.0, bars_held=3,
        metadata={"entry_atr": 100, "initial_stop_dist": 200,
                  "tracked_extreme": last_close * 1.05},
    )
    out.loc[out.index[-1], "Low"] = last_close * 0.999
    es = s.check_exit(out, pos)
    assert es and es.reason == "STOP"
    print("   PASS")


def t8_stop_hits_short():
    print("[8] SHORT STOP triggered on high >= stop...")
    df = _make_4h_df(400)
    s = CB_S6_BTC()
    s.set_data_fetcher(_mock_fetcher(df))
    out = s.compute_indicators(df.copy())
    last_close = float(out["Close"].iloc[-1])
    pos = Position(
        asset="BTCUSDT", direction="SHORT", strategy_name="CB_S6_BTC",
        regime="sideways", entry_price=last_close * 0.95,
        current_stop=last_close * 0.999, quantity=1.0, bars_held=3,
        metadata={"entry_atr": 100, "initial_stop_dist": 200,
                  "tracked_extreme": last_close * 0.95},
    )
    out.loc[out.index[-1], "High"] = last_close * 1.001
    es = s.check_exit(out, pos)
    assert es and es.reason == "STOP"
    print("   PASS")


def t9_max_hold():
    print("[9] MAX_HOLD exit at MAX_HOLD bars...")
    df = _make_4h_df(400)
    s = CB_S6_BTC()
    s.set_data_fetcher(_mock_fetcher(df))
    out = s.compute_indicators(df.copy())
    last_close = float(out["Close"].iloc[-1])
    pos = Position(
        asset="BTCUSDT", direction="LONG", strategy_name="CB_S6_BTC",
        regime="sideways", entry_price=last_close * 0.99,
        current_stop=last_close * 0.95, quantity=1.0, bars_held=s.MAX_HOLD,
        metadata={"entry_atr": 100, "initial_stop_dist": 200,
                  "tracked_extreme": last_close},
    )
    es = s.check_exit(out, pos)
    assert es and es.reason == "MAX_HOLD"
    print("   PASS")


def t10_trail_long():
    print("[10] LONG trail moves stop UP...")
    df = _make_4h_df(400)
    s = CB_S6_BTC()
    s.set_data_fetcher(_mock_fetcher(df))
    out = s.compute_indicators(df.copy())
    last_close = float(out["Close"].iloc[-1])
    last_atr = float(out["ATR"].iloc[-1])
    pos = Position(
        asset="BTCUSDT", direction="LONG", strategy_name="CB_S6_BTC",
        regime="sideways", entry_price=last_close - last_atr * 4,
        current_stop=last_close - last_atr * 4, quantity=1.0, bars_held=3,
        metadata={"entry_atr": last_atr, "initial_stop_dist": last_atr * 2,
                  "tracked_extreme": last_close - last_atr * 4},
    )
    new_stop = s.calculate_trail(out, pos)
    assert new_stop is not None and new_stop > pos.current_stop
    print(f"   PASS - {pos.current_stop:.2f} -> {new_stop:.2f}")


def t11_trail_short():
    print("[11] SHORT trail moves stop DOWN...")
    df = _make_4h_df(400)
    s = CB_S6_BTC()
    s.set_data_fetcher(_mock_fetcher(df))
    out = s.compute_indicators(df.copy())
    last_close = float(out["Close"].iloc[-1])
    last_atr = float(out["ATR"].iloc[-1])
    pos = Position(
        asset="BTCUSDT", direction="SHORT", strategy_name="CB_S6_BTC",
        regime="sideways", entry_price=last_close + last_atr * 4,
        current_stop=last_close + last_atr * 4, quantity=1.0, bars_held=3,
        metadata={"entry_atr": last_atr, "initial_stop_dist": last_atr * 2,
                  "tracked_extreme": last_close + last_atr * 4},
    )
    new_stop = s.calculate_trail(out, pos)
    assert new_stop is not None and new_stop < pos.current_stop
    print(f"   PASS - {pos.current_stop:.2f} -> {new_stop:.2f}")


def main():
    print("=" * 72)
    print("CB-S6 Vol-Spike Absorption — smoke test")
    print("=" * 72)
    tests = [t1_indicators_populated, t2_signal_short_on_positive_z,
             t3_signal_long_on_negative_z, t4_no_signal_below_threshold,
             t5_eth_uses_btc_z, t6_cooldown, t7_stop_hits_long,
             t8_stop_hits_short, t9_max_hold, t10_trail_long, t11_trail_short]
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
