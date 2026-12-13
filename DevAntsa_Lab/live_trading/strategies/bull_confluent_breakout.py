"""
Bull Regime Strategy: ConfluentBreakout
=======================================
Translated from: BRONZE_T11_ConfluentBreakout

5yr validated: +20.80%, Sharpe 1.35, DD -2.65%, SOL-1h
Bear stress test: -0.16% (near-perfect bear survival)

Entry (4 conditions — strictest of all bull candidates):
    1. Close > 30-bar high (shifted) x 0.995   (breakout)
    2. Momentum(10) > 6.7%                      (fast momentum)
    3. Momentum(37) > 5.1%                      (slow momentum confirmation)
    4. Volume > 1.82x 30-bar avg                (volume spike)

The DUAL momentum filter (fast + slow > 5.1%) is the key differentiator.
Requires sustained momentum over 37 bars (~1.5 days on 1h). This naturally
filters out bear market relief rallies (sharp but short-lived).

Exit:
    - Stop loss: 4.1 x ATR(14)
    - Take profit: 4.9 x stop distance (1:4.9 R:R)
    - Max hold: 52 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_momentum,
)
from DevAntsa_Lab.live_trading.config import CONFLUENT_BREAKOUT


class ConfluentBreakout(StrategyBase):

    name = "ConfluentBreakout"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "60"  # 1h

    high_lookback: int = CONFLUENT_BREAKOUT["high_lookback"]         # 30
    breakout_mult: float = CONFLUENT_BREAKOUT["breakout_mult"]       # 0.995
    mom_fast_period: int = CONFLUENT_BREAKOUT["mom_fast_period"]     # 10
    mom_fast_threshold: float = CONFLUENT_BREAKOUT["mom_fast_threshold"]  # 0.067
    mom_slow_period: int = CONFLUENT_BREAKOUT["mom_slow_period"]     # 37
    mom_slow_threshold: float = CONFLUENT_BREAKOUT["mom_slow_threshold"]  # 0.051
    vol_avg_period: int = CONFLUENT_BREAKOUT["vol_avg_period"]       # 30
    vol_mult: float = CONFLUENT_BREAKOUT["vol_mult"]                 # 1.82
    stop_atr_mult: float = CONFLUENT_BREAKOUT["stop_atr_mult"]      # 4.1
    tp_rr_mult: float = CONFLUENT_BREAKOUT["tp_rr_mult"]            # 4.9
    max_hold: int = CONFLUENT_BREAKOUT["max_hold"]                   # 52

    has_trailing_stop = False
    has_target_exit = True

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["high_30"] = df["High"].rolling(self.high_lookback).max().shift(1)
        df["mom_fast"] = calculate_momentum(df["Close"], self.mom_fast_period)
        df["mom_slow"] = calculate_momentum(df["Close"], self.mom_slow_period)
        df["vol_avg_30"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        min_bars = max(self.high_lookback, self.vol_avg_period, self.mom_slow_period) + 2
        if len(df) < min_bars:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["high_30", "mom_fast", "mom_slow", "vol_avg_30"]:
            if pd.isna(last[col]):
                return None

        cond1 = last["Close"] > last["high_30"] * self.breakout_mult
        cond2 = last["mom_fast"] > self.mom_fast_threshold
        cond3 = last["mom_slow"] > self.mom_slow_threshold
        cond4 = last["Volume"] > self.vol_mult * last["vol_avg_30"]

        if cond1 and cond2 and cond3 and cond4:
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

        # Stop loss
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
