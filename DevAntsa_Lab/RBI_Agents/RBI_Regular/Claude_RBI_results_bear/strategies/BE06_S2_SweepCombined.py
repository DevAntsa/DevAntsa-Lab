"""
BE06_S2_SweepCombined -- Test combined top findings from grid sweep.

Top findings to combine:
1. Stop 1.2x for momentum signals (comp 84.2, +2.8)
2. Partial1_R 0.3 (comp 83.1, +1.7)
3. Risk 0.012 + Scale 0.7 (comp 82.1, +0.7)

Test all combinations to find the best. These were found independently
in separate sweeps -- combined effect may be additive or not.
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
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

    results = []

    # Load all 3 asset dataframes
    assets = {}
    for af in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
        fp = os.path.join(data_dir, af)
        df = pd.read_csv(fp)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')
        assets[af] = df

    df_eth = assets['ETH-USD-4h.csv']

    # Combos to test on ETH first
    combos = [
        # Label, params_dict
        ("Baseline (RECORD #4)", {}),
        ("Stop 1.2x only", {'SIG1_STOP_MULT': 1.2, 'SIG3_STOP_MULT': 1.2}),
        ("P1R 0.3 only", {'PARTIAL1_R': 0.3}),
        ("Stop 1.2x + P1R 0.3", {'SIG1_STOP_MULT': 1.2, 'SIG3_STOP_MULT': 1.2, 'PARTIAL1_R': 0.3}),
        ("Stop 1.2x + P1R 0.3 + Risk 0.012", {'SIG1_STOP_MULT': 1.2, 'SIG3_STOP_MULT': 1.2, 'PARTIAL1_R': 0.3,
                                                 'SIG1_RISK': 0.012, 'SIG2_RISK': 0.012, 'SIG3_RISK': 0.012}),
        ("Stop 1.2x + P1R 0.3 + Scale 0.7", {'SIG1_STOP_MULT': 1.2, 'SIG3_STOP_MULT': 1.2, 'PARTIAL1_R': 0.3,
                                                'REGIME_SCALE': 0.7}),
        ("Stop 1.2x + P1R 0.3 + Risk 0.012 + Scale 0.7", {
            'SIG1_STOP_MULT': 1.2, 'SIG3_STOP_MULT': 1.2, 'PARTIAL1_R': 0.3,
            'SIG1_RISK': 0.012, 'SIG2_RISK': 0.012, 'SIG3_RISK': 0.012,
            'REGIME_SCALE': 0.7}),
        ("Stop 1.2x + P1R 0.3 + P2R 1.0", {'SIG1_STOP_MULT': 1.2, 'SIG3_STOP_MULT': 1.2,
                                               'PARTIAL1_R': 0.3, 'PARTIAL2_R': 1.0}),
        ("Stop 1.2x + Hold 9/8", {'SIG1_STOP_MULT': 1.2, 'SIG3_STOP_MULT': 1.2,
                                     'QUIET_MAX_HOLD': 9, 'VOL_MAX_HOLD': 8}),
    ]

    print("=" * 80)
    print("COMBINED SWEEP ON ETH-4h")
    print("=" * 80)

    for label, params in combos:
        # Create dynamic subclass with overridden params
        attrs = dict(params)
        TempClass = type('TempStrat', (BaseClass,), attrs)

        bt = Backtest(df_eth, TempClass, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()
        s = stats['Sharpe Ratio']
        ret = stats['Return [%]']
        dd = stats['Max. Drawdown [%]']
        wr = stats['Win Rate [%]']
        trades = stats['# Trades']
        comp = calc_composite(s, ret, dd, wr)
        results.append({'label': label, 'sharpe': s, 'return': ret, 'dd': dd, 'trades': trades, 'wr': wr, 'comp': comp})
        print(f"\n{label}:")
        print(f"  S={s:.4f} Ret={ret:.1f}% DD={dd:.1f}% Tr={trades} WR={wr:.1f}% Comp={comp:.1f}")

    # Find the best combo
    best = max(results, key=lambda x: x['comp'])
    print(f"\n{'=' * 80}")
    print(f"BEST COMBO: {best['label']}")
    print(f"S={best['sharpe']:.4f} Ret={best['return']:.1f}% DD={best['dd']:.1f}% Tr={best['trades']} WR={best['wr']:.1f}% Comp={best['comp']:.1f}")
    print(f"{'=' * 80}")

    # Run best combo on all 3 assets
    best_idx = results.index(best)
    best_params = combos[best_idx][1]

    if best_params:  # If not baseline
        print(f"\n{'=' * 80}")
        print(f"BEST COMBO ON ALL ASSETS")
        print(f"{'=' * 80}")
        BestClass = type('BestStrat', (BaseClass,), dict(best_params))
        for af, df_asset in assets.items():
            bt = Backtest(df_asset, BestClass, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run()
            s = stats['Sharpe Ratio']
            ret = stats['Return [%]']
            dd = stats['Max. Drawdown [%]']
            wr = stats['Win Rate [%]']
            trades = stats['# Trades']
            exp = stats['Expectancy [%]']
            comp = calc_composite(s, ret, dd, wr)
            print(f"\n{af}:")
            print(f"  S={s:.4f} Ret={ret:.1f}% DD={dd:.1f}% Tr={trades} WR={wr:.1f}% Exp={exp:.2f}% Comp={comp:.1f}")
