"""
Weekend Entry Filter Test
=========================
Tests whether blocking new entries on Saturday/Sunday UTC improves performance.
Existing positions still managed (trailing stops, exits, partials) — only NEW entries blocked.

Usage:
    cd C:\\Users\\user\\MoneyGlich\\DevAntsa-Lab
    C:/Users/user/miniconda3/envs/tflow/python.exe DevAntsa_Lab/live_trading/weekend_filter_test.py
"""

from __future__ import annotations
import os
import sys
import logging
from datetime import timedelta

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

handler = logging.StreamHandler(stream=sys.stderr)
handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[handler])
logging.getLogger("DevAntsa_Lab.live_trading.strategies_v11").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

from DevAntsa_Lab.live_trading.portfolio_backtest_v12 import (
    PortfolioBacktest, load_data, STARTING_EQUITY,
)
from DevAntsa_Lab.live_trading.portfolio_academic_sweep import build_strategies


class WeekendFilterBacktest(PortfolioBacktest):
    """Block new entries on Saturday (5) and Sunday (6) UTC.
    Exits, trailing stops, and position management still run normally."""

    def __init__(self, fetcher, strategies, block_days=None):
        super().__init__(fetcher, strategies)
        # Default: block Saturday and Sunday
        self.block_days = block_days or {5, 6}  # 0=Mon, 5=Sat, 6=Sun
        self._weekend_blocks = 0

    def _process_entries(self, now, eligible):
        if now.weekday() in self.block_days:
            self._weekend_blocks += 1
            return  # Skip all entries on blocked days
        super()._process_entries(now, eligible)


def format_result(name, r):
    extras = ""
    if "weekend_blocks" in r:
        extras += f" | WkndBlocks={r['weekend_blocks']}"
    return (
        f"  {name:40s} | S={r['sharpe']:5.2f} | "
        f"Ret={r['total_return_pct']:+8.1f}% | "
        f"DD={r['max_drawdown_pct']:6.2f}% | "
        f"Trades={r['n_trades']:4d} | "
        f"WR={r['win_rate']:5.1f}% | "
        f"PF={r['profit_factor']:5.2f}{extras}"
    )


def main():
    logger.info("Loading data...")
    fetcher = load_data()
    results = {}

    # ── BASELINE (no weekend filter) ─────────────────────────────────
    logger.info("=" * 70)
    logger.info("RUN 0: BASELINE (no weekend filter)")
    bt = PortfolioBacktest(fetcher, build_strategies(fetcher))
    results["BASELINE (all days)"] = bt.run()
    logger.info(format_result("BASELINE", results["BASELINE (all days)"]))

    # ── SATURDAY + SUNDAY BLOCKED ────────────────────────────────────
    logger.info("=" * 70)
    logger.info("RUN 1: Block Saturday + Sunday entries")
    bt = WeekendFilterBacktest(fetcher, build_strategies(fetcher), block_days={5, 6})
    r = bt.run()
    r["weekend_blocks"] = bt._weekend_blocks
    results["No Sat+Sun entries"] = r
    logger.info(format_result("No Sat+Sun entries", r))

    # ── FRIDAY NIGHT + SATURDAY + SUNDAY BLOCKED ─────────────────────
    logger.info("=" * 70)
    logger.info("RUN 2: Block Friday + Saturday + Sunday entries")
    bt = WeekendFilterBacktest(fetcher, build_strategies(fetcher), block_days={4, 5, 6})
    r = bt.run()
    r["weekend_blocks"] = bt._weekend_blocks
    results["No Fri+Sat+Sun entries"] = r
    logger.info(format_result("No Fri+Sat+Sun entries", r))

    # ── ONLY SUNDAY BLOCKED ──────────────────────────────────────────
    logger.info("=" * 70)
    logger.info("RUN 3: Block Sunday only entries")
    bt = WeekendFilterBacktest(fetcher, build_strategies(fetcher), block_days={6})
    r = bt.run()
    r["weekend_blocks"] = bt._weekend_blocks
    results["No Sunday entries"] = r
    logger.info(format_result("No Sunday entries", r))

    # ── SUMMARY TABLE ────────────────────────────────────────────────
    print("\n" + "=" * 110)
    print("WEEKEND FILTER TEST — RESULTS")
    print("=" * 110)
    for name, r in results.items():
        print(format_result(name, r))
    print("=" * 110)

    # ── TRADE COMPARISON ─────────────────────────────────────────────
    baseline = results["BASELINE (all days)"]
    print(f"\n--- Impact vs Baseline ---")
    for name, r in results.items():
        if name == "BASELINE (all days)":
            continue
        d_sharpe = r["sharpe"] - baseline["sharpe"]
        d_ret = r["total_return_pct"] - baseline["total_return_pct"]
        d_dd = r["max_drawdown_pct"] - baseline["max_drawdown_pct"]
        d_trades = r["n_trades"] - baseline["n_trades"]
        d_wr = r["win_rate"] - baseline["win_rate"]
        print(f"  {name:40s} | Sharpe {d_sharpe:+.2f} | Ret {d_ret:+.1f}% | DD {d_dd:+.2f}% | Trades {d_trades:+d} | WR {d_wr:+.1f}%")

    # ── WEEKEND vs WEEKDAY TRADE ANALYSIS ────────────────────────────
    print(f"\n--- Weekend vs Weekday Trade Quality (Baseline) ---")
    baseline_bt = PortfolioBacktest(fetcher, build_strategies(fetcher))
    baseline_bt.run()

    weekend_trades = [t for t in baseline_bt.trades if t.entry_time.weekday() in {5, 6}]
    weekday_trades = [t for t in baseline_bt.trades if t.entry_time.weekday() not in {5, 6}]

    if weekend_trades:
        wk_wins = [t for t in weekend_trades if t.pnl_dollars > 0]
        wk_total_pnl = sum(t.pnl_dollars for t in weekend_trades)
        wk_avg = wk_total_pnl / len(weekend_trades)
        wk_wr = len(wk_wins) / len(weekend_trades) * 100
        print(f"  Weekend entries:  {len(weekend_trades)} trades | WR={wk_wr:.1f}% | Total P&L=${wk_total_pnl:+,.0f} | Avg=${wk_avg:+,.0f}")

    if weekday_trades:
        wd_wins = [t for t in weekday_trades if t.pnl_dollars > 0]
        wd_total_pnl = sum(t.pnl_dollars for t in weekday_trades)
        wd_avg = wd_total_pnl / len(weekday_trades)
        wd_wr = len(wd_wins) / len(weekday_trades) * 100
        print(f"  Weekday entries:  {len(weekday_trades)} trades | WR={wd_wr:.1f}% | Total P&L=${wd_total_pnl:+,.0f} | Avg=${wd_avg:+,.0f}")

    # Per-day breakdown
    print(f"\n--- Per-Day Entry Breakdown (Baseline) ---")
    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    for day_num, day_name in enumerate(day_names):
        day_trades = [t for t in baseline_bt.trades if t.entry_time.weekday() == day_num]
        if day_trades:
            wins = len([t for t in day_trades if t.pnl_dollars > 0])
            total_pnl = sum(t.pnl_dollars for t in day_trades)
            avg_pnl = total_pnl / len(day_trades)
            wr = wins / len(day_trades) * 100
            print(f"  {day_name}: {len(day_trades):4d} trades | WR={wr:5.1f}% | Total P&L=${total_pnl:+10,.0f} | Avg=${avg_pnl:+8,.0f}")


if __name__ == "__main__":
    main()
