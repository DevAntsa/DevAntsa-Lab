"""
Bear Regime Strategy: StructuralFade
====================================
Portfolio v10 sweep-optimized: ETH-4h, S=1.46, DD=-1.24%

Entry (4 conditions -- ALL required):
    1. Close < SMA(200)                              (bear gate)
    2. RSI(17) < 50 AND (RSI[-2] >= 50 OR RSI[-3] >= 50) (momentum fade)
    3. Close < 18-bar shifted low                    (structural breakdown)
    4. Volume > 2.0x avg(24)                         (conviction)

Exit:
    - Reversal exit: Close >= SMA(200)
    - Adaptive trailing stop (tightens as profit grows)
    - Break-even at 1R: cap stop at entry_price
    - Stop: 2.0x ATR(17). Max hold: 150 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_rsi,
)
from DevAntsa_Lab.live_trading.config import STRUCTURAL_FADE


class StructuralFade(StrategyBase):

    name = "StructuralFade"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "240"  # 4h
    min_bars = 250

    sma_period: int = STRUCTURAL_FADE["sma_period"]             # 200
    rsi_period: int = STRUCTURAL_FADE["rsi_period"]             # 17
    vol_avg_period: int = STRUCTURAL_FADE["vol_avg_period"]     # 24
    vol_mult: float = STRUCTURAL_FADE["vol_mult"]               # 2.0
    low_lookback: int = STRUCTURAL_FADE["low_lookback"]         # 18
    atr_period: int = STRUCTURAL_FADE["atr_period"]             # 17
    stop_atr_mult: float = STRUCTURAL_FADE["stop_atr_mult"]     # 2.0
    max_hold: int = STRUCTURAL_FADE["max_hold"]                 # 150

    # Adaptive trail thresholds
    trail_tight_r: float = STRUCTURAL_FADE["trail_tight_r"]     # 2.5
    trail_mid_r: float = STRUCTURAL_FADE["trail_mid_r"]         # 0.8
    trail_tight_mult: float = STRUCTURAL_FADE["trail_tight_mult"]  # 1.5
    trail_mid_mult: float = STRUCTURAL_FADE["trail_mid_mult"]      # 1.8
    trail_wide_mult: float = STRUCTURAL_FADE["trail_wide_mult"]    # 2.0

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["ATR_17"] = calculate_atr(df, self.atr_period)
        df["SMA_200"] = df["Close"].rolling(self.sma_period).mean()
        df["RSI_17"] = calculate_rsi(df["Close"], self.rsi_period)
        df["shifted_low_18"] = df["Low"].rolling(self.low_lookback).min().shift(1)
        df["vol_avg_24"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_17"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "RSI_17", "shifted_low_18", "vol_avg_24"]:
            if pd.isna(last[col]):
                return None

        # Need RSI from 2 and 3 bars ago
        if len(df) < 4:
            return None
        rsi_2 = df["RSI_17"].iloc[-3]  # 2 bars ago
        rsi_3 = df["RSI_17"].iloc[-4]  # 3 bars ago
        if pd.isna(rsi_2) or pd.isna(rsi_3):
            return None

        # 4 entry conditions
        cond1 = last["Close"] < last["SMA_200"]
        cond2 = last["RSI_17"] < 50 and (rsi_2 >= 50 or rsi_3 >= 50)
        cond3 = last["Close"] < last["shifted_low_18"]
        cond4 = last["Volume"] > self.vol_mult * last["vol_avg_24"]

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

        # Adaptive trail multiplier
        if r_mult >= self.trail_tight_r:
            trail_mult = self.trail_tight_mult
        elif r_mult >= self.trail_mid_r:
            trail_mult = self.trail_mid_mult
        else:
            trail_mult = self.trail_wide_mult

        new_stop = lowest + trail_mult * atr

        # Break-even at 1R: cap at entry_price
        if r_mult >= 1.0:
            new_stop = min(new_stop, position.entry_price)
            position.metadata["breakeven_reached"] = True

        # Only return if tighter (LOWER for shorts)
        if new_stop < position.current_stop:
            return new_stop
        return None
