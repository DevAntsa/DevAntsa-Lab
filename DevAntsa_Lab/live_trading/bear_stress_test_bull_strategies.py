"""
BEAR STRESS TEST: Untested Bull (LONG) Strategies
===================================================
Tests LONG strategies against 2022 bear data.
A good LONG strategy should self-gate (few trades) or have small losses in a bear market.

Already tested (skipped):
- CascadeHighMomentum: -38.66% FAIL (100% equity)
- ElasticReclaim: -14.72% FAIL (100% equity)
- VolSpikeBreakout: -2.36% PASS (0.5% risk)

Bear market 2022: SOL -94%, BTC -65%, ETH -68%
"""

import os
import sys
import importlib.util
import warnings
import traceback
import pandas as pd
import numpy as np

warnings.filterwarnings('ignore')

BULL_STRAT_DIR_1 = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_Bull\DevAntsa_Best_Bull'
BULL_STRAT_DIR_2 = os.path.join(BULL_STRAT_DIR_1, 'DevAtnsa_Best_Bull')
WINNERS_DIR = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_Regular\winners'
BEAR_DATA_DIR = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_Bear\rbi_regime_bear'

STRATEGIES = {
    # --- From DevAntsa_Best_Bull (top level) ---
    'SurgeMomentum': {
        'file': os.path.join(BULL_STRAT_DIR_1, 'T11_SurgeMomentum_SOL_225pct.py'),
        'class': 'SurgeMomentum',
        'bear_data': 'SOL-USD-4h.csv',
        'bull_return': '+225%',
        'sizing': 'bare self.buy() = 100% equity',
    },
    'ResilientDipReclaim': {
        'file': os.path.join(BULL_STRAT_DIR_1, 'T16_ResilientDipReclaim_SOL_528pct.py'),
        'class': 'ResilientDipReclaim',
        'bear_data': 'SOL-USD-4h.csv',
        'bull_return': '+528%',
        'sizing': 'bare self.buy() = 100% equity',
    },
    'SequentialHighMomentum': {
        'file': os.path.join(BULL_STRAT_DIR_1, 'T16_SequentialHighMomentum_SOL_450pct.py'),
        'class': 'SequentialHighMomentum',
        'bear_data': 'SOL-USD-4h.csv',
        'bull_return': '+450%',
        'sizing': 'bare self.buy() = 100% equity',
    },
    'ExponentialMomentumTrail': {
        'file': os.path.join(BULL_STRAT_DIR_1, 'T19_ExponentialMomentumTrail_BTC_SHARPE153.py'),
        'class': 'ExponentialMomentumTrail',
        'bear_data': 'BTC-USD-4h.csv',
        'bull_return': 'Sharpe 1.53',
        'sizing': 'bare self.buy() = 100% equity',
    },
    # --- From DevAntsa_Best_Bull/DevAtnsa_Best_Bull (subfolder) ---
    'TrendEmaRebound': {
        'file': os.path.join(BULL_STRAT_DIR_2, 'T10_TrendEmaRebound_208pct.py'),
        'class': 'TrendEmaRebound',
        'bear_data': 'BTC-USD-4h.csv',
        'bull_return': '+208%',
        'sizing': 'likely bare self.buy() = 100% equity',
    },
    'EscalatingMomentum': {
        'file': os.path.join(BULL_STRAT_DIR_2, 'T11_EscalatingMomentum_346pct.py'),
        'class': 'EscalatingMomentum',
        'bear_data': 'BTC-USD-4h.csv',
        'bull_return': '+346%',
        'sizing': 'bare self.buy() = 100% equity',
    },
    'VolSpikeEma': {
        'file': os.path.join(BULL_STRAT_DIR_2, 'T14_VolSpikeEma_BEATS_BH_198pct.py'),
        'class': 'VolSpikeEma',
        'bear_data': 'BTC-USD-4h.csv',
        'bull_return': '+198%',
        'sizing': '0.65% risk (proper)',
    },
    # --- From RBI Regular winners ---
    'HullReentry': {
        'file': os.path.join(WINNERS_DIR, 'T05_HullReentry_DEBUG_v0_19.2pct.py'),
        'class': 'HullReentry',
        'bear_data': 'BTC-USD-1h.csv',
        'bull_return': '+19.2%',
        'sizing': '0.5% risk (proper)',
    },
    'DualROCAlignment': {
        'file': os.path.join(WINNERS_DIR, 'T10_T11_DualROCAlignment_OPT_v3_38.0pct.py'),
        'class': 'T11_DualROCAlignment',
        'bear_data': 'BTC-USD-1h.csv',
        'bull_return': '+38%, Sharpe 1.01',
        'sizing': '0.5% risk (proper)',
    },
}


