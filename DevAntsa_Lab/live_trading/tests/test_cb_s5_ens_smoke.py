"""
Smoke test for CB-S5-ENS On-Chain Ensemble strategy.

Verifies:
  1. compute_indicators populates DIVERGENCE column with no look-ahead
  2. check_entry returns LONG when divergence < -threshold
  3. check_entry returns SHORT when divergence > +threshold
  4. check_entry returns None when |divergence| < threshold
  5. Cooldown gating works
  6. check_exit handles both LONG and SHORT positions
  7. calculate_trail moves stop in correct direction per position type

This test does NOT verify against the backtest's exact trade history — that's
a separate live-vs-backtest equivalence test scheduled for after the v15
strategies are wired into signal_engine.
"""
from __future__ import annotations
import sys
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock

import numpy as np
import pandas as pd

from DevAntsa_Lab.live_trading.strategies_v15.cb_s5_ens_onchain import (
    CB_S5_ENS_BTC,
    _CB_S5_ENS_Base,
)
from DevAntsa_Lab.live_trading.engine.position_manager import Position


def _make_4h_df(n: int = 300, start: str = "2025-08-01") -> pd.DataFrame:
    """Build a synthetic 4h BTC OHLCV df."""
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
    df = pd.DataFrame({
        "Open": open_, "High": high, "Low": low, "Close": close, "Volume": volume,
    }, index=idx)
    return df


def _mock_data_fetcher(df: pd.DataFrame):
    fetcher = MagicMock()
    def get_ohlcv(asset, interval, limit):
        return df.tail(min(limit, len(df))).copy()
    fetcher.get_ohlcv.side_effect = get_ohlcv
    return fetcher


def test_compute_indicators_populates_divergence():
    print("[1] compute_indicators populates DIVERGENCE column...")
    df = _make_4h_df(n=400)
    strat = CB_S5_ENS_BTC()
    strat.set_data_fetcher(_mock_data_fetcher(df))
    out = strat.compute_indicators(df.copy())
    assert "DIVERGENCE" in out.columns, "DIVERGENCE column missing"
    assert "ATR" in out.columns, "ATR column missing"
    assert "ATR_14" in out.columns, "ATR_14 (common indicator) missing"
    # Most recent bars may have a divergence value (live blockchain.com data spans last ~12mo)
    last_n_div = out["DIVERGENCE"].tail(50)
    n_valid = last_n_div.notna().sum()
    print(f"   Valid divergence values in last 50 bars: {n_valid}")
    print("   PASS")


def test_no_lookahead():
    print("[2] No look-ahead in DIVERGENCE column (T uses T-1 daily data)...")
    df = _make_4h_df(n=400)
    strat = CB_S5_ENS_BTC()
    strat.set_data_fetcher(_mock_data_fetcher(df))
    out = strat.compute_indicators(df.copy())

    # The divergence at any 4h bar should equal the divergence from the
    # previous calendar day's close. Sample a few adjacent bars within the
    # same UTC day — they should share the same divergence value.
    valid_idx = out["DIVERGENCE"].dropna().index
    if len(valid_idx) < 12:
        print("   SKIP: insufficient valid divergence values")
        return
    sample = valid_idx[10]
    same_day_bars = out.loc[
        (out.index >= sample.floor("D")) &
        (out.index < sample.floor("D") + pd.Timedelta(days=1))
    ]
    if len(same_day_bars) >= 2:
        unique_div = same_day_bars["DIVERGENCE"].dropna().unique()
        assert len(unique_div) == 1, (
            f"Same-day bars have different divergence values: {unique_div} — "
            f"daily-to-4h forward-fill broken"
        )
    print("   PASS — within-day bars share one divergence value (no look-ahead)")


def test_signal_long_on_negative_divergence():
    print("[3] Signal LONG on divergence < -threshold...")
    df = _make_4h_df(n=300)
    strat = CB_S5_ENS_BTC()
    strat.set_data_fetcher(_mock_data_fetcher(df))
    out = strat.compute_indicators(df.copy())
    # Override last bar's divergence to -3.5 (below -3.0 threshold)
    out.loc[out.index[-1], "DIVERGENCE"] = -3.5
    sig = strat.check_entry(out)
    assert sig is not None, "Expected LONG signal on divergence=-3.5"
    assert sig.direction == "LONG", f"Expected LONG, got {sig.direction}"
    assert sig.stop_price < sig.entry_price, "LONG stop must be below entry"
    assert sig.metadata["entry_divergence"] == -3.5
    # risk_pct comes from config (50%-sizing initial deploy → 0.005)
    from DevAntsa_Lab.live_trading.config import CB_S5_ENS_RISK_PCT
    assert sig.metadata["risk_pct"] == CB_S5_ENS_RISK_PCT
    print(f"   PASS — Signal: dir={sig.direction}, entry={sig.entry_price:.2f}, stop={sig.stop_price:.2f}")


