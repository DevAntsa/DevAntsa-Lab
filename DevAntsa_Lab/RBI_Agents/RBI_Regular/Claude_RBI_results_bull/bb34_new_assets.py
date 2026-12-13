"""BB34 Test 1: Run ElasticMultiSignal + BTCDonchianModern on AVAX/LINK/DOT/DOGE."""
import pandas as pd, numpy as np, os, importlib.util
from backtesting import Backtest

STRAT_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies'
DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

def load_strat(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, name)

EMS = load_strat('ElasticMultiSignalPortfolio',
                 f'{STRAT_DIR}\\BB21_S3_ElasticMultiSignalPortfolio_RECORD_201.0pct.py')
DM = load_strat('BTCDonchianModern',
                f'{STRAT_DIR}\\BB23_S2_BTCDonchianModern_QUAL_58.0pct.py')

new_assets = ['AVAX-USD-4h.csv', 'LINK-USD-4h.csv', 'DOT-USD-4h.csv', 'DOGE-USD-4h.csv']
ref_assets = ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']

def run(strat_cls, label, asset_file, **kwargs):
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
    asset = asset_file.replace('.csv', '')
    print(f"  {label:30s} {asset:15s} | S={sharpe:5.2f} Ret={ret:+7.1f}% DD={dd:7.2f}% T={trades:3d} WR={wr:4.1f}% Comp={comp:5.1f}")
    return sharpe, ret, dd, trades, wr, comp

print("=" * 100)
print("ELASTIC MULTI-SIGNAL PORTFOLIO (BB21_S3) -- NEW ASSETS")
print("=" * 100)
print("\nReference assets (known results):")
for a in ref_assets:
    run(EMS, "ElasticMultiSignal", a)
print("\nNew assets:")
for a in new_assets:
    run(EMS, "ElasticMultiSignal", a)

print(f"\n{'='*100}")
print("BTC DONCHIAN MODERN (BB23_S2) -- NEW ASSETS")
print("=" * 100)
print("\nReference assets (known results):")
for a in ref_assets:
    run(DM, "DonchianModern", a)
print("\nNew assets:")
for a in new_assets:
    run(DM, "DonchianModern", a)

# Also test VW-TSMOM on new assets
try:
    VW = load_strat('VolumeWeightedTSMOM',
                    f'{STRAT_DIR}\\BB33_S1_VolumeWeightedTSMOM_QUAL_232.0pct.py')
    print(f"\n{'='*100}")
    print("VW-TSMOM (BB33_S1) -- NEW ASSETS (optimized: lb18 th=-0.01 r1.5% s2.0)")
    print("=" * 100)
    vw_params = dict(TSMOM_LOOKBACK=18, TSMOM_THRESHOLD=-0.01, RISK_PCT=0.015, ATR_STOP_MULT=2.0)
    print("\nReference assets:")
    for a in ref_assets:
        run(VW, "VW-TSMOM", a, **vw_params)
    print("\nNew assets:")
    for a in new_assets:
        run(VW, "VW-TSMOM", a, **vw_params)
except Exception as e:
    print(f"VW-TSMOM load failed: {e}")

print("\nDONE")
