"""
Bear Regime Strategy: EMARejectionADX
=====================================
Portfolio v10 sweep-optimized: ETH-4h, S=1.21, DD=-1.64%

Entry (6 conditions -- ALL required):
    1. Close < SMA(200)                                  (bear gate)
    2. Price near EMA(50) within last 3 bars             (proximity test)
    3. Close < EMA(50) * (1 - 0.005)                     (rejection confirmed)
    4. ADX(14) > 18                                      (trending)
    5. minus_di > plus_di                                (bearish DI direction)
    6. RSI(17) < 45                                      (bearish momentum)

Exit:
    - Multi-exit: Close >= SMA(200) OR close > EMA(50)*1.005
                  OR ADX < 18 OR RSI > 52 OR plus_di > minus_di
    - Adaptive trailing stop + break-even at 1R
    - Stop: 2.0x ATR(14). Max hold: 150 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_rsi, calculate_ema, calculate_adx_di,
)
from DevAntsa_Lab.live_trading.config import EMA_REJECTION_ADX


class EMARejectionADX(StrategyBase):

    name = "EMARejectionADX"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "240"  # 4h
    min_bars = 250

    sma_period: int = EMA_REJECTION_ADX["sma_period"]           # 200
    ema_period: int = EMA_REJECTION_ADX["ema_period"]           # 50
    ema_proximity: float = EMA_REJECTION_ADX["ema_proximity"]   # 0.005
    ema_rejection: float = EMA_REJECTION_ADX["ema_rejection"]   # 0.005
    adx_period: int = EMA_REJECTION_ADX["adx_period"]           # 14
    adx_entry: int = EMA_REJECTION_ADX["adx_entry"]             # 18
    adx_exit: int = EMA_REJECTION_ADX["adx_exit"]               # 18
    ema_exit_mult: float = EMA_REJECTION_ADX["ema_exit_mult"]   # 1.005
    rsi_period: int = EMA_REJECTION_ADX["rsi_period"]           # 17
    rsi_entry: int = EMA_REJECTION_ADX["rsi_entry"]             # 45
    rsi_exit: int = EMA_REJECTION_ADX["rsi_exit"]               # 52
    atr_period: int = EMA_REJECTION_ADX["atr_period"]           # 14
    stop_atr_mult: float = EMA_REJECTION_ADX["stop_atr_mult"]   # 2.0
    max_hold: int = EMA_REJECTION_ADX["max_hold"]               # 150

    # Adaptive trail thresholds
    trail_tight_r: float = EMA_REJECTION_ADX["trail_tight_r"]       # 2.5
    trail_mid_r: float = EMA_REJECTION_ADX["trail_mid_r"]           # 1.0
    trail_tight_mult: float = EMA_REJECTION_ADX["trail_tight_mult"] # 1.5
    trail_mid_mult: float = EMA_REJECTION_ADX["trail_mid_mult"]     # 1.8
    trail_wide_mult: float = EMA_REJECTION_ADX["trail_wide_mult"]   # 2.0

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = df["Close"].rolling(self.sma_period).mean()
        df["EMA_50"] = calculate_ema(df["Close"], self.ema_period)
        adx, plus_di, minus_di = calculate_adx_di(df, self.adx_period)
        df["ADX_14"] = adx
        df["plus_di"] = plus_di
        df["minus_di"] = minus_di
        df["RSI_17"] = calculate_rsi(df["Close"], self.rsi_period)
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "EMA_50", "ADX_14", "plus_di", "minus_di", "RSI_17"]:
            if pd.isna(last[col]):
                return None

        # Need at least 3 bars for proximity check
        if len(df) < 4:
            return None

        # 6 entry conditions
        cond1 = last["Close"] < last["SMA_200"]

        # Proximity check: abs(close - ema50) / ema50 <= 0.005 for any of last 3 bars
        proximity_found = False
        for offset in [-1, -2, -3]:
            bar = df.iloc[offset]
            bar_ema = bar.get("EMA_50", np.nan)
            if pd.isna(bar_ema) or bar_ema <= 0:
                continue
            if abs(bar["Close"] - bar_ema) / bar_ema <= self.ema_proximity:
                proximity_found = True
                break
        cond2 = proximity_found

        # Rejection: close < EMA(50) * (1 - proximity)
        cond3 = last["Close"] < last["EMA_50"] * (1 - self.ema_rejection)

        cond4 = last["ADX_14"] > self.adx_entry
        cond5 = last["minus_di"] > last["plus_di"]
        cond6 = last["RSI_17"] < self.rsi_entry

        if cond1 and cond2 and cond3 and cond4 and cond5 and cond6:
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

        # Reversal exit: Close > EMA(50) * 1.005
        ema50 = last.get("EMA_50", np.nan)
        if not pd.isna(ema50) and last["Close"] > ema50 * self.ema_exit_mult:
            return ExitSignal(self.name, position.asset, "REVERSAL_EMA50")

        # Reversal exit: ADX < 18
        adx = last.get("ADX_14", np.nan)
        if not pd.isna(adx) and adx < self.adx_exit:
            return ExitSignal(self.name, position.asset, "REVERSAL_ADX_LOW")

        # Reversal exit: RSI > 52
        rsi = last.get("RSI_17", np.nan)
        if not pd.isna(rsi) and rsi > self.rsi_exit:
            return ExitSignal(self.name, position.asset, "REVERSAL_RSI_HIGH")

        # Reversal exit: plus_di > minus_di
        plus_di = last.get("plus_di", np.nan)
        minus_di = last.get("minus_di", np.nan)
        if not pd.isna(plus_di) and not pd.isna(minus_di) and plus_di > minus_di:
            return ExitSignal(self.name, position.asset, "REVERSAL_DI_FLIP")

        # Trail hit: High >= current_stop (price rises above stop for shorts)
        if last["High"] >= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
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

        # Break-even at 1R: cap at entry_price
        if r_mult >= 1.0:
            new_stop = min(new_stop, position.entry_price)
            position.metadata["breakeven_reached"] = True

        # Only return if tighter (LOWER for shorts)
        if new_stop < position.current_stop:
            return new_stop
        return None
