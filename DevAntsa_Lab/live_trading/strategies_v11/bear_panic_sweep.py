"""
Bear Strategy: PanicSweepOpt (v11)
====================================
Translated from: BE11_S1_PanicSweepOpt
BTC-4h, SHORT. S=1.17, +45.8%, DD=-5.08%, 88 trades, WR=70.5%.

Entry: PanicCascade (3 red candles + panic volume + RSI<42 + death cross)
Gate: Close < SMA(200), EMA(20) < EMA(50)
Exit: Time-decay trail (sweep STOP=1.5, BE=1.2), partials, loser cuts
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import (
    calculate_sma, calculate_ema, calculate_atr, calculate_atr_percentile,
    calculate_rsi_ewm, calculate_roc, calculate_volume_ratio,
)


class PanicSweepOpt(StrategyBase):

    name = "PanicSweepOpt"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["BTCUSDT"]
    timeframe = "240"
    min_bars = 600

    has_trailing_stop = True
    has_target_exit = True

    SMA_PERIOD = 200
    RSI_PERIOD = 17
    RSI_ENTRY = 42
    EMA_FAST = 20
    EMA_SLOW = 50
    VOL_MULT = 2.0
    VOL_AVG_PERIOD = 10
    ATR_PERIOD = 14

    # Sweep-optimized exit params
    STOP_ATR_MULT = 1.5
    RISK_PCT = 0.02
    BE_R = 1.2
    VOL_THRESHOLD = 0.5

    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    QUIET_MAX_HOLD = 15
    VOL_MAX_HOLD = 13
    QUIET_TRAIL_START = 1.8
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 2.0
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 1.0
    VOL_ATR_TARGET = 2.0

    DEEP_LOSER_BAR = 6
    DEEP_LOSER_R = -0.7

    PARTIAL1_R = 0.8
    PARTIAL1_PCT = 0.35
    PARTIAL2_R = 2.0
    PARTIAL2_PCT = 0.40
    PARTIAL3_R = 3.0
    PARTIAL3_PCT = 0.50

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = calculate_sma(df["Close"], self.SMA_PERIOD)
        df["ATR"] = calculate_atr(df, self.ATR_PERIOD)
        df["ATR_pctile"] = calculate_atr_percentile(df, self.ATR_PERIOD, 100)
        df["ROC_long"] = calculate_roc(df["Close"], self.REGIME_ROC_PERIOD)
        df["RSI"] = calculate_rsi_ewm(df["Close"], self.RSI_PERIOD)
        df["EMA_fast"] = calculate_ema(df["Close"], self.EMA_FAST)
        df["EMA_slow"] = calculate_ema(df["Close"], self.EMA_SLOW)
        df["vol_ratio"] = calculate_volume_ratio(df["Volume"], self.VOL_AVG_PERIOD)
        df["is_red_0"] = (df["Close"] < df["Open"]).astype(float)
        df["is_red_1"] = df["is_red_0"].shift(1)
        df["is_red_2"] = df["is_red_0"].shift(2)
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.SMA_PERIOD + 10:
            return None
        last = df.iloc[-1]
        atr = last["ATR"]
        sma = last.get("SMA_200", np.nan)
        if pd.isna(atr) or atr <= 0 or pd.isna(sma):
            return None

        price = last["Close"]
        if price >= sma:
            return None

        # 3 consecutive red candles
        for col in ["is_red_0", "is_red_1", "is_red_2"]:
            val = last.get(col, np.nan)
            if pd.isna(val) or val < 1.0:
                return None

        # Panic volume
        vr = last.get("vol_ratio", np.nan)
        if pd.isna(vr) or vr < self.VOL_MULT:
            return None

        # RSI filter
        rsi = last.get("RSI", np.nan)
        if pd.isna(rsi) or rsi >= self.RSI_ENTRY:
            return None

        # Death cross gate
        ema_f = last.get("EMA_fast", np.nan)
        ema_s = last.get("EMA_slow", np.nan)
        if pd.isna(ema_f) or pd.isna(ema_s) or ema_f >= ema_s:
            return None

        # Regime scale
        roc_l = last.get("ROC_long", np.nan)
        regime_scale = 1.0
        if not pd.isna(roc_l) and roc_l > self.REGIME_BULL_THRESH:
            regime_scale = self.REGIME_SCALE

        risk_pct = self.RISK_PCT * regime_scale
        stop_dist = atr * self.STOP_ATR_MULT
        if stop_dist <= 0:
            return None

        return Signal(
            strategy_name=self.name,
            regime=self.regime,
            direction=self.direction,
            asset="",
            entry_price=price,
            stop_price=price + stop_dist,
            stop_distance_pct=stop_dist / price,
            metadata={
                "risk_pct": risk_pct,
                "initial_stop_dist": stop_dist,
                "partial_stage": 0,
            },
        )

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        price = last["Close"]
        high = last["High"]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        risk = position.metadata.get("initial_stop_dist", atr * self.STOP_ATR_MULT)
        if risk <= 0:
            risk = atr * self.STOP_ATR_MULT
        r_mult = (position.entry_price - price) / risk
        stage = position.metadata.get("partial_stage", 0)

        atr_p = last.get("ATR_pctile", np.nan)
        is_volatile = not pd.isna(atr_p) and atr_p >= self.VOL_THRESHOLD
        max_hold = self.VOL_MAX_HOLD if is_volatile else self.QUIET_MAX_HOLD
        atr_target = self.VOL_ATR_TARGET if is_volatile else self.QUIET_ATR_TARGET

        # Stop hit
        if high >= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Deep loser
        if position.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
            return ExitSignal(self.name, position.asset, "DEEP_LOSER")

        # Max hold
        if position.bars_held >= max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        # ATR target
        profit_pts = position.entry_price - price
        if profit_pts > atr_target * atr:
            return ExitSignal(self.name, position.asset, "ATR_TARGET")

        # Partials
        if stage < 1 and r_mult >= self.PARTIAL1_R:
            return ExitSignal(self.name, position.asset, "PARTIAL_S1", metadata={
                "partial": True, "close_pct": self.PARTIAL1_PCT,
                "update_metadata": {"partial_stage": 1},
            })
        if stage < 2 and r_mult >= self.PARTIAL2_R:
            return ExitSignal(self.name, position.asset, "PARTIAL_S2", metadata={
                "partial": True, "close_pct": self.PARTIAL2_PCT,
                "update_metadata": {"partial_stage": 2},
            })
        if stage < 3 and r_mult >= self.PARTIAL3_R:
            return ExitSignal(self.name, position.asset, "PARTIAL_S3", metadata={
                "partial": True, "close_pct": self.PARTIAL3_PCT,
                "update_metadata": {"partial_stage": 3},
            })
        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        last = df.iloc[-1]
        price = last["Close"]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        risk = position.metadata.get("initial_stop_dist", atr * self.STOP_ATR_MULT)
        if risk <= 0:
            risk = atr * self.STOP_ATR_MULT
        r_mult = (position.entry_price - price) / risk

        atr_p = last.get("ATR_pctile", np.nan)
        is_volatile = not pd.isna(atr_p) and atr_p >= self.VOL_THRESHOLD

        max_hold = self.VOL_MAX_HOLD if is_volatile else self.QUIET_MAX_HOLD
        trail_start = self.VOL_TRAIL_START if is_volatile else self.QUIET_TRAIL_START
        trail_end = self.VOL_TRAIL_END if is_volatile else self.QUIET_TRAIL_END

        # Break-even
        be_stop = position.entry_price if r_mult >= self.BE_R else float("inf")

        # Time-decay trail
        hold_frac = min(position.bars_held / max_hold, 1.0)
        trail_mult = trail_start + (trail_end - trail_start) * hold_frac
        trail_stop = price + atr * trail_mult

        new_stop = min(trail_stop, be_stop)
        if new_stop < position.current_stop:
            return new_stop
        return None
