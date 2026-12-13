"""
Bull Regime Strategy: TripleMomentum
====================================
Translated from: B17_TripleMomentum_SOL4h
Portfolio v10 sweep-optimized: SOL-4h, S=1.14, DD=-1.4%

Entry (5 conditions -- ALL required):
    1. TRIX(12) crosses above 0 (trix[-1] > 0 AND trix[-2] <= 0)
    2. TRIX rising (trix[-1] > trix[-2])
    3. Close > SMA(200)
    4. Volume > 1.5x avg(20)
    5. Close > SMA(50)

Exit:
    - Signal: TRIX crosses below 0 OR close < lowest_n (10-bar shifted low)
              OR close < SMA(50)
    - Adaptive trailing stop (tightens as profit grows)
    - Stop: 3.0x ATR(14). Max hold: 120.
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_trix,
)
from DevAntsa_Lab.live_trading.config import TRIPLE_MOMENTUM


class TripleMomentum(StrategyBase):

    name = "TripleMomentum"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "240"  # 4h
    min_bars = 250     # SMA(200) needs 200+ bars; request 250 for buffer

    trix_period: int = TRIPLE_MOMENTUM["trix_period"]                  # 12
    sma_period: int = TRIPLE_MOMENTUM["sma_period"]                    # 200
    sma_fast_period: int = TRIPLE_MOMENTUM["sma_fast_period"]          # 50
    vol_avg_period: int = TRIPLE_MOMENTUM["vol_avg_period"]            # 20
    vol_mult: float = TRIPLE_MOMENTUM["vol_mult"]                      # 1.5
    low_lookback: int = TRIPLE_MOMENTUM["low_lookback"]                # 10
    atr_period: int = TRIPLE_MOMENTUM["atr_period"]                    # 14
    stop_atr_mult: float = TRIPLE_MOMENTUM["stop_atr_mult"]            # 3.0
    max_hold: int = TRIPLE_MOMENTUM["max_hold"]                        # 120

    # Adaptive trail thresholds
    trail_tight_r: float = TRIPLE_MOMENTUM["trail_tight_r"]            # 2.0
    trail_mid_r: float = TRIPLE_MOMENTUM["trail_mid_r"]                # 1.0
    trail_tight_mult: float = TRIPLE_MOMENTUM["trail_tight_mult"]      # 2.0
    trail_mid_mult: float = TRIPLE_MOMENTUM["trail_mid_mult"]          # 2.5
    trail_wide_mult: float = TRIPLE_MOMENTUM["trail_wide_mult"]        # 3.0

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["ATR_14"] = calculate_atr(df, self.atr_period)
        df["TRIX_12"] = calculate_trix(df["Close"], self.trix_period)
        df["SMA_200"] = df["Close"].rolling(self.sma_period).mean()
        df["SMA_50"] = df["Close"].rolling(self.sma_fast_period).mean()
        df["vol_avg_20"] = df["Volume"].rolling(self.vol_avg_period).mean()
        # Shifted low: lowest low of the previous N bars (not including current)
        df["lowest_n"] = df["Low"].shift(1).rolling(self.low_lookback).min()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        prev = df.iloc[-2]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["TRIX_12", "SMA_200", "SMA_50", "vol_avg_20"]:
            if pd.isna(last[col]):
                return None
        if pd.isna(prev["TRIX_12"]):
            return None

        # 5 entry conditions
        cond1 = last["TRIX_12"] > 0 and prev["TRIX_12"] <= 0     # TRIX crosses above 0
        cond2 = last["TRIX_12"] > prev["TRIX_12"]                 # TRIX rising
        cond3 = last["Close"] > last["SMA_200"]
        cond4 = last["Volume"] > self.vol_mult * last["vol_avg_20"]
        cond5 = last["Close"] > last["SMA_50"]

        if cond1 and cond2 and cond3 and cond4 and cond5:
            entry_price = last["Close"]
            stop_dist = self.stop_atr_mult * atr
            stop_price = entry_price - stop_dist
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
                    "highest_since_entry": last["High"],
                    "initial_stop_dist": stop_dist,
                },
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        prev = df.iloc[-2] if len(df) >= 2 else last

        # Trailing stop hit (use Low for LONG)
        if last["Low"] <= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Signal exits: TRIX crosses below 0
        if not pd.isna(last.get("TRIX_12", np.nan)) and not pd.isna(prev.get("TRIX_12", np.nan)):
            if last["TRIX_12"] < 0 and prev["TRIX_12"] >= 0:
                return ExitSignal(self.name, position.asset, "SIGNAL_TRIX_CROSS_BELOW_0")

        # Signal exit: close < lowest_n (10-bar shifted low)
        if not pd.isna(last.get("lowest_n", np.nan)):
            if last["Close"] < last["lowest_n"]:
                return ExitSignal(self.name, position.asset, "SIGNAL_BELOW_LOWEST_N")

        # Signal exit: close < SMA(50)
        if not pd.isna(last.get("SMA_50", np.nan)):
            if last["Close"] < last["SMA_50"]:
                return ExitSignal(self.name, position.asset, "SIGNAL_BELOW_SMA50")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """
        Adaptive trailing stop -- tightens as profit grows:
            At 2.0R profit -> 2.0x ATR trail
            At 1.0R profit -> 2.5x ATR trail
            Below 1.0R     -> 3.0x ATR trail
        """
        last = df.iloc[-1]
        atr = last.get("ATR_14", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        highest = position.metadata.get("highest_since_entry", position.entry_price)
        if last["High"] > highest:
            highest = last["High"]
            position.metadata["highest_since_entry"] = highest

        # Determine R-multiple of current profit
        initial_stop_dist = position.metadata.get("initial_stop_dist", self.stop_atr_mult * atr)
        if initial_stop_dist <= 0:
            initial_stop_dist = self.stop_atr_mult * atr
        profit = highest - position.entry_price
        r_mult = profit / initial_stop_dist if initial_stop_dist > 0 else 0

        # Adaptive ATR multiplier
        if r_mult >= self.trail_tight_r:
            trail_mult = self.trail_tight_mult
        elif r_mult >= self.trail_mid_r:
            trail_mult = self.trail_mid_mult
        else:
            trail_mult = self.trail_wide_mult

        new_stop = highest - (trail_mult * atr)
        if new_stop > position.current_stop:
            return new_stop
        return None
