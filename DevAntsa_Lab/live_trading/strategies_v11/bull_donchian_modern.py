"""
Bull Strategy: BTCDonchianModern (v11)
======================================
Translated from: BB23_S2_BTCDonchianModern
BTC-4h, LONG. S=1.35, +58.0%, DD=-5.60%, WF 103%.

Entry: Donchian 20-bar breakout + ATR expansion + SMA200 gate
Exit: R-based adaptive trail, 3-stage partials, patient loser cuts, max hold 200
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import (
    calculate_sma, calculate_atr, calculate_donchian_high,
)


class DonchianModern(StrategyBase):

    name = "DonchianModern"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["BTCUSDT"]
    timeframe = "240"
    min_bars = 300

    has_trailing_stop = True
    has_target_exit = False

    DONCHIAN_PERIOD = 20
    SMA_TREND = 200
    ATR_PERIOD = 14
    ATR_STOP_MULT = 2.5
    MAX_HOLD = 200
    BE_THRESHOLD_R = 1.0
    RISK_PCT = 0.011

    DEEP_LOSER_BAR = 6
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0

    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0

    STAGE1_R = 1.5
    STAGE1_PCT = 0.20
    STAGE2_R = 2.5
    STAGE2_PCT = 0.25
    STAGE3_R = 3.5
    STAGE3_PCT = 0.35

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = calculate_sma(df["Close"], self.SMA_TREND)
        df["ATR"] = calculate_atr(df, self.ATR_PERIOD)
        df["ATR_slow"] = calculate_atr(df, 50)
        df["donchian_high"] = calculate_donchian_high(df["High"], self.DONCHIAN_PERIOD)
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.SMA_TREND + 2:
            return None
        last = df.iloc[-1]
        atr = last["ATR"]
        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "ATR_slow", "donchian_high"]:
            if pd.isna(last.get(col, np.nan)):
                return None

        price = last["Close"]
        high = last["High"]

        # Gate 1: Price > SMA(200)
        if price <= last["SMA_200"]:
            return None
        # Gate 2: Donchian breakout
        if high <= last["donchian_high"]:
            return None
        # Gate 3: ATR expansion
        if atr <= last["ATR_slow"]:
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
                "initial_stop_dist": stop_dist,
                "highest_since_entry": high,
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

        if last["Low"] <= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")
        if position.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
            return ExitSignal(self.name, position.asset, "DEEP_LOSER")
        if position.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
            return ExitSignal(self.name, position.asset, "MOD_LOSER")
        if position.bars_held >= self.MAX_HOLD:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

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

        highest = position.metadata.get("highest_since_entry", position.entry_price)
        if last["High"] > highest:
            highest = last["High"]
            position.metadata["highest_since_entry"] = highest

        initial_risk = position.metadata.get("initial_stop_dist", self.ATR_STOP_MULT * atr)
        if initial_risk <= 0:
            initial_risk = self.ATR_STOP_MULT * atr
        r_mult = (highest - position.entry_price) / initial_risk

        be_stop = position.entry_price if r_mult >= self.BE_THRESHOLD_R else 0.0

        if r_mult >= self.TRAIL_HIGH_R:
            trail_mult = self.TRAIL_HIGH_MULT
        elif r_mult >= self.TRAIL_MID_R:
            trail_mult = self.TRAIL_MID_MULT
        else:
            trail_mult = self.TRAIL_LOW_MULT

        new_stop = max(highest - trail_mult * atr, be_stop)
        if new_stop > position.current_stop:
            return new_stop
        return None
