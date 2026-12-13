"""WF validation for CB49 v14 = regime-exit-driven + pyramid-3."""
import pandas as pd
import os
import importlib.util
from backtesting import Backtest

strategy_file = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'CB49_RecoveryZoneAmplified.py')
spec = importlib.util.spec_from_file_location("cb49", strategy_file)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
RecoveryAmplified = mod.RecoveryAmplified
build_macro_df = mod.build_macro_df
build_asset_df = mod.build_asset_df

# v14 config
RecoveryAmplified.RISK_PCT = 0.025
RecoveryAmplified.MAX_HOLD = 500
RecoveryAmplified.COOLDOWN_BARS = 0
RecoveryAmplified.CONTINUOUS_ENTRY = True
RecoveryAmplified.MAX_UNITS = 3
RecoveryAmplified.MC_LOW = -0.05
RecoveryAmplified.MC_HIGH = 0.10
RecoveryAmplified.VOL_MIN = 1.20
RecoveryAmplified.FNG_LOW = 40
RecoveryAmplified.FNG_HIGH = 70
RecoveryAmplified.STOP_MULT = 2.5
RecoveryAmplified.TRAIL_MULT = 3.5

WARMUP_BARS = 1500
macro = build_macro_df()

for asset in ['BTC', 'ETH', 'SOL']:
    df = build_asset_df(asset, macro)
    total = len(df)
    split_idx = int(total * 0.80)
    print(f"\n{'='*60}\n  WF: CB49 v14 ({asset})\n{'='*60}")
    print(f"  Total: {total}, split at {split_idx} ({df.index[split_idx].strftime('%Y-%m-%d')})")

    tr_df = df.iloc[:split_idx].copy()
    bt = Backtest(tr_df, RecoveryAmplified, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    tr = bt.run()
    tr_s = tr['Sharpe Ratio'] if pd.notna(tr['Sharpe Ratio']) else 0

    te_start = max(0, split_idx - WARMUP_BARS)
    te_df = df.iloc[te_start:].copy()
    bt2 = Backtest(te_df, RecoveryAmplified, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    te = bt2.run()
    te_s = te['Sharpe Ratio'] if pd.notna(te['Sharpe Ratio']) else 0

    ratio = (te_s / tr_s) * 100 if tr_s > 0 else 0
    print(f"  TRAIN: S={tr_s:.3f}, Ret={tr['Return [%]']:+.1f}%, DD={tr['Max. Drawdown [%]']:.1f}%, T={tr['# Trades']}, WR={tr['Win Rate [%]']:.1f}%")
    print(f"  TEST:  S={te_s:.3f}, Ret={te['Return [%]']:+.1f}%, DD={te['Max. Drawdown [%]']:.1f}%, T={te['# Trades']}, WR={te['Win Rate [%]']:.1f}%")
    print(f"  WF RATIO: {ratio:.1f}%")
