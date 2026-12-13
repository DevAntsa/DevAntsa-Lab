"""
B4 Yearly P&L Deep Dive -- analyze each strategy's performance by year.
Shows: trades, win rate, return, avg R per year for each strategy x asset combo.
"""

import pandas as pd
import numpy as np
import sys
import os
import importlib.util
import warnings
warnings.filterwarnings('ignore')

from backtesting import Backtest

# Strategy files
STRAT_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bear\strategies'
DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

strategies = [
    ('BE04_S1_StructuralFadeB3_QUAL_14.2pct.py', 'StructuralFadeB3', 'FailedBounce'),  # class name is FailedBounce? No...
    ('BE04_S2_MultiSignalBear_QUAL_72.8pct.py', 'MultiSignalBear', 'MultiSignalBear'),
    ('BE04_S3_VolExpansionBreak_QUAL_44.5pct.py', 'VolExpansionBreak', 'VolExpansionBreak'),
]

assets = ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']


def load_strategy_class(filepath, class_name):
    """Dynamically load a strategy class from a file."""
    spec = importlib.util.spec_from_file_location("strat_module", filepath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, class_name)


def analyze_yearly(stats):
    """Extract yearly P&L from backtesting stats."""
    trades = stats._trades
    if trades is None or len(trades) == 0:
        return pd.DataFrame()

    # trades has: EntryTime, ExitTime, PnL, ReturnPct, etc.
    trades = trades.copy()
    trades['Year'] = pd.to_datetime(trades['ExitTime']).dt.year

    yearly = []
    for year, group in trades.groupby('Year'):
        n_trades = len(group)
        wins = (group['PnL'] > 0).sum()
        losses = (group['PnL'] <= 0).sum()
        wr = (wins / n_trades * 100) if n_trades > 0 else 0
        total_pnl = group['PnL'].sum()
        avg_pnl = group['PnL'].mean()
        avg_ret_pct = group['ReturnPct'].mean()
        total_ret_pct = group['ReturnPct'].sum()
        max_win = group['PnL'].max()
        max_loss = group['PnL'].min()

        yearly.append({
            'Year': year,
            'Trades': n_trades,
            'Wins': wins,
            'Losses': losses,
            'WR%': round(wr, 1),
            'Total_PnL': round(total_pnl, 0),
            'Avg_PnL': round(avg_pnl, 0),
            'Avg_Ret%': round(avg_ret_pct, 2),
            'Sum_Ret%': round(total_ret_pct, 2),
            'Max_Win': round(max_win, 0),
            'Max_Loss': round(max_loss, 0),
        })

    return pd.DataFrame(yearly)


# First, figure out the actual class names by reading files
# S1 class name
print("=" * 80)
print("B4 YEARLY P&L DEEP DIVE")
print("=" * 80)

# Load S1
s1_path = os.path.join(STRAT_DIR, 'BE04_S1_StructuralFadeB3_QUAL_14.2pct.py')
spec1 = importlib.util.spec_from_file_location("s1", s1_path)
mod1 = importlib.util.module_from_spec(spec1)
spec1.loader.exec_module(mod1)
# Find the Strategy subclass
s1_classes = [name for name in dir(mod1) if not name.startswith('_')]
print(f"S1 module contents: {s1_classes}")

s2_path = os.path.join(STRAT_DIR, 'BE04_S2_MultiSignalBear_QUAL_72.8pct.py')
spec2 = importlib.util.spec_from_file_location("s2", s2_path)
mod2 = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(mod2)

s3_path = os.path.join(STRAT_DIR, 'BE04_S3_VolExpansionBreak_QUAL_44.5pct.py')
spec3 = importlib.util.spec_from_file_location("s3", s3_path)
mod3 = importlib.util.module_from_spec(spec3)
spec3.loader.exec_module(mod3)

strat_configs = [
    ('S1: StructuralFadeB3', mod1.FailedBounce if hasattr(mod1, 'FailedBounce') else mod1.StructuralFadeB3 if hasattr(mod1, 'StructuralFadeB3') else None),
    ('S2: MultiSignalBear', mod2.MultiSignalBear),
    ('S3: VolExpansionBreak', mod3.VolExpansionBreak),
]

# Find S1 class dynamically
from backtesting import Strategy as BaseStrat
for name in dir(mod1):
    obj = getattr(mod1, name)
    if isinstance(obj, type) and issubclass(obj, BaseStrat) and obj is not BaseStrat:
        strat_configs[0] = ('S1: StructuralFadeB3', obj)
        print(f"S1 class found: {name}")
        break

for strat_name, strat_class in strat_configs:
    print(f"\n{'='*80}")
    print(f"  {strat_name}")
    print(f"{'='*80}")

    if strat_class is None:
        print("  ERROR: Could not find strategy class")
        continue

    for asset_file in assets:
        filepath = os.path.join(DATA_DIR, asset_file)
        if not os.path.exists(filepath):
            continue

        df = pd.read_csv(filepath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        asset_short = asset_file.replace('-USD-4h.csv', '')

        bt = Backtest(df, strat_class, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']

        print(f"\n  --- {asset_short} ---")
        print(f"  Overall: S={sharpe:.2f}, Ret={ret:.1f}%, DD={dd:.1f}%, Trades={trades}, WR={wr:.1f}%")

        yearly_df = analyze_yearly(stats)
        if len(yearly_df) == 0:
            print("  No trades to analyze")
            continue

        print(f"\n  {'Year':<6} {'Trades':>7} {'Wins':>6} {'Loss':>6} {'WR%':>7} {'Sum_Ret%':>10} {'Avg_Ret%':>10} {'Total_PnL':>12} {'Max_Win':>10} {'Max_Loss':>10}")
        print(f"  {'-'*6} {'-'*7} {'-'*6} {'-'*6} {'-'*7} {'-'*10} {'-'*10} {'-'*12} {'-'*10} {'-'*10}")

        for _, row in yearly_df.iterrows():
            print(f"  {int(row['Year']):<6} {int(row['Trades']):>7} {int(row['Wins']):>6} {int(row['Losses']):>6} {row['WR%']:>7.1f} {row['Sum_Ret%']:>10.2f} {row['Avg_Ret%']:>10.2f} {row['Total_PnL']:>12,.0f} {row['Max_Win']:>10,.0f} {row['Max_Loss']:>10,.0f}")

        # Summary row
        total_trades = yearly_df['Trades'].sum()
        total_wins = yearly_df['Wins'].sum()
        total_wr = (total_wins / total_trades * 100) if total_trades > 0 else 0
        total_sum_ret = yearly_df['Sum_Ret%'].sum()
        total_pnl = yearly_df['Total_PnL'].sum()
        print(f"  {'TOTAL':<6} {int(total_trades):>7} {int(total_wins):>6} {int(total_trades - total_wins):>6} {total_wr:>7.1f} {total_sum_ret:>10.2f} {'':>10} {total_pnl:>12,.0f}")

print(f"\n{'='*80}")
print("ANALYSIS COMPLETE")
print(f"{'='*80}")
