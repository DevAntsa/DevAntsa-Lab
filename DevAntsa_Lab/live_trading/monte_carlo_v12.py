"""
Monte Carlo Simulation — Portfolio v12 (10 strategies)
======================================================
Uses actual portfolio backtest trade log (with full risk management applied).
Shuffles trade P&L order 5000 times to measure DD distribution.

Usage:
    cd C:\\Users\\user\\MoneyGlich\\DevAntsa-Lab
    conda run -n tflow python DevAntsa_Lab/live_trading/monte_carlo_v12.py
"""
import os
import numpy as np
import pandas as pd

STARTING_EQUITY = 200_000
N_SIMS = 5000
np.random.seed(42)

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
TRADE_FILE = os.path.join(DATA_DIR, "portfolio_trades_v12.csv")


def max_drawdown_pct(equity):
    peak = np.maximum.accumulate(equity)
    dd = (equity - peak) / peak
    return dd.min()


def run_monte_carlo(pnl_pct, n_sims):
    """Monte Carlo using percentage P&L (compounded).
    pnl_pct: array of P&L as % of equity (e.g., 1.5 means +1.5%)."""
    n = len(pnl_pct)
    mc_dds = np.zeros(n_sims)
    mc_returns = np.zeros(n_sims)
    for sim in range(n_sims):
        shuffled = np.random.permutation(pnl_pct)
        equity = np.empty(n + 1)
        equity[0] = 1.0  # normalized
        for i in range(n):
            equity[i + 1] = equity[i] * (1 + shuffled[i] / 100)
        mc_dds[sim] = max_drawdown_pct(equity) * 100
        mc_returns[sim] = (equity[-1] / equity[0] - 1) * 100
    return mc_dds, mc_returns


def print_mc_results(mc_dds, mc_returns, label):
    print(f"\n{'='*70}")
    print(f"  MONTE CARLO: {label} ({len(mc_dds)} simulations)")
    print(f"{'='*70}")

    print(f"\n  Return Distribution:")
    print(f"    Median:     {np.percentile(mc_returns, 50):+.1f}%")
    print(f"    5th pctile: {np.percentile(mc_returns, 5):+.1f}%  (worst 5%)")
    print(f"    95th pctile:{np.percentile(mc_returns, 95):+.1f}%  (best 5%)")

    print(f"\n  Max Drawdown Distribution:")
    print(f"    Best case:      {mc_dds.max():.2f}%")
    print(f"    Median:         {np.percentile(mc_dds, 50):.2f}%")
    print(f"    Mean:           {mc_dds.mean():.2f}%")
    print(f"    75th worst:     {np.percentile(mc_dds, 25):.2f}%  (25% of sims worse)")
    print(f"    90th worst:     {np.percentile(mc_dds, 10):.2f}%  (10% of sims worse)")
    print(f"    95th worst:     {np.percentile(mc_dds, 5):.2f}%   (5% of sims worse)")
    print(f"    99th worst:     {np.percentile(mc_dds, 1):.2f}%   (1% of sims worse)")
    print(f"    Absolute worst: {mc_dds.min():.2f}%")

    p95 = np.percentile(mc_dds, 5)
    pct_5 = (mc_dds < -5).sum() / len(mc_dds) * 100
    pct_7 = (mc_dds < -7).sum() / len(mc_dds) * 100
    pct_8 = (mc_dds < -8).sum() / len(mc_dds) * 100
    pct_10 = (mc_dds < -10).sum() / len(mc_dds) * 100

    print(f"\n  CFT Risk Assessment:")
    print(f"    P(DD < -5%):  {pct_5:5.1f}%  {'DANGER' if pct_5 > 20 else 'CAUTION' if pct_5 > 5 else 'SAFE'}")
    print(f"    P(DD < -7%):  {pct_7:5.1f}%  {'DANGER' if pct_7 > 10 else 'CAUTION' if pct_7 > 2 else 'SAFE'}")
    print(f"    P(DD < -8%):  {pct_8:5.1f}%  {'DANGER' if pct_8 > 5 else 'CAUTION' if pct_8 > 1 else 'SAFE'}")
    print(f"    P(DD < -10%): {pct_10:5.1f}%  {'DANGER' if pct_10 > 2 else 'CAUTION' if pct_10 > 0.5 else 'SAFE'}")

    if p95 > -5:
        print(f"\n  VERDICT: SAFE for CFT (95th worst DD = {p95:.2f}%)")
    elif p95 > -7:
        print(f"\n  VERDICT: MARGINAL (95th worst DD = {p95:.2f}%, personal limit -7%)")
    elif p95 > -10:
        print(f"\n  VERDICT: RISKY (95th worst DD = {p95:.2f}%, CFT limit -10%)")
        safe_scale = 7.0 / abs(p95)
        print(f"    Scale to {safe_scale*100:.0f}% to stay within personal 7% DD")
    else:
        print(f"\n  VERDICT: DANGEROUS (95th worst DD = {p95:.2f}%)")
        safe_scale = 10.0 / abs(p95)
        print(f"    Scale to {safe_scale*100:.0f}% to stay within CFT 10% DD")

    return p95


