"""
DD Timeline Analysis — When and how often does drawdown happen?
===============================================================
Runs baseline v12 backtest and extracts:
  - DD depth over time (full equity curve)
  - Every period where DD > 3%, 5%, 8%, 10%
  - Which strategies have open losing positions during DD events
  - Per-strategy contribution to drawdown periods

Usage:
    cd C:\\Users\\user\\MoneyGlich\\DevAntsa-Lab
    C:/Users/user/miniconda3/envs/tflow/python.exe DevAntsa_Lab/live_trading/dd_timeline_analysis.py
"""

from __future__ import annotations
import os
import sys
import logging
import numpy as np
import pandas as pd
from datetime import timedelta
from collections import defaultdict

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


class DDTrackingBacktest(PortfolioBacktest):
    """Extended backtest that tracks DD events and active positions during DD."""

    def __init__(self, fetcher, strategies):
        super().__init__(fetcher, strategies)
        self.dd_snapshots = []  # (time, dd_pct, active_positions_dict)

    def run(self):
        result = super().run()

        # Build DD timeline from equity curve
        eq = result["equity_curve"]
        eq["peak"] = eq["equity"].cummax()
        eq["dd_pct"] = ((eq["equity"] - eq["peak"]) / eq["peak"] * 100)

        # Find DD episodes (contiguous periods where DD < -1%)
        episodes = []
        in_episode = False
        episode_start = None
        episode_min_dd = 0
        episode_min_time = None

        for _, row in eq.iterrows():
            dd = row["dd_pct"]
            if dd < -1.0 and not in_episode:
                in_episode = True
                episode_start = row["time"]
                episode_min_dd = dd
                episode_min_time = row["time"]
            elif in_episode:
                if dd < episode_min_dd:
                    episode_min_dd = dd
                    episode_min_time = row["time"]
                if dd >= -0.5:  # recovered
                    episodes.append({
                        "start": episode_start,
                        "end": row["time"],
                        "trough_time": episode_min_time,
                        "max_dd": episode_min_dd,
                        "duration_days": (row["time"] - episode_start).days,
                    })
                    in_episode = False

        # If still in episode at end
        if in_episode:
            episodes.append({
                "start": episode_start,
                "end": eq.iloc[-1]["time"],
                "trough_time": episode_min_time,
                "max_dd": episode_min_dd,
                "duration_days": (eq.iloc[-1]["time"] - episode_start).days,
            })

        result["dd_episodes"] = episodes
        result["dd_timeline"] = eq[["time", "equity", "dd_pct"]].copy()

        # Map trades to DD episodes — which strategies were losing during deep DD
        for ep in episodes:
            ep["active_strategies"] = []
            ep["losing_strategies"] = []
            for trade in self.trades:
                # Trade overlaps with episode?
                t_start = trade.entry_time
                t_end = trade.exit_time or eq.iloc[-1]["time"]
                if t_start <= ep["end"] and t_end >= ep["start"]:
                    ep["active_strategies"].append(trade.strategy_name)
                    if trade.pnl_dollars < 0:
                        ep["losing_strategies"].append(
                            f"{trade.strategy_name} ({trade.direction} {trade.asset} ${trade.pnl_dollars:+,.0f})"
                        )

        return result


