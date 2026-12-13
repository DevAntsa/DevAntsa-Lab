"""
Bear Regime Strategy: ConfluentMomentum
=======================================
Translated from: DevAntsa_Best_Bear/T09_ConfluentMomentum_MULTIASSET_71pct.py

Entry: 8-bar momentum < -2.8% AND 10-bar momentum < -3.4% AND volume surge > 1.60x avg
Exit: TP1 (4.0x stop_dist, close 50%) -> TP2 (7.0x, close rest) -> max_hold 70 bars
Direction: SHORT
Asset: ETH-4h
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_pct_change,
)
from DevAntsa_Lab.live_trading.config import CONFLUENT_MOMENTUM


class ConfluentMomentum(StrategyBase):
    """
    Bear multi-momentum confluence strategy.
    Direction: SHORT only.
    Exit: Two take-profit levels (TP1 at 50%, TP2 at 50%) + max hold.
    """

    name = "ConfluentMomentum"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "240"  # 4h

    mom8_period: int = CONFLUENT_MOMENTUM["mom8_period"]           # 8
    mom8_threshold: float = CONFLUENT_MOMENTUM["mom8_threshold"]   # -0.028
    mom10_period: int = CONFLUENT_MOMENTUM["mom10_period"]         # 10
    mom10_threshold: float = CONFLUENT_MOMENTUM["mom10_threshold"] # -0.034
    vol_surge_mult: float = CONFLUENT_MOMENTUM["vol_surge_mult"]   # 1.60
    vol_avg_period: int = CONFLUENT_MOMENTUM["vol_avg_period"]     # 22
    stop_atr_mult: float = CONFLUENT_MOMENTUM["stop_atr_mult"]    # 2.7
    tp1_mult: float = CONFLUENT_MOMENTUM["tp1_mult"]               # 4.0
    tp2_mult: float = CONFLUENT_MOMENTUM["tp2_mult"]               # 7.0
    max_hold: int = CONFLUENT_MOMENTUM["max_hold"]                 # 70
    has_trailing_stop = False
    has_target_exit = True

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["mom8"] = calculate_pct_change(df["Close"], self.mom8_period)
        df["mom10"] = calculate_pct_change(df["Close"], self.mom10_period)
        df["vol_avg_22"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        """
        Backtest logic (T09):
            if (self.mom8[-1] < -0.028 and
                self.mom10[-1] < -0.034 and
                self.data.Volume[-1] > 1.60 * self.vol_avg[-1]):
        """
        if len(df) < max(self.mom10_period + 2, self.vol_avg_period + 1):
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or pd.isna(last["mom8"]) or pd.isna(last["mom10"]) or pd.isna(last["vol_avg_22"]):
            return None

        cond1 = last["mom8"] < self.mom8_threshold
        cond2 = last["mom10"] < self.mom10_threshold
        cond3 = last["Volume"] > (self.vol_surge_mult * last["vol_avg_22"])

        if cond1 and cond2 and cond3:
            entry_price = last["Close"]
            stop_dist = self.stop_atr_mult * atr
            stop_price = entry_price + stop_dist  # SHORT -> stop above
            stop_dist_pct = stop_dist / entry_price
            tp1 = entry_price - (self.tp1_mult * atr)
            tp2 = entry_price - (self.tp2_mult * atr)
            return Signal(
                strategy_name=self.name,
                regime=self.regime,
                direction=self.direction,
                asset="",
                entry_price=entry_price,
                stop_price=stop_price,
                stop_distance_pct=stop_dist_pct,
                metadata={"tp1_price": tp1, "tp2_price": tp2},
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        """
        Backtest logic (T09):
            if not self.tier1_hit and self.data.Close[-1] <= self.tp1_price:
                self.position.close(0.5)
                self.tier1_hit = True
            elif self.data.Close[-1] <= self.tp2_price:
                self.position.close()
            elif self.bars_in_trade >= 70:
                self.position.close()
        """
        last = df.iloc[-1]
        close = last["Close"]

        # Stop loss (SHORT: close above stop)
        if close >= position.current_stop:
            return ExitSignal(self.name, position.asset, "STOP_LOSS")

        # TP1: partial close 50%
        if not position.tp1_hit and position.tp1_price is not None:
            if close <= position.tp1_price:
                return ExitSignal(
                    self.name, position.asset, "TP1_HIT",
                    metadata={"partial": True, "close_pct": 0.5},
                )

        # TP2: full close
        if position.tp2_price is not None and close <= position.tp2_price:
            return ExitSignal(self.name, position.asset, "TP2_HIT")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """ConfluentMomentum does not use trailing stops."""
        return None
