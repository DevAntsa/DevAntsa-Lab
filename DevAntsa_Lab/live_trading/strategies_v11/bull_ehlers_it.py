"""
Bull Strategy: EhlersInstantTrend (v11)
=======================================
SOL-4h, LONG. Ehlers Instantaneous Trendline crossover.

Entry (all 3 required):
    1. Close > SMA(200)
    2. SMA(50) > SMA(200)
    3. Close crosses ABOVE Ehlers IT from below

Ehlers IT: alpha=0.035 (sharp optimum), wider ATR stop 3.2x.
Exit: Tiered R-based trail, 3-stage partials, break-even, loser cuts, max hold 100.
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import (
    calculate_sma, calculate_atr,
)


def calc_ehlers_it(close_series: pd.Series, alpha: float = 0.035) -> pd.Series:
    """
    Ehlers Instantaneous Trendline.
    Recursive filter with alpha parameter controlling smoothness.
    """
    c = close_series.values
    n = len(c)
    it = np.full(n, np.nan)
    if n < 2:
        return pd.Series(it, index=close_series.index)
    it[0] = c[0]
    it[1] = c[1]
    for i in range(2, n):
        if np.isnan(c[i]) or np.isnan(c[i - 1]) or np.isnan(c[i - 2]):
            it[i] = it[i - 1] if not np.isnan(it[i - 1]) else c[i]
            continue
        it[i] = (
            (alpha - alpha**2 / 4.0) * c[i]
            + (alpha**2 / 2.0) * c[i - 1]
            - (alpha - 3.0 * alpha**2 / 4.0) * c[i - 2]
            + 2.0 * (1.0 - alpha) * it[i - 1]
            - (1.0 - alpha) ** 2 * it[i - 2]
        )
    return pd.Series(it, index=close_series.index)


class EhlersInstantTrend(StrategyBase):

    name = "EhlersInstantTrend"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "240"
    min_bars = 250

    has_trailing_stop = True
    has_target_exit = False

    # Ehlers IT
    ALPHA = 0.035

    # Trend gate
    SMA_TREND = 200
    SMA_FAST = 50

    # Risk / position
    ATR_PERIOD = 14
    ATR_STOP_MULT = 3.2
    RISK_PCT = 0.020
    POS_CAP = 0.7

    # Max hold
    MAX_HOLD = 100

    # Break-even
    BE_THRESHOLD_R = 1.5

    # Loser cuts
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0

    # Tiered trailing stop (R-based)
    TRAIL_HIGH_R = 3.0
    TRAIL_HIGH_MULT = 1.5
    TRAIL_MID_R = 1.5
    TRAIL_MID_MULT = 2.0
    TRAIL_LOW_MULT = 2.5

    # Three-stage partial cascade
    STAGE1_R = 1.0
    STAGE1_PCT = 0.20
    STAGE2_R = 2.0
    STAGE2_PCT = 0.25
    STAGE3_R = 3.0
    STAGE3_PCT = 0.35

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = calculate_sma(df["Close"], self.SMA_TREND)
        df["SMA_50"] = calculate_sma(df["Close"], self.SMA_FAST)
        df["ATR"] = calculate_atr(df, self.ATR_PERIOD)
        df["ehlers_it"] = calc_ehlers_it(df["Close"], self.ALPHA)
        df["prev_close"] = df["Close"].shift(1)
        df["prev_ehlers_it"] = df["ehlers_it"].shift(1)
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.SMA_TREND + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR"]
        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "SMA_50", "ehlers_it", "prev_close", "prev_ehlers_it"]:
            if pd.isna(last.get(col, np.nan)):
                return None

        price = last["Close"]

        # Gate 1: Close > SMA(200)
        if price <= last["SMA_200"]:
            return None
        # Gate 2: SMA(50) > SMA(200)
        if last["SMA_50"] <= last["SMA_200"]:
            return None
        # Gate 3: Close crosses ABOVE Ehlers IT from below
        if not (last["prev_close"] < last["prev_ehlers_it"] and price > last["ehlers_it"]):
            return None

        stop_dist = self.ATR_STOP_MULT * atr
        if stop_dist <= 0:
            return None
        stop_price = price - stop_dist

        return Signal(
            strategy_name=self.name,
            regime=self.regime,
            direction=self.direction,
            asset="",
            entry_price=price,
            stop_price=stop_price,
            stop_distance_pct=stop_dist / price,
            metadata={
                "risk_pct": self.RISK_PCT,
                "pos_cap": self.POS_CAP,
                "initial_stop_dist": stop_dist,
                "highest_since_entry": last["High"],
                "partial_stage": 0,
            },
        )

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        price = last["Close"]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        initial_risk = position.metadata.get("initial_stop_dist", self.ATR_STOP_MULT * atr)
        if initial_risk <= 0:
            initial_risk = self.ATR_STOP_MULT * atr
        r_mult = (price - position.entry_price) / initial_risk

        # 1. Stop hit
        if last["Low"] <= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # 2. Deep loser cut
        if position.bars_held >= self.DEEP_LOSER_BAR and r_mult <= self.DEEP_LOSER_R:
            return ExitSignal(self.name, position.asset, "DEEP_LOSER")

        # 3. Moderate loser cut
        if position.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
            return ExitSignal(self.name, position.asset, "MOD_LOSER")

        # 4. Max hold
        if position.bars_held >= self.MAX_HOLD:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        # 5-7. Three-stage partial cascade
        stage = position.metadata.get("partial_stage", 0)
        if stage < 1 and r_mult >= self.STAGE1_R:
            return ExitSignal(self.name, position.asset, "PARTIAL_S1", metadata={
                "partial": True, "close_pct": self.STAGE1_PCT,
                "update_metadata": {"partial_stage": 1},
            })
        if stage < 2 and r_mult >= self.STAGE2_R:
            return ExitSignal(self.name, position.asset, "PARTIAL_S2", metadata={
                "partial": True, "close_pct": self.STAGE2_PCT,
                "update_metadata": {"partial_stage": 2},
            })
        if stage < 3 and r_mult >= self.STAGE3_R:
            return ExitSignal(self.name, position.asset, "PARTIAL_S3", metadata={
                "partial": True, "close_pct": self.STAGE3_PCT,
                "update_metadata": {"partial_stage": 3},
            })

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        last = df.iloc[-1]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        # Track highest price since entry
        highest = position.metadata.get("highest_since_entry", position.entry_price)
        if last["High"] > highest:
            highest = last["High"]
            position.metadata["highest_since_entry"] = highest

        # R-multiple based on highest price
        initial_risk = position.metadata.get("initial_stop_dist", self.ATR_STOP_MULT * atr)
        if initial_risk <= 0:
            initial_risk = self.ATR_STOP_MULT * atr
        r_mult = (highest - position.entry_price) / initial_risk

        # Tiered trail multiplier
        if r_mult >= self.TRAIL_HIGH_R:
            trail_mult = self.TRAIL_HIGH_MULT
        elif r_mult >= self.TRAIL_MID_R:
            trail_mult = self.TRAIL_MID_MULT
        else:
            trail_mult = self.TRAIL_LOW_MULT

        new_trail = highest - trail_mult * atr

        # Break-even floor: if any partial taken or R >= threshold, floor at entry
        stage = position.metadata.get("partial_stage", 0)
        if stage > 0 or r_mult >= self.BE_THRESHOLD_R:
            new_trail = max(new_trail, position.entry_price)

        if new_trail > position.current_stop:
            return new_trail
        return None
