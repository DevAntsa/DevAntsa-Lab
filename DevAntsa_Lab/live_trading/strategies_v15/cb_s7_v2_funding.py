"""
Slot #14: CB-S7-v2 Funding Persistence (R4 vol-gated) — bidirectional momentum
on sustained cross-asset funding skew.

Translated verbatim from:
  Claude_RBI_results/strategies/CB_S7v2_FundingRefine.py (R4 + vol-gate)

Sharpe 2.00, DD -4.4%, H gate cleaned (worst×avg-win 1.06).
8/9 strategy-grade gauntlet PASS.

Signal mechanism:
  funding_avg = (BTC funding + ETH funding) / 2  (per 8h settlement)
  sustain_sign = +1 if funding_avg > +THRESHOLD for N consecutive bars
                 -1 if funding_avg < -THRESHOLD for N consecutive bars
                  0 otherwise
  Direction = momentum (NOT INV): sustain_sign +1 → LONG, -1 → SHORT.
  Vol gate: destination asset 24h-volume Z-score must be > 1.0 to fire.

Multi-asset: signal is shared across BTC + ETH (each their own slot). The
average funding signal is computed once and applied to both destinations.

Timeframe: 4h trade grid; funding rates settle every 8h, broadcast to 4h
via forward-fill (shift +1 bar to prevent look-ahead).

Cooldown: 12 4h bars (48h) per asset.
Stop: 2× ATR. Trail: 2× ATR fixed. BE at 0.8R. MAX_HOLD: 30 bars.

3-month paper-trade caveat — post-hoc direction flip + H gate refinement.
"""
from __future__ import annotations
import logging
import time as _time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import calculate_atr
from DevAntsa_Lab.live_trading.strategies_v15._helpers import ensure_datetime_index
from DevAntsa_Lab.live_trading.config import (
    CB_S7_V2_FUNDING_THRESHOLD,
    CB_S7_V2_PERSISTENCE_BARS,
    CB_S7_V2_VOL_GATE_PCTILE,
    CB_S7_V2_MAX_HOLD,
    CB_S7_V2_COOLDOWN,
    CB_S7_V2_STOP_ATR_MULT,
    CB_S7_V2_TRAIL_ATR_MULT,
    CB_S7_V2_BE_R,
    CB_S7_V2_RISK_PCT,
)

logger = logging.getLogger(__name__)