def main():
    print("=" * 70)
    print("PORTFOLIO v12 MONTE CARLO — 10-Strategy Combined Simulation")
    print("=" * 70)

    # Load trades
    trades = pd.read_csv(TRADE_FILE)
    print(f"\nLoaded {len(trades)} trades from {TRADE_FILE}")

    # Basic stats (using pnl_pct for MC, pnl for summary)
    pnl = trades["pnl"].values
    pnl_pct = trades["pnl_pct"].values
    n = len(pnl)
    wins = pnl[pnl > 0]
    losses = pnl[pnl <= 0]

    print(f"\n  Trades:      {n}")
    print(f"  Win Rate:    {len(wins)/n*100:.1f}%")
    print(f"  Total P&L:   ${pnl.sum():,.0f}")
    print(f"  Avg Win:     ${wins.mean():,.0f}" if len(wins) > 0 else "  Avg Win: N/A")
    print(f"  Avg Loss:    ${losses.mean():,.0f}" if len(losses) > 0 else "  Avg Loss: N/A")
    print(f"  Worst Trade: ${pnl.min():,.0f} ({pnl_pct[np.argmin(pnl)]:.2f}%)")
    print(f"  Best Trade:  ${pnl.max():,.0f} ({pnl_pct[np.argmax(pnl)]:.2f}%)")
    print(f"  Avg Trade:   {pnl_pct.mean():.3f}% of equity")

    # Per-strategy summary
    print(f"\n  Per-Strategy Summary:")
    print(f"  {'Strategy':<28s} {'N':>5s} {'WR%':>6s} {'TotalP&L':>12s} {'AvgPnl%':>8s} {'WorstTrd%':>10s}")
    print(f"  {'-'*72}")
    for sname in sorted(trades["strategy"].unique()):
        st = trades[trades["strategy"] == sname]
        s_pnl = st["pnl"].values
        s_pct = st["pnl_pct"].values
        s_wins = s_pnl[s_pnl > 0]
        wr = len(s_wins) / len(s_pnl) * 100 if len(s_pnl) > 0 else 0
        print(f"  {sname:<28s} {len(s_pnl):>5d} {wr:>5.1f}% ${s_pnl.sum():>11,.0f} {s_pct.mean():>+7.3f}% {s_pct.min():>+9.3f}%")

    # Historical DD (compounded %)
    hist_equity = np.empty(n + 1)
    hist_equity[0] = 1.0
    for i in range(n):
        hist_equity[i + 1] = hist_equity[i] * (1 + pnl_pct[i] / 100)
    hist_dd = max_drawdown_pct(hist_equity) * 100
    print(f"\n  Historical Sequential DD (compounded): {hist_dd:.2f}%")

    # Full portfolio Monte Carlo
    mc_dds, mc_returns = run_monte_carlo(pnl_pct, N_SIMS)
    print_mc_results(mc_dds, mc_returns, "ALL 10 STRATEGIES")

    # Per-regime Monte Carlo
    for regime in ["bull", "sideways", "bear"]:
        r_trades = trades[trades["regime"] == regime]
        if len(r_trades) == 0:
            continue
        r_pct = r_trades["pnl_pct"].values
        mc_dds_r, mc_ret_r = run_monte_carlo(r_pct, N_SIMS)
        print_mc_results(mc_dds_r, mc_ret_r, f"{regime.upper()} REGIME ({len(r_pct)} trades)")

    # Drop-one test
    print(f"\n{'='*70}")
    print("  DROP-ONE REDUNDANCY TEST")
    print(f"{'='*70}")
    baseline_p95 = np.percentile(mc_dds, 5)
    print(f"  Baseline 95th DD: {baseline_p95:.2f}%\n")

    for drop_name in sorted(trades["strategy"].unique()):
        remaining = trades[trades["strategy"] != drop_name]["pnl_pct"].values
        mc_dd_drop = run_monte_carlo(remaining, 1000)[0]
        p95_drop = np.percentile(mc_dd_drop, 5)
        delta = p95_drop - baseline_p95
        regime = trades[trades["strategy"] == drop_name]["regime"].iloc[0]
        marker = ""
        if delta > 0.1:
            marker = " ** MOST REDUNDANT"
        elif delta < -0.3:
            marker = " ** MOST VALUABLE"
        print(f"  Drop {drop_name:<28s} [{regime:>8s}]: 95th DD={p95_drop:.2f}%  (delta={delta:+.2f}%){marker}")

    print(f"\n{'='*70}")
    print("MONTE CARLO COMPLETE")
    print(f"{'='*70}")


if __name__ == "__main__":
    main()
