"""Deep dive analysis of Record #14: BB21_S3_ElasticMultiSignalPortfolio on SOL-4h"""
import pandas as pd
import numpy as np
import os
import sys
import importlib.util

# Load the strategy module (filename has special chars)
strategy_path = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies\BB21_S3_ElasticMultiSignalPortfolio_RECORD_201.0pct.py'
spec = importlib.util.spec_from_file_location("bb21_s3", strategy_path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
ElasticMultiSignalPortfolio = mod.ElasticMultiSignalPortfolio

from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
df = pd.read_csv(os.path.join(DATA_DIR, 'SOL-USD-4h.csv'))
df = df.rename(columns={'datetime': 'Date'})
df['Date'] = pd.to_datetime(df['Date'])
df = df.set_index('Date')

bt = Backtest(df, ElasticMultiSignalPortfolio, cash=1_000_000, commission=0.0005, exclusive_orders=False)
stats = bt.run()

print("=" * 70)
print("DEEP DIVE: Record #14 - BB21_S3_ElasticMultiSignalPortfolio on SOL-4h")
print("=" * 70)

# Overall stats
print(f"\nReturn: {stats['Return [%]']:.2f}%")
print(f"Sharpe: {stats['Sharpe Ratio']:.4f}")
print(f"Max DD: {stats['Max. Drawdown [%]']:.2f}%")
print(f"Trades: {stats['# Trades']}")
print(f"Win Rate: {stats['Win Rate [%]']:.1f}%")
sortino = stats.get('Sortino Ratio', float('nan'))
print(f"Sortino: {sortino:.4f}" if sortino == sortino else "Sortino: NaN")
pf = stats.get('Profit Factor', float('nan'))
print(f"Profit Factor: {pf:.4f}" if pf == pf else "Profit Factor: NaN")
sqn = stats.get('SQN', float('nan'))
print(f"SQN: {sqn:.4f}" if sqn == sqn else "SQN: NaN")
calmar = stats.get('Calmar Ratio', float('nan'))
print(f"Calmar: {calmar:.4f}" if calmar == calmar else "Calmar: NaN")

# Yearly P&L
equity = stats['_equity_curve']['Equity']
yearly = equity.resample('YE').last().pct_change() * 100
print(f"\n--- YEARLY P&L ---")
for year, ret in yearly.items():
    if ret == ret:
        print(f"  {year.year}: {ret:+.2f}%")

# Monthly P&L
monthly = equity.resample('ME').last().pct_change() * 100
print(f"\n--- MONTHLY P&L ---")
neg_months = 0
total_months = 0
for month, ret in monthly.items():
    if ret == ret:
        total_months += 1
        if ret < 0:
            neg_months += 1
        print(f"  {month.strftime('%Y-%m')}: {ret:+.2f}%")

print(f"\nNegative months: {neg_months}/{total_months} ({neg_months/total_months*100:.1f}%)")

# Drawdown analysis
eq = equity.copy()
peak = eq.expanding().max()
dd = (eq - peak) / peak * 100
print(f"\n--- DRAWDOWN ANALYSIS ---")
print(f"Max Drawdown: {dd.min():.2f}%")
print(f"Max DD Date: {dd.idxmin()}")

# Find top 5 drawdowns
dd_periods = []
in_dd = False
dd_start = None
for i in range(len(dd)):
    if dd.iloc[i] < -0.5 and not in_dd:
        in_dd = True
        dd_start = dd.index[i]
    elif dd.iloc[i] >= -0.1 and in_dd:
        in_dd = False
        dd_min = dd.loc[dd_start:dd.index[i]].min()
        dd_periods.append((dd_start, dd.index[i], dd_min))

dd_periods.sort(key=lambda x: x[2])
print(f"\nTop 5 drawdown periods:")
for start, end, depth in dd_periods[:5]:
    duration = (end - start).days
    print(f"  {start.strftime('%Y-%m-%d')} to {end.strftime('%Y-%m-%d')}: {depth:.2f}% ({duration} days)")

# Trade analysis
trades = stats['_trades']
print(f"\n--- TRADE ANALYSIS ---")
print(f"Total trades: {len(trades)}")
print(f"Avg trade duration: {trades['Duration'].mean()}")
print(f"Avg PnL: {trades['PnL'].mean():.2f}")
print(f"Avg return per trade: {trades['ReturnPct'].mean():.2f}%")
print(f"Best trade: {trades['ReturnPct'].max():.2f}%")
print(f"Worst trade: {trades['ReturnPct'].min():.2f}%")

# Trades by year
print(f"\n--- TRADES BY YEAR ---")
trades_copy = trades.copy()
trades_copy['Year'] = pd.to_datetime(trades_copy['ExitTime']).dt.year
for year in sorted(trades_copy['Year'].unique()):
    yt = trades_copy[trades_copy['Year'] == year]
    print(f"  {year}: {len(yt)} trades, WR={yt['ReturnPct'].gt(0).mean()*100:.1f}%, "
          f"avg={yt['ReturnPct'].mean():.2f}%, total PnL=${yt['PnL'].sum():,.0f}")

# SMA200 B&H benchmark
sma200_col = df['Close'].rolling(200).mean()
benchmark_equity = 1_000_000
in_market = False
entry_px = 0
for i in range(200, len(df)):
    if not in_market and df['Close'].iloc[i] > sma200_col.iloc[i]:
        in_market = True
        entry_px = df['Close'].iloc[i]
    elif in_market and df['Close'].iloc[i] < sma200_col.iloc[i]:
        in_market = False
        benchmark_equity *= df['Close'].iloc[i] / entry_px
if in_market:
    benchmark_equity *= df['Close'].iloc[-1] / entry_px
sma200_ret = (benchmark_equity / 1_000_000 - 1) * 100

print(f"\n--- BENCHMARK COMPARISON ---")
print(f"Strategy return: {stats['Return [%]']:.1f}%")
print(f"SMA200 B&H: {sma200_ret:.1f}%")
print(f"Alpha vs SMA200 B&H: {stats['Return [%]'] - sma200_ret:+.1f}%")
bnh_ret = (df['Close'].iloc[-1] / df['Close'].iloc[0] - 1) * 100
print(f"Pure B&H: {bnh_ret:.1f}%")
print(f"Alpha vs B&H: {stats['Return [%]'] - bnh_ret:+.1f}%")

print(f"\n{'='*70}")
print("DEEP DIVE COMPLETE")
