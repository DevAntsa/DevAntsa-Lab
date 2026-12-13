"""
Slot #11: CB49_v14 RegimeRiderPyramid — recovery-zone breakout with 2-unit pyramid.

Translated verbatim from:
  Claude_RBI_results/strategies/CB49_v14_RegimeRiderPyramid_QUAL_SOL_122pct.py

Deploy posture (2026-05-07):
  - 2-unit pyramid (initial entry + 1 add at +1R favorable)
  - 50% sizing: unit 1 = 1.25% risk, unit 2 = 0.625% (half-size pyramid)
  - DD -6.7% backtest at full 2-unit (so ~-3.4% at 50% sizing)
  - BTC ~×2.5 baseline return, SOL ~×3+ at 2-unit pyramid

Validated v14 source params:
  - Risk: 2.5% per first unit (validated full-sizing target)
  - Pyramid: half-size additional unit fires when r_mult > +1R favorable
  - MAX_HOLD: 500 bars (~83 days, but rarely reached — regime-exit dominates)
  - Cooldown: 0 (continuous re-entry while in zone)
  - CONTINUOUS_ENTRY: True (fire on every bar in zone, not just transition-in)
  - Stop: 2.5x ATR. Trail: 3.5x ATR (regime-rider wide trail)
  - Break-even at 0.8R
  - Regime exit: close immediately if MC_DIST drops below MC_LOW - 0.03

Macro recovery zone (all 3 must hold simultaneously):
  - MC_DIST in [-0.05, +0.10]    (total crypto MC distance from SMA200)
  - BTC_VOL_RATIO ≥ 1.20          (BTC daily-volume / SMA50 ratio)
  - FNG in [40, 70]               (Fear & Greed neutral-to-recovery zone)
  - Plus: Price > SMA200 (asset-level uptrend filter)

Pyramid integration:
  - check_entry returns the FIRST unit (regular entry path)
  - check_pyramid_add returns subsequent units when r_mult > 1.0 favorable
    AND macro gates still hold AND units_filled < CB49_V14_PYRAMID_UNITS
  - position_manager.Position holds pyramid_units list (per-unit state)
  - Single shared current_stop trails the whole stack

Direction: LONG-only.
"""
from __future__ import annotations
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import calculate_atr, calculate_sma
from DevAntsa_Lab.live_trading.strategies_v15._helpers import ensure_datetime_index, fetch_ohlcv_with_dt_index
from DevAntsa_Lab.live_trading.config import (
    CB49_V14_RISK_PCT,
    CB49_V14_PYRAMID_UNITS,
    CB49_V14_PYRAMID_TRIGGER_R,
    CB49_V14_PYRAMID_SIZE_FRAC,
    CB49_V14_MAX_HOLD,
    CB49_V14_COOLDOWN,
    CB49_V14_CONTINUOUS_ENTRY,
    CB49_V14_STOP_ATR_MULT,
    CB49_V14_TRAIL_ATR_MULT,
    CB49_V14_BE_R,
    CB49_V14_REGIME_EXIT_BUFFER,
    CB49_V14_MC_LOW,
    CB49_V14_MC_HIGH,
    CB49_V14_VOL_MIN,
    CB49_V14_FNG_LOW,
    CB49_V14_FNG_HIGH,
)

logger = logging.getLogger(__name__)

# Macro circulating-supply estimates (matches CB49_v14 source)
BTC_SUPPLY = 19_700_000
ETH_SUPPLY = 120_000_000
SOL_SUPPLY = 575_000_000


