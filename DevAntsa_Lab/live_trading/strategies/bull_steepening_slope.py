"""
Bull Regime Strategy: SteepeningSlopeBreakout
=============================================
Translated from: B16_SteepeningSlopeBreakout_SOL4h
Portfolio v10 sweep-optimized: SOL-4h, S=1.48, DD=-3.3%

Entry (4 conditions -- ALL required):
    1. EMA(21) slope (3-bar diff) > 2.0x rolling(20) avg slope
    2. Close > EMA(21)
    3. Close > SMA(200)
    4. Volume > 2.0x avg(20)

Exit:
    - Signal: slope < avg_slope OR close < EMA(21)
    - Adaptive trailing stop (tightens as profit grows)
    - Stop: 2.5x ATR(14). Max hold: 150.
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_ema,
)
from DevAntsa_Lab.live_trading.config import STEEPENING_SLOPE_BREAKOUT


class SteepeningSlopeBreakout(StrategyBase):

    name = "SteepeningSlopeBreakout"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "240"  # 4h
    min_bars = 250     # SMA(200) needs 200+ bars; request 250 for buffer

    ema_span: int = STEEPENING_SLOPE_BREAKOUT["ema_span"]              # 21
    slope_period: int = STEEPENING_SLOPE_BREAKOUT["slope_period"]      # 3
    slope_mult: float = STEEPENING_SLOPE_BREAKOUT["slope_mult"]        # 2.0
    slope_avg_period: int = STEEPENING_SLOPE_BREAKOUT["slope_avg_period"]  # 20
    sma_period: int = STEEPENING_SLOPE_BREAKOUT["sma_period"]          # 200
    vol_avg_period: int = STEEPENING_SLOPE_BREAKOUT["vol_avg_period"]  # 20
    vol_mult: float = STEEPENING_SLOPE_BREAKOUT["vol_mult"]            # 2.0
    atr_period: int = STEEPENING_SLOPE_BREAKOUT["atr_period"]          # 14
    stop_atr_mult: float = STEEPENING_SLOPE_BREAKOUT["stop_atr_mult"]  # 2.5
    max_hold: int = STEEPENING_SLOPE_BREAKOUT["max_hold"]              # 150

    # Adaptive trail thresholds
    trail_tight_r: float = STEEPENING_SLOPE_BREAKOUT["trail_tight_r"]       # 3.0
    trail_mid_r: float = STEEPENING_SLOPE_BREAKOUT["trail_mid_r"]           # 1.5
    trail_tight_mult: float = STEEPENING_SLOPE_BREAKOUT["trail_tight_mult"] # 2.0
    trail_mid_mult: float = STEEPENING_SLOPE_BREAKOUT["trail_mid_mult"]     # 2.5
    trail_wide_mult: float = STEEPENING_SLOPE_BREAKOUT["trail_wide_mult"]   # 3.0

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["ATR_14"] = calculate_atr(df, self.atr_period)
        df["EMA_21"] = calculate_ema(df["Close"], self.ema_span)
        df["SMA_200"] = df["Close"].rolling(self.sma_period).mean()
        df["vol_avg_20"] = df["Volume"].rolling(self.vol_avg_period).mean()
        # EMA slope: 3-bar difference of EMA(21)
        df["ema_slope"] = df["EMA_21"] - df["EMA_21"].shift(self.slope_period)
        # Rolling average of absolute slope
        df["avg_slope"] = df["ema_slope"].abs().rolling(self.slope_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["EMA_21", "SMA_200", "vol_avg_20", "ema_slope", "avg_slope"]:
            if pd.isna(last[col]):
                return None

        # 4 entry conditions
        cond1 = last["ema_slope"] > self.slope_mult * last["avg_slope"]
        cond2 = last["Close"] > last["EMA_21"]
        cond3 = last["Close"] > last["SMA_200"]
        cond4 = last["Volume"] > self.vol_mult * last["vol_avg_20"]

        if cond1 and cond2 and cond3 and cond4:
            entry_price = last["Close"]
            stop_dist = self.stop_atr_mult * atr
            stop_price = entry_price - stop_dist
            stop_dist_pct = stop_dist / entry_price
            return Signal(
                strategy_name=self.name,
                regime=self.regime,
                direction=self.direction,
                asset="",
                entry_price=entry_price,
                stop_price=stop_price,
                stop_distance_pct=stop_dist_pct,
                metadata={
                    "highest_since_entry": last["High"],
                    "initial_stop_dist": stop_dist,
                },
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]

        # Trailing stop hit (use Low for LONG)
        if last["Low"] <= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Signal exits: slope < avg_slope OR close < EMA(21)
        if not pd.isna(last.get("ema_slope", np.nan)) and not pd.isna(last.get("avg_slope", np.nan)):
            if last["ema_slope"] < last["avg_slope"]:
                return ExitSignal(self.name, position.asset, "SIGNAL_SLOPE_DECAY")
        if not pd.isna(last.get("EMA_21", np.nan)):
            if last["Close"] < last["EMA_21"]:
                return ExitSignal(self.name, position.asset, "SIGNAL_BELOW_EMA21")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """
        Adaptive trailing stop -- tightens as profit grows:
            At 3.0R profit -> 2.0x ATR trail
            At 1.5R profit -> 2.5x ATR trail
            Below 1.5R     -> 3.0x ATR trail
        """
        last = df.iloc[-1]
        atr = last.get("ATR_14", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        highest = position.metadata.get("highest_since_entry", position.entry_price)
        if last["High"] > highest:
            highest = last["High"]
            position.metadata["highest_since_entry"] = highest

        # Determine R-multiple of current profit
        initial_stop_dist = position.metadata.get("initial_stop_dist", self.stop_atr_mult * atr)
        if initial_stop_dist <= 0:
            initial_stop_dist = self.stop_atr_mult * atr
        profit = highest - position.entry_price
        r_mult = profit / initial_stop_dist if initial_stop_dist > 0 else 0

        # Adaptive ATR multiplier
        if r_mult >= self.trail_tight_r:
            trail_mult = self.trail_tight_mult
        elif r_mult >= self.trail_mid_r:
            trail_mult = self.trail_mid_mult
        else:
            trail_mult = self.trail_wide_mult

        new_stop = highest - (trail_mult * atr)
        if new_stop > position.current_stop:
            return new_stop
        return None
