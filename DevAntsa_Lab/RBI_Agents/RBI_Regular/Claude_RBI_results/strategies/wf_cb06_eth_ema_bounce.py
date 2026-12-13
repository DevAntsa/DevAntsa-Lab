"""Walk-forward validation for CB06_S2 MultiExitEMABounce on ETH. 70/30 train/test split."""
import pandas as pd
import numpy as np
import os
import importlib.util
from backtesting import Backtest

STRAT_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\strategies'
DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

# Load strategy
spec = importlib.util.spec_from_file_location("mod", os.path.join(STRAT_DIR, 'CB06_S2_MultiExitEMABounce_FAIL_31.8pct.py'))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
StratClass = mod.MultiExitEMABounce

# Test on ETH (best asset for this strategy) and all 3 for comparison
for asset_file in ['ETH-USD-4h.csv', 'BTC-USD-4h.csv', 'SOL-USD-4h.csv']:
    fpath = os.path.join(DATA_DIR, asset_file)
    df = pd.read_csv(fpath, parse_dates=['datetime'])
    df = df.rename(columns={'datetime': 'Date', 'open': 'Open', 'high': 'High',
                            'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
    df = df.set_index('Date')[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()
    asset = asset_file.replace('.csv', '')

    split_idx = int(len(df) * 0.70)
    train_df = df.iloc[:split_idx].copy()
    test_df = df.iloc[split_idx:].copy()

    print(f"\n{'='*80}")
    print(f"WALK-FORWARD: CB06_S2 MultiExitEMABounce on {asset}")
    print(f"  Full period: {df.index[0].date()} to {df.index[-1].date()} ({len(df)} bars)")
    print(f"  Train (70%): {train_df.index[0].date()} to {train_df.index[-1].date()} ({len(train_df)} bars)")
    print(f"  Test  (30%): {test_df.index[0].date()} to {test_df.index[-1].date()} ({len(test_df)} bars)")
    print(f"{'='*80}")

    def safe(v):
        return v if v == v else 0.0

    for label, data in [("Full", df), ("Train 70%", train_df), ("Test 30%", test_df)]:
        bt = Backtest(data, StratClass, cash=1_000_000, commission=0.001, exclusive_orders=False)
        stats = bt.run()
        s = safe(stats['Sharpe Ratio'])
        r = stats['Return [%]']
        dd = stats['Max. Drawdown [%]']
        tr = stats['# Trades']
        wr = safe(stats['Win Rate [%]'])
        print(f"  {label:>10} | S={s:7.3f} | Ret={r:+8.1f}% | DD={dd:7.2f}% | Trades={tr:4d} | WR={wr:5.1f}%")

        if label == "Train 70%":
            train_s = s
        elif label == "Test 30%":
            test_s = s
            equity = stats['_equity_curve']['Equity']
            yearly = equity.resample('YE').last().pct_change() * 100
            print(f"\n  Test yearly P&L:")
            for year, yr in yearly.items():
                if yr == yr:
                    print(f"    {year.year}: {yr:+.1f}%")

    if train_s > 0:
        ratio = test_s / train_s * 100
        status = "ROBUST" if ratio >= 70 else "MARGINAL" if ratio >= 50 else "FRAGILE"
        print(f"\n  Test/Train Sharpe ratio: {ratio:.0f}% -- {status}")
    elif train_s <= 0 and test_s <= 0:
        print(f"\n  Both Train and Test Sharpe <= 0 -- DEAD")
    else:
        print(f"\n  Train Sharpe <= 0, cannot compute ratio")

print(f"\n{'='*80}")
print("WALK-FORWARD VALIDATION COMPLETE")
