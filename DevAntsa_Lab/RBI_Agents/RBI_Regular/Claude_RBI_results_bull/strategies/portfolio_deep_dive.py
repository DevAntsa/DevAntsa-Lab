"""Deep dive analysis of the 3 bull portfolio strategies -- yearly trades, WR, P&L."""
import pandas as pd
import numpy as np
import os
import importlib.util
from backtesting import Backtest

STRAT_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies'
DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

# Load strategy classes
def load_class(filename, classname):
    spec = importlib.util.spec_from_file_location("mod", os.path.join(STRAT_DIR, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, classname)

strategies = [
    {
        'name': 'BB21_S3 ElasticMultiSignal',
        'file': 'BB21_S3_ElasticMultiSignalPortfolio_RECORD_201.0pct.py',
        'cls_name': 'ElasticMultiSignalPortfolio',
        'asset': 'SOL-USD-4h.csv',
        'asset_label': 'SOL 4h',
    },
    {
        'name': 'BB23_S2 BTCDonchianModern',
        'file': 'BB23_S2_BTCDonchianModern_QUAL_58.0pct.py',
        'cls_name': 'BTCDonchianModern',
        'asset': 'BTC-USD-4h.csv',
        'asset_label': 'BTC 4h',
    },
    {
        'name': 'BB23_S3 ETHKeltnerModern',
        'file': 'BB23_S3_ETHKeltnerModern_QUAL_24.8pct.py',
        'cls_name': 'ETHKeltnerModern',
        'asset': 'ETH-USD-4h.csv',
        'asset_label': 'ETH 4h',
    },
]

for s in strategies:
    print(f"\n{'='*90}")
    print(f"  {s['name']}  |  {s['asset_label']}")
    print(f"{'='*90}")

    StratClass = load_class(s['file'], s['cls_name'])

    fpath = os.path.join(DATA_DIR, s['asset'])
    df = pd.read_csv(fpath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    bt = Backtest(df, StratClass, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    stats = bt.run(VERBOSE=False)

    # Overall stats
    ret = stats['Return [%]']
    sharpe = stats['Sharpe Ratio']
    dd = stats['Max. Drawdown [%]']
    trades_total = stats['# Trades']
    wr = stats['Win Rate [%]']
    exp = stats.get('Expectancy [%]', float('nan'))
    avg_trade = stats.get('Avg. Trade [%]', float('nan'))
    best_trade = stats.get('Best Trade [%]', float('nan'))
    worst_trade = stats.get('Worst Trade [%]', float('nan'))
    avg_dur = stats.get('Avg. Trade Duration', 'N/A')
    profit_factor = stats.get('Profit Factor', float('nan'))
    sortino = stats.get('Sortino Ratio', float('nan'))
    calmar = stats.get('Calmar Ratio', float('nan'))

    print(f"\n  OVERALL STATS:")
    print(f"  {'Return:':>20} {ret:+.2f}%")
    print(f"  {'Sharpe Ratio:':>20} {sharpe:.3f}" if sharpe == sharpe else f"  {'Sharpe Ratio:':>20} NaN")
    print(f"  {'Sortino Ratio:':>20} {sortino:.3f}" if sortino == sortino else f"  {'Sortino Ratio:':>20} NaN")
    print(f"  {'Max Drawdown:':>20} {dd:.2f}%")
    print(f"  {'Total Trades:':>20} {trades_total}")
    print(f"  {'Win Rate:':>20} {wr:.1f}%" if wr == wr else f"  {'Win Rate:':>20} NaN")
    print(f"  {'Profit Factor:':>20} {profit_factor:.2f}" if profit_factor == profit_factor else f"  {'Profit Factor:':>20} NaN")
    print(f"  {'Avg Trade:':>20} {avg_trade:.2f}%" if avg_trade == avg_trade else f"  {'Avg Trade:':>20} NaN")
    print(f"  {'Best Trade:':>20} {best_trade:+.2f}%" if best_trade == best_trade else f"  {'Best Trade:':>20} NaN")
    print(f"  {'Worst Trade:':>20} {worst_trade:+.2f}%" if worst_trade == worst_trade else f"  {'Worst Trade:':>20} NaN")
    print(f"  {'Avg Duration:':>20} {avg_dur}")

    # Yearly equity P&L
    equity = stats['_equity_curve']['Equity']
    yearly_eq = equity.resample('YE').last().pct_change() * 100

    # Parse individual trades
    trades_df = stats['_trades']
    if len(trades_df) > 0:
        trades_df = trades_df.copy()
        trades_df['EntryTime'] = pd.to_datetime(trades_df['EntryTime'])
        trades_df['ExitTime'] = pd.to_datetime(trades_df['ExitTime'])
        trades_df['Year'] = trades_df['ExitTime'].dt.year
        trades_df['Win'] = trades_df['PnL'] > 0

        years = sorted(trades_df['Year'].unique())

        print(f"\n  YEARLY BREAKDOWN:")
        print(f"  {'Year':>6} | {'Trades':>7} | {'Wins':>5} | {'Losses':>6} | {'WR%':>6} | {'Equity P&L':>10} | {'Avg PnL%':>9} | {'Best%':>8} | {'Worst%':>8}")
        print(f"  {'-'*82}")

        for year in years:
            yr_trades = trades_df[trades_df['Year'] == year]
            n_trades = len(yr_trades)
            n_wins = yr_trades['Win'].sum()
            n_losses = n_trades - n_wins
            yr_wr = (n_wins / n_trades * 100) if n_trades > 0 else 0

            # Equity P&L for this year
            eq_pnl = yearly_eq.get(pd.Timestamp(f'{year}-12-31'), float('nan'))
            if eq_pnl != eq_pnl:
                # Try to compute manually
                yr_start = equity.loc[equity.index.year == year]
                if len(yr_start) > 0:
                    prev_year = equity.loc[equity.index.year == year - 1]
                    if len(prev_year) > 0:
                        eq_pnl = (yr_start.iloc[-1] / prev_year.iloc[-1] - 1) * 100
                    else:
                        eq_pnl = (yr_start.iloc[-1] / yr_start.iloc[0] - 1) * 100

            eq_str = f"{eq_pnl:+.1f}%" if eq_pnl == eq_pnl else "N/A"

            # Trade-level stats
            if n_trades > 0 and 'ReturnPct' in yr_trades.columns:
                avg_pnl = yr_trades['ReturnPct'].mean()
                best = yr_trades['ReturnPct'].max()
                worst = yr_trades['ReturnPct'].min()
                avg_str = f"{avg_pnl:+.2f}%"
                best_str = f"{best:+.2f}%"
                worst_str = f"{worst:+.2f}%"
            elif n_trades > 0:
                # Use PnL as percentage of entry value
                avg_pnl_abs = yr_trades['PnL'].mean()
                avg_str = f"${avg_pnl_abs:+,.0f}"
                best_str = f"${yr_trades['PnL'].max():+,.0f}"
                worst_str = f"${yr_trades['PnL'].min():+,.0f}"
            else:
                avg_str = "N/A"
                best_str = "N/A"
                worst_str = "N/A"

            print(f"  {year:>6} | {n_trades:>7} | {n_wins:>5} | {n_losses:>6} | {yr_wr:>5.1f}% | {eq_str:>10} | {avg_str:>9} | {best_str:>8} | {worst_str:>8}")

        # Monthly trade distribution
        trades_df['Month'] = trades_df['ExitTime'].dt.month
        monthly_counts = trades_df.groupby('Month').size()
        monthly_wr = trades_df.groupby('Month')['Win'].mean() * 100

        print(f"\n  MONTHLY DISTRIBUTION (avg across all years):")
        print(f"  {'Month':>7} | {'Trades':>7} | {'Avg WR%':>8}")
        print(f"  {'-'*30}")
        for m in range(1, 13):
            month_name = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m-1]
            cnt = monthly_counts.get(m, 0)
            wr_m = monthly_wr.get(m, 0)
            print(f"  {month_name:>7} | {cnt:>7} | {wr_m:>7.1f}%")

        # Trade duration stats
        trades_df['Duration_bars'] = (trades_df['ExitTime'] - trades_df['EntryTime']).dt.total_seconds() / (4 * 3600)
        print(f"\n  TRADE DURATION:")
        print(f"    Avg: {trades_df['Duration_bars'].mean():.1f} bars ({trades_df['Duration_bars'].mean()*4:.0f}h)")
        print(f"    Median: {trades_df['Duration_bars'].median():.1f} bars")
        print(f"    Max: {trades_df['Duration_bars'].max():.0f} bars")
        print(f"    Min: {trades_df['Duration_bars'].min():.0f} bars")

        # Win/loss duration comparison
        wins = trades_df[trades_df['Win']]
        losses = trades_df[~trades_df['Win']]
        if len(wins) > 0:
            print(f"    Avg winner duration: {wins['Duration_bars'].mean():.1f} bars")
        if len(losses) > 0:
            print(f"    Avg loser duration: {losses['Duration_bars'].mean():.1f} bars")

print(f"\n{'='*90}")
print("DEEP DIVE COMPLETE")
print("="*90)
