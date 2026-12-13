"""
Bull Strategy: VolumeWeightedTSMOM (v11)
=========================================
SOL-4h, LONG. Volume-weighted time-series momentum crossover.

Entry (all 3 required):
    1. Close > SMA(200)
    2. SMA(50) > SMA(200)
    3. VW-TSMOM crosses above -0.01 from below

VW-TSMOM = rolling sum of (bar_return * relative_volume) over lookback window.
Relative volume = volume / avg_volume(lookback), clipped at 1.

Exit: R-based adaptive trail, 3-stage partials, loser cuts, max hold 50
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import (
    calculate_sma, calculate_atr,
)


class VolumeWeightedTSMOM(StrategyBase):

    name = "VolumeWeightedTSMOM"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "240"
    min_bars = 250

    has_trailing_stop = True
    has_target_exit = False

    # Trend gate
    SMA_TREND = 200
    SMA_FAST = 50
    ATR_PERIOD = 14

    # VW-TSMOM
    TSMOM_LOOKBACK = 18
    TSMOM_THRESHOLD = -0.01

    # Risk / position sizing
    ATR_STOP_MULT = 2.0
    RISK_PCT = 0.015
    POS_CAP = 0.7

    # Loser cuts
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0

    # Max hold
    MAX_HOLD = 50

    # Break-even
    BE_THRESHOLD_R = 1.0

    # Adaptive trail (R-based)
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0

    # Three-stage partial cascade
    STAGE1_R = 1.5
    STAGE1_PCT = 0.20
    STAGE2_R = 2.5
    STAGE2_PCT = 0.25
    STAGE3_R = 3.5
    STAGE3_PCT = 0.35

    # ------------------------------------------------------------------
    # Indicators
    # ------------------------------------------------------------------

    @staticmethod
    def _calc_vw_tsmom(close: pd.Series, volume: pd.Series, lookback: int) -> pd.Series:
        """Volume-weighted time-series momentum."""
        bar_return = close.pct_change()
        avg_vol = volume.rolling(lookback).mean()
        rel_vol = volume / avg_vol.clip(lower=1)
        vw_return = bar_return * rel_vol
        return vw_return.rolling(lookback).sum()

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = calculate_sma(df["Close"], self.SMA_TREND)
        df["SMA_50"] = calculate_sma(df["Close"], self.SMA_FAST)
        df["ATR"] = calculate_atr(df, self.ATR_PERIOD)
        df["vw_tsmom"] = self._calc_vw_tsmom(df["Close"], df["Volume"], self.TSMOM_LOOKBACK)
        df["vw_tsmom_prev"] = df["vw_tsmom"].shift(1)
        return df

    # ------------------------------------------------------------------
    # Entry
    # ------------------------------------------------------------------

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.SMA_TREND + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR"]
        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "SMA_50", "vw_tsmom", "vw_tsmom_prev"]:
            if pd.isna(last.get(col, np.nan)):
                return None

        price = last["Close"]

        # Gate 1: Price above long-term trend
        if price <= last["SMA_200"]:
            return None
        # Gate 2: Uptrend confirmation
        if last["SMA_50"] <= last["SMA_200"]:
            return None
        # Gate 3: VW-TSMOM crossover above threshold
        if not (last["vw_tsmom_prev"] <= self.TSMOM_THRESHOLD
                and last["vw_tsmom"] > self.TSMOM_THRESHOLD):
            return None

        stop_dist = self.ATR_STOP_MULT * atr
        if stop_dist <= 0:
            return None
        stop_price = price - stop_dist

        return Signal(
            strategy_name=self.name,
            regime=self.regime,
            direction=self.direction,
            asset="",
            entry_price=price,
            stop_price=stop_price,
            stop_distance_pct=stop_dist / price,
            metadata={
                "risk_pct": self.RISK_PCT,
                "pos_cap": self.POS_CAP,
                "initial_stop_dist": stop_dist,
                "highest_since_entry": last["High"],
                "partial_stage": 0,
            },
        )

    # ------------------------------------------------------------------
    # Exit
    # ------------------------------------------------------------------

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        price = last["Close"]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        initial_risk = position.metadata.get("initial_stop_dist", self.ATR_STOP_MULT * atr)
        if initial_risk <= 0:
            initial_risk = self.ATR_STOP_MULT * atr
        r_mult = (price - position.entry_price) / initial_risk

        # 1. Trailing stop hit
        if last["Low"] <= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # 2. Deep loser cut
        if position.bars_held >= self.DEEP_LOSER_BAR and r_mult <= self.DEEP_LOSER_R:
            return ExitSignal(self.name, position.asset, "DEEP_LOSER")

        # 3. Moderate loser cut
        if position.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
            return ExitSignal(self.name, position.asset, "MOD_LOSER")

        # 4. Max hold
        if position.bars_held >= self.MAX_HOLD:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        # 5-7. Three-stage partial cascade
        stage = position.metadata.get("partial_stage", 0)
        if stage < 1 and r_mult >= self.STAGE1_R:
            return ExitSignal(self.name, position.asset, "PARTIAL_S1", metadata={
                "partial": True, "close_pct": self.STAGE1_PCT,
                "update_metadata": {"partial_stage": 1},
            })
        if stage < 2 and r_mult >= self.STAGE2_R:
            return ExitSignal(self.name, position.asset, "PARTIAL_S2", metadata={
                "partial": True, "close_pct": self.STAGE2_PCT,
                "update_metadata": {"partial_stage": 2},
            })
        if stage < 3 and r_mult >= self.STAGE3_R:
            return ExitSignal(self.name, position.asset, "PARTIAL_S3", metadata={
                "partial": True, "close_pct": self.STAGE3_PCT,
                "update_metadata": {"partial_stage": 3},
            })

        return None

    # ------------------------------------------------------------------
    # Trailing stop
    # ------------------------------------------------------------------

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        last = df.iloc[-1]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        # Track highest price since entry
        highest = position.metadata.get("highest_since_entry", position.entry_price)
        if last["High"] > highest:
            highest = last["High"]
            position.metadata["highest_since_entry"] = highest

        # R-multiple based on highest price
        initial_risk = position.metadata.get("initial_stop_dist", self.ATR_STOP_MULT * atr)
        if initial_risk <= 0:
            initial_risk = self.ATR_STOP_MULT * atr
        r_mult = (highest - position.entry_price) / initial_risk

        # Adaptive trail multiplier
        if r_mult >= self.TRAIL_HIGH_R:
            trail_mult = self.TRAIL_HIGH_MULT
        elif r_mult >= self.TRAIL_MID_R:
            trail_mult = self.TRAIL_MID_MULT
        else:
            trail_mult = self.TRAIL_LOW_MULT

        trail_stop = highest - (trail_mult * atr)

        # 8. Break-even floor: if any partial taken or R >= 1.0, floor at entry
        stage = position.metadata.get("partial_stage", 0)
        be_stop = 0.0
        if stage > 0 or r_mult >= self.BE_THRESHOLD_R:
            be_stop = position.entry_price

        new_stop = max(trail_stop, be_stop)

        if new_stop > position.current_stop:
            return new_stop
        return None
