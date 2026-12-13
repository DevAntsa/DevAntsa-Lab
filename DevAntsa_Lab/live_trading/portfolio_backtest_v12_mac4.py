"""
Portfolio Backtest v12 — Combined 10-Strategy Simulation
========================================================
Simulates all 10 v12 strategies on 5-year historical data (2021-2026) with
full portfolio management: position limits, exposure caps, risk sizing,
conflict resolution, trailing stops, partial closes, phase-based leverage.

Includes FundingMomentumLong (ETH) — alt-data strategy using Bybit funding rates.

Portfolio-Level Optimizations (return-preserving):
  #1 Sharpe-Weighted Risk Allocation — redistribute budget to top performers
  #2 Smart Position Cap — only restrict new entries when open positions are underwater

Output: equity curve, Sharpe ratio, max DD, per-strategy breakdown, yearly P&L.

Usage:
    cd C:\\Users\\user\\MoneyGlich\\DevAntsa-Lab
    conda run -n tflow python DevAntsa_Lab/live_trading/portfolio_backtest_v12.py
"""

from __future__ import annotations
import os
import sys
import logging
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple
import pandas as pd
import numpy as np

# Add project root (DevAntsa-Lab/) to path so DevAntsa_Lab package is importable
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11 import (
    DonchianModern, EhlersInstantTrend, VolumeWeightedTSMOM,
    FundingMomentumLong,
    CrossAssetBTCSignal, DailyCCI, EMABounce,
    ExitMicroTune, BCDExitTune, PanicSweepOpt,
)
from DevAntsa_Lab.live_trading.engine.position_manager import PositionManager, Position
from DevAntsa_Lab.live_trading.engine.conflict_resolver import ConflictResolver
from DevAntsa_Lab.live_trading.config import (
    GLOBAL_RISK_SCALE,
    STRATEGY_RISK_SCALE,
    STRATEGY_RISK_OVERRIDES,
    MAX_ASSET_EXPOSURE_PCT,
    MAX_ASSET_EXPOSURE_DEFAULT,
    MAX_AGGREGATE_EXPOSURE_PCT,
)

import io
# Force unbuffered logging to stderr
handler = logging.StreamHandler(stream=sys.stderr)
handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
handler.flush = lambda: sys.stderr.flush()
logging.basicConfig(level=logging.INFO, handlers=[handler])
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
STARTING_EQUITY = float(os.environ.get("START_EQUITY", "200000"))   # MAC2: env
COMMISSION_PCT = 0.001          # 0.1% round-trip (1.67x buffer over Bybit taker)
# Override GLOBAL_RISK_SCALE for backtest (config may have Bybit test value 0.25)
GLOBAL_RISK_SCALE = float(os.environ.get("RISK_SCALE", "0.22"))   # MAC AUDIT COPY: live sizing by default
# MAC2: date schedule for GLOBAL_RISK_SCALE, e.g. "2025-01-01:0.85,2026-07-09:0.43,2026-08-08:0.22" (overrides RISK_SCALE when set)
_SCHED = [(pd.Timestamp(a, tz="UTC"), float(b)) for a, b in (x.split(":") for x in os.environ.get("SCALE_SCHEDULE", "").split(",") if x)]
DDMOD_ON = os.environ.get("DDMOD", "0") == "1"
DDMOD_MAX, DDMOD_POWER, DDMOD_FLOOR = 0.12, 2.0, 0.10      # live config values (DD vs STARTING equity)
ADD_CB_S6 = os.environ.get("ADD_CB_S6", "0") == "1"
_ACAP = {a: float(v) for a, v in (x.split(":") for x in os.environ.get("ASSET_NOTIONAL_CAP", "").split(",") if x)}
_ACAP_MODE = os.environ.get("ASSET_CAP_MODE", "shrink")
def _scale_at(now):
    s = GLOBAL_RISK_SCALE
    for t, v in _SCHED:
        if now >= t: s = v
    return s
START_DATE = os.environ.get("START_DATE", "2025-01-01")
OUT_TAG = os.environ.get("OUT_TAG", "mac_audit")

# --- Portfolio-Level Optimizations (Return-Preserving) ---
# #1: Sharpe-Weighted Risk Allocation — boost top performers, reduce weakest
# Based on backtest per-strategy P&L: ExitMicroTune +$276K, PanicSweepOpt +$248K (top)
# CrossAssetBTCSignal +$40K, FundingMomentumLong +$44K (bottom)
SHARPE_WEIGHTED_ALLOC = {}  # DailyCCI 2x boost now in config.py STRATEGY_RISK_SCALE

# #2: Smart Position Cap — only block new same-direction entries when existing
# positions of that direction are NET LOSING. When winning, let them stack.
SMART_CAP_ENABLED = False  # Smart cap (losing only) disabled
SMART_CAP_MAX_LOSING_LONG = 3
SMART_CAP_MAX_LOSING_SHORT = 2
# Hard position cap: max concurrent positions by direction
HARD_CAP_ENABLED = False
HARD_CAP_MAX_LONG = 4     # max 4 LONGs open simultaneously
HARD_CAP_MAX_SHORT = 3    # max 3 SHORTs open simultaneously
# Historical OHLCV data — stored in the moon-dev-ai-agents repo
DATA_DIR = "/Users/user/trading/rbi_data/rbi_full_data"

