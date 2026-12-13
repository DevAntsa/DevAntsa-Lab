"""Walk-Forward Validation for CB45_S1_MacroVolFNGCombo (SWEET_BOOST=1.15)."""
import pandas as pd
import os
import importlib.util
from backtesting import Backtest

strategy_file = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'CB45_S1_MacroVolFNGCombo.py')
spec = importlib.util.spec_from_file_location("s1_strategy", strategy_file)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
MacroVolFNGCombo = mod.MacroVolFNGCombo
calc_cci = mod.calc_cci

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
RESULTS_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results'
FNG_PATH = os.path.join(RESULTS_DIR, 'fng_history.csv')
WARMUP_BARS = 300

sol_df = pd.read_csv(os.path.join(DATA_DIR, 'SOL-USD-4h.csv'), parse_dates=['datetime'])
sol_df = sol_df.rename(columns={'datetime': 'Date', 'open': 'Open', 'high': 'High',
                                 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}).set_index('Date')
sol_df = sol_df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()

btc_df = pd.read_csv(os.path.join(DATA_DIR, 'BTC-USD-4h.csv'), parse_dates=['datetime'])
btc_df = btc_df.rename(columns={'datetime': 'Date', 'open': 'Open', 'high': 'High',
                                 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}).set_index('Date')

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

fng_df = pd.read_csv(FNG_PATH, parse_dates=['date']).set_index('date').sort_index()
daily_idx_sol = sol_df.index.floor('D')
sol_df['FNG'] = pd.Series(fng_df['fng'].reindex(daily_idx_sol).values, index=sol_df.index).ffill()

total_bars = len(sol_df)
split_idx = int(total_bars * 0.80)

print(f"{'='*60}\n  WALK-FORWARD: CB45_S1_MacroVolFNGCombo (Vol 0.30 + FNG boost 1.15)\n{'='*60}")
print(f"  Total bars: {total_bars}, split at {split_idx} ({sol_df.index[split_idx].strftime('%Y-%m-%d')})")

train_df = sol_df.iloc[:split_idx].copy()
bt_train = Backtest(train_df, MacroVolFNGCombo, cash=1_000_000, commission=0.001, exclusive_orders=False)
train_stats = bt_train.run()
train_sharpe = train_stats['Sharpe Ratio'] if pd.notna(train_stats['Sharpe Ratio']) else 0

test_start = max(0, split_idx - WARMUP_BARS)
test_df = sol_df.iloc[test_start:].copy()
bt_test = Backtest(test_df, MacroVolFNGCombo, cash=1_000_000, commission=0.001, exclusive_orders=False)
test_stats = bt_test.run()
test_sharpe = test_stats['Sharpe Ratio'] if pd.notna(test_stats['Sharpe Ratio']) else 0

ratio = (test_sharpe / train_sharpe) * 100 if train_sharpe > 0 else 0

print(f"\n  TRAIN: S={train_sharpe:.4f}, Ret={train_stats['Return [%]']:.1f}%, "
      f"DD={train_stats['Max. Drawdown [%]']:.1f}%, Trades={train_stats['# Trades']}, "
      f"WR={train_stats['Win Rate [%]']:.1f}%")
print(f"  TEST:  S={test_sharpe:.4f}, Ret={test_stats['Return [%]']:.1f}%, "
      f"DD={test_stats['Max. Drawdown [%]']:.1f}%, Trades={test_stats['# Trades']}, "
      f"WR={test_stats['Win Rate [%]']:.1f}%")
print(f"\n  WF RATIO: {ratio:.1f}% (Train S={train_sharpe:.2f} -> Test S={test_sharpe:.2f})")
if ratio >= 85:
    print(f"  VERDICT: ROBUST (>=85%)")
elif ratio >= 70:
    print(f"  VERDICT: ACCEPTABLE (>=70%)")
else:
    print(f"  VERDICT: MARGINAL/OVERFIT")
print(f"  Record #18 (CB44_S1) WF: ratio=90.4%")
