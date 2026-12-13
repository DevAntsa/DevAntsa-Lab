"""
Bear Regime Strategy: PanicAcceleration
=======================================
Portfolio v10 sweep-optimized: BTC-4h, S=1.19, DD=-2.60%

Entry (6 conditions -- ALL required):
    1. Close < SMA(230)                              (bear gate)
    2. 3 consecutive red candles                     (selling pressure)
    3. Volume > 2.0x avg(10)                         (panic volume)
    4. RSI(17) < 45                                  (bearish momentum)
    5. Momentum(8) < 0                               (negative pct change)
    6. EMA(20) < EMA(50)                             (death cross)

Exit:
    - Reversal exit: Close >= SMA(230)
    - ROC-adaptive trail at 1R+ with base adaptive trail
    - Break-even at 1R
    - Stop: 2.0x ATR(14). Max hold: 150 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_rsi, calculate_ema, calculate_roc_pct,
)
from DevAntsa_Lab.live_trading.config import PANIC_ACCELERATION


class PanicAcceleration(StrategyBase):

    name = "PanicAcceleration"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["BTCUSDT"]
    timeframe = "240"  # 4h
    min_bars = 280

    sma_period: int = PANIC_ACCELERATION["sma_period"]           # 230
    vol_avg_period: int = PANIC_ACCELERATION["vol_avg_period"]   # 10
    vol_mult: float = PANIC_ACCELERATION["vol_mult"]             # 2.0
    rsi_period: int = PANIC_ACCELERATION["rsi_period"]           # 17
    rsi_entry: int = PANIC_ACCELERATION["rsi_entry"]             # 45
    mom_period: int = PANIC_ACCELERATION["mom_period"]           # 8
    ema_fast: int = PANIC_ACCELERATION["ema_fast"]               # 20
    ema_slow: int = PANIC_ACCELERATION["ema_slow"]               # 50
    roc_period: int = PANIC_ACCELERATION["roc_period"]           # 10
    atr_period: int = PANIC_ACCELERATION["atr_period"]           # 14
    stop_atr_mult: float = PANIC_ACCELERATION["stop_atr_mult"]   # 2.0
    max_hold: int = PANIC_ACCELERATION["max_hold"]               # 150

    # Adaptive trail thresholds
    trail_tight_r: float = PANIC_ACCELERATION["trail_tight_r"]       # 2.5
    trail_mid_r: float = PANIC_ACCELERATION["trail_mid_r"]           # 0.8
    trail_tight_mult: float = PANIC_ACCELERATION["trail_tight_mult"] # 1.5
    trail_mid_mult: float = PANIC_ACCELERATION["trail_mid_mult"]     # 1.5
    trail_wide_mult: float = PANIC_ACCELERATION["trail_wide_mult"]   # 2.0

    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_230"] = df["Close"].rolling(self.sma_period).mean()
        df["RSI_17"] = calculate_rsi(df["Close"], self.rsi_period)
        df["mom_8"] = df["Close"].pct_change(self.mom_period)
        df["EMA_20"] = calculate_ema(df["Close"], self.ema_fast)
        df["EMA_50"] = calculate_ema(df["Close"], self.ema_slow)
        df["ROC_10"] = calculate_roc_pct(df["Close"], self.roc_period)
        df["vol_avg_10"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.sma_period + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_230", "RSI_17", "mom_8", "EMA_20", "EMA_50", "vol_avg_10"]:
            if pd.isna(last[col]):
                return None

        # Need 3 bars for consecutive red candle check
        if len(df) < 4:
            return None

        # 6 entry conditions
        cond1 = last["Close"] < last["SMA_230"]

        # 3 consecutive red candles: bars -1, -2, -3
        bar_1 = df.iloc[-1]
        bar_2 = df.iloc[-2]
        bar_3 = df.iloc[-3]
        cond2 = (bar_1["Close"] < bar_1["Open"] and
                 bar_2["Close"] < bar_2["Open"] and
                 bar_3["Close"] < bar_3["Open"])

        cond3 = last["Volume"] > self.vol_mult * last["vol_avg_10"]
        cond4 = last["RSI_17"] < self.rsi_entry
        cond5 = last["mom_8"] < 0
        cond6 = last["EMA_20"] < last["EMA_50"]

        if cond1 and cond2 and cond3 and cond4 and cond5 and cond6:
            entry_price = last["Close"]
            stop_dist = self.stop_atr_mult * atr
            stop_price = entry_price + stop_dist  # SHORT -> stop above
            stop_dist_pct = stop_dist / entry_price
            initial_risk = stop_dist / entry_price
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
                    "initial_risk": initial_risk,
                },
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]

        # Reversal exit: SMA230 reclaim
        sma = last.get("SMA_230", np.nan)
        if not pd.isna(sma) and last["Close"] >= sma:
            return ExitSignal(self.name, position.asset, "REVERSAL_SMA230")

        # Trail hit: High >= current_stop (price rises above stop for shorts)
        if last["High"] >= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """
        ROC-adaptive trail with base adaptive trail.
        Base trail: (2.5R->1.5x, 0.8R->1.5x, else 2.0x).
        At 1R+, ROC override: if ROC[-1] > ROC[-11] (recovering), use 1.5x; else 2.0x.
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

        # Base adaptive trail multiplier
        if r_mult >= self.trail_tight_r:
            trail_mult = self.trail_tight_mult
        elif r_mult >= self.trail_mid_r:
            trail_mult = self.trail_mid_mult
        else:
            trail_mult = self.trail_wide_mult

        # ROC-adaptive override at 1R+
        if r_mult >= 1.0:
            roc_curr = last.get("ROC_10", np.nan)
            if not pd.isna(roc_curr) and len(df) > 11:
                roc_prev = df["ROC_10"].iloc[-11]
                if not pd.isna(roc_prev) and roc_curr > roc_prev:
                    # Momentum recovering -> tighten
                    trail_mult = self.trail_tight_mult  # 1.5
                else:
                    trail_mult = self.trail_wide_mult   # 2.0

        new_stop = lowest + trail_mult * atr

        # Break-even at 1R: cap at entry_price
        if r_mult >= 1.0:
            new_stop = min(new_stop, position.entry_price)
            position.metadata["breakeven_reached"] = True

        # Only return if tighter (LOWER for shorts)
        if new_stop < position.current_stop:
            return new_stop
        return None
