"""
Walk-Forward Validation for CB29_S2_CrossAssetBTCSignal
Split SOL-4h data into Train (first 80%) and Test (last 20%).
Test set includes 300-bar warmup prefix for indicator computation.
Compare Train Sharpe vs Test Sharpe. Ratio > 70% = robust.
"""
import pandas as pd
import numpy as np
import os
import sys
from backtesting import Backtest, Strategy

# Import strategy class from the record file (filename has dot, use importlib)
import importlib.util
strategy_file = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'CB29_S2_CrossAssetBTCSignal_RECORD_138.2pct.py')
spec = importlib.util.spec_from_file_location("record_strategy", strategy_file)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
CrossAssetBTCSignal = mod.CrossAssetBTCSignal
calc_cci = mod.calc_cci

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
WARMUP_BARS = 300  # enough for SMA(200) + ATR percentile(100) + CCI lookbacks

# Load SOL data
sol_path = os.path.join(DATA_DIR, 'SOL-USD-4h.csv')
sol_df = pd.read_csv(sol_path, parse_dates=['datetime'])
sol_df = sol_df.rename(columns={
    'datetime': 'Date', 'open': 'Open', 'high': 'High',
    'low': 'Low', 'close': 'Close', 'volume': 'Volume'
})
sol_df = sol_df.set_index('Date')
sol_df = sol_df[['Open', 'High', 'Low', 'Close', 'Volume']]
sol_df = sol_df.dropna()

# Load BTC data and compute cross-asset indicators
btc_path = os.path.join(DATA_DIR, 'BTC-USD-4h.csv')
btc_df = pd.read_csv(btc_path, parse_dates=['datetime'])
btc_df = btc_df.rename(columns={
    'datetime': 'Date', 'open': 'Open', 'high': 'High',
    'low': 'Low', 'close': 'Close', 'volume': 'Volume'
})
btc_df = btc_df.set_index('Date')

btc_cci = calc_cci(btc_df['High'].values, btc_df['Low'].values, btc_df['Close'].values, 20)
btc_cci_min5 = btc_cci.rolling(5).min()
btc_cci_prev = btc_cci.shift(2)

btc_indicators = pd.DataFrame({
    'BTC_CCI': btc_cci.values,
    'BTC_CCI_min5': btc_cci_min5.values,
    'BTC_CCI_prev': btc_cci_prev.values,
}, index=btc_df.index)

# Merge BTC indicators into SOL data
sol_df = sol_df.join(btc_indicators, how='left')
sol_df['BTC_CCI'] = sol_df['BTC_CCI'].fillna(0)
sol_df['BTC_CCI_min5'] = sol_df['BTC_CCI_min5'].fillna(0)
sol_df['BTC_CCI_prev'] = sol_df['BTC_CCI_prev'].fillna(0)

total_bars = len(sol_df)
split_idx = int(total_bars * 0.80)

print(f"{'='*60}")
print(f"  WALK-FORWARD VALIDATION: CB29_S2_CrossAssetBTCSignal")
print(f"{'='*60}")
print(f"  Total bars: {total_bars}")
print(f"  Split at bar: {split_idx} ({sol_df.index[split_idx].strftime('%Y-%m-%d')})")
print(f"  Train: bars 0-{split_idx} ({sol_df.index[0].strftime('%Y-%m-%d')} to {sol_df.index[split_idx-1].strftime('%Y-%m-%d')})")
print(f"  Test:  bars {split_idx}-{total_bars} ({sol_df.index[split_idx].strftime('%Y-%m-%d')} to {sol_df.index[-1].strftime('%Y-%m-%d')})")
print(f"  Test warmup: {WARMUP_BARS} bars prefix")
print()

# ---- TRAIN SET ----
train_df = sol_df.iloc[:split_idx].copy()
print(f"{'='*60}")
print(f"  TRAIN SET ({len(train_df)} bars)")
print(f"{'='*60}")

bt_train = Backtest(train_df, CrossAssetBTCSignal, cash=1_000_000, commission=0.001, exclusive_orders=False)
train_stats = bt_train.run()

