"""Quick yearly P&L analysis for CB24_S2_MultiSignalTieredCCI on SOL"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest

# Execute strategy file to get class
exec(open(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\strategies\CB24_S2_MultiSignalTieredCCI_RECORD_135.3pct.py').read())

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

fpath = os.path.join(DATA_DIR, 'SOL-USD-4h.csv')
df = pd.read_csv(fpath, parse_dates=['datetime'])
df = df.rename(columns={'datetime': 'Date', 'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
df = df.set_index('Date')
df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()

bt = Backtest(df, MultiSignalTieredCCI, cash=1_000_000, commission=0.001, exclusive_orders=False)
stats = bt.run()

trades = stats['_trades']
equity = stats['_equity_curve']

print("=" * 60)
print("  YEARLY P&L BREAKDOWN: MultiSignalTieredCCI on SOL-USD-4h")
print("=" * 60)

years = sorted(trades['EntryTime'].dt.year.unique())
for yr in years:
    yr_trades = trades[trades['EntryTime'].dt.year == yr]
    n = len(yr_trades)
    pnl = yr_trades['PnL'].sum()
    ret_pct = yr_trades['ReturnPct'].sum()
    wins = (yr_trades['PnL'] > 0).sum()
    wr = wins / n * 100 if n > 0 else 0
    print(f"  {yr}: {n:3d} trades | PnL: ${pnl:>12,.0f} | Ret: {ret_pct:>7.1f}% | WR: {wr:.0f}%")

print("-" * 60)
total = len(trades)
total_pnl = trades['PnL'].sum()
total_ret = trades['ReturnPct'].sum()
total_wr = (trades['PnL'] > 0).sum() / total * 100
print(f"  ALL:  {total:3d} trades | PnL: ${total_pnl:>12,.0f} | Ret: {total_ret:>7.1f}% | WR: {total_wr:.0f}%")

# Signal breakdown
print("\n" + "=" * 60)
print("  SIGNAL BREAKDOWN")
print("=" * 60)
for sig in ['CCI', 'WR', 'ROC']:
    sig_trades = trades[trades['Tag'].str.contains(sig, na=False)] if 'Tag' in trades.columns else pd.DataFrame()
    if len(sig_trades) > 0:
        n = len(sig_trades)
        pnl = sig_trades['PnL'].sum()
        wr = (sig_trades['PnL'] > 0).sum() / n * 100
        print(f"  {sig:3s}: {n:3d} trades | PnL: ${pnl:>12,.0f} | WR: {wr:.0f}%")
