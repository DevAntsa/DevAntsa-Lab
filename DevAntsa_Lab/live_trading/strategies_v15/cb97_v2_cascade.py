"""
Slot #15: CB97-v2 Cross-Asset Cascade (vol-gated) — bidirectional momentum.

Translated verbatim from:
  Claude_RBI_results/strategies/CB97v2_CascadeVariants.py

Sharpe 2.54 (+64% over CB97 v1), DD -8.9%, WR 44.9%, 593 trades.
Vol-confirmation gate is the upgrade vs v1.

Signal mechanism:
  leader_ret = leader.pct_change(LOOKBACK)
  follower_signal = sign(leader_ret) if abs(leader_ret) >= THRESHOLD AND
                    follower 24h-volume Z >= 1.0
                    else 0
  Direction = momentum (follow leader's direction).

For ETH follower: leader = SOL (source-asset cascade).
For SOL follower: leader = ETH.

Pair directions chosen to match CB97 baseline (ETH→SOL) plus its mirror.
The vol-gate cleanly improves both directions per CB97-v2 sweep.

Cooldown: 6 4h bars (24h) per asset.
Stop/trail: 2× ATR. BE 0.8R. MAX_HOLD: 12 bars (= 2 days, faster than CB-S5/CB-S6).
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
    CB97_V2_CASCADE_LOOKBACK,
    CB97_V2_CASCADE_THRESHOLD,
    CB97_V2_VOL_CONFIRM_RATIO,
    CB97_V2_MAX_HOLD,
    CB97_V2_COOLDOWN,
    CB97_V2_STOP_ATR_MULT,
    CB97_V2_TRAIL_ATR_MULT,
    CB97_V2_BE_R,
    CB97_V2_RISK_PCT,
)

logger = logging.getLogger(__name__)


class _CB97_v2_Base(StrategyBase):

    regime = "sideways"
    direction = "LONG"
    timeframe = "240"
    min_bars = 250

    has_trailing_stop = True
    has_target_exit = False

    LEADER: Optional[str] = None      # set by subclass: "BTCUSDT" | "ETHUSDT" | "SOLUSDT"

    LOOKBACK = CB97_V2_CASCADE_LOOKBACK
    THRESHOLD = CB97_V2_CASCADE_THRESHOLD
    VOL_GATE_Z = 1.0                   # destination 24h vol Z floor
    VOL_LOOKBACK_24H = 6
    VOL_BASELINE_BARS = 60
    MAX_HOLD = CB97_V2_MAX_HOLD
    COOLDOWN = CB97_V2_COOLDOWN
    STOP_ATR_MULT = CB97_V2_STOP_ATR_MULT
    TRAIL_ATR_MULT = CB97_V2_TRAIL_ATR_MULT
    BE_R = CB97_V2_BE_R
    RISK_PCT = CB97_V2_RISK_PCT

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
    # Indicators
    # ----------------------------------------------------------------------
    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        if not isinstance(df.index, pd.DatetimeIndex):
            converted = ensure_datetime_index(df, source_name=f"CB97-v2-{self.assets[0]}")
            df.index = converted.index
            if "Timestamp" in df.columns:
                df.drop(columns=["Timestamp"], inplace=True)
        elif df.index.tz is None:
            df.index = df.index.tz_localize("UTC")

        self.compute_common_indicators(df)
        df["ATR"] = calculate_atr(df, 14)

        # Leader return (LOOKBACK-bar pct_change), shifted +1 bar (no look-ahead)
        try:
            leader_ret_aligned = self._build_leader_return(df.index)
        except Exception as exc:
            logger.warning("CB97-v2 leader-ret build failed: %s — emitting no signals this bar", exc)
            leader_ret_aligned = pd.Series(np.nan, index=df.index)
        df["LEADER_RET"] = leader_ret_aligned.values

        # Volume Z-score on follower's 24h-rolling-sum, shifted +1 bar
        try:
            vol_z = self._compute_volume_z(df)
            vol_z = vol_z.shift(1)
        except Exception:
            vol_z = pd.Series(np.nan, index=df.index)
        df["VOL_Z"] = vol_z.values
        return df

    def _build_leader_return(self, target_index: pd.DatetimeIndex) -> pd.Series:
        if self._data_fetcher is None:
            raise RuntimeError("CB97-v2 requires data_fetcher")
        if self.LEADER is None:
            raise RuntimeError(f"{self.name}: LEADER asset not set")

        leader_4h = fetch_ohlcv_with_dt_index(self._data_fetcher, self.LEADER, "240", limit=2200)
        if leader_4h is None or len(leader_4h) < self.LOOKBACK + 5:
            raise RuntimeError("Insufficient leader 4h history")
        leader_ret = leader_4h["Close"].pct_change(self.LOOKBACK)
        leader_ret_shifted = leader_ret.shift(1)

        if target_index.tz is None:
            target_tz = target_index.tz_localize("UTC")
        else:
            target_tz = target_index
        aligned = leader_ret_shifted.reindex(target_tz, method="ffill")
        aligned.index = target_index
        return aligned

    def _compute_volume_z(self, df: pd.DataFrame) -> pd.Series:
        vol_24h = df["Volume"].rolling(self.VOL_LOOKBACK_24H).sum()
        vol_mean = vol_24h.rolling(self.VOL_BASELINE_BARS).mean()
        vol_std = vol_24h.rolling(self.VOL_BASELINE_BARS).std()
        return (vol_24h - vol_mean) / vol_std

    # ----------------------------------------------------------------------
    # Entry
    # ----------------------------------------------------------------------
    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 70:
            return None
        last = df.iloc[-1]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None
        leader_ret = last.get("LEADER_RET", np.nan)
        if pd.isna(leader_ret) or abs(leader_ret) < self.THRESHOLD:
            return None
        vz = last.get("VOL_Z", np.nan)
        if pd.isna(vz) or vz < self.VOL_GATE_Z:
            return None

        asset = self.assets[0] if self.assets else None
        if asset is not None:
            now = self._get_now_from_df(df)
            if self._is_in_cooldown(asset, now):
                return None

        # Momentum direction (follow leader)
        direction = "LONG" if leader_ret > 0 else "SHORT"
        price = float(last["Close"])
        stop_dist = self.STOP_ATR_MULT * atr
        if stop_dist <= 0:
            return None
        stop_price = price - stop_dist if direction == "LONG" else price + stop_dist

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
                "entry_leader_ret": float(leader_ret),
                "entry_vol_z": float(vz),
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


class CB97_v2_SOL(_CB97_v2_Base):
    """
    SOL follower, ETH leader (CB97-v2 validated pair per R&D handoff).

    R&D handoff (2026-05-06) explicitly specifies CB97 = ETH→SOL momentum
    cascade only. The reverse (SOL→ETH) was tested but did NOT pass validation.
    Only this single class is wired into signal_engine.
    """
    name = "CB97_v2_SOL"
    assets: List[str] = ["SOLUSDT"]
    LEADER = "ETHUSDT"