class _CB_S7_v2_Base(StrategyBase):

    regime = "bull"
    direction = "LONG"
    timeframe = "240"
    min_bars = 250

    has_trailing_stop = True
    has_target_exit = False

    # Per-batch threshold: 0.05% per 8h funding (refined R4 = 5 bps)
    # Note: config stores as 0.05 (= 5%), but the math uses fractional bps.
    # Convert: actual threshold value is 0.0005 (0.05% = 5 bps as decimal).
    FUNDING_THRESHOLD = 0.0005       # 5 bps per 8h
    PERSISTENCE_BARS = CB_S7_V2_PERSISTENCE_BARS
    VOL_GATE_Z = 1.0                 # destination asset 24h vol Z-score floor
    VOL_LOOKBACK_24H = 6             # 6 4h bars = 24h
    VOL_BASELINE_BARS = 60           # 60 4h bars = 10 days for Z baseline
    MAX_HOLD = CB_S7_V2_MAX_HOLD
    COOLDOWN = CB_S7_V2_COOLDOWN
    STOP_ATR_MULT = CB_S7_V2_STOP_ATR_MULT
    TRAIL_ATR_MULT = CB_S7_V2_TRAIL_ATR_MULT
    BE_R = CB_S7_V2_BE_R
    RISK_PCT = CB_S7_V2_RISK_PCT

    # Funding-history fetch caching (shared across asset subclasses via classvar).
    _funding_cache: Dict[str, pd.Series] = {}
    _funding_cache_ts: Dict[str, float] = {}
    _FUNDING_TTL_SEC = 300           # 5 min cache (funding settles 3×/day)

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
    # Funding fetch with TTL cache (class-level shared across subclasses)
    # ----------------------------------------------------------------------
    def _get_funding_series(self, symbol: str, n_recent: int = 50) -> pd.Series:
        """Fetch last n_recent 8h funding rates as a tz-aware UTC Series."""
        now = _time.time()
        cached = self._funding_cache.get(symbol)
        cached_ts = self._funding_cache_ts.get(symbol, 0)
        if cached is not None and (now - cached_ts) < self._FUNDING_TTL_SEC:
            return cached

        if self._data_fetcher is None:
            raise RuntimeError("CB-S7-v2 requires data_fetcher")
        history = self._data_fetcher.get_funding_history(symbol, limit=n_recent)
        if not history:
            raise RuntimeError(f"Empty funding history for {symbol}")
        idx = pd.DatetimeIndex([h["timestamp"] for h in history])
        if idx.tz is None:
            idx = idx.tz_localize("UTC")
        vals = [float(h["fundingRate"]) for h in history]
        series = pd.Series(vals, index=idx).sort_index()
        # Cache
        type(self)._funding_cache[symbol] = series
        type(self)._funding_cache_ts[symbol] = now
        return series

    @staticmethod
    def _make_sustain_sign(funding_8h: pd.Series, threshold: float, sustain: int) -> pd.Series:
        """
        Walk the 8h funding series and emit +1/-1/0 sustain sign.
        Faithful port of CB_S7v2_FundingRefine.make_sustain_sign.
        """
        sig = pd.Series(0, index=funding_8h.index, dtype=int)
        pos = neg = 0
        for ts, v in funding_8h.items():
            if v > threshold:
                pos += 1
                neg = 0
            elif v < -threshold:
                neg += 1
                pos = 0
            else:
                pos = neg = 0
            if pos >= sustain:
                sig.loc[ts] = 1
            elif neg >= sustain:
                sig.loc[ts] = -1
        return sig

    def _build_skew_sign_series(self, target_index: pd.DatetimeIndex) -> pd.Series:
        """
        Build the SHARED funding-skew sustain signal (avg of BTC + ETH funding)
        on the 4h target_index. Shifted by 1 bar to prevent look-ahead.
        """
        btc_funding = self._get_funding_series("BTCUSDT")
        eth_funding = self._get_funding_series("ETHUSDT")
        common = btc_funding.index.intersection(eth_funding.index).sort_values()
        if len(common) < self.PERSISTENCE_BARS + 2:
            raise RuntimeError("Insufficient overlapping funding history")
        avg_8h = (btc_funding.reindex(common) + eth_funding.reindex(common)) / 2
        sustain_8h = self._make_sustain_sign(
            avg_8h, self.FUNDING_THRESHOLD, self.PERSISTENCE_BARS
        )
        # Forward-fill to 4h grid, shift +1 bar
        if target_index.tz is None:
            target_tz = target_index.tz_localize("UTC")
        else:
            target_tz = target_index
        sustain_4h = sustain_8h.reindex(target_tz, method="ffill").fillna(0)
        sustain_4h = sustain_4h.shift(1).fillna(0)
        sustain_4h.index = target_index
        return sustain_4h

    @staticmethod
    def _compute_volume_z(df: pd.DataFrame, lookback_24h: int, baseline_bars: int) -> pd.Series:
        """24h-rolling-sum volume Z-score over baseline_bars window."""
        vol_24h = df["Volume"].rolling(lookback_24h).sum()
        vol_mean = vol_24h.rolling(baseline_bars).mean()
        vol_std = vol_24h.rolling(baseline_bars).std()
        return (vol_24h - vol_mean) / vol_std

    # ----------------------------------------------------------------------
    # Indicators
    # ----------------------------------------------------------------------
    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        if not isinstance(df.index, pd.DatetimeIndex):
            converted = ensure_datetime_index(df, source_name=f"CB-S7-v2-{self.assets[0]}")
            df.index = converted.index
            if "Timestamp" in df.columns:
                df.drop(columns=["Timestamp"], inplace=True)
        elif df.index.tz is None:
            df.index = df.index.tz_localize("UTC")

        self.compute_common_indicators(df)
        df["ATR"] = calculate_atr(df, 14)

        try:
            skew_sign = self._build_skew_sign_series(df.index)
        except Exception as exc:
            logger.warning("CB-S7-v2 skew-sign build failed: %s — emitting no signals this bar", exc)
            skew_sign = pd.Series(0, index=df.index, dtype=int)
        df["SKEW_SIGN"] = skew_sign.values

        try:
            vol_z = self._compute_volume_z(df, self.VOL_LOOKBACK_24H, self.VOL_BASELINE_BARS)
            # Shift +1 bar to prevent same-bar look-ahead on volume
            vol_z = vol_z.shift(1)
        except Exception:
            vol_z = pd.Series(np.nan, index=df.index)
        df["VOL_Z"] = vol_z.values
        return df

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
        sign = last.get("SKEW_SIGN", 0)
        if sign == 0 or pd.isna(sign):
            return None

        # Vol-gate: destination asset 24h-volume Z must be ≥ VOL_GATE_Z
        vz = last.get("VOL_Z", np.nan)
        if pd.isna(vz) or vz < self.VOL_GATE_Z:
            return None

        # Cooldown gate
        asset = self.assets[0] if self.assets else None
        if asset is not None:
            now = self._get_now_from_df(df)
            if self._is_in_cooldown(asset, now):
                return None

        direction = "LONG" if sign > 0 else "SHORT"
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
                "entry_sign": int(sign),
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


class CB_S7_v2_BTC(_CB_S7_v2_Base):
    name = "CB_S7_v2_BTC"
    assets: List[str] = ["BTCUSDT"]


class CB_S7_v2_ETH(_CB_S7_v2_Base):
    name = "CB_S7_v2_ETH"
    assets: List[str] = ["ETHUSDT"]
