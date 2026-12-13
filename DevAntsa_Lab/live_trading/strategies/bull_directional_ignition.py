"""
Bull Regime Strategy: DirectionalIgnition
=========================================
Translated from: T09_DirectionalIgnition_BTC4h
Portfolio v10 sweep-optimized: BTC-4h, S=1.23, DD=-2.7%

Entry (5 conditions -- ALL required):
    1. ADX(17) crosses above 25 (adx[-1] > 25 AND adx[-2] <= 25)
    2. plus_di > minus_di (DI bullish)
    3. Close > EMA(21)
    4. Close > SMA(200)
    5. Volume >= 1.1x avg(20)

Exit:
    - Signal: ADX < 25 OR DI bearish OR close < EMA(21) OR close < SMA(200)
    - Adaptive trailing stop (tightens as profit grows)
    - Stop: 2.8x ATR_Wilder(17). Max hold: 180.

Uses Wilder's smoothing for ADX/DI and ATR.
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_ema, calculate_adx_di_wilder, calculate_atr_wilder,
)
from DevAntsa_Lab.live_trading.config import DIRECTIONAL_IGNITION


class DirectionalIgnition(StrategyBase):

    name = "DirectionalIgnition"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["BTCUSDT"]
    timeframe = "240"  # 4h
    min_bars = 250     # SMA(200) needs 200+ bars; request 250 for buffer

    adx_period: int = DIRECTIONAL_IGNITION["adx_period"]               # 17
    adx_thresh: int = DIRECTIONAL_IGNITION["adx_thresh"]               # 25
    ema_span: int = DIRECTIONAL_IGNITION["ema_span"]                   # 21
    sma_period: int = DIRECTIONAL_IGNITION["sma_period"]               # 200
    vol_avg_period: int = DIRECTIONAL_IGNITION["vol_avg_period"]       # 20
    vol_mult: float = DIRECTIONAL_IGNITION["vol_mult"]                 # 1.1
    atr_period: int = DIRECTIONAL_IGNITION["atr_period"]               # 17
    stop_atr_mult: float = DIRECTIONAL_IGNITION["stop_atr_mult"]       # 2.8
    max_hold: int = DIRECTIONAL_IGNITION["max_hold"]                   # 180

    # Adaptive trail thresholds
    trail_tight_r: float = DIRECTIONAL_IGNITION["trail_tight_r"]       # 3.0
    trail_mid_r: float = DIRECTIONAL_IGNITION["trail_mid_r"]           # 1.5
    trail_tight_mult: float = DIRECTIONAL_IGNITION["trail_tight_mult"] # 2.0
    trail_mid_mult: float = DIRECTIONAL_IGNITION["trail_mid_mult"]     # 2.5
    trail_wide_mult: float = DIRECTIONAL_IGNITION["trail_wide_mult"]   # 3.0

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["ATR_W17"] = calculate_atr_wilder(df, self.atr_period)
        adx, plus_di, minus_di = calculate_adx_di_wilder(df, self.adx_period)
        df["ADX_17"] = adx
        df["plus_di"] = plus_di
        df["minus_di"] = minus_di
        df["EMA_21"] = calculate_ema(df["Close"], self.ema_span)
        df["SMA_200"] = df["Close"].rolling(self.sma_period).mean()
        df["vol_avg_20"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        prev = df.iloc[-2]
        atr = last["ATR_W17"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["ADX_17", "plus_di", "minus_di", "EMA_21", "SMA_200", "vol_avg_20"]:
            if pd.isna(last[col]):
                return None
        if pd.isna(prev["ADX_17"]):
            return None

        # 5 entry conditions
        cond1 = last["ADX_17"] > self.adx_thresh and prev["ADX_17"] <= self.adx_thresh
        cond2 = last["plus_di"] > last["minus_di"]
        cond3 = last["Close"] > last["EMA_21"]
        cond4 = last["Close"] > last["SMA_200"]
        cond5 = last["Volume"] >= self.vol_mult * last["vol_avg_20"]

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
                    "initial_atr": atr,
                },
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]

        # Trailing stop hit (use Low for LONG)
        if last["Low"] <= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Signal exits: ADX < 25 OR DI bearish OR close < EMA(21) OR close < SMA(200)
        if not pd.isna(last.get("ADX_17", np.nan)):
            if last["ADX_17"] < self.adx_thresh:
                return ExitSignal(self.name, position.asset, "SIGNAL_ADX_BELOW_THRESH")
        if not pd.isna(last.get("plus_di", np.nan)) and not pd.isna(last.get("minus_di", np.nan)):
            if last["plus_di"] <= last["minus_di"]:
                return ExitSignal(self.name, position.asset, "SIGNAL_DI_BEARISH")
        if not pd.isna(last.get("EMA_21", np.nan)):
            if last["Close"] < last["EMA_21"]:
                return ExitSignal(self.name, position.asset, "SIGNAL_BELOW_EMA21")
        if not pd.isna(last.get("SMA_200", np.nan)):
            if last["Close"] < last["SMA_200"]:
                return ExitSignal(self.name, position.asset, "SIGNAL_BELOW_SMA200")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """
        Adaptive trailing stop -- tightens as profit grows:
            At 3.0R profit -> 2.0x ATR trail
            At 1.5R profit -> 2.5x ATR trail
            Below 1.5R     -> 3.0x ATR trail
        """
        last = df.iloc[-1]
        atr = last.get("ATR_W17", np.nan)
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
