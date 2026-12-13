"""
Smoke tests for CB49_v14 pyramid logic.

Covers:
  1. Strategy class instantiates (deploy guard lifted)
  2. check_entry returns first-unit Signal when macro gates pass
  3. check_pyramid_add returns nothing when units_filled == MAX_UNITS
  4. check_pyramid_add returns nothing when r_mult < +1R
  5. check_pyramid_add returns nothing when macro gates fail
  6. check_pyramid_add returns Signal with pyramid_add=True when all conditions met
  7. Position.add_pyramid_unit recalculates aggregate qty + weighted-avg entry
  8. check_exit returns REGIME_EXIT when MC drops below MC_LOW - buffer
  9. calculate_trail uses FIRST-unit entry for r_mult math (source-faithful)
"""
from __future__ import annotations
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pandas as pd

from DevAntsa_Lab.live_trading.strategies_v15.cb49_v14_recovery import (
    CB49_v14_BTC, _CB49_v14_Base,
)
from DevAntsa_Lab.live_trading.engine.position_manager import Position


def _make_4h_df(n: int = 400, base: float = 60000.0, seed: int = 42) -> pd.DataFrame:
    idx = pd.date_range("2025-08-01", periods=n, freq="4h", tz="UTC")
    rng = np.random.default_rng(seed=seed)
    log_returns = rng.normal(0, 0.01, size=n)
    close = base * np.exp(np.cumsum(log_returns))
    high = close * (1 + np.abs(rng.normal(0, 0.005, size=n)))
    low = close * (1 - np.abs(rng.normal(0, 0.005, size=n)))
    open_ = close.copy()
    open_[1:] = close[:-1]
    volume = rng.uniform(100, 1000, size=n)
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": volume},
        index=idx,
    )


def _mock_fetcher(*dfs):
    asset_map = dict(dfs)
    f = MagicMock()
    def get(asset, interval, limit):
        df = asset_map.get(asset)
        if df is None:
            raise ValueError(f"No mock data for {asset}")
        return df.tail(min(limit, len(df))).copy()
    f.get_ohlcv.side_effect = get
    return f


def _setup_strat_with_macro_gates_passing(seed: int = 42):
    """Build a CB49 instance, mock fetcher, point FNG to a temp file."""
    btc_df = _make_4h_df(400, base=60000, seed=seed)
    eth_df = _make_4h_df(400, base=3000, seed=seed + 1)
    sol_df = _make_4h_df(400, base=150, seed=seed + 2)

    tmpdir = tempfile.mkdtemp()
    fng_path = Path(tmpdir) / "fng_history.csv"
    dates = pd.date_range(btc_df.index[0].floor("D"), periods=200, freq="1D")
    pd.DataFrame({"date": dates, "fng": [55] * 200}).to_csv(fng_path, index=False)

    s = CB49_v14_BTC()
    s._FNG_PATH = fng_path
    s.set_data_fetcher(_mock_fetcher(("BTCUSDT", btc_df), ("ETHUSDT", eth_df), ("SOLUSDT", sol_df)))
    out = s.compute_indicators(btc_df.copy())
    # Force valid macro values + price > SMA200
    sma = float(out["SMA_200"].iloc[-1])
    out.loc[out.index[-1], "MC_DIST"] = 0.05
    out.loc[out.index[-1], "BTC_VOL_RATIO"] = 1.5
    out.loc[out.index[-1], "FNG"] = 55
    out.loc[out.index[-1], "Close"] = sma + 1000
    return s, out


def t1_instantiation_unblocked():
    print("[CB49 #1] Class instantiates (deploy guard lifted)...")
    inst = CB49_v14_BTC()
    assert inst._PYRAMID_IMPLEMENTED is True
    assert inst.MAX_UNITS == 2
    print(f"   PASS — MAX_UNITS={inst.MAX_UNITS}, RISK_PCT={inst.RISK_PCT} (50% sizing)")


def t2_check_entry_first_unit():
    print("[CB49 #2] check_entry returns first-unit Signal when macro gates pass...")
    s, out = _setup_strat_with_macro_gates_passing()
    sig = s.check_entry(out)
    assert sig is not None and sig.direction == "LONG"
    assert sig.metadata.get("pyramid_add") is None  # NOT a pyramid signal — first unit
    assert sig.metadata["risk_pct"] == s.RISK_PCT
    print(f"   PASS — entry=${sig.entry_price:.2f}, stop=${sig.stop_price:.2f}, risk={sig.metadata['risk_pct']}")