def load_strategy(name, config):
    """Load strategy class from file."""
    filepath = config['file']
    module_name = f"bull_{name}"
    spec = importlib.util.spec_from_file_location(module_name, filepath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, config['class'])


def load_bear_data(filename):
    """Load bear market CSV data."""
    filepath = os.path.join(BEAR_DATA_DIR, filename)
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

    print("=" * 120)
    print("BEAR STRESS TEST: 9 Untested Bull (LONG) Strategies")
    print("Testing against 2022 crypto bear market")
    print("SOL: $170 -> $9.82 (-94%)  |  BTC: $48k -> $16k (-65%)  |  ETH: $3.8k -> $1.1k (-68%)")
    print("=" * 120)

    results = []

    for name, config in STRATEGIES.items():
        print(f"\n{'_' * 90}")
        print(f"  {name}  ({config['class']})")
        print(f"  Bull return: {config['bull_return']}  |  Sizing: {config['sizing']}  |  Bear data: {config['bear_data']}")
        print(f"{'_' * 90}")

        try:
            StratClass = load_strategy(name, config)
            data = load_bear_data(config['bear_data'])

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
                verdict = 'PROFITABLE IN BEAR (exceptional)'
            elif ret > -3:
                verdict = 'SMALL LOSS (excellent)'
            elif ret > -10:
                verdict = 'MODERATE LOSS (acceptable if proper sizing)'
            elif ret > -25:
                verdict = 'SIGNIFICANT LOSS (dangerous)'
            else:
                verdict = 'BLOWUP (unacceptable)'

            # Pass criteria: loss < 10% (like the bear stress test)
            passed = ret > -10

            results.append({
                'name': name, 'class': config['class'],
                'bull_return': config['bull_return'],
                'sizing': config['sizing'],
                'bear_return': f'{ret:+.2f}%', 'bear_dd': f'{max_dd:.2f}%',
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
                'bull_return': config['bull_return'],
                'sizing': config['sizing'],
                'bear_return': 'ERROR', 'bear_dd': 'ERROR',
                'trades': 'ERR', 'win_rate': 'ERR',
                'verdict': f'ERROR: {str(e)[:60]}', 'passed': False
            })

    # === SUMMARY ===
    print("\n\n" + "=" * 140)
    print("BEAR STRESS TEST SUMMARY - Bull (LONG) Strategies")
    print("=" * 140)
    print(f"{'Strategy':<28} {'Bull Ret':<14} {'Sizing':<30} {'Bear Ret':<12} {'Bear DD':<10} {'Trades':<8} {'Win%':<8} {'Pass?':<6} {'Verdict'}")
    print("-" * 140)

    for r in results:
        p = 'PASS' if r['passed'] else 'FAIL'
        sz = r['sizing'][:28]
        print(f"{r['name']:<28} {r['bull_return']:<14} {sz:<30} {str(r['bear_return']):<12} {str(r['bear_dd']):<10} {str(r['trades']):<8} {str(r['win_rate']):<8} {p:<6} {r['verdict']}")

    passed = [r for r in results if r['passed']]
    failed = [r for r in results if not r['passed']]

    print(f"\n  PASSED: {len(passed)}/{len(results)}")
    for r in passed:
        print(f"    [OK] {r['name']} -- Bear: {r['bear_return']}, {r['trades']} trades -- Sizing: {r['sizing']}")
    if failed:
        print(f"\n  FAILED: {len(failed)}/{len(results)}")
        for r in failed:
            print(f"    [XX] {r['name']} -- Bear: {r['bear_return']} -- {r['verdict']}")

    # Already tested for context
    print("\n\n  PREVIOUSLY TESTED (for reference):")
    print("    VolSpikeBreakout:       Bear -2.36%  (6 trades)  -- PASS (0.5% risk)")
    print("    CascadeHighMomentum:    Bear -38.66% (9 trades)  -- FAIL (100% equity)")
    print("    ElasticReclaim:         Bear -14.72% (5 trades)  -- FAIL (100% equity)")

    print("\n" + "=" * 140)


if __name__ == '__main__':
    run_test()
