"""
Bear Regime Strategy: ExpandingBodyBear
=======================================
Portfolio v10 sweep-optimized: SOL-4h, S=1.065, DD=-2.90%

Entry (3 conditions -- ALL required):
    1. Close < SMA(200)                              (bear gate)
    2. 2 consecutive expanding red bodies             (selling acceleration)
       - bars -1, -2, -3: red_n AND red_n1 AND body_n > body_n1 > body_n2
    3. Volume > 2.0x avg(25)                         (conviction)

Exit:
    - Reversal exit: Close >= SMA(200)
    - Flat 1.5x ATR trail after break-even (1R+)
    - Break-even at 1R
    - Stop: 1.5x ATR(17). Max hold: 150 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr,
)
from DevAntsa_Lab.live_trading.config import EXPANDING_BODY_BEAR


class ExpandingBodyBear(StrategyBase):

    name = "ExpandingBodyBear"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "240"  # 4h
    min_bars = 250

    sma_period: int = EXPANDING_BODY_BEAR["sma_period"]           # 200
    atr_period: int = EXPANDING_BODY_BEAR["atr_period"]           # 17
    vol_avg_period: int = EXPANDING_BODY_BEAR["vol_avg_period"]   # 25
    vol_mult: float = EXPANDING_BODY_BEAR["vol_mult"]             # 2.0
    stop_atr_mult: float = EXPANDING_BODY_BEAR["stop_atr_mult"]   # 1.5
    trail_mult: float = EXPANDING_BODY_BEAR["trail_mult"]         # 1.5
    max_hold: int = EXPANDING_BODY_BEAR["max_hold"]               # 150

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["ATR_17"] = calculate_atr(df, self.atr_period)
        df["SMA_200"] = df["Close"].rolling(self.sma_period).mean()
        df["vol_avg_25"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_17"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "vol_avg_25"]:
            if pd.isna(last[col]):
                return None

        # Need 3 bars for expanding body check
        if len(df) < 4:
            return None

        bar_n = df.iloc[-1]   # current bar
        bar_n1 = df.iloc[-2]  # 1 bar ago
        bar_n2 = df.iloc[-3]  # 2 bars ago

        # Red candle check
        red_n = bar_n["Close"] < bar_n["Open"]
        red_n1 = bar_n1["Close"] < bar_n1["Open"]

        # Body sizes
        body_n = abs(bar_n["Close"] - bar_n["Open"])
        body_n1 = abs(bar_n1["Close"] - bar_n1["Open"])
        body_n2 = abs(bar_n2["Close"] - bar_n2["Open"])

        # 3 entry conditions
        cond1 = last["Close"] < last["SMA_200"]
        # 2 consecutive expanding red bodies: both current and previous are red,
        # and body sizes are expanding across 3 bars
        cond2 = red_n and red_n1 and body_n > body_n1 > body_n2
        cond3 = last["Volume"] > self.vol_mult * last["vol_avg_25"]

        if cond1 and cond2 and cond3:
            entry_price = last["Close"]
            stop_dist = self.stop_atr_mult * atr
            stop_price = entry_price + stop_dist  # SHORT -> stop above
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
                    "lowest_since_entry": last["Low"],
                    "initial_stop_dist": stop_dist,
                },
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]

        # Reversal exit: SMA200 reclaim
        sma = last.get("SMA_200", np.nan)
        if not pd.isna(sma) and last["Close"] >= sma:
            return ExitSignal(self.name, position.asset, "REVERSAL_SMA200")

        # Trail hit: High >= current_stop (price rises above stop for shorts)
        if last["High"] >= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """
        Flat 1.5x ATR trail after break-even.
        Trail only activates at 1R+.
        Break-even at 1R: cap stop at entry_price.
        """
        last = df.iloc[-1]
        atr = last.get("ATR_17", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        # Update lowest_since_entry
        lowest = position.metadata.get("lowest_since_entry", last["Low"])
        if last["Low"] < lowest:
            lowest = last["Low"]
            position.metadata["lowest_since_entry"] = lowest

        # Calculate R multiples
        initial_stop_dist = position.metadata.get("initial_stop_dist", self.stop_atr_mult * atr)
        if initial_stop_dist <= 0:
            initial_stop_dist = self.stop_atr_mult * atr
        profit_dist = position.entry_price - last["Close"]
        r_mult = profit_dist / initial_stop_dist if initial_stop_dist > 0 else 0

        # Trail only activates at 1R+
        if r_mult < 1.0:
            return None

        # Flat trail at 1.5x ATR
        new_stop = lowest + self.trail_mult * atr

        # Break-even at 1R: cap at entry_price
        new_stop = min(new_stop, position.entry_price)
        position.metadata["breakeven_reached"] = True

        # Only return if tighter (LOWER for shorts)
        if new_stop < position.current_stop:
            return new_stop
        return None
