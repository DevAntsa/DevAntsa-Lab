"""
Bear Regime Strategy: ExpansionBreakdown
========================================
Portfolio v10 sweep-optimized: BTC-4h, S=0.79, DD=-2.51%

Entry (5 conditions -- ALL required):
    1. Close < SMA(200)                              (bear gate)
    2. ATR(14) > 1.3x ATR_SMA(50)                   (volatility expansion)
    3. Close < 20-bar shifted low                    (breakdown)
    4. Momentum(10) < -0.5 * ATR                     (negative raw momentum)
    5. Volume > 2.0x avg(20)                         (conviction)

Exit:
    - Signal exits: Close >= SMA(200) OR momentum >= 0 OR ATR < 1.1x ATR_SMA
    - Adaptive trail (3.0R->1.0x, 1.0R->1.5x, else 2.5x). NO explicit break-even.
    - Stop: 2.5x ATR(14). Max hold: 100 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr,
)
from DevAntsa_Lab.live_trading.config import EXPANSION_BREAKDOWN


class ExpansionBreakdown(StrategyBase):

    name = "ExpansionBreakdown"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["BTCUSDT"]
    timeframe = "240"  # 4h
    min_bars = 250

    sma_period: int = EXPANSION_BREAKDOWN["sma_period"]             # 200
    atr_period: int = EXPANSION_BREAKDOWN["atr_period"]             # 14
    atr_sma_period: int = EXPANSION_BREAKDOWN["atr_sma_period"]     # 50
    expansion_mult: float = EXPANSION_BREAKDOWN["expansion_mult"]   # 1.3
    contraction_mult: float = EXPANSION_BREAKDOWN["contraction_mult"]  # 1.1
    low_lookback: int = EXPANSION_BREAKDOWN["low_lookback"]         # 20
    momentum_period: int = EXPANSION_BREAKDOWN["momentum_period"]   # 10
    momentum_mult: float = EXPANSION_BREAKDOWN["momentum_mult"]     # -0.5
    vol_avg_period: int = EXPANSION_BREAKDOWN["vol_avg_period"]     # 20
    vol_mult: float = EXPANSION_BREAKDOWN["vol_mult"]               # 2.0
    stop_atr_mult: float = EXPANSION_BREAKDOWN["stop_atr_mult"]     # 2.5
    max_hold: int = EXPANSION_BREAKDOWN["max_hold"]                 # 100

    # Adaptive trail thresholds
    trail_tight_r: float = EXPANSION_BREAKDOWN["trail_tight_r"]       # 3.0
    trail_mid_r: float = EXPANSION_BREAKDOWN["trail_mid_r"]           # 1.0
    trail_tight_mult: float = EXPANSION_BREAKDOWN["trail_tight_mult"] # 1.0
    trail_mid_mult: float = EXPANSION_BREAKDOWN["trail_mid_mult"]     # 1.5
    trail_wide_mult: float = EXPANSION_BREAKDOWN["trail_wide_mult"]   # 2.5

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = df["Close"].rolling(self.sma_period).mean()
        df["ATR_SMA_50"] = df["ATR_14"].rolling(self.atr_sma_period).mean()
        df["shifted_low_20"] = df["Low"].rolling(self.low_lookback).min().shift(1)
        # Raw momentum: close - close.shift(period)
        df["raw_mom_10"] = df["Close"] - df["Close"].shift(self.momentum_period)
        df["vol_avg_20"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "ATR_SMA_50", "shifted_low_20", "raw_mom_10", "vol_avg_20"]:
            if pd.isna(last[col]):
                return None

        # 5 entry conditions
        cond1 = last["Close"] < last["SMA_200"]
        cond2 = atr > self.expansion_mult * last["ATR_SMA_50"]
        cond3 = last["Close"] < last["shifted_low_20"]
        cond4 = last["raw_mom_10"] < self.momentum_mult * atr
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

        # Signal exit: momentum recovery (>= 0)
        raw_mom = last.get("raw_mom_10", np.nan)
        if not pd.isna(raw_mom) and raw_mom >= 0:
            return ExitSignal(self.name, position.asset, "MOMENTUM_RECOVERY")

        # Signal exit: volatility contraction (ATR < 1.1x ATR_SMA)
        atr = last.get("ATR_14", np.nan)
        atr_sma = last.get("ATR_SMA_50", np.nan)
        if not pd.isna(atr) and not pd.isna(atr_sma) and atr_sma > 0:
            if atr < self.contraction_mult * atr_sma:
                return ExitSignal(self.name, position.asset, "VOL_CONTRACTION")

        # Trail hit: High >= current_stop (price rises above stop for shorts)
        if last["High"] >= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """
        Adaptive trail (3.0R->1.0x, 1.0R->1.5x, else 2.5x).
        NO explicit break-even -- the trail handles it naturally.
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

        # Adaptive trail multiplier
        if r_mult >= self.trail_tight_r:
            trail_mult = self.trail_tight_mult
        elif r_mult >= self.trail_mid_r:
            trail_mult = self.trail_mid_mult
        else:
            trail_mult = self.trail_wide_mult

        new_stop = lowest + trail_mult * atr

        # Only return if tighter (LOWER for shorts)
        if new_stop < position.current_stop:
            return new_stop
        return None
