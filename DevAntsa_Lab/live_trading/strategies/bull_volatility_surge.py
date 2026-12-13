"""
Bull Regime Strategy: VolatilitySurge
=====================================
Translated from: BRONZE_T01_VolatilitySurge

5yr validated: +10.45%, Sharpe 0.84, DD -2.56%, ETH-1h
Bear stress test: +0.70% (PROFITABLE in -94% bear market)

Entry (3 conditions):
    1. Close > 25-bar high (shifted) x 0.99   (breakout)
    2. Momentum(10) > 6%                       (momentum confirmation)
    3. Volume > 1.8x 25-bar avg               (volume spike)

Exit:
    - Stop loss: 4.0 x ATR(14)
    - Take profit: 6.0 x stop distance (1:6 R:R)
    - Max hold: 50 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_momentum,
)
from DevAntsa_Lab.live_trading.config import VOLATILITY_SURGE


class VolatilitySurge(StrategyBase):

    name = "VolatilitySurge"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "60"  # 1h

    high_lookback: int = VOLATILITY_SURGE["high_lookback"]       # 25
    breakout_mult: float = VOLATILITY_SURGE["breakout_mult"]     # 0.99
    mom_period: int = VOLATILITY_SURGE["mom_period"]             # 10
    mom_threshold: float = VOLATILITY_SURGE["mom_threshold"]     # 0.06
    vol_avg_period: int = VOLATILITY_SURGE["vol_avg_period"]     # 25
    vol_mult: float = VOLATILITY_SURGE["vol_mult"]               # 1.8
    stop_atr_mult: float = VOLATILITY_SURGE["stop_atr_mult"]    # 4.0
    tp_rr_mult: float = VOLATILITY_SURGE["tp_rr_mult"]          # 6.0
    max_hold: int = VOLATILITY_SURGE["max_hold"]                 # 50

    has_trailing_stop = False
    has_target_exit = True

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["high_25"] = df["High"].rolling(self.high_lookback).max().shift(1)
        df["mom_10"] = calculate_momentum(df["Close"], self.mom_period)
        df["vol_avg_25"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < max(self.high_lookback, self.vol_avg_period, self.mom_period) + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["high_25", "mom_10", "vol_avg_25"]:
            if pd.isna(last[col]):
                return None

        cond1 = last["Close"] > last["high_25"] * self.breakout_mult
        cond2 = last["mom_10"] > self.mom_threshold
        cond3 = last["Volume"] > self.vol_mult * last["vol_avg_25"]

        if cond1 and cond2 and cond3:
            entry_price = last["Close"]
            stop_dist = self.stop_atr_mult * atr
            stop_price = entry_price - stop_dist
            stop_dist_pct = stop_dist / entry_price
            tp_dist = self.tp_rr_mult * stop_dist
            tp_price = entry_price + tp_dist
            return Signal(
                strategy_name=self.name,
                regime=self.regime,
                direction=self.direction,
                asset="",
                entry_price=entry_price,
                stop_price=stop_price,
                stop_distance_pct=stop_dist_pct,
                metadata={"tp1_price": tp_price},
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        close = last["Close"]

        # Stop loss (LONG: close below stop)
        if close <= position.current_stop:
            return ExitSignal(self.name, position.asset, "STOP_LOSS")

        # Take profit
        if position.tp1_price is not None and close >= position.tp1_price:
            return ExitSignal(self.name, position.asset, "TARGET_HIT")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        return None
