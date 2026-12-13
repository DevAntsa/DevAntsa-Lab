"""
Bear Regime Strategy: BearishLowerHigh
======================================
Portfolio v10 sweep-optimized: ETH-4h, S=1.44, DD=-3.40%

Entry (6 conditions -- ALL required):
    1. Close < SMA(200)                                  (bear gate)
    2. Current high < max of highs[-11:-5]               (lower high formation)
    3. Close < min of lows[-18:-1]                       (structural breakdown)
    4. ADX(14) > 20                                      (trending)
    5. RSI(17) < 45                                      (bearish momentum)
    6. Volume > 2.0x avg(20)                             (conviction)

Exit:
    - Multi-exit: Close >= SMA(200) OR close > EMA(50)*1.005
                  OR ADX < 18 OR RSI > 52
    - Adaptive trailing stop + break-even at 1R
    - Stop: 1.2x ATR(14). Max hold: 150 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_rsi, calculate_ema, calculate_adx_di,
)
from DevAntsa_Lab.live_trading.config import BEARISH_LOWER_HIGH


class BearishLowerHigh(StrategyBase):

    name = "BearishLowerHigh"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "240"  # 4h
    min_bars = 250

    sma_period: int = BEARISH_LOWER_HIGH["sma_period"]           # 200
    ema_period: int = BEARISH_LOWER_HIGH["ema_period"]           # 50
    adx_period: int = BEARISH_LOWER_HIGH["adx_period"]           # 14
    adx_entry: int = BEARISH_LOWER_HIGH["adx_entry"]             # 20
    adx_exit: int = BEARISH_LOWER_HIGH["adx_exit"]               # 18
    rsi_period: int = BEARISH_LOWER_HIGH["rsi_period"]           # 17
    rsi_entry: int = BEARISH_LOWER_HIGH["rsi_entry"]             # 45
    rsi_exit: int = BEARISH_LOWER_HIGH["rsi_exit"]               # 52
    ema_exit_mult: float = BEARISH_LOWER_HIGH["ema_exit_mult"]   # 1.005
    vol_avg_period: int = BEARISH_LOWER_HIGH["vol_avg_period"]   # 20
    vol_mult: float = BEARISH_LOWER_HIGH["vol_mult"]             # 2.0
    atr_period: int = BEARISH_LOWER_HIGH["atr_period"]           # 14
    stop_atr_mult: float = BEARISH_LOWER_HIGH["stop_atr_mult"]  # 1.2
    low_lookback: int = BEARISH_LOWER_HIGH["low_lookback"]       # 18
    max_hold: int = BEARISH_LOWER_HIGH["max_hold"]               # 150

    # Adaptive trail thresholds
    trail_tight_r: float = BEARISH_LOWER_HIGH["trail_tight_r"]       # 2.5
    trail_mid_r: float = BEARISH_LOWER_HIGH["trail_mid_r"]           # 0.8
    trail_tight_mult: float = BEARISH_LOWER_HIGH["trail_tight_mult"] # 1.5
    trail_mid_mult: float = BEARISH_LOWER_HIGH["trail_mid_mult"]     # 1.5
    trail_wide_mult: float = BEARISH_LOWER_HIGH["trail_wide_mult"]   # 2.0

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
        df["vol_avg_20"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "EMA_50", "ADX_14", "RSI_17", "vol_avg_20"]:
            if pd.isna(last[col]):
                return None

        # Need enough bars for lookback conditions
        if len(df) < 20:
            return None

        # 6 entry conditions
        cond1 = last["Close"] < last["SMA_200"]
        # Lower high: current high < max of highs from bars [-11:-5]
        cond2 = last["High"] < df["High"].iloc[-11:-5].max()
        # Structural breakdown: close < min of lows from bars [-18:-1]
        cond3 = last["Close"] < df["Low"].iloc[-18:-1].min()
        cond4 = last["ADX_14"] > self.adx_entry
        cond5 = last["RSI_17"] < self.rsi_entry
        cond6 = last["Volume"] > self.vol_mult * last["vol_avg_20"]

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
