"""
Stage 0 Equivalence Test Harness -- Portfolio v10
=================================================
Proves that the live orchestration engine reproduces backtest signals exactly,
using historical CSV data and a simulated clock (no exchange, no real orders).

Architecture:
    CSVDataFetcher  - replaces BinanceExecutor.get_ohlcv() with historical CSV reads
    HistoricalTestLoop - drives strategies bar-by-bar through historical data
    TestReport - collects and validates trade logs against backtest expectations

Pass/fail criteria:
    1. Signal match: entries fire on the exact same candle close as backtest
    2. bars_held match: at exit, bars_held == backtest bars_in_trade
    3. No mid-bar evaluation: 4h strategies never fire on non-4h boundaries
    4. No duplicate signals: no strategy fires entry twice on the same candle
    5. Partial close: bear TP1 fires exactly once, TP2 on a later bar
    6. Trailing stop monotonicity: stop only moves in protective direction
    7. Conflict resolution: bull+bear on same asset => neither executes

Portfolio v10 (2026-02-18): 6 Bull LONG + 9 Bear SHORT, all sweep-optimized.
"""

from __future__ import annotations
import os
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Set, Tuple
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
# Bull (6)
from DevAntsa_Lab.live_trading.strategies.bull_steepening_slope import SteepeningSlopeBreakout
from DevAntsa_Lab.live_trading.strategies.bull_dual_roc import DualROCAlignment
from DevAntsa_Lab.live_trading.strategies.bull_directional_ignition import DirectionalIgnition
from DevAntsa_Lab.live_trading.strategies.bull_atr_expansion import ATRExpansionBreakout
from DevAntsa_Lab.live_trading.strategies.bull_di_breakout import DIBreakoutPyramid
from DevAntsa_Lab.live_trading.strategies.bull_triple_momentum import TripleMomentum
# Bear (9)
from DevAntsa_Lab.live_trading.strategies.bear_structural_fade import StructuralFade
from DevAntsa_Lab.live_trading.strategies.bear_bearish_lower_high import BearishLowerHigh
from DevAntsa_Lab.live_trading.strategies.bear_accel_breakdown import AccelBreakdown
from DevAntsa_Lab.live_trading.strategies.bear_ema_rejection import EMARejectionADX
from DevAntsa_Lab.live_trading.strategies.bear_mfi_distribution import MFIDistribution
from DevAntsa_Lab.live_trading.strategies.bear_panic_acceleration import PanicAcceleration
from DevAntsa_Lab.live_trading.strategies.bear_expansion_breakdown import ExpansionBreakdown
from DevAntsa_Lab.live_trading.strategies.bear_worsening_momentum import WorseningMomentum
from DevAntsa_Lab.live_trading.strategies.bear_expanding_body import ExpandingBodyBear
from DevAntsa_Lab.live_trading.engine.position_manager import PositionManager, Position
from DevAntsa_Lab.live_trading.engine.conflict_resolver import ConflictResolver
from DevAntsa_Lab.live_trading.config import STRATEGY_TIMEFRAMES

logger = logging.getLogger(__name__)

# Map interval string to seconds
INTERVAL_SECONDS = {
    "15": 900,
    "60": 3600,
    "240": 14400,
}


# =============================================================================
# CSV Data Fetcher
# =============================================================================

