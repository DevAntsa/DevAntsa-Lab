"""
BE06_S1_WalkForward -- Walk-forward validation of RegimeFilterBear (RECORD #4).

Split ETH-4h data into train (first 70%) and test (last 30%).
Run the SAME strategy on both splits WITHOUT re-optimizing.
If test Sharpe / train Sharpe >= 0.7, the strategy is robust OOS.

Also runs 60/40 split for comparison.
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import sys
import importlib
import warnings
warnings.filterwarnings('ignore')


# Load the record strategy dynamically (filename has dots so can't import normally)
def load_record_strategy():
    strat_dir = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "record_strat",
        os.path.join(strat_dir, "BE05_S1_RegimeFilterBear_RECORD_71.4pct.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.RegimeFilterBear


def run_split(df, strat_cls, label):
    bt = Backtest(df, strat_cls, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    stats = bt.run()
    ret = stats['Return [%]']
    sharpe = stats['Sharpe Ratio']
    dd = stats['Max. Drawdown [%]']
    trades = stats['# Trades']
    wr = stats['Win Rate [%]']
    exp = stats['Expectancy [%]']
    print(f"\n{'='*60}")
    print(f"{label}")
    print(f"{'='*60}")
    print(f"Return [%]:       {ret:.2f}")
    print(f"Sharpe Ratio:     {sharpe:.4f}" if sharpe == sharpe else "Sharpe Ratio:     NaN")
    print(f"Max Drawdown [%]: {dd:.2f}")
    print(f"# Trades:         {trades}")
    print(f"Win Rate [%]:     {wr:.1f}" if wr == wr else "Win Rate [%]:     NaN")
    print(f"Expectancy [%]:   {exp:.2f}" if exp == exp else "Expectancy [%]:   NaN")
    return stats


if __name__ == '__main__':
    RegimeFilterBear = load_record_strategy()

    data_dir = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    filepath = os.path.join(data_dir, 'ETH-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    total_bars = len(df)
    print(f"Total bars: {total_bars}")
    print(f"Date range: {df.index[0]} to {df.index[-1]}")

    # Full dataset baseline
    stats_full = run_split(df, RegimeFilterBear, "FULL DATASET (baseline)")

    for split_pct in [0.70, 0.60, 0.50]:
        train_end = int(total_bars * split_pct)
        df_train = df.iloc[:train_end].copy()
        df_test = df.iloc[train_end:].copy()

        label_tr = f"TRAIN ({int(split_pct*100)}%: {df_train.index[0].strftime('%Y-%m-%d')} to {df_train.index[-1].strftime('%Y-%m-%d')})"
        label_te = f"TEST ({int((1-split_pct)*100)}%: {df_test.index[0].strftime('%Y-%m-%d')} to {df_test.index[-1].strftime('%Y-%m-%d')})"

        stats_tr = run_split(df_train, RegimeFilterBear, label_tr)
        stats_te = run_split(df_test, RegimeFilterBear, label_te)

        s_tr = stats_tr['Sharpe Ratio']
        s_te = stats_te['Sharpe Ratio']

        print(f"\n--- {int(split_pct*100)}/{int((1-split_pct)*100)} WALK-FORWARD RESULT ---")
        if s_tr == s_tr and s_tr > 0 and s_te == s_te:
            ratio = s_te / s_tr
            print(f"Train Sharpe: {s_tr:.4f}, Test Sharpe: {s_te:.4f}")
            print(f"Ratio: {ratio:.2%} {'ROBUST' if ratio >= 0.70 else 'WEAK'}")
        else:
            print("Cannot compute (NaN or negative train Sharpe)")
