"""BB32 DD sweep 2: Aroon wider trail combos + final best configs for all 3."""
import pandas as pd, numpy as np, os, importlib.util
from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
STRAT_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies'

def load_strat(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, name)

AroonOscBreakout = load_strat('AroonOscBreakout', f'{STRAT_DIR}\\BB32_S3_AroonOscBreakout_QUAL_137.4pct.py')
CoppockCurveBull = load_strat('CoppockCurveBull', f'{STRAT_DIR}\\BB32_S2_CoppockCurveBull_QUAL_216.9pct.py')
FisherTransformCross = load_strat('FisherTransformCross', f'{STRAT_DIR}\\BB32_S1_FisherTransformCross_QUAL_159.1pct.py')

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

base_ar = dict(AROON_PERIOD=20, AROON_THRESHOLD=50)

print("=== S3 AROON: WIDER TRAIL DEEP OPTIMIZATION ===\n")

print("Wider trail + risk sweep:")
for r in [0.013, 0.015, 0.018, 0.020]:
    run(AroonOscBreakout, f"widetrail 2.5/3/3.5 + r{r*100:.1f}%", **base_ar, RISK_PCT=r,
        TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5)

print("\nWider trail + DLB7 combos:")
run(AroonOscBreakout, "widetrail + r1.3% + DLB7 DLR-0.7 MLB15", **base_ar, RISK_PCT=0.013,
    TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5,
    DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7, MOD_LOSER_BAR=15)
run(AroonOscBreakout, "widetrail + r1.5% + DLB7 DLR-0.7 MLB15", **base_ar, RISK_PCT=0.015,
    TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5,
    DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7, MOD_LOSER_BAR=15)
run(AroonOscBreakout, "widetrail + r1.8% + DLB7 DLR-0.7 MLB15", **base_ar, RISK_PCT=0.018,
    TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5,
    DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7, MOD_LOSER_BAR=15)

print("\nWider trail + BE0.8:")
for r in [0.013, 0.015, 0.018]:
    run(AroonOscBreakout, f"widetrail + r{r*100:.1f}% + BE0.8", **base_ar, RISK_PCT=r,
        TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5, BE_THRESHOLD_R=0.8)

print("\nWider trail + earlier partials:")
for r in [0.013, 0.015, 0.018]:
    run(AroonOscBreakout, f"widetrail + r{r*100:.1f}% + early1/2/3R", **base_ar, RISK_PCT=r,
        TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5,
        STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)

print("\nWider trail + stop sweep:")
for stop in [2.0, 2.5, 3.0]:
    run(AroonOscBreakout, f"widetrail + r1.5% + s{stop}x", **base_ar, RISK_PCT=0.015,
        TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5, ATR_STOP_MULT=stop)

print("\nBest Aroon compound configs:")
run(AroonOscBreakout, "widetrail + r1.5% + DLB7 + BE0.8", **base_ar, RISK_PCT=0.015,
    TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5,
    DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7, MOD_LOSER_BAR=15, BE_THRESHOLD_R=0.8)
run(AroonOscBreakout, "widetrail + r1.8% + DLB7 + BE0.8", **base_ar, RISK_PCT=0.018,
    TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5,
    DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7, MOD_LOSER_BAR=15, BE_THRESHOLD_R=0.8)
run(AroonOscBreakout, "widetrail + r2.0% + DLB7 + BE0.8", **base_ar, RISK_PCT=0.020,
    TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5,
    DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7, MOD_LOSER_BAR=15, BE_THRESHOLD_R=0.8)

print("\nEven wider trail test:")
run(AroonOscBreakout, "trail 3.0/3.5/4.0 + r1.5%", **base_ar, RISK_PCT=0.015,
    TRAIL_HIGH_MULT=3.0, TRAIL_MID_MULT=3.5, TRAIL_LOW_MULT=4.0)
run(AroonOscBreakout, "trail 3.0/3.5/4.0 + r2.0%", **base_ar, RISK_PCT=0.020,
    TRAIL_HIGH_MULT=3.0, TRAIL_MID_MULT=3.5, TRAIL_LOW_MULT=4.0)

print("\n\n=== FINAL BEST CONFIGS SUMMARY (all assets) ===\n")

print("--- S2 COPPOCK best strict-DD (r1.7%, DD<8%) ---")
cop_params = dict(ROC1_PERIOD=12, ROC2_PERIOD=8, WMA_PERIOD=6, RISK_PCT=0.017)
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(CoppockCurveBull, f"{asset} r1.7%", asset_file=asset, **cop_params)

print("\n--- S2 COPPOCK best CFT-DD (r2.0%, DD<10%) ---")
cop_params2 = dict(ROC1_PERIOD=12, ROC2_PERIOD=8, WMA_PERIOD=6, RISK_PCT=0.020)
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(CoppockCurveBull, f"{asset} r2.0%", asset_file=asset, **cop_params2)

print("\n--- S1 FISHER best strict-DD (r1.5% + DLB7) ---")
fish_params = dict(FISHER_PERIOD=20, ATR_STOP_MULT=3.2, RISK_PCT=0.015, DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7)
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(FisherTransformCross, f"{asset} r1.5%+DLB7", asset_file=asset, **fish_params)

print("\nDONE")
