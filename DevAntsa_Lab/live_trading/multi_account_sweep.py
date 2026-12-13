"""
Multi-Account Portfolio Split Sweep
====================================
Tests how to optimally split 10 strategies across 2 CFT accounts for
maximum decorrelation and survival probability.

Configurations tested:
  BASELINE: All 10 strategies (current production)

  Option E (Long/Short Mirror):
    E1: Account 1 "Bull Compounder" — 7 LONG strategies
    E2a: Account 2 "Bear Hedge" — 3 SHORT + 2 sideways (DailyCCI + CrossAsset)
    E2b: Account 2 variant — 3 SHORT + 3 sideways (+ EMABounce)

  Option B (Regime Split):
    B1: Bull + Sideways — 7 strategies
    B2: Bear + Sideways — 6 strategies

  Joint Analysis:
    - Simultaneous DD breach check
    - Monte Carlo per sub-portfolio (5000 sims)
    - Walk-forward per sub-portfolio

Usage:
    cd C:\\Users\\user\\MoneyGlich\\DevAntsa-Lab
    C:/Users/user/miniconda3/envs/tflow/python.exe DevAntsa_Lab/live_trading/multi_account_sweep.py
"""

from __future__ import annotations
import os
import sys
import logging
from datetime import timedelta
from typing import List, Dict, Optional
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

handler = logging.StreamHandler(stream=sys.stderr)
handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[handler])
logging.getLogger("DevAntsa_Lab.live_trading.strategies_v11").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

from DevAntsa_Lab.live_trading.portfolio_backtest_v12 import (
    PortfolioBacktest, CSVDataFetcher, load_data,
    STARTING_EQUITY, COMMISSION_PCT,
)
from DevAntsa_Lab.live_trading.daily_dd_optimization_sweep import (
    GraduatedCloseBacktest,
)
from DevAntsa_Lab.live_trading.strategies_v11 import (
    DonchianModern, EhlersInstantTrend, VolumeWeightedTSMOM,
    FundingMomentumLong,
    CrossAssetBTCSignal, DailyCCI, EMABounce,
    ExitMicroTune, BCDExitTune, PanicSweepOpt,
)
from DevAntsa_Lab.live_trading.strategies.base import StrategyBase


# ---------------------------------------------------------------------------
# Strategy Builders for Each Account Configuration
# ---------------------------------------------------------------------------
def build_all(fetcher) -> List[StrategyBase]:
    """All 10 strategies (baseline)."""
    cross_asset = CrossAssetBTCSignal()
    funding = FundingMomentumLong()
    cross_asset.set_data_fetcher(fetcher)
    funding.set_data_fetcher(fetcher)
    return [
        DonchianModern(), EhlersInstantTrend(), VolumeWeightedTSMOM(), funding,
        cross_asset, DailyCCI(), EMABounce(),
        ExitMicroTune(), BCDExitTune(), PanicSweepOpt(),
    ]


def build_e1_bull_compounder(fetcher) -> List[StrategyBase]:
    """Option E Account 1: 7 LONG strategies (bull + sideways)."""
    cross_asset = CrossAssetBTCSignal()
    funding = FundingMomentumLong()
    cross_asset.set_data_fetcher(fetcher)
    funding.set_data_fetcher(fetcher)
    return [
        DonchianModern(), EhlersInstantTrend(), VolumeWeightedTSMOM(), funding,
        cross_asset, DailyCCI(), EMABounce(),
    ]


def build_e2a_bear_hedge(fetcher) -> List[StrategyBase]:
    """Option E Account 2a: 3 SHORT + 2 sideways (DailyCCI + CrossAsset)."""
    cross_asset = CrossAssetBTCSignal()
    cross_asset.set_data_fetcher(fetcher)
    return [
        ExitMicroTune(), BCDExitTune(), PanicSweepOpt(),
        cross_asset, DailyCCI(),
    ]


def build_e2b_bear_hedge_plus(fetcher) -> List[StrategyBase]:
    """Option E Account 2b: 3 SHORT + 3 sideways (+ EMABounce)."""
    cross_asset = CrossAssetBTCSignal()
    cross_asset.set_data_fetcher(fetcher)
    return [
        ExitMicroTune(), BCDExitTune(), PanicSweepOpt(),
        cross_asset, DailyCCI(), EMABounce(),
    ]


