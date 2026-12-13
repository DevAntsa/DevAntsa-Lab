"""BB32 sweep 3: Deep optimization of Coppock ROC(12,8)+WMA(6) -- comp=73.9 baseline."""
import pandas as pd, numpy as np, os, sys
sys.path.insert(0, r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies')
from BB32_S2_CoppockCurveBull import CoppockCurveBull
from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

def run(label, asset_file='SOL-USD-4h.csv', **kwargs):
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
    print(f"  {label:55s} | S={sharpe:5.2f} Ret={ret:+7.1f}% DD={dd:6.2f}% T={trades:3d} WR={wr:4.1f}% Comp={comp:5.1f}")
    return comp

base = dict(ROC1_PERIOD=12, ROC2_PERIOD=8, WMA_PERIOD=6)

print("=== COPPOCK ROC(12,8)+WMA(6) DEEP OPTIMIZATION (SOL) ===\n")

print("BASELINE:")
run("roc12/8 wma6 (default risk 2.0% stop 2.5x)", **base)

print("\nSTOP + RISK GRID:")
for stop in [2.5, 3.0, 3.2, 3.5]:
    for risk in [0.013, 0.015, 0.018, 0.020]:
        run(f"stop {stop}x + risk {risk*100:.1f}%", **base, ATR_STOP_MULT=stop, RISK_PCT=risk)

print("\nPERIOD FINE-TUNING around 12/8/6:")
run("roc11/7 wma6", ROC1_PERIOD=11, ROC2_PERIOD=7, WMA_PERIOD=6)
run("roc12/8 wma5", ROC1_PERIOD=12, ROC2_PERIOD=8, WMA_PERIOD=5)
run("roc12/8 wma7", ROC1_PERIOD=12, ROC2_PERIOD=8, WMA_PERIOD=7)
run("roc13/9 wma6", ROC1_PERIOD=13, ROC2_PERIOD=9, WMA_PERIOD=6)
run("roc13/9 wma7", ROC1_PERIOD=13, ROC2_PERIOD=9, WMA_PERIOD=7)
run("roc14/10 wma6", ROC1_PERIOD=14, ROC2_PERIOD=10, WMA_PERIOD=6)

print("\nBEST STOP/RISK + EXIT TUNING:")
# Will determine best stop/risk from above, but preemptively try 3.2x configs
for stop, risk in [(3.2, 0.020), (3.0, 0.020), (3.2, 0.018)]:
    base_params = dict(**base, ATR_STOP_MULT=stop, RISK_PCT=risk)
    run(f"s{stop}+r{risk*100:.1f}% tighter trail 1.5/2.0/2.5", **base_params,
        TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5)
    run(f"s{stop}+r{risk*100:.1f}% earlier partials 1.0/2.0/3.0R", **base_params,
        STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)
    run(f"s{stop}+r{risk*100:.1f}% tight+early", **base_params,
        TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
        STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)
    run(f"s{stop}+r{risk*100:.1f}% tight+early+BE1.5+hold100", **base_params,
        TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
        STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0, BE_THRESHOLD_R=1.5, MAX_HOLD=100)

print("\nTRAIL R THRESHOLD SWEEP (best risk/stop combo, standard trail):")
for (tr, mr) in [(3.0, 1.5), (4.0, 2.0), (5.0, 2.5)]:
    run(f"s3.2+r2.0% trail R {tr}/{mr}", **base, ATR_STOP_MULT=3.2, RISK_PCT=0.020,
        TRAIL_HIGH_R=tr, TRAIL_MID_R=mr)

print("\nMULTI-ASSET TEST (best config):")
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(f"{asset} roc12/8 wma6 baseline", asset_file=asset, **base)

print("\nDONE")
