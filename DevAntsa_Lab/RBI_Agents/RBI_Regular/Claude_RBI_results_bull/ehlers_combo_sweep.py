"""Combination sweep: stack best individual Ehlers improvements."""
import pandas as pd
import numpy as np
import os
import importlib.util
from backtesting import Backtest

spec = importlib.util.spec_from_file_location(
    "ehlers",
    r"C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies\BB31_S2_EhlersInstantTrend_QUAL_250.9pct.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
EhlersInstantTrend = mod.EhlersInstantTrend

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

assets = ['SOL-USD-4h.csv', 'BTC-USD-4h.csv', 'ETH-USD-4h.csv']

def run_config(label, **kwargs):
    results = {}
    for fname in assets:
        fpath = os.path.join(DATA_DIR, fname)
        df = pd.read_csv(fpath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')
        asset = fname.replace('.csv', '').replace('-USD-4h', '')

        bt = Backtest(df, EhlersInstantTrend, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(VERBOSE=False, **kwargs)
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio'] if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else 0
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]'] if stats['Win Rate [%]'] == stats['Win Rate [%]'] else 0
        sharpe_norm = min(max(sharpe, 0), 3.0) / 3.0
        return_norm = min(max(ret, 0), 200.0) / 200.0
        dd_norm = 1.0 - min(abs(dd), 50.0) / 50.0
        wr_norm = min(max(wr, 0), 100.0) / 100.0
        comp = (0.40 * sharpe_norm + 0.30 * return_norm + 0.20 * dd_norm + 0.10 * wr_norm) * 100
        results[asset] = {'S': sharpe, 'Ret': ret, 'DD': dd, 'T': trades, 'WR': wr, 'Comp': comp}

    sol = results['SOL']
    btc = results['BTC']
    eth = results['ETH']
    print(f"  {label:55s}")
    print(f"    SOL: S={sol['S']:5.2f} Ret={sol['Ret']:+7.1f}% DD={sol['DD']:6.2f}% T={sol['T']:3d} WR={sol['WR']:4.1f}% Comp={sol['Comp']:5.1f}")
    print(f"    BTC: S={btc['S']:5.2f} Ret={btc['Ret']:+7.1f}% DD={btc['DD']:6.2f}% T={btc['T']:3d} WR={btc['WR']:4.1f}% Comp={btc['Comp']:5.1f}")
    print(f"    ETH: S={eth['S']:5.2f} Ret={eth['Ret']:+7.1f}% DD={eth['DD']:6.2f}% T={eth['T']:3d} WR={eth['WR']:4.1f}% Comp={eth['Comp']:5.1f}")
    return results

print("=" * 100)
print("EHLERS IT COMBINATION SWEEP -- ALL ASSETS")
print("=" * 100)

# BASELINE
print("\n--- BASELINE ---")
run_config("baseline")

# COMBO 1: Tighter trail only (the #1 winner)
print("\n--- COMBO 1: tighter trail ---")
run_config("trail 1.5/2.0/2.5",
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5)

# COMBO 2: Tighter trail + earlier R thresholds
print("\n--- COMBO 2: tighter trail + earlier R ---")
run_config("trail 1.5/2.0/2.5 + R 3.0/1.5",
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    TRAIL_HIGH_R=3.0, TRAIL_MID_R=1.5)

# COMBO 3: Tighter trail + tighter partials
print("\n--- COMBO 3: tighter trail + tighter partials ---")
run_config("trail 1.5/2.0/2.5 + stage 1.0/2.0/3.0",
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)

# COMBO 4: Tighter trail + max hold 100
print("\n--- COMBO 4: tighter trail + max hold 100 ---")
run_config("trail 1.5/2.0/2.5 + hold 100",
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    MAX_HOLD=100)

# COMBO 5: Tighter trail + BE 1.5R
print("\n--- COMBO 5: tighter trail + BE 1.5R ---")
run_config("trail 1.5/2.0/2.5 + BE 1.5R",
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    BE_THRESHOLD_R=1.5)

# COMBO 6: Tighter trail + earlier R + tighter partials
print("\n--- COMBO 6: trail + R + partials ---")
run_config("trail 1.5/2.0/2.5 + R 3.0/1.5 + stage 1.0/2.0/3.0",
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    TRAIL_HIGH_R=3.0, TRAIL_MID_R=1.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)

# COMBO 7: Tighter trail + hold 100 + BE 1.5R
print("\n--- COMBO 7: trail + hold + BE ---")
run_config("trail 1.5/2.0/2.5 + hold 100 + BE 1.5R",
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    MAX_HOLD=100, BE_THRESHOLD_R=1.5)

# COMBO 8: ALL best singles combined
print("\n--- COMBO 8: ALL best combined ---")
run_config("trail 1.5/2.0/2.5 + R 3.0/1.5 + stage 1.0/2.0/3.0 + hold 100 + BE 1.5R",
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    TRAIL_HIGH_R=3.0, TRAIL_MID_R=1.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0,
    MAX_HOLD=100, BE_THRESHOLD_R=1.5)

# COMBO 9: Even tighter trail (1.2/1.7/2.2) -- push the discovery
print("\n--- COMBO 9: even tighter trail ---")
run_config("trail 1.2/1.7/2.2",
    TRAIL_HIGH_MULT=1.2, TRAIL_MID_MULT=1.7, TRAIL_LOW_MULT=2.2)

# COMBO 10: Moderate tighter trail (1.3/1.8/2.3) -- between baseline and tighter
print("\n--- COMBO 10: moderate tighter trail ---")
run_config("trail 1.3/1.8/2.3",
    TRAIL_HIGH_MULT=1.3, TRAIL_MID_MULT=1.8, TRAIL_LOW_MULT=2.3)

# COMBO 11: patient mod loser + tighter trail
print("\n--- COMBO 11: patient mod loser + tighter trail ---")
run_config("trail 1.5/2.0/2.5 + mod loser bar25",
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    MOD_LOSER_BAR=25)

print("\n" + "=" * 100)
print("DONE")