INTERVAL_SECONDS = {
    "240": 14400,   # 4h
    "D": 86400,     # daily
}

# Symbol mapping: live USDT names → CSV filenames
SYMBOL_CSV = {
    "SOLUSDT": "SOL-USD-4h.csv",
    "BTCUSDT": "BTC-USD-4h.csv",
    "ETHUSDT": "ETH-USD-4h.csv",
}

# Alt-data: Bybit funding rate CSVs
ALT_DATA_DIR = "/Users/user/trading/DevAntsa-Lab/DevAntsa_Lab/RBI_Agents/RBI_AltData/data"
FUNDING_CSV = {"BTCUSDT": "funding_BTCUSDT.csv", "ETHUSDT": "funding_ETHUSDT.csv", "SOLUSDT": "funding_SOLUSDT.csv"}   # MAC4
OI_CSV = {"BTCUSDT": "oi_BTCUSDT.csv", "ETHUSDT": "oi_ETHUSDT.csv", "SOLUSDT": "oi_SOLUSDT.csv"}   # MAC4


# ---------------------------------------------------------------------------
# Data Fetcher
# ---------------------------------------------------------------------------
class CSVDataFetcher:
    """Historical data fetcher matching BinanceExecutor/BybitExecutor interface."""

    def __init__(self, csv_paths: Dict[Tuple[str, str], pd.DataFrame],
                 funding_data: Optional[Dict[str, pd.DataFrame]] = None,
                 oi_data: Optional[Dict[str, pd.DataFrame]] = None) -> None:
        self.dataframes = csv_paths
        self.funding_data = funding_data or {}
        self.oi_data = oi_data or {}
        self.current_time: Optional[datetime] = None

    def get_ohlcv(self, symbol: str, interval: str = "240", limit: int = 200) -> Optional[pd.DataFrame]:
        key = (symbol, interval)
        full_df = self.dataframes.get(key)
        if full_df is None or self.current_time is None:
            return None

        interval_sec = INTERVAL_SECONDS.get(interval, 14400)
        interval_td = timedelta(seconds=interval_sec)
        # Include bars whose close time (open + interval) <= current_time
        mask = (full_df["datetime"] + interval_td) <= self.current_time
        visible = full_df.loc[mask]
        if len(visible) == 0:
            return None
        out = visible.tail(limit).copy().reset_index(drop=True)
        out["Timestamp"] = out["datetime"]   # MAC2: v15 helpers expect a Timestamp column
        return out

    def get_funding_history(self, symbol: str, limit: int = 5) -> List[Dict]:
        """Return recent funding rate settlements up to current_time.
        Matches BybitExecutor.get_funding_history interface."""
        fdf = self.funding_data.get(symbol)
        if fdf is None or self.current_time is None:
            return []
        visible = fdf[fdf["timestamp"] <= self.current_time]
        if len(visible) == 0:
            return []
        tail = visible.tail(limit)
        rows = []
        for _, row in tail.iterrows():
            rows.append({
                "timestamp": row["timestamp"],
                "fundingRate": row["fundingRate"],
            })
        return rows

    def get_oi_history(self, symbol: str, limit: int = 7) -> List[Dict]:
        """Return recent open interest data up to current_time.
        Matches BybitExecutor.get_oi_history interface."""
        odf = self.oi_data.get(symbol)
        if odf is None or self.current_time is None:
            return []
        visible = odf[odf["timestamp"] <= self.current_time]
        if len(visible) == 0:
            return []
        tail = visible.tail(limit)
        rows = []
        for _, row in tail.iterrows():
            rows.append({
                "timestamp": row["timestamp"],
                "openInterest": row["openInterest"],
            })
        return rows

    def get_date_range(self) -> Tuple[datetime, datetime]:
        all_mins, all_maxs = [], []
        for df in self.dataframes.values():
            all_mins.append(df["datetime"].min())
            all_maxs.append(df["datetime"].max())
        return min(all_mins), max(all_maxs)


# ---------------------------------------------------------------------------
# Trade Record
# ---------------------------------------------------------------------------
@dataclass
class TradeRecord:
    strategy_name: str
    asset: str
    regime: str
    direction: str
    entry_time: datetime
    entry_price: float
    stop_price: float
    risk_pct: float            # effective risk % of equity
    notional: float            # position notional value
    exit_time: Optional[datetime] = None
    exit_price: float = 0.0
    pnl_dollars: float = 0.0
    pnl_pct: float = 0.0      # pnl as % of equity at entry
    bars_held: int = 0
    exit_reason: str = ""
    partial_pnl: float = 0.0  # accumulated partial close P&L


