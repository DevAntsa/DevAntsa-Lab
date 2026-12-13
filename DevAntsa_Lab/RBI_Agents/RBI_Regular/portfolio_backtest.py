"""
Portfolio Backtest Harness - Full 5-Year Test
=============================================
Tests all 14 candidate strategies (5 bear + 5 bull + 4 alternates) on
BTC/ETH/SOL at their correct timeframes using the full 5-year dataset.

Output: CSV with Return%, Sharpe, Max DD, Trades, Win Rate per strategy-asset.
"""

import sys
import os
import importlib.util
import pandas as pd
import numpy as np
import warnings
import traceback

warnings.filterwarnings('ignore')

# ============================================================================
# DATA PATHS
# ============================================================================
BASE = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents'
DATA_DIR = os.path.join(BASE, 'DevAntsa_Lab', 'RBI_Agents', 'RBI_FullData', 'rbi_full_data')

DATA_FILES = {
    'BTC-1h': os.path.join(DATA_DIR, 'BTC-USD-1h.csv'),
    'ETH-1h': os.path.join(DATA_DIR, 'ETH-USD-1h.csv'),
    'SOL-1h': os.path.join(DATA_DIR, 'SOL-USD-1h.csv'),
    'BTC-4h': os.path.join(DATA_DIR, 'BTC-USD-4h.csv'),
    'ETH-4h': os.path.join(DATA_DIR, 'ETH-USD-4h.csv'),
    'SOL-4h': os.path.join(DATA_DIR, 'SOL-USD-4h.csv'),
}

# ============================================================================
# STRATEGY FILE PATHS (all relative to BASE)
# ============================================================================
BEAR_DIR = os.path.join(BASE, 'DevAntsa_Lab', 'RBI_Agents', 'RBI_Bear', 'DevAntsa_Best_Bear')
BULL_LIVE_DIR = os.path.join(BASE, 'DevAntsa_Lab', 'live_trading', 'strategies')
BULL_BT_DIR = os.path.join(BASE, 'DevAntsa_Lab', 'RBI_Strategy_Code', 'rbi_devantsa', '12_24_2025', 'backtests')
WINNERS_DIR = os.path.join(BASE, 'DevAntsa_Lab', 'RBI_Agents', 'RBI_Regular', 'winners')

# Strategy config: (file_path, class_name, timeframe, direction, category)
STRATEGIES = [
    # === BEAR PORTFOLIO (5 SHORT strategies) ===
    (os.path.join(BEAR_DIR, 'T09_ConfluentMomentum_MULTIASSET_71pct.py'),
     'ConfluentMomentum', '4h', 'SHORT', 'Bear'),

    (os.path.join(BEAR_DIR, 'T04_VolumetricPlunge_ETH_CHAMPION_103pct.py'),
     'VolumetricPlungeStrategy', '1h', 'SHORT', 'Bear'),

    (os.path.join(BEAR_DIR, 'T01_MomentumSurge_SOL_SPECIALIST_312pct.py'),
     'MomentumSurge', '1h', 'SHORT', 'Bear'),

    (os.path.join(BEAR_DIR, 'T10_ImpulsiveBreakdown_SOL_1H_CHAMPION_90pct.py'),
     'ImpulsiveBreakdown', '1h', 'SHORT', 'Bear'),

    (os.path.join(BEAR_DIR, 'T07_PlungeRsiHybrid_SOL_MONSTER_84pct.py'),
     'PlungeRsiHybrid', '4h', 'SHORT', 'Bear'),

    # === BULL PORTFOLIO (5 LONG strategies) ===
    (os.path.join(BULL_BT_DIR, 'T04_VolSpikeBreakout_BT.py'),
     'VolSpikeBreakout', '4h', 'LONG', 'Bull'),

    (os.path.join(BULL_LIVE_DIR, 'candidate_volatility_surge.py'),
     'VolatilitySurge', '1h', 'LONG', 'Bull'),

    (os.path.join(BULL_LIVE_DIR, 'candidate_confluent_breakout.py'),
     'ConfluentBreakout', '1h', 'LONG', 'Bull'),

    (os.path.join(BULL_LIVE_DIR, 'candidate_dual_rank_momentum.py'),
     'DualRankMomentum', '1h', 'LONG', 'Bull'),

    (os.path.join(BULL_LIVE_DIR, 'candidate_percentile_momentum.py'),
     'PercentileMomentum', '1h', 'LONG', 'Bull'),

    # === ALTERNATES ===
    (os.path.join(WINNERS_DIR, 'T05_HullReentry_DEBUG_v0_19.2pct.py'),
     'HullReentry', '1h', 'LONG', 'Alt-Bull'),

    (os.path.join(WINNERS_DIR, 'T10_T11_DualROCAlignment_OPT_v3_38.0pct.py'),
     'T11_DualROCAlignment', '1h', 'LONG', 'Alt-Bull'),

    (os.path.join(BULL_LIVE_DIR, 'candidate_aggressive_ranked_roc.py'),
     'AggressiveRankedROC', '1h', 'LONG', 'Alt-Bull'),

    (os.path.join(BEAR_DIR, 'T06_VolumePlunge_ETH_CHAMPION_100pct.py'),
     'VolumePlunge', '4h', 'SHORT', 'Alt-Bear'),
]


