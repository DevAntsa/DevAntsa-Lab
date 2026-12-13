"""BB32 DD-focused sweep: find best composite at DD < -8% (strict) and DD < -10% (CFT)."""
import pandas as pd, numpy as np, os, sys
sys.path.insert(0, r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies')
import importlib.util

def load_strat(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, name)

STRAT_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies'
FisherTransformCross = load_strat('FisherTransformCross', f'{STRAT_DIR}\\BB32_S1_FisherTransformCross_QUAL_159.1pct.py')
CoppockCurveBull = load_strat('CoppockCurveBull', f'{STRAT_DIR}\\BB32_S2_CoppockCurveBull_QUAL_216.9pct.py')
AroonOscBreakout = load_strat('AroonOscBreakout', f'{STRAT_DIR}\\BB32_S3_AroonOscBreakout_QUAL_137.4pct.py')
from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

def run(strat_cls, label, asset_file='SOL-USD-4h.csv', **kwargs):
    df = pd.read_csv(os.path.join(DATA_DIR, asset_file))
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')
    bt = Backtest(df, strat_cls, cash=1_000_000, commission=0.001, exclusive_orders=False)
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

print("=" * 120)
print("DD FLAGS: *** = DD < 8% (strict pass), ** = DD < 10% (CFT pass)")
print("=" * 120)

# ============================================================
# S2 COPPOCK -- already well-swept, focus on DD reduction combos
# ============================================================
print("\n=== S2 COPPOCK DD REDUCTION (SOL) ===\n")
base_cop = dict(ROC1_PERIOD=12, ROC2_PERIOD=8, WMA_PERIOD=6)

print("Risk reduction (pure):")
for r in [0.012, 0.013, 0.014, 0.015, 0.016, 0.017, 0.018]:
    run(CoppockCurveBull, f"risk {r*100:.1f}%", **base_cop, RISK_PCT=r)

print("\nRisk + wider stop (DD via fewer stopouts):")
for r in [0.015, 0.016, 0.017, 0.018]:
    run(CoppockCurveBull, f"risk {r*100:.1f}% + stop 3.0x", **base_cop, RISK_PCT=r, ATR_STOP_MULT=3.0)

print("\nRisk + tighter trail (capture profits faster):")
for r in [0.016, 0.018, 0.020]:
    run(CoppockCurveBull, f"risk {r*100:.1f}% + trail 1.5/2.0/2.5", **base_cop, RISK_PCT=r,
        TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5)

print("\nRisk + earlier partials:")
for r in [0.016, 0.018, 0.020]:
    run(CoppockCurveBull, f"risk {r*100:.1f}% + partials 1.0/2.0/3.0R", **base_cop, RISK_PCT=r,
        STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)

print("\nRisk + earlier BE:")
for r in [0.016, 0.018, 0.020]:
    run(CoppockCurveBull, f"risk {r*100:.1f}% + BE 0.5R", **base_cop, RISK_PCT=r, BE_THRESHOLD_R=0.5)
    run(CoppockCurveBull, f"risk {r*100:.1f}% + BE 0.8R", **base_cop, RISK_PCT=r, BE_THRESHOLD_R=0.8)

print("\nRisk + tighter loser cuts:")
for r in [0.018, 0.020]:
    run(CoppockCurveBull, f"risk {r*100:.1f}% + DLB6 DLR-0.6", **base_cop, RISK_PCT=r,
        DEEP_LOSER_BAR=6, DEEP_LOSER_R=-0.6)
    run(CoppockCurveBull, f"risk {r*100:.1f}% + DLB7 DLR-0.7 MLB15", **base_cop, RISK_PCT=r,
        DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7, MOD_LOSER_BAR=15)

print("\nBest combos (compound DD reduction):")
run(CoppockCurveBull, "r1.7% + BE0.8 + DLB7 DLR-0.7", **base_cop, RISK_PCT=0.017,
    BE_THRESHOLD_R=0.8, DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7)
run(CoppockCurveBull, "r1.8% + BE0.8 + DLB7 DLR-0.7", **base_cop, RISK_PCT=0.018,
    BE_THRESHOLD_R=0.8, DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7)
run(CoppockCurveBull, "r1.8% + trail1.5/2/2.5 + early1/2/3R", **base_cop, RISK_PCT=0.018,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)
run(CoppockCurveBull, "r1.8% + BE0.8 + DLB7 + trail1.5/2/2.5", **base_cop, RISK_PCT=0.018,
    BE_THRESHOLD_R=0.8, DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5)
run(CoppockCurveBull, "r2.0% + BE0.8 + DLB7 DLR-0.7", **base_cop, RISK_PCT=0.020,
    BE_THRESHOLD_R=0.8, DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7)
run(CoppockCurveBull, "r2.0% + BE0.5 + DLB6 DLR-0.6 MLB15", **base_cop, RISK_PCT=0.020,
    BE_THRESHOLD_R=0.5, DEEP_LOSER_BAR=6, DEEP_LOSER_R=-0.6, MOD_LOSER_BAR=15)

# ============================================================
# S1 FISHER -- deeper exit sweep at p20+s3.2
# ============================================================
print("\n\n=== S1 FISHER DD REDUCTION (SOL, p20 s3.2) ===\n")
base_fish = dict(FISHER_PERIOD=20, ATR_STOP_MULT=3.2)

print("Risk reduction:")
for r in [0.012, 0.013, 0.014, 0.015, 0.016, 0.018]:
    run(FisherTransformCross, f"risk {r*100:.1f}%", **base_fish, RISK_PCT=r)

print("\nRisk + exit combos:")
for r in [0.015, 0.018]:
    run(FisherTransformCross, f"r{r*100:.1f}% + trail1.5/2/2.5", **base_fish, RISK_PCT=r,
        TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5)
    run(FisherTransformCross, f"r{r*100:.1f}% + early1/2/3R", **base_fish, RISK_PCT=r,
        STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)
    run(FisherTransformCross, f"r{r*100:.1f}% + BE0.8", **base_fish, RISK_PCT=r, BE_THRESHOLD_R=0.8)
    run(FisherTransformCross, f"r{r*100:.1f}% + BE1.5", **base_fish, RISK_PCT=r, BE_THRESHOLD_R=1.5)
    run(FisherTransformCross, f"r{r*100:.1f}% + DLB7 DLR-0.7", **base_fish, RISK_PCT=r,
        DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7)
    run(FisherTransformCross, f"r{r*100:.1f}% + hold100", **base_fish, RISK_PCT=r, MAX_HOLD=100)

print("\nBest Fisher combos:")
run(FisherTransformCross, "r1.5% + trail1.5/2/2.5 + early1/2/3R + BE1.5 + hold100",
    **base_fish, RISK_PCT=0.015,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0, BE_THRESHOLD_R=1.5, MAX_HOLD=100)
run(FisherTransformCross, "r1.8% + trail1.5/2/2.5 + early1/2/3R + BE1.5 + hold100",
    **base_fish, RISK_PCT=0.018,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0, BE_THRESHOLD_R=1.5, MAX_HOLD=100)
run(FisherTransformCross, "r2.0% + trail1.5/2/2.5 + early1/2/3R + BE1.5 + hold100",
    **base_fish, RISK_PCT=0.020,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0, BE_THRESHOLD_R=1.5, MAX_HOLD=100)
run(FisherTransformCross, "r1.5% + BE0.8 + DLB7 DLR-0.7",
    **base_fish, RISK_PCT=0.015, BE_THRESHOLD_R=0.8, DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7)
run(FisherTransformCross, "r1.8% + BE0.8 + DLB7 DLR-0.7",
    **base_fish, RISK_PCT=0.018, BE_THRESHOLD_R=0.8, DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7)

# ============================================================
# S3 AROON -- full exit sweep (wasn't done before)
# ============================================================
print("\n\n=== S3 AROON FULL EXIT SWEEP (SOL, p20 t50) ===\n")
base_ar = dict(AROON_PERIOD=20, AROON_THRESHOLD=50)

print("Risk reduction:")
for r in [0.010, 0.012, 0.013, 0.015, 0.018]:
    run(AroonOscBreakout, f"risk {r*100:.1f}%", **base_ar, RISK_PCT=r)

print("\nStop width:")
for stop in [2.0, 2.5, 3.0, 3.2]:
    run(AroonOscBreakout, f"stop {stop}x + risk 1.3%", **base_ar, ATR_STOP_MULT=stop, RISK_PCT=0.013)

print("\nTrail:")
run(AroonOscBreakout, "r1.3% + trail1.5/2/2.5", **base_ar, RISK_PCT=0.013,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5)
run(AroonOscBreakout, "r1.3% + trail2.5/3/3.5", **base_ar, RISK_PCT=0.013,
    TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5)

print("\nPartials + BE:")
run(AroonOscBreakout, "r1.3% + early1/2/3R", **base_ar, RISK_PCT=0.013,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)
run(AroonOscBreakout, "r1.3% + BE0.8", **base_ar, RISK_PCT=0.013, BE_THRESHOLD_R=0.8)
run(AroonOscBreakout, "r1.3% + BE1.5", **base_ar, RISK_PCT=0.013, BE_THRESHOLD_R=1.5)

print("\nLoser cuts:")
run(AroonOscBreakout, "r1.3% + DLB6 DLR-0.6", **base_ar, RISK_PCT=0.013,
    DEEP_LOSER_BAR=6, DEEP_LOSER_R=-0.6)
run(AroonOscBreakout, "r1.3% + DLB7 DLR-0.7 MLB15", **base_ar, RISK_PCT=0.013,
    DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7, MOD_LOSER_BAR=15)
run(AroonOscBreakout, "r1.3% + hold100", **base_ar, RISK_PCT=0.013, MAX_HOLD=100)

print("\nBest Aroon combos:")
run(AroonOscBreakout, "r1.3% + s3.0 + BE0.8 + DLB7",
    **base_ar, RISK_PCT=0.013, ATR_STOP_MULT=3.0,
    BE_THRESHOLD_R=0.8, DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7)
run(AroonOscBreakout, "r1.5% + s3.0 + BE0.8 + DLB7",
    **base_ar, RISK_PCT=0.015, ATR_STOP_MULT=3.0,
    BE_THRESHOLD_R=0.8, DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7)
run(AroonOscBreakout, "r1.3% + s3.2 + trail1.5/2/2.5 + early1/2/3R + BE1.5 + hold100",
    **base_ar, RISK_PCT=0.013, ATR_STOP_MULT=3.2,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0, BE_THRESHOLD_R=1.5, MAX_HOLD=100)
run(AroonOscBreakout, "r1.5% + s3.2 + trail1.5/2/2.5 + early1/2/3R + BE1.5 + hold100",
    **base_ar, RISK_PCT=0.015, ATR_STOP_MULT=3.2,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0, BE_THRESHOLD_R=1.5, MAX_HOLD=100)
run(AroonOscBreakout, "r2.0% + s3.2 + trail1.5/2/2.5 + early1/2/3R + BE1.5 + hold100",
    **base_ar, RISK_PCT=0.020, ATR_STOP_MULT=3.2,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0, BE_THRESHOLD_R=1.5, MAX_HOLD=100)

print("\nDONE")