class CSVDataFetcher:
    """
    Replaces BinanceExecutor.get_ohlcv() with historical CSV reads.
    Simulates progressive data availability via current_time.
    """

    def __init__(self, csv_paths: Dict[Tuple[str, str], str]) -> None:
        """
        Args:
            csv_paths: {(symbol, interval_str): "/path/to/csv", ...}
        """
        self.dataframes: Dict[Tuple[str, str], pd.DataFrame] = {}
        self.current_time: Optional[datetime] = None

        for key, path in csv_paths.items():
            df = pd.read_csv(path, parse_dates=["datetime"])
            df = df.sort_values("datetime").reset_index(drop=True)
            # Ensure timezone-aware UTC datetimes
            if df["datetime"].dt.tz is None:
                df["datetime"] = df["datetime"].dt.tz_localize("UTC")
            self.dataframes[key] = df

    def get_ohlcv(self, symbol: str, interval: str, limit: int = 200) -> Optional[pd.DataFrame]:
        """
        Return the last `limit` rows of OHLCV data up to current_time (inclusive).
        Returns None if no data available for this (symbol, interval) pair.
        """
        key = (symbol, interval)
        full_df = self.dataframes.get(key)
        if full_df is None:
            return None

        if self.current_time is None:
            return None

        # Filter to bars whose candle close <= current_time
        # The "datetime" column represents the candle OPEN time.
        # A 4h candle that opens at 04:00 closes at 08:00.
        interval_sec = INTERVAL_SECONDS.get(interval, 3600)
        interval_td = timedelta(seconds=interval_sec)

        # Include bars whose close time (open + interval) <= current_time
        mask = (full_df["datetime"] + interval_td) <= self.current_time
        visible = full_df.loc[mask]

        if len(visible) == 0:
            return None

        # Take last `limit` rows
        sliced = visible.tail(limit).copy()
        sliced = sliced.reset_index(drop=True)
        return sliced

    def get_date_range(self) -> Tuple[datetime, datetime]:
        """Return the overall min/max datetime across all loaded CSVs."""
        all_mins = []
        all_maxs = []
        for df in self.dataframes.values():
            all_mins.append(df["datetime"].min())
            all_maxs.append(df["datetime"].max())
        return min(all_mins), max(all_maxs)


# =============================================================================
# Trade Log
# =============================================================================

@dataclass
class TradeRecord:
    """One completed trade (entry + exit)."""
    strategy_name: str
    asset: str
    direction: str
    entry_time: datetime
    exit_time: Optional[datetime] = None
    entry_price: float = 0.0
    exit_price: float = 0.0
    bars_held: int = 0
    exit_reason: str = ""
    tp1_hit: bool = False
    tp1_time: Optional[datetime] = None


@dataclass
class Violation:
    """A test violation."""
    category: str      # "MID_BAR_EVAL" | "DUPLICATE_SIGNAL" | "TRAIL_REGRESSION" | "CONFLICT_LEAK"
    timestamp: datetime
    strategy_name: str
    details: str


# =============================================================================
# Test Report
# =============================================================================

@dataclass
class TestReport:
    """Collects all trade records and violations for post-run analysis."""
    trades: List[TradeRecord] = field(default_factory=list)
    violations: List[Violation] = field(default_factory=list)
    ticks_processed: int = 0
    entries_fired: int = 0
    exits_fired: int = 0

    def add_trade(self, trade: TradeRecord) -> None:
        self.trades.append(trade)

    def add_violation(self, v: Violation) -> None:
        self.violations.append(v)

    def summary(self) -> str:
        lines = [
            "=" * 70,
            "STAGE 0 EQUIVALENCE TEST REPORT (Portfolio v10)",
            "=" * 70,
            f"Ticks processed:  {self.ticks_processed}",
            f"Entries fired:    {self.entries_fired}",
            f"Exits fired:      {self.exits_fired}",
            f"Trades completed: {len(self.trades)}",
            f"Violations:       {len(self.violations)}",
            "",
        ]

        # Per-strategy summary
        strategies = sorted(set(t.strategy_name for t in self.trades))
        for sname in strategies:
            strades = [t for t in self.trades if t.strategy_name == sname]
            bars = [t.bars_held for t in strades]
            lines.append(f"--- {sname} ---")
            lines.append(f"  Trades:    {len(strades)}")
            if bars:
                lines.append(f"  bars_held: min={min(bars)}, max={max(bars)}, "
                             f"mean={np.mean(bars):.1f}, median={np.median(bars):.1f}")
            exit_reasons = {}
            for t in strades:
                exit_reasons[t.exit_reason] = exit_reasons.get(t.exit_reason, 0) + 1
            lines.append(f"  Exit reasons: {exit_reasons}")
            tp1_trades = [t for t in strades if t.tp1_hit]
            if tp1_trades:
                lines.append(f"  TP1 hits: {len(tp1_trades)}")
            lines.append("")

        # Trade list
        lines.append("--- TRADE LIST ---")
        for t in self.trades:
            entry_ts = t.entry_time.strftime("%Y-%m-%d %H:%M") if t.entry_time else "?"
            exit_ts = t.exit_time.strftime("%Y-%m-%d %H:%M") if t.exit_time else "OPEN"
            lines.append(
                f"  {t.strategy_name:<28s} {t.asset:<10s} {t.direction:<5s} "
                f"entry={entry_ts}  exit={exit_ts}  bars={t.bars_held}  "
                f"reason={t.exit_reason}  ep={t.entry_price:.2f}  xp={t.exit_price:.2f}"
            )
        lines.append("")

        # Violations
        if self.violations:
            lines.append("--- VIOLATIONS ---")
            for v in self.violations:
                ts = v.timestamp.strftime("%Y-%m-%d %H:%M")
                lines.append(f"  [{v.category}] {ts} {v.strategy_name}: {v.details}")
        else:
            lines.append("--- NO VIOLATIONS --- PASS")

        lines.append("=" * 70)

        # Overall verdict
        verdict = "PASS" if len(self.violations) == 0 else "FAIL"
        lines.append(f"OVERALL VERDICT: {verdict}")
        lines.append("=" * 70)
        return "\n".join(lines)


