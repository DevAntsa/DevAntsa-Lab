"""
Bear Regime Strategy: VolumePlunge
==================================
Translated from: T06_VolumePlunge_ETH_CHAMPION_100pct.py

5yr validated: +10.86%, Sharpe 0.37, DD -8.47%, ETH-4h
Bull stress test: +1.60% (PROFITABLE in Q1 2024 bull, only 2 trades)

Entry (2 conditions):
    1. Momentum(9) < -3.2%            (strong downward momentum)
    2. Volume > 1.60x 22-bar avg      (volume spike on selloff)

Exit: TP1 (3.5x stop_dist, close 50%) -> TP2 (8.0x, close rest) -> max_hold 68 bars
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
from DevAntsa_Lab.live_trading.config import VOLUME_PLUNGE


class VolumePlunge(StrategyBase):

    name = "VolumePlunge"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "240"  # 4h

    mom_period: int = VOLUME_PLUNGE["mom_period"]           # 9
    mom_threshold: float = VOLUME_PLUNGE["mom_threshold"]   # -0.032
    vol_avg_period: int = VOLUME_PLUNGE["vol_avg_period"]   # 22
    vol_mult: float = VOLUME_PLUNGE["vol_mult"]             # 1.60
    stop_atr_mult: float = VOLUME_PLUNGE["stop_atr_mult"]  # 2.5
    tp1_mult: float = VOLUME_PLUNGE["tp1_mult"]             # 3.5
    tp2_mult: float = VOLUME_PLUNGE["tp2_mult"]             # 8.0
    max_hold: int = VOLUME_PLUNGE["max_hold"]               # 68

    has_trailing_stop = False
    has_target_exit = True

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["mom_9"] = calculate_pct_change(df["Close"], self.mom_period)
        df["vol_avg_22"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < max(self.mom_period, self.vol_avg_period) + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        if pd.isna(last["mom_9"]) or pd.isna(last["vol_avg_22"]):
            return None

        cond1 = last["mom_9"] < self.mom_threshold
        cond2 = last["Volume"] > self.vol_mult * last["vol_avg_22"]

        if cond1 and cond2:
            entry_price = last["Close"]
            stop_dist = self.stop_atr_mult * atr
            stop_price = entry_price + stop_dist  # SHORT -> stop above
            stop_dist_pct = stop_dist / entry_price
            tp1 = entry_price - (self.tp1_mult * stop_dist)
            tp2 = entry_price - (self.tp2_mult * stop_dist)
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
        return None