def t3_pyramid_add_blocked_at_max_units():
    print("[CB49 #3] check_pyramid_add returns None when units_filled == MAX_UNITS...")
    s, out = _setup_strat_with_macro_gates_passing()
    last_close = float(out["Close"].iloc[-1])
    last_atr = float(out["ATR"].iloc[-1])
    pos = Position(
        asset="BTCUSDT", direction="LONG", strategy_name="CB49_v14_BTC",
        regime="bull", entry_price=last_close - last_atr * 4,
        current_stop=last_close - last_atr * 4, quantity=1.0, bars_held=10,
        metadata={"highest_since_entry": last_close, "initial_stop_dist": last_atr * 2.5},
    )
    # Pre-populate 2 units (already at max)
    pos.pyramid_units = [
        {"entry_price": last_close - last_atr * 4, "quantity": 0.5,
         "initial_risk": last_atr * 2.5, "entry_time": "x", "order_id": "1", "unit_index": 1},
        {"entry_price": last_close - last_atr * 1, "quantity": 0.25,
         "initial_risk": last_atr * 2.5, "entry_time": "x", "order_id": "2", "unit_index": 2},
    ]
    sig = s.check_pyramid_add(out, pos)
    assert sig is None
    print(f"   PASS — units_filled={pos.units_filled} blocks pyramid_add")


def t4_pyramid_add_blocked_below_1R():
    print("[CB49 #4] check_pyramid_add returns None when r_mult < +1R...")
    s, out = _setup_strat_with_macro_gates_passing()
    last_close = float(out["Close"].iloc[-1])
    last_atr = float(out["ATR"].iloc[-1])
    # Position with entry just below current price (r_mult ~0.3, below trigger 1.0)
    initial_risk = last_atr * 2.5
    first_entry = last_close - 0.3 * initial_risk
    pos = Position(
        asset="BTCUSDT", direction="LONG", strategy_name="CB49_v14_BTC",
        regime="bull", entry_price=first_entry, current_stop=first_entry - initial_risk,
        quantity=0.5, bars_held=3,
        metadata={"highest_since_entry": last_close, "initial_stop_dist": initial_risk},
    )
    pos.pyramid_units = [{"entry_price": first_entry, "quantity": 0.5,
                          "initial_risk": initial_risk, "entry_time": "x",
                          "order_id": "1", "unit_index": 1}]
    sig = s.check_pyramid_add(out, pos)
    assert sig is None
    r_mult = (last_close - first_entry) / initial_risk
    print(f"   PASS — r_mult={r_mult:.2f} < {s.PYRAMID_TRIGGER_R} blocks pyramid_add")


def t5_pyramid_add_blocked_when_gates_fail():
    print("[CB49 #5] check_pyramid_add returns None when macro gates fail...")
    s, out = _setup_strat_with_macro_gates_passing()
    last_close = float(out["Close"].iloc[-1])
    last_atr = float(out["ATR"].iloc[-1])
    # MC out of range
    out.loc[out.index[-1], "MC_DIST"] = 0.20
    initial_risk = last_atr * 2.5
    first_entry = last_close - 1.5 * initial_risk
    pos = Position(
        asset="BTCUSDT", direction="LONG", strategy_name="CB49_v14_BTC",
        regime="bull", entry_price=first_entry, current_stop=first_entry,
        quantity=0.5, bars_held=5,
        metadata={"highest_since_entry": last_close, "initial_stop_dist": initial_risk},
    )
    pos.pyramid_units = [{"entry_price": first_entry, "quantity": 0.5,
                          "initial_risk": initial_risk, "entry_time": "x",
                          "order_id": "1", "unit_index": 1}]
    sig = s.check_pyramid_add(out, pos)
    assert sig is None
    print(f"   PASS — macro gate fail (MC_DIST 0.20) blocks pyramid_add")


def t6_pyramid_add_fires_when_all_conditions_met():
    print("[CB49 #6] check_pyramid_add fires Signal with pyramid_add=True when all met...")
    s, out = _setup_strat_with_macro_gates_passing()
    last_close = float(out["Close"].iloc[-1])
    last_atr = float(out["ATR"].iloc[-1])
    initial_risk = last_atr * 2.5
    # Entry well below current price → r_mult > 1.5
    first_entry = last_close - 1.5 * initial_risk
    pos = Position(
        asset="BTCUSDT", direction="LONG", strategy_name="CB49_v14_BTC",
        regime="bull", entry_price=first_entry, current_stop=first_entry,
        quantity=0.5, bars_held=5,
        metadata={"highest_since_entry": last_close, "initial_stop_dist": initial_risk},
    )
    pos.pyramid_units = [{"entry_price": first_entry, "quantity": 0.5,
                          "initial_risk": initial_risk, "entry_time": "x",
                          "order_id": "1", "unit_index": 1}]
    sig = s.check_pyramid_add(out, pos)
    assert sig is not None
    assert sig.metadata["pyramid_add"] is True
    assert sig.metadata["max_units"] == 2
    assert sig.metadata["pyramid_size_frac"] == 0.5
    assert sig.direction == "LONG"
    r_mult = sig.metadata["trigger_r_mult"]
    print(f"   PASS — pyramid_add fires at r_mult={r_mult:.2f}, size_frac={sig.metadata['pyramid_size_frac']}")


