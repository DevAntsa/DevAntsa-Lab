"""
Bear Regime Strategy: PlungeRsiHybrid
=====================================
Translated from: T07_PlungeRsiHybrid_SOL_MONSTER_84pct.py

5yr validated: +11.39%, Sharpe 0.44, DD -6.13%, ETH-4h
Bull stress test: PASSED (minimal loss in Q1 2024 bull)

Entry (2 conditions):
    1. Momentum(10) < -4%     (strong downward momentum)
    2. RSI(14) < 25           (oversold confirmation)

Exit: TP1 (4.0x stop_dist, close 40%) -> TP2 (7.0x, close rest) -> max_hold 70 bars
Direction: SHORT
Asset: ETH-4h
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_rsi, calculate_pct_change,
)
from DevAntsa_Lab.live_trading.config import PLUNGE_RSI_HYBRID


class PlungeRsiHybrid(StrategyBase):

    name = "PlungeRsiHybrid"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "240"  # 4h

    mom_period: int = PLUNGE_RSI_HYBRID["mom_period"]           # 10
    mom_threshold: float = PLUNGE_RSI_HYBRID["mom_threshold"]   # -0.040
    rsi_period: int = PLUNGE_RSI_HYBRID["rsi_period"]           # 14
    rsi_threshold: float = PLUNGE_RSI_HYBRID["rsi_threshold"]   # 25
    stop_atr_mult: float = PLUNGE_RSI_HYBRID["stop_atr_mult"]  # 2.7
    tp1_mult: float = PLUNGE_RSI_HYBRID["tp1_mult"]             # 4.0
    tp2_mult: float = PLUNGE_RSI_HYBRID["tp2_mult"]             # 7.0
    tp1_fraction: float = PLUNGE_RSI_HYBRID["tp1_fraction"]     # 0.4
    max_hold: int = PLUNGE_RSI_HYBRID["max_hold"]               # 70

    has_trailing_stop = False
    has_target_exit = True

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["mom_10"] = calculate_pct_change(df["Close"], self.mom_period)
        df["rsi_14"] = calculate_rsi(df["Close"], self.rsi_period)
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < max(self.mom_period, self.rsi_period) + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        if pd.isna(last["mom_10"]) or pd.isna(last["rsi_14"]):
            return None

        cond1 = last["mom_10"] < self.mom_threshold
        cond2 = last["rsi_14"] < self.rsi_threshold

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

        # TP1: partial close (40%)
        if not position.tp1_hit and position.tp1_price is not None:
            if close <= position.tp1_price:
                return ExitSignal(
                    self.name, position.asset, "TP1_HIT",
                    metadata={"partial": True, "close_pct": self.tp1_fraction},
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
