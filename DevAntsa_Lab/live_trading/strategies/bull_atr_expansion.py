"""
Bull Regime Strategy: ATRExpansionBreakout
==========================================
Translated from: T07_ATRExpansionBreakout_BTC4h
Portfolio v10 sweep-optimized: BTC-4h, S=1.22, DD=-3.5%

Entry (4 conditions -- ALL required):
    1. ATR_fast(9) > 1.15x ATR_slow(40)   (volatility expansion)
    2. Close > shifted 17-bar high         (breakout)
    3. Close > SMA(230)                    (trend filter)
    4. Volume > 1.5x avg(24)

Exit:
    - Signal: Close < SMA(230) OR ATR_fast < 0.65x ATR_slow (contraction)
    - Adaptive trailing stop (tightens as profit grows)
    - Stop: 3.5x ATR(17). Max hold: 200.
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr,
)
from DevAntsa_Lab.live_trading.config import ATR_EXPANSION_BREAKOUT


class ATRExpansionBreakout(StrategyBase):

    name = "ATRExpansionBreakout"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["BTCUSDT"]
    timeframe = "240"  # 4h
    min_bars = 280     # SMA(230) needs 230+ bars; request 280 for buffer

    atr_period: int = ATR_EXPANSION_BREAKOUT["atr_period"]                   # 17
    atr_fast: int = ATR_EXPANSION_BREAKOUT["atr_fast"]                       # 9
    atr_slow: int = ATR_EXPANSION_BREAKOUT["atr_slow"]                       # 40
    expansion_mult: float = ATR_EXPANSION_BREAKOUT["expansion_mult"]         # 1.15
    contraction_mult: float = ATR_EXPANSION_BREAKOUT["contraction_mult"]     # 0.65
    sma_period: int = ATR_EXPANSION_BREAKOUT["sma_period"]                   # 230
    hh_lookback: int = ATR_EXPANSION_BREAKOUT["hh_lookback"]                 # 17
    vol_avg_period: int = ATR_EXPANSION_BREAKOUT["vol_avg_period"]           # 24
    vol_mult: float = ATR_EXPANSION_BREAKOUT["vol_mult"]                     # 1.5
    stop_atr_mult: float = ATR_EXPANSION_BREAKOUT["stop_atr_mult"]           # 3.5
    max_hold: int = ATR_EXPANSION_BREAKOUT["max_hold"]                       # 200

    # Adaptive trail thresholds
    trail_tight_r: float = ATR_EXPANSION_BREAKOUT["trail_tight_r"]           # 4.0
    trail_mid_r: float = ATR_EXPANSION_BREAKOUT["trail_mid_r"]               # 2.0
    trail_tight_mult: float = ATR_EXPANSION_BREAKOUT["trail_tight_mult"]     # 2.0
    trail_mid_mult: float = ATR_EXPANSION_BREAKOUT["trail_mid_mult"]         # 2.5
    trail_wide_mult: float = ATR_EXPANSION_BREAKOUT["trail_wide_mult"]       # 3.0

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["ATR_17"] = calculate_atr(df, self.atr_period)
        df["ATR_fast_9"] = calculate_atr(df, self.atr_fast)
        df["ATR_slow_40"] = calculate_atr(df, self.atr_slow)
        df["SMA_230"] = df["Close"].rolling(self.sma_period).mean()
        # Shifted 17-bar high: highest high of the previous 17 bars (not including current)
        df["high_17_shifted"] = df["High"].shift(1).rolling(self.hh_lookback).max()
        df["vol_avg_24"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_17"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["ATR_fast_9", "ATR_slow_40", "SMA_230", "high_17_shifted", "vol_avg_24"]:
            if pd.isna(last[col]):
                return None

        # 4 entry conditions
        cond1 = last["ATR_fast_9"] > self.expansion_mult * last["ATR_slow_40"]
        cond2 = last["Close"] > last["high_17_shifted"]
        cond3 = last["Close"] > last["SMA_230"]
        cond4 = last["Volume"] > self.vol_mult * last["vol_avg_24"]

        if cond1 and cond2 and cond3 and cond4:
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

        # Trailing stop hit (use Low for LONG)
        if last["Low"] <= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Signal exits: Close < SMA(230) OR ATR_fast < 0.65x ATR_slow (contraction)
        if not pd.isna(last.get("SMA_230", np.nan)):
            if last["Close"] < last["SMA_230"]:
                return ExitSignal(self.name, position.asset, "SIGNAL_BELOW_SMA230")
        if not pd.isna(last.get("ATR_fast_9", np.nan)) and not pd.isna(last.get("ATR_slow_40", np.nan)):
            if last["ATR_fast_9"] < self.contraction_mult * last["ATR_slow_40"]:
                return ExitSignal(self.name, position.asset, "SIGNAL_VOL_CONTRACTION")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """
        Adaptive trailing stop -- tightens as profit grows:
            At 4.0R profit -> 2.0x ATR trail
            At 2.0R profit -> 2.5x ATR trail
            Below 2.0R     -> 3.0x ATR trail
        """
        last = df.iloc[-1]
        atr = last.get("ATR_17", np.nan)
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
