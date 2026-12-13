"""
Slot #12: CB-S6 Vol-Spike Absorption — bidirectional mean-reversion on BTC
24h-return Z-score across BTC/ETH/SOL.

Translated verbatim from:
  Claude_RBI_results/strategies/CB_S6_VolSpikeAbsorption.py (S4 variant)

Sharpe 2.08, WR 46.9%, WF retention 451%, 175 trades over 5y.
8/9 strategy-grade gauntlet PASS (DD failure resolved at risk-pct 0.9%).

Signal mechanism:
  z = (BTC 24h pct_change) / (BTC daily-return rolling-30d std)
  - z > +THRESHOLD (default 3.0 = S4 strict) → SHORT (fade euphoric vol expansion)
  - z < -THRESHOLD                            → LONG  (fade panic vol expansion)

Multi-asset: BTC vol-spike on BTC's own 4h Z is the entry trigger; trades
fire across BTC/ETH/SOL when BTC vol-spikes (correlated cross-asset move
typically resolves via mean-reversion).

Cooldown: 6 4h bars (24h) per asset.
Stop: 2× ATR. Trail: 2× ATR fixed (no time-decay). BE at 0.8R.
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
from DevAntsa_Lab.live_trading.config import (
    CB_S6_Z_THRESHOLD,
    CB_S6_DIRECTION_MODE,
    CB_S6_MAX_HOLD,
    CB_S6_COOLDOWN,
    CB_S6_STOP_ATR_MULT,
    CB_S6_TRAIL_ATR_MULT,
    CB_S6_BE_R,
    CB_S6_RISK_PCT,
)

logger = logging.getLogger(__name__)

WIN24 = 6                   # 4h × 6 = 24h
RV_DAILY_WINDOW = 30        # rolling-30-day daily-return baseline


class _CB_S6_Base(StrategyBase):
    """
    Shared logic for CB-S6 per-asset subclasses.

    Subclasses set ASSET to one of "BTCUSDT" | "ETHUSDT" | "SOLUSDT".
    BTC Z-score is computed from BTC's own 4h history (fetched via data_fetcher).
    """

    regime = "sideways"
    direction = "LONG"          # nominal — actual direction set per Signal
    timeframe = "240"
    min_bars = 250

    has_trailing_stop = True
    has_target_exit = False

    Z_THRESHOLD = CB_S6_Z_THRESHOLD
    DIRECTION_MODE = CB_S6_DIRECTION_MODE
    MAX_HOLD = CB_S6_MAX_HOLD
    COOLDOWN = CB_S6_COOLDOWN
    STOP_ATR_MULT = CB_S6_STOP_ATR_MULT
    TRAIL_ATR_MULT = CB_S6_TRAIL_ATR_MULT
    BE_R = CB_S6_BE_R
    RISK_PCT = CB_S6_RISK_PCT

    def __init__(self) -> None:
        super().__init__()
        self._data_fetcher = None
        self._cooldown_until: Dict[str, datetime] = {}

    def set_data_fetcher(self, data_fetcher) -> None:
        self._data_fetcher = data_fetcher

    def register_exit(self, asset: str, exit_time: datetime) -> None:
        cooldown_hours = self.COOLDOWN * 4
        self._cooldown_until[asset] = exit_time + timedelta(hours=cooldown_hours)

    def on_position_closed(self, asset: str, exit_time) -> None:
        if exit_time is None:
            exit_time = datetime.now(timezone.utc)
        elif isinstance(exit_time, pd.Timestamp):
            exit_time = exit_time.to_pydatetime()
        if exit_time.tzinfo is None:
            exit_time = exit_time.replace(tzinfo=timezone.utc)
        self.register_exit(asset, exit_time)

    def _is_in_cooldown(self, asset: str, now: datetime) -> bool:
        deadline = self._cooldown_until.get(asset)
        return deadline is not None and now < deadline

    # ----------------------------------------------------------------------
    # Indicators — compute BTC 24h Z-score and broadcast to target df's grid.
    # ----------------------------------------------------------------------
    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        if not isinstance(df.index, pd.DatetimeIndex):
            converted = ensure_datetime_index(df, source_name=f"CB-S6-{self.assets[0]}")
            df.index = converted.index
            if "Timestamp" in df.columns:
                df.drop(columns=["Timestamp"], inplace=True)
        elif df.index.tz is None:
            df.index = df.index.tz_localize("UTC")

        self.compute_common_indicators(df)
        df["ATR"] = calculate_atr(df, 14)

        try:
            btc_z_aligned = self._build_btc_z_series(df.index)
        except Exception as exc:
            logger.warning("CB-S6 BTC Z-score build failed: %s — emitting no signals this bar", exc)
            btc_z_aligned = pd.Series(np.nan, index=df.index)
        df["BTC_24H_Z"] = btc_z_aligned.values
        return df

    def _build_btc_z_series(self, target_index: pd.DatetimeIndex) -> pd.Series:
        """
        Compute BTC 24h-return Z-score on 4h grid:
          - btc_24h_ret = btc.pct_change(6)         on 4h bars
          - btc_daily_std = stdev(daily returns) over rolling 30 days
          - z = btc_24h_ret / daily_std  (broadcast back to 4h grid)

        For BTC asset: target_index IS the BTC 4h index — direct compute.
        For ETH/SOL: target_index is the asset's 4h index; we need to
                     fetch BTC's matching 4h history and align.
        """
        if self._data_fetcher is None:
            raise RuntimeError("CB-S6 requires data_fetcher (via set_data_fetcher)")

        btc_4h = fetch_ohlcv_with_dt_index(self._data_fetcher, "BTCUSDT", "240", limit=2200)
        if btc_4h is None or len(btc_4h) < 200:
            raise RuntimeError("Insufficient BTC 4h history for CB-S6 Z-score build")

        btc_close = btc_4h["Close"]
        btc_24h_ret = btc_close.pct_change(WIN24)

        # Daily-return std baseline (rolling 30 days)
        btc_daily_close = btc_close.resample("1D").last()
        btc_daily_ret = btc_daily_close.pct_change()
        btc_daily_std = btc_daily_ret.rolling(RV_DAILY_WINDOW).std()
        # Broadcast daily std to BTC 4h index (forward-fill)
        daily_std_4h = btc_daily_std.reindex(
            btc_close.index.floor("D"), method="ffill"
        )
        daily_std_4h.index = btc_close.index

        btc_z = btc_24h_ret / daily_std_4h

        # Align to caller's target_index (may be BTC's own or ETH/SOL's 4h idx).
        # Strategy-side: ETH/SOL 4h bars are typically same alignment as BTC 4h
        # (00:00, 04:00, 08:00 UTC etc.), so direct reindex with no fill works.
        if target_index.tz is None:
            target_tz = target_index.tz_localize("UTC")
        else:
            target_tz = target_index
        aligned = btc_z.reindex(target_tz)
        # If for any reason a target bar lacks a BTC bar (rare exchange gap),
        # forward-fill from prior BTC Z value.
        aligned = aligned.ffill()
        # Restore original tz of target_index
        aligned.index = target_index
        return aligned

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
        z = last.get("BTC_24H_Z", np.nan)
        if pd.isna(z):
            return None

        asset = self.assets[0] if self.assets else None
        if asset is not None:
            now = self._get_now_from_df(df)
            if self._is_in_cooldown(asset, now):
                return None

        if abs(z) < self.Z_THRESHOLD:
            return None

        # Direction logic per DIRECTION_MODE
        if self.DIRECTION_MODE == "fade_up":
            if z <= 0:
                return None
            direction = "SHORT"
        elif self.DIRECTION_MODE == "fade_down":
            if z >= 0:
                return None
            direction = "LONG"
        else:  # "both"
            direction = "SHORT" if z > 0 else "LONG"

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
            asset="",
            entry_price=price,
            stop_price=stop_price,
            stop_distance_pct=stop_dist / price,
            metadata={
                "risk_pct": self.RISK_PCT,
                "initial_stop_dist": stop_dist,
                "entry_atr": atr,
                "entry_z": float(z),
                "tracked_extreme": price,
            },
        )

    @staticmethod
    def _get_now_from_df(df: pd.DataFrame) -> datetime:
        ts = df.index[-1]
        if isinstance(ts, pd.Timestamp):
            if ts.tzinfo is None:
                ts = ts.tz_localize("UTC")
            return ts.to_pydatetime()
        return datetime.now(timezone.utc)

    # ----------------------------------------------------------------------
    # Exit (direction-aware)
    # ----------------------------------------------------------------------
    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        high = float(last["High"])
        low = float(last["Low"])
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        if position.direction == "LONG":
            if low <= position.current_stop:
                return ExitSignal(self.name, position.asset, "STOP")
        else:
            if high >= position.current_stop:
                return ExitSignal(self.name, position.asset, "STOP")

        if position.bars_held >= self.MAX_HOLD:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    # ----------------------------------------------------------------------
    # Trailing stop (direction-aware)
    # ----------------------------------------------------------------------
    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        last = df.iloc[-1]
        price = float(last["Close"])
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None
        initial_risk = position.metadata.get("initial_stop_dist", self.STOP_ATR_MULT * atr)
        if initial_risk <= 0:
            initial_risk = self.STOP_ATR_MULT * atr
        tracked = position.metadata.get("tracked_extreme", position.entry_price)

        if position.direction == "LONG":
            if price > tracked:
                tracked = price
                position.metadata["tracked_extreme"] = tracked
            r_mult = (price - position.entry_price) / initial_risk
            new_trail = tracked - self.TRAIL_ATR_MULT * atr
            if r_mult >= self.BE_R and position.current_stop < position.entry_price:
                new_trail = max(new_trail, position.entry_price)
            if new_trail > position.current_stop:
                return new_trail
        else:
            if price < tracked or tracked == 0:
                tracked = price
                position.metadata["tracked_extreme"] = tracked
            r_mult = (position.entry_price - price) / initial_risk
            new_trail = tracked + self.TRAIL_ATR_MULT * atr
            if r_mult >= self.BE_R and position.current_stop > position.entry_price:
                new_trail = min(new_trail, position.entry_price)
            if new_trail < position.current_stop or position.current_stop == 0:
                return new_trail
        return None


class CB_S6_BTC(_CB_S6_Base):
    name = "CB_S6_BTC"
    assets: List[str] = ["BTCUSDT"]


class CB_S6_ETH(_CB_S6_Base):
    name = "CB_S6_ETH"
    assets: List[str] = ["ETHUSDT"]


class CB_S6_SOL(_CB_S6_Base):
    name = "CB_S6_SOL"
    assets: List[str] = ["SOLUSDT"]
