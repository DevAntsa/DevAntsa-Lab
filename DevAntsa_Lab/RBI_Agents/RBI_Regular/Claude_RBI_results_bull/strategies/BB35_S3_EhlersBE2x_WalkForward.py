"""Walk-forward validation for BB35_S3 EhlersBETightened at POST_BE_MULT=2.0."""
import pandas as pd
import os
import importlib.util
from backtesting import Backtest

strategy_file = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'BB35_S3_EhlersBESweep.py')
spec = importlib.util.spec_from_file_location("s3_strategy", strategy_file)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
EhlersBETightened = mod.EhlersBETightened

# Lock winner
EhlersBETightened.POST_BE_MULT = 3.0

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
WARMUP_BARS = 300

sol_df = pd.read_csv(os.path.join(DATA_DIR, 'SOL-USD-4h.csv')).rename(columns={'datetime': 'Date'})
sol_df['Date'] = pd.to_datetime(sol_df['Date'])
sol_df = sol_df.set_index('Date')

total_bars = len(sol_df)
split_idx = int(total_bars * 0.80)

print(f"{'='*60}\n  WALK-FORWARD: BB35_S3 EhlersBETightened (POST_BE_MULT=2.0)\n{'='*60}")
print(f"  Total bars: {total_bars}, split at {split_idx} ({sol_df.index[split_idx].strftime('%Y-%m-%d')})")

train_df = sol_df.iloc[:split_idx].copy()
bt_train = Backtest(train_df, EhlersBETightened, cash=1_000_000, commission=0.0005, exclusive_orders=False)
train_stats = bt_train.run()
train_sharpe = train_stats['Sharpe Ratio'] if pd.notna(train_stats['Sharpe Ratio']) else 0

test_start = max(0, split_idx - WARMUP_BARS)
test_df = sol_df.iloc[test_start:].copy()
bt_test = Backtest(test_df, EhlersBETightened, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
