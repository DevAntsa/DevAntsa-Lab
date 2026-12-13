"""Walk-forward validation for BB26_S2 FRAMAPeriod80Tuned on BTC/ETH/SOL 4h."""
import pandas as pd
import numpy as np
import os
import sys

import importlib.util
spec = importlib.util.spec_from_file_location(
    "frama80",
    r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies\BB26_S2_FRAMAPeriod80Tuned_QUAL_140.0pct.py'
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
FRAMAPeriod80Tuned = mod.FRAMAPeriod80Tuned
from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

for fname in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    fpath = os.path.join(DATA_DIR, fname)
    df = pd.read_csv(fpath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')
    asset = fname.replace('.csv', '')

    n = len(df)
    split = int(n * 0.70)
    df_train = df.iloc[:split].copy()
    df_test = df.iloc[split:].copy()

    print(f"\n{'='*80}")
    print(f"WALK-FORWARD: BB26_S2 FRAMAPeriod80Tuned on {asset}")
    print(f"  Full period: {df.index[0].date()} to {df.index[-1].date()} ({n} bars)")
    print(f"  Train (70%): {df_train.index[0].date()} to {df_train.index[-1].date()} ({len(df_train)} bars)")
    print(f"  Test  (30%): {df_test.index[0].date()} to {df_test.index[-1].date()} ({len(df_test)} bars)")
    print(f"{'='*80}")

    results = {}
    for label, data in [('Full', df), ('Train 70%', df_train), ('Test 30%', df_test)]:
        bt = Backtest(data, FRAMAPeriod80Tuned, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(VERBOSE=False)
        s = stats['Sharpe Ratio']
        r = stats['Return [%]']
        dd = stats['Max. Drawdown [%]']
        t = stats['# Trades']
        wr = stats['Win Rate [%]']
        s_str = f"{s:.3f}" if s == s else "NaN"
        wr_str = f"{wr:.1f}" if wr == wr else "NaN"
        print(f"  {label:>10s} | S={s_str:>7s} | Ret={r:+8.1f}% | DD={dd:7.2f}% | Trades={t:4d} | WR={wr_str}%")
        results[label] = {'sharpe': s if s == s else 0, 'stats': stats}

    # Test yearly P&L
    test_stats = results['Test 30%']['stats']
    equity = test_stats['_equity_curve']['Equity']
    yearly = equity.resample('YE').last().pct_change() * 100
    print(f"\n  Test yearly P&L:")
    for year, ret in yearly.items():
        if ret == ret:
            print(f"    {year.year}: {ret:+.1f}%")

    # Robustness ratio
    train_s = results['Train 70%']['sharpe']
    test_s = results['Test 30%']['sharpe']
    if train_s > 0:
        ratio = test_s / train_s * 100
        robust = "ROBUST" if ratio >= 70 else "WEAK"
        print(f"\n  Test/Train Sharpe ratio: {ratio:.0f}% -- {robust}")
    else:
        print(f"\n  Test/Train Sharpe ratio: N/A (train Sharpe <= 0)")

print(f"\n{'='*80}")
print("WALK-FORWARD VALIDATION COMPLETE")
