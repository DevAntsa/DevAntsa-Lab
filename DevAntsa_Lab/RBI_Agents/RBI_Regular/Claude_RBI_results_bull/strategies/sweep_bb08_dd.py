"""Sweep optimization for BB08_S3_DonchianCFT on BTC - minimize DD"""
import pandas as pd
import numpy as np
import os
import sys
import importlib.util
from itertools import product

spec = importlib.util.spec_from_file_location("bb08",
    r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies\BB08_S3_DonchianCFT_QUAL_81.1pct.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
StratClass = mod.DonchianCFT

from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
df = pd.read_csv(os.path.join(DATA_DIR, 'BTC-USD-4h.csv'))
df = df.rename(columns={'datetime': 'Date'})
df['Date'] = pd.to_datetime(df['Date'])
df = df.set_index('Date')

# DD-affecting parameter grid
risk_vals = [0.008, 0.010, 0.011, 0.013]
atr_stop_vals = [2.0, 2.5, 3.0, 3.5]
pos_cap_vals = [0.4, 0.5, 0.6, 0.7]
be_threshold_vals = [0.8, 1.0, 1.2]
deep_loser_bar_vals = [4, 6]
deep_loser_r_vals = [-0.6, -0.8]

grid = list(product(risk_vals, atr_stop_vals, pos_cap_vals,
                     be_threshold_vals, deep_loser_bar_vals, deep_loser_r_vals))

print(f"SWEEP BB08_S3 on BTC -- {len(grid)} combos")
print("=" * 100)

results = []
for i, (rsk, atr_s, pc, be, dlb, dlr) in enumerate(grid):
    bt = Backtest(df, StratClass, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    stats = bt.run(
        RISK_PCT=rsk, ATR_STOP_MULT=atr_s, POS_CAP=pc,
        BE_THRESHOLD_R=be, DEEP_LOSER_BAR=dlb, DEEP_LOSER_R=dlr,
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
        'rsk': rsk, 'atr_s': atr_s, 'pc': pc, 'be': be, 'dlb': dlb, 'dlr': dlr,
        'ret': ret, 'sharpe': sharpe_v, 'dd': dd, 'trades': trades, 'wr': wr_v
    })

    if (i+1) % 50 == 0:
        print(f"  [{i+1}/{len(grid)}] completed...")

# Sort by DD (least negative = best)
results.sort(key=lambda x: x['dd'], reverse=True)

print(f"\n{'='*100}")
print(f"TOP 15 BY LOWEST DD (Sharpe > 0.8 filter):")
print(f"{'RSK':>5} {'ATR':>4} {'CAP':>4} {'BE':>4} {'DLB':>4} {'DLR':>5} | {'Ret%':>7} {'Sharpe':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5}")
print("-" * 80)
count = 0
for r in results:
    if r['sharpe'] > 0.8 and r['trades'] >= 20:
        print(f"{r['rsk']:5.3f} {r['atr_s']:4.1f} {r['pc']:4.1f} {r['be']:4.1f} {r['dlb']:4d} {r['dlr']:5.2f} | "
              f"{r['ret']:7.1f} {r['sharpe']:7.3f} {r['dd']:7.2f} {r['trades']:4d} {r['wr']:5.1f}")
        count += 1
        if count >= 15:
            break

print(f"\n{'='*100}")
print(f"TOP 15 BY BEST COMPOSITE (DD-weighted):")
print(f"{'RSK':>5} {'ATR':>4} {'CAP':>4} {'BE':>4} {'DLB':>4} {'DLR':>5} | {'Ret%':>7} {'Sharpe':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5} {'Comp':>5}")
print("-" * 90)

for r in results:
    sn = min(max(r['sharpe'], 0), 3.0) / 3.0
    rn = min(max(r['ret'], 0), 200.0) / 200.0
    dn = 1.0 - min(abs(r['dd']), 50.0) / 50.0
    wn = min(max(r['wr'], 0), 100.0) / 100.0
    r['comp_dd'] = (0.30 * sn + 0.20 * rn + 0.40 * dn + 0.10 * wn) * 100

results.sort(key=lambda x: x['comp_dd'], reverse=True)
count = 0
for r in results:
    if r['sharpe'] > 0.8 and r['trades'] >= 20:
        print(f"{r['rsk']:5.3f} {r['atr_s']:4.1f} {r['pc']:4.1f} {r['be']:4.1f} {r['dlb']:4d} {r['dlr']:5.2f} | "
              f"{r['ret']:7.1f} {r['sharpe']:7.3f} {r['dd']:7.2f} {r['trades']:4d} {r['wr']:5.1f} {r['comp_dd']:5.1f}")
        count += 1
        if count >= 15:
            break

# Baseline reference
print(f"\nBASELINE: RSK=0.011 ATR=2.5 CAP=0.7 BE=1.0 DLB=6 DLR=-0.8")
bl = [r for r in results if r['rsk']==0.011 and r['atr_s']==2.5 and r['pc']==0.7 and r['be']==1.0 and r['dlb']==6 and r['dlr']==-0.8]
if bl:
    b = bl[0]
    print(f"  Ret={b['ret']:.1f}% S={b['sharpe']:.3f} DD={b['dd']:.2f}% Tr={b['trades']} WR={b['wr']:.1f}% CompDD={b['comp_dd']:.1f}")

print(f"\nTotal combos: {len(grid)}")
print("SWEEP DONE")
