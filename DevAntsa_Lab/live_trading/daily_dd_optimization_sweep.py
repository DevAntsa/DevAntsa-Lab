"""
Daily DD Protection Optimization Sweep
=======================================
Tests intraday risk management techniques that protect against CFT's -5% daily DD limit.

Discovery: Tightening DD_ACTION_CLOSE_ALL from -4% to -3% improved returns by +11%.
This sweep explores further optimizations on the daily DD protection axis.

Techniques tested:
  1. Baseline: -3% close-all (current production)
  2. Graduated close-all: close worst position at -1.5%, next at -2%, all at -3%
  3. Per-strategy daily cap: disable strategy if it loses >X% in a day
  4. Combined: graduated + per-strategy cap
  5. Threshold sweep: find optimal close-all level (2.0% to 4.0% in 0.25% steps)

Usage:
    cd C:\\Users\\user\\MoneyGlich\\DevAntsa-Lab
    C:/Users/user/miniconda3/envs/tflow/python.exe DevAntsa_Lab/live_trading/daily_dd_optimization_sweep.py
"""

from __future__ import annotations
import os
import sys
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Set, Tuple
from collections import defaultdict
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

handler = logging.StreamHandler(stream=sys.stderr)
handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[handler])
logging.getLogger("DevAntsa_Lab.live_trading.strategies_v11").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

from DevAntsa_Lab.live_trading.portfolio_backtest_v12 import (
    PortfolioBacktest, CSVDataFetcher, TradeRecord, load_data,
    STARTING_EQUITY, COMMISSION_PCT, GLOBAL_RISK_SCALE,
    STRATEGY_RISK_SCALE,
)
from DevAntsa_Lab.live_trading.portfolio_academic_sweep import build_strategies
from DevAntsa_Lab.live_trading.strategies.base import Signal
from DevAntsa_Lab.live_trading.config import STRATEGY_RISK_OVERRIDES


