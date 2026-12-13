"""
Bear Regime Strategy: AccelBreakdown
====================================
Portfolio v10 sweep-optimized: ETH-4h, S=1.35, DD=-4.30%

Entry (5 conditions -- ALL required):
    1. Close < SMA(200)                              (bear gate)
    2. ROC(10) < -2.0                                (negative momentum)
    3. ROC[-1] < ROC[-10]                            (accelerating downward)
    4. Close < 18-bar shifted low                    (structural breakdown)
    5. Volume > 2.0x avg(20)                         (conviction)

Exit:
    - Reversal exit: Close >= SMA(200)
    - ROC-adaptive trail at 1R+ (recovering: 1.5x, else 2.0x)
    - Break-even at 1R. Trail only activates at 1R+
    - Stop: 1.2x ATR(14). Max hold: 100 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_roc_pct,
)
from DevAntsa_Lab.live_trading.config import ACCEL_BREAKDOWN


class AccelBreakdown(StrategyBase):

    name = "AccelBreakdown"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "240"  # 4h
    min_bars = 250

    sma_period: int = ACCEL_BREAKDOWN["sma_period"]               # 200
    roc_period: int = ACCEL_BREAKDOWN["roc_period"]               # 10
    roc_thresh: float = ACCEL_BREAKDOWN["roc_thresh"]             # -2.0
    accel_lookback: int = ACCEL_BREAKDOWN["accel_lookback"]       # 10
    low_lookback: int = ACCEL_BREAKDOWN["low_lookback"]           # 18
    vol_avg_period: int = ACCEL_BREAKDOWN["vol_avg_period"]       # 20
    vol_mult: float = ACCEL_BREAKDOWN["vol_mult"]                 # 2.0
    atr_period: int = ACCEL_BREAKDOWN["atr_period"]               # 14
    stop_atr_mult: float = ACCEL_BREAKDOWN["stop_atr_mult"]       # 1.2
    trail_base_mult: float = ACCEL_BREAKDOWN["trail_base_mult"]   # 2.0
    trail_tight_mult: float = ACCEL_BREAKDOWN["trail_tight_mult"] # 1.5
    max_hold: int = ACCEL_BREAKDOWN["max_hold"]                   # 100

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = df["Close"].rolling(self.sma_period).mean()
        df["ROC_10"] = calculate_roc_pct(df["Close"], self.roc_period)
        df["shifted_low_18"] = df["Low"].rolling(self.low_lookback).min().shift(1)
        df["vol_avg_20"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "ROC_10", "shifted_low_18", "vol_avg_20"]:
            if pd.isna(last[col]):
                return None

        # Need ROC from accel_lookback bars ago
        if len(df) < self.accel_lookback + 2:
            return None
        roc_prev = df["ROC_10"].iloc[-1 - self.accel_lookback]
        if pd.isna(roc_prev):
            return None

        # 5 entry conditions
        cond1 = last["Close"] < last["SMA_200"]
        cond2 = last["ROC_10"] < self.roc_thresh
        cond3 = last["ROC_10"] < roc_prev  # accelerating: momentum getting worse
        cond4 = last["Close"] < last["shifted_low_18"]
        cond5 = last["Volume"] > self.vol_mult * last["vol_avg_20"]

        if cond1 and cond2 and cond3 and cond4 and cond5:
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
        ROC-adaptive trail at 1R+.
        Trail only activates once profit >= 1R.
        If ROC is recovering (less negative), use tight 1.5x; else base 2.0x.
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

        # ROC-adaptive: if momentum recovering (ROC getting less negative), tighten
        roc_curr = last.get("ROC_10", np.nan)
        if not pd.isna(roc_curr) and len(df) > self.accel_lookback:
            roc_prev = df["ROC_10"].iloc[-1 - self.accel_lookback]
            if not pd.isna(roc_prev) and roc_curr > roc_prev:
                # Momentum recovering -> tighten trail
                trail_mult = self.trail_tight_mult
            else:
                trail_mult = self.trail_base_mult
        else:
            trail_mult = self.trail_base_mult

        new_stop = lowest + trail_mult * atr

        # Break-even at 1R: cap at entry_price
        new_stop = min(new_stop, position.entry_price)
        position.metadata["breakeven_reached"] = True

        # Only return if tighter (LOWER for shorts)
        if new_stop < position.current_stop:
            return new_stop
        return None
