"""
Bear Regime Strategy: MFIDistribution
=====================================
Portfolio v10 sweep-optimized: ETH-4h, S=1.12, DD=-4.01%

Entry (4 conditions -- ALL required):
    1. Close < SMA(200)                              (bear gate)
    2. MFI(17) < 26                                  (distribution / oversold)
    3. Close < 21-bar shifted low                    (breakdown)
    4. Volume > 2.0x avg(23)                         (conviction)

Exit:
    - Reversal exit: Close >= SMA(200)
    - Sweep-optimized trail (R<0.8->2.2x, R<2.5->2.0x, else 1.0x)
    - Break-even at 1R
    - Stop: 1.4x ATR(16). Max hold: 120 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_mfi,
)
from DevAntsa_Lab.live_trading.config import MFI_DISTRIBUTION


class MFIDistribution(StrategyBase):

    name = "MFIDistribution"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "240"  # 4h
    min_bars = 250

    sma_period: int = MFI_DISTRIBUTION["sma_period"]           # 200
    mfi_period: int = MFI_DISTRIBUTION["mfi_period"]           # 17
    mfi_thresh: int = MFI_DISTRIBUTION["mfi_thresh"]           # 26
    low_lookback: int = MFI_DISTRIBUTION["low_lookback"]       # 21
    vol_avg_period: int = MFI_DISTRIBUTION["vol_avg_period"]   # 23
    vol_mult: float = MFI_DISTRIBUTION["vol_mult"]             # 2.0
    atr_period: int = MFI_DISTRIBUTION["atr_period"]           # 16
    stop_atr_mult: float = MFI_DISTRIBUTION["stop_atr_mult"]   # 1.4
    trail_m0: float = MFI_DISTRIBUTION["trail_m0"]             # 2.2 (initial, R<0.8)
    trail_m1: float = MFI_DISTRIBUTION["trail_m1"]             # 2.0 (mid, 0.8-2.5R)
    trail_m2: float = MFI_DISTRIBUTION["trail_m2"]             # 1.0 (tight, R>2.5)
    max_hold: int = MFI_DISTRIBUTION["max_hold"]               # 120

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["ATR_16"] = calculate_atr(df, self.atr_period)
        df["SMA_200"] = df["Close"].rolling(self.sma_period).mean()
        df["MFI_17"] = calculate_mfi(df, self.mfi_period)
        df["shifted_low_21"] = df["Low"].rolling(self.low_lookback).min().shift(1)
        df["vol_avg_23"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_16"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "MFI_17", "shifted_low_21", "vol_avg_23"]:
            if pd.isna(last[col]):
                return None

        # 4 entry conditions
        cond1 = last["Close"] < last["SMA_200"]
        cond2 = last["MFI_17"] < self.mfi_thresh
        cond3 = last["Close"] < last["shifted_low_21"]
        cond4 = last["Volume"] > self.vol_mult * last["vol_avg_23"]

        if cond1 and cond2 and cond3 and cond4:
            entry_price = last["Close"]
            stop_dist = self.stop_atr_mult * atr
            stop_price = entry_price + stop_dist  # SHORT -> stop above
            stop_dist_pct = stop_dist / entry_price
            initial_risk_pct = stop_dist / entry_price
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
                    "initial_risk_pct": initial_risk_pct,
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
        Sweep-optimized trail:
            R < 0.8  -> 2.2x ATR (wide, let it breathe)
            R < 2.5  -> 2.0x ATR (mid)
            R >= 2.5 -> 1.0x ATR (tight, lock profits)
        Break-even at 1R: cap stop at entry_price.
        R calculated using pct-based risk for consistency.
        """
        last = df.iloc[-1]
        atr = last.get("ATR_16", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        # Update lowest_since_entry
        lowest = position.metadata.get("lowest_since_entry", last["Low"])
        if last["Low"] < lowest:
            lowest = last["Low"]
            position.metadata["lowest_since_entry"] = lowest

        # Calculate R multiples using pct-based risk
        initial_risk_pct = position.metadata.get("initial_risk_pct", 0)
        if initial_risk_pct <= 0:
            initial_stop_dist = position.metadata.get("initial_stop_dist", self.stop_atr_mult * atr)
            if initial_stop_dist > 0 and position.entry_price > 0:
                initial_risk_pct = initial_stop_dist / position.entry_price
            else:
                return None

        profit_pct = (position.entry_price - last["Close"]) / position.entry_price
        r_mult = profit_pct / initial_risk_pct if initial_risk_pct > 0 else 0

        # Sweep-optimized trail multiplier
        if r_mult >= 2.5:
            trail_mult = self.trail_m2   # 1.0 tight
        elif r_mult >= 0.8:
            trail_mult = self.trail_m1   # 2.0 mid
        else:
            trail_mult = self.trail_m0   # 2.2 wide

        new_stop = lowest + trail_mult * atr

        # Break-even at 1R: cap at entry_price
        if r_mult >= 1.0:
            new_stop = min(new_stop, position.entry_price)
            position.metadata["breakeven_reached"] = True

        # Only return if tighter (LOWER for shorts)
        if new_stop < position.current_stop:
            return new_stop
        return None