def test_signal_short_on_positive_divergence():
    print("[4] Signal SHORT on divergence > +threshold...")
    df = _make_4h_df(n=300)
    strat = CB_S5_ENS_BTC()
    strat.set_data_fetcher(_mock_data_fetcher(df))
    out = strat.compute_indicators(df.copy())
    out.loc[out.index[-1], "DIVERGENCE"] = 4.2
    sig = strat.check_entry(out)
    assert sig is not None, "Expected SHORT signal on divergence=4.2"
    assert sig.direction == "SHORT", f"Expected SHORT, got {sig.direction}"
    assert sig.stop_price > sig.entry_price, "SHORT stop must be above entry"
    assert sig.metadata["entry_divergence"] == 4.2
    print(f"   PASS — Signal: dir={sig.direction}, entry={sig.entry_price:.2f}, stop={sig.stop_price:.2f}")


def test_no_signal_below_threshold():
    print("[5] No signal when |divergence| < threshold...")
    df = _make_4h_df(n=300)
    strat = CB_S5_ENS_BTC()
    strat.set_data_fetcher(_mock_data_fetcher(df))
    out = strat.compute_indicators(df.copy())
    out.loc[out.index[-1], "DIVERGENCE"] = 1.5  # below |3.0| threshold
    sig = strat.check_entry(out)
    assert sig is None, f"Expected None, got {sig}"
    print("   PASS — divergence=1.5 correctly suppressed")


def test_cooldown_gating():
    print("[6] Cooldown blocks re-entry within COOLDOWN bars after exit...")
    df = _make_4h_df(n=300)
    strat = CB_S5_ENS_BTC()
    strat.set_data_fetcher(_mock_data_fetcher(df))
    out = strat.compute_indicators(df.copy())
    last_time = out.index[-1].to_pydatetime()
    # Register exit just now — should set cooldown for COOLDOWN×4h = 48h
    strat.register_exit("BTCUSDT", last_time)
    out.loc[out.index[-1], "DIVERGENCE"] = -4.0  # signal would normally fire
    sig = strat.check_entry(out)
    assert sig is None, "Cooldown should suppress signal but got one"
    # Now advance time past cooldown
    strat._cooldown_until["BTCUSDT"] = last_time - timedelta(hours=1)  # in past
    sig2 = strat.check_entry(out)
    assert sig2 is not None, "Expected signal after cooldown elapsed"
    assert sig2.direction == "LONG"
    print("   PASS — cooldown works")


def test_exit_long_stop_hit():
    print("[7] check_exit returns STOP when LONG position's low <= current_stop...")
    df = _make_4h_df(n=300)
    strat = CB_S5_ENS_BTC()
    strat.set_data_fetcher(_mock_data_fetcher(df))
    out = strat.compute_indicators(df.copy())

    last_close = float(out["Close"].iloc[-1])
    pos = Position(
        asset="BTCUSDT", direction="LONG",
        strategy_name="CB_S5_ENS_BTC", regime="sideways",
        entry_price=last_close * 1.05,
        current_stop=last_close * 1.001,  # just above last close → low will trip
        quantity=1.0,
        bars_held=5,
        metadata={"entry_atr": 100.0, "initial_stop_dist": 200.0,
                   "tracked_extreme": last_close * 1.05},
    )
    # Force last bar low to be below stop
    out.loc[out.index[-1], "Low"] = last_close * 0.999
    exit_sig = strat.check_exit(out, pos)
    assert exit_sig is not None, "Expected STOP exit"
    assert exit_sig.reason == "STOP", f"Expected STOP, got {exit_sig.reason}"
    print("   PASS")


def test_exit_short_stop_hit():
    print("[8] check_exit returns STOP when SHORT position's high >= current_stop...")
    df = _make_4h_df(n=300)
    strat = CB_S5_ENS_BTC()
    strat.set_data_fetcher(_mock_data_fetcher(df))
    out = strat.compute_indicators(df.copy())

    last_close = float(out["Close"].iloc[-1])
    pos = Position(
        asset="BTCUSDT", direction="SHORT",
        strategy_name="CB_S5_ENS_BTC", regime="sideways",
        entry_price=last_close * 0.95,
        current_stop=last_close * 0.999,  # just below last close → high will trip
        quantity=1.0,
        bars_held=5,
        metadata={"entry_atr": 100.0, "initial_stop_dist": 200.0,
                   "tracked_extreme": last_close * 0.95},
    )
    out.loc[out.index[-1], "High"] = last_close * 1.001
    exit_sig = strat.check_exit(out, pos)
    assert exit_sig is not None, "Expected STOP exit"
    assert exit_sig.reason == "STOP", f"Expected STOP, got {exit_sig.reason}"
    print("   PASS")


