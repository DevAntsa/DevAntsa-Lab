"""Quick threshold sweep for ML veto gate on SOL-4h only."""
import sys
sys.path.insert(0, r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\strategies')

from CB40_S3_MLAggressiveVeto import (
    engineer_features, generate_labels, walk_forward_predict,
    calc_cci, calc_atr, calc_atr_percentile, calc_sma, calc_adx, RSI,
    calc_cci_min, calc_cci_shift, calc_williams_r, calc_wr_min,
    calc_roc, calc_roc_percentile, calc_roc_pctile_min,
    MLAggressiveVeto
)
import pandas as pd
import numpy as np
import os
from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

# Load BTC indicators
btc_path = os.path.join(DATA_DIR, 'BTC-USD-4h.csv')
btc_df = pd.read_csv(btc_path, parse_dates=['datetime'])
btc_df = btc_df.rename(columns={'datetime':'Date','open':'Open','high':'High','low':'Low','close':'Close','volume':'Volume'})
btc_df = btc_df.set_index('Date')
btc_cci = calc_cci(btc_df['High'].values, btc_df['Low'].values, btc_df['Close'].values, 20)
btc_cci_min5 = btc_cci.rolling(5).min()
btc_cci_prev = btc_cci.shift(2)
btc_indicators = pd.DataFrame({
    'BTC_CCI': btc_cci.values, 'BTC_CCI_min5': btc_cci_min5.values, 'BTC_CCI_prev': btc_cci_prev.values
}, index=btc_df.index)

# Load SOL
sol_path = os.path.join(DATA_DIR, 'SOL-USD-4h.csv')
sol_df = pd.read_csv(sol_path, parse_dates=['datetime'])
sol_df = sol_df.rename(columns={'datetime':'Date','open':'Open','high':'High','low':'Low','close':'Close','volume':'Volume'})
sol_df = sol_df.set_index('Date')
sol_df = sol_df[['Open','High','Low','Close','Volume']].dropna()
sol_df = sol_df.join(btc_indicators, how='left')
sol_df['BTC_CCI'] = sol_df['BTC_CCI'].fillna(0)
sol_df['BTC_CCI_min5'] = sol_df['BTC_CCI_min5'].fillna(0)
sol_df['BTC_CCI_prev'] = sol_df['BTC_CCI_prev'].fillna(0)

# ML pipeline (once)
print("Running ML pipeline...")
features = engineer_features(sol_df, btc_cci_data=btc_indicators)
labels = generate_labels(sol_df)
predictions, wf_log, model = walk_forward_predict(features, labels)
sol_df['ML_prob'] = predictions.fillna(0.5)

# Sweep thresholds
bt = Backtest(sol_df, MLAggressiveVeto, cash=1_000_000, commission=0.001, exclusive_orders=False)

print(f"\n{'='*70}")
print(f"  ML VETO THRESHOLD SWEEP (SOL-4h)")
print(f"{'='*70}")
print(f"  {'Threshold':>9} | {'Sharpe':>7} | {'Return%':>8} | {'DD%':>7} | {'Trades':>6} | {'WR%':>6} | {'SQN':>6}")
print(f"  {'-'*9} | {'-'*7} | {'-'*8} | {'-'*7} | {'-'*6} | {'-'*6} | {'-'*6}")

for thresh in [0.00, 0.35, 0.40, 0.45, 0.48, 0.50, 0.52, 0.55, 0.60, 0.65]:
    stats = bt.run(ML_VETO=thresh)
    s = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
    r = stats['Return [%]']
    dd = stats['Max. Drawdown [%]']
    t = stats['# Trades']
    wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
    sqn = stats['SQN'] if pd.notna(stats['SQN']) else 0
    print(f"  {thresh:>9.2f} | {s:>7.4f} | {r:>8.1f} | {dd:>7.2f} | {t:>6} | {wr:>6.1f} | {sqn:>6.2f}")
