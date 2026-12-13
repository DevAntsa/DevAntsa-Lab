"""WF for BB37_S2 DonchianRangeExpansion (WIDTH_THRESH=1.00, POST_BE=2.0, BTC)."""
import pandas as pd
import os
import importlib.util
from backtesting import Backtest

strategy_file = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'BB37_S2_DonchianRangeExpansion.py')
spec = importlib.util.spec_from_file_location("s2", strategy_file)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
Strat = mod.DonchianRangeExpansion
Strat.POST_BE_MULT = 2.0
Strat.WIDTH_THRESH = 1.00

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
WARMUP_BARS = 300

df = pd.read_csv(os.path.join(DATA_DIR, 'BTC-USD-4h.csv')).rename(columns={'datetime': 'Date'})
df['Date'] = pd.to_datetime(df['Date'])
df = df.set_index('Date')
total_bars = len(df)
split_idx = int(total_bars * 0.80)

print(f"{'='*60}\n  WF: BB37_S2 DonchianRangeExpansion (WIDTH=1.00, BTC)\n{'='*60}")
print(f"  Split at {split_idx} ({df.index[split_idx].strftime('%Y-%m-%d')})")

train = df.iloc[:split_idx].copy()
bt = Backtest(train, Strat, cash=1_000_000, commission=0.0005, exclusive_orders=False)
tr = bt.run()
tr_s = tr['Sharpe Ratio'] if pd.notna(tr['Sharpe Ratio']) else 0

test_start = max(0, split_idx - WARMUP_BARS)
test = df.iloc[test_start:].copy()
bt2 = Backtest(test, Strat, cash=1_000_000, commission=0.0005, exclusive_orders=False)
te = bt2.run()
te_s = te['Sharpe Ratio'] if pd.notna(te['Sharpe Ratio']) else 0
ratio = (te_s / tr_s) * 100 if tr_s > 0 else 0

print(f"\n  TRAIN: S={tr_s:.4f}, Ret={tr['Return [%]']:.1f}%, DD={tr['Max. Drawdown [%]']:.1f}%, T={tr['# Trades']}, WR={tr['Win Rate [%]']:.1f}%")
print(f"  TEST:  S={te_s:.4f}, Ret={te['Return [%]']:.1f}%, DD={te['Max. Drawdown [%]']:.1f}%, T={te['# Trades']}, WR={te['Win Rate [%]']:.1f}%")
print(f"\n  WF RATIO: {ratio:.1f}%")
if ratio >= 85: print("  VERDICT: ROBUST")
elif ratio >= 70: print("  VERDICT: ACCEPTABLE")
else: print("  VERDICT: MARGINAL/OVERFIT")
