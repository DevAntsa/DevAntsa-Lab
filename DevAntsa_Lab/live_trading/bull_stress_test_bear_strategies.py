"""
BULL STRESS TEST: 11 Bear (SHORT) Strategies from DevAntsa_Best_Bear
=====================================================================
Tests SHORT strategies against Q1 2024 bull data.
A good SHORT strategy should self-gate (few trades) or have small losses in a bull market.

Skipped:
- T02 SurgeBreakdown (already tested: -5.33% in bull)
- T09 ConfluentMomentum (already tested: +1.14% in bull)
- T11 DescentSurge (0/15 assets positive = dead strategy)
- T14 VortexSellCascade (no .py file)

Bull market Q1 2024: SOL +95%, BTC +60%, ETH +54%
"""

import os
import sys
import importlib.util
import warnings
import traceback
import pandas as pd
import numpy as np

warnings.filterwarnings('ignore')

BEAR_STRAT_DIR = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_Bear\DevAntsa_Best_Bear'
BULL_DATA_DIR = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_Bull\rbi_regime_bull'

# Strategy config: file, class name, best asset from results CSV, bear return on best asset
STRATEGIES = {
    'T01_MomentumSurge': {
        'file': 'T01_MomentumSurge_SOL_SPECIALIST_312pct.py',
        'class': 'MomentumSurge',
        'bull_data': 'SOL-USD-4h.csv',
        'bear_return': '+312%',
        'multi_asset': '9/15 positive',
    },
    'T03_VolumetricPlunge': {
        'file': 'T03_VolumetricPlungeStrategy_TIER0_MONSTER_163pct.py',
        'class': 'VolumetricPlungeStrategy',
        'bull_data': 'SOL-USD-4h.csv',
        'bear_return': '+163%',
        'multi_asset': '5/15 positive',
    },
    'T04_VolumetricPlunge_ETH': {
        'file': 'T04_VolumetricPlunge_ETH_CHAMPION_103pct.py',
        'class': 'VolumetricPlungeStrategy',
        'bull_data': 'ETH-USD-4h.csv',
        'bear_return': '+103%',
        'multi_asset': '7/15 positive',
    },
    'T05_MomentumCapitulation': {
        'file': 'T05_MomentumCapitulation_SOL_MONSTER_55.9pct.py',
        'class': 'MomentumCapitulation',
        'bull_data': 'SOL-USD-4h.csv',
        'bear_return': '+55.9%',
        'multi_asset': '8/15 positive',
    },
    'T06_VolumePlunge_ETH': {
        'file': 'T06_VolumePlunge_ETH_CHAMPION_100pct.py',
        'class': 'VolumePlunge',
        'bull_data': 'ETH-USD-4h.csv',
        'bear_return': '+100%',
        'multi_asset': '8/15 positive',
    },
    'T07_PlungeRsiHybrid': {
        'file': 'T07_PlungeRsiHybrid_SOL_MONSTER_84pct.py',
        'class': 'PlungeRsiHybrid',
        'bull_data': 'SOL-USD-4h.csv',
        'bear_return': '+84%',
        'multi_asset': '10/15 positive',
    },
    'T08_VelocityBreakdown': {
        'file': 'T08_VelocityBreakdown_SOL_MONSTER_82pct.py',
        'class': 'VelocityBreakdown',
        'bull_data': 'SOL-USD-4h.csv',
        'bear_return': '+82%',
        'multi_asset': '7/15 positive',
    },
    'T10_ImpulsiveBreakdown': {
        'file': 'T10_ImpulsiveBreakdown_SOL_1H_CHAMPION_90pct.py',
        'class': 'ImpulsiveBreakdown',
        'bull_data': 'SOL-USD-4h.csv',
        'bear_return': '+105% (4h)',
        'multi_asset': '10/15 positive',
    },
    'T12_VelocityPlunge': {
        'file': 'T12_VelocityPlunge_SOL_4H_CHAMPION_145pct.py',
        'class': 'VelocityPlunge',
        'bull_data': 'SOL-USD-4h.csv',
        'bear_return': '+145%',
        'multi_asset': '7/15 positive',
    },
    'T13_ResonantBreakdown': {
        'file': 'T13_ResonantBreakdown_SOL_4H_ELITE_135pct.py',
        'class': 'ResonantBreakdown',
        'bull_data': 'SOL-USD-4h.csv',
        'bear_return': '+135%',
        'multi_asset': '8/15 positive',
    },
    'T15_TemporalSurge': {
        'file': 'T15_TemporalSurge_SOL_4H_CHAMPION_95pct.py',
        'class': 'TemporalSurge',
        'bull_data': 'SOL-USD-4h.csv',
        'bear_return': '+95%',
        'multi_asset': '7/15 positive',
    },
}


