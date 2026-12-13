"""WF validation for CB47_S3 MultiMacroComposite on BTC (highest Sharpe asset)."""
import pandas as pd
import os
import importlib.util
from backtesting import Backtest

strategy_file = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'CB47_RecoveryZoneBreakout.py')
spec = importlib.util.spec_from_file_location("cb47", strategy_file)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
MultiMacroComposite = mod.MultiMacroComposite
build_macro_df = mod.build_macro_df
build_asset_df = mod.build_asset_df

WARMUP_BARS = 1500  # cover 200 daily SMA bars on 4h

macro = build_macro_df()
for asset in ['BTC', 'ETH', 'SOL']:
    df = build_asset_df(asset, macro).dropna(subset=['MC_DIST', 'BTC_DIST_SMA200', 'BTC_VOL_RATIO', 'FNG'])
    total = len(df)
    split_idx = int(total * 0.80)
    print(f"\n{'='*60}\n  WF: CB47_S3 MultiMacroComposite -- {asset}\n{'='*60}")
    print(f"  Total: {total}, split at {split_idx} ({df.index[split_idx].strftime('%Y-%m-%d')})")

    train_df = df.iloc[:split_idx].copy()
    bt = Backtest(train_df, MultiMacroComposite, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    train_stats = bt.run()
    tr_s = train_stats['Sharpe Ratio'] if pd.notna(train_stats['Sharpe Ratio']) else 0

    test_start = max(0, split_idx - WARMUP_BARS)
    test_df = df.iloc[test_start:].copy()
    bt2 = Backtest(test_df, MultiMacroComposite, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    test_stats = bt2.run()
    te_s = test_stats['Sharpe Ratio'] if pd.notna(test_stats['Sharpe Ratio']) else 0

    ratio = (te_s / tr_s) * 100 if tr_s > 0 else 0

    print(f"  TRAIN: S={tr_s:.3f}, Ret={train_stats['Return [%]']:+.1f}%, DD={train_stats['Max. Drawdown [%]']:.1f}%, T={train_stats['# Trades']}, WR={train_stats['Win Rate [%]']:.1f}%")
    print(f"  TEST:  S={te_s:.3f}, Ret={test_stats['Return [%]']:+.1f}%, DD={test_stats['Max. Drawdown [%]']:.1f}%, T={test_stats['# Trades']}, WR={test_stats['Win Rate [%]']:.1f}%")
    print(f"  WF RATIO: {ratio:.1f}%")
