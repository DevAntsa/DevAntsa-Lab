"""BB32 sweep 2: combo optimization for best configs found in sweep 1."""
import pandas as pd, numpy as np, os, sys
sys.path.insert(0, r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies')
from BB32_S1_FisherTransformCross import FisherTransformCross
from BB32_S2_CoppockCurveBull import CoppockCurveBull
from BB32_S3_AroonOscBreakout import AroonOscBreakout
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
    print(f"  {label:50s} | S={sharpe:5.2f} Ret={ret:+7.1f}% DD={dd:6.2f}% T={trades:3d} WR={wr:4.1f}% Comp={comp:5.1f}")
    return comp

print("=== S1 FISHER COMBO SWEEP (SOL) ===\n")

print("Period 20 + stop combos:")
run(FisherTransformCross, "p20 + stop 2.5x + risk 1.3%", FISHER_PERIOD=20, ATR_STOP_MULT=2.5, RISK_PCT=0.013)
run(FisherTransformCross, "p20 + stop 3.0x + risk 1.3%", FISHER_PERIOD=20, ATR_STOP_MULT=3.0, RISK_PCT=0.013)
run(FisherTransformCross, "p20 + stop 3.0x + risk 1.5%", FISHER_PERIOD=20, ATR_STOP_MULT=3.0, RISK_PCT=0.015)
run(FisherTransformCross, "p20 + stop 3.2x + risk 1.3%", FISHER_PERIOD=20, ATR_STOP_MULT=3.2, RISK_PCT=0.013)
run(FisherTransformCross, "p20 + stop 3.2x + risk 1.5%", FISHER_PERIOD=20, ATR_STOP_MULT=3.2, RISK_PCT=0.015)
run(FisherTransformCross, "p20 + stop 3.2x + risk 2.0%", FISHER_PERIOD=20, ATR_STOP_MULT=3.2, RISK_PCT=0.020)

print("\nPeriod 14 + stop combos:")
run(FisherTransformCross, "p14 + stop 3.0x + risk 1.3%", FISHER_PERIOD=14, ATR_STOP_MULT=3.0, RISK_PCT=0.013)
run(FisherTransformCross, "p14 + stop 3.0x + risk 1.5%", FISHER_PERIOD=14, ATR_STOP_MULT=3.0, RISK_PCT=0.015)
run(FisherTransformCross, "p14 + stop 3.2x + risk 1.5%", FISHER_PERIOD=14, ATR_STOP_MULT=3.2, RISK_PCT=0.015)
run(FisherTransformCross, "p14 + stop 3.2x + risk 2.0%", FISHER_PERIOD=14, ATR_STOP_MULT=3.2, RISK_PCT=0.020)

print("\nBest combo + exit tuning:")
run(FisherTransformCross, "p20+s3.2+r1.5 + tighter trail", FISHER_PERIOD=20, ATR_STOP_MULT=3.2, RISK_PCT=0.015,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5)
run(FisherTransformCross, "p20+s3.2+r1.5 + earlier partials", FISHER_PERIOD=20, ATR_STOP_MULT=3.2, RISK_PCT=0.015,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)
run(FisherTransformCross, "p20+s3.2+r1.5 + tight+early", FISHER_PERIOD=20, ATR_STOP_MULT=3.2, RISK_PCT=0.015,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)
run(FisherTransformCross, "p20+s3.2+r1.5 + tight+early+BE1.5+hold100", FISHER_PERIOD=20, ATR_STOP_MULT=3.2, RISK_PCT=0.015,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0, BE_THRESHOLD_R=1.5, MAX_HOLD=100)
run(FisherTransformCross, "p20+s3.2+r2.0 + tight+early+BE1.5+hold100", FISHER_PERIOD=20, ATR_STOP_MULT=3.2, RISK_PCT=0.020,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0, BE_THRESHOLD_R=1.5, MAX_HOLD=100)

print("\n=== S2 COPPOCK ROC(14,10)+WMA(7) OPTIMIZATION (SOL) ===\n")
base_cop = dict(ROC1_PERIOD=14, ROC2_PERIOD=10, WMA_PERIOD=7)

print("Risk + stop combos:")
run(CoppockCurveBull, "roc14/10 wma7 + risk 1.3% stop 2.5x", **base_cop, RISK_PCT=0.013)
run(CoppockCurveBull, "roc14/10 wma7 + risk 1.5% stop 3.0x", **base_cop, RISK_PCT=0.015, ATR_STOP_MULT=3.0)
run(CoppockCurveBull, "roc14/10 wma7 + risk 1.5% stop 3.2x", **base_cop, RISK_PCT=0.015, ATR_STOP_MULT=3.2)
run(CoppockCurveBull, "roc14/10 wma7 + risk 2.0% stop 3.2x", **base_cop, RISK_PCT=0.020, ATR_STOP_MULT=3.2)

print("\nShorter ROC combos:")
run(CoppockCurveBull, "roc10/7 wma5", ROC1_PERIOD=10, ROC2_PERIOD=7, WMA_PERIOD=5)
run(CoppockCurveBull, "roc12/8 wma6", ROC1_PERIOD=12, ROC2_PERIOD=8, WMA_PERIOD=6)

print("\n=== S3 AROON PERIOD 20 OPTIMIZATION (SOL) ===\n")
base_ar = dict(AROON_PERIOD=20, AROON_THRESHOLD=50)

print("Risk + stop combos:")
run(AroonOscBreakout, "p20 t50 + risk 1.3% stop 2.5x", **base_ar, RISK_PCT=0.013)
run(AroonOscBreakout, "p20 t50 + risk 1.3% stop 3.0x", **base_ar, RISK_PCT=0.013, ATR_STOP_MULT=3.0)
run(AroonOscBreakout, "p20 t50 + risk 1.3% stop 3.2x", **base_ar, RISK_PCT=0.013, ATR_STOP_MULT=3.2)
run(AroonOscBreakout, "p20 t50 + risk 1.5% stop 3.0x", **base_ar, RISK_PCT=0.015, ATR_STOP_MULT=3.0)
run(AroonOscBreakout, "p20 t50 + risk 1.5% stop 3.2x", **base_ar, RISK_PCT=0.015, ATR_STOP_MULT=3.2)

print("\nPeriod 40 configs:")
run(AroonOscBreakout, "p40 t50 + risk 1.3% stop 3.0x", AROON_PERIOD=40, AROON_THRESHOLD=50, RISK_PCT=0.013, ATR_STOP_MULT=3.0)
run(AroonOscBreakout, "p40 t50 + risk 1.3% stop 3.2x", AROON_PERIOD=40, AROON_THRESHOLD=50, RISK_PCT=0.013, ATR_STOP_MULT=3.2)
run(AroonOscBreakout, "p40 t50 + risk 1.5% stop 3.2x", AROON_PERIOD=40, AROON_THRESHOLD=50, RISK_PCT=0.015, ATR_STOP_MULT=3.2)

print("\nThreshold sweep at p20:")
run(AroonOscBreakout, "p20 t40 + risk 1.3% stop 3.0x", AROON_PERIOD=20, AROON_THRESHOLD=40, RISK_PCT=0.013, ATR_STOP_MULT=3.0)
run(AroonOscBreakout, "p20 t60 + risk 1.3% stop 3.0x", AROON_PERIOD=20, AROON_THRESHOLD=60, RISK_PCT=0.013, ATR_STOP_MULT=3.0)
run(AroonOscBreakout, "p20 t70 + risk 1.3% stop 3.0x", AROON_PERIOD=20, AROON_THRESHOLD=70, RISK_PCT=0.013, ATR_STOP_MULT=3.0)

print("\nDONE")
