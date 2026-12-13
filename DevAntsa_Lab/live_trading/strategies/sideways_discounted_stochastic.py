"""
Sideways Regime Strategy: DiscountedStochasticExtension
=======================================================
Translated from: DevAntsa_Best_15min_Sideways/DiscountedStochasticExtension_XRP_21.68pct.py

Entry: Close < VWAP(20) * 0.97 AND Stochastic %K(12,3) < 20
Exit: +1% profit OR Stochastic %K > 55 OR RSI(14) > 45 OR max_hold 50 bars
Direction: LONG
Asset: XRP-15m
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_rsi,
)
from DevAntsa_Lab.live_trading.config import DISCOUNTED_STOCHASTIC_EXTENSION


def calculate_stochastic_k(
    high: pd.Series, low: pd.Series, close: pd.Series,
    k_period: int = 14, smooth: int = 3,
) -> pd.Series:
    """
    Stochastic %K (smoothed).
    Matches backtest: stochastic_k(high, low, close, k_period=12, smooth=3).
    """
    lowest_low = low.rolling(window=k_period).min()
    highest_high = high.rolling(window=k_period).max()
    raw_k = 100 * (close - lowest_low) / (highest_high - lowest_low)
    return raw_k.rolling(window=smooth).mean()


def calculate_vwap(
    high: pd.Series, low: pd.Series, close: pd.Series,
    volume: pd.Series, period: int = 20,
) -> pd.Series:
    """
    Rolling VWAP(period).
    Matches backtest: vwap(high, low, close, volume, period=20).
    """
    typical = (high + low + close) / 3
    pv = (typical * volume).rolling(window=period).sum()
    vv = volume.rolling(window=period).sum()
    return pv / vv


class DiscountedStochasticExtension(StrategyBase):
    """
    Sideways mean-reversion strategy for 15m XRP.
    Buys deep VWAP discounts with Stochastic confirmation.
    Direction: LONG only.
    Exit: Target-based (+1% profit, Stochastic recovery, RSI recovery, or max hold).
    NO trailing stop.
    """

    name = "DiscountedStochasticExtension"
    regime = "sideways"
    direction = "LONG"
    assets: List[str] = ["XRPUSDT"]
    timeframe = "15"  # 15m

    vwap_period: int = DISCOUNTED_STOCHASTIC_EXTENSION["vwap_period"]               # 20
    vwap_discount: float = DISCOUNTED_STOCHASTIC_EXTENSION["vwap_discount"]         # 0.97
    stoch_k_period: int = DISCOUNTED_STOCHASTIC_EXTENSION["stoch_k_period"]         # 12
    stoch_smooth: int = DISCOUNTED_STOCHASTIC_EXTENSION["stoch_smooth"]             # 3
    stoch_entry_threshold: float = DISCOUNTED_STOCHASTIC_EXTENSION["stoch_entry_threshold"]  # 20
    stoch_exit_threshold: float = DISCOUNTED_STOCHASTIC_EXTENSION["stoch_exit_threshold"]    # 55
    rsi_period: int = DISCOUNTED_STOCHASTIC_EXTENSION["rsi_period"]                 # 14
    rsi_exit_threshold: float = DISCOUNTED_STOCHASTIC_EXTENSION["rsi_exit_threshold"]  # 45
    profit_target_pct: float = DISCOUNTED_STOCHASTIC_EXTENSION["profit_target_pct"]    # 0.01
    stop_atr_mult: float = DISCOUNTED_STOCHASTIC_EXTENSION["stop_atr_mult"]         # 1.6
    atr_period: int = DISCOUNTED_STOCHASTIC_EXTENSION["atr_period"]                 # 12
    max_hold: int = DISCOUNTED_STOCHASTIC_EXTENSION["max_hold"]                     # 50
    has_trailing_stop = False
    has_target_exit = True

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["VWAP_20"] = calculate_vwap(df["High"], df["Low"], df["Close"], df["Volume"], self.vwap_period)
        df["Stoch_K"] = calculate_stochastic_k(df["High"], df["Low"], df["Close"], self.stoch_k_period, self.stoch_smooth)
        df["RSI_14"] = calculate_rsi(df["Close"], self.rsi_period)
        df["ATR_12"] = calculate_atr(df, self.atr_period)
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        """
        Backtest logic:
            if Close[-1] < VWAP(20)[-1] * 0.97 and Stoch_K[-1] < 20:
                buy()
        """
        if len(df) < max(self.vwap_period, self.stoch_k_period + self.stoch_smooth) + 5:
            return None

        last = df.iloc[-1]
        close = last["Close"]
        vwap = last["VWAP_20"]
        stoch_k = last["Stoch_K"]
        atr = last["ATR_12"]

        if pd.isna(vwap) or pd.isna(stoch_k) or pd.isna(atr):
            return None

        cond1 = close < vwap * self.vwap_discount
        cond2 = stoch_k < self.stoch_entry_threshold

        if cond1 and cond2:
            entry_price = close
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
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        """
        Backtest logic:
            if Close > entry * 1.01:  close (profit target)
            elif Stoch_K > 55:        close (stoch recovery)
            elif RSI > 45:            close (RSI recovery)
            elif bars_in_trade >= 50:  close (max hold)
        Also: stop loss checked via Close < stop.
        """
        last = df.iloc[-1]
        close = last["Close"]

        # Stop loss
        if close <= position.current_stop:
            return ExitSignal(self.name, position.asset, "STOP_LOSS")

        # Profit target (+1%)
        if close > position.entry_price * (1 + self.profit_target_pct):
            return ExitSignal(self.name, position.asset, "TARGET_HIT")

        # Stochastic recovery
        stoch_k = last.get("Stoch_K")
        if stoch_k is not None and not pd.isna(stoch_k):
            if stoch_k > self.stoch_exit_threshold:
                return ExitSignal(self.name, position.asset, "STOCH_RECOVERED")

        # RSI recovery
        rsi = last.get("RSI_14")
        if rsi is not None and not pd.isna(rsi):
            if rsi > self.rsi_exit_threshold:
                return ExitSignal(self.name, position.asset, "RSI_RECOVERED")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """DiscountedStochasticExtension does not use trailing stops."""
        return None
