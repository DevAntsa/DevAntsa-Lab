"""Systematic parameter sweep for EhlersInstantTrend on SOL-4h."""
import pandas as pd
import numpy as np
import os
import importlib.util
from backtesting import Backtest

# Import strategy
spec = importlib.util.spec_from_file_location(
    "ehlers",
    r"C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies\BB31_S2_EhlersInstantTrend_QUAL_250.9pct.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
EhlersInstantTrend = mod.EhlersInstantTrend

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

# Load SOL data
df = pd.read_csv(os.path.join(DATA_DIR, 'SOL-USD-4h.csv'))
df = df.rename(columns={'datetime': 'Date'})
df['Date'] = pd.to_datetime(df['Date'])
df = df.set_index('Date')

def run_config(label, **kwargs):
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
    print(f"  {label:45s} | S={sharpe:5.2f} | Ret={ret:+7.1f}% | DD={dd:6.2f}% | T={trades:3d} | WR={wr:4.1f}% | Comp={comp:5.1f}")
    return comp, sharpe, ret, dd, trades, wr

print("=" * 120)
print("EHLERS IT PARAMETER SWEEP -- SOL 4h")
print("=" * 120)

# BASELINE
print("\n--- BASELINE ---")
run_config("baseline (2.0% risk, 2.5x stop, std trail)")

# PHASE 1: RISK AMPLIFICATION
print("\n--- RISK AMPLIFICATION ---")
run_config("risk 2.5%, cap 0.7", RISK_PCT=0.025)
run_config("risk 3.0%, cap 0.7", RISK_PCT=0.030)
run_config("risk 2.0%, cap 0.8", POS_CAP=0.8)
run_config("risk 2.5%, cap 0.8", RISK_PCT=0.025, POS_CAP=0.8)

# PHASE 2: STOP DISTANCE
print("\n--- STOP DISTANCE ---")
run_config("stop 2.0x ATR", ATR_STOP_MULT=2.0)
run_config("stop 3.0x ATR", ATR_STOP_MULT=3.0)
run_config("stop 3.5x ATR", ATR_STOP_MULT=3.5)

# PHASE 3: TRAIL WIDTH
print("\n--- TRAIL WIDTH ---")
run_config("wider trail (2.5/3.0/3.5)", TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5)
run_config("much wider trail (3.0/3.5/4.0)", TRAIL_HIGH_MULT=3.0, TRAIL_MID_MULT=3.5, TRAIL_LOW_MULT=4.0)
run_config("tighter trail (1.5/2.0/2.5)", TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5)

# PHASE 4: TRAIL R THRESHOLDS
print("\n--- TRAIL R THRESHOLDS ---")
run_config("trail R: 3.0/1.5 (earlier tight)", TRAIL_HIGH_R=3.0, TRAIL_MID_R=1.5)
run_config("trail R: 5.0/3.0 (later tight)", TRAIL_HIGH_R=5.0, TRAIL_MID_R=3.0)

# PHASE 5: BREAK-EVEN
print("\n--- BREAK-EVEN ---")
run_config("BE at 0.8R", BE_THRESHOLD_R=0.8)
run_config("BE at 1.2R", BE_THRESHOLD_R=1.2)
run_config("BE at 1.5R (delayed)", BE_THRESHOLD_R=1.5)

# PHASE 6: LOSER CUTS
print("\n--- LOSER CUTS ---")
run_config("deep loser bar6 R<-0.6", DEEP_LOSER_BAR=6, DEEP_LOSER_R=-0.6)
run_config("deep loser bar10 R<-1.0 (slower)", DEEP_LOSER_BAR=10, DEEP_LOSER_R=-1.0)
run_config("mod loser bar15", MOD_LOSER_BAR=15)
run_config("mod loser bar25 (patient)", MOD_LOSER_BAR=25)

# PHASE 7: MAX HOLD
print("\n--- MAX HOLD ---")
run_config("max hold 100", MAX_HOLD=100)
run_config("max hold 150", MAX_HOLD=150)
run_config("max hold 300", MAX_HOLD=300)

# PHASE 8: PARTIAL CASCADE
print("\n--- PARTIAL CASCADE ---")
run_config("partials 30/30/40 (bigger early)", STAGE1_PORTION=0.30, STAGE2_PORTION=0.30, STAGE3_PORTION=0.40)
run_config("partials 15/20/30 (smaller)", STAGE1_PORTION=0.15, STAGE2_PORTION=0.20, STAGE3_PORTION=0.30)
run_config("stage R: 2.0/3.0/4.0 (wider)", STAGE1_R=2.0, STAGE2_R=3.0, STAGE3_R=4.0)
run_config("stage R: 1.0/2.0/3.0 (tighter)", STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)
run_config("no partials (trail only)", STAGE1_R=999, STAGE2_R=999, STAGE3_R=999)

print("\n" + "=" * 120)
print("DONE -- pick best configs and combine")
