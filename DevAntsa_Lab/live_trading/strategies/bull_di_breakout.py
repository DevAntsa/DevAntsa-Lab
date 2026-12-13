"""
Bull Regime Strategy: DIBreakoutPyramid
=======================================
Translated from: B14_DIBreakoutPyramid_BTC4h
Portfolio v10 sweep-optimized: BTC-4h, S=1.23, DD=-6.7%

Entry (3 conditions -- ALL required):
    1. DI spread (plus_di - minus_di) > 18
    2. Close > Donchian high (20-bar shifted high)
    3. Close > SMA(200)

Exit:
    - Signal: DI spread < 5 OR close < Donchian low (20-bar shifted low) OR ADX < 18
    - Initial stop: 2.5x ATR(14), no trailing stop
    - Max hold: 150 bars

Uses Wilder's smoothing for ADX/DI.
NO trailing stop -- signal exits only + initial stop + max hold.
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_adx_di_wilder,
)
from DevAntsa_Lab.live_trading.config import DI_BREAKOUT_PYRAMID


class DIBreakoutPyramid(StrategyBase):

    name = "DIBreakoutPyramid"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["BTCUSDT"]
    timeframe = "240"  # 4h
    min_bars = 250     # SMA(200) needs 200+ bars; request 250 for buffer

    di_period: int = DI_BREAKOUT_PYRAMID["di_period"]                    # 14
    di_spread_entry: float = DI_BREAKOUT_PYRAMID["di_spread_entry"]      # 18
    donchian_period: int = DI_BREAKOUT_PYRAMID["donchian_period"]        # 20
    sma_period: int = DI_BREAKOUT_PYRAMID["sma_period"]                  # 200
    atr_period: int = DI_BREAKOUT_PYRAMID["atr_period"]                  # 14
    stop_atr_mult: float = DI_BREAKOUT_PYRAMID["stop_atr_mult"]          # 2.5
    max_hold: int = DI_BREAKOUT_PYRAMID["max_hold"]                      # 150

    # Signal exit thresholds
    di_exit_spread: float = DI_BREAKOUT_PYRAMID["di_exit_spread"]        # 5
    adx_exit: float = DI_BREAKOUT_PYRAMID["adx_exit"]                    # 18

    has_trailing_stop = False
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["ATR_14"] = calculate_atr(df, self.atr_period)
        adx, plus_di, minus_di = calculate_adx_di_wilder(df, self.di_period)
        df["ADX_14"] = adx
        df["plus_di"] = plus_di
        df["minus_di"] = minus_di
        df["di_spread"] = plus_di - minus_di
        df["SMA_200"] = df["Close"].rolling(self.sma_period).mean()
        # Donchian channels: shifted (previous bars only, not including current)
        df["donchian_high"] = df["High"].shift(1).rolling(self.donchian_period).max()
        df["donchian_low"] = df["Low"].shift(1).rolling(self.donchian_period).min()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["di_spread", "donchian_high", "SMA_200"]:
            if pd.isna(last[col]):
                return None

        # 3 entry conditions
        cond1 = last["di_spread"] > self.di_spread_entry
        cond2 = last["Close"] > last["donchian_high"]
        cond3 = last["Close"] > last["SMA_200"]

        if cond1 and cond2 and cond3:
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
                    "initial_stop_dist": stop_dist,
                },
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]

        # Stop loss hit (initial only, no trail -- use Low for LONG)
        if last["Low"] <= position.current_stop:
            return ExitSignal(self.name, position.asset, "STOP_LOSS")

        # Signal exits: DI spread < 5 OR close < Donchian low OR ADX < 18
        if not pd.isna(last.get("di_spread", np.nan)):
            if last["di_spread"] < self.di_exit_spread:
                return ExitSignal(self.name, position.asset, "SIGNAL_DI_SPREAD_NARROW")
        if not pd.isna(last.get("donchian_low", np.nan)):
            if last["Close"] < last["donchian_low"]:
                return ExitSignal(self.name, position.asset, "SIGNAL_BELOW_DONCHIAN_LOW")
        if not pd.isna(last.get("ADX_14", np.nan)):
            if last["ADX_14"] < self.adx_exit:
                return ExitSignal(self.name, position.asset, "SIGNAL_ADX_WEAK")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """No trailing stop for this strategy -- signal exits only."""
        return None
