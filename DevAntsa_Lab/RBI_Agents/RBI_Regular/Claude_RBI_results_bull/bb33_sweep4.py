"""BB33 Sweep 4: Final compound optimization -- lb18 + th=-0.01 + partials + risk/stop grid."""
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
    print(f"  {label:60s} | S={sharpe:5.2f} Ret={ret:+7.1f}% DD={dd:6.2f}% T={trades:3d} WR={wr:4.1f}% Comp={comp:5.1f}{dd_flag}")
    return comp, dd

th_base = dict(TSMOM_LOOKBACK=18, TSMOM_THRESHOLD=-0.01)

print("=== COMPOUND OPTIMIZATION: lb18 + th=-0.01 (SOL) ===\n")

print("1. Risk+stop grid at th=-0.01:")
for r in [1.5, 1.6, 1.7, 1.8, 2.0]:
    for s in [2.0, 2.2, 2.5, 3.0]:
        run(VW, f"th-0.01 r{r:.1f}% s{s:.1f}x", **th_base, RISK_PCT=r/100, ATR_STOP_MULT=s)

print("\n2. Earlier partials at th=-0.01 (best risk/stop combos):")
part = dict(STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)
for r, s in [(1.7, 2.5), (1.8, 2.5), (2.0, 2.5), (2.0, 3.0), (1.7, 3.0), (1.8, 3.0)]:
    run(VW, f"th-0.01 r{r:.1f}% s{s:.1f}x + partials", **th_base, RISK_PCT=r/100, ATR_STOP_MULT=s, **part)

print("\n3. Trail tuning at th=-0.01 + partials:")
for r, s in [(1.8, 2.5), (2.0, 3.0)]:
    run(VW, f"th-0.01 r{r:.1f}% s{s:.1f}x + part + tight trail", **th_base, RISK_PCT=r/100, ATR_STOP_MULT=s,
        STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0,
        TRAIL_HIGH_MULT=1.5, TRAIL_MID_MULT=2.0, TRAIL_LOW_MULT=2.5, TRAIL_HIGH_R=3.0, TRAIL_MID_R=1.5)
    run(VW, f"th-0.01 r{r:.1f}% s{s:.1f}x + part + wide trail", **th_base, RISK_PCT=r/100, ATR_STOP_MULT=s,
        STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0,
        TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5)

print("\n4. BE sweep at best compound configs:")
for be in [0.8, 1.0, 1.5, 2.0]:
    run(VW, f"th-0.01 r1.8% s2.5 + part + BE{be}R", **th_base, RISK_PCT=0.018, ATR_STOP_MULT=2.5,
        STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0, BE_THRESHOLD_R=be)

print("\n5. Max hold sweep at best:")
for mh in [80, 100, 120, 150]:
    run(VW, f"th-0.01 r1.8% s2.5 + part + hold{mh}", **th_base, RISK_PCT=0.018, ATR_STOP_MULT=2.5,
        STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0, MAX_HOLD=mh)

print("\n6. BEST COMPOUND CONFIGS MULTI-ASSET:")
print("\n--- Config D: th=-0.01 + r1.8% s2.5 + partials 1/2/3R ---")
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(VW, f"{asset}", asset_file=asset, **th_base, RISK_PCT=0.018, ATR_STOP_MULT=2.5,
        STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)

print("\n--- Config E: th=-0.01 + r2.0% s3.0 + partials ---")
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(VW, f"{asset}", asset_file=asset, **th_base, RISK_PCT=0.020, ATR_STOP_MULT=3.0,
        STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0)

print("\n--- Config F: th=-0.01 + r2.0% s3.0 standard exits ---")
for asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
    run(VW, f"{asset}", asset_file=asset, **th_base, RISK_PCT=0.020, ATR_STOP_MULT=3.0)

print("\nDONE")