train_sharpe = train_stats['Sharpe Ratio'] if pd.notna(train_stats['Sharpe Ratio']) else 0
train_ret = train_stats['Return [%]']
train_dd = train_stats['Max. Drawdown [%]']
train_trades = train_stats['# Trades']
train_wr = train_stats['Win Rate [%]'] if pd.notna(train_stats['Win Rate [%]']) else 0
train_sortino = train_stats['Sortino Ratio'] if pd.notna(train_stats['Sortino Ratio']) else 0
train_sqn = train_stats['SQN'] if pd.notna(train_stats['SQN']) else 0

print(f"\n  TRAIN: S={train_sharpe:.4f}, Ret={train_ret:.1f}%, DD={train_dd:.1f}%, Trades={train_trades}, WR={train_wr:.1f}%, Sortino={train_sortino:.2f}, SQN={train_sqn:.2f}")

# ---- TEST SET (with warmup prefix) ----
test_start = max(0, split_idx - WARMUP_BARS)
test_df = sol_df.iloc[test_start:].copy()
print(f"\n{'='*60}")
print(f"  TEST SET ({len(test_df)} bars, first {WARMUP_BARS} are warmup)")
print(f"{'='*60}")

bt_test = Backtest(test_df, CrossAssetBTCSignal, cash=1_000_000, commission=0.001, exclusive_orders=False)
test_stats = bt_test.run()

test_sharpe = test_stats['Sharpe Ratio'] if pd.notna(test_stats['Sharpe Ratio']) else 0
test_ret = test_stats['Return [%]']
test_dd = test_stats['Max. Drawdown [%]']
test_trades = test_stats['# Trades']
test_wr = test_stats['Win Rate [%]'] if pd.notna(test_stats['Win Rate [%]']) else 0
test_sortino = test_stats['Sortino Ratio'] if pd.notna(test_stats['Sortino Ratio']) else 0
test_sqn = test_stats['SQN'] if pd.notna(test_stats['SQN']) else 0

print(f"\n  TEST:  S={test_sharpe:.4f}, Ret={test_ret:.1f}%, DD={test_dd:.1f}%, Trades={test_trades}, WR={test_wr:.1f}%, Sortino={test_sortino:.2f}, SQN={test_sqn:.2f}")

# ---- COMPARISON ----
if train_sharpe > 0:
    sharpe_ratio = (test_sharpe / train_sharpe) * 100
else:
    sharpe_ratio = 0

print(f"\n{'='*60}")
print(f"  WALK-FORWARD RESULTS")
print(f"{'='*60}")
print(f"  | Metric        | Train      | Test       | Ratio  |")
print(f"  |---------------|------------|------------|--------|")
print(f"  | Sharpe        | {train_sharpe:>10.4f} | {test_sharpe:>10.4f} | {sharpe_ratio:>5.1f}% |")
print(f"  | Return %      | {train_ret:>10.1f} | {test_ret:>10.1f} |        |")
print(f"  | Max DD %      | {train_dd:>10.1f} | {test_dd:>10.1f} |        |")
print(f"  | Trades        | {train_trades:>10} | {test_trades:>10} |        |")
print(f"  | Win Rate %    | {train_wr:>10.1f} | {test_wr:>10.1f} |        |")
print(f"  | Sortino       | {train_sortino:>10.2f} | {test_sortino:>10.2f} |        |")
print(f"  | SQN           | {train_sqn:>10.2f} | {test_sqn:>10.2f} |        |")
print()

if sharpe_ratio >= 85:
    print(f"  VERDICT: ROBUST (ratio {sharpe_ratio:.1f}% >= 85%)")
elif sharpe_ratio >= 70:
    print(f"  VERDICT: ACCEPTABLE (ratio {sharpe_ratio:.1f}% >= 70%)")
elif sharpe_ratio >= 50:
    print(f"  VERDICT: MARGINAL (ratio {sharpe_ratio:.1f}% >= 50%, <70%)")
else:
    print(f"  VERDICT: OVERFIT (ratio {sharpe_ratio:.1f}% < 50%)")

print()
print(f"  Previous record #16 WF: Train S=1.95, Test S=1.66, ratio=85%")