# ---------------------------------------------------------------------------
# Base: Daily DD-Aware Backtest
# ---------------------------------------------------------------------------
class DailyDDBacktest(PortfolioBacktest):
    """Extended backtest with intraday DD tracking and daily protection mechanisms.

    Tracks:
      - Daily starting equity (reset at 00:00 UTC)
      - Intraday mark-to-market equity at each tick
      - Per-strategy intraday P&L
      - Daily close-all events
    """

    def __init__(self, fetcher, strategies,
                 close_all_pct: float = 0.03,
                 halt_entries_pct: float = 0.025):
        super().__init__(fetcher, strategies)
        self.close_all_pct = close_all_pct
        self.halt_entries_pct = halt_entries_pct
        self._daily_start_equity: float = float(STARTING_EQUITY)
        self._current_date: Optional[object] = None
        self._entries_halted: bool = False
        self._close_all_events: int = 0
        self._halt_events: int = 0
        self._daily_close_all_triggered: bool = False

    def _get_intraday_dd(self) -> float:
        """Current intraday drawdown as positive decimal."""
        if self._daily_start_equity <= 0:
            return 0.0
        mtm = self._mark_to_market()
        current_total = self.equity + mtm
        dd = (self._daily_start_equity - current_total) / self._daily_start_equity
        return max(dd, 0.0)

    def _get_per_position_intraday_pnl(self) -> List[Tuple[str, float, float]]:
        """Return list of (strategy_name, unrealized_pnl, pnl_as_pct_of_equity)
        sorted by P&L ascending (worst first)."""
        results = []
        for sname, trade in self.active_trades.items():
            strategy = self._get_strategy(sname)
            if strategy is None:
                continue
            df = self.fetcher.get_ohlcv(trade.asset, strategy.timeframe, limit=1)
            if df is None or len(df) == 0:
                continue
            current_price = df.iloc[-1]["Close"]
            if trade.direction == "LONG":
                upnl = trade.notional * (current_price - trade.entry_price) / trade.entry_price
            else:
                upnl = trade.notional * (trade.entry_price - current_price) / trade.entry_price
            upnl += trade.partial_pnl
            pnl_pct = upnl / self._daily_start_equity if self._daily_start_equity > 0 else 0
            results.append((sname, upnl, pnl_pct))
        return sorted(results, key=lambda x: x[1])

    def _force_close_strategy(self, now: datetime, strategy_name: str, reason: str) -> None:
        """Force close a specific strategy's position."""
        trade = self.active_trades.get(strategy_name)
        if trade is None:
            return
        pos = self.pm.get_position_for_strategy(strategy_name)
        if pos is None:
            return

        strategy = self._get_strategy(strategy_name)
        if strategy is None:
            return
        df = self.fetcher.get_ohlcv(trade.asset, strategy.timeframe, limit=1)
        if df is None or len(df) == 0:
            return

        last_close = df.iloc[-1]["Close"]
        if trade.direction == "LONG":
            pnl = trade.notional * (last_close - trade.entry_price) / trade.entry_price
        else:
            pnl = trade.notional * (trade.entry_price - last_close) / trade.entry_price
        pnl -= trade.notional * COMMISSION_PCT
        total_pnl = pnl + trade.partial_pnl

        trade.exit_time = now
        trade.exit_price = last_close
        trade.bars_held = pos.bars_held
        trade.exit_reason = reason
        trade.pnl_dollars = total_pnl
        trade.pnl_pct = total_pnl / self.equity * 100

        self.equity += pnl
        self.peak_equity = max(self.peak_equity, self.equity)
        self.trades.append(trade)
        del self.active_trades[strategy_name]
        self.pm.remove_position(pos.asset, pos.strategy_name)

    def _force_close_all(self, now: datetime, reason: str) -> None:
        """Close all open positions."""
        for sname in list(self.active_trades.keys()):
            self._force_close_strategy(now, sname, reason)

    def _check_daily_reset(self, now: datetime) -> None:
        """Reset daily tracking at 00:00 UTC."""
        current_date = now.date()
        if self._current_date is None or current_date != self._current_date:
            mtm = self._mark_to_market()
            self._daily_start_equity = self.equity + mtm
            self._current_date = current_date
            self._entries_halted = False
            self._daily_close_all_triggered = False

    def _check_daily_dd_protection(self, now: datetime) -> None:
        """Check and enforce daily DD limits. Override in subclasses for custom behavior."""
        if self._daily_close_all_triggered:
            return

        intraday_dd = self._get_intraday_dd()

        if intraday_dd >= self.close_all_pct:
            self._force_close_all(now, "DAILY_DD_CLOSE_ALL")
            self._close_all_events += 1
            self._daily_close_all_triggered = True
            self._entries_halted = True

        elif intraday_dd >= self.halt_entries_pct:
            if not self._entries_halted:
                self._halt_events += 1
                self._entries_halted = True

    def run(self) -> dict:
        date_min, date_max = self.fetcher.get_date_range()
        warmup = timedelta(hours=4 * 300)
        start = date_min + warmup
        start = start.replace(minute=0, second=0, microsecond=0)

        tick_td = timedelta(hours=4)
        current = start
        total_ticks = int((date_max - start).total_seconds() / 14400) + 1
        log_every = max(total_ticks // 20, 1)
        tick_count = 0

        logger.info("Backtest start: %s | end: %s | ~%d ticks", start, date_max, total_ticks)
        logger.info("Starting equity: $%.0f", self.equity)

        while current <= date_max:
            self.fetcher.current_time = current

            # Daily reset check
            self._check_daily_reset(current)

            eligible = self._get_eligible(current)
            if eligible:
                self.pm.increment_bars_held(eligible)
                self._process_exits(current, eligible)

                # Check daily DD protection AFTER exits but BEFORE entries
                self._check_daily_dd_protection(current)

                # Only process entries if not halted
                if not self._entries_halted:
                    self._process_entries(current, eligible)

            # Record equity
            epoch = int(current.timestamp())
            if epoch % 14400 == 0:
                mtm = self._mark_to_market()
                self.equity_curve.append({
                    "time": current,
                    "equity": self.equity + mtm,
                    "positions": len(self.pm.positions),
                })

            tick_count += 1
            if tick_count % log_every == 0:
                pct = tick_count / total_ticks * 100
                mtm = self._mark_to_market()
                logger.info(
                    "Progress: %.0f%% | %s | equity=$%.0f | positions=%d | trades=%d",
                    pct, current.strftime("%Y-%m-%d"), float(self.equity + mtm),
                    len(self.pm.positions), len(self.trades),
                )

            current += tick_td

        # Close remaining
        for sname, trade in list(self.active_trades.items()):
            self._force_close(current - tick_td, trade)

        result = self._compute_metrics()
        result["close_all_events"] = self._close_all_events
        result["halt_events"] = self._halt_events
        return result


# ---------------------------------------------------------------------------
# Technique 2: Graduated Close-All
# ---------------------------------------------------------------------------
class GraduatedCloseBacktest(DailyDDBacktest):
    """Close positions gradually as daily DD deepens instead of all-at-once.

    Stage 1: At -tier1_pct, close the worst-performing position
    Stage 2: At -tier2_pct, close next worst
    Stage 3: At -close_all_pct, close everything remaining
    """

    def __init__(self, fetcher, strategies,
                 tier1_pct: float = 0.015,
                 tier2_pct: float = 0.02,
                 close_all_pct: float = 0.03):
        super().__init__(fetcher, strategies, close_all_pct=close_all_pct)
        self.tier1_pct = tier1_pct
        self.tier2_pct = tier2_pct
        self._tier1_closed = False
        self._tier2_closed = False
        self._graduated_closes: int = 0

    def _check_daily_reset(self, now: datetime) -> None:
        super()._check_daily_reset(now)
        current_date = now.date()
        if self._current_date == current_date:
            pass  # already reset by super
        # Reset tier flags on new day (handled by re-init through super's date check)

    def _check_daily_dd_protection(self, now: datetime) -> None:
        if self._daily_close_all_triggered:
            return

        intraday_dd = self._get_intraday_dd()
        positions_pnl = self._get_per_position_intraday_pnl()

        if intraday_dd >= self.close_all_pct:
            self._force_close_all(now, "DAILY_DD_CLOSE_ALL")
            self._close_all_events += 1
            self._daily_close_all_triggered = True
            self._entries_halted = True

        elif intraday_dd >= self.tier2_pct and not self._tier2_closed:
            # Close worst losing position
            if positions_pnl and positions_pnl[0][1] < 0:
                self._force_close_strategy(now, positions_pnl[0][0], "DAILY_DD_TIER2")
                self._tier2_closed = True
                self._graduated_closes += 1
            self._entries_halted = True

        elif intraday_dd >= self.tier1_pct and not self._tier1_closed:
            # Close worst losing position
            if positions_pnl and positions_pnl[0][1] < 0:
                self._force_close_strategy(now, positions_pnl[0][0], "DAILY_DD_TIER1")
                self._tier1_closed = True
                self._graduated_closes += 1
            self._entries_halted = True

        elif intraday_dd >= self.halt_entries_pct:
            if not self._entries_halted:
                self._halt_events += 1
                self._entries_halted = True

    def _check_daily_reset(self, now: datetime) -> None:
        current_date = now.date()
        if self._current_date is None or current_date != self._current_date:
            mtm = self._mark_to_market()
            self._daily_start_equity = self.equity + mtm
            self._current_date = current_date
            self._entries_halted = False
            self._daily_close_all_triggered = False
            self._tier1_closed = False
            self._tier2_closed = False

    def run(self):
        result = super().run()
        result["graduated_closes"] = self._graduated_closes
        return result


# ---------------------------------------------------------------------------
# Technique 3: Per-Strategy Daily Loss Cap
# ---------------------------------------------------------------------------
class PerStrategyCapBacktest(DailyDDBacktest):
    """If any single strategy loses more than X% of equity in one day,
    close just that strategy. Prevents one rogue strategy from dragging portfolio."""

    def __init__(self, fetcher, strategies,
                 per_strategy_cap_pct: float = 0.015,
                 close_all_pct: float = 0.03):
        super().__init__(fetcher, strategies, close_all_pct=close_all_pct)
        self.per_strategy_cap_pct = per_strategy_cap_pct
        self._strategy_daily_closes: int = 0
        self._disabled_today: set = set()

    def _check_daily_reset(self, now: datetime) -> None:
        current_date = now.date()
        if self._current_date is None or current_date != self._current_date:
            mtm = self._mark_to_market()
            self._daily_start_equity = self.equity + mtm
            self._current_date = current_date
            self._entries_halted = False
            self._daily_close_all_triggered = False
            self._disabled_today = set()

    def _check_daily_dd_protection(self, now: datetime) -> None:
        if self._daily_close_all_triggered:
            return

        # First check per-strategy caps
        positions_pnl = self._get_per_position_intraday_pnl()
        for sname, upnl, pnl_pct in positions_pnl:
            if sname in self._disabled_today:
                continue
            if pnl_pct < -self.per_strategy_cap_pct:
                self._force_close_strategy(now, sname, "DAILY_STRATEGY_CAP")
                self._disabled_today.add(sname)
                self._strategy_daily_closes += 1

        # Then check portfolio-level close-all
        intraday_dd = self._get_intraday_dd()
        if intraday_dd >= self.close_all_pct:
            self._force_close_all(now, "DAILY_DD_CLOSE_ALL")
            self._close_all_events += 1
            self._daily_close_all_triggered = True
            self._entries_halted = True
        elif intraday_dd >= self.halt_entries_pct:
            if not self._entries_halted:
                self._halt_events += 1
                self._entries_halted = True

    def run(self):
        result = super().run()
        result["strategy_daily_closes"] = self._strategy_daily_closes
        return result


# ---------------------------------------------------------------------------
# Technique 4: Combined (Graduated + Per-Strategy Cap)
# ---------------------------------------------------------------------------
class CombinedDailyProtection(DailyDDBacktest):
    """Best of both: per-strategy cap catches individual bleeders,
    graduated tiers handle correlated losses, close-all is the final backstop."""

    def __init__(self, fetcher, strategies,
                 per_strategy_cap_pct: float = 0.015,
                 tier1_pct: float = 0.015,
                 tier2_pct: float = 0.02,
                 close_all_pct: float = 0.03):
        super().__init__(fetcher, strategies, close_all_pct=close_all_pct)
        self.per_strategy_cap_pct = per_strategy_cap_pct
        self.tier1_pct = tier1_pct
        self.tier2_pct = tier2_pct
        self._tier1_closed = False
        self._tier2_closed = False
        self._graduated_closes: int = 0
        self._strategy_daily_closes: int = 0
        self._disabled_today: set = set()

    def _check_daily_reset(self, now: datetime) -> None:
        current_date = now.date()
        if self._current_date is None or current_date != self._current_date:
            mtm = self._mark_to_market()
            self._daily_start_equity = self.equity + mtm
            self._current_date = current_date
            self._entries_halted = False
            self._daily_close_all_triggered = False
            self._tier1_closed = False
            self._tier2_closed = False
            self._disabled_today = set()

    def _check_daily_dd_protection(self, now: datetime) -> None:
        if self._daily_close_all_triggered:
            return

        # Per-strategy caps first (surgical)
        positions_pnl = self._get_per_position_intraday_pnl()
        for sname, upnl, pnl_pct in positions_pnl:
            if sname in self._disabled_today:
                continue
            if pnl_pct < -self.per_strategy_cap_pct:
                self._force_close_strategy(now, sname, "DAILY_STRATEGY_CAP")
                self._disabled_today.add(sname)
                self._strategy_daily_closes += 1

        # Refresh after potential closes
        intraday_dd = self._get_intraday_dd()
        positions_pnl = self._get_per_position_intraday_pnl()

        if intraday_dd >= self.close_all_pct:
            self._force_close_all(now, "DAILY_DD_CLOSE_ALL")
            self._close_all_events += 1
            self._daily_close_all_triggered = True
            self._entries_halted = True

        elif intraday_dd >= self.tier2_pct and not self._tier2_closed:
            if positions_pnl and positions_pnl[0][1] < 0:
                sname = positions_pnl[0][0]
                if sname not in self._disabled_today:
                    self._force_close_strategy(now, sname, "DAILY_DD_TIER2")
                    self._disabled_today.add(sname)
                    self._tier2_closed = True
                    self._graduated_closes += 1
            self._entries_halted = True

        elif intraday_dd >= self.tier1_pct and not self._tier1_closed:
            if positions_pnl and positions_pnl[0][1] < 0:
                sname = positions_pnl[0][0]
                if sname not in self._disabled_today:
                    self._force_close_strategy(now, sname, "DAILY_DD_TIER1")
                    self._disabled_today.add(sname)
                    self._tier1_closed = True
                    self._graduated_closes += 1
            self._entries_halted = True

        elif intraday_dd >= self.halt_entries_pct:
            if not self._entries_halted:
                self._halt_events += 1
                self._entries_halted = True

    def run(self):
        result = super().run()
        result["graduated_closes"] = self._graduated_closes
        result["strategy_daily_closes"] = self._strategy_daily_closes
        return result


# ---------------------------------------------------------------------------
# Run Sweep
# ---------------------------------------------------------------------------
def format_result(name: str, r: dict) -> str:
    extras = ""
    if "close_all_events" in r:
        extras += f" | CloseAll={r['close_all_events']}"
    if "graduated_closes" in r:
        extras += f" | Grad={r['graduated_closes']}"
    if "strategy_daily_closes" in r:
        extras += f" | StratCap={r['strategy_daily_closes']}"
    if "halt_events" in r:
        extras += f" | Halts={r['halt_events']}"
    return (
        f"  {name:45s} | S={r['sharpe']:5.2f} | "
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

    # ── 0. BASELINE (no daily DD protection in backtest) ─────────────
    logger.info("=" * 70)
    logger.info("RUN 0: BASELINE v12 (no intraday DD protection)")
    bt = PortfolioBacktest(fetcher, build_strategies(fetcher))
    results["BASELINE (no daily prot)"] = bt.run()
    logger.info(format_result("BASELINE", results["BASELINE (no daily prot)"]))

    # ── 1. Simple close-all at different thresholds ──────────────────
    for pct in [0.04, 0.035, 0.03, 0.025, 0.02]:
        name = f"CloseAll at -{pct*100:.1f}%"
        logger.info("=" * 70)
        logger.info("RUN: %s", name)
        halt = pct - 0.005  # halt entries 0.5% before close-all
        bt = DailyDDBacktest(fetcher, build_strategies(fetcher),
                             close_all_pct=pct, halt_entries_pct=halt)
        results[name] = bt.run()
        logger.info(format_result(name, results[name]))

    # ── 2. Graduated close-all ───────────────────────────────────────
    grad_configs = [
        ("Graduated 1.5/2.0/3.0%", 0.015, 0.020, 0.030),
        ("Graduated 1.5/2.0/2.5%", 0.015, 0.020, 0.025),
        ("Graduated 1.0/1.5/2.5%", 0.010, 0.015, 0.025),
    ]
    for name, t1, t2, ca in grad_configs:
        logger.info("=" * 70)
        logger.info("RUN: %s", name)
        bt = GraduatedCloseBacktest(fetcher, build_strategies(fetcher),
                                     tier1_pct=t1, tier2_pct=t2, close_all_pct=ca)
        results[name] = bt.run()
        logger.info(format_result(name, results[name]))

    # ── 3. Per-strategy daily cap ────────────────────────────────────
    for cap in [0.02, 0.015, 0.01]:
        name = f"StratCap -{cap*100:.1f}% + CloseAll -3%"
        logger.info("=" * 70)
        logger.info("RUN: %s", name)
        bt = PerStrategyCapBacktest(fetcher, build_strategies(fetcher),
                                     per_strategy_cap_pct=cap, close_all_pct=0.03)
        results[name] = bt.run()
        logger.info(format_result(name, results[name]))

    # ── 4. Combined best configs ─────────────────────────────────────
    combined_configs = [
        ("Combined 1.5%cap + Grad 1.5/2.0/3.0%", 0.015, 0.015, 0.020, 0.030),
        ("Combined 1.5%cap + Grad 1.5/2.0/2.5%", 0.015, 0.015, 0.020, 0.025),
        ("Combined 1.0%cap + Grad 1.0/1.5/2.5%", 0.010, 0.010, 0.015, 0.025),
    ]
    for name, scap, t1, t2, ca in combined_configs:
        logger.info("=" * 70)
        logger.info("RUN: %s", name)
        bt = CombinedDailyProtection(fetcher, build_strategies(fetcher),
                                      per_strategy_cap_pct=scap,
                                      tier1_pct=t1, tier2_pct=t2, close_all_pct=ca)
        results[name] = bt.run()
        logger.info(format_result(name, results[name]))

    # ── SUMMARY TABLE ────────────────────────────────────────────────
    print("\n" + "=" * 130)
    print("DAILY DD OPTIMIZATION SWEEP — RESULTS")
    print("=" * 130)
    print(f"  {'Configuration':45s} | {'Sharpe':>5s} | {'Return':>9s} | {'Max DD':>7s} | {'Trades':>6s} | {'WR':>5s} | {'PF':>5s} | Details")
    print("-" * 130)
    for name, r in results.items():
        print(format_result(name, r))
    print("=" * 130)

    # ── WORST DAILY LOSS COMPARISON ──────────────────────────────────
    print("\n--- Worst Daily Loss per Config ---")
    for name, r in results.items():
        eq = r.get("equity_curve")
        if eq is None or len(eq) == 0:
            continue
        eq_df = eq if isinstance(eq, pd.DataFrame) else pd.DataFrame(eq)
        eq_df["date"] = eq_df["time"].dt.date
        daily = eq_df.groupby("date")["equity"].last().reset_index()
        daily["prev"] = daily["equity"].shift(1)
        daily["daily_ret"] = (daily["equity"] - daily["prev"]) / daily["prev"]
        worst = daily["daily_ret"].min()
        days_over_3 = len(daily[daily["daily_ret"] < -0.03])
        days_over_5 = len(daily[daily["daily_ret"] < -0.05])
        print(f"  {name:45s} | Worst day: {worst*100:+5.2f}% | Days >3%: {days_over_3} | Days >5%: {days_over_5}")

    # ── YEARLY P&L for top configs ───────────────────────────────────
    print("\n--- Yearly P&L (Top Configs) ---")
    baseline_yearly = results["BASELINE (no daily prot)"].get("yearly_pnl", {})
    top_configs = ["CloseAll at -3.0%", "Graduated 1.5/2.0/3.0%",
                   "StratCap -1.5% + CloseAll -3%", "Combined 1.5%cap + Grad 1.5/2.0/3.0%"]
    for year in sorted(baseline_yearly.keys()):
        line = f"  {year}: Baseline ${baseline_yearly[year]:+,.0f}"
        for cfg in top_configs:
            if cfg in results:
                yr_pnl = results[cfg].get("yearly_pnl", {})
                if year in yr_pnl:
                    diff = yr_pnl[year] - baseline_yearly[year]
                    line += f" | {cfg[:20]} ${yr_pnl[year]:+,.0f} ({diff:+,.0f})"
        print(line)


if __name__ == "__main__":
    main()
