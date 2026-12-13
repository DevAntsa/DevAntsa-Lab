"""
Walk-Forward Validation for CB44_S1_MacroBTCVolumeGate (VOL_GATE_FRAC=0.30).
Split SOL-4h data into Train (first 80%) and Test (last 20%).
Test set includes 300-bar warmup prefix for indicator computation.
"""
import pandas as pd
import numpy as np
import os
import importlib.util
from backtesting import Backtest, Strategy

strategy_file = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'CB44_S1_MacroBTCVolumeGate.py')
spec = importlib.util.spec_from_file_location("s1_strategy", strategy_file)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
MacroBTCVolumeGate = mod.MacroBTCVolumeGate
calc_cci = mod.calc_cci

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
WARMUP_BARS = 300

sol_path = os.path.join(DATA_DIR, 'SOL-USD-4h.csv')
sol_df = pd.read_csv(sol_path, parse_dates=['datetime'])
sol_df = sol_df.rename(columns={
    'datetime': 'Date', 'open': 'Open', 'high': 'High',
    'low': 'Low', 'close': 'Close', 'volume': 'Volume'
})
sol_df = sol_df.set_index('Date')
sol_df = sol_df[['Open', 'High', 'Low', 'Close', 'Volume']]
sol_df = sol_df.dropna()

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

btc_vol_daily = btc_df['Volume'].resample('1D').sum()
btc_vol_sma50 = btc_vol_daily.rolling(50).mean()
daily_idx = btc_df.index.floor('D')
btc_vol_day_series = pd.Series(btc_vol_daily.reindex(daily_idx).values, index=btc_df.index)
btc_vol_sma50_series = pd.Series(btc_vol_sma50.reindex(daily_idx).values, index=btc_df.index)

btc_indicators = pd.DataFrame({
    'BTC_CCI': btc_cci.values,
    'BTC_CCI_min5': btc_cci_min5.values,
    'BTC_CCI_prev': btc_cci_prev.values,
    'BTC_VOL_DAY': btc_vol_day_series.values,
    'BTC_VOL_SMA50': btc_vol_sma50_series.values,
}, index=btc_df.index)

sol_df = sol_df.join(btc_indicators, how='left')
for c in ['BTC_CCI', 'BTC_CCI_min5', 'BTC_CCI_prev']:
    sol_df[c] = sol_df[c].fillna(0)
sol_df['BTC_VOL_DAY'] = sol_df['BTC_VOL_DAY'].ffill()
sol_df['BTC_VOL_SMA50'] = sol_df['BTC_VOL_SMA50'].ffill()

total_bars = len(sol_df)
split_idx = int(total_bars * 0.80)

print(f"{'='*60}")
print(f"  WALK-FORWARD: CB44_S1_MacroBTCVolumeGate (0.30x vol gate)")
print(f"{'='*60}")
print(f"  Total bars: {total_bars}, split at {split_idx} ({sol_df.index[split_idx].strftime('%Y-%m-%d')})")

# TRAIN
train_df = sol_df.iloc[:split_idx].copy()
bt_train = Backtest(train_df, MacroBTCVolumeGate, cash=1_000_000, commission=0.001, exclusive_orders=False)
train_stats = bt_train.run()
train_sharpe = train_stats['Sharpe Ratio'] if pd.notna(train_stats['Sharpe Ratio']) else 0
train_ret = train_stats['Return [%]']
train_dd = train_stats['Max. Drawdown [%]']
train_trades = train_stats['# Trades']
train_wr = train_stats['Win Rate [%]'] if pd.notna(train_stats['Win Rate [%]']) else 0

print(f"\n  TRAIN: S={train_sharpe:.4f}, Ret={train_ret:.1f}%, DD={train_dd:.1f}%, Trades={train_trades}, WR={train_wr:.1f}%")

# TEST
test_start = max(0, split_idx - WARMUP_BARS)
test_df = sol_df.iloc[test_start:].copy()
bt_test = Backtest(test_df, MacroBTCVolumeGate, cash=1_000_000, commission=0.001, exclusive_orders=False)
test_stats = bt_test.run()
test_sharpe = test_stats['Sharpe Ratio'] if pd.notna(test_stats['Sharpe Ratio']) else 0
test_ret = test_stats['Return [%]']
test_dd = test_stats['Max. Drawdown [%]']
test_trades = test_stats['# Trades']
test_wr = test_stats['Win Rate [%]'] if pd.notna(test_stats['Win Rate [%]']) else 0

print(f"  TEST:  S={test_sharpe:.4f}, Ret={test_ret:.1f}%, DD={test_dd:.1f}%, Trades={test_trades}, WR={test_wr:.1f}%")

if train_sharpe > 0:
    ratio = (test_sharpe / train_sharpe) * 100
else:
    ratio = 0

print(f"\n  WF RATIO: {ratio:.1f}% (Train S={train_sharpe:.2f} -> Test S={test_sharpe:.2f})")

if ratio >= 85:
    print(f"  VERDICT: ROBUST (>=85%)")
elif ratio >= 70:
    print(f"  VERDICT: ACCEPTABLE (>=70%)")
elif ratio >= 50:
    print(f"  VERDICT: MARGINAL")
else:
    print(f"  VERDICT: OVERFIT")
print(f"  Record #17 (CB29_S2) WF: Train S=1.98, Test S=1.79, ratio=90.5%")