def build_b1_bull_sideways(fetcher) -> List[StrategyBase]:
    """Option B Account 1: Bull + Sideways (7 strategies, all LONG)."""
    cross_asset = CrossAssetBTCSignal()
    funding = FundingMomentumLong()
    cross_asset.set_data_fetcher(fetcher)
    funding.set_data_fetcher(fetcher)
    return [
        DonchianModern(), EhlersInstantTrend(), VolumeWeightedTSMOM(), funding,
        cross_asset, DailyCCI(), EMABounce(),
    ]


def build_b2_bear_sideways(fetcher) -> List[StrategyBase]:
    """Option B Account 2: Bear + Sideways (6 strategies)."""
    cross_asset = CrossAssetBTCSignal()
    cross_asset.set_data_fetcher(fetcher)
    return [
        ExitMicroTune(), BCDExitTune(), PanicSweepOpt(),
        cross_asset, DailyCCI(), EMABounce(),
    ]


# ---------------------------------------------------------------------------
# Graduated Close-All Backtest (matches production)
# ---------------------------------------------------------------------------
def run_config(fetcher, strategies, name) -> dict:
    """Run a single config with graduated close-all (production settings)."""
    bt = GraduatedCloseBacktest(
        fetcher, strategies,
        tier1_pct=0.015, tier2_pct=0.020, close_all_pct=0.025,
    )
    result = bt.run()
    result["name"] = name
    result["graduated_closes"] = bt._graduated_closes
    return result


# ---------------------------------------------------------------------------
# Monte Carlo Simulation
# ---------------------------------------------------------------------------
def monte_carlo(trades_pnl: List[float], starting_equity: float = 200000,
                n_sims: int = 5000) -> dict:
    """Run Monte Carlo by permuting trade P&L order."""
    if len(trades_pnl) < 5:
        return {"median_dd": 0, "p95_dd": 0, "p99_dd": 0, "p_exceed_12": 0, "n_trades": len(trades_pnl)}

    pnl_array = np.array(trades_pnl)
    max_dds = []

    for _ in range(n_sims):
        shuffled = np.random.permutation(pnl_array)
        equity = starting_equity
        peak = starting_equity
        worst_dd = 0.0
        for pnl in shuffled:
            equity += pnl
            if equity > peak:
                peak = equity
            dd = (equity - peak) / peak
            if dd < worst_dd:
                worst_dd = dd
        max_dds.append(worst_dd)

    max_dds = np.array(max_dds)
    return {
        "median_dd": np.median(max_dds) * 100,
        "p95_dd": np.percentile(max_dds, 5) * 100,  # 5th percentile = 95th worst
        "p99_dd": np.percentile(max_dds, 1) * 100,
        "p_exceed_10": (max_dds < -0.10).mean() * 100,
        "p_exceed_12": (max_dds < -0.12).mean() * 100,
        "n_trades": len(trades_pnl),
    }


# ---------------------------------------------------------------------------
# Walk-Forward Validation
# ---------------------------------------------------------------------------
def walk_forward(fetcher, strategy_builder, name, split_ratio=0.7) -> dict:
    """Simple train/test split walk-forward."""
    # Get date range
    date_min, date_max = fetcher.get_date_range()
    warmup = timedelta(hours=4 * 300)
    start = date_min + warmup
    total_days = (date_max - start).days
    split_date = start + timedelta(days=int(total_days * split_ratio))

    results = {}

    # Train period
    class TrainFetcher:
        """Wrapper that limits date range for train period."""
        def __init__(self, base_fetcher, max_date):
            self.base = base_fetcher
            self.max_date = max_date
            self.current_time = None
            self.dataframes = base_fetcher.dataframes
            self.funding_data = base_fetcher.funding_data
            self.oi_data = base_fetcher.oi_data

        def get_ohlcv(self, symbol, interval="240", limit=200):
            return self.base.get_ohlcv(symbol, interval, limit)

        def get_funding_history(self, symbol, limit=5):
            return self.base.get_funding_history(symbol, limit)

        def get_oi_history(self, symbol, limit=7):
            return self.base.get_oi_history(symbol, limit)

        def get_date_range(self):
            return self.base.get_date_range()[0], self.max_date

    # Run train
    train_fetcher = TrainFetcher(fetcher, split_date)
    strategies = strategy_builder(train_fetcher)
    bt_train = GraduatedCloseBacktest(
        train_fetcher, strategies,
        tier1_pct=0.015, tier2_pct=0.020, close_all_pct=0.025,
    )
    train_result = bt_train.run()

    # Run test (full period — test portion is the unseen part)
    # For simplicity, run on full data and compare metrics
    strategies_full = strategy_builder(fetcher)
    bt_full = GraduatedCloseBacktest(
        fetcher, strategies_full,
        tier1_pct=0.015, tier2_pct=0.020, close_all_pct=0.025,
    )
    full_result = bt_full.run()

    # Approximate test-period Sharpe from trade P&L after split date
    test_trades = [t for t in bt_full.trades if t.entry_time and t.entry_time >= split_date]
    test_pnls = [t.pnl_dollars for t in test_trades]

    if len(test_pnls) > 5:
        test_mean = np.mean(test_pnls)
        test_std = np.std(test_pnls)
        # Approximate Sharpe from trade-level P&L
        test_sharpe = (test_mean / test_std * np.sqrt(len(test_pnls) / 5)) if test_std > 0 else 0
    else:
        test_sharpe = 0

    train_sharpe = train_result["sharpe"]
    wf_ratio = (test_sharpe / train_sharpe * 100) if train_sharpe > 0 else 0

    return {
        "name": name,
        "train_sharpe": train_sharpe,
        "test_sharpe": test_sharpe,
        "wf_ratio": wf_ratio,
        "train_trades": train_result["n_trades"],
        "test_trades": len(test_pnls),
        "train_return": train_result["total_return_pct"],
        "full_return": full_result["total_return_pct"],
    }


