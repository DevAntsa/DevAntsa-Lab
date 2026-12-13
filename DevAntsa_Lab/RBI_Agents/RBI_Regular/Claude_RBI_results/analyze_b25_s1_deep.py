"""Deep analysis of CB25_S1_AmplifiedMultiSignalCCI on SOL-4h
Yearly P&L, signal breakdown, win rate by year, win rate by signal, monthly heatmap."""
import pandas as pd
import numpy as np
import os, sys

# Execute strategy file to get class
exec(open(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\strategies\CB25_S1_AmplifiedMultiSignalCCI_FAIL_208.8pct.py').read())

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
from backtesting import Backtest

fpath = os.path.join(DATA_DIR, 'SOL-USD-4h.csv')
df = pd.read_csv(fpath, parse_dates=['datetime'])
df = df.rename(columns={'datetime': 'Date', 'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
df = df.set_index('Date')
df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()

bt = Backtest(df, AmplifiedMultiSignalCCI, cash=1_000_000, commission=0.001, exclusive_orders=False)
stats = bt.run()

trades = stats['_trades']
equity = stats['_equity_curve']

# ==========================================
print("=" * 70)
print("  CB25_S1_AmplifiedMultiSignalCCI -- DEEP ANALYSIS (SOL-USD-4h)")
print("=" * 70)

# Overall stats
print(f"\n  Return: +{stats['Return [%]']:.1f}%")
print(f"  Sharpe: {stats['Sharpe Ratio']:.4f}")
print(f"  Sortino: {stats['Sortino Ratio']:.2f}")
print(f"  Calmar: {stats['Calmar Ratio']:.2f}")
print(f"  Max DD: {stats['Max. Drawdown [%]']:.2f}%")
print(f"  Trades: {stats['# Trades']}")
print(f"  Win Rate: {stats['Win Rate [%]']:.1f}%")
print(f"  Profit Factor: {stats['Profit Factor']:.2f}")
print(f"  SQN: {stats['SQN']:.2f}")
print(f"  Expectancy: {stats['Expectancy [%]']:.2f}%")

# ==========================================
print("\n" + "=" * 70)
print("  YEARLY P&L BREAKDOWN")
print("=" * 70)

# SOL buy & hold for comparison
sol_start_prices = {2021: 1.84, 2022: 177.28, 2023: 9.97, 2024: 101.74, 2025: 189.31, 2026: 189.31}
sol_end_prices = {2021: 177.28, 2022: 9.97, 2023: 101.74, 2024: 189.31, 2025: 123.89, 2026: 123.89}

years = sorted(trades['EntryTime'].dt.year.unique())
print(f"\n  {'Year':<6} {'Trades':>7} {'Wins':>5} {'WR%':>6} {'PnL':>14} {'AvgWin':>10} {'AvgLoss':>10} {'BestTrade':>12} {'WorstTrade':>12}")
print("  " + "-" * 90)

total_trades = 0
total_wins = 0
for yr in years:
    yr_trades = trades[trades['EntryTime'].dt.year == yr]
    n = len(yr_trades)
    wins = (yr_trades['PnL'] > 0).sum()
    losses = (yr_trades['PnL'] <= 0).sum()
    wr = wins / n * 100 if n > 0 else 0
    pnl = yr_trades['PnL'].sum()

    win_trades = yr_trades[yr_trades['PnL'] > 0]
    loss_trades = yr_trades[yr_trades['PnL'] <= 0]
    avg_win = win_trades['PnL'].mean() if len(win_trades) > 0 else 0
    avg_loss = loss_trades['PnL'].mean() if len(loss_trades) > 0 else 0
    best = yr_trades['PnL'].max()
    worst = yr_trades['PnL'].min()

    total_trades += n
    total_wins += wins

    print(f"  {yr:<6} {n:>7} {wins:>5} {wr:>5.1f}% ${pnl:>12,.0f} ${avg_win:>9,.0f} ${avg_loss:>9,.0f} ${best:>11,.0f} ${worst:>11,.0f}")

print("  " + "-" * 90)
total_wr = total_wins / total_trades * 100 if total_trades > 0 else 0
total_pnl = trades['PnL'].sum()
print(f"  {'ALL':<6} {total_trades:>7} {total_wins:>5} {total_wr:>5.1f}% ${total_pnl:>12,.0f}")

# ==========================================
print("\n" + "=" * 70)
print("  YEARLY EQUITY GROWTH (start/end equity)")
print("=" * 70)

equity_vals = equity['Equity']
for yr in years:
    yr_start = equity_vals[equity_vals.index.year == yr]
    if len(yr_start) > 0:
        start_eq = yr_start.iloc[0]
        end_eq = yr_start.iloc[-1]
        yr_ret = (end_eq / start_eq - 1) * 100
        print(f"  {yr}: ${start_eq:>14,.0f} -> ${end_eq:>14,.0f} ({yr_ret:+.1f}%)")

# ==========================================
print("\n" + "=" * 70)
print("  SIGNAL BREAKDOWN (all years)")
print("=" * 70)

# Try to determine signal from Tag column or entry print parsing
# Since we stored entry_signal, let's check if Tag is available
if 'Tag' in trades.columns:
    for sig in ['CCI', 'WR', 'ROC']:
        sig_trades = trades[trades['Tag'].str.contains(sig, na=False)]
        if len(sig_trades) > 0:
            n = len(sig_trades)
            wins = (sig_trades['PnL'] > 0).sum()
            wr = wins / n * 100
            pnl = sig_trades['PnL'].sum()
            avg_pnl = sig_trades['PnL'].mean()
            print(f"  {sig:>4}: {n:>4} trades | WR: {wr:>5.1f}% | PnL: ${pnl:>12,.0f} | Avg: ${avg_pnl:>8,.0f}")
    print("  (Note: Tag column may not contain signal info)")

# ==========================================
print("\n" + "=" * 70)
print("  WIN RATE BY YEAR x SIGNAL (approximate from trade size)")
print("=" * 70)

# Since we can't get signal tag reliably, approximate from position size
# CCI = 2.2% risk -> largest positions, WR = 1.1% -> medium, ROC = 0.5% -> smallest
# With 1.3x stop, typical sizes: CCI ~large, WR ~medium, ROC ~small
# We can bucket by Size column
if 'Size' in trades.columns:
    # Classify by relative size
    sizes = trades['Size'].values
    median_size = np.median(sizes)

    def classify_signal(size):
        if size > median_size * 1.3:
            return 'CCI'
        elif size > median_size * 0.6:
            return 'WR'
        else:
            return 'ROC'

    trades_copy = trades.copy()
    trades_copy['Signal'] = trades_copy['Size'].apply(classify_signal)
    trades_copy['Year'] = trades_copy['EntryTime'].dt.year
    trades_copy['Win'] = trades_copy['PnL'] > 0

    print(f"\n  {'Year':<6}", end="")
    signals = ['CCI', 'WR', 'ROC']
    for sig in signals:
        print(f"  {sig+' (n)':>10} {sig+' WR%':>8}", end="")
    print()
    print("  " + "-" * 70)

    for yr in years:
        yr_data = trades_copy[trades_copy['Year'] == yr]
        print(f"  {yr:<6}", end="")
        for sig in signals:
            sig_data = yr_data[yr_data['Signal'] == sig]
            n = len(sig_data)
            wr = (sig_data['Win'].sum() / n * 100) if n > 0 else 0
            print(f"  {n:>10} {wr:>7.1f}%", end="")
        print()

# ==========================================
print("\n" + "=" * 70)
print("  MONTHLY P&L HEATMAP")
print("=" * 70)

trades_copy2 = trades.copy()
trades_copy2['Year'] = trades_copy2['EntryTime'].dt.year
trades_copy2['Month'] = trades_copy2['EntryTime'].dt.month

monthly = trades_copy2.groupby(['Year', 'Month']).agg(
    n=('PnL', 'count'),
    pnl=('PnL', 'sum'),
    wr=('PnL', lambda x: (x > 0).sum() / len(x) * 100)
).reset_index()

print(f"\n  {'Year':<6}", end="")
for m in range(1, 13):
    print(f"  {'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[m-1]:>8}", end="")
print()
print("  " + "-" * 105)

for yr in years:
    yr_data = monthly[monthly['Year'] == yr]
    print(f"  {yr:<6}", end="")
    for m in range(1, 13):
        m_data = yr_data[yr_data['Month'] == m]
        if len(m_data) > 0:
            pnl = m_data['pnl'].iloc[0]
            n = m_data['n'].iloc[0]
            if pnl >= 0:
                print(f"  ${pnl/1000:>5.0f}k({n:>1.0f})", end="")
            else:
                print(f"  ${pnl/1000:>5.0f}k({n:>1.0f})", end="")
        else:
            print(f"  {'---':>8}", end="")
    print()

# ==========================================
print("\n" + "=" * 70)
print("  TRADE DURATION ANALYSIS")
print("=" * 70)

if 'EntryTime' in trades.columns and 'ExitTime' in trades.columns:
    durations = (trades['ExitTime'] - trades['EntryTime']).dt.total_seconds() / 3600  # hours
    bars_approx = durations / 4  # 4h bars

    win_trades = trades[trades['PnL'] > 0]
    loss_trades = trades[trades['PnL'] <= 0]

    win_dur = (win_trades['ExitTime'] - win_trades['EntryTime']).dt.total_seconds() / 3600 / 4
    loss_dur = (loss_trades['ExitTime'] - loss_trades['EntryTime']).dt.total_seconds() / 3600 / 4

    print(f"\n  Overall: {bars_approx.mean():.1f} bars avg ({bars_approx.min():.0f} - {bars_approx.max():.0f})")
    print(f"  Winners: {win_dur.mean():.1f} bars avg ({win_dur.min():.0f} - {win_dur.max():.0f})")
    print(f"  Losers:  {loss_dur.mean():.1f} bars avg ({loss_dur.min():.0f} - {loss_dur.max():.0f})")

# ==========================================
print("\n" + "=" * 70)
print("  DRAWDOWN ANALYSIS")
print("=" * 70)

eq = equity['Equity']
running_max = eq.cummax()
dd = (eq - running_max) / running_max * 100

# Top 5 drawdowns
dd_periods = []
in_dd = False
dd_start = None
for i in range(len(dd)):
    if dd.iloc[i] < 0 and not in_dd:
        in_dd = True
        dd_start = dd.index[i]
    elif dd.iloc[i] >= 0 and in_dd:
        in_dd = False
        dd_min = dd[dd_start:dd.index[i]].min()
        dd_min_date = dd[dd_start:dd.index[i]].idxmin()
        dd_periods.append((dd_start, dd.index[i], dd_min_date, dd_min))

dd_periods.sort(key=lambda x: x[3])
print("\n  Top 5 Drawdowns:")
for i, (start, end, trough, depth) in enumerate(dd_periods[:5]):
    duration = (end - start).days
    print(f"  #{i+1}: {depth:>6.2f}% | {start.strftime('%Y-%m-%d')} to {end.strftime('%Y-%m-%d')} ({duration}d) | Trough: {trough.strftime('%Y-%m-%d')}")

# ==========================================
print("\n" + "=" * 70)
print("  COMPARISON vs RECORD #16 (2% risk, 1.5x stop, 0.5 cap)")
print("=" * 70)

print(f"\n  {'Metric':<20} {'Record #16':>15} {'B25 S1 Amp':>15} {'Delta':>10}")
print("  " + "-" * 60)
comparisons = [
    ('Sharpe', 1.92, stats['Sharpe Ratio']),
    ('Return%', 135.3, stats['Return [%]']),
    ('Max DD%', -3.88, stats['Max. Drawdown [%]']),
    ('Trades', 147, stats['# Trades']),
    ('Win Rate%', 81.6, stats['Win Rate [%]']),
    ('SQN', 8.28, stats['SQN']),
    ('Profit Factor', 11.79, stats['Profit Factor']),
    ('Sortino', 6.25, stats['Sortino Ratio']),
    ('Calmar', 4.67, stats['Calmar Ratio']),
]
for name, rec, amp in comparisons:
    delta = amp - rec
    print(f"  {name:<20} {rec:>15.2f} {amp:>15.2f} {delta:>+10.2f}")

print("\n" + "=" * 70)
print("  ANALYSIS COMPLETE")
print("=" * 70)
