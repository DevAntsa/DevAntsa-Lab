"""Walk-forward validation for BB30_S3_CCIZeroCrossHighThresh on all 3 assets."""
import pandas as pd
import numpy as np
import sys
import importlib.util

# Import the strategy
spec = importlib.util.spec_from_file_location(
    "cci_mod",
    r"C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies\BB30_S3_CCIZeroCrossHighThresh_QUAL_339.4pct.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
CCIZeroCrossSlowFilter = mod.CCIZeroCrossSlowFilter

from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

assets = ['SOL-USD-4h.csv', 'BTC-USD-4h.csv', 'ETH-USD-4h.csv']

for fname in assets:
    fpath = f"{DATA_DIR}\\{fname}"
    df = pd.read_csv(fpath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')
    asset = fname.replace('.csv', '')

    # 70/30 split
    n = len(df)
    split = int(n * 0.7)
    train = df.iloc[:split].copy()
    test = df.iloc[split:].copy()

    print(f"\n{'='*60}")
    print(f"WALK-FORWARD: {asset}")
    print(f"  Total bars: {n}")
    print(f"  Train: {len(train)} bars ({train.index[0].date()} to {train.index[-1].date()})")
    print(f"  Test:  {len(test)} bars ({test.index[0].date()} to {test.index[-1].date()})")

    # Train
    bt_train = Backtest(train, CCIZeroCrossSlowFilter, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    s_train = bt_train.run(VERBOSE=False)

    # Test
    bt_test = Backtest(test, CCIZeroCrossSlowFilter, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    s_test = bt_test.run(VERBOSE=False)

    train_sharpe = s_train['Sharpe Ratio'] if s_train['Sharpe Ratio'] == s_train['Sharpe Ratio'] else 0
    test_sharpe = s_test['Sharpe Ratio'] if s_test['Sharpe Ratio'] == s_test['Sharpe Ratio'] else 0
    train_ret = s_train['Return [%]']
    test_ret = s_test['Return [%]']
    train_dd = s_train['Max. Drawdown [%]']
    test_dd = s_test['Max. Drawdown [%]']
    train_trades = s_train['# Trades']
    test_trades = s_test['# Trades']
    train_wr = s_train['Win Rate [%]'] if s_train['Win Rate [%]'] == s_train['Win Rate [%]'] else 0
    test_wr = s_test['Win Rate [%]'] if s_test['Win Rate [%]'] == s_test['Win Rate [%]'] else 0

    wf_ratio = (test_sharpe / train_sharpe * 100) if train_sharpe > 0 else 0
    robust = "ROBUST" if wf_ratio >= 70 else ("MARGINAL" if wf_ratio >= 50 else "WEAK")

    print(f"\n  TRAIN: S={train_sharpe:.2f}, Ret={train_ret:+.1f}%, DD={train_dd:.2f}%, Trades={train_trades}, WR={train_wr:.1f}%")
    print(f"  TEST:  S={test_sharpe:.2f}, Ret={test_ret:+.1f}%, DD={test_dd:.2f}%, Trades={test_trades}, WR={test_wr:.1f}%")
    print(f"  WF Ratio: {wf_ratio:.0f}% -- {robust}")

print(f"\n{'='*60}")
print("DONE")