def t7_position_add_unit_aggregate_recalc():
    print("[CB49 #7] Position.add_pyramid_unit recalculates aggregate qty + weighted entry...")
    pos = Position(asset="BTCUSDT", direction="LONG", strategy_name="CB49_v14_BTC",
                   regime="bull", entry_price=80000.0, quantity=1.0, current_stop=78000.0)
    pos.pyramid_units.append({"entry_price": 80000.0, "quantity": 1.0,
                              "initial_risk": 2000.0, "entry_time": "x",
                              "order_id": "1", "unit_index": 1})
    pos._recalc_aggregate()
    # Add unit 2 at $82000, half size
    pos.add_pyramid_unit(entry_price=82000.0, quantity=0.5, initial_risk=2000.0,
                         entry_time=datetime.now(timezone.utc), order_id="2")
    # Aggregate: qty = 1.5, weighted entry = (80000*1.0 + 82000*0.5)/1.5 = 121000/1.5 = 80666.67
    assert abs(pos.quantity - 1.5) < 1e-6, f"Expected qty=1.5, got {pos.quantity}"
    expected_entry = (80000.0 * 1.0 + 82000.0 * 0.5) / 1.5
    assert abs(pos.entry_price - expected_entry) < 0.01, f"Expected entry={expected_entry}, got {pos.entry_price}"
    assert pos.units_filled == 2
    print(f"   PASS — qty={pos.quantity}, weighted_entry=${pos.entry_price:.2f}, units={pos.units_filled}")


def t8_regime_exit():
    print("[CB49 #8] check_exit returns REGIME_EXIT when MC drops below MC_LOW - buffer...")
    s, out = _setup_strat_with_macro_gates_passing()
    out.loc[out.index[-1], "MC_DIST"] = -0.10  # below -0.05 - 0.03 = -0.08
    last_close = float(out["Close"].iloc[-1])
    pos = Position(
        asset="BTCUSDT", direction="LONG", strategy_name="CB49_v14_BTC",
        regime="bull", entry_price=last_close * 0.99,
        current_stop=last_close * 0.95, quantity=1.0, bars_held=20,
        metadata={"highest_since_entry": last_close, "initial_stop_dist": 200.0},
    )
    out.loc[out.index[-1], "Low"] = last_close * 0.99  # above stop, won't trigger STOP
    es = s.check_exit(out, pos)
    assert es is not None and es.reason == "REGIME_EXIT"
    print(f"   PASS — REGIME_EXIT triggered at MC_DIST={out['MC_DIST'].iloc[-1]}")


def t9_trail_uses_first_unit_entry():
    print("[CB49 #9] calculate_trail uses FIRST-unit entry for r_mult (source-faithful)...")
    s, out = _setup_strat_with_macro_gates_passing()
    last_close = float(out["Close"].iloc[-1])
    last_atr = float(out["ATR"].iloc[-1])
    initial_risk = last_atr * 2.5
    # Aggregate weighted entry differs from first-unit entry
    first_entry = last_close - 2.0 * initial_risk
    pyramid_entry = last_close - 0.5 * initial_risk
    pos = Position(
        asset="BTCUSDT", direction="LONG", strategy_name="CB49_v14_BTC",
        regime="bull", entry_price=(first_entry + pyramid_entry) / 2,  # weighted avg
        current_stop=first_entry - initial_risk * 0.1,  # below first-unit entry
        quantity=1.5, bars_held=10,
        metadata={"highest_since_entry": last_close, "initial_stop_dist": initial_risk},
    )
    pos.pyramid_units = [
        {"entry_price": first_entry, "quantity": 1.0, "initial_risk": initial_risk,
         "entry_time": "x", "order_id": "1", "unit_index": 1},
        {"entry_price": pyramid_entry, "quantity": 0.5, "initial_risk": initial_risk,
         "entry_time": "x", "order_id": "2", "unit_index": 2},
    ]
    new_stop = s.calculate_trail(out, pos)
    # r_mult vs first_entry = (last_close - first_entry) / initial_risk = 2.0
    # This is >> BE_R 0.8, so stop should be at LEAST first_entry (break-even on first unit)
    assert new_stop is not None
    assert new_stop >= first_entry - 0.01, (
        f"Stop should be >= first-unit entry {first_entry}, got {new_stop}"
    )
    print(f"   PASS — trail moved to ${new_stop:.2f} (first_unit_entry=${first_entry:.2f}, BE protected)")


def main():
    print("=" * 72)
    print("CB49_v14 RegimeRiderPyramid — pyramid logic smoke test")
    print("=" * 72)
    tests = [
        t1_instantiation_unblocked,
        t2_check_entry_first_unit,
        t3_pyramid_add_blocked_at_max_units,
        t4_pyramid_add_blocked_below_1R,
        t5_pyramid_add_blocked_when_gates_fail,
        t6_pyramid_add_fires_when_all_conditions_met,
        t7_position_add_unit_aggregate_recalc,
        t8_regime_exit,
        t9_trail_uses_first_unit_entry,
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
