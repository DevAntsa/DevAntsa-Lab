"""Walk-forward validation for BB24_CFT_MultiSignalOptimized on all assets.
70/30 train/test split. Test/Train Sharpe ratio >= 70% = ROBUST."""
import pandas as pd
import numpy as np
import os
import importlib.util

spec = importlib.util.spec_from_file_location("bb24cft",
    r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies\BB24_CFT_MultiSignalOptimized.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
StratClass = mod.CFTMultiSignalOptimized

from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

for asset_file in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    fpath = os.path.join(DATA_DIR, asset_file)
    df = pd.read_csv(fpath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')
    asset = asset_file.replace('.csv', '')

    split_idx = int(len(df) * 0.70)
    train_df = df.iloc[:split_idx].copy()
    test_df = df.iloc[split_idx:].copy()

    print(f"\n{'='*80}")
    print(f"WALK-FORWARD: {asset}")
    print(f"  Full period: {df.index[0].date()} to {df.index[-1].date()} ({len(df)} bars)")
    print(f"  Train (70%): {train_df.index[0].date()} to {train_df.index[-1].date()} ({len(train_df)} bars)")
    print(f"  Test  (30%): {test_df.index[0].date()} to {test_df.index[-1].date()} ({len(test_df)} bars)")
    print(f"{'='*80}")

    bt_full = Backtest(df, StratClass, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    stats_full = bt_full.run(VERBOSE=False)

    bt_train = Backtest(train_df, StratClass, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    stats_train = bt_train.run(VERBOSE=False)

    bt_test = Backtest(test_df, StratClass, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    stats_test = bt_test.run(VERBOSE=False)

    def safe(v):
        return v if v == v else 0.0

    full_s = safe(stats_full['Sharpe Ratio'])
    full_r = stats_full['Return [%]']
    full_dd = stats_full['Max. Drawdown [%]']
    full_tr = stats_full['# Trades']
    full_wr = safe(stats_full['Win Rate [%]'])

    train_s = safe(stats_train['Sharpe Ratio'])
    train_r = stats_train['Return [%]']
    train_dd = stats_train['Max. Drawdown [%]']
    train_tr = stats_train['# Trades']
    train_wr = safe(stats_train['Win Rate [%]'])

    test_s = safe(stats_test['Sharpe Ratio'])
    test_r = stats_test['Return [%]']
    test_dd = stats_test['Max. Drawdown [%]']
    test_tr = stats_test['# Trades']
    test_wr = safe(stats_test['Win Rate [%]'])

    print(f"\n  {'':>10} {'Sharpe':>8} {'Return%':>9} {'MaxDD%':>8} {'Trades':>7} {'WR%':>6}")
    print(f"  {'-'*50}")
    print(f"  {'Full':>10} {full_s:8.3f} {full_r:9.1f} {full_dd:8.2f} {full_tr:7d} {full_wr:6.1f}")
    print(f"  {'Train 70%':>10} {train_s:8.3f} {train_r:9.1f} {train_dd:8.2f} {train_tr:7d} {train_wr:6.1f}")
    print(f"  {'Test 30%':>10} {test_s:8.3f} {test_r:9.1f} {test_dd:8.2f} {test_tr:7d} {test_wr:6.1f}")

    if train_s > 0:
        ratio = test_s / train_s * 100
        status = "ROBUST" if ratio >= 70 else "MARGINAL" if ratio >= 50 else "FRAGILE"
        print(f"\n  Test/Train Sharpe ratio: {ratio:.0f}% -- {status}")
    elif train_s <= 0 and test_s <= 0:
        print(f"\n  Both Train and Test Sharpe <= 0 -- DEAD")
    else:
        print(f"\n  Train Sharpe <= 0, cannot compute ratio")

    # Test DD check for CFT compliance
    print(f"  CFT DD check (test period): {'PASS' if test_dd > -10.0 else 'FAIL'} (DD={test_dd:.2f}%)")

    equity_test = stats_test['_equity_curve']['Equity']
    yearly_test = equity_test.resample('YE').last().pct_change() * 100
    print(f"  Test yearly P&L:")
    for year, yr in yearly_test.items():
        if yr == yr:
            print(f"    {year.year}: {yr:+.1f}%")

print(f"\n{'='*80}")
print("WALK-FORWARD VALIDATION COMPLETE")
print("Threshold: Test/Train Sharpe ratio >= 70% = ROBUST")
print("CFT requirement: Max DD > -10% in ALL periods")
print("=" * 80)
