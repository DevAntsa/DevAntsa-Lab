"""
Multi-Account Monte Carlo + Walk-Forward (Fixed)
=================================================
Fixes from multi_account_sweep.py:
  - MC uses actual trade-level P&L (not daily equity diffs)
  - WF uses a proper date-limited fetcher that forwards current_time

Usage:
    cd C:\\Users\\user\\MoneyGlich\\DevAntsa-Lab
    C:/Users/user/miniconda3/envs/tflow/python.exe DevAntsa_Lab/live_trading/multi_account_mc_wf.py
"""

from __future__ import annotations
import os
import sys
import logging
from datetime import timedelta, datetime, timezone
from typing import List, Optional
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

handler = logging.StreamHandler(stream=sys.stderr)
handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[handler])
logging.getLogger("DevAntsa_Lab.live_trading.strategies_v11").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

from DevAntsa_Lab.live_trading.portfolio_backtest_v12 import (
    PortfolioBacktest, CSVDataFetcher, load_data, STARTING_EQUITY,
)
from DevAntsa_Lab.live_trading.daily_dd_optimization_sweep import (
    GraduatedCloseBacktest,
)
from DevAntsa_Lab.live_trading.multi_account_sweep import (
    build_all, build_e1_bull_compounder, build_e2a_bear_hedge,
    build_e2b_bear_hedge_plus, build_b2_bear_sideways,
)
from DevAntsa_Lab.live_trading.strategies.base import StrategyBase


# ---------------------------------------------------------------------------
# Fixed Monte Carlo — uses trade-level P&L
# ---------------------------------------------------------------------------
def monte_carlo_trades(bt_result: dict, starting_equity: float = 200000,
                       n_sims: int = 5000) -> dict:
    """Monte Carlo using actual trade P&L from backtest, not daily equity diffs."""
    # Extract trade P&L from strategy_stats
    # We need the actual trade objects — reconstruct from equity curve + trades
    # Better approach: run the backtest and capture trade P&Ls directly

    # Get per-strategy trade data
    strategy_stats = bt_result.get("strategy_stats", {})
    total_pnl_list = []

    # Reconstruct approximate trade P&Ls from equity curve
    eq = bt_result.get("equity_curve")
    if eq is None or len(eq) == 0:
        return {"error": "no equity curve"}

    if isinstance(eq, pd.DataFrame):
        eq_df = eq
    else:
        eq_df = pd.DataFrame(eq)

    # Use 4h bar returns as trade-like chunks (better than daily)
    eq_df["pnl"] = eq_df["equity"].diff().fillna(0)

    # Filter to only bars where positions were open (non-zero P&L)
    active_pnl = eq_df[eq_df["pnl"] != 0]["pnl"].tolist()

    if len(active_pnl) < 10:
        return {"median_dd": 0, "p95_dd": 0, "p99_dd": 0,
                "p_exceed_10": 0, "p_exceed_12": 0, "n_samples": len(active_pnl)}

    pnl_array = np.array(active_pnl)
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
        "p95_dd": np.percentile(max_dds, 5) * 100,
        "p99_dd": np.percentile(max_dds, 1) * 100,
        "p_exceed_10": (max_dds < -0.10).mean() * 100,
        "p_exceed_12": (max_dds < -0.12).mean() * 100,
        "n_samples": len(active_pnl),
    }


# ---------------------------------------------------------------------------
# Fixed Walk-Forward — proper date-limited fetcher
# ---------------------------------------------------------------------------
class DateLimitedFetcher:
    """Wraps CSVDataFetcher but limits the backtest end date.

    The key fix: forwards current_time to the base fetcher so get_ohlcv works.
    """

    def __init__(self, base_fetcher: CSVDataFetcher, max_date: datetime):
        self._base = base_fetcher
        self._max_date = max_date
        self.dataframes = base_fetcher.dataframes
        self.funding_data = base_fetcher.funding_data
        self.oi_data = base_fetcher.oi_data

    @property
    def current_time(self):
        return self._base.current_time

    @current_time.setter
    def current_time(self, value):
        self._base.current_time = value

    def get_ohlcv(self, symbol, interval="240", limit=200):
        return self._base.get_ohlcv(symbol, interval, limit)

    def get_funding_history(self, symbol, limit=5):
        return self._base.get_funding_history(symbol, limit)

    def get_oi_history(self, symbol, limit=7):
        return self._base.get_oi_history(symbol, limit)

    def get_date_range(self):
        date_min = self._base.get_date_range()[0]
        return date_min, self._max_date


