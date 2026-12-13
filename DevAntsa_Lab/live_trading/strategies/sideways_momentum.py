"""
Sideways Regime Strategy: MomentumAcceleration
===============================================
Translated from: DevAntsa_Best_Sideways/T01_MomentumAcceleration_BTC4h_11pct.py

Entry: 3-bar momentum accelerating (mom3 > mom3_prev) AND mom3 > 1%
Exit: Trailing stop + max_hold 50 bars
Direction: LONG
Asset: BTC-4h
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_momentum,
)
from DevAntsa_Lab.live_trading.config import MOMENTUM_ACCELERATION


class MomentumAcceleration(StrategyBase):
    """
    Sideways momentum-acceleration strategy.
    Direction: LONG only.
    Exit: Trailing stop + max hold 50 bars.
    """

    name = "MomentumAcceleration"
    regime = "sideways"
    direction = "LONG"
    assets: List[str] = ["BTCUSDT"]
    timeframe = "240"  # 4h

    mom_bars: int = MOMENTUM_ACCELERATION["mom_bars"]              # 3
    mom_threshold: float = MOMENTUM_ACCELERATION["mom_threshold"]  # 0.010
    stop_atr_mult: float = MOMENTUM_ACCELERATION["stop_atr_mult"]  # 2.5
    trail_atr_mult: float = MOMENTUM_ACCELERATION["trail_atr_mult"]  # 2.0
    max_hold: int = MOMENTUM_ACCELERATION["max_hold"]              # 50
    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        # mom3 = close / close.shift(3) - 1
        df["mom3"] = calculate_momentum(df["Close"], self.mom_bars)
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        """
        Backtest logic (T01):
            cond1 = self.mom3[-1] > self.mom3[-2]   (momentum accelerating)
            cond2 = self.mom3[-1] > 0.010            (positive threshold)
        """
        if len(df) < self.mom_bars + 3:
            return None

        last = df.iloc[-1]
        prev = df.iloc[-2]
        atr = last["ATR_14"]

        if pd.isna(atr) or pd.isna(last["mom3"]) or pd.isna(prev["mom3"]):
            return None

        cond1 = last["mom3"] > prev["mom3"]
        cond2 = last["mom3"] > self.mom_threshold

        if cond1 and cond2:
            entry_price = last["Close"]
            stop_distance = self.stop_atr_mult * atr
            if stop_distance <= 0:
                stop_distance = entry_price * 0.01
            stop_price = entry_price - stop_distance
            stop_dist_pct = stop_distance / entry_price
            return Signal(
                strategy_name=self.name,
                regime=self.regime,
                direction=self.direction,
                asset="",
                entry_price=entry_price,
                stop_price=stop_price,
                stop_distance_pct=stop_dist_pct,
                metadata={"highest_since_entry": last["High"]},
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        """
        Backtest logic (T01):
            exit_condition = self.data.Close[-1] < self.trailing_stop
            if bars_held >= 50:
                exit_condition = True
        """
        last = df.iloc[-1]

        # Trailing stop
        if last["Close"] < position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """
        Backtest logic (T01):
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]
                new_stop = self.highest_since_entry - (2.0 * self.atr[-1])
                self.trailing_stop = max(self.trailing_stop, new_stop)
        """
        last = df.iloc[-1]
        atr = last["ATR_14"]
        if pd.isna(atr) or atr <= 0:
            return None

        highest = position.metadata.get("highest_since_entry", position.entry_price)
        if last["High"] > highest:
            highest = last["High"]
            position.metadata["highest_since_entry"] = highest

        new_stop = highest - (self.trail_atr_mult * atr)
        if new_stop > position.current_stop:
            return new_stop
        return None