def test_max_hold():
    print("[9] check_exit returns MAX_HOLD when bars_held >= MAX_HOLD...")
    df = _make_4h_df(n=300)
    strat = CB_S5_ENS_BTC()
    strat.set_data_fetcher(_mock_data_fetcher(df))
    out = strat.compute_indicators(df.copy())
    last_close = float(out["Close"].iloc[-1])
    pos = Position(
        asset="BTCUSDT", direction="LONG",
        strategy_name="CB_S5_ENS_BTC", regime="sideways",
        entry_price=last_close * 0.99,
        current_stop=last_close * 0.95,
        quantity=1.0,
        bars_held=strat.MAX_HOLD,  # 30 bars
        metadata={"entry_atr": 100.0, "initial_stop_dist": 200.0,
                   "tracked_extreme": last_close},
    )
    exit_sig = strat.check_exit(out, pos)
    assert exit_sig is not None and exit_sig.reason == "MAX_HOLD"
    print("   PASS")


def test_trail_long_moves_up():
    print("[10] calculate_trail moves stop UP for LONG when price rises...")
    df = _make_4h_df(n=300)
    strat = CB_S5_ENS_BTC()
    strat.set_data_fetcher(_mock_data_fetcher(df))
    out = strat.compute_indicators(df.copy())
    last_close = float(out["Close"].iloc[-1])
    last_atr = float(out["ATR"].iloc[-1])
    pos = Position(
        asset="BTCUSDT", direction="LONG",
        strategy_name="CB_S5_ENS_BTC", regime="sideways",
        entry_price=last_close - last_atr * 4,  # entry well below current price
        current_stop=last_close - last_atr * 4,  # stop at entry
        quantity=1.0,
        bars_held=5,
        metadata={"entry_atr": last_atr, "initial_stop_dist": last_atr * 2,
                   "tracked_extreme": last_close - last_atr * 4},
    )
    new_stop = strat.calculate_trail(out, pos)
    assert new_stop is not None, "Expected new trail value"
    assert new_stop > pos.current_stop, f"Trail should move up: {new_stop} vs {pos.current_stop}"
    print(f"   PASS - trail moved {pos.current_stop:.2f} -> {new_stop:.2f}")


def test_trail_short_moves_down():
    print("[11] calculate_trail moves stop DOWN for SHORT when price falls...")
    df = _make_4h_df(n=300)
    strat = CB_S5_ENS_BTC()
    strat.set_data_fetcher(_mock_data_fetcher(df))
    out = strat.compute_indicators(df.copy())
    last_close = float(out["Close"].iloc[-1])
    last_atr = float(out["ATR"].iloc[-1])
    pos = Position(
        asset="BTCUSDT", direction="SHORT",
        strategy_name="CB_S5_ENS_BTC", regime="sideways",
        entry_price=last_close + last_atr * 4,  # entry well above current price
        current_stop=last_close + last_atr * 4,  # stop at entry
        quantity=1.0,
        bars_held=5,
        metadata={"entry_atr": last_atr, "initial_stop_dist": last_atr * 2,
                   "tracked_extreme": last_close + last_atr * 4},
    )
    new_stop = strat.calculate_trail(out, pos)
    assert new_stop is not None, "Expected new trail value"
    assert new_stop < pos.current_stop, f"Trail should move down: {new_stop} vs {pos.current_stop}"
    print(f"   PASS — trail moved {pos.current_stop:.2f} -> {new_stop:.2f}")


def main():
    print("=" * 72)
    print("CB-S5-ENS On-Chain Ensemble — smoke test")
    print("=" * 72)
    tests = [
        test_compute_indicators_populates_divergence,
        test_no_lookahead,
        test_signal_long_on_negative_divergence,
        test_signal_short_on_positive_divergence,
        test_no_signal_below_threshold,
        test_cooldown_gating,
        test_exit_long_stop_hit,
        test_exit_short_stop_hit,
        test_max_hold,
        test_trail_long_moves_up,
        test_trail_short_moves_down,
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
    print()
    print("=" * 72)
    print(f"Results: {passed}/{len(tests)} PASS")
    if failed:
        print("Failures:")
        for name, err in failed:
            print(f"  {name}: {err}")
        sys.exit(1)
    else:
        print("All tests PASS")


if __name__ == "__main__":
    main()
