"""
Bear Regime Strategy: WorseningMomentum
=======================================
Portfolio v10 sweep-optimized: SOL-4h, S=1.13, DD=-4.70%

Entry (4 conditions -- ALL required):
    1. Close < SMA(200)                              (bear gate)
    2. TSI(25,13) < -5 AND TSI[-1] < TSI[-3]        (declining momentum)
    3. Close < 10-bar shifted low                    (price weak)
    4. Volume > 2.0x avg(20)                         (conviction)

Exit:
    - Reversal exit: Close >= SMA(200)
    - Flat 2.5x ATR trail after break-even (1R+)
    - Break-even at 1R
    - Stop: 2.0x ATR(14). Max hold: 200 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_tsi,
)
from DevAntsa_Lab.live_trading.config import WORSENING_MOMENTUM


class WorseningMomentum(StrategyBase):

    name = "WorseningMomentum"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "240"  # 4h
    min_bars = 250

    sma_period: int = WORSENING_MOMENTUM["sma_period"]           # 200
    tsi_r: int = WORSENING_MOMENTUM["tsi_r"]                     # 25
    tsi_s: int = WORSENING_MOMENTUM["tsi_s"]                     # 13
    tsi_thresh: float = WORSENING_MOMENTUM["tsi_thresh"]         # -5
    low_lookback: int = WORSENING_MOMENTUM["low_lookback"]       # 10
    vol_avg_period: int = WORSENING_MOMENTUM["vol_avg_period"]   # 20
    vol_mult: float = WORSENING_MOMENTUM["vol_mult"]             # 2.0
    atr_period: int = WORSENING_MOMENTUM["atr_period"]           # 14
    stop_atr_mult: float = WORSENING_MOMENTUM["stop_atr_mult"]   # 2.0
    trail_mult: float = WORSENING_MOMENTUM["trail_mult"]         # 2.5
    max_hold: int = WORSENING_MOMENTUM["max_hold"]               # 200

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = df["Close"].rolling(self.sma_period).mean()
        df["TSI"] = calculate_tsi(df["Close"], self.tsi_r, self.tsi_s)
        df["shifted_low_10"] = df["Low"].rolling(self.low_lookback).min().shift(1)
        df["vol_avg_20"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "TSI", "shifted_low_10", "vol_avg_20"]:
            if pd.isna(last[col]):
                return None

        # Need TSI from 3 bars ago for declining check
        if len(df) < 4:
            return None
        tsi_prev = df["TSI"].iloc[-3]
        if pd.isna(tsi_prev):
            return None

        # 4 entry conditions
        cond1 = last["Close"] < last["SMA_200"]
        cond2 = last["TSI"] < self.tsi_thresh and last["TSI"] < tsi_prev
        cond3 = last["Close"] < last["shifted_low_10"]
        cond4 = last["Volume"] > self.vol_mult * last["vol_avg_20"]

        if cond1 and cond2 and cond3 and cond4:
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
        Flat 2.5x ATR trail after break-even.
        Trail only activates at 1R+.
        Break-even at 1R: cap stop at entry_price.
        """
        last = df.iloc[-1]
        atr = last.get("ATR_14", np.nan)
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

        # Flat trail at 2.5x ATR
        new_stop = lowest + self.trail_mult * atr

        # Break-even at 1R: cap at entry_price
        new_stop = min(new_stop, position.entry_price)
        position.metadata["breakeven_reached"] = True

        # Only return if tighter (LOWER for shorts)
        if new_stop < position.current_stop:
            return new_stop
        return None
