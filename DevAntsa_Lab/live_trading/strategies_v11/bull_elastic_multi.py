"""
Bull Strategy: ElasticMultiSignalPortfolio (v11)
================================================
Translated from: BB21_S3_ElasticMultiSignalPortfolio
SOL-4h, LONG. S=1.61, +201.0%, DD=-8.53%, WF 85%.

3 signals (first match wins, tiered risk):
    Signal 1: ElasticReclaim (1.3-2.0% risk) -- EMA25 dip + reclaim
    Signal 2: Stochastic dip-reclaim (1.3% risk) -- %K(14) < 30 then > 40
    Signal 3: Keltner breakout (1.2% risk) -- Close > Keltner upper band

Gate: Close > SMA(200) AND SMA(50) > SMA(200)
Exit: R-based adaptive trail, 3-stage partials, loser cuts, max hold 200
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import (
    calculate_sma, calculate_ema, calculate_atr,
    calculate_stochastic_k, calculate_keltner_upper,
)


class ElasticMultiSignal(StrategyBase):

    name = "ElasticMultiSignal"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "240"
    min_bars = 300

    has_trailing_stop = True
    has_target_exit = False

    # Common params
    SMA_TREND = 200
    SMA_FAST = 50
    ATR_PERIOD = 14
    ATR_STOP_MULT = 2.5
    MAX_HOLD = 200
    BE_THRESHOLD_R = 1.0

    # Loser cuts
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0

    # Adaptive trail (R-based)
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0

    # Three-stage partial cascade
    STAGE1_R = 1.5
    STAGE1_PCT = 0.20
    STAGE2_R = 2.5
    STAGE2_PCT = 0.25
    STAGE3_R = 3.5
    STAGE3_PCT = 0.35

    # Signal 1: ElasticReclaim
    EMA_PERIOD = 25
    ELASTIC_RISK = 0.019
    ELASTIC_RISK_HIGH = 0.020
    ELASTIC_RISK_LOW = 0.013
    QUALITY_HIGH = 1.0
    QUALITY_LOW = 0.5

    # Signal 2: Stochastic
    STOCH_PERIOD = 14
    STOCH_OVERSOLD = 30
    STOCH_RECLAIM = 40
    STOCH_RISK = 0.013

    # Signal 3: Keltner
    KELTNER_EMA = 20
    KELTNER_MULT = 1.5
    KELTNER_RISK = 0.012

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = calculate_sma(df["Close"], self.SMA_TREND)
        df["SMA_50"] = calculate_sma(df["Close"], self.SMA_FAST)
        df["EMA_25"] = calculate_ema(df["Close"], self.EMA_PERIOD)
        df["ATR"] = calculate_atr(df, self.ATR_PERIOD)
        df["stoch_k"] = calculate_stochastic_k(df, self.STOCH_PERIOD)
        df["stoch_k_prev"] = df["stoch_k"].shift(1)
        df["keltner_upper"] = calculate_keltner_upper(df, self.KELTNER_EMA, self.ATR_PERIOD, self.KELTNER_MULT)
        df["keltner_upper_prev"] = df["keltner_upper"].shift(1)
        df["prev_low"] = df["Low"].shift(1)
        df["prev_close"] = df["Close"].shift(1)
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.SMA_TREND + 2:
            return None

        last = df.iloc[-1]
        atr = last["ATR"]
        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "SMA_50", "EMA_25", "stoch_k", "stoch_k_prev",
                     "keltner_upper", "keltner_upper_prev", "prev_low", "prev_close"]:
            if pd.isna(last.get(col, np.nan)):
                return None

        price = last["Close"]

        # Common trend gate
        if price <= last["SMA_200"]:
            return None
        if last["SMA_50"] <= last["SMA_200"]:
            return None

        risk_pct = None
        signal_name = None

        # SIGNAL 1: ElasticReclaim (highest priority)
        elastic = (last["prev_low"] < last["EMA_25"] and
                   price > last["prev_close"] and
                   price > last["EMA_25"])
        if elastic:
            dip_depth = (last["EMA_25"] - last["prev_low"]) / atr
            if dip_depth >= self.QUALITY_HIGH:
                risk_pct = self.ELASTIC_RISK_HIGH
            elif dip_depth >= self.QUALITY_LOW:
                risk_pct = self.ELASTIC_RISK
            else:
                risk_pct = self.ELASTIC_RISK_LOW
            signal_name = "ElasticReclaim"

        # SIGNAL 2: Stochastic dip-reclaim
        if risk_pct is None:
            stoch = (last["stoch_k_prev"] < self.STOCH_OVERSOLD and
                     last["stoch_k"] > self.STOCH_RECLAIM)
            if stoch:
                risk_pct = self.STOCH_RISK
                signal_name = "StochDip"

        # SIGNAL 3: Keltner breakout
        if risk_pct is None:
            keltner = (last["prev_close"] <= last["keltner_upper_prev"] and
                       price > last["keltner_upper"])
            if keltner:
                risk_pct = self.KELTNER_RISK
                signal_name = "KeltnerBreak"

        if risk_pct is None:
            return None

        stop_dist = self.ATR_STOP_MULT * atr
        if stop_dist <= 0:
            return None
        stop_price = price - stop_dist
        stop_dist_pct = stop_dist / price

        return Signal(
            strategy_name=self.name,
            regime=self.regime,
            direction=self.direction,
            asset="",
            entry_price=price,
            stop_price=stop_price,
            stop_distance_pct=stop_dist_pct,
            metadata={
                "risk_pct": risk_pct,
                "initial_stop_dist": stop_dist,
                "highest_since_entry": last["High"],
                "partial_stage": 0,
                "signal_name": signal_name,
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

        # Trailing stop hit
        if last["Low"] <= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Deep loser cut
        if position.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
            return ExitSignal(self.name, position.asset, "DEEP_LOSER")

        # Moderate loser cut
        if position.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
            return ExitSignal(self.name, position.asset, "MOD_LOSER")

        # Max hold
        if position.bars_held >= self.MAX_HOLD:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        # Three-stage partial cascade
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

        # R-multiple
        initial_risk = position.metadata.get("initial_stop_dist", self.ATR_STOP_MULT * atr)
        if initial_risk <= 0:
            initial_risk = self.ATR_STOP_MULT * atr
        r_mult = (highest - position.entry_price) / initial_risk

        # Break-even
        be_stop = position.entry_price if r_mult >= self.BE_THRESHOLD_R else 0.0

        # Adaptive trail multiplier
        if r_mult >= self.TRAIL_HIGH_R:
            trail_mult = self.TRAIL_HIGH_MULT
        elif r_mult >= self.TRAIL_MID_R:
            trail_mult = self.TRAIL_MID_MULT
        else:
            trail_mult = self.TRAIL_LOW_MULT

        trail_stop = highest - (trail_mult * atr)
        new_stop = max(trail_stop, be_stop)

        if new_stop > position.current_stop:
            return new_stop
        return None