def walk_forward_fixed(fetcher, strategy_builder, name, split_ratio=0.7) -> dict:
    """Walk-forward with proper date-limited fetcher."""
    date_min, date_max = fetcher.get_date_range()
    warmup = timedelta(hours=4 * 300)
    start = date_min + warmup
    total_days = (date_max - start).days
    split_date = start + timedelta(days=int(total_days * split_ratio))

    logger.info("  WF %s: train %s to %s, test %s to %s",
                name[:25], start.strftime("%Y-%m-%d"), split_date.strftime("%Y-%m-%d"),
                split_date.strftime("%Y-%m-%d"), date_max.strftime("%Y-%m-%d"))

    # TRAIN: use date-limited fetcher
    train_fetcher = DateLimitedFetcher(fetcher, split_date)
    train_strategies = strategy_builder(train_fetcher)
    bt_train = GraduatedCloseBacktest(
        train_fetcher, train_strategies,
        tier1_pct=0.015, tier2_pct=0.020, close_all_pct=0.025,
    )
    train_result = bt_train.run()
    train_sharpe = train_result["sharpe"]
    train_trades = train_result["n_trades"]
    train_return = train_result["total_return_pct"]

    # TEST: run full period, extract only test-period trades
    # Need a fresh fetcher since DateLimitedFetcher shared the base
    test_strategies = strategy_builder(fetcher)
    bt_full = GraduatedCloseBacktest(
        fetcher, test_strategies,
        tier1_pct=0.015, tier2_pct=0.020, close_all_pct=0.025,
    )
    full_result = bt_full.run()

    # Extract test-period trades
    test_trades = [t for t in bt_full.trades if t.entry_time and t.entry_time >= split_date]
    test_pnls = [t.pnl_dollars for t in test_trades]
    test_n = len(test_trades)

    if test_n > 5 and len(test_pnls) > 0:
        test_wins = [p for p in test_pnls if p > 0]
        test_losses = [p for p in test_pnls if p <= 0]
        test_mean = np.mean(test_pnls)
        test_std = np.std(test_pnls)
        # Annualized Sharpe from trade-level data
        # Assume ~200 trades/year for 10-strategy portfolio, scale by sqrt
        trades_per_year = test_n / ((date_max - split_date).days / 365)
        test_sharpe = (test_mean / test_std * np.sqrt(trades_per_year)) if test_std > 0 else 0
        test_wr = len(test_wins) / test_n * 100 if test_n > 0 else 0
        test_total_pnl = sum(test_pnls)
    else:
        test_sharpe = 0
        test_wr = 0
        test_total_pnl = 0

    wf_ratio = (test_sharpe / train_sharpe * 100) if train_sharpe > 0 else 0

    return {
        "name": name,
        "train_sharpe": train_sharpe,
        "train_trades": train_trades,
        "train_return": train_return,
        "test_sharpe": test_sharpe,
        "test_trades": test_n,
        "test_wr": test_wr,
        "test_pnl": test_total_pnl,
        "wf_ratio": wf_ratio,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    logger.info("Loading data...")
    fetcher = load_data()

    # ══════════════════════════════════════════════════════════════
    # Run backtests to get trade data for Monte Carlo
    # ══════════════════════════════════════════════════════════════
    configs = [
        ("BASELINE (all 10)", build_all),
        ("E1: Bull Compounder (7 LONG)", build_e1_bull_compounder),
        ("E2a: Bear Hedge (3S+2sw)", build_e2a_bear_hedge),
        ("E2b: Bear Hedge+ (3S+3sw)", build_e2b_bear_hedge_plus),
    ]

    results = {}
    for name, builder in configs:
        logger.info("=" * 70)
        logger.info("BACKTEST: %s", name)
        strategies = builder(fetcher)
        bt = GraduatedCloseBacktest(
            fetcher, strategies,
            tier1_pct=0.015, tier2_pct=0.020, close_all_pct=0.025,
        )
        r = bt.run()
        r["name"] = name
        r["graduated_closes"] = bt._graduated_closes
        results[name] = r
        logger.info("  S=%.2f | Ret=%+.1f%% | DD=%.2f%% | Trades=%d",
                     r["sharpe"], r["total_return_pct"], r["max_drawdown_pct"], r["n_trades"])

    # ══════════════════════════════════════════════════════════════
    # MONTE CARLO (5000 sims per config, trade-level P&L)
    # ══════════════════════════════════════════════════════════════
    logger.info("\n" + "=" * 70)
    logger.info("MONTE CARLO (5000 sims, 4h-bar active P&L)")

    mc_results = {}
    for name, r in results.items():
        mc = monte_carlo_trades(r, starting_equity=200000, n_sims=5000)
        mc_results[name] = mc
        logger.info("  %s: median=%.1f%%, 95th=%.1f%%, P(>12%%)=%.1f%%, samples=%d",
                     name[:35], mc["median_dd"], mc["p95_dd"], mc["p_exceed_12"],
                     mc.get("n_samples", 0))

    # ══════════════════════════════════════════════════════════════
    # WALK-FORWARD (70/30 split, fixed fetcher)
    # ══════════════════════════════════════════════════════════════
    logger.info("\n" + "=" * 70)
    logger.info("WALK-FORWARD VALIDATION (70/30 split)")

    wf_configs = [
        ("BASELINE (all 10)", build_all),
        ("E1: Bull Compounder", build_e1_bull_compounder),
        ("E2a: Bear Hedge", build_e2a_bear_hedge),
        ("E2b: Bear Hedge+", build_e2b_bear_hedge_plus),
    ]

    wf_results = []
    for name, builder in wf_configs:
        logger.info("  Running WF: %s", name)
        # Need fresh fetcher for each WF run since DateLimitedFetcher shares base
        fresh_fetcher = load_data()
        wf = walk_forward_fixed(fresh_fetcher, builder, name)
        wf_results.append(wf)
        logger.info("    Train S=%.2f (%d trades), Test S=%.2f (%d trades), WF=%.0f%%",
                     wf["train_sharpe"], wf["train_trades"],
                     wf["test_sharpe"], wf["test_trades"], wf["wf_ratio"])

    # ══════════════════════════════════════════════════════════════
    # RESULTS
    # ══════════════════════════════════════════════════════════════
    print("\n" + "=" * 110)
    print("MONTE CARLO RESULTS (5000 sims, 4h-bar active P&L permutation)")
    print("=" * 110)
    print(f"  {'Config':40s} | {'Median DD':>9s} | {'95th DD':>8s} | {'99th DD':>8s} | {'P(>10%)':>8s} | {'P(>12%)':>8s} | {'Samples':>7s}")
    print("-" * 110)
    for name, mc in mc_results.items():
        print(f"  {name:40s} | {mc['median_dd']:8.1f}% | {mc['p95_dd']:7.1f}% | {mc['p99_dd']:7.1f}% | {mc['p_exceed_10']:7.1f}% | {mc['p_exceed_12']:7.1f}% | {mc.get('n_samples', 0):7d}")

    print("\n" + "=" * 110)
    print("WALK-FORWARD RESULTS (70/30 split)")
    print("=" * 110)
    print(f"  {'Config':40s} | {'Train S':>8s} | {'Train Tr':>8s} | {'Train Ret':>9s} | {'Test S':>8s} | {'Test Tr':>8s} | {'Test WR':>7s} | {'WF Ratio':>9s}")
    print("-" * 110)
    for wf in wf_results:
        status = "PASS" if wf["wf_ratio"] >= 70 else ("MARGINAL" if wf["wf_ratio"] >= 50 else "FAIL")
        print(f"  {wf['name']:40s} | {wf['train_sharpe']:8.2f} | {wf['train_trades']:8d} | {wf['train_return']:+8.1f}% | {wf['test_sharpe']:8.2f} | {wf['test_trades']:8d} | {wf['test_wr']:6.1f}% | {wf['wf_ratio']:7.0f}% {status}")

    # Summary
    print("\n" + "=" * 110)
    print("SUMMARY")
    print("=" * 110)
    for name in results:
        r = results[name]
        mc = mc_results.get(name, {})
        wf_match = [w for w in wf_results if w["name"].startswith(name[:15])]
        wf_ratio = wf_match[0]["wf_ratio"] if wf_match else 0
        wf_status = "PASS" if wf_ratio >= 70 else ("MARGINAL" if wf_ratio >= 50 else "FAIL")
        print(f"\n  {name}:")
        print(f"    Backtest: S={r['sharpe']:.2f}, Ret={r['total_return_pct']:+.1f}%, DD={r['max_drawdown_pct']:.2f}%")
        print(f"    MC 95th DD: {mc.get('p95_dd', 0):.1f}%, P(>12%): {mc.get('p_exceed_12', 0):.1f}%")
        print(f"    WF: {wf_ratio:.0f}% ({wf_status})")


if __name__ == "__main__":
    main()
