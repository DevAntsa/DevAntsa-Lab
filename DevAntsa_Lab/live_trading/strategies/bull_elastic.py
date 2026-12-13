"""
Bull Regime Strategy: ElasticReclaim
====================================
Translated from: DevAntsa_Best_Bull/T16_ElasticReclaim_SHARPE321.py

Entry: Previous bar low dipped below EMA15 AND current close reclaimed above previous close
Exit: Trailing stop only (no max_hold)
Direction: LONG
Asset: BTC-4h (diversification from CascadeHighMomentum)
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_ema,
)
from DevAntsa_Lab.live_trading.config import ELASTIC_RECLAIM


class ElasticReclaim(StrategyBase):
    """
    Bull EMA-bounce strategy.
    Direction: LONG only.
    Exit: Trailing stop based on ATR. No max_hold.
    """

    name = "ElasticReclaim"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["BTCUSDT"]
    timeframe = "240"  # 4h

    stop_atr_mult: float = ELASTIC_RECLAIM["stop_atr_mult"]      # 2.5
    trail_atr_mult: float = ELASTIC_RECLAIM["trail_atr_mult"]    # 2.0
    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["EMA_15"] = calculate_ema(df["Close"], 15)
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        """
        Backtest logic (T16):
            cond1 = self.data.Low[-2] < self.ema15[-2]
            cond2 = self.data.Close[-1] > self.data.Close[-2]
        """
        if len(df) < 3:
            return None

        last = df.iloc[-1]
        prev = df.iloc[-2]
        atr = last["ATR_14"]

        if pd.isna(atr) or pd.isna(prev["EMA_15"]):
            return None

        cond1 = prev["Low"] < prev["EMA_15"]
        cond2 = last["Close"] > prev["Close"]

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
        Backtest logic (T16):
            if self.data.Close[-1] < self.trailing_stop:
                self.position.close()
        """
        last = df.iloc[-1]
        if last["Close"] < position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")
        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """
        Backtest logic (T16):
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