# ---------------------------------------------------------------------------
# Portfolio Backtest Engine
# ---------------------------------------------------------------------------
class PortfolioBacktest:
    """Full portfolio simulation with equity + risk management."""

    def __init__(self, fetcher: CSVDataFetcher, strategies: List[StrategyBase]) -> None:
        self.fetcher = fetcher
        self.strategies = strategies
        self.pm = PositionManager()
        self.cr = ConflictResolver()

        self.equity = float(STARTING_EQUITY)
        self.peak_equity = float(STARTING_EQUITY)
        self.trades: List[TradeRecord] = []
        self.equity_curve: List[dict] = []
        self.last_candle_times: Dict[str, datetime] = {}
        # Active trade info: strategy_name → TradeRecord + notional tracking
        self.active_trades: Dict[str, TradeRecord] = {}
        self._acap_blocked = 0; self._acap_shrunk = 0

        # Optimization tracking
        self._sharpe_alloc_applied = bool(SHARPE_WEIGHTED_ALLOC)

    # ── Risk Sizing ───────────────────────────────────────────────────

    def _effective_risk_pct(self, signal: Signal) -> float:
        """Calculate effective risk % with Sharpe-weighted allocation."""
        base_risk = signal.metadata.get("risk_pct", STRATEGY_RISK_OVERRIDES.get(signal.strategy_name, 0.005))
        strat_scale = STRATEGY_RISK_SCALE.get(signal.strategy_name, 1.0)
        now = getattr(self.fetcher, "current_time", None)
        g = _scale_at(now) if (now is not None and _SCHED) else GLOBAL_RISK_SCALE
        raw_risk = base_risk * strat_scale * g
        if DDMOD_ON:
            ref = self.peak_equity if os.environ.get("DDMOD_REF", "start") == "peak" else STARTING_EQUITY
            dd = max(0.0, (ref - self.equity) / ref)
            raw_risk *= self._ddmod_multiplier(dd, now)

        # #1: Sharpe-Weighted Allocation — boost top performers, reduce weakest
        sharpe_mult = SHARPE_WEIGHTED_ALLOC.get(signal.strategy_name, 1.0)
        raw_risk *= sharpe_mult

        return raw_risk

    def _ddmod_multiplier(self, dd, now):
        """MAC3: DD-Mod variants (CB151). base = max(f, 1-x^2). State is causal (uses only past equity)."""
        v = os.environ.get("DDMOD_VARIANT", "base"); x = dd / DDMOD_MAX; f = DDMOD_FLOOR
        st = self.__dict__.setdefault("_ddstate", {"trough": 0.0, "prev": 0.0, "in_dd_since": None})
        if dd > st["trough"]: st["trough"] = dd
        if dd > 0.05 and st["in_dd_since"] is None: st["in_dd_since"] = now
        if dd <= 0.0: st["in_dd_since"] = None; st["trough"] = 0.0
        if v == "p3": m = max(f, 1.0 - x ** 3)
        elif v == "asym": p = 2.0 if dd >= st["prev"] else 3.0; m = max(f, 1.0 - x ** p)
        elif v == "credit": dd_eff = max(0.0, dd - 0.5 * (st["trough"] - dd)); m = max(f, 1.0 - (dd_eff / DDMOD_MAX) ** 2)
        elif v == "tfloor":
            tau = 0.0 if st["in_dd_since"] is None else (now - st["in_dd_since"]).total_seconds() / 86400.0
            fl = f + (0.30 - f) * min(1.0, tau / 90.0); m = max(fl, 1.0 - x ** 2)
        else: m = max(f, 1.0 - x ** DDMOD_POWER)
        st["prev"] = dd
        return m

    def _smart_cap_allows(self, direction: str) -> bool:
        """#2: Smart position cap — only block when existing same-direction positions
        are net underwater. When winning, let more stack freely."""
        if not SMART_CAP_ENABLED:
            return True

        # Count same-direction positions that are currently losing
        losing_count = 0
        for sname, trade in self.active_trades.items():
            if trade.direction != direction:
                continue
            # Check if this position is underwater
            strategy = self._get_strategy(sname)
            if strategy is None:
                continue
            df = self.fetcher.get_ohlcv(trade.asset, strategy.timeframe, limit=1)
            if df is None or len(df) == 0:
                continue
            current_price = df.iloc[-1]["Close"]
            if direction == "LONG":
                is_losing = current_price < trade.entry_price
            else:
                is_losing = current_price > trade.entry_price
            if is_losing:
                losing_count += 1

        # Block if too many same-direction losers
        if direction == "LONG":
            return losing_count < SMART_CAP_MAX_LOSING_LONG
        else:
            return losing_count < SMART_CAP_MAX_LOSING_SHORT

    def _hard_cap_allows(self, direction: str) -> bool:
        """Hard position cap — block when max concurrent positions reached."""
        if not HARD_CAP_ENABLED:
            return True
        count = sum(1 for t in self.active_trades.values() if t.direction == direction)
        if direction == "LONG":
            return count < HARD_CAP_MAX_LONG
        else:
            return count < HARD_CAP_MAX_SHORT

    def _check_exposure_caps(self, signal: Signal, notional: float) -> bool:
        """Check per-asset and aggregate exposure caps (risk-based, matching live system)."""
        eff_risk = self._effective_risk_pct(signal)

        # Per-asset cap: sum of risk_pct across positions on same asset
        asset_cap = MAX_ASSET_EXPOSURE_PCT.get(signal.asset, MAX_ASSET_EXPOSURE_DEFAULT)
        current_asset_risk = sum(
            t.risk_pct for t in self.active_trades.values()
            if t.asset == signal.asset
        )
        if current_asset_risk + eff_risk > asset_cap:
            return False

        # Aggregate cap: sum of risk_pct across all positions
        total_risk = sum(t.risk_pct for t in self.active_trades.values())
        if total_risk + eff_risk > MAX_AGGREGATE_EXPOSURE_PCT:
            return False

        return True

    # ── Timeframe Gating ──────────────────────────────────────────────

    def _get_eligible(self, now: datetime) -> Set[str]:
        eligible = set()
        epoch = int(now.timestamp())
        for strategy in self.strategies:
            interval_sec = INTERVAL_SECONDS.get(strategy.timeframe, 14400)
            boundary = (epoch // interval_sec) * interval_sec
            boundary_dt = datetime.fromtimestamp(boundary, tz=timezone.utc)
            last_eval = self.last_candle_times.get(strategy.name)
            if last_eval is None or boundary_dt > last_eval:
                eligible.add(strategy.name)
                self.last_candle_times[strategy.name] = boundary_dt
        return eligible

    # ── Mark-to-Market ────────────────────────────────────────────────

    def _mark_to_market(self) -> float:
        """Calculate total unrealized P&L across all open positions."""
        total_upnl = 0.0
        for sname, trade in self.active_trades.items():
            pos = self.pm.get_position_for_strategy(sname)
            if pos is None:
                continue
            # Get latest price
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
            total_upnl += upnl + trade.partial_pnl
        return total_upnl

    # ── Exit Processing ───────────────────────────────────────────────

    def _process_exits(self, now: datetime, eligible: Set[str]) -> None:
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

            # Trailing stop update
            if strategy.has_trailing_stop:
                new_stop = strategy.calculate_trail(df, pos)
                if new_stop is not None:
                    # Enforce monotonicity
                    if pos.direction == "LONG" and new_stop > pos.current_stop:
                        pos.current_stop = new_stop
                    elif pos.direction == "SHORT" and new_stop < pos.current_stop:
                        pos.current_stop = new_stop

            # Exit check
            exit_sig = strategy.check_exit(df, pos)
            if exit_sig is not None:
                self._handle_exit(now, df, pos, exit_sig)

    def _handle_exit(self, now: datetime, df: pd.DataFrame, pos: Position, exit_sig: ExitSignal) -> None:
        last_close = df.iloc[-1]["Close"]
        is_partial = exit_sig.metadata.get("partial", False)

        trade = self.active_trades.get(pos.strategy_name)
        if trade is None:
            return

        if is_partial:
            close_pct = exit_sig.metadata.get("close_pct", 0.5)
            partial_notional = trade.notional * close_pct
            # P&L for the partial
            if trade.direction == "LONG":
                partial_pnl = partial_notional * (last_close - trade.entry_price) / trade.entry_price
            else:
                partial_pnl = partial_notional * (trade.entry_price - last_close) / trade.entry_price
            partial_pnl -= partial_notional * COMMISSION_PCT  # commission on partial
            trade.partial_pnl += partial_pnl
            trade.notional *= (1 - close_pct)
            pos.tp1_hit = True
            pos.remaining_qty *= (1 - close_pct)
            self.equity += partial_pnl
        else:
            # Full close
            if trade.direction == "LONG":
                pnl = trade.notional * (last_close - trade.entry_price) / trade.entry_price
            else:
                pnl = trade.notional * (trade.entry_price - last_close) / trade.entry_price
            pnl -= trade.notional * COMMISSION_PCT  # commission
            total_pnl = pnl + trade.partial_pnl

            trade.exit_time = now
            trade.exit_price = last_close
            trade.bars_held = pos.bars_held
            trade.exit_reason = exit_sig.reason
            trade.pnl_dollars = total_pnl
            trade.pnl_pct = total_pnl / self.equity * 100

            self.equity += pnl  # partial P&L already booked
            self.peak_equity = max(self.peak_equity, self.equity)

            self.trades.append(trade)
            del self.active_trades[pos.strategy_name]
            self.pm.remove_position(pos.asset, pos.strategy_name)

    # ── Entry Processing ──────────────────────────────────────────────

    def _process_entries(self, now: datetime, eligible: Set[str]) -> None:
        pending: List[Signal] = []

        for strategy in self.strategies:
            if strategy.name not in eligible:
                continue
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
                    pending.append(signal)

        # Resolve conflicts
        resolved = self.cr.resolve(pending, self.pm.positions)

        for signal in resolved:
            if not self.pm.within_regime_limits(signal.regime):
                continue
            if not self.pm.within_total_limit():
                break
            # Opposite direction check (one-way mode)
            if self.pm.has_opposite_direction_on_asset(signal.asset, signal.direction):
                continue
            # #2: Smart position cap — block when same-direction positions are losing
            if not self._smart_cap_allows(signal.direction):
                continue
            # #3: Hard position cap — block when max concurrent positions reached
            if not self._hard_cap_allows(signal.direction):
                continue

            # Position sizing
            eff_risk = self._effective_risk_pct(signal)
            risk_dollars = self.equity * eff_risk
            stop_dist = signal.stop_distance_pct
            if stop_dist <= 0:
                continue
            notional = risk_dollars / stop_dist
            # MAC3: per-ASSET NOTIONAL cap (both directions), env ASSET_NOTIONAL_CAP="SOLUSDT:0.40" or "ALL:0.40"; ASSET_CAP_MODE=shrink|skip
            if _ACAP:
                cap = _ACAP.get(signal.asset, _ACAP.get("ALL"))
                if cap is not None:
                    cur = sum(t.notional for t in self.active_trades.values() if t.asset == signal.asset)
                    room = cap * self.equity - cur
                    if notional > room:
                        if _ACAP_MODE == "skip" or room < 0.10 * notional:
                            self._acap_blocked += 1; continue
                        self._acap_shrunk += 1; k = room / notional; notional = room; risk_dollars *= k; eff_risk *= k

            # Exposure cap check
            if not self._check_exposure_caps(signal, notional):
                continue

            # Open position
            pos = Position(
                asset=signal.asset,
                direction=signal.direction,
                strategy_name=signal.strategy_name,
                regime=signal.regime,
                entry_price=signal.entry_price,
                current_stop=signal.stop_price,
                quantity=notional / signal.entry_price,
                remaining_qty=notional / signal.entry_price,
                bars_held=0,
                entry_time=now,
                metadata=dict(signal.metadata),
            )
            if "tp1_price" in signal.metadata:
                pos.tp1_price = signal.metadata["tp1_price"]
            if "tp2_price" in signal.metadata:
                pos.tp2_price = signal.metadata["tp2_price"]

            self.pm.add_position(pos)

            # Commission on entry
            entry_commission = notional * COMMISSION_PCT
            self.equity -= entry_commission

            trade = TradeRecord(
                strategy_name=signal.strategy_name,
                asset=signal.asset,
                regime=signal.regime,
                direction=signal.direction,
                entry_time=now,
                entry_price=signal.entry_price,
                stop_price=signal.stop_price,
                risk_pct=eff_risk,
                notional=notional,
            )
            self.active_trades[signal.strategy_name] = trade

    # ── Force Close ───────────────────────────────────────────────────

    def _force_close(self, now: datetime, trade: TradeRecord) -> None:
        """Close a remaining position at end of data."""
        strategy = self._get_strategy(trade.strategy_name)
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
        trade.exit_reason = "END_OF_DATA"
        trade.pnl_dollars = total_pnl
        self.equity += pnl
        self.trades.append(trade)

    # ── Main Loop ─────────────────────────────────────────────────────

    def run(self) -> dict:
        date_min, date_max = self.fetcher.get_date_range()
        warmup = timedelta(hours=4 * 300)
        start = date_min + warmup
        start = start.replace(minute=0, second=0, microsecond=0)

        tick_td = timedelta(hours=4)   # 4h ticks (matches fastest strategy TF)
        current = start
        total_ticks = int((date_max - start).total_seconds() / 14400) + 1
        log_every = max(total_ticks // 20, 1)
        tick_count = 0

        logger.info("Backtest start: %s | end: %s | ~%d ticks", start, date_max, total_ticks)
        logger.info("Starting equity: $%.0f", self.equity)

        while current <= date_max:
            self.fetcher.current_time = current
            eligible = self._get_eligible(current)
            if eligible:
                self.pm.increment_bars_held(eligible)
                self._process_exits(current, eligible)
                self._process_entries(current, eligible)

            # Record equity at 4h boundaries only (reduce data points)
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

        return self._compute_metrics()

    def _get_strategy(self, name: str) -> Optional[StrategyBase]:
        for s in self.strategies:
            if s.name == name:
                return s
        return None

    # ── Metrics ───────────────────────────────────────────────────────

    def _compute_metrics(self) -> dict:
        eq = pd.DataFrame(self.equity_curve)
        if len(eq) == 0:
            return {"error": "No equity curve data"}

        eq["returns"] = eq["equity"].pct_change()
        total_return = (self.equity - STARTING_EQUITY) / STARTING_EQUITY * 100

        # Max drawdown
        eq["peak"] = eq["equity"].cummax()
        eq["dd"] = (eq["equity"] - eq["peak"]) / eq["peak"]
        max_dd = eq["dd"].min() * 100

        # Sharpe (annualized from 4h bars ≈ 6 bars/day ≈ 2190 bars/year)
        bars_per_year = 365 * 6
        mean_ret = eq["returns"].mean()
        std_ret = eq["returns"].std()
        sharpe = (mean_ret / std_ret * np.sqrt(bars_per_year)) if std_ret > 0 else 0.0

        # Sortino
        downside = eq["returns"][eq["returns"] < 0].std()
        sortino = (mean_ret / downside * np.sqrt(bars_per_year)) if downside > 0 else 0.0

        # Trade stats
        n_trades = len(self.trades)
        wins = [t for t in self.trades if t.pnl_dollars > 0]
        losses = [t for t in self.trades if t.pnl_dollars <= 0]
        win_rate = len(wins) / n_trades * 100 if n_trades > 0 else 0
        total_pnl = sum(t.pnl_dollars for t in self.trades)
        avg_win = np.mean([t.pnl_dollars for t in wins]) if wins else 0
        avg_loss = np.mean([t.pnl_dollars for t in losses]) if losses else 0
        profit_factor = abs(sum(t.pnl_dollars for t in wins) / sum(t.pnl_dollars for t in losses)) if losses and sum(t.pnl_dollars for t in losses) != 0 else float("inf")

        # Per-strategy breakdown
        strategy_stats = {}
        for sname in sorted(set(t.strategy_name for t in self.trades)):
            strades = [t for t in self.trades if t.strategy_name == sname]
            s_wins = [t for t in strades if t.pnl_dollars > 0]
            s_pnl = sum(t.pnl_dollars for t in strades)
            strategy_stats[sname] = {
                "trades": len(strades),
                "wins": len(s_wins),
                "win_rate": len(s_wins) / len(strades) * 100 if strades else 0,
                "total_pnl": s_pnl,
                "avg_pnl": s_pnl / len(strades) if strades else 0,
            }

        # Yearly P&L
        yearly_pnl = {}
        for t in self.trades:
            if t.exit_time:
                year = t.exit_time.year
            elif t.entry_time:
                year = t.entry_time.year
            else:
                continue
            yearly_pnl[year] = yearly_pnl.get(year, 0) + t.pnl_dollars

        # Monthly returns for consistency
        eq["month"] = eq["time"].dt.to_period("M")
        monthly = eq.groupby("month")["equity"].last().pct_change().dropna()
        pct_months_positive = (monthly > 0).mean() * 100

        return {
            "total_return_pct": total_return,
            "total_pnl": total_pnl,
            "final_equity": self.equity,
            "max_drawdown_pct": max_dd,
            "sharpe": sharpe,
            "sortino": sortino,
            "n_trades": n_trades,
            "win_rate": win_rate,
            "profit_factor": profit_factor,
            "avg_win": avg_win,
            "avg_loss": avg_loss,
            "pct_months_positive": pct_months_positive,
            "strategy_stats": strategy_stats,
            "yearly_pnl": yearly_pnl,
            "equity_curve": eq,
        }


# ---------------------------------------------------------------------------
# Data Loading
# ---------------------------------------------------------------------------
def load_data() -> CSVDataFetcher:
    """Load 4h CSVs for BTC/ETH/SOL + resample SOL to daily for DailyCCI + funding rates."""
    dataframes: Dict[Tuple[str, str], pd.DataFrame] = {}

    for symbol, csv_name in SYMBOL_CSV.items():
        path = os.path.join(DATA_DIR, csv_name)
        if not os.path.exists(path):
            logger.error("Data file not found: %s", path)
            continue
        df = pd.read_csv(path, parse_dates=["datetime"])
        df = df.sort_values("datetime").reset_index(drop=True)
        df = df[df["datetime"] >= pd.Timestamp(START_DATE)].reset_index(drop=True)  # MAC AUDIT: window
        if df["datetime"].dt.tz is None:
            df["datetime"] = df["datetime"].dt.tz_localize("UTC")
        dataframes[(symbol, "240")] = df
        logger.info("Loaded %s 4h: %d bars (%s to %s)", symbol, len(df),
                     df["datetime"].iloc[0].strftime("%Y-%m-%d"),
                     df["datetime"].iloc[-1].strftime("%Y-%m-%d"))

    # Resample SOL 4h → daily for DailyCCI
    sol_4h = dataframes.get(("SOLUSDT", "240"))
    if sol_4h is not None:
        sol_daily = sol_4h.set_index("datetime").resample("1D").agg({
            "Open": "first", "High": "max", "Low": "min",
            "Close": "last", "Volume": "sum",
        }).dropna().reset_index()
        sol_daily.rename(columns={"datetime": "datetime"}, inplace=True)
        if sol_daily["datetime"].dt.tz is None:
            sol_daily["datetime"] = sol_daily["datetime"].dt.tz_localize("UTC")
        dataframes[("SOLUSDT", "D")] = sol_daily
        logger.info("Resampled SOL daily: %d bars", len(sol_daily))

    # Load funding rate data (alt-data for FundingMomentumLong)
    funding_data: Dict[str, pd.DataFrame] = {}
    for symbol, csv_name in FUNDING_CSV.items():
        path = os.path.join(ALT_DATA_DIR, csv_name)
        if not os.path.exists(path):
            logger.warning("Funding data not found: %s", path)
            continue
        fdf = pd.read_csv(path, parse_dates=["timestamp"])
        fdf = fdf.sort_values("timestamp").reset_index(drop=True)
        if fdf["timestamp"].dt.tz is None:
            fdf["timestamp"] = fdf["timestamp"].dt.tz_localize("UTC")
        funding_data[symbol] = fdf
        logger.info("Loaded %s funding: %d settlements (%s to %s)", symbol, len(fdf),
                     fdf["timestamp"].iloc[0].strftime("%Y-%m-%d"),
                     fdf["timestamp"].iloc[-1].strftime("%Y-%m-%d"))

    # Load open interest data (alt-data for FundingSlopeETH)
    oi_data: Dict[str, pd.DataFrame] = {}
    for symbol, csv_name in OI_CSV.items():
        path = os.path.join(ALT_DATA_DIR, csv_name)
        if not os.path.exists(path):
            logger.warning("OI data not found: %s", path)
            continue
        odf = pd.read_csv(path, parse_dates=["timestamp"])
        odf = odf.sort_values("timestamp").reset_index(drop=True)
        if odf["timestamp"].dt.tz is None:
            odf["timestamp"] = odf["timestamp"].dt.tz_localize("UTC")
        oi_data[symbol] = odf
        logger.info("Loaded %s OI: %d bars (%s to %s)", symbol, len(odf),
                     odf["timestamp"].iloc[0].strftime("%Y-%m-%d"),
                     odf["timestamp"].iloc[-1].strftime("%Y-%m-%d"))

    return CSVDataFetcher(dataframes, funding_data, oi_data)


# ---------------------------------------------------------------------------
# Strategy Setup
# ---------------------------------------------------------------------------
def create_strategies(fetcher: CSVDataFetcher) -> List[StrategyBase]:
    """Instantiate all 10 v12 strategies."""
    cross_asset = CrossAssetBTCSignal()
    cross_asset.set_data_fetcher(fetcher)

    funding_strat = FundingMomentumLong()
    funding_strat.set_data_fetcher(fetcher)

    return [
        # Bull LONG (4)
        DonchianModern(),
        EhlersInstantTrend(),
        VolumeWeightedTSMOM(),
        funding_strat,            # ETH-4h (WF 86%, S=1.32, +42.4%) — ALT DATA
        # Sideways LONG (3)
        cross_asset,
        DailyCCI(),
        EMABounce(),
        # Bear SHORT (3)
        ExitMicroTune(),
        BCDExitTune(),
        PanicSweepOpt(),
    ] + ([_cb_s6(fetcher, c) for c in _cb_s6_classes()] if ADD_CB_S6 else [])

_EXCL = set(x for x in os.environ.get("EXCLUDE", "").split(",") if x)
_orig_create = create_strategies
def create_strategies(fetcher):  # MAC3: optional slot exclusion
    ss = _orig_create(fetcher)
    # (EXCLUDE applied after ADD_V15 / ADD_SMART -- see below)
    _v15 = [x for x in os.environ.get("ADD_V15", "").split(",") if x]   # MAC4: full-book registration by class name
    if _v15:
        from DevAntsa_Lab.live_trading import strategies_v15 as _V
        from DevAntsa_Lab.live_trading.strategies_smc import _adapters as _SMC
        for nm in _v15:
            cls = getattr(_V, nm, None) or getattr(_SMC, nm, None)
            if cls is None: raise RuntimeError(f"unknown v15/SMC class {nm}")
            inst = cls()
            if hasattr(inst, "set_data_fetcher"): inst.set_data_fetcher(fetcher)
            ss.append(inst)
    if os.environ.get("ADD_SMART", "0") == "1":   # CB155
        import importlib.util as _iu
        _sp = _iu.spec_from_file_location("cb155", "/Users/user/trading/DevAntsa-Lab/DevAntsa_Lab/RBI_Agents/RBI_Regular/Claude_RBI_results/strategies/CB155_smart_money_slot.py")
        _mod = _iu.module_from_spec(_sp); _sp.loader.exec_module(_mod); ss.append(_mod.SmartMoneyLong())
    ss = [x for x in ss if x.name not in _EXCL]   # MAC4 fix: exclusion applies to v15/SMC slots too
    return ss

def _cb_s6_classes():
    from DevAntsa_Lab.live_trading.strategies_v15.cb_s6_vol_spike import CB_S6_BTC, CB_S6_ETH, CB_S6_SOL
    return [CB_S6_BTC, CB_S6_ETH, CB_S6_SOL]

def _cb_s6(fetcher, cls):
    s = cls(); s.set_data_fetcher(fetcher); return s


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def print_report(metrics: dict) -> None:
    """Pretty-print the portfolio backtest results."""
    print("\n" + "=" * 70)
    print("PORTFOLIO BACKTEST v12 — 10-Strategy Combined Simulation")
    print("=" * 70)
    print(f"Starting Equity:     ${STARTING_EQUITY:>12,.0f}")
    print(f"Final Equity:        ${metrics['final_equity']:>12,.0f}")
    print(f"Total Return:        {metrics['total_return_pct']:>11.1f}%")
    print(f"Total P&L:           ${metrics['total_pnl']:>12,.0f}")
    print(f"Max Drawdown:        {metrics['max_drawdown_pct']:>11.2f}%")
    print(f"Sharpe Ratio:        {metrics['sharpe']:>11.2f}")
    print(f"Sortino Ratio:       {metrics['sortino']:>11.2f}")
    print(f"Trades:              {metrics['n_trades']:>11d}")
    print(f"Win Rate:            {metrics['win_rate']:>11.1f}%")
    print(f"Profit Factor:       {metrics['profit_factor']:>11.2f}")
    print(f"Avg Win:             ${metrics['avg_win']:>12,.0f}")
    print(f"Avg Loss:            ${metrics['avg_loss']:>12,.0f}")
    print(f"Months Positive:     {metrics['pct_months_positive']:>11.1f}%")

    # CFT safety check
    print("\n--- CFT SAFETY ---")
    dd = abs(metrics["max_drawdown_pct"])
    print(f"Max DD vs CFT 10% limit:  {dd:.2f}% {'PASS' if dd < 10 else 'FAIL'}")
    print(f"Max DD vs personal 7%:    {dd:.2f}% {'PASS' if dd < 7 else 'WARNING'}")

    # Portfolio optimization stats
    print("\n--- PORTFOLIO OPTIMIZATIONS ---")
    print(f"Sharpe-Weighted Alloc:    {'ON' if SHARPE_WEIGHTED_ALLOC else 'OFF'}")
    for sname, mult in sorted(SHARPE_WEIGHTED_ALLOC.items()):
        print(f"  {sname:<28s} {mult:.2f}x")
    print(f"Smart Position Cap:       {'ON' if SMART_CAP_ENABLED else 'OFF'}")
    print(f"  Max losing LONGs:       {SMART_CAP_MAX_LOSING_LONG}")
    print(f"  Max losing SHORTs:      {SMART_CAP_MAX_LOSING_SHORT}")
    print(f"Hard Position Cap:        {'ON' if HARD_CAP_ENABLED else 'OFF'}")
    if HARD_CAP_ENABLED:
        print(f"  Max LONGs:              {HARD_CAP_MAX_LONG}")
        print(f"  Max SHORTs:             {HARD_CAP_MAX_SHORT}")

    # Per-strategy
    print("\n--- PER-STRATEGY BREAKDOWN ---")
    print(f"{'Strategy':<28s} {'Trades':>6s} {'Wins':>5s} {'WR%':>6s} {'P&L':>12s} {'Avg':>10s}")
    print("-" * 70)
    for sname, stats in metrics["strategy_stats"].items():
        print(f"{sname:<28s} {stats['trades']:>6d} {stats['wins']:>5d} "
              f"{stats['win_rate']:>5.1f}% ${stats['total_pnl']:>11,.0f} ${stats['avg_pnl']:>9,.0f}")

    # Yearly P&L
    print("\n--- YEARLY P&L ---")
    for year in sorted(metrics["yearly_pnl"]):
        pnl = metrics["yearly_pnl"][year]
        print(f"  {year}: ${pnl:>12,.0f}  ({pnl / STARTING_EQUITY * 100:>+.1f}%)")

    print("=" * 70)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    logger.info("Loading historical data...")
    fetcher = load_data()

    logger.info("Creating 10 v12 strategies...")
    strategies = create_strategies(fetcher)
    logger.info("Strategies: %s", [s.name for s in strategies])

    logger.info("Starting portfolio backtest...")
    bt = PortfolioBacktest(fetcher, strategies)
    metrics = bt.run()

    print_report(metrics)
    print(f"ASSET CAP: {_ACAP} mode={_ACAP_MODE} shrunk={bt._acap_shrunk} blocked={bt._acap_blocked}")

    # Save equity curve
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    os.makedirs(out_dir, exist_ok=True)
    eq = metrics.get("equity_curve")
    if eq is not None and len(eq) > 0:
        eq_path = os.path.join(out_dir, f"portfolio_equity_v12_{OUT_TAG}.csv")
        eq[["time", "equity", "positions"]].to_csv(eq_path, index=False)
        logger.info("Equity curve saved: %s", eq_path)

    # Save trade log
    trades = bt.trades
    if trades:
        rows = []
        for t in trades:
            rows.append({
                "strategy": t.strategy_name,
                "asset": t.asset,
                "regime": t.regime,
                "direction": t.direction,
                "entry_time": t.entry_time,
                "exit_time": t.exit_time,
                "entry_price": round(t.entry_price, 4),
                "exit_price": round(t.exit_price, 4),
                "pnl": round(t.pnl_dollars, 2),
                "pnl_pct": round(t.pnl_pct, 3),
                "bars_held": t.bars_held,
                "exit_reason": t.exit_reason,
            })
        trade_path = os.path.join(out_dir, f"portfolio_trades_v12_{OUT_TAG}.csv")
        pd.DataFrame(rows).to_csv(trade_path, index=False)
        logger.info("Trade log saved: %s (%d trades)", trade_path, len(rows))


if __name__ == "__main__":
    main()
