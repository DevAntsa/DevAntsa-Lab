"""WF validation for BB36_S1 DonchianModernPostBE at POST_BE_MULT=2.0 (BTC)."""
import pandas as pd
import os
import importlib.util
from backtesting import Backtest

strategy_file = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'BB36_S1_DonchianModernPostBE.py')
spec = importlib.util.spec_from_file_location("s1", strategy_file)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
DonchianModernPostBE = mod.DonchianModernPostBE
DonchianModernPostBE.POST_BE_MULT = 2.0

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
WARMUP_BARS = 300

df = pd.read_csv(os.path.join(DATA_DIR, 'BTC-USD-4h.csv')).rename(columns={'datetime': 'Date'})
df['Date'] = pd.to_datetime(df['Date'])
df = df.set_index('Date')

total_bars = len(df)
split_idx = int(total_bars * 0.80)
print(f"{'='*60}\n  WF: BB36_S1 DonchianModernPostBE (POST_BE_MULT=2.0, BTC)\n{'='*60}")
print(f"  Total bars: {total_bars}, split at {split_idx} ({df.index[split_idx].strftime('%Y-%m-%d')})")

train_df = df.iloc[:split_idx].copy()
bt_train = Backtest(train_df, DonchianModernPostBE, cash=1_000_000, commission=0.0005, exclusive_orders=False)
train_stats = bt_train.run()
train_sharpe = train_stats['Sharpe Ratio'] if pd.notna(train_stats['Sharpe Ratio']) else 0

test_start = max(0, split_idx - WARMUP_BARS)
test_df = df.iloc[test_start:].copy()
bt_test = Backtest(test_df, DonchianModernPostBE, cash=1_000_000, commission=0.0005, exclusive_orders=False)
test_stats = bt_test.run()
test_sharpe = test_stats['Sharpe Ratio'] if pd.notna(test_stats['Sharpe Ratio']) else 0

ratio = (test_sharpe / train_sharpe) * 100 if train_sharpe > 0 else 0

print(f"\n  TRAIN: S={train_sharpe:.4f}, Ret={train_stats['Return [%]']:.1f}%, "
      f"DD={train_stats['Max. Drawdown [%]']:.1f}%, T={train_stats['# Trades']}, "
      f"WR={train_stats['Win Rate [%]']:.1f}%")
print(f"  TEST:  S={test_sharpe:.4f}, Ret={test_stats['Return [%]']:.1f}%, "
      f"DD={test_stats['Max. Drawdown [%]']:.1f}%, T={test_stats['# Trades']}, "
      f"WR={test_stats['Win Rate [%]']:.1f}%")
print(f"\n  WF RATIO: {ratio:.1f}% (Train S={train_sharpe:.2f} -> Test S={test_sharpe:.2f})")
if ratio >= 85: print("  VERDICT: ROBUST (>=85%)")
elif ratio >= 70: print("  VERDICT: ACCEPTABLE (>=70%)")
else: print("  VERDICT: MARGINAL/OVERFIT")
