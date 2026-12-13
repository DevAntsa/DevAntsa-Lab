"""
Bull Regime Strategy: DualROCAlignment
======================================
Translated from: T10_T11_DualROCAlignment_OPT_v3_38.0pct.py
Portfolio v10 sweep-optimized: BTC-1h, S=1.21, DD=-6.7%

Entry (5 conditions -- ALL required):
    1. Close > SMA(240)                    (bullish trend, sweep: 200->240)
    2. ROC(8) > 2% AND ROC(17) > 0%       (momentum alignment, sweep: 5->8, 14->17)
    3. ROC(8) > ROC(17)                    (short-term accelerating)
    4. Volume > 3.0x 24-bar average        (high conviction, sweep: 20->24)
    5. EMA(14) > EMA(31)                   (stacked EMAs)

Exit:
    - Adaptive trailing stop (tightens as profit grows)
    - Reversal exit: Close < SMA(240) OR ROC(8) < 0%
    - Stop: 1.5x ATR(17) (sweep: 2.0->1.5)
    - Max hold: 200 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_ema, calculate_momentum,
)
from DevAntsa_Lab.live_trading.config import DUAL_ROC_ALIGNMENT


class DualROCAlignment(StrategyBase):

    name = "DualROCAlignment"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["BTCUSDT"]
    timeframe = "60"  # 1h
    min_bars = 290    # SMA(240) needs 240+ bars; request 290 for buffer

    sma_period: int = DUAL_ROC_ALIGNMENT["sma_period"]               # 240
    roc_short_period: int = DUAL_ROC_ALIGNMENT["roc_short_period"]   # 8
    roc_long_period: int = DUAL_ROC_ALIGNMENT["roc_long_period"]     # 17
    roc_short_threshold: float = DUAL_ROC_ALIGNMENT["roc_short_threshold"]  # 0.02
    ema_fast: int = DUAL_ROC_ALIGNMENT["ema_fast"]                   # 14
    ema_slow: int = DUAL_ROC_ALIGNMENT["ema_slow"]                   # 31
    vol_avg_period: int = DUAL_ROC_ALIGNMENT["vol_avg_period"]       # 24
    vol_mult: float = DUAL_ROC_ALIGNMENT["vol_mult"]                 # 3.0
    atr_period: int = DUAL_ROC_ALIGNMENT["atr_period"]               # 17
    stop_atr_mult: float = DUAL_ROC_ALIGNMENT["stop_atr_mult"]      # 1.5
    max_hold: int = DUAL_ROC_ALIGNMENT["max_hold"]                   # 200

    # Adaptive trail thresholds
    trail_tight_r: float = DUAL_ROC_ALIGNMENT["trail_tight_r"]       # 3.0
    trail_mid_r: float = DUAL_ROC_ALIGNMENT["trail_mid_r"]           # 1.5
    trail_tight_mult: float = DUAL_ROC_ALIGNMENT["trail_tight_mult"] # 2.0
    trail_mid_mult: float = DUAL_ROC_ALIGNMENT["trail_mid_mult"]     # 2.5
    trail_wide_mult: float = DUAL_ROC_ALIGNMENT["trail_wide_mult"]   # 3.0

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["ATR_17"] = calculate_atr(df, self.atr_period)
        df["SMA_240"] = df["Close"].rolling(self.sma_period).mean()
        df["ROC_8"] = calculate_momentum(df["Close"], self.roc_short_period)
        df["ROC_17"] = calculate_momentum(df["Close"], self.roc_long_period)
        df["EMA_14"] = calculate_ema(df["Close"], self.ema_fast)
        df["EMA_31"] = calculate_ema(df["Close"], self.ema_slow)
        df["vol_avg_24"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_17"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_240", "ROC_8", "ROC_17", "EMA_14", "EMA_31", "vol_avg_24"]:
            if pd.isna(last[col]):
                return None

        # 5 entry conditions
        cond1 = last["Close"] > last["SMA_240"]
        cond2 = last["ROC_8"] > self.roc_short_threshold and last["ROC_17"] > 0
        cond3 = last["ROC_8"] > last["ROC_17"]
        cond4 = last["Volume"] > self.vol_mult * last["vol_avg_24"]
        cond5 = last["EMA_14"] > last["EMA_31"]

        if cond1 and cond2 and cond3 and cond4 and cond5:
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

        # Reversal exit: Close < SMA240 OR ROC(8) < 0%
        if not pd.isna(last.get("SMA_240", np.nan)):
            if last["Close"] < last["SMA_240"]:
                return ExitSignal(self.name, position.asset, "REVERSAL_SMA240")
        if not pd.isna(last.get("ROC_8", np.nan)):
            if last["ROC_8"] < 0:
                return ExitSignal(self.name, position.asset, "REVERSAL_ROC")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """
        Adaptive trailing stop — tightens as profit grows:
            At 3.0R profit -> 2.0x ATR trail
            At 1.5R profit -> 2.5x ATR trail
            Below 1.5R     -> 3.0x ATR trail
        """
        last = df.iloc[-1]
        atr = last.get("ATR_17", last.get("ATR_14", np.nan))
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