def main():
    logger.info("Loading data...")
    fetcher = load_data()

    logger.info("Running DD-tracking backtest...")
    bt = DDTrackingBacktest(fetcher, build_strategies(fetcher))
    result = bt.run()

    eq = result["dd_timeline"]
    episodes = result["dd_episodes"]

    # ── DD FREQUENCY TABLE ───────────────────────────────────────────
    print("\n" + "=" * 90)
    print("DD FREQUENCY ANALYSIS — How often does drawdown reach each level?")
    print("=" * 90)

    thresholds = [1, 2, 3, 5, 8, 10, 12]
    for t in thresholds:
        count = sum(1 for ep in episodes if ep["max_dd"] <= -t)
        bars_in_dd = len(eq[eq["dd_pct"] <= -t])
        total_bars = len(eq)
        pct_time = bars_in_dd / total_bars * 100 if total_bars > 0 else 0
        print(f"  DD >= {t:2d}%:  {count:3d} episodes | {bars_in_dd:5d} bars ({pct_time:5.1f}% of time)")

    # ── DD EPISODES (sorted by severity) ─────────────────────────────
    print("\n" + "=" * 90)
    print("TOP 15 DD EPISODES (by severity)")
    print("=" * 90)
    sorted_eps = sorted(episodes, key=lambda x: x["max_dd"])[:15]

    for i, ep in enumerate(sorted_eps, 1):
        print(f"\n  #{i:2d} | DD: {ep['max_dd']:6.2f}% | "
              f"{ep['start'].strftime('%Y-%m-%d')} to {ep['end'].strftime('%Y-%m-%d')} "
              f"({ep['duration_days']}d)")
        print(f"       Trough: {ep['trough_time'].strftime('%Y-%m-%d %H:%M')}")
        if ep["losing_strategies"]:
            # Deduplicate and count
            from collections import Counter
            losers = Counter(ep["losing_strategies"])
            print(f"       Losing trades during episode:")
            for loser, cnt in losers.most_common(5):
                print(f"         - {loser}")
        active_unique = list(set(ep["active_strategies"]))
        print(f"       Active strategies: {', '.join(sorted(active_unique)[:6])}")

    # ── PER-STRATEGY DD CONTRIBUTION ─────────────────────────────────
    print("\n" + "=" * 90)
    print("PER-STRATEGY LOSS CONTRIBUTION (across all DD episodes > 3%)")
    print("=" * 90)

    deep_episodes = [ep for ep in episodes if ep["max_dd"] <= -3]
    strategy_losses = defaultdict(list)

    for trade in bt.trades:
        if trade.pnl_dollars >= 0:
            continue
        for ep in deep_episodes:
            t_end = trade.exit_time or eq.iloc[-1]["time"]
            if trade.entry_time <= ep["end"] and t_end >= ep["start"]:
                strategy_losses[trade.strategy_name].append(trade.pnl_dollars)
                break  # count once per trade

    print(f"\n  {'Strategy':30s} | {'Losing Trades':>13s} | {'Total Loss':>12s} | {'Avg Loss':>10s}")
    print(f"  {'-'*30}-+-{'-'*13}-+-{'-'*12}-+-{'-'*10}")
    for sname in sorted(strategy_losses.keys(), key=lambda s: sum(strategy_losses[s])):
        losses = strategy_losses[sname]
        print(f"  {sname:30s} | {len(losses):13d} | ${sum(losses):11,.0f} | ${np.mean(losses):9,.0f}")

    # ── DD BY YEAR ───────────────────────────────────────────────────
    print("\n" + "=" * 90)
    print("DD EPISODES BY YEAR")
    print("=" * 90)

    eq_copy = eq.copy()
    eq_copy["year"] = eq_copy["time"].dt.year
    for year in sorted(eq_copy["year"].unique()):
        year_data = eq_copy[eq_copy["year"] == year]
        min_dd = year_data["dd_pct"].min()
        bars_below_3 = len(year_data[year_data["dd_pct"] <= -3])
        bars_below_5 = len(year_data[year_data["dd_pct"] <= -5])
        year_eps = [ep for ep in episodes if ep["trough_time"].year == year and ep["max_dd"] <= -3]
        print(f"  {year}: Max DD {min_dd:6.2f}% | {len(year_eps)} episodes >3% | "
              f"{bars_below_3} bars >3% DD | {bars_below_5} bars >5% DD")

    # ── LONGEST DD RECOVERY TIMES ────────────────────────────────────
    print("\n" + "=" * 90)
    print("LONGEST RECOVERY TIMES (DD episodes > 3%)")
    print("=" * 90)

    long_eps = sorted([ep for ep in episodes if ep["max_dd"] <= -3],
                      key=lambda x: -x["duration_days"])[:10]
    for ep in long_eps:
        print(f"  {ep['duration_days']:3d} days | DD: {ep['max_dd']:6.2f}% | "
              f"{ep['start'].strftime('%Y-%m-%d')} to {ep['end'].strftime('%Y-%m-%d')}")

    print("\n" + "=" * 90)
    print(f"Total DD episodes: {len(episodes)} | Episodes > 3%: {len(deep_episodes)} | "
          f"Episodes > 5%: {sum(1 for e in episodes if e['max_dd'] <= -5)} | "
          f"Episodes > 10%: {sum(1 for e in episodes if e['max_dd'] <= -10)}")
    print("=" * 90)


if __name__ == "__main__":
    main()