def make_safe_strategy(base_cls):
    """Wrap a strategy class to fix position sizing for backtesting.py.

    backtesting.py requires: 0 < size < 1 (equity fraction) OR size >= 1 (whole units).
    Bear strategies compute size = risk_amount / stop_dist which can produce
    non-integer values > 1 (e.g. 4.8). This wrapper clamps/rounds sizes.
    """
    class SafeStrategy(base_cls):
        def buy(self, **kwargs):
            if 'size' in kwargs:
                s = kwargs['size']
                if s <= 0:
                    return
                if s >= 1:
                    kwargs['size'] = max(1, round(s))
                else:
                    kwargs['size'] = max(0.001, min(0.999, s))
            return super().buy(**kwargs)

        def sell(self, **kwargs):
            if 'size' in kwargs:
                s = kwargs['size']
                if s <= 0:
                    return
                if s >= 1:
                    kwargs['size'] = max(1, round(s))
                else:
                    kwargs['size'] = max(0.001, min(0.999, s))
            return super().sell(**kwargs)

    SafeStrategy.__name__ = base_cls.__name__
    SafeStrategy.__qualname__ = base_cls.__qualname__
    return SafeStrategy


def load_strategy_class(filepath, class_name):
    """Dynamically import a strategy class from a file path."""
    spec = importlib.util.spec_from_file_location(class_name, filepath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cls = getattr(module, class_name)
    return make_safe_strategy(cls)


def load_data(asset, timeframe):
    """Load data for a given asset and timeframe."""
    key = f'{asset}-{timeframe}'
    filepath = DATA_FILES[key]
    df = pd.read_csv(filepath)
    df['datetime'] = pd.to_datetime(df['datetime'])
    df = df.set_index('datetime')
    df.columns = ['Open', 'High', 'Low', 'Close', 'Volume']
    return df


def run_backtest(strategy_class, data, cash=1_000_000, commission=0.002):
    """Run a single backtest and return key metrics."""
    from backtesting import Backtest

    bt = Backtest(data, strategy_class, cash=cash, commission=commission)
    stats = bt.run()

    ret = float(stats['Return [%]'])
    sharpe = float(stats['Sharpe Ratio']) if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else 0.0
    max_dd = float(stats['Max. Drawdown [%]'])
    trades = int(stats['# Trades'])
    win_rate = float(stats['Win Rate [%]']) if stats['Win Rate [%]'] == stats['Win Rate [%]'] else 0.0
    buy_hold = float(stats['Buy & Hold Return [%]'])
    sortino = float(stats['Sortino Ratio']) if stats['Sortino Ratio'] == stats['Sortino Ratio'] else 0.0

    return {
        'Return_%': round(ret, 2),
        'Sharpe': round(sharpe, 2),
        'Max_DD_%': round(max_dd, 2),
        'Trades': trades,
        'Win_Rate_%': round(win_rate, 1),
        'Sortino': round(sortino, 2),
        'Buy_Hold_%': round(buy_hold, 2),
    }


def main():
    from backtesting import Backtest

    assets = ['BTC', 'ETH', 'SOL']
    results = []

    print("=" * 100)
    print("PORTFOLIO BACKTEST - Full 5-Year Test on BTC/ETH/SOL")
    print("=" * 100)

    for filepath, class_name, timeframe, direction, category in STRATEGIES:
        print(f"\n{'='*80}")
        print(f"  {category} | {class_name} ({direction}, {timeframe})")
        print(f"  File: {os.path.basename(filepath)}")
        print(f"{'='*80}")

        # Load strategy class
        try:
            strategy_class = load_strategy_class(filepath, class_name)
        except Exception as e:
            print(f"  ERROR loading strategy: {e}")
            traceback.print_exc()
            continue

        for asset in assets:
            try:
                data = load_data(asset, timeframe)
                metrics = run_backtest(strategy_class, data)

                row = {
                    'Category': category,
                    'Strategy': class_name,
                    'Direction': direction,
                    'Timeframe': timeframe,
                    'Asset': asset,
                    **metrics
                }
                results.append(row)

                # Color-code the output
                ret = metrics['Return_%']
                indicator = '+' if ret > 0 else ''
                print(f"  {asset}-{timeframe}: Return={indicator}{ret}%, Sharpe={metrics['Sharpe']}, "
                      f"DD={metrics['Max_DD_%']}%, Trades={metrics['Trades']}, WR={metrics['Win_Rate_%']}%")

            except Exception as e:
                print(f"  {asset}-{timeframe}: ERROR - {e}")
                traceback.print_exc()
                row = {
                    'Category': category,
                    'Strategy': class_name,
                    'Direction': direction,
                    'Timeframe': timeframe,
                    'Asset': asset,
                    'Return_%': 'ERROR',
                    'Sharpe': 'ERROR',
                    'Max_DD_%': 'ERROR',
                    'Trades': 'ERROR',
                    'Win_Rate_%': 'ERROR',
                    'Sortino': 'ERROR',
                    'Buy_Hold_%': 'ERROR',
                }
                results.append(row)

    # Save results
    df = pd.DataFrame(results)
    output_path = os.path.join(os.path.dirname(__file__), 'portfolio_backtest_results.csv')
    df.to_csv(output_path, index=False)

    print("\n" + "=" * 100)
    print("RESULTS SUMMARY")
    print("=" * 100)

    # Print formatted table
    numeric_df = df[df['Return_%'] != 'ERROR'].copy()
    for col in ['Return_%', 'Sharpe', 'Max_DD_%', 'Win_Rate_%']:
        numeric_df[col] = pd.to_numeric(numeric_df[col])
    numeric_df['Trades'] = pd.to_numeric(numeric_df['Trades'])

    # Group by strategy
    for cat in ['Bear', 'Bull', 'Alt-Bull', 'Alt-Bear']:
        cat_df = numeric_df[numeric_df['Category'] == cat]
        if len(cat_df) == 0:
            continue
        print(f"\n--- {cat.upper()} STRATEGIES ---")
        for strat in cat_df['Strategy'].unique():
            strat_df = cat_df[cat_df['Strategy'] == strat]
            print(f"\n  {strat} ({strat_df.iloc[0]['Direction']}, {strat_df.iloc[0]['Timeframe']}):")
            for _, row in strat_df.iterrows():
                ret = row['Return_%']
                sign = '+' if ret > 0 else ''
                print(f"    {row['Asset']}: {sign}{ret}%  Sharpe={row['Sharpe']}  DD={row['Max_DD_%']}%  "
                      f"Trades={int(row['Trades'])}  WR={row['Win_Rate_%']}%")

            # Average across assets
            avg_ret = strat_df['Return_%'].mean()
            avg_sharpe = strat_df['Sharpe'].mean()
            avg_dd = strat_df['Max_DD_%'].mean()
            avg_trades = strat_df['Trades'].mean()
            sign = '+' if avg_ret > 0 else ''
            print(f"    AVG: {sign}{avg_ret:.1f}%  Sharpe={avg_sharpe:.2f}  DD={avg_dd:.1f}%  Trades={avg_trades:.0f}")

    # Qualification check
    print("\n" + "=" * 100)
    print("QUALIFICATION CHECK (Return>0%, Sharpe>0.8, DD>-8%, Trades>=50)")
    print("=" * 100)

    for _, row in numeric_df.iterrows():
        ret = row['Return_%']
        sharpe = row['Sharpe']
        dd = row['Max_DD_%']
        trades = row['Trades']

        qualifies = ret > 0 and sharpe > 0.8 and dd > -8 and trades >= 50
        if qualifies:
            print(f"  PASS: {row['Strategy']} on {row['Asset']}-{row['Timeframe']} "
                  f"(Ret={ret}%, S={sharpe}, DD={dd}%, T={int(trades)})")

    # Also print which ones are close
    print("\n--- Near-qualifiers (positive return, any Sharpe) ---")
    for _, row in numeric_df.iterrows():
        ret = row['Return_%']
        if ret > 0:
            sharpe = row['Sharpe']
            dd = row['Max_DD_%']
            trades = row['Trades']
            fails = []
            if sharpe <= 0.8: fails.append(f"Sharpe={sharpe}")
            if dd <= -8: fails.append(f"DD={dd}%")
            if trades < 50: fails.append(f"Trades={int(trades)}")
            if fails:
                print(f"  NEAR: {row['Strategy']} on {row['Asset']}-{row['Timeframe']} "
                      f"(Ret=+{ret}%) - Fails: {', '.join(fails)}")

    print(f"\nResults saved to: {output_path}")
    print("=" * 100)


if __name__ == '__main__':
    main()
