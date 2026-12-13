"""Sweep optimization for BB21_S3_ElasticMultiSignalPortfolio on SOL - minimize DD"""
import pandas as pd
import numpy as np
import os
import sys
import importlib.util
from itertools import product

spec = importlib.util.spec_from_file_location("bb21",
    r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies\BB21_S3_ElasticMultiSignalPortfolio_RECORD_201.0pct.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
StratClass = mod.ElasticMultiSignalPortfolio

from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
df = pd.read_csv(os.path.join(DATA_DIR, 'SOL-USD-4h.csv'))
df = df.rename(columns={'datetime': 'Date'})
df['Date'] = pd.to_datetime(df['Date'])
df = df.set_index('Date')

# DD-affecting parameter grid
# Focus: risk scaling, stop width, position cap, BE threshold
elastic_risk_vals = [0.015, 0.017, 0.019]  # primary risk
stoch_risk_vals = [0.010, 0.013]
keltner_risk_vals = [0.008, 0.012]
atr_stop_vals = [2.5, 3.0, 3.5]
pos_cap_vals = [0.5, 0.6, 0.7]
be_threshold_vals = [0.8, 1.0]

grid = list(product(elastic_risk_vals, stoch_risk_vals, keltner_risk_vals,
                     atr_stop_vals, pos_cap_vals, be_threshold_vals))

print(f"SWEEP BB21_S3 on SOL -- {len(grid)} combos")
print("=" * 100)

results = []
for i, (er, sr, kr, atr_s, pc, be) in enumerate(grid):
    bt = Backtest(df, StratClass, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    stats = bt.run(
        ELASTIC_RISK=er, ELASTIC_RISK_HIGH=er+0.001, ELASTIC_RISK_LOW=er-0.006,
        STOCH_RISK=sr, KELTNER_RISK=kr,
        ATR_STOP_MULT=atr_s, POS_CAP=pc, BE_THRESHOLD_R=be,
        VERBOSE=False
    )
    ret = stats['Return [%]']
    sharpe = stats['Sharpe Ratio']
    dd = stats['Max. Drawdown [%]']
    trades = stats['# Trades']
    wr = stats['Win Rate [%]']
    sharpe_v = sharpe if sharpe == sharpe else 0
    wr_v = wr if wr == wr else 0

    results.append({
        'er': er, 'sr': sr, 'kr': kr, 'atr_s': atr_s, 'pc': pc, 'be': be,
        'ret': ret, 'sharpe': sharpe_v, 'dd': dd, 'trades': trades, 'wr': wr_v
    })

    if (i+1) % 20 == 0:
        print(f"  [{i+1}/{len(grid)}] completed...")

# Sort by DD (least negative = best)
results.sort(key=lambda x: x['dd'], reverse=True)

print(f"\n{'='*100}")
print(f"TOP 15 BY LOWEST DD (Sharpe > 1.0 filter):")
print(f"{'ER':>5} {'SR':>5} {'KR':>5} {'ATR':>4} {'CAP':>4} {'BE':>4} | {'Ret%':>7} {'Sharpe':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5}")
print("-" * 80)
count = 0
for r in results:
    if r['sharpe'] > 1.0 and r['trades'] >= 20:
        print(f"{r['er']:5.3f} {r['sr']:5.3f} {r['kr']:5.3f} {r['atr_s']:4.1f} {r['pc']:4.1f} {r['be']:4.1f} | "
              f"{r['ret']:7.1f} {r['sharpe']:7.3f} {r['dd']:7.2f} {r['trades']:4d} {r['wr']:5.1f}")
        count += 1
        if count >= 15:
            break

print(f"\n{'='*100}")
print(f"TOP 15 BY BEST COMPOSITE (DD-weighted):")
# DD-weighted composite: extra weight on DD
print(f"{'ER':>5} {'SR':>5} {'KR':>5} {'ATR':>4} {'CAP':>4} {'BE':>4} | {'Ret%':>7} {'Sharpe':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5} {'Comp':>5}")
print("-" * 90)

for r in results:
    sn = min(max(r['sharpe'], 0), 3.0) / 3.0
    rn = min(max(r['ret'], 0), 200.0) / 200.0
    dn = 1.0 - min(abs(r['dd']), 50.0) / 50.0
    wn = min(max(r['wr'], 0), 100.0) / 100.0
    # DD-weighted: 0.30 sharpe + 0.20 return + 0.40 DD + 0.10 WR
    r['comp_dd'] = (0.30 * sn + 0.20 * rn + 0.40 * dn + 0.10 * wn) * 100

results.sort(key=lambda x: x['comp_dd'], reverse=True)
count = 0
for r in results:
    if r['sharpe'] > 1.0 and r['trades'] >= 20:
        print(f"{r['er']:5.3f} {r['sr']:5.3f} {r['kr']:5.3f} {r['atr_s']:4.1f} {r['pc']:4.1f} {r['be']:4.1f} | "
              f"{r['ret']:7.1f} {r['sharpe']:7.3f} {r['dd']:7.2f} {r['trades']:4d} {r['wr']:5.1f} {r['comp_dd']:5.1f}")
        count += 1
        if count >= 15:
            break

# Also show baseline for reference
print(f"\nBASELINE (record #14): ER=0.019 SR=0.013 KR=0.012 ATR=2.5 CAP=0.7 BE=1.0")
bl = [r for r in results if r['er']==0.019 and r['sr']==0.013 and r['atr_s']==2.5 and r['pc']==0.7 and r['be']==1.0 and r['kr']==0.012]
if bl:
    b = bl[0]
    print(f"  Ret={b['ret']:.1f}% S={b['sharpe']:.3f} DD={b['dd']:.2f}% Tr={b['trades']} WR={b['wr']:.1f}% CompDD={b['comp_dd']:.1f}")

print(f"\nTotal combos: {len(grid)}")
print("SWEEP DONE")
