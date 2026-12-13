"""BB33 Sweep 2: Deep S1 VW-TSMOM optimization at lookback=15."""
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

base = dict(TSMOM_LOOKBACK=15)

print("=== S1 VW-TSMOM: DEEP OPTIMIZATION (lb=15, SOL) ===\n")

print("1. Fine lookback sweep:")
for lb in [12, 13, 14, 15, 16, 17, 18]:
    run(VW, f"lb={lb} r2.0%", TSMOM_LOOKBACK=lb)

print("\n2. Risk+stop grid at lb=15:")
for r in [1.5, 1.7, 1.8, 2.0]:
    for s in [2.0, 2.2, 2.5]:
        run(VW, f"lb15 r{r:.1f}% s{s:.1f}x", TSMOM_LOOKBACK=15, RISK_PCT=r/100, ATR_STOP_MULT=s)

print("\n3. Threshold sweep at lb15 r2.0%:")
for th in [-0.03, -0.02, -0.01, 0.0, 0.01, 0.02, 0.03]:
    run(VW, f"lb15 r2.0% th={th:.2f}", TSMOM_LOOKBACK=15, TSMOM_THRESHOLD=th)

print("\n4. Trail optimization at lb15 r1.8% s2.0:")
base15 = dict(TSMOM_LOOKBACK=15, RISK_PCT=0.018, ATR_STOP_MULT=2.0)
run(VW, "lb15 r1.8% s2.0 standard trail", **base15)
run(VW, "lb15 r1.8% s2.0 tight trail 1.5/2.0/2.5", **base15,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5)
run(VW, "lb15 r1.8% s2.0 Ehlers trail 1.5/2.0/2.5 3R/1.5R", **base15,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    TRAIL_HIGH_R=3.0, TRAIL_MID_R=1.5)
run(VW, "lb15 r1.8% s2.0 + BE 1.5R", **base15, BE_THRESHOLD_R=1.5)
run(VW, "lb15 r1.8% s2.0 + BE 0.8R", **base15, BE_THRESHOLD_R=0.8)
run(VW, "lb15 r1.8% s2.0 + earlier partials 1.0/2.0/3.0R", **base15,
    STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)

print("\n5. Best combo at lb15 (compound):")
# Try Ehlers-style exit with lb15 (tighter trail + BE 1.5R + earlier partials)
run(VW, "lb15 r2.0% s2.0 + Ehlers exits", TSMOM_LOOKBACK=15, RISK_PCT=0.020, ATR_STOP_MULT=2.0,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    TRAIL_HIGH_R=3.0, TRAIL_MID_R=1.5,
    BE_THRESHOLD_R=1.5, STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)
run(VW, "lb15 r2.0% s2.2 + Ehlers exits", TSMOM_LOOKBACK=15, RISK_PCT=0.020, ATR_STOP_MULT=2.2,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    TRAIL_HIGH_R=3.0, TRAIL_MID_R=1.5,
    BE_THRESHOLD_R=1.5, STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)
run(VW, "lb15 r1.7% s2.0 + Ehlers exits", TSMOM_LOOKBACK=15, RISK_PCT=0.017, ATR_STOP_MULT=2.0,
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    TRAIL_HIGH_R=3.0, TRAIL_MID_R=1.5,
    BE_THRESHOLD_R=1.5, STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)

# Try CCI-style exit with lb15 (tighter stop + 0.8R BE)
run(VW, "lb15 r2.0% s2.2 + CCI exits (BE0.8)", TSMOM_LOOKBACK=15, RISK_PCT=0.020, ATR_STOP_MULT=2.2,
    BE_THRESHOLD_R=0.8)
run(VW, "lb15 r1.8% s2.2 + CCI exits (BE0.8)", TSMOM_LOOKBACK=15, RISK_PCT=0.018, ATR_STOP_MULT=2.2,
    BE_THRESHOLD_R=0.8)

print("\n6. Loser cut optimization at best base:")
run(VW, "lb15 r2.0% s2.0 + DLB7 DLR-0.7", TSMOM_LOOKBACK=15, RISK_PCT=0.020, ATR_STOP_MULT=2.0,
    DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7)
run(VW, "lb15 r2.0% s2.0 + DLB6 DLR-0.6 MLB15", TSMOM_LOOKBACK=15, RISK_PCT=0.020, ATR_STOP_MULT=2.0,
    DEEP_LOSER_BAR=6, DEEP_LOSER_R=-0.6, MOD_LOSER_BAR=15)

print("\n7. Max hold sweep:")
for mh in [80, 100, 120, 150, 200]:
    run(VW, f"lb15 r2.0% s2.0 maxhold={mh}", TSMOM_LOOKBACK=15, RISK_PCT=0.020, ATR_STOP_MULT=2.0, MAX_HOLD=mh)

print("\n8. Multi-asset at best SOL config:")
best = dict(TSMOM_LOOKBACK=15, RISK_PCT=0.020, ATR_STOP_MULT=2.0)
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(VW, f"{asset} lb15 r2.0% s2.0", asset_file=asset, **best)

print("\nDONE")