class _CB49_v14_Base(StrategyBase):
    """
    Recovery-zone breakout LONG strategy with 2-unit pyramid + regime-driven exits.
    Subclasses set ASSET to one of "BTCUSDT" | "ETHUSDT" | "SOLUSDT".
    """

    regime = "bull"
    direction = "LONG"
    timeframe = "240"
    min_bars = 250

    has_trailing_stop = True
    has_target_exit = False

    # Macro gates (validated v14)
    MC_LOW = CB49_V14_MC_LOW
    MC_HIGH = CB49_V14_MC_HIGH
    VOL_MIN = CB49_V14_VOL_MIN
    FNG_LOW = CB49_V14_FNG_LOW
    FNG_HIGH = CB49_V14_FNG_HIGH

    # Risk / pyramid
    RISK_PCT = CB49_V14_RISK_PCT             # 50% sizing live (= half of full target)
    MAX_UNITS = CB49_V14_PYRAMID_UNITS       # 2-unit (DD -6.7%)
    PYRAMID_TRIGGER_R = CB49_V14_PYRAMID_TRIGGER_R  # add unit when r_mult > +1R
    PYRAMID_SIZE_FRAC = CB49_V14_PYRAMID_SIZE_FRAC  # 0.5 = half size for pyramid

    # Stop / trail (v14 regime-rider widths)
    STOP_MULT = CB49_V14_STOP_ATR_MULT
    TRAIL_MULT = CB49_V14_TRAIL_ATR_MULT
    BE_R = CB49_V14_BE_R

    # Hold / re-entry (v14 regime-exit-driven)
    MAX_HOLD = CB49_V14_MAX_HOLD
    COOLDOWN = CB49_V14_COOLDOWN
    CONTINUOUS_ENTRY = CB49_V14_CONTINUOUS_ENTRY

    # Regime-exit threshold: MC_LOW - buffer (default -0.05 - 0.03 = -0.08)
    REGIME_EXIT_BUFFER = CB49_V14_REGIME_EXIT_BUFFER

    _FNG_PATH = (
        Path(__file__).resolve().parents[2] / "live_trading" / "data" / "fng_history.csv"
    )

    # Pyramid is implemented — strategy is now safe to instantiate
    _PYRAMID_IMPLEMENTED = True

    def __init__(self) -> None:
        super().__init__()
        self._data_fetcher = None
        self._cooldown_until: Dict[str, datetime] = {}

    def set_data_fetcher(self, data_fetcher) -> None:
        self._data_fetcher = data_fetcher

    # -- Cooldown lifecycle (called by main_loop on position close) --------
    def register_exit(self, asset: str, exit_time: datetime) -> None:
        cooldown_hours = self.COOLDOWN * 4
        if cooldown_hours == 0:
            return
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
    # Macro composite — fetch BTC/ETH/SOL prices, total MC distance from SMA200,
    # BTC volume ratio, FNG.
    # ----------------------------------------------------------------------
    def _build_macro_df(self, target_index: pd.DatetimeIndex) -> pd.DataFrame:
        if self._data_fetcher is None:
            raise RuntimeError("CB49_v14 requires data_fetcher")

        btc = fetch_ohlcv_with_dt_index(self._data_fetcher, "BTCUSDT", "240", limit=2200)
        eth = fetch_ohlcv_with_dt_index(self._data_fetcher, "ETHUSDT", "240", limit=2200)
        sol = fetch_ohlcv_with_dt_index(self._data_fetcher, "SOLUSDT", "240", limit=2200)
        for df, name in [(btc, "BTC"), (eth, "ETH"), (sol, "SOL")]:
            if df is None or len(df) < 200:
                raise RuntimeError(f"Insufficient {name} 4h history")

        idx = btc.index
        mc = (btc["Close"] * BTC_SUPPLY
              + eth["Close"].reindex(idx).ffill() * ETH_SUPPLY
              + sol["Close"].reindex(idx).ffill() * SOL_SUPPLY)
        mc_daily = mc.resample("1D").last()
        mc_sma200_daily = mc_daily.rolling(200).mean()
        daily_idx = idx.floor("D")
        mc_sma200_4h = pd.Series(
            mc_sma200_daily.reindex(daily_idx).values, index=idx
        ).ffill()
        mc_dist = (mc - mc_sma200_4h) / mc_sma200_4h

        btc_vol_day = btc["Volume"].resample("1D").sum()
        btc_vol_sma50 = btc_vol_day.rolling(50).mean()
        btc_vol_ratio = pd.Series(
            (btc_vol_day / btc_vol_sma50).reindex(daily_idx).values, index=idx
        ).ffill()

        fng_4h = self._build_fng_series(idx)

        macro = pd.DataFrame({
            "MC_DIST": mc_dist.values,
            "BTC_VOL_RATIO": btc_vol_ratio.values,
            "FNG": fng_4h.values,
        }, index=idx)

        if target_index.tz is None:
            target_tz = target_index.tz_localize("UTC")
        else:
            target_tz = target_index
        macro_aligned = macro.reindex(target_tz, method="ffill")
        macro_aligned.index = target_index
        return macro_aligned

    def _build_fng_series(self, four_h_index: pd.DatetimeIndex) -> pd.Series:
        if not self._FNG_PATH.exists():
            logger.warning("CB49_v14: FNG history missing at %s — no entries possible", self._FNG_PATH)
            return pd.Series(np.nan, index=four_h_index)
        try:
            fng = pd.read_csv(self._FNG_PATH, parse_dates=["date"])
        except Exception as exc:
            logger.warning("CB49_v14: FNG load failed %s — no entries possible", exc)
            return pd.Series(np.nan, index=four_h_index)
        if fng["date"].dt.tz is None:
            fng["date"] = fng["date"].dt.tz_localize("UTC")
        fng = fng.set_index("date").sort_index()
        daily_idx = four_h_index.floor("D")
        fng_4h = pd.Series(
            fng["fng"].reindex(daily_idx).values, index=four_h_index
        ).ffill()
        return fng_4h

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        if not isinstance(df.index, pd.DatetimeIndex):
            converted = ensure_datetime_index(df, source_name=f"CB49_v14-{self.assets[0]}")
            df.index = converted.index
            if "Timestamp" in df.columns:
                df.drop(columns=["Timestamp"], inplace=True)
        elif df.index.tz is None:
            df.index = df.index.tz_localize("UTC")

        self.compute_common_indicators(df)
        df["ATR"] = calculate_atr(df, 14)
        df["SMA_200"] = calculate_sma(df["Close"], 200)
        try:
            macro = self._build_macro_df(df.index)
            df["MC_DIST"] = macro["MC_DIST"].values
            df["BTC_VOL_RATIO"] = macro["BTC_VOL_RATIO"].values
            df["FNG"] = macro["FNG"].values
        except Exception as exc:
            logger.warning("CB49_v14 macro build failed: %s — emitting no signals this bar", exc)
            df["MC_DIST"] = np.nan
            df["BTC_VOL_RATIO"] = np.nan
            df["FNG"] = np.nan
        return df

    def _macro_gates_ok(self, last_row: pd.Series) -> bool:
        d = last_row.get("MC_DIST", np.nan)
        v = last_row.get("BTC_VOL_RATIO", np.nan)
        f = last_row.get("FNG", np.nan)
        if pd.isna(d) or pd.isna(v) or pd.isna(f):
            return False
        return (self.MC_LOW <= d <= self.MC_HIGH
                and v >= self.VOL_MIN
                and self.FNG_LOW <= f <= self.FNG_HIGH)

    @staticmethod
    def _get_now_from_df(df: pd.DataFrame) -> datetime:
        ts = df.index[-1]
        if isinstance(ts, pd.Timestamp):
            if ts.tzinfo is None:
                ts = ts.tz_localize("UTC")
            return ts.to_pydatetime()
        return datetime.now(timezone.utc)

    # ----------------------------------------------------------------------
    # Entry (first pyramid unit)
    # ----------------------------------------------------------------------
    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 210:
            return None
        last = df.iloc[-1]
        atr = last.get("ATR", np.nan)
        sma200 = last.get("SMA_200", np.nan)
        if pd.isna(atr) or atr <= 0 or pd.isna(sma200):
            return None
        price = float(last["Close"])
        if price <= sma200:
            return None
        if not self._macro_gates_ok(last):
            return None

        asset = self.assets[0] if self.assets else None
        if asset is not None and self._is_in_cooldown(asset, self._get_now_from_df(df)):
            return None

        stop_dist = self.STOP_MULT * atr
        if stop_dist <= 0:
            return None
        return Signal(
            strategy_name=self.name,
            regime=self.regime,
            direction="LONG",
            asset="",
            entry_price=price,
            stop_price=price - stop_dist,
            stop_distance_pct=stop_dist / price,
            metadata={
                "risk_pct": self.RISK_PCT,
                "initial_stop_dist": stop_dist,
                "entry_atr": atr,
                "entry_mc_dist": float(last["MC_DIST"]),
                "entry_btc_vol_ratio": float(last["BTC_VOL_RATIO"]),
                "entry_fng": float(last["FNG"]),
                "highest_since_entry": price,
            },
        )

    # ----------------------------------------------------------------------
    # Pyramid add (subsequent units, called from signal_engine.collect_pyramid_signals)
    # ----------------------------------------------------------------------
    def check_pyramid_add(self, df: pd.DataFrame, position) -> Optional[Signal]:
        """
        Fire an additional pyramid unit when:
          - units_filled < MAX_UNITS
          - r_mult (current price vs first-unit entry / initial_risk) > +1R
          - all 3 macro gates still hold
          - price > SMA200 (still in uptrend)
          - direction LONG (this is a LONG-only strategy)
        Source-faithful port of CB49_v14 pyramid trigger.
        """
        if position.direction != "LONG":
            return None
        if position.units_filled >= self.MAX_UNITS:
            return None
        if len(df) < 210:
            return None
        last = df.iloc[-1]
        atr = last.get("ATR", np.nan)
        sma200 = last.get("SMA_200", np.nan)
        if pd.isna(atr) or atr <= 0 or pd.isna(sma200):
            return None
        price = float(last["Close"])
        if price <= sma200:
            return None
        if not self._macro_gates_ok(last):
            return None

        # r_mult against FIRST-unit entry (matches source: uses initial_risk
        # captured at first entry, not weighted-avg)
        if position.pyramid_units:
            first_unit = position.pyramid_units[0]
            first_entry = first_unit["entry_price"]
            initial_risk = first_unit["initial_risk"]
        else:
            # Position was created without explicit pyramid units — treat the
            # legacy entry as unit 1.
            first_entry = position.entry_price
            initial_risk = position.metadata.get("initial_stop_dist", self.STOP_MULT * atr)
        if initial_risk <= 0:
            return None
        r_mult = (price - first_entry) / initial_risk
        if r_mult < self.PYRAMID_TRIGGER_R:
            return None

        # Pyramid stop_dist: 2.5x ATR at THIS bar (not first-unit's ATR)
        stop_dist = self.STOP_MULT * atr
        if stop_dist <= 0:
            return None

        return Signal(
            strategy_name=self.name,
            regime=self.regime,
            direction="LONG",
            asset=position.asset,
            entry_price=price,
            stop_price=price - stop_dist,    # informational; whole stack uses position.current_stop
            stop_distance_pct=stop_dist / price,
            metadata={
                "pyramid_add": True,
                "max_units": self.MAX_UNITS,
                "pyramid_size_frac": self.PYRAMID_SIZE_FRAC,
                "risk_pct": self.RISK_PCT,    # unit-1 risk; main_loop applies size_frac
                "initial_stop_dist": stop_dist,
                "entry_atr": atr,
                "trigger_r_mult": r_mult,
            },
        )

    # ----------------------------------------------------------------------
    # Exit (LONG only — stop, regime exit, or max hold)
    # ----------------------------------------------------------------------
    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        low = float(last["Low"])
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        # Stop hit (single shared stop trails entire pyramid stack)
        if low <= position.current_stop:
            return ExitSignal(self.name, position.asset, "STOP")

        # Regime exit: MC dropped below MC_LOW - buffer (this is the v14
        # innovation that makes 500-bar MAX_HOLD safe)
        mc_dist = last.get("MC_DIST", np.nan)
        if not pd.isna(mc_dist) and mc_dist < (self.MC_LOW - self.REGIME_EXIT_BUFFER):
            return ExitSignal(self.name, position.asset, "REGIME_EXIT")

        if position.bars_held >= self.MAX_HOLD:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")
        return None

    # ----------------------------------------------------------------------
    # Trailing stop (LONG only — single shared stop for whole pyramid stack)
    # ----------------------------------------------------------------------
    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        last = df.iloc[-1]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None
        price = float(last["Close"])

        highest = position.metadata.get("highest_since_entry", position.entry_price)
        if price > highest:
            highest = price
            position.metadata["highest_since_entry"] = highest

        # r_mult vs first-unit entry (source-faithful)
        if position.pyramid_units:
            first_entry = position.pyramid_units[0]["entry_price"]
            initial_risk = position.pyramid_units[0]["initial_risk"]
        else:
            first_entry = position.entry_price
            initial_risk = position.metadata.get("initial_stop_dist", self.STOP_MULT * atr)
        if initial_risk <= 0:
            initial_risk = self.STOP_MULT * atr
        r_mult = (highest - first_entry) / initial_risk

        new_trail = highest - self.TRAIL_MULT * atr
        # Break-even: pull stop up to FIRST-UNIT entry once r_mult >= BE_R
        if r_mult >= self.BE_R and position.current_stop < first_entry:
            new_trail = max(new_trail, first_entry)
        if new_trail > position.current_stop:
            return new_trail
        return None


class CB49_v14_BTC(_CB49_v14_Base):
    name = "CB49_v14_BTC"
    assets: List[str] = ["BTCUSDT"]


class CB49_v14_ETH(_CB49_v14_Base):
    name = "CB49_v14_ETH"
    assets: List[str] = ["ETHUSDT"]


class CB49_v14_SOL(_CB49_v14_Base):
    name = "CB49_v14_SOL"
    assets: List[str] = ["SOLUSDT"]
