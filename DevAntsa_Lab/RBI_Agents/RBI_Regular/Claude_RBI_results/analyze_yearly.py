"""Quick yearly P&L analysis for AdaptiveRegimeCCI on SOL"""
import pandas as pd
import numpy as np
import sys
import os

# Add strategy dir to path and import
sys.path.insert(0, r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\strategies')
import importlib.util

spec = importlib.util.spec_from_file_location("strat",
    r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\strategies\CB08_S3_AdaptiveRegimeCCI_FAIL_95.6pct.py')
mod = importlib.util.module_from_spec(spec)

from backtesting import Backtest
# Import strategy class
exec(open(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\strategies\CB08_S3_AdaptiveRegimeCCI_FAIL_95.6pct.py').read())

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

# Load SOL data
fpath = os.path.join(DATA_DIR, 'SOL-USD-4h.csv')
df = pd.read_csv(fpath, parse_dates=['datetime'])
df = df.rename(columns={'datetime': 'Date', 'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
df = df.set_index('Date')
df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()

# Run backtest
bt = Backtest(df, AdaptiveRegimeCCI, cash=1_000_000, commission=0.001, exclusive_orders=True)
stats = bt.run()

# Extract trades
trades = stats['_trades']
equity = stats['_equity_curve']

print("=" * 70)
print("  YEARLY TRADE ANALYSIS: AdaptiveRegimeCCI on SOL-USD-4h")
print("=" * 70)

# Add year column based on entry bar
trades['EntryDate'] = df.index[trades['EntryBar']]
trades['ExitDate'] = df.index[trades['ExitBar']]
trades['Year'] = trades['EntryDate'].dt.year
trades['PnL_pct'] = trades['ReturnPct'] * 100

print(f"\nTotal trades: {len(trades)}")
print(f"Date range: {df.index[0].strftime('%Y-%m-%d')} to {df.index[-1].strftime('%Y-%m-%d')}")

print("\n--- TRADES BY YEAR ---")
for year in sorted(trades['Year'].unique()):
    yr_trades = trades[trades['Year'] == year]
    wins = yr_trades[yr_trades['ReturnPct'] > 0]
    losses = yr_trades[yr_trades['ReturnPct'] <= 0]
    total_pnl = yr_trades['PnL_pct'].sum()
    avg_pnl = yr_trades['PnL_pct'].mean()
    wr = len(wins) / len(yr_trades) * 100 if len(yr_trades) > 0 else 0

    print(f"\n  {year}: {len(yr_trades)} trades | WR: {wr:.0f}% | Total PnL: {total_pnl:+.1f}% | Avg: {avg_pnl:+.2f}%")
    print(f"    Winners: {len(wins)} (avg +{wins['PnL_pct'].mean():.2f}%)" if len(wins) > 0 else "    Winners: 0")
    print(f"    Losers:  {len(losses)} (avg {losses['PnL_pct'].mean():.2f}%)" if len(losses) > 0 else "    Losers: 0")

    # Print each trade
    for _, t in yr_trades.iterrows():
        entry_d = t['EntryDate'].strftime('%m-%d')
        exit_d = t['ExitDate'].strftime('%m-%d')
        marker = "W" if t['ReturnPct'] > 0 else "L"
        print(f"      [{marker}] {entry_d} -> {exit_d} | PnL: {t['PnL_pct']:+.2f}% | Entry: ${t['EntryPrice']:.2f}")

# Equity curve by year
print("\n\n--- EQUITY CURVE BY YEAR ---")
equity_ts = equity['Equity']
for year in range(2021, 2027):
    yr_eq = equity_ts[equity_ts.index.year == year]
    if len(yr_eq) > 0:
        start_val = yr_eq.iloc[0]
        end_val = yr_eq.iloc[-1]
        yr_return = (end_val / start_val - 1) * 100
        yr_max = yr_eq.max()
        yr_min_dd = ((yr_eq / yr_eq.cummax()) - 1).min() * 100
        print(f"  {year}: Start ${start_val:,.0f} -> End ${end_val:,.0f} | Return: {yr_return:+.1f}% | Max DD: {yr_min_dd:.1f}%")

# Quarter analysis
print("\n\n--- TRADES BY QUARTER ---")
trades['Quarter'] = trades['EntryDate'].dt.to_period('Q')
for q in sorted(trades['Quarter'].unique()):
    q_trades = trades[trades['Quarter'] == q]
    total_pnl = q_trades['PnL_pct'].sum()
    wr = len(q_trades[q_trades['ReturnPct'] > 0]) / len(q_trades) * 100 if len(q_trades) > 0 else 0
    print(f"  {q}: {len(q_trades):2d} trades | WR: {wr:.0f}% | Total PnL: {total_pnl:+.1f}%")

# SOL price context by year
print("\n\n--- SOL PRICE CONTEXT ---")
for year in range(2021, 2027):
    yr_data = df[df.index.year == year]
    if len(yr_data) > 0:
        start_p = yr_data['Close'].iloc[0]
        end_p = yr_data['Close'].iloc[-1]
        yr_bh = (end_p / start_p - 1) * 100
        print(f"  {year}: SOL ${start_p:.2f} -> ${end_p:.2f} ({yr_bh:+.1f}% B&H)")