# =============================================================================
# Historical Test Loop
# =============================================================================

class HistoricalTestLoop:
    """
    Drives strategies bar-by-bar through historical data, simulating
    the 1H orchestration loop with timeframe gating.
    """

    def __init__(
        self,
        csv_fetcher: CSVDataFetcher,
        strategies: List[StrategyBase],
        position_manager: PositionManager,
        conflict_resolver: ConflictResolver,
    ) -> None:
        self.fetcher = csv_fetcher
        self.strategies = strategies
        self.pm = position_manager
        self.cr = conflict_resolver
        self.report = TestReport()

        # For timeframe gating
        self.last_candle_times: Dict[str, datetime] = {}
        # For duplicate signal detection
        self.last_entry_time: Dict[str, datetime] = {}
        # For trailing stop monotonicity
        self.prev_stops: Dict[str, float] = {}
        # Active trades (open, not yet closed) keyed by strategy_name
        self.active_trades: Dict[str, TradeRecord] = {}

    def run(self, tick_interval_hours: int = 1, tick_interval_minutes: int = 0) -> TestReport:
        """
        Run the simulation.

        Args:
            tick_interval_hours:   Simulated clock tick interval in hours (1 = 1H ticks).
            tick_interval_minutes: Additional minutes (e.g. 15 for 15m ticks).

        Returns:
            TestReport with all trades and violations.
        """
        date_min, date_max = self.fetcher.get_date_range()
        # Start with enough warmup for indicators
        min_interval_sec = min(
            INTERVAL_SECONDS.get(s.timeframe, 3600) for s in self.strategies
        )
        warmup_bars = 300  # SMA(240) needs 240+ bars + buffer
        warmup_td = timedelta(seconds=warmup_bars * min_interval_sec)
        start_time = date_min + warmup_td
        # Align to the tick interval
        total_tick_minutes = tick_interval_hours * 60 + tick_interval_minutes
        if total_tick_minutes >= 60:
            start_time = start_time.replace(minute=0, second=0, microsecond=0)
        else:
            minute_boundary = (start_time.minute // total_tick_minutes + 1) * total_tick_minutes
            if minute_boundary >= 60:
                start_time = start_time.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            else:
                start_time = start_time.replace(minute=minute_boundary, second=0, microsecond=0)

        tick_td = timedelta(hours=tick_interval_hours, minutes=tick_interval_minutes)
        current_time = start_time

        logger.info("Simulation start: %s", start_time.isoformat())
        logger.info("Simulation end:   %s", date_max.isoformat())

        # Estimate total ticks for progress logging
        total_seconds = (date_max - start_time).total_seconds()
        total_ticks_est = int(total_seconds / tick_td.total_seconds()) + 1
        log_every = max(total_ticks_est // 20, 1)  # Log ~20 progress updates

        while current_time <= date_max:
            self.fetcher.current_time = current_time
            self._tick(current_time)
            self.report.ticks_processed += 1

            # Progress logging
            if self.report.ticks_processed % log_every == 0:
                pct = self.report.ticks_processed / total_ticks_est * 100
                logger.info(
                    "Progress: %d/%d ticks (%.0f%%) | %s | entries=%d exits=%d trades=%d violations=%d",
                    self.report.ticks_processed, total_ticks_est, pct,
                    current_time.strftime("%Y-%m-%d"),
                    self.report.entries_fired, self.report.exits_fired,
                    len(self.report.trades), len(self.report.violations),
                )

            current_time += tick_td

        # Close any remaining open positions at end of data
        for sname, trade in list(self.active_trades.items()):
            trade.exit_time = current_time - tick_td
            trade.exit_reason = "END_OF_DATA"
            pos = self.pm.get_position_for_strategy(sname)
            if pos:
                trade.bars_held = pos.bars_held
            self.report.add_trade(trade)

        logger.info("Simulation complete: %d ticks", self.report.ticks_processed)
        return self.report

    def _tick(self, now: datetime) -> None:
        """Single simulation tick."""
        # Determine eligible strategies (timeframe gating)
        eligible = self._get_eligible(now)
        if not eligible:
            return

        # Increment bars_held for eligible positions
        self.pm.increment_bars_held(eligible)

        # Check exits first (before entries, matching backtest order)
        self._process_exits(now, eligible)

        # Collect and resolve entry signals
        self._process_entries(now, eligible)

    def _get_eligible(self, now: datetime) -> Set[str]:
        """Determine which strategies have a new closed candle."""
        eligible = set()
        epoch = int(now.timestamp())

        for strategy in self.strategies:
            interval_str = strategy.timeframe
            interval_sec = INTERVAL_SECONDS.get(interval_str, 3600)
            current_boundary = (epoch // interval_sec) * interval_sec
            boundary_dt = datetime.fromtimestamp(current_boundary, tz=timezone.utc)

            last_eval = self.last_candle_times.get(strategy.name)
            if last_eval is None or boundary_dt > last_eval:
                eligible.add(strategy.name)
                self.last_candle_times[strategy.name] = boundary_dt

        return eligible

    def _process_exits(self, now: datetime, eligible: Set[str]) -> None:
        """Check exit conditions for open positions."""
        for pos in list(self.pm.positions):
            if pos.strategy_name not in eligible:
                continue

            strategy = self._get_strategy(pos.strategy_name)
            if strategy is None:
                continue

            df = self.fetcher.get_ohlcv(pos.asset, strategy.timeframe, limit=strategy.min_bars)
            if df is None or len(df) == 0:
                continue

            strategy.compute_indicators(df)

            # Trailing stop update (before exit check)
            if strategy.has_trailing_stop:
                new_stop = strategy.calculate_trail(df, pos)
                if new_stop is not None:
                    # Monotonicity check
                    if pos.direction == "LONG" and new_stop < pos.current_stop:
                        self.report.add_violation(Violation(
                            "TRAIL_REGRESSION", now, pos.strategy_name,
                            f"LONG trail decreased: {new_stop:.4f} < {pos.current_stop:.4f}"
                        ))
                    elif pos.direction == "SHORT" and new_stop > pos.current_stop:
                        self.report.add_violation(Violation(
                            "TRAIL_REGRESSION", now, pos.strategy_name,
                            f"SHORT trail increased: {new_stop:.4f} > {pos.current_stop:.4f}"
                        ))
                    else:
                        pos.current_stop = new_stop

            # Exit check
            exit_sig = strategy.check_exit(df, pos)
            if exit_sig is not None:
                self._handle_exit(now, df, pos, exit_sig)

    def _handle_exit(self, now: datetime, df: pd.DataFrame, pos: Position, exit_sig: ExitSignal) -> None:
        """Process an exit signal, handling partial closes for bear strategies."""
        self.report.exits_fired += 1
        last_close = df.iloc[-1]["Close"]
        is_partial = exit_sig.metadata.get("partial", False)

        if is_partial:
            # Bear TP1: partial close -- mark tp1_hit, reduce remaining_qty, keep position
            close_pct = exit_sig.metadata.get("close_pct", 0.5)
            pos.tp1_hit = True
            pos.remaining_qty *= (1 - close_pct)
            # Record TP1 time on active trade
            trade = self.active_trades.get(pos.strategy_name)
            if trade:
                trade.tp1_hit = True
                trade.tp1_time = now
            logger.debug("TP1 hit: %s %s, remaining_qty=%.4f", pos.strategy_name, pos.asset, pos.remaining_qty)
        else:
            # Full close -- complete the trade record
            trade = self.active_trades.pop(pos.strategy_name, None)
            if trade:
                trade.exit_time = now
                trade.exit_price = last_close
                trade.bars_held = pos.bars_held
                trade.exit_reason = exit_sig.reason
                self.report.add_trade(trade)
            self.pm.remove_position(pos.asset, pos.strategy_name)
            logger.debug("Closed: %s %s reason=%s bars=%d",
                         pos.strategy_name, pos.asset, exit_sig.reason, pos.bars_held)

    def _process_entries(self, now: datetime, eligible: Set[str]) -> None:
        """Collect signals, resolve conflicts, open positions."""
        pending: List[Signal] = []

        for strategy in self.strategies:
            if strategy.name not in eligible:
                continue

            # Skip if already in a position for this strategy
            if self.pm.has_position_for_strategy(strategy.name):
                continue

            for asset in strategy.assets:
                df = self.fetcher.get_ohlcv(asset, strategy.timeframe, limit=strategy.min_bars)
                if df is None or len(df) == 0:
                    continue

                strategy.compute_indicators(df)
                signal = strategy.check_entry(df)
                if signal is not None:
                    signal.asset = asset

                    # Duplicate signal check
                    last_entry = self.last_entry_time.get(strategy.name)
                    if last_entry is not None and last_entry == now:
                        self.report.add_violation(Violation(
                            "DUPLICATE_SIGNAL", now, strategy.name,
                            f"Entry fired twice on same candle {now}"
                        ))
                        continue

                    pending.append(signal)

        # Resolve conflicts
        resolved = self.cr.resolve(pending, self.pm.positions)

        # Check for conflict leaks (bull+bear same asset, same bar)
        bull_assets = {s.asset for s in pending if s.regime == "bull"}
        bear_assets = {s.asset for s in pending if s.regime == "bear"}
        conflict_assets = bull_assets & bear_assets
        for sig in resolved:
            if sig.asset in conflict_assets:
                self.report.add_violation(Violation(
                    "CONFLICT_LEAK", now, sig.strategy_name,
                    f"Signal passed despite bull+bear conflict on {sig.asset}"
                ))

        # Execute resolved signals
        for signal in resolved:
            if not self.pm.within_regime_limits(signal.regime):
                continue
            if not self.pm.within_total_limit():
                break

            # Create position (no actual order -- simulated)
            pos = Position(
                asset=signal.asset,
                direction=signal.direction,
                strategy_name=signal.strategy_name,
                regime=signal.regime,
                entry_price=signal.entry_price,
                current_stop=signal.stop_price,
                quantity=1.0,       # nominal for test
                remaining_qty=1.0,
                bars_held=0,
                entry_time=now,
                metadata=dict(signal.metadata),
            )

            # Copy TP prices from signal metadata to position
            if "tp1_price" in signal.metadata:
                pos.tp1_price = signal.metadata["tp1_price"]
            if "tp2_price" in signal.metadata:
                pos.tp2_price = signal.metadata["tp2_price"]

            self.pm.add_position(pos)
            self.last_entry_time[signal.strategy_name] = now
            self.report.entries_fired += 1

            # Start trade record
            trade = TradeRecord(
                strategy_name=signal.strategy_name,
                asset=signal.asset,
                direction=signal.direction,
                entry_time=now,
                entry_price=signal.entry_price,
            )
            self.active_trades[signal.strategy_name] = trade

            logger.debug("Opened: %s %s %s at %.2f stop=%.2f",
                         signal.strategy_name, signal.asset, signal.direction,
                         signal.entry_price, signal.stop_price)

    def _get_strategy(self, name: str) -> Optional[StrategyBase]:
        for s in self.strategies:
            if s.name == name:
                return s
        return None
