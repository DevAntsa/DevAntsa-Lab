"""BB32 S1 Fisher Transform sweep: risk, stop width, Fisher period."""
import pandas as pd, numpy as np, os, sys
sys.path.insert(0, r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies')
from BB32_S1_FisherTransformCross import FisherTransformCross
from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

def run_config(label, asset_file='SOL-USD-4h.csv', **kwargs):
    df = pd.read_csv(os.path.join(DATA_DIR, asset_file))
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')
    bt = Backtest(df, FisherTransformCross, cash=1_000_000, commission=0.001, exclusive_orders=False)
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
    print(f"  {label:45s} | S={sharpe:5.2f} Ret={ret:+7.1f}% DD={dd:6.2f}% T={trades:3d} WR={wr:4.1f}% Comp={comp:5.1f}")
    return comp

print("=== S1 FISHER TRANSFORM SWEEP (SOL) ===\n")

print("RISK SWEEP (keep stop 2.5x, period 10):")
run_config("risk 1.0%", RISK_PCT=0.010)
run_config("risk 1.3%", RISK_PCT=0.013)
run_config("risk 1.5%", RISK_PCT=0.015)
run_config("risk 2.0% (baseline)", RISK_PCT=0.020)

print("\nSTOP SWEEP (risk 1.3%, period 10):")
run_config("stop 2.0x", RISK_PCT=0.013, ATR_STOP_MULT=2.0)
run_config("stop 2.5x", RISK_PCT=0.013, ATR_STOP_MULT=2.5)
run_config("stop 3.0x", RISK_PCT=0.013, ATR_STOP_MULT=3.0)
run_config("stop 3.2x", RISK_PCT=0.013, ATR_STOP_MULT=3.2)
run_config("stop 3.5x", RISK_PCT=0.013, ATR_STOP_MULT=3.5)

print("\nFISHER PERIOD SWEEP (risk 1.3%, stop 2.5x):")
run_config("period 6", RISK_PCT=0.013, FISHER_PERIOD=6)
run_config("period 8", RISK_PCT=0.013, FISHER_PERIOD=8)
run_config("period 10 (baseline)", RISK_PCT=0.013, FISHER_PERIOD=10)
run_config("period 12", RISK_PCT=0.013, FISHER_PERIOD=12)
run_config("period 14", RISK_PCT=0.013, FISHER_PERIOD=14)
run_config("period 20", RISK_PCT=0.013, FISHER_PERIOD=20)

print("\nTRAIL SWEEP (risk 1.3%, stop 2.5x, period 10):")
run_config("tighter trail 1.5/2.0/2.5", RISK_PCT=0.013, TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5)
run_config("standard trail 2.0/2.5/3.0 (baseline)", RISK_PCT=0.013)
run_config("wider trail 2.5/3.0/3.5", RISK_PCT=0.013, TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5)

print("\nPARTIAL SWEEP (risk 1.3%):")
run_config("earlier partials 1.0/2.0/3.0R", RISK_PCT=0.013, STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)
run_config("standard partials 1.5/2.5/3.5R", RISK_PCT=0.013)

print("\nBE + MAX_HOLD (risk 1.3%):")
run_config("BE 0.8R", RISK_PCT=0.013, BE_THRESHOLD_R=0.8)
run_config("BE 1.5R", RISK_PCT=0.013, BE_THRESHOLD_R=1.5)
run_config("max hold 100", RISK_PCT=0.013, MAX_HOLD=100)
run_config("max hold 150", RISK_PCT=0.013, MAX_HOLD=150)

print("\n=== COPPOCK SHORT PERIOD TEST (SOL) ===\n")
sys.path.insert(0, r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies')
from BB32_S2_CoppockCurveBull import CoppockCurveBull

def run_coppock(label, asset_file='SOL-USD-4h.csv', **kwargs):
    df = pd.read_csv(os.path.join(DATA_DIR, asset_file))
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')
    bt = Backtest(df, CoppockCurveBull, cash=1_000_000, commission=0.001, exclusive_orders=False)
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
    print(f"  {label:45s} | S={sharpe:5.2f} Ret={ret:+7.1f}% DD={dd:6.2f}% T={trades:3d} WR={wr:4.1f}% Comp={comp:5.1f}")

print("COPPOCK PERIOD SWEEP:")
run_coppock("ROC 14/10, WMA 7", ROC1_PERIOD=14, ROC2_PERIOD=10, WMA_PERIOD=7)
run_coppock("ROC 21/14, WMA 10", ROC1_PERIOD=21, ROC2_PERIOD=14, WMA_PERIOD=10)
run_coppock("ROC 28/21, WMA 14 (current)", ROC1_PERIOD=28, ROC2_PERIOD=21, WMA_PERIOD=14)
run_coppock("ROC 42/28, WMA 21", ROC1_PERIOD=42, ROC2_PERIOD=28, WMA_PERIOD=21)

print("\n=== AROON THRESHOLD + PERIOD SWEEP (SOL) ===\n")
from BB32_S3_AroonOscBreakout import AroonOscBreakout

def run_aroon(label, asset_file='SOL-USD-4h.csv', **kwargs):
    df = pd.read_csv(os.path.join(DATA_DIR, asset_file))
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')
    bt = Backtest(df, AroonOscBreakout, cash=1_000_000, commission=0.001, exclusive_orders=False)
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
    print(f"  {label:45s} | S={sharpe:5.2f} Ret={ret:+7.1f}% DD={dd:6.2f}% T={trades:3d} WR={wr:4.1f}% Comp={comp:5.1f}")

print("AROON PERIOD SWEEP (threshold 50):")
run_aroon("period 15", AROON_PERIOD=15)
run_aroon("period 20", AROON_PERIOD=20)
run_aroon("period 25", AROON_PERIOD=25)
run_aroon("period 30 (baseline)", AROON_PERIOD=30)
run_aroon("period 40", AROON_PERIOD=40)

print("\nAROON THRESHOLD SWEEP (period 25):")
run_aroon("threshold 30", AROON_PERIOD=25, AROON_THRESHOLD=30)
run_aroon("threshold 40", AROON_PERIOD=25, AROON_THRESHOLD=40)
run_aroon("threshold 50", AROON_PERIOD=25, AROON_THRESHOLD=50)
run_aroon("threshold 60", AROON_PERIOD=25, AROON_THRESHOLD=60)
run_aroon("threshold 70", AROON_PERIOD=25, AROON_THRESHOLD=70)
run_aroon("threshold 80", AROON_PERIOD=25, AROON_THRESHOLD=80)

print("\nDONE")
