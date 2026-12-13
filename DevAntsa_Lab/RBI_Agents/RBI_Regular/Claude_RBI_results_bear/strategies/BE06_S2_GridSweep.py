"""
BE06_S2_GridSweep -- Systematic parameter sweep on RegimeFilterBear.

Grid over key parameters that sequential iteration may have missed.
Focus on parameters that interact: risk, stop, regime scale, partial R, BE_R.

Strategy is loaded dynamically from the record file.
Only tests on ETH-4h (best asset) for speed.
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import sys
import importlib
import itertools
import warnings
warnings.filterwarnings('ignore')


def load_record_module():
    strat_dir = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "record_strat",
        os.path.join(strat_dir, "BE05_S1_RegimeFilterBear_RECORD_71.4pct.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def calc_composite(sharpe, ret, dd, wr):
    s_n = min(max(sharpe if sharpe == sharpe else 0, 0), 2.0) / 2.0
    r_n = min(max(ret, 0), 50.0) / 50.0
    d_n = 1.0 - min(abs(dd), 50.0) / 50.0
    w_n = min(max(wr if wr == wr else 0, 0), 100.0) / 100.0
    return (0.45 * s_n + 0.25 * r_n + 0.20 * d_n + 0.10 * w_n) * 100


if __name__ == '__main__':
    mod = load_record_module()
    BaseClass = mod.RegimeFilterBear

    data_dir = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    filepath = os.path.join(data_dir, 'ETH-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    # Parameter grid -- focused on interacting parameters
    # Each dimension has 3-4 values centered on current best
    grid = {
        'SIG1_RISK': [0.012, 0.015, 0.018],      # Current: 0.015
        'SIG2_RISK': [0.012, 0.015, 0.018],      # Current: 0.015
        'SIG3_RISK': [0.012, 0.015, 0.018],      # Current: 0.015
        'REGIME_SCALE': [0.5, 0.6, 0.7],          # Current: 0.6
        'PARTIAL1_R': [0.3, 0.5, 0.7],            # Current: 0.5
        'BE_R': [0.8, 1.0, 1.2],                  # Current: 1.2
    }

    # Full grid would be 3^6 = 729 combos. Too many.
    # Strategy: sweep pairs of interacting parameters while fixing others at baseline.

    results = []

    # Sweep 1: Risk levels (all 3 signals together) x Regime Scale
    # 3 x 3 = 9 combos
    print("=" * 70)
    print("SWEEP 1: RISK x REGIME_SCALE (9 combos)")
    print("=" * 70)

    risk_levels = [0.012, 0.015, 0.018]
    regime_scales = [0.4, 0.5, 0.6, 0.7]

    for risk, rscale in itertools.product(risk_levels, regime_scales):
        class TempStrat(BaseClass):
            SIG1_RISK = risk
            SIG2_RISK = risk
            SIG3_RISK = risk
            REGIME_SCALE = rscale

        bt = Backtest(df, TempStrat, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()
        s = stats['Sharpe Ratio']
        ret = stats['Return [%]']
        dd = stats['Max. Drawdown [%]']
        wr = stats['Win Rate [%]']
        trades = stats['# Trades']
        comp = calc_composite(s, ret, dd, wr)
        results.append({
            'sweep': 'risk_x_regime',
            'risk': risk, 'regime_scale': rscale,
            'sharpe': s, 'return': ret, 'dd': dd, 'trades': trades, 'wr': wr, 'comp': comp
        })
        print(f"  Risk={risk:.3f} Scale={rscale:.1f} -> S={s:.4f} Ret={ret:.1f}% DD={dd:.1f}% Tr={trades} Comp={comp:.1f}")

    # Sweep 2: Partial1_R x BE_R (exit interaction)
    # 4 x 4 = 16 combos
    print("\n" + "=" * 70)
    print("SWEEP 2: PARTIAL1_R x BE_R (16 combos)")
    print("=" * 70)

    partial1_vals = [0.3, 0.5, 0.7, 0.9]
    be_vals = [0.6, 0.8, 1.0, 1.2]

    for p1r, ber in itertools.product(partial1_vals, be_vals):
        class TempStrat2(BaseClass):
            PARTIAL1_R = p1r
            BE_R = ber

        bt = Backtest(df, TempStrat2, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()
        s = stats['Sharpe Ratio']
        ret = stats['Return [%]']
        dd = stats['Max. Drawdown [%]']
        wr = stats['Win Rate [%]']
        trades = stats['# Trades']
        comp = calc_composite(s, ret, dd, wr)
        results.append({
            'sweep': 'partial_x_be',
            'partial1_r': p1r, 'be_r': ber,
            'sharpe': s, 'return': ret, 'dd': dd, 'trades': trades, 'wr': wr, 'comp': comp
        })
        print(f"  P1R={p1r:.1f} BE={ber:.1f} -> S={s:.4f} Ret={ret:.1f}% DD={dd:.1f}% Tr={trades} Comp={comp:.1f}")

    # Sweep 3: Stop multiplier x Max hold (position structure)
    # 3 x 3 = 9 combos
    print("\n" + "=" * 70)
    print("SWEEP 3: STOP_MULT x MAX_HOLD (9 combos)")
    print("=" * 70)

    # Test stop mults for all signals together + max hold
    stop_mults = [1.2, 1.3, 1.5]
    max_holds_q = [9, 10, 11]

    for sm, mhq in itertools.product(stop_mults, max_holds_q):
        class TempStrat3(BaseClass):
            SIG1_STOP_MULT = sm
            SIG3_STOP_MULT = sm
            # Keep SIG2 at 1.5 (structural needs wider stop)
            QUIET_MAX_HOLD = mhq
            VOL_MAX_HOLD = mhq - 1

        bt = Backtest(df, TempStrat3, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()
        s = stats['Sharpe Ratio']
        ret = stats['Return [%]']
        dd = stats['Max. Drawdown [%]']
        wr = stats['Win Rate [%]']
        trades = stats['# Trades']
        comp = calc_composite(s, ret, dd, wr)
        results.append({
            'sweep': 'stop_x_hold',
            'stop_mult': sm, 'max_hold_q': mhq,
            'sharpe': s, 'return': ret, 'dd': dd, 'trades': trades, 'wr': wr, 'comp': comp
        })
        print(f"  Stop={sm:.1f} Hold={mhq}/{mhq-1} -> S={s:.4f} Ret={ret:.1f}% DD={dd:.1f}% Tr={trades} Comp={comp:.1f}")

    # Sweep 4: ATR targets x Trail start (profit management)
    # 3 x 3 = 9 combos
    print("\n" + "=" * 70)
    print("SWEEP 4: ATR_TARGET x TRAIL_START (9 combos)")
    print("=" * 70)

    atr_targets_q = [1.2, 1.5, 1.8]
    trail_starts_q = [1.2, 1.5, 1.8]

    for atq, tsq in itertools.product(atr_targets_q, trail_starts_q):
        class TempStrat4(BaseClass):
            QUIET_ATR_TARGET = atq
            VOL_ATR_TARGET = atq + 1.0  # Keep 1.0 gap
            QUIET_TRAIL_START = tsq
            VOL_TRAIL_START = tsq + 0.5  # Keep 0.5 gap

        bt = Backtest(df, TempStrat4, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()
        s = stats['Sharpe Ratio']
        ret = stats['Return [%]']
        dd = stats['Max. Drawdown [%]']
        wr = stats['Win Rate [%]']
        trades = stats['# Trades']
        comp = calc_composite(s, ret, dd, wr)
        results.append({
            'sweep': 'atr_x_trail',
            'atr_target_q': atq, 'trail_start_q': tsq,
            'sharpe': s, 'return': ret, 'dd': dd, 'trades': trades, 'wr': wr, 'comp': comp
        })
        print(f"  ATR_T={atq:.1f}/{atq+1:.1f} Trail={tsq:.1f}/{tsq+0.5:.1f} -> S={s:.4f} Ret={ret:.1f}% DD={dd:.1f}% Tr={trades} Comp={comp:.1f}")

    # Summary
    print("\n" + "=" * 70)
    print("GRID SWEEP SUMMARY")
    print("=" * 70)

    # Baseline reference
    print(f"\nBaseline (RECORD #4): S=1.4087, Ret=71.38%, DD=-6.45%, Comp=81.4")

    # Best per sweep
    for sweep_name in ['risk_x_regime', 'partial_x_be', 'stop_x_hold', 'atr_x_trail']:
        sweep_results = [r for r in results if r['sweep'] == sweep_name]
        best = max(sweep_results, key=lambda x: x['comp'])
        print(f"\nBest {sweep_name}:")
        for k, v in best.items():
            if k != 'sweep':
                print(f"  {k}: {v:.4f}" if isinstance(v, float) else f"  {k}: {v}")

    # Overall best
    overall_best = max(results, key=lambda x: x['comp'])
    print(f"\nOVERALL BEST:")
    for k, v in overall_best.items():
        if k != 'sweep':
            print(f"  {k}: {v:.4f}" if isinstance(v, float) else f"  {k}: {v}")

    # Count combos that beat baseline
    baseline_comp = 81.4
    better = [r for r in results if r['comp'] > baseline_comp]
    print(f"\nCombos beating baseline ({baseline_comp}): {len(better)}/{len(results)}")
    for r in sorted(better, key=lambda x: -x['comp'])[:5]:
        print(f"  Comp={r['comp']:.1f} S={r['sharpe']:.4f} Ret={r['return']:.1f}% -- {r['sweep']}")
