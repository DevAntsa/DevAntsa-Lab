"""
Sweep optimization for BB24 strategies -- find MAX RETURN within CFT DD limit (-10%).

Sweeps both S1 (multi-signal) and S2 (pure elastic) architectures across:
- Risk levels (1.0% to 3.0%)
- Trail width (standard vs wide vs ultra-wide)
- Partial thresholds (standard vs delayed)
- SMA50 gate (on/off)
- Deep loser cut timing

Target: MAX return with DD > -10% on SOL-4h
"""
import pandas as pd
import numpy as np
import os
import importlib.util
from itertools import product

# Load both strategy classes
spec1 = importlib.util.spec_from_file_location("bb24s1",
    r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies\BB24_S1_MaxReturnMultiSignal_QUAL_632.7pct.py')
mod1 = importlib.util.module_from_spec(spec1)
spec1.loader.exec_module(mod1)
MultiSignalClass = mod1.MaxReturnMultiSignal

spec2 = importlib.util.spec_from_file_location("bb24s2",
    r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies\BB24_S2_GreedyElasticRunner_QUAL_872.8pct.py')
mod2 = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(mod2)
ElasticClass = mod2.GreedyElasticRunner

from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
df = pd.read_csv(os.path.join(DATA_DIR, 'SOL-USD-4h.csv'))
df = df.rename(columns={'datetime': 'Date'})
df['Date'] = pd.to_datetime(df['Date'])
df = df.set_index('Date')

# ============================================================
# SWEEP 1: Pure ElasticReclaim (S2 architecture -- wide trail)
# ============================================================
print("=" * 100)
print("SWEEP 1: GreedyElasticRunner (wide trail, delayed partials) on SOL")
print("=" * 100)

risk_vals = [0.012, 0.014, 0.016, 0.018, 0.020, 0.022, 0.024, 0.026, 0.028, 0.030]
# Trail configs: (HIGH_R, HIGH_MULT, MID_R, MID_MULT, LOW_MULT, label)
trail_configs = [
    (4.0, 2.0, 2.0, 2.5, 3.0, "standard"),      # BB21 proven
    (5.0, 2.5, 2.5, 3.0, 3.5, "wide"),            # S2 original
    (4.0, 2.0, 2.0, 2.8, 3.3, "mid"),             # hybrid
]
# Partial configs: (S1R, S1P, S2R, S2P, S3R, S3P, label)
partial_configs = [
    (1.5, 0.20, 2.5, 0.25, 3.5, 0.35, "standard"),   # BB21 proven
    (2.0, 0.15, 3.5, 0.20, 5.0, 0.30, "delayed"),     # S2 original
    (1.5, 0.15, 2.5, 0.20, 4.0, 0.30, "hybrid"),      # mix
]
dlb_vals = [6, 8]  # deep loser bar

grid_s2 = list(product(risk_vals, trail_configs, partial_configs, dlb_vals))
print(f"Grid size: {len(grid_s2)} combos")

results_s2 = []
for i, (risk, trail, partial, dlb) in enumerate(grid_s2):
    bt = Backtest(df, ElasticClass, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    stats = bt.run(
        RISK_PCT=risk,
        TRAIL_HIGH_R=trail[0], TRAIL_HIGH_MULT=trail[1],
        TRAIL_MID_R=trail[2], TRAIL_MID_MULT=trail[3],
        TRAIL_LOW_MULT=trail[4],
        STAGE1_R=partial[0], STAGE1_PORTION=partial[1],
        STAGE2_R=partial[2], STAGE2_PORTION=partial[3],
        STAGE3_R=partial[4], STAGE3_PORTION=partial[5],
        DEEP_LOSER_BAR=dlb,
        VERBOSE=False
    )
    ret = stats['Return [%]']
    sharpe = stats['Sharpe Ratio']
    dd = stats['Max. Drawdown [%]']
    trades = stats['# Trades']
    wr = stats['Win Rate [%]']
    s_v = sharpe if sharpe == sharpe else 0
    w_v = wr if wr == wr else 0
    results_s2.append({
        'risk': risk, 'trail': trail[5], 'partial': partial[6], 'dlb': dlb,
        'ret': ret, 'sharpe': s_v, 'dd': dd, 'trades': trades, 'wr': w_v
    })
    if (i+1) % 30 == 0:
        print(f"  [{i+1}/{len(grid_s2)}] completed...")

# Filter DD > -10% and sort by return
cft_s2 = [r for r in results_s2 if r['dd'] > -10.0 and r['trades'] >= 20 and r['sharpe'] > 0.5]
cft_s2.sort(key=lambda x: x['ret'], reverse=True)

print(f"\n{'='*100}")
print(f"TOP 20 GreedyElasticRunner configs with DD > -10%:")
print(f"{'Risk':>5} {'Trail':>10} {'Partial':>10} {'DLB':>4} | {'Ret%':>8} {'Sharpe':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5}")
print("-" * 75)
for r in cft_s2[:20]:
    print(f"{r['risk']:5.3f} {r['trail']:>10} {r['partial']:>10} {r['dlb']:4d} | "
          f"{r['ret']:8.1f} {r['sharpe']:7.3f} {r['dd']:7.2f} {r['trades']:4d} {r['wr']:5.1f}")

# ============================================================
# SWEEP 2: Multi-signal portfolio (S1 architecture)
# ============================================================
print(f"\n{'='*100}")
print("SWEEP 2: MaxReturnMultiSignal (multi-signal portfolio) on SOL")
print("=" * 100)

# For multi-signal, sweep elastic risk + secondary risks + trail
elastic_risk_vals = [0.015, 0.018, 0.020, 0.022, 0.025, 0.028, 0.030]
stoch_risk_vals = [0.010, 0.013, 0.016, 0.020]
keltner_risk_vals = [0.008, 0.012, 0.015]
trail_configs_ms = [
    (4.0, 2.0, 2.0, 2.5, 3.0, "standard"),
    (5.0, 2.5, 2.5, 3.0, 3.5, "wide"),
]

grid_ms = list(product(elastic_risk_vals, stoch_risk_vals, keltner_risk_vals, trail_configs_ms))
print(f"Grid size: {len(grid_ms)} combos")

results_ms = []
for i, (er, sr, kr, trail) in enumerate(grid_ms):
    bt = Backtest(df, MultiSignalClass, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    stats = bt.run(
        ELASTIC_RISK=er, ELASTIC_RISK_HIGH=er+0.003, ELASTIC_RISK_LOW=er-0.010,
        STOCH_RISK=sr, KELTNER_RISK=kr,
        TRAIL_HIGH_R=trail[0], TRAIL_HIGH_MULT=trail[1],
        TRAIL_MID_R=trail[2], TRAIL_MID_MULT=trail[3],
        TRAIL_LOW_MULT=trail[4],
        VERBOSE=False
    )
    ret = stats['Return [%]']
    sharpe = stats['Sharpe Ratio']
    dd = stats['Max. Drawdown [%]']
    trades = stats['# Trades']
    wr = stats['Win Rate [%]']
    s_v = sharpe if sharpe == sharpe else 0
    w_v = wr if wr == wr else 0
    results_ms.append({
        'er': er, 'sr': sr, 'kr': kr, 'trail': trail[5],
        'ret': ret, 'sharpe': s_v, 'dd': dd, 'trades': trades, 'wr': w_v
    })
    if (i+1) % 30 == 0:
        print(f"  [{i+1}/{len(grid_ms)}] completed...")

# Filter DD > -10% and sort by return
cft_ms = [r for r in results_ms if r['dd'] > -10.0 and r['trades'] >= 20 and r['sharpe'] > 0.5]
cft_ms.sort(key=lambda x: x['ret'], reverse=True)

print(f"\n{'='*100}")
print(f"TOP 20 MaxReturnMultiSignal configs with DD > -10%:")
print(f"{'ER':>5} {'SR':>5} {'KR':>5} {'Trail':>10} | {'Ret%':>8} {'Sharpe':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5}")
print("-" * 75)
for r in cft_ms[:20]:
    print(f"{r['er']:5.3f} {r['sr']:5.3f} {r['kr']:5.3f} {r['trail']:>10} | "
          f"{r['ret']:8.1f} {r['sharpe']:7.3f} {r['dd']:7.2f} {r['trades']:4d} {r['wr']:5.1f}")

# ============================================================
# COMPARISON: Show the Pareto frontier (DD vs Return)
# ============================================================
print(f"\n{'='*100}")
print("PARETO FRONTIER: DD vs Return (all configs, DD > -12%)")
print("=" * 100)

all_results = []
for r in results_s2:
    r['type'] = 'Elastic'
    all_results.append(r)
for r in results_ms:
    r['type'] = 'MultiSig'
    all_results.append(r)

# DD buckets
dd_buckets = [(-6, -5), (-7, -6), (-8, -7), (-9, -8), (-10, -9), (-11, -10), (-12, -11)]
print(f"{'DD Range':>12} | {'Best Ret%':>9} {'Type':>10} {'Sharpe':>7} {'Trades':>6}")
print("-" * 55)
for dd_low, dd_high in dd_buckets:
    bucket = [r for r in all_results if dd_low < r['dd'] <= dd_high and r['trades'] >= 20 and r['sharpe'] > 0]
    if bucket:
        best = max(bucket, key=lambda x: x['ret'])
        print(f"  {dd_high}% to {dd_low}% | {best['ret']:9.1f} {best['type']:>10} {best['sharpe']:7.3f} {best['trades']:6d}")
    else:
        print(f"  {dd_high}% to {dd_low}% | {'(none)':>9}")

# Also show BB21 baseline for reference
print(f"\nREFERENCE: BB21_S3 record = +201.0% S=1.61 DD=-8.53%")
print(f"Target: Beat +201% return within DD > -10%")

print(f"\nTotal combos tested: {len(results_s2)} (Elastic) + {len(results_ms)} (MultiSig) = {len(all_results)}")
print("SWEEP DONE")
