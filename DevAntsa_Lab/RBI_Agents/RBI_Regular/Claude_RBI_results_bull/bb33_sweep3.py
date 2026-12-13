"""BB33 Sweep 3: Final optimization -- lb18 discovery + Ehlers exits compound."""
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

ehlers_exits = dict(
    TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5,
    TRAIL_HIGH_R=3.0, TRAIL_MID_R=1.5,
    BE_THRESHOLD_R=1.5, STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0
)

print("=== LB18 DEEP OPTIMIZATION (SOL) ===\n")
print("1. Risk+stop grid at lb18:")
for r in [1.5, 1.6, 1.7, 1.8, 2.0]:
    for s in [2.0, 2.2, 2.5, 3.0]:
        run(VW, f"lb18 r{r:.1f}% s{s:.1f}x", TSMOM_LOOKBACK=18, RISK_PCT=r/100, ATR_STOP_MULT=s)

print("\n2. lb18 + Ehlers exits:")
for r in [1.5, 1.7, 1.8, 2.0]:
    for s in [2.0, 2.2, 2.5]:
        run(VW, f"lb18 r{r:.1f}% s{s:.1f}x + Ehlers exits", TSMOM_LOOKBACK=18, RISK_PCT=r/100, ATR_STOP_MULT=s, **ehlers_exits)

print("\n3. lb18 + earlier partials only (no trail change):")
for r in [1.7, 1.8, 2.0]:
    run(VW, f"lb18 r{r:.1f}% s2.5 + partials 1.0/2.0/3.0", TSMOM_LOOKBACK=18, RISK_PCT=r/100,
        ATR_STOP_MULT=2.5, STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)

print("\n4. lb18 threshold sweep:")
for th in [-0.02, -0.01, 0.0, 0.01, 0.02]:
    run(VW, f"lb18 r2.0% th={th:.2f}", TSMOM_LOOKBACK=18, TSMOM_THRESHOLD=th)

print("\n5. Fine lb sweep around 18:")
for lb in [17, 18, 19, 20]:
    run(VW, f"lb={lb} r2.0% + Ehlers exits", TSMOM_LOOKBACK=lb, RISK_PCT=0.020, **ehlers_exits)
    run(VW, f"lb={lb} r1.7% s2.2 + Ehlers exits", TSMOM_LOOKBACK=lb, RISK_PCT=0.017, ATR_STOP_MULT=2.2, **ehlers_exits)

print("\n6. BEST CONFIGS MULTI-ASSET:")
print("\n--- Config A: lb18 r2.0% standard exits ---")
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(VW, f"{asset} lb18 r2.0%", asset_file=asset, TSMOM_LOOKBACK=18)

print("\n--- Config B: lb18 r1.7% s2.2 Ehlers exits ---")
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(VW, f"{asset} lb18 r1.7% s2.2 Ehlers", asset_file=asset,
        TSMOM_LOOKBACK=18, RISK_PCT=0.017, ATR_STOP_MULT=2.2, **ehlers_exits)

print("\n--- Config C: lb15 r1.7% s2.0 Ehlers exits ---")
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(VW, f"{asset} lb15 r1.7% s2.0 Ehlers", asset_file=asset,
        TSMOM_LOOKBACK=15, RISK_PCT=0.017, ATR_STOP_MULT=2.0, **ehlers_exits)

print("\nDONE")
