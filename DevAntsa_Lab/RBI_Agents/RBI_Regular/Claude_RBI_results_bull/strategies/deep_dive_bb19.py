"""Deep dive analysis of BB19_S3_ElasticQualityRisk on SOL-4h"""
import pandas as pd
import numpy as np
import os
import importlib.util
from backtesting import Backtest

spec = importlib.util.spec_from_file_location("bb19", os.path.join(os.path.dirname(__file__), "BB19_S3_ElasticQualityRisk_RECORD_201.5pct.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
ElasticQualityRisk = mod.ElasticQualityRisk

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
fpath = os.path.join(DATA_DIR, 'SOL-USD-4h.csv')
df = pd.read_csv(fpath)
df = df.rename(columns={'datetime': 'Date'})
df['Date'] = pd.to_datetime(df['Date'])
df = df.set_index('Date')

bt = Backtest(df, ElasticQualityRisk, cash=1_000_000, commission=0.0005, exclusive_orders=False)
stats = bt.run()

equity = stats['_equity_curve']['Equity']
trades_df = stats['_trades']

print("=" * 70)
print("DEEP DIVE: BB19_S3_ElasticQualityRisk (RECORD #13) on SOL-4h")
print("=" * 70)

# 1. YEARLY P&L BREAKDOWN
print("\n--- YEARLY P&L BREAKDOWN ---")
yearly_eq = equity.resample('YE').agg(['first', 'last', 'max', 'min'])
yearly_eq.columns = ['start', 'end', 'peak', 'trough']
for idx, row in yearly_eq.iterrows():
    yr = idx.year
    ret = (row['end'] / row['start'] - 1) * 100
    intra_dd = (row['trough'] / row['peak'] - 1) * 100
    print(f"  {yr}: {ret:+7.1f}%  | Start: ${row['start']:,.0f}  End: ${row['end']:,.0f}  Peak: ${row['peak']:,.0f}  Intra-yr DD: {intra_dd:.1f}%")

# 2. MONTHLY P&L HEATMAP
print("\n--- MONTHLY P&L HEATMAP ---")
monthly_eq = equity.resample('ME').last()
monthly_ret = monthly_eq.pct_change() * 100
print(f"  {'Year':>6}", end="")
for m in range(1, 13):
    print(f"  {m:>6}", end="")
print(f"  {'TOTAL':>7}")
for yr in sorted(monthly_ret.index.year.unique()):
    yr_data = monthly_ret[monthly_ret.index.year == yr]
    print(f"  {yr:>6}", end="")
    yr_total = 0
    for m in range(1, 13):
        month_data = yr_data[yr_data.index.month == m]
        if len(month_data) > 0:
            v = month_data.iloc[0]
            yr_total += v
            print(f"  {v:+6.1f}", end="")
        else:
            print(f"  {'---':>6}", end="")
    print(f"  {yr_total:+7.1f}")

# 3. TRADES PER YEAR
print("\n--- TRADES PER YEAR ---")
if len(trades_df) > 0:
    trades_df['Year'] = trades_df['EntryTime'].dt.year
    for yr, grp in trades_df.groupby('Year'):
        wins = (grp['PnL'] > 0).sum()
        losses = (grp['PnL'] <= 0).sum()
        total = len(grp)
        wr = wins / total * 100 if total > 0 else 0
        avg_pnl = grp['PnL'].mean()
        total_pnl = grp['PnL'].sum()
        print(f"  {yr}: {total:>4} trades | W={wins:>3} L={losses:>3} | WR={wr:5.1f}% | Avg PnL=${avg_pnl:>10,.0f} | Total PnL=${total_pnl:>12,.0f}")

# 4. TOP 5 DRAWDOWNS
print("\n--- TOP 5 DRAWDOWNS ---")
running_max = equity.cummax()
drawdown = (equity / running_max - 1) * 100
in_dd = False
dd_periods = []
for i in range(len(drawdown)):
    if drawdown.iloc[i] < 0 and not in_dd:
        in_dd = True
        dd_start = drawdown.index[i]
        dd_min = drawdown.iloc[i]
        dd_trough = drawdown.index[i]
    elif in_dd:
        if drawdown.iloc[i] < dd_min:
            dd_min = drawdown.iloc[i]
            dd_trough = drawdown.index[i]
        if drawdown.iloc[i] >= 0:
            in_dd = False
            dd_periods.append({
                'start': dd_start,
                'trough': dd_trough,
                'end': drawdown.index[i],
                'dd': dd_min,
                'duration_days': (drawdown.index[i] - dd_start).days
            })
if in_dd:
    dd_periods.append({
        'start': dd_start,
        'trough': dd_trough,
        'end': drawdown.index[-1],
        'dd': dd_min,
        'duration_days': (drawdown.index[-1] - dd_start).days
    })
dd_periods.sort(key=lambda x: x['dd'])
for i, dd_p in enumerate(dd_periods[:5]):
    print(f"  #{i+1}: {dd_p['dd']:.2f}% | {dd_p['start'].strftime('%Y-%m-%d')} -> {dd_p['trough'].strftime('%Y-%m-%d')} -> recovered {dd_p['end'].strftime('%Y-%m-%d')} | {dd_p['duration_days']} days")

# 5. STREAK ANALYSIS
print("\n--- STREAK ANALYSIS ---")
if len(trades_df) > 0:
    wins_losses = (trades_df['PnL'] > 0).astype(int).values
    max_win_streak = 0
    max_loss_streak = 0
    curr_win = 0
    curr_loss = 0
    for wl in wins_losses:
        if wl == 1:
            curr_win += 1
            curr_loss = 0
            max_win_streak = max(max_win_streak, curr_win)
        else:
            curr_loss += 1
            curr_win = 0
            max_loss_streak = max(max_loss_streak, curr_loss)
    print(f"  Max winning streak: {max_win_streak}")
    print(f"  Max losing streak: {max_loss_streak}")

# 6. WIN/LOSS SIZE DISTRIBUTION
print("\n--- WIN/LOSS SIZE DISTRIBUTION ---")
if len(trades_df) > 0:
    wins = trades_df[trades_df['PnL'] > 0]['PnL']
    losses = trades_df[trades_df['PnL'] <= 0]['PnL']
    print(f"  Winners: {len(wins)} trades")
    if len(wins) > 0:
        print(f"    Avg: ${wins.mean():,.0f} | Med: ${wins.median():,.0f} | Max: ${wins.max():,.0f} | Min: ${wins.min():,.0f}")
    print(f"  Losers: {len(losses)} trades")
    if len(losses) > 0:
        print(f"    Avg: ${losses.mean():,.0f} | Med: ${losses.median():,.0f} | Worst: ${losses.min():,.0f} | Best: ${losses.max():,.0f}")

# 7. RISK-ADJUSTED METRICS
print("\n--- RISK-ADJUSTED METRICS ---")
print(f"  Sharpe Ratio: {stats['Sharpe Ratio']:.4f}")
print(f"  Sortino Ratio: {stats.get('Sortino Ratio', 'N/A')}")
print(f"  Calmar Ratio: {stats['Return [%]'] / abs(stats['Max. Drawdown [%]']):.2f}")
print(f"  SQN: {stats.get('SQN', 'N/A')}")
print(f"  Profit Factor: {stats.get('Profit Factor', 'N/A')}")

# 8. CONSISTENCY
print("\n--- CONSISTENCY METRICS ---")
neg_months = (monthly_ret < 0).sum()
pos_months = (monthly_ret > 0).sum()
total_months = len(monthly_ret.dropna())
print(f"  Positive months: {pos_months}/{total_months} ({pos_months/total_months*100:.0f}%)")
print(f"  Negative months: {neg_months}/{total_months} ({neg_months/total_months*100:.0f}%)")
print(f"  Best month: {monthly_ret.max():+.1f}%")
print(f"  Worst month: {monthly_ret.min():+.1f}%")

# 9. COMPARISON WITH RECORD #12
print("\n--- COMPARISON WITH RECORD #12 ---")
print(f"  #12: S=1.52, +211.2%, DD=-9.66%, 234 trades, WR=65.0%, comp=73.0")
print(f"  #13: S=1.57, +201.5%, DD=-9.44%, 234 trades, WR=65.0%, comp=73.6")
print(f"  Delta: S+0.05, Ret-9.7%, DD+0.22%, comp+0.6")

print("\n" + "=" * 70)
print("DONE")
