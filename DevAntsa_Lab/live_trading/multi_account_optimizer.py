"""
Multi-Account Strategy Split Optimizer
======================================
Finds the optimal split of 10 strategies across 2 accounts ($200K + $100K)
that maximizes total dollar P&L while keeping both accounts under DD limits.

Uses existing portfolio_trades_v12.csv — no full backtest needed.
Simulates equity curves for every possible split (1024 combos) in seconds.

Usage:
    cd C:\\Users\\user\\MoneyGlich\\DevAntsa-Lab
    C:/Users/user/miniconda3/envs/tflow/python.exe DevAntsa_Lab/live_trading/multi_account_optimizer.py
"""

from __future__ import annotations
import os
import sys
import itertools
import numpy as np
import pandas as pd
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

TRADES_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data", "portfolio_trades_v12.csv"
)

ALL_STRATEGIES = [
    "DonchianModern", "EhlersInstantTrend", "VolumeWeightedTSMOM",
    "FundingMomentumLong", "CrossAssetBTCSignal", "DailyCCI",
    "EMABounce", "ExitMicroTune", "BCDExitTune", "PanicSweepOpt",
]

ACCOUNT1_SIZE = 200_000
ACCOUNT2_SIZE = 100_000
DD_LIMIT = 0.12  # 12% max DD add-on on both


def load_trades():
    df = pd.read_csv(TRADES_FILE, parse_dates=["entry_time", "exit_time"])
    df = df.sort_values("exit_time").reset_index(drop=True)
    return df


def simulate_account(trades_df, strategies, account_size):
    """Simulate equity curve for a subset of strategies on a given account size."""
    mask = trades_df["strategy"].isin(strategies)
    account_trades = trades_df[mask].copy()

    if len(account_trades) == 0:
        return {
            "sharpe": 0, "return_pct": 0, "max_dd_pct": 0,
            "total_pnl": 0, "trades": 0, "win_rate": 0,
        }

    # Scale P&L proportionally to account size (backtest was $200K)
    scale = account_size / 200_000
    account_trades["scaled_pnl"] = account_trades["pnl"] * scale

    # Build equity curve from trade P&L
    equity = account_size
    peak = account_size
    max_dd = 0
    equities = [account_size]

    for _, trade in account_trades.iterrows():
        equity += trade["scaled_pnl"]
        peak = max(peak, equity)
        dd = (equity - peak) / peak
        max_dd = min(max_dd, dd)
        equities.append(equity)

    total_pnl = equity - account_size
    return_pct = total_pnl / account_size * 100
    wins = len(account_trades[account_trades["scaled_pnl"] > 0])
    n_trades = len(account_trades)
    win_rate = wins / n_trades * 100 if n_trades > 0 else 0

    # Sharpe from trade returns
    trade_returns = account_trades["scaled_pnl"] / account_size
    sharpe = (trade_returns.mean() / trade_returns.std() * np.sqrt(len(trade_returns) / 5)) if trade_returns.std() > 0 else 0

    return {
        "sharpe": sharpe,
        "return_pct": return_pct,
        "max_dd_pct": max_dd * 100,
        "total_pnl": total_pnl,
        "trades": n_trades,
        "win_rate": win_rate,
    }


def dd_correlation(trades_df, strats1, strats2):
    """Calculate DD overlap between two strategy sets."""
    # Build daily P&L series for each account
    df1 = trades_df[trades_df["strategy"].isin(strats1)].copy()
    df2 = trades_df[trades_df["strategy"].isin(strats2)].copy()

    if len(df1) == 0 or len(df2) == 0:
        return 0

    df1["date"] = df1["exit_time"].dt.date
    df2["date"] = df2["exit_time"].dt.date

    daily1 = df1.groupby("date")["pnl"].sum()
    daily2 = df2.groupby("date")["pnl"].sum()

    # Align on common dates
    common = daily1.index.intersection(daily2.index)
    if len(common) < 5:
        return 0

    return daily1[common].corr(daily2[common])


