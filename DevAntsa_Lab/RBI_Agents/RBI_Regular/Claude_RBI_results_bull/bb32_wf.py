"""Walk-forward validation for BB32 best configs on all 3 assets."""
import pandas as pd, numpy as np, os, importlib.util
from backtesting import Backtest

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
STRAT_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies'

def load_strat(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, name)

CoppockCurveBull = load_strat('CoppockCurveBull', f'{STRAT_DIR}\\BB32_S2_CoppockCurveBull_QUAL_216.9pct.py')
AroonOscBreakout = load_strat('AroonOscBreakout', f'{STRAT_DIR}\\BB32_S3_AroonOscBreakout_QUAL_137.4pct.py')
FisherTransformCross = load_strat('FisherTransformCross', f'{STRAT_DIR}\\BB32_S1_FisherTransformCross_QUAL_159.1pct.py')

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

        bt_train = Backtest(train, strat_cls, cash=1_000_000, commission=0.001, exclusive_orders=False)
        s_train = bt_train.run(**params)

        bt_test = Backtest(test, strat_cls, cash=1_000_000, commission=0.001, exclusive_orders=False)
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

# 1. S2 Coppock at r2.0% (comp 73.9, DD=-9.13%)
run_wf(CoppockCurveBull, "S2 Coppock r2.0% (comp=73.9)",
       dict(ROC1_PERIOD=12, ROC2_PERIOD=8, WMA_PERIOD=6, RISK_PCT=0.020))

# 2. S2 Coppock at r1.7% (comp 70.3, DD=-7.82%)
run_wf(CoppockCurveBull, "S2 Coppock r1.7% strict-DD (comp=70.3)",
       dict(ROC1_PERIOD=12, ROC2_PERIOD=8, WMA_PERIOD=6, RISK_PCT=0.017))

# 3. S3 Aroon widetrail + DLB7 + BE0.8 at r1.8% (comp=68.0)
run_wf(AroonOscBreakout, "S3 Aroon widetrail+DLB7+BE0.8 r1.8% (comp=68.0)",
       dict(AROON_PERIOD=20, AROON_THRESHOLD=50, RISK_PCT=0.018,
            TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5,
            DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7, MOD_LOSER_BAR=15, BE_THRESHOLD_R=0.8))

# 4. S3 Aroon widetrail + DLB7 + BE0.8 at r1.5% strict-DD (comp=63.3)
run_wf(AroonOscBreakout, "S3 Aroon widetrail+DLB7+BE0.8 r1.5% strict-DD (comp=63.3)",
       dict(AROON_PERIOD=20, AROON_THRESHOLD=50, RISK_PCT=0.015,
            TRAIL_HIGH_MULT=2.5, TRAIL_MID_MULT=3.0, TRAIL_LOW_MULT=3.5,
            DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7, MOD_LOSER_BAR=15, BE_THRESHOLD_R=0.8))

# 5. S1 Fisher r1.5% + DLB7 (comp=59.3)
run_wf(FisherTransformCross, "S1 Fisher r1.5%+DLB7 strict-DD (comp=59.3)",
       dict(FISHER_PERIOD=20, ATR_STOP_MULT=3.2, RISK_PCT=0.015,
            DEEP_LOSER_BAR=7, DEEP_LOSER_R=-0.7))

# 6. S1 Fisher r2.0% baseline (comp=64.8)
run_wf(FisherTransformCross, "S1 Fisher r2.0% baseline (comp=64.8)",
       dict(FISHER_PERIOD=20, ATR_STOP_MULT=3.2, RISK_PCT=0.020))

print(f"\n{'='*70}")
print("DONE")
