"""BB32 sweep 4: Final risk push + S1 Fisher best config."""
import pandas as pd, numpy as np, os, sys
sys.path.insert(0, r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies')
from BB32_S2_CoppockCurveBull import CoppockCurveBull
from BB32_S1_FisherTransformCross import FisherTransformCross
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

base_cop = dict(ROC1_PERIOD=12, ROC2_PERIOD=8, WMA_PERIOD=6)

print("=== S2 COPPOCK FINAL RISK PUSH (SOL) ===\n")
run(CoppockCurveBull, "risk 1.8%", **base_cop, RISK_PCT=0.018)
run(CoppockCurveBull, "risk 2.0% (best)", **base_cop, RISK_PCT=0.020)
run(CoppockCurveBull, "risk 2.2%", **base_cop, RISK_PCT=0.022)
run(CoppockCurveBull, "risk 2.5%", **base_cop, RISK_PCT=0.025)

print("\n=== S2 COPPOCK NO SMA50 GATE TEST ===")
# Remove SMA50>SMA200 by setting SMA_FAST=1 (always true)
run(CoppockCurveBull, "no sma50 gate, risk 2.0%", **base_cop, RISK_PCT=0.020, SMA_FAST=1)

print("\n=== S1 FISHER BEST CONFIG MULTI-ASSET ===\n")
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(FisherTransformCross, f"{asset} p20+s3.2+r2.0", asset_file=asset,
        FISHER_PERIOD=20, ATR_STOP_MULT=3.2, RISK_PCT=0.020)

print("\n=== S3 AROON BEST CONFIG MULTI-ASSET ===\n")
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(AroonOscBreakout, f"{asset} p20+t50+r1.3+s2.5", asset_file=asset,
        AROON_PERIOD=20, AROON_THRESHOLD=50, RISK_PCT=0.013)

print("\nDONE")
