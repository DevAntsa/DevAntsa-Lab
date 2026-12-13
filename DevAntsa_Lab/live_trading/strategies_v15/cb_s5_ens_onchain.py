"""
Slot #13: CB-S5-ENS On-Chain Ensemble (mean) — bidirectional mean-reversion.

Translated verbatim from:
  Claude_RBI_results/strategies/CB_S5_ENS_Ensemble.py (mean variant)

Sharpe 5.58, DD -1.65%, WR 84.6%, 65 trades over 5y across BTC/ETH/SOL.
Best edge in the v15 pipeline.

Signal mechanism:
  composite = mean(6 on-chain metric Z-scores) - btc_price_z_score
  - composite > +threshold (default 3.0) → SHORT (high on-chain activity =
    retail FOMO = distribution)
  - composite < -threshold              → LONG  (low activity = exhaustion)

Direction-INVERTED vs original CB-S5 thesis (which paid 20-25% WR). Inverted
direction passed 9/9 strategy gauntlet at 84.6% WR.

The strategy is multi-asset; live framework enforces one position per
strategy_name, so we split into three subclasses (BTC/ETH/SOL). All share
the same divergence calculation via OnChainMetrics feed (singleton).

3-month paper-trade caveat applies — post-hoc direction flip mid-batch =
p-hacking risk. Live deploy validates the inverted thesis prospectively.

Cooldown: 12 4h bars (48h) between exits + new entries on the same asset.
Tracked at strategy-instance level (per-asset).
"""
from __future__ import annotations
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import calculate_atr
from DevAntsa_Lab.live_trading.strategies_v15._helpers import ensure_datetime_index, fetch_ohlcv_with_dt_index
from DevAntsa_Lab.live_trading.data_feeds.onchain_metrics import OnChainMetrics
from DevAntsa_Lab.live_trading.config import (
    CB_S5_ENS_THRESHOLD,
    CB_S5_ENS_Z_WINDOW,
    CB_S5_ENS_MAX_HOLD,
    CB_S5_ENS_COOLDOWN,
    CB_S5_ENS_STOP_ATR_MULT,
    CB_S5_ENS_TRAIL_ATR_MULT,
    CB_S5_ENS_BE_R,
    CB_S5_ENS_RISK_PCT,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Module-level singleton OnChainMetrics feed.
# Shared across all 3 asset subclasses to avoid 3× redundant API fetches.
# ---------------------------------------------------------------------------
_ONCHAIN_FEED: Optional[OnChainMetrics] = None
_DIVERGENCE_CACHE: Dict[str, pd.Series] = {}     # btc_history_hash -> divergence Series
_DIVERGENCE_CACHE_TS: Dict[str, float] = {}


def _get_onchain_feed() -> OnChainMetrics:
    global _ONCHAIN_FEED
    if _ONCHAIN_FEED is None:
        _ONCHAIN_FEED = OnChainMetrics()
    return _ONCHAIN_FEED


# ---------------------------------------------------------------------------
# Base class — shared logic for all asset subclasses
# ---------------------------------------------------------------------------
class _CB_S5_ENS_Base(StrategyBase):
    """
    Bidirectional mean-reversion on the 6-metric on-chain ensemble divergence.

    Subclasses set ASSET to one of "BTCUSDT" | "ETHUSDT" | "SOLUSDT".
    """

    # name + assets must be overridden per subclass.
    regime = "sideways"
    direction = "LONG"          # nominal — actual direction set per Signal
    timeframe = "240"
    min_bars = 250              # ATR + warmup buffer

    has_trailing_stop = True
    has_target_exit = False     # exit logic = stop / max_hold only

    THRESHOLD = CB_S5_ENS_THRESHOLD
    Z_WINDOW = CB_S5_ENS_Z_WINDOW
    MAX_HOLD = CB_S5_ENS_MAX_HOLD
    COOLDOWN = CB_S5_ENS_COOLDOWN          # 4h bars
    STOP_ATR_MULT = CB_S5_ENS_STOP_ATR_MULT
    TRAIL_ATR_MULT = CB_S5_ENS_TRAIL_ATR_MULT
    BE_R = CB_S5_ENS_BE_R
    RISK_PCT = CB_S5_ENS_RISK_PCT

    def __init__(self) -> None:
        super().__init__()
        self._data_fetcher = None
        # Tracks the most recent ExitSignal time for cooldown gating.
        # Map asset -> bar-aligned cooldown_until datetime.
        self._cooldown_until: Dict[str, datetime] = {}

    def set_data_fetcher(self, data_fetcher) -> None:
        """Provide access to the data fetcher for BTC daily history."""
        self._data_fetcher = data_fetcher

    # ----------------------------------------------------------------------
    # Cooldown helpers (per-asset, called externally on exit)
    # ----------------------------------------------------------------------
    def register_exit(self, asset: str, exit_time: datetime) -> None:
        """
        Called when a position closes — sets the cooldown deadline.
        4h bars × COOLDOWN = cooldown duration.
        """
        cooldown_hours = self.COOLDOWN * 4
        self._cooldown_until[asset] = exit_time + timedelta(hours=cooldown_hours)

    def on_position_closed(self, asset: str, exit_time) -> None:
        """
        StrategyBase lifecycle hook — main_loop calls this after every exit.
        Translates to register_exit() for cooldown bookkeeping.
        """
        if exit_time is None:
            exit_time = datetime.now(timezone.utc)
        elif isinstance(exit_time, pd.Timestamp):
            exit_time = exit_time.to_pydatetime()
        if exit_time.tzinfo is None:
            exit_time = exit_time.replace(tzinfo=timezone.utc)
        self.register_exit(asset, exit_time)

    def _is_in_cooldown(self, asset: str, now: datetime) -> bool:
        deadline = self._cooldown_until.get(asset)
        if deadline is None:
            return False
        return now < deadline

    # ----------------------------------------------------------------------
    # Indicators
    # ----------------------------------------------------------------------
    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        # Bybit executor returns RangeIndex + Timestamp column; convert to
        # tz-aware DatetimeIndex for cross-asset time alignment.
        if not isinstance(df.index, pd.DatetimeIndex):
            converted = ensure_datetime_index(df, source_name=f"CB-S5-ENS-{self.assets[0]}")
            df.index = converted.index
            if "Timestamp" in df.columns:
                df.drop(columns=["Timestamp"], inplace=True)
        elif df.index.tz is None:
            df.index = df.index.tz_localize("UTC")

        self.compute_common_indicators(df)
        df["ATR"] = calculate_atr(df, 14)

        # Compute composite divergence using OnChainMetrics + BTC daily price.
        # Daily series is shifted by 1 day (no look-ahead) and broadcast to 4h grid.
        try:
            divergence_4h = self._build_divergence_series(df.index)
        except Exception as exc:
            logger.warning("CB-S5-ENS divergence build failed: %s — emitting no signals this bar", exc)
            divergence_4h = pd.Series(np.nan, index=df.index)
        df["DIVERGENCE"] = divergence_4h.values
        return df

    def _build_divergence_series(self, target_index: pd.DatetimeIndex) -> pd.Series:
        """
        Build the composite divergence series aligned to the strategy's 4h
        target_index. Daily on-chain Z-score - BTC daily price Z-score, shifted
        by 1 day to prevent look-ahead, forward-filled to 4h.
        """
        feed = _get_onchain_feed()

        # Need BTC daily close history. Use the data fetcher to get BTC 4h
        # OHLCV (deepest history we have access to live), then resample to
        # daily.
        if self._data_fetcher is None:
            raise RuntimeError("CB-S5-ENS strategy requires data_fetcher (set via set_data_fetcher)")
        btc_4h = fetch_ohlcv_with_dt_index(self._data_fetcher, "BTCUSDT", "240", limit=2200)
        if btc_4h is None or len(btc_4h) < 200:
            raise RuntimeError("Insufficient BTC 4h history for CB-S5-ENS divergence build")

        btc_daily = btc_4h["Close"].resample("1D").last().dropna()
        composite_daily = feed.get_composite_divergence(btc_daily, z_window=self.Z_WINDOW)
        if len(composite_daily) == 0:
            raise RuntimeError("Empty composite divergence series — on-chain feed unavailable?")

        # Shift by 1 day → at bar T (4h), use divergence computed from data
        # available up to and including yesterday's UTC midnight. No look-ahead.
        composite_shifted = composite_daily.shift(1)

        # Reindex to target 4h index. Each 4h bar gets the most recent
        # available daily divergence (forward-fill).
        if target_index.tz is None:
            target_index_utc = target_index.tz_localize("UTC")
        else:
            target_index_utc = target_index.tz_convert("UTC")
        target_days = target_index_utc.floor("D")
        broadcast = composite_shifted.reindex(target_days, method="ffill")
        broadcast.index = target_index
        return broadcast

    # ----------------------------------------------------------------------
    # Entry
    # ----------------------------------------------------------------------
    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 50:
            return None
        last = df.iloc[-1]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        divergence = last.get("DIVERGENCE", np.nan)
        if pd.isna(divergence):
            return None

        # Cooldown gate (per-asset)
        asset = self.assets[0] if self.assets else None
        if asset is not None:
            now = self._get_now_from_df(df)
            if self._is_in_cooldown(asset, now):
                return None

        # Direction: SHORT on positive divergence (high activity = distribution),
        #            LONG on negative divergence (low activity = exhaustion).
        if abs(divergence) < self.THRESHOLD:
            return None
        direction = "SHORT" if divergence > 0 else "LONG"

        price = float(last["Close"])
        stop_dist = self.STOP_ATR_MULT * atr
        if stop_dist <= 0:
            return None

        if direction == "LONG":
            stop_price = price - stop_dist
        else:
            stop_price = price + stop_dist

        return Signal(
            strategy_name=self.name,
            regime=self.regime,
            direction=direction,
            asset="",   # filled in by signal_engine
            entry_price=price,
            stop_price=stop_price,
            stop_distance_pct=stop_dist / price,
            metadata={
                "risk_pct": self.RISK_PCT,
                "initial_stop_dist": stop_dist,
                "entry_atr": atr,
                "entry_divergence": float(divergence),
                "tracked_extreme": price,    # max for LONG, min for SHORT (set on entry)
            },
        )

    @staticmethod
    def _get_now_from_df(df: pd.DataFrame) -> datetime:
        """Latest bar timestamp as tz-aware UTC datetime."""
        ts = df.index[-1]
        if isinstance(ts, pd.Timestamp):
            if ts.tzinfo is None:
                ts = ts.tz_localize("UTC")
            return ts.to_pydatetime()
        return datetime.now(timezone.utc)

    # ----------------------------------------------------------------------
    # Exit (handles both LONG and SHORT positions)
    # ----------------------------------------------------------------------
    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        price = float(last["Close"])
        high = float(last["High"])
        low = float(last["Low"])
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        # Stop hit (direction-aware)
        if position.direction == "LONG":
            if low <= position.current_stop:
                return ExitSignal(self.name, position.asset, "STOP")
        else:  # SHORT
            if high >= position.current_stop:
                return ExitSignal(self.name, position.asset, "STOP")

        # Max hold
        if position.bars_held >= self.MAX_HOLD:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    # ----------------------------------------------------------------------
    # Trailing stop (direction-aware: highest-tracked for LONG, lowest for SHORT)
    # ----------------------------------------------------------------------
    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        last = df.iloc[-1]
        price = float(last["Close"])
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        entry_atr = position.metadata.get("entry_atr", atr)
        if entry_atr <= 0:
            entry_atr = atr
        initial_risk = position.metadata.get("initial_stop_dist", self.STOP_ATR_MULT * atr)
        if initial_risk <= 0:
            initial_risk = self.STOP_ATR_MULT * atr
        tracked = position.metadata.get("tracked_extreme", position.entry_price)

        if position.direction == "LONG":
            # Track highest, trail below it
            if price > tracked:
                tracked = price
                position.metadata["tracked_extreme"] = tracked
            r_mult = (price - position.entry_price) / initial_risk
            new_trail = tracked - self.TRAIL_ATR_MULT * atr
            if r_mult >= self.BE_R and position.current_stop < position.entry_price:
                new_trail = max(new_trail, position.entry_price)
            if new_trail > position.current_stop:
                return new_trail
        else:  # SHORT
            # Track lowest, trail above it
            if price < tracked or tracked == 0:
                tracked = price
                position.metadata["tracked_extreme"] = tracked
            r_mult = (position.entry_price - price) / initial_risk
            new_trail = tracked + self.TRAIL_ATR_MULT * atr
            if r_mult >= self.BE_R and position.current_stop > position.entry_price:
                new_trail = min(new_trail, position.entry_price)
            # For SHORT: lower stop is better. Update only if moves DOWN (tighter).
            if new_trail < position.current_stop or position.current_stop == 0:
                return new_trail
        return None


# ---------------------------------------------------------------------------
# Per-asset subclasses (one position slot per asset)
# ---------------------------------------------------------------------------
class CB_S5_ENS_BTC(_CB_S5_ENS_Base):
    name = "CB_S5_ENS_BTC"
    assets: List[str] = ["BTCUSDT"]


class CB_S5_ENS_ETH(_CB_S5_ENS_Base):
    name = "CB_S5_ENS_ETH"
    assets: List[str] = ["ETHUSDT"]


class CB_S5_ENS_SOL(_CB_S5_ENS_Base):
    name = "CB_S5_ENS_SOL"
    assets: List[str] = ["SOLUSDT"]