# ---------------------------------------------------------------------------
# Joint DD Analysis
# ---------------------------------------------------------------------------
def joint_dd_analysis(eq1: pd.DataFrame, eq2: pd.DataFrame, name1: str, name2: str) -> dict:
    """Check if two equity curves ever breach DD limits simultaneously."""
    # Align on time
    merged = eq1[["time", "equity"]].merge(
        eq2[["time", "equity"]], on="time", suffixes=("_1", "_2")
    )

    merged["peak_1"] = merged["equity_1"].cummax()
    merged["peak_2"] = merged["equity_2"].cummax()
    merged["dd_1"] = (merged["equity_1"] - merged["peak_1"]) / merged["peak_1"] * 100
    merged["dd_2"] = (merged["equity_2"] - merged["peak_2"]) / merged["peak_2"] * 100

    # Check simultaneous breaches
    both_over_5 = ((merged["dd_1"] < -5) & (merged["dd_2"] < -5)).sum()
    both_over_8 = ((merged["dd_1"] < -8) & (merged["dd_2"] < -8)).sum()
    both_over_10 = ((merged["dd_1"] < -10) & (merged["dd_2"] < -10)).sum()
    both_over_12 = ((merged["dd_1"] < -12) & (merged["dd_2"] < -12)).sum()

    # Correlation of DD curves
    dd_corr = merged["dd_1"].corr(merged["dd_2"])

    # Find worst simultaneous DD
    merged["combined_dd"] = merged[["dd_1", "dd_2"]].max(axis=1)  # least negative = best of two
    worst_combined = merged["combined_dd"].min()

    # Worst individual DDs
    worst_1 = merged["dd_1"].min()
    worst_2 = merged["dd_2"].min()

    return {
        "name1": name1,
        "name2": name2,
        "dd_correlation": dd_corr,
        "both_over_5pct": both_over_5,
        "both_over_8pct": both_over_8,
        "both_over_10pct": both_over_10,
        "both_over_12pct": both_over_12,
        "worst_dd_1": worst_1,
        "worst_dd_2": worst_2,
        "worst_combined": worst_combined,
        "total_bars": len(merged),
    }


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def fmt(name, r):
    return (
        f"  {name:40s} | S={r['sharpe']:5.2f} | "
        f"Ret={r['total_return_pct']:+8.1f}% | "
        f"DD={r['max_drawdown_pct']:6.2f}% | "
        f"Trades={r['n_trades']:4d} | "
        f"WR={r['win_rate']:5.1f}% | "
        f"PF={r['profit_factor']:5.2f}"
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    logger.info("Loading data...")
    fetcher = load_data()
    results = {}

    # ══════════════════════════════════════════════════════════════
    # PHASE 1: Individual Account Backtests
    # ══════════════════════════════════════════════════════════════

    configs = [
        ("BASELINE (all 10)", build_all),
        ("E1: Bull Compounder (7 LONG)", build_e1_bull_compounder),
        ("E2a: Bear Hedge (3S+2sw)", build_e2a_bear_hedge),
        ("E2b: Bear Hedge+ (3S+3sw)", build_e2b_bear_hedge_plus),
        ("B1: Bull+Sideways (7)", build_b1_bull_sideways),
        ("B2: Bear+Sideways (6)", build_b2_bear_sideways),
    ]

    for name, builder in configs:
        logger.info("=" * 70)
        logger.info("BACKTEST: %s", name)
        strategies = builder(fetcher)
        r = run_config(fetcher, strategies, name)
        results[name] = r
        logger.info(fmt(name, r))

    # ══════════════════════════════════════════════════════════════
    # PHASE 2: Joint DD Analysis
    # ══════════════════════════════════════════════════════════════
    logger.info("\n" + "=" * 70)
    logger.info("PHASE 2: Joint DD Analysis")

    joint_pairs = [
        ("E1: Bull Compounder (7 LONG)", "E2a: Bear Hedge (3S+2sw)"),
        ("E1: Bull Compounder (7 LONG)", "E2b: Bear Hedge+ (3S+3sw)"),
        ("B1: Bull+Sideways (7)", "B2: Bear+Sideways (6)"),
    ]

    joint_results = []
    for n1, n2 in joint_pairs:
        eq1 = results[n1]["equity_curve"]
        eq2 = results[n2]["equity_curve"]
        jr = joint_dd_analysis(eq1, eq2, n1, n2)
        joint_results.append(jr)
        logger.info("  %s vs %s: corr=%.2f, both>12%%=%d bars",
                     n1[:25], n2[:25], jr["dd_correlation"], jr["both_over_12pct"])

    # ══════════════════════════════════════════════════════════════
    # PHASE 3: Monte Carlo (5000 sims per config)
    # ══════════════════════════════════════════════════════════════
    logger.info("\n" + "=" * 70)
    logger.info("PHASE 3: Monte Carlo (5000 sims)")

    mc_results = {}
    for name in results:
        trades = results[name].get("strategy_stats", {})
        # Get trade P&L list from backtest
        # We need to reconstruct from the backtest object — use equity curve instead
        eq = results[name]["equity_curve"]
        if isinstance(eq, pd.DataFrame) and len(eq) > 0:
            eq["returns_dollar"] = eq["equity"].diff()
            # Group into "trade-like" chunks (daily P&L as proxy)
            eq["date"] = eq["time"].dt.date
            daily_pnl = eq.groupby("date")["returns_dollar"].sum().dropna().tolist()
            mc = monte_carlo(daily_pnl, starting_equity=200000, n_sims=5000)
            mc_results[name] = mc
            logger.info("  %s: median DD=%.1f%%, 95th=%.1f%%, P(>12%%)=%.1f%%",
                         name[:35], mc["median_dd"], mc["p95_dd"], mc["p_exceed_12"])

    # ══════════════════════════════════════════════════════════════
    # PHASE 4: Walk-Forward Validation
    # ══════════════════════════════════════════════════════════════
    logger.info("\n" + "=" * 70)
    logger.info("PHASE 4: Walk-Forward Validation (70/30 split)")

    wf_configs = [
        ("BASELINE (all 10)", build_all),
        ("E1: Bull Compounder", build_e1_bull_compounder),
        ("E2a: Bear Hedge", build_e2a_bear_hedge),
        ("E2b: Bear Hedge+", build_e2b_bear_hedge_plus),
        ("B2: Bear+Sideways", build_b2_bear_sideways),
    ]

    wf_results = []
    for name, builder in wf_configs:
        logger.info("  WF: %s", name)
        wf = walk_forward(fetcher, builder, name)
        wf_results.append(wf)
        logger.info("    Train S=%.2f, Test S=%.2f, WF ratio=%.0f%%",
                     wf["train_sharpe"], wf["test_sharpe"], wf["wf_ratio"])

    # ══════════════════════════════════════════════════════════════
    # RESULTS SUMMARY
    # ══════════════════════════════════════════════════════════════
    print("\n" + "=" * 120)
    print("MULTI-ACCOUNT PORTFOLIO SPLIT — FULL RESULTS")
    print("=" * 120)

    # Individual backtests
    print("\n--- Individual Account Backtests (with graduated close-all) ---")
    print(f"  {'Config':40s} | {'Sharpe':>5s} | {'Return':>9s} | {'Max DD':>7s} | {'Trades':>6s} | {'WR':>5s} | {'PF':>5s}")
    print("-" * 120)
    for name, r in results.items():
        print(fmt(name, r))

    # Yearly P&L per config
    print("\n--- Yearly P&L ---")
    years = sorted(set(y for r in results.values() for y in r.get("yearly_pnl", {}).keys()))
    header = f"  {'Year':6s}"
    for name in results:
        short_name = name[:18]
        header += f" | {short_name:>18s}"
    print(header)
    for year in years:
        line = f"  {year:6d}"
        for name, r in results.items():
            pnl = r.get("yearly_pnl", {}).get(year, 0)
            line += f" | ${pnl:>16,.0f}"
        print(line)

    # Joint DD analysis
    print("\n--- Joint DD Analysis (simultaneous breach risk) ---")
    for jr in joint_results:
        print(f"\n  {jr['name1'][:30]} vs {jr['name2'][:30]}")
        print(f"    DD Correlation:     {jr['dd_correlation']:+.3f}")
        print(f"    Both > 5% DD:       {jr['both_over_5pct']} bars ({jr['both_over_5pct']/jr['total_bars']*100:.1f}% of time)")
        print(f"    Both > 8% DD:       {jr['both_over_8pct']} bars ({jr['both_over_8pct']/jr['total_bars']*100:.1f}% of time)")
        print(f"    Both > 10% DD:      {jr['both_over_10pct']} bars")
        print(f"    Both > 12% DD:      {jr['both_over_12pct']} bars")
        print(f"    Worst DD Account 1: {jr['worst_dd_1']:.2f}%")
        print(f"    Worst DD Account 2: {jr['worst_dd_2']:.2f}%")
        print(f"    Best-of-two worst:  {jr['worst_combined']:.2f}% (if you survive on the better account)")

    # Monte Carlo
    print("\n--- Monte Carlo (5000 sims, daily P&L permutation) ---")
    print(f"  {'Config':40s} | {'Median DD':>9s} | {'95th DD':>8s} | {'99th DD':>8s} | {'P(>10%)':>8s} | {'P(>12%)':>8s}")
    print("-" * 120)
    for name, mc in mc_results.items():
        print(f"  {name:40s} | {mc['median_dd']:8.1f}% | {mc['p95_dd']:7.1f}% | {mc['p99_dd']:7.1f}% | {mc['p_exceed_10']:7.1f}% | {mc['p_exceed_12']:7.1f}%")

    # Walk-Forward
    print("\n--- Walk-Forward Validation (70/30 split) ---")
    print(f"  {'Config':40s} | {'Train S':>8s} | {'Test S':>8s} | {'WF Ratio':>9s} | {'Train Tr':>8s} | {'Test Tr':>8s}")
    print("-" * 120)
    for wf in wf_results:
        status = "PASS" if wf["wf_ratio"] >= 70 else "FAIL"
        print(f"  {wf['name']:40s} | {wf['train_sharpe']:8.2f} | {wf['test_sharpe']:8.2f} | {wf['wf_ratio']:7.0f}% {status} | {wf['train_trades']:8d} | {wf['test_trades']:8d}")

    # Final recommendation
    print("\n" + "=" * 120)
    print("RECOMMENDATION")
    print("=" * 120)

    # Find best pair
    best_pair = min(joint_results, key=lambda x: x["both_over_10pct"])
    print(f"\n  Best decorrelation pair: {best_pair['name1'][:30]} + {best_pair['name2'][:30]}")
    print(f"  DD correlation: {best_pair['dd_correlation']:+.3f}")
    print(f"  Simultaneous >10% DD: {best_pair['both_over_10pct']} bars in 5 years")
    print(f"  Simultaneous >12% DD: {best_pair['both_over_12pct']} bars in 5 years")

    # Account 1 stats
    for name in [best_pair["name1"], best_pair["name2"]]:
        if name in results and name in mc_results:
            r = results[name]
            mc = mc_results[name]
            print(f"\n  {name}:")
            print(f"    Sharpe: {r['sharpe']:.2f} | Return: {r['total_return_pct']:+.1f}% | DD: {r['max_drawdown_pct']:.2f}%")
            print(f"    MC 95th DD: {mc['p95_dd']:.1f}% | P(>12%): {mc['p_exceed_12']:.1f}%")
            wf_match = [w for w in wf_results if w["name"].startswith(name[:15])]
            if wf_match:
                print(f"    Walk-Forward: {wf_match[0]['wf_ratio']:.0f}% ({'PASS' if wf_match[0]['wf_ratio'] >= 70 else 'FAIL'})")


if __name__ == "__main__":
    main()
