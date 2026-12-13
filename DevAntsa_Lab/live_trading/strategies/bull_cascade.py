"""
Bull Regime Strategy: CascadeHighMomentum
=========================================
Translated from: DevAntsa_Best_Bull/T11_CascadeHighMomentum_SHARPE322.py

Entry: Higher High + 4-bar momentum > 1%
Exit: Trailing stop only (no max_hold)
Direction: LONG
Asset: SOL-4h (primary), BTC-4h (tier 1)
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_momentum,
)
from DevAntsa_Lab.live_trading.config import CASCADE_HIGH_MOMENTUM


class CascadeHighMomentum(StrategyBase):
    """
    Bull trend-following strategy.
    Direction: LONG only.
    Exit: Trailing stop based on ATR. No max_hold.
    """

    name = "CascadeHighMomentum"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "240"  # 4h

    mom_bars: int = CASCADE_HIGH_MOMENTUM["mom_bars"]            # 4
    mom_threshold: float = CASCADE_HIGH_MOMENTUM["mom_threshold"]  # 0.010
    stop_atr_mult: float = CASCADE_HIGH_MOMENTUM["stop_atr_mult"]  # 2.5
    trail_atr_mult: float = CASCADE_HIGH_MOMENTUM["trail_atr_mult"]  # 2.0
    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        # momentum_4 = Close / Close.shift(4) - 1
        df["momentum_4"] = calculate_momentum(df["Close"], self.mom_bars)
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        """
        Backtest logic (T11):
            cond1 = self.data.High[-1] > self.data.High[-2]
            cond2 = (self.data.Close[-1] / self.data.Close[-4] - 1) > 0.010
        """
        if len(df) < self.mom_bars + 2:
            return None

        last = df.iloc[-1]
        prev = df.iloc[-2]
        atr = last["ATR_14"]

        if pd.isna(atr) or pd.isna(last["momentum_4"]):
            return None

        hh = last["High"] > prev["High"]
        mom = last["momentum_4"] > self.mom_threshold

        if hh and mom:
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
                asset="",  # filled by signal engine
                entry_price=entry_price,
                stop_price=stop_price,
                stop_distance_pct=stop_dist_pct,
                metadata={"highest_since_entry": last["High"]},
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        """
        Backtest logic (T11):
            if self.data.Close[-1] < self.trailing_stop:
                self.position.close()
        No max_hold in backtest.
        """
        last = df.iloc[-1]
        if last["Close"] < position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")
        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """
        Backtest logic (T11):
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