def main():
    print("Loading trades...")
    df = load_trades()
    print(f"Loaded {len(df)} trades across {df['strategy'].nunique()} strategies\n")

    # Generate all possible splits: each strategy goes to account1 or account2
    # Must have at least 2 strategies per account
    n = len(ALL_STRATEGIES)
    results = []

    for mask_int in range(1, 2**n - 1):
        bits = format(mask_int, f'0{n}b')
        strats1 = [ALL_STRATEGIES[i] for i in range(n) if bits[i] == '1']
        strats2 = [ALL_STRATEGIES[i] for i in range(n) if bits[i] == '0']

        if len(strats1) < 2 or len(strats2) < 2:
            continue

        acc1 = simulate_account(df, strats1, ACCOUNT1_SIZE)
        acc2 = simulate_account(df, strats2, ACCOUNT2_SIZE)

        # Both must be under DD limit
        if acc1["max_dd_pct"] < -DD_LIMIT * 100 or acc2["max_dd_pct"] < -DD_LIMIT * 100:
            continue

        total_dollar_pnl = acc1["total_pnl"] + acc2["total_pnl"]
        worst_dd = min(acc1["max_dd_pct"], acc2["max_dd_pct"])
        combined_sharpe = (acc1["sharpe"] * ACCOUNT1_SIZE + acc2["sharpe"] * ACCOUNT2_SIZE) / (ACCOUNT1_SIZE + ACCOUNT2_SIZE)

        results.append({
            "strats1": strats1,
            "strats2": strats2,
            "n1": len(strats1),
            "n2": len(strats2),
            "acc1_sharpe": acc1["sharpe"],
            "acc1_return": acc1["return_pct"],
            "acc1_dd": acc1["max_dd_pct"],
            "acc1_pnl": acc1["total_pnl"],
            "acc1_trades": acc1["trades"],
            "acc1_wr": acc1["win_rate"],
            "acc2_sharpe": acc2["sharpe"],
            "acc2_return": acc2["return_pct"],
            "acc2_dd": acc2["max_dd_pct"],
            "acc2_pnl": acc2["total_pnl"],
            "acc2_trades": acc2["trades"],
            "acc2_wr": acc2["win_rate"],
            "total_pnl": total_dollar_pnl,
            "worst_dd": worst_dd,
            "combined_sharpe": combined_sharpe,
        })

    print(f"Tested {len(results)} valid splits (both accounts DD < {DD_LIMIT*100}%)\n")

    # Sort by total dollar P&L
    results.sort(key=lambda x: -x["total_pnl"])

    # Also compute baseline: all 10 on both accounts
    baseline1 = simulate_account(df, ALL_STRATEGIES, ACCOUNT1_SIZE)
    baseline2 = simulate_account(df, ALL_STRATEGIES, ACCOUNT2_SIZE)
    baseline_total = baseline1["total_pnl"] + baseline2["total_pnl"]

    print("=" * 120)
    print("BASELINE: All 10 strategies on BOTH accounts (identical config)")
    print("=" * 120)
    print(f"  Account 1 ($200K): S={baseline1['sharpe']:.2f} | Ret={baseline1['return_pct']:+.1f}% | DD={baseline1['max_dd_pct']:.2f}% | PnL=${baseline1['total_pnl']:+,.0f}")
    print(f"  Account 2 ($100K): S={baseline2['sharpe']:.2f} | Ret={baseline2['return_pct']:+.1f}% | DD={baseline2['max_dd_pct']:.2f}% | PnL=${baseline2['total_pnl']:+,.0f}")
    print(f"  TOTAL PnL: ${baseline_total:+,.0f}")
    print()

    # Top 10 by total P&L
    print("=" * 120)
    print("TOP 10 SPLITS BY TOTAL DOLLAR P&L (both accounts DD < 12%)")
    print("=" * 120)
    for i, r in enumerate(results[:10], 1):
        diff = r["total_pnl"] - baseline_total
        print(f"\n  #{i} Total PnL: ${r['total_pnl']:+,.0f} ({'+' if diff >= 0 else ''}{diff/baseline_total*100:.1f}% vs baseline)")
        print(f"     Acc1 $200K ({r['n1']} strats): S={r['acc1_sharpe']:.2f} | Ret={r['acc1_return']:+.1f}% | DD={r['acc1_dd']:.2f}% | PnL=${r['acc1_pnl']:+,.0f} | WR={r['acc1_wr']:.1f}%")
        print(f"     Acc2 $100K ({r['n2']} strats): S={r['acc2_sharpe']:.2f} | Ret={r['acc2_return']:+.1f}% | DD={r['acc2_dd']:.2f}% | PnL=${r['acc2_pnl']:+,.0f} | WR={r['acc2_wr']:.1f}%")
        print(f"     Acc1: {', '.join(r['strats1'])}")
        print(f"     Acc2: {', '.join(r['strats2'])}")

    # Top 10 by best worst-DD (safest splits)
    results_by_dd = sorted(results, key=lambda x: -x["worst_dd"])
    print(f"\n{'=' * 120}")
    print("TOP 10 SPLITS BY SAFEST WORST-DD (minimize max risk)")
    print("=" * 120)
    for i, r in enumerate(results_by_dd[:10], 1):
        print(f"\n  #{i} Worst DD: {r['worst_dd']:.2f}% | Total PnL: ${r['total_pnl']:+,.0f}")
        print(f"     Acc1 $200K ({r['n1']}): S={r['acc1_sharpe']:.2f} | DD={r['acc1_dd']:.2f}% | {', '.join(r['strats1'][:4])}...")
        print(f"     Acc2 $100K ({r['n2']}): S={r['acc2_sharpe']:.2f} | DD={r['acc2_dd']:.2f}% | {', '.join(r['strats2'][:4])}...")

    # Top 10 by combined Sharpe
    results_by_sharpe = sorted(results, key=lambda x: -x["combined_sharpe"])
    print(f"\n{'=' * 120}")
    print("TOP 10 SPLITS BY COMBINED SHARPE (best risk-adjusted)")
    print("=" * 120)
    for i, r in enumerate(results_by_sharpe[:10], 1):
        print(f"\n  #{i} Combined Sharpe: {r['combined_sharpe']:.2f} | Total PnL: ${r['total_pnl']:+,.0f} | Worst DD: {r['worst_dd']:.2f}%")
        print(f"     Acc1 $200K ({r['n1']}): {', '.join(r['strats1'])}")
        print(f"     Acc2 $100K ({r['n2']}): {', '.join(r['strats2'])}")

    # The ultimate question: does ANY split beat baseline?
    best = results[0]
    print(f"\n{'=' * 120}")
    print("VERDICT: Split vs Baseline")
    print("=" * 120)
    if best["total_pnl"] > baseline_total:
        print(f"  SPLIT WINS by ${best['total_pnl'] - baseline_total:+,.0f} ({(best['total_pnl'] - baseline_total)/baseline_total*100:+.1f}%)")
    else:
        print(f"  BASELINE WINS — no split beats running all 10 on both accounts")
    print(f"  Best split PnL:  ${best['total_pnl']:+,.0f}")
    print(f"  Baseline PnL:    ${baseline_total:+,.0f}")


if __name__ == "__main__":
    main()
