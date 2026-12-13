"""Walk-forward validation for BB29_S2_CCIZeroCross (CCI>0 baseline) on SOL."""
import pandas as pd
import numpy as np
import importlib.util

spec = importlib.util.spec_from_file_location(
    "cci_zero",
    r"C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies\BB29_S2_CCIZeroCross_QUAL_201.8pct.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
CCIZeroCross = mod.CCIZeroCross

from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

for fname in ['SOL-USD-4h.csv']:
    fpath = f"{DATA_DIR}\\{fname}"
    df = pd.read_csv(fpath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    n = len(df)
    split = int(n * 0.7)
    train = df.iloc[:split].copy()
    test = df.iloc[split:].copy()

    print(f"WALK-FORWARD: SOL CCI>0 baseline")
    print(f"  Train: {len(train)} bars ({train.index[0].date()} to {train.index[-1].date()})")
    print(f"  Test:  {len(test)} bars ({test.index[0].date()} to {test.index[-1].date()})")

    bt_train = Backtest(train, CCIZeroCross, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    s_train = bt_train.run(VERBOSE=False)

    bt_test = Backtest(test, CCIZeroCross, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    s_test = bt_test.run(VERBOSE=False)

    train_s = s_train['Sharpe Ratio'] if s_train['Sharpe Ratio'] == s_train['Sharpe Ratio'] else 0
    test_s = s_test['Sharpe Ratio'] if s_test['Sharpe Ratio'] == s_test['Sharpe Ratio'] else 0
    wf = (test_s / train_s * 100) if train_s > 0 else 0
    robust = "ROBUST" if wf >= 70 else ("MARGINAL" if wf >= 50 else "WEAK")

    print(f"\n  TRAIN: S={train_s:.2f}, Ret={s_train['Return [%]']:+.1f}%, DD={s_train['Max. Drawdown [%]']:.2f}%, Trades={s_train['# Trades']}")
    print(f"  TEST:  S={test_s:.2f}, Ret={s_test['Return [%]']:+.1f}%, DD={s_test['Max. Drawdown [%]']:.2f}%, Trades={s_test['# Trades']}")
    print(f"  WF Ratio: {wf:.0f}% -- {robust}")

print("\nDONE")