def load_strategy(name, config):
    """Load strategy class from file, with generic size-rounding fix."""
    filepath = os.path.join(BEAR_STRAT_DIR, config['file'])
    module_name = f"bear_{name}"
    spec = importlib.util.spec_from_file_location(module_name, filepath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    StratClass = getattr(module, config['class'])

    # Generic fix: all bear strategies compute size = equity * 0.0065 / stop_dist
    # which produces a float. backtesting.py requires integer units or fraction < 1.
    # Wrap sell() to auto-round size to integer.
    original_sell = StratClass.sell

    def fixed_sell(self, size=None, **kwargs):
        if size is not None and size >= 1:
            size = max(1, round(size))
        return original_sell(self, size=size, **kwargs)

    StratClass.sell = fixed_sell
    return StratClass


def load_bull_data(filename):
    """Load bull market CSV data."""
    filepath = os.path.join(BULL_DATA_DIR, filename)
    df = pd.read_csv(filepath)
    df['datetime'] = pd.to_datetime(df['datetime'])
    df = df.set_index('datetime')
    col_map = {}
    for col in df.columns:
        lower = col.lower()
        if lower == 'open': col_map[col] = 'Open'
        elif lower == 'high': col_map[col] = 'High'
        elif lower == 'low': col_map[col] = 'Low'
        elif lower == 'close': col_map[col] = 'Close'
        elif lower == 'volume': col_map[col] = 'Volume'
    df = df.rename(columns=col_map)
    df = df[['Open', 'High', 'Low', 'Close', 'Volume']]
    return df


def run_test():
    from backtesting import Backtest

    print("=" * 110)
    print("BULL STRESS TEST: 11 Bear (SHORT) Strategies from DevAntsa_Best_Bear")
    print("Testing against Q1 2024 bull market")
    print("SOL: $101 -> $196 (+95%)  |  BTC: $42k -> $70k (+60%)  |  ETH: $2.3k -> $3.5k (+54%)")
    print("=" * 110)

    results = []

    for name, config in STRATEGIES.items():
        print(f"\n{'_' * 90}")
        print(f"  {name}  ({config['class']})")
        print(f"  Bear return: {config['bear_return']}  |  Multi-asset: {config['multi_asset']}  |  Bull data: {config['bull_data']}")
        print(f"{'_' * 90}")

        try:
            StratClass = load_strategy(name, config)
            data = load_bull_data(config['bull_data'])

            print(f"    Data: {len(data)} bars | {data.index[0].date()} to {data.index[-1].date()}")
            print(f"    Price: ${data['Close'].iloc[0]:.2f} -> ${data['Close'].iloc[-1]:.2f} ({(data['Close'].iloc[-1]/data['Close'].iloc[0]-1)*100:.1f}%)")

            bt = Backtest(data, StratClass, cash=1_000_000, commission=0.002)
            stats = bt.run()

            ret = stats['Return [%]']
            max_dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            win_rate = stats['Win Rate [%]'] if trades > 0 else 0

            if trades == 0:
                verdict = 'SELF-GATED (0 trades - perfect)'
            elif ret > 0:
                verdict = 'PROFITABLE IN BULL (suspicious but OK if few trades)'
            elif ret > -3:
                verdict = 'SMALL LOSS (excellent for SHORT in bull)'
            elif ret > -10:
                verdict = 'MODERATE LOSS (acceptable)'
            elif ret > -20:
                verdict = 'SIGNIFICANT LOSS (concerning)'
            else:
                verdict = 'BLOWUP (unacceptable)'

            # Pass/fail: SHORT in bull passes if loss < 10%
            passed = ret > -10

            results.append({
                'name': name, 'class': config['class'],
                'bear_return': config['bear_return'],
                'multi_asset': config['multi_asset'],
                'bull_return': f'{ret:+.2f}%', 'bull_dd': f'{max_dd:.2f}%',
                'trades': trades, 'win_rate': f'{win_rate:.1f}%',
                'verdict': verdict, 'passed': passed
            })

            print(f"    Return:   {ret:+.2f}%")
            print(f"    Max DD:   {max_dd:.2f}%")
            print(f"    Trades:   {trades}")
            print(f"    Win Rate: {win_rate:.1f}%")
            print(f"    VERDICT:  {'PASS' if passed else 'FAIL'} - {verdict}")

        except Exception as e:
            print(f"    [ERROR] {e}")
            traceback.print_exc()
            results.append({
                'name': name, 'class': config['class'],
                'bear_return': config['bear_return'],
                'multi_asset': config['multi_asset'],
                'bull_return': 'ERROR', 'bull_dd': 'ERROR',
                'trades': 'ERR', 'win_rate': 'ERR',
                'verdict': f'ERROR: {str(e)[:60]}', 'passed': False
            })

    # === SUMMARY ===
    print("\n\n" + "=" * 130)
    print("BULL STRESS TEST SUMMARY — Bear (SHORT) Strategies")
    print("=" * 130)
    print(f"{'Strategy':<30} {'Bear Ret':<12} {'Multi':<14} {'Bull Ret':<12} {'Bull DD':<10} {'Trades':<8} {'Win%':<8} {'Pass?':<6} {'Verdict'}")
    print("-" * 130)

    for r in results:
        p = 'PASS' if r['passed'] else 'FAIL'
        print(f"{r['name']:<30} {r['bear_return']:<12} {r['multi_asset']:<14} {r['bull_return']:<12} {str(r['bull_dd']):<10} {str(r['trades']):<8} {str(r['win_rate']):<8} {p:<6} {r['verdict']}")

    passed = [r for r in results if r['passed']]
    failed = [r for r in results if not r['passed']]

    print(f"\n  PASSED: {len(passed)}/{len(results)}")
    for r in passed:
        print(f"    [OK] {r['name']} -- Bull: {r['bull_return']}, {r['trades']} trades -- Bear: {r['bear_return']}, {r['multi_asset']}")
    if failed:
        print(f"\n  FAILED: {len(failed)}/{len(results)}")
        for r in failed:
            print(f"    [XX] {r['name']} -- Bull: {r['bull_return']} -- {r['verdict']}")

    # Already tested strategies for context
    print("\n\n  PREVIOUSLY TESTED (for reference):")
    print("    ConfluentMomentum (T09): Bull +1.14% (2 trades) — REGIME-PROOF")
    print("    SurgeBreakdown (T02):    Bull -5.33% (21 trades) — BORDERLINE")

    print("\n" + "=" * 130)


if __name__ == '__main__':
    run_test()
