"""BB33 Sweep 1: S1 VW-TSMOM optimization + S2/S3 threshold diagnosis."""
import pandas as pd, numpy as np, os, importlib.util
from backtesting import Backtest

STRAT_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies'
DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

def load_strat(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, name)

VW = load_strat('VolumeWeightedTSMOM', f'{STRAT_DIR}\\BB33_S1_VolumeWeightedTSMOM.py')
HR = load_strat('HurstRegimeEhlers', f'{STRAT_DIR}\\BB33_S2_HurstRegimeEhlers.py')
PE = load_strat('PermutationEntropyCCI', f'{STRAT_DIR}\\BB33_S3_PermutationEntropyCCI.py')

def run(strat_cls, label, asset_file='SOL-USD-4h.csv', **kwargs):
    df = pd.read_csv(os.path.join(DATA_DIR, asset_file))
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')
    bt = Backtest(df, strat_cls, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    s = bt.run(VERBOSE=False, **kwargs)
    ret = s['Return [%]']
    sharpe = s['Sharpe Ratio'] if s['Sharpe Ratio'] == s['Sharpe Ratio'] else 0
    dd = s['Max. Drawdown [%]']
    trades = s['# Trades']
    wr = s['Win Rate [%]'] if s['Win Rate [%]'] == s['Win Rate [%]'] else 0
    sn = min(max(sharpe, 0), 3.0) / 3.0
    rn = min(max(ret, 0), 200.0) / 200.0
    dn = 1.0 - min(abs(dd), 50.0) / 50.0
    wn = min(max(wr, 0), 100.0) / 100.0
    comp = (0.40 * sn + 0.30 * rn + 0.20 * dn + 0.10 * wn) * 100
    dd_flag = " ***" if dd > -8.0 else (" **" if dd > -10.0 else "")
    print(f"  {label:55s} | S={sharpe:5.2f} Ret={ret:+7.1f}% DD={dd:6.2f}% T={trades:3d} WR={wr:4.1f}% Comp={comp:5.1f}{dd_flag}")
    return comp, dd

print("=== S1 VW-TSMOM: DD OPTIMIZATION (SOL) ===\n")
print("Risk sweep:")
for r in [0.013, 0.015, 0.017, 0.020]:
    run(VW, f"risk {r*100:.1f}%", RISK_PCT=r)

print("\nStop sweep (at 1.5% risk):")
for s in [2.0, 2.2, 2.5, 3.0, 3.5]:
    run(VW, f"r1.5% + stop {s}x", RISK_PCT=0.015, ATR_STOP_MULT=s)

print("\nLookback sweep (at 2.0% risk):")
for lb in [10, 15, 20, 25, 30, 40]:
    run(VW, f"lookback {lb}", TSMOM_LOOKBACK=lb)

print("\nThreshold sweep (at 2.0% risk):")
for th in [-0.05, -0.02, 0.0, 0.02, 0.05, 0.10]:
    run(VW, f"threshold {th:.2f}", TSMOM_THRESHOLD=th)

print("\nBest combos:")
run(VW, "r1.5% + s2.5 + lb20 + th0.0", RISK_PCT=0.015, ATR_STOP_MULT=2.5, TSMOM_LOOKBACK=20)
run(VW, "r1.5% + s2.2 + lb20", RISK_PCT=0.015, ATR_STOP_MULT=2.2)
run(VW, "r1.7% + s2.5 + lb20", RISK_PCT=0.017, ATR_STOP_MULT=2.5)
run(VW, "r1.5% + s2.0 + lb15", RISK_PCT=0.015, ATR_STOP_MULT=2.0, TSMOM_LOOKBACK=15)
run(VW, "r1.5% + s2.5 + lb15", RISK_PCT=0.015, ATR_STOP_MULT=2.5, TSMOM_LOOKBACK=15)

print("\nTrail sweep (at r1.5%, s2.5):")
# Tighter trail (proven for Ehlers)
run(VW, "r1.5% + s2.5 + tight trail 1.5/2.0/2.5", RISK_PCT=0.015, ATR_STOP_MULT=2.5,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5)
# Wider trail
run(VW, "r1.5% + s2.5 + wide trail 2.5/3.0/3.5", RISK_PCT=0.015, ATR_STOP_MULT=2.5,
    TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5)

print("\nBE sweep:")
run(VW, "r1.5% + s2.5 + BE 0.8R", RISK_PCT=0.015, ATR_STOP_MULT=2.5, BE_THRESHOLD_R=0.8)
run(VW, "r1.5% + s2.5 + BE 1.5R", RISK_PCT=0.015, ATR_STOP_MULT=2.5, BE_THRESHOLD_R=1.5)

print("\nLoser cut sweep:")
run(VW, "r1.5% + s2.5 + DLB7 DLR-0.7", RISK_PCT=0.015, ATR_STOP_MULT=2.5,
    DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7)
run(VW, "r1.5% + s2.5 + DLB6 DLR-0.6", RISK_PCT=0.015, ATR_STOP_MULT=2.5,
    DEEP_LOSER_BAR=6, DEEP_LOSER_R=-0.6)

print("\n\n=== S2 HURST REGIME: THRESHOLD DIAGNOSIS (SOL) ===\n")
print("Hurst threshold sweep:")
for h in [0.40, 0.45, 0.50, 0.52, 0.55, 0.58, 0.60]:
    run(HR, f"hurst > {h:.2f}", HURST_THRESHOLD=h)
# Also test without Hurst gate (threshold = 0)
run(HR, "NO hurst gate (baseline Ehlers)", HURST_THRESHOLD=0.0)

print("\n\n=== S3 PE+CCI: THRESHOLD DIAGNOSIS (SOL) ===\n")
print("PE threshold sweep:")
for pe in [0.70, 0.80, 0.85, 0.90, 0.92, 0.95, 0.98, 1.0]:
    run(PE, f"PE < {pe:.2f}", PE_THRESHOLD=pe)

print("\nPE window sweep (at PE<0.95):")
for w in [15, 20, 30, 40, 50]:
    run(PE, f"PE win={w} + PE<0.95", PE_THRESHOLD=0.95, PE_WINDOW=w)

print("\nPE order sweep (at PE<0.95, win=30):")
for o in [3, 4, 5]:
    run(PE, f"PE order={o} + PE<0.95", PE_THRESHOLD=0.95, PE_ORDER=o)

print("\nDONE")
