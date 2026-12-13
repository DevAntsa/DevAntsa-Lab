"""Walk-forward validation for BB33 best configs."""
import pandas as pd, numpy as np, os, importlib.util
from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
STRAT_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies'

def load_strat(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, name)

VW = load_strat('VolumeWeightedTSMOM', f'{STRAT_DIR}\\BB33_S1_VolumeWeightedTSMOM.py')

assets = ['SOL-USD-4h.csv', 'BTC-USD-4h.csv', 'ETH-USD-4h.csv']

def run_wf(strat_cls, label, extra_params=None):
    print(f"\n{'='*70}")
    print(f"WALK-FORWARD: {label}")
    print(f"{'='*70}")

    for fname in assets:
        fpath = os.path.join(DATA_DIR, fname)
        df = pd.read_csv(fpath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')
        asset = fname.replace('.csv', '')

        n = len(df)
        split = int(n * 0.7)
        train = df.iloc[:split].copy()
        test = df.iloc[split:].copy()

        params = dict(VERBOSE=False)
        if extra_params:
            params.update(extra_params)

        bt_train = Backtest(train, strat_cls, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        s_train = bt_train.run(**params)

        bt_test = Backtest(test, strat_cls, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        s_test = bt_test.run(**params)

        train_s = s_train['Sharpe Ratio'] if s_train['Sharpe Ratio'] == s_train['Sharpe Ratio'] else 0
        test_s = s_test['Sharpe Ratio'] if s_test['Sharpe Ratio'] == s_test['Sharpe Ratio'] else 0
        train_ret = s_train['Return [%]']
        test_ret = s_test['Return [%]']
        train_dd = s_train['Max. Drawdown [%]']
        test_dd = s_test['Max. Drawdown [%]']
        train_t = s_train['# Trades']
        test_t = s_test['# Trades']
        train_wr = s_train['Win Rate [%]'] if s_train['Win Rate [%]'] == s_train['Win Rate [%]'] else 0
        test_wr = s_test['Win Rate [%]'] if s_test['Win Rate [%]'] == s_test['Win Rate [%]'] else 0

        wf_ratio = (test_s / train_s * 100) if train_s > 0 else 0
        robust = "ROBUST" if wf_ratio >= 70 else ("MARGINAL" if wf_ratio >= 50 else "WEAK")

        print(f"\n  {asset}:")
        print(f"    Train ({len(train)} bars, {train.index[0].date()} to {train.index[-1].date()}):")
        print(f"      S={train_s:.2f}, Ret={train_ret:+.1f}%, DD={train_dd:.2f}%, T={train_t}, WR={train_wr:.1f}%")
        print(f"    Test  ({len(test)} bars, {test.index[0].date()} to {test.index[-1].date()}):")
        print(f"      S={test_s:.2f}, Ret={test_ret:+.1f}%, DD={test_dd:.2f}%, T={test_t}, WR={test_wr:.1f}%")
        print(f"    WF Ratio: {wf_ratio:.0f}% -- {robust}")

# 1. Best S1: th=-0.01, lb18, r1.5%, s2.0 (comp=78.5)
run_wf(VW, "S1 VW-TSMOM th=-0.01 lb18 r1.5% s2.0 (comp=78.5)",
       dict(TSMOM_LOOKBACK=18, TSMOM_THRESHOLD=-0.01, RISK_PCT=0.015, ATR_STOP_MULT=2.0))

# 2. Safe DD variant: th=-0.01, lb18, r1.5%, s2.2 (comp=78.3, DD=-7.69%)
run_wf(VW, "S1 VW-TSMOM th=-0.01 lb18 r1.5% s2.2 (comp=78.3)",
       dict(TSMOM_LOOKBACK=18, TSMOM_THRESHOLD=-0.01, RISK_PCT=0.015, ATR_STOP_MULT=2.2))

# 3. Compound: th=-0.01, lb18, r1.8%, s2.5, partials 1/2/3R, BE1.5R (comp=78.3)
run_wf(VW, "S1 VW-TSMOM compound r1.8% s2.5 part+BE1.5 (comp=78.3)",
       dict(TSMOM_LOOKBACK=18, TSMOM_THRESHOLD=-0.01, RISK_PCT=0.018, ATR_STOP_MULT=2.5,
            STAGE1_R=1.0, STAGE2_R=2.0, STAGE3_R=3.0, BE_THRESHOLD_R=1.5))

# 4. Higher return: th=-0.01, lb18, r1.6%, s2.5 (comp=76.5, DD=-7.64%)
run_wf(VW, "S1 VW-TSMOM th=-0.01 lb18 r1.6% s2.5 (comp=76.5)",
       dict(TSMOM_LOOKBACK=18, TSMOM_THRESHOLD=-0.01, RISK_PCT=0.016, ATR_STOP_MULT=2.5))

# 5. Conservative: th=-0.01, lb18, r1.5%, s3.0 (comp=70.0, DD=-6.54%)
run_wf(VW, "S1 VW-TSMOM th=-0.01 lb18 r1.5% s3.0 (comp=70.0, low DD)",
       dict(TSMOM_LOOKBACK=18, TSMOM_THRESHOLD=-0.01, RISK_PCT=0.015, ATR_STOP_MULT=3.0))

# 6. Standard threshold for comparison: lb18, r1.5%, s2.0, th=0.0
run_wf(VW, "S1 VW-TSMOM th=0.0 lb18 r1.5% s2.0 (comp=75.9 baseline)",
       dict(TSMOM_LOOKBACK=18, TSMOM_THRESHOLD=0.0, RISK_PCT=0.015, ATR_STOP_MULT=2.0))

print(f"\n{'='*70}")
print("DONE")
