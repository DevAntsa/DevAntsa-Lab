"""
Bear Strategy: BCDExitTune (v11)
=================================
Translated from: BE20_S1_BCDExitTune
SOL-4h, SHORT. 4 signals: EmaRejection(A), TSIDecay(B), ExpandingBody(C), MicroBreakdown(D).

Gate: Close < SMA(200), ROC regime filter
Exit: Signal-type-stratified (A=high quality, BCD=medium), time-decay trail,
      partial cascade, loser cuts
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import (
    calculate_sma, calculate_ema, calculate_atr, calculate_atr_percentile,
    calculate_rsi_ewm, calculate_adx_ewm, calculate_adx_di_ewm,
    calculate_tsi, calculate_roc, calculate_volume_ratio,
)


class BCDExitTune(StrategyBase):

    name = "BCDExitTune"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "240"
    min_bars = 600

    has_trailing_stop = True
    has_target_exit = True

    SMA_PERIOD = 200
    ATR_PERIOD = 14
    VOL_THRESHOLD = 0.5
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    # Signal A: EmaRejection
    EMA_PERIOD = 50
    ADX_PERIOD = 14
    ADX_MIN = 20
    RSI_PERIOD = 17
    RSI_MAX = 45
    PROXIMITY_THRESHOLD = 0.008
    REJECTION_MULT = 0.985
    RISK_A = 0.020
    STOP_A = 1.5
    BE_A = 0.6
    HOLD_Q_A = 12
    HOLD_V_A = 11
    TRAIL_Q_START_A = 1.8
    TRAIL_V_START_A = 2.0
    TRAIL_END_A = 0.3
    ATR_TARGET_A = 2.5
    LOSER_BAR_A = 5
    LOSER_R_A = -0.5
    P1R_A = 1.2
    P2R_A = 2.0
    P3R_A = 3.0

    # Signal B: TSI Decay
    TSI_R = 25
    TSI_S = 13
    TSI_THRESH = -5.0
    STRUCT_SHIFT_B = 10
    VOL_RATIO_B = 2.0
    VOL_LB_B = 20
    ADX_MIN_B = 20
    RISK_B = 0.005

    # Signal B/C/D EXIT params
    STOP_BCD = 1.3
    BE_BCD = 0.20
    HOLD_Q_BCD = 11
    HOLD_V_BCD = 9
    TRAIL_Q_START_BCD = 1.0
    TRAIL_V_START_BCD = 1.1
    TRAIL_END_BCD = 0.3
    ATR_TARGET_BCD = 2.3
    DEEP_LOSER_BAR_BCD = 2
    DEEP_LOSER_R_BCD = -1.0
    MID_LOSER_BAR_BCD = 5
    MID_LOSER_R_BCD = -0.2
    LATE_LOSER_BAR_BCD = 6
    LATE_LOSER_R_BCD = 0.0
    P1R_BCD = 0.6
    P2R_BCD = 1.5
    P3R_BCD = 2.5

    # Signal C: ExpandingBody
    VOL_MULT_C = 2.0
    VOL_AVG_C = 25
    RISK_C = 0.020

    # Signal D: MicroBreakdown
    EMA_FAST_D = 12
    RSI_MAX_D = 45
    ADX_MIN_D = 20
    VOL_MULT_D = 2.0
    VOL_LB_D = 20
    RISK_D = 0.010

    # Shared partial sizes
    PARTIAL1_PCT = 0.70
    PARTIAL2_PCT = 0.60
    PARTIAL3_PCT = 0.50

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = calculate_sma(df["Close"], self.SMA_PERIOD)
        df["ATR"] = calculate_atr(df, self.ATR_PERIOD)
        df["ATR_pctile"] = calculate_atr_percentile(df, self.ATR_PERIOD, 100)
        df["ROC_long"] = calculate_roc(df["Close"], self.REGIME_ROC_PERIOD)
        df["ADX"] = calculate_adx_ewm(df, self.ADX_PERIOD)
        adx, plus_di, minus_di = calculate_adx_di_ewm(df, self.ADX_PERIOD)
        df["plus_di"] = plus_di
        df["minus_di"] = minus_di

        # Signal A
        df["EMA_50"] = calculate_ema(df["Close"], self.EMA_PERIOD)
        df["RSI"] = calculate_rsi_ewm(df["Close"], self.RSI_PERIOD)
        prox = ((df["Close"] - df["EMA_50"]).abs() / df["EMA_50"]) <= self.PROXIMITY_THRESHOLD
        df["prox_0"] = prox.astype(float)
        df["prox_1"] = df["prox_0"].shift(1)
        df["prox_2"] = df["prox_0"].shift(2)

        # Signal B
        df["TSI"] = calculate_tsi(df["Close"], self.TSI_R, self.TSI_S)
        df["TSI_prev2"] = df["TSI"].shift(2)
        df["struct_low_b"] = df["Low"].shift(self.STRUCT_SHIFT_B)
        df["vol_ratio_b"] = calculate_volume_ratio(df["Volume"], self.VOL_LB_B)

        # Signal C
        df["vol_avg_c"] = df["Volume"].rolling(self.VOL_AVG_C).mean()
        df["body"] = (df["Close"] - df["Open"]).abs()
        df["body_1"] = df["body"].shift(1)
        df["body_2"] = df["body"].shift(2)
        df["is_red"] = (df["Close"] < df["Open"]).astype(float)
        df["is_red_1"] = df["is_red"].shift(1)

        # Signal D
        df["EMA_12"] = calculate_ema(df["Close"], self.EMA_FAST_D)
        df["RSI_prev"] = df["RSI"].shift(1)
        df["above_ema12_1"] = (df["Close"].shift(1) >= df["EMA_12"].shift(1)).astype(float)
        df["above_ema12_2"] = (df["Close"].shift(2) >= df["EMA_12"].shift(2)).astype(float)
        df["above_ema12_3"] = (df["Close"].shift(3) >= df["EMA_12"].shift(3)).astype(float)
        df["vol_ratio_d"] = calculate_volume_ratio(df["Volume"], self.VOL_LB_D)
        return df

    def _nan(self, val):
        return val is None or pd.isna(val)

    def _check_a(self, last, price):
        adx = last.get("ADX", np.nan)
        if self._nan(adx) or adx < self.ADX_MIN:
            return 0
        pdi, mdi = last.get("plus_di", np.nan), last.get("minus_di", np.nan)
        if self._nan(pdi) or self._nan(mdi) or mdi <= pdi:
            return 0
        rsi = last.get("RSI", np.nan)
        if self._nan(rsi) or rsi >= self.RSI_MAX:
            return 0
        was_near = any(not self._nan(last.get(f"prox_{i}", np.nan)) and last[f"prox_{i}"] > 0.5 for i in range(3))
        if not was_near:
            return 0
        ema = last.get("EMA_50", np.nan)
        if self._nan(ema) or price >= ema * self.REJECTION_MULT:
            return 0
        return self.RISK_A

    def _check_b(self, last, price):
        tsi = last.get("TSI", np.nan)
        tsi_prev = last.get("TSI_prev2", np.nan)
        if self._nan(tsi) or self._nan(tsi_prev) or tsi >= self.TSI_THRESH or tsi >= tsi_prev:
            return 0
        struct = last.get("struct_low_b", np.nan)
        if self._nan(struct) or price >= struct:
            return 0
        vr = last.get("vol_ratio_b", np.nan)
        if self._nan(vr) or vr < self.VOL_RATIO_B:
            return 0
        adx = last.get("ADX", np.nan)
        if self._nan(adx) or adx < self.ADX_MIN_B:
            return 0
        return self.RISK_B

    def _check_c(self, last, price):
        red, red1 = last.get("is_red", np.nan), last.get("is_red_1", np.nan)
        if self._nan(red) or self._nan(red1) or red < 0.5 or red1 < 0.5:
            return 0
        body, body1, body2 = last.get("body", np.nan), last.get("body_1", np.nan), last.get("body_2", np.nan)
        if self._nan(body) or self._nan(body1) or self._nan(body2):
            return 0
        if not (body > body1 > body2):
            return 0
        vol_a = last.get("vol_avg_c", np.nan)
        if self._nan(vol_a) or vol_a <= 0 or last["Volume"] < self.VOL_MULT_C * vol_a:
            return 0
        return self.RISK_C

    def _check_d(self, last, price):
        adx = last.get("ADX", np.nan)
        if self._nan(adx) or adx < self.ADX_MIN_D:
            return 0
        was_above = any(not self._nan(last.get(f"above_ema12_{i}", np.nan)) and last[f"above_ema12_{i}"] > 0.5 for i in range(1, 4))
        if not was_above:
            return 0
        ema_f = last.get("EMA_12", np.nan)
        if self._nan(ema_f) or price >= ema_f:
            return 0
        rsi, rsi_prev = last.get("RSI", np.nan), last.get("RSI_prev", np.nan)
        if self._nan(rsi) or self._nan(rsi_prev) or rsi >= self.RSI_MAX_D or rsi >= rsi_prev:
            return 0
        vr = last.get("vol_ratio_d", np.nan)
        if self._nan(vr) or vr < self.VOL_MULT_D:
            return 0
        return self.RISK_D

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

        roc_l = last.get("ROC_long", np.nan)
        regime_scale = 1.0
        if not pd.isna(roc_l) and roc_l > self.REGIME_BULL_THRESH:
            regime_scale = self.REGIME_SCALE

        # Signal priority: A -> B -> C -> D
        risk_pct = self._check_a(last, price)
        sig, stop_mult = "A", self.STOP_A
        if risk_pct == 0:
            risk_pct = self._check_b(last, price)
            sig, stop_mult = "B", self.STOP_BCD
        if risk_pct == 0:
            risk_pct = self._check_c(last, price)
            sig, stop_mult = "C", self.STOP_BCD
        if risk_pct == 0:
            risk_pct = self._check_d(last, price)
            sig, stop_mult = "D", self.STOP_BCD
        if risk_pct == 0:
            return None

        risk_pct *= regime_scale
        stop_dist = atr * stop_mult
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
                "signal_type": sig,
                "partial_stage": 0,
            },
        )

    def _get_exit_params(self, sig_type, is_volatile):
        if sig_type == "A":
            return (self.HOLD_V_A if is_volatile else self.HOLD_Q_A,
                    self.TRAIL_V_START_A if is_volatile else self.TRAIL_Q_START_A,
                    self.TRAIL_END_A, self.ATR_TARGET_A, self.BE_A,
                    self.P1R_A, self.P2R_A, self.P3R_A)
        return (self.HOLD_V_BCD if is_volatile else self.HOLD_Q_BCD,
                self.TRAIL_V_START_BCD if is_volatile else self.TRAIL_Q_START_BCD,
                self.TRAIL_END_BCD, self.ATR_TARGET_BCD, self.BE_BCD,
                self.P1R_BCD, self.P2R_BCD, self.P3R_BCD)

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        price = last["Close"]
        high = last["High"]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        risk = position.metadata.get("initial_stop_dist", atr * 1.5)
        if risk <= 0:
            risk = atr * 1.5
        r_mult = (position.entry_price - price) / risk
        stage = position.metadata.get("partial_stage", 0)
        sig_type = position.metadata.get("signal_type", "BCD")

        atr_p = last.get("ATR_pctile", np.nan)
        is_volatile = not pd.isna(atr_p) and atr_p >= self.VOL_THRESHOLD

        max_hold, _, _, atr_target, _, p1r, p2r, p3r = self._get_exit_params(sig_type, is_volatile)

        # Stop hit
        if high >= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Loser cuts (signal-type-specific)
        if sig_type == "A":
            if position.bars_held >= self.LOSER_BAR_A and r_mult < self.LOSER_R_A:
                return ExitSignal(self.name, position.asset, "LOSER_A")
        else:
            if position.bars_held >= self.DEEP_LOSER_BAR_BCD and r_mult < self.DEEP_LOSER_R_BCD:
                return ExitSignal(self.name, position.asset, "DEEP_LOSER")
            if position.bars_held >= self.MID_LOSER_BAR_BCD and r_mult < self.MID_LOSER_R_BCD:
                return ExitSignal(self.name, position.asset, "MID_LOSER")
            if position.bars_held >= self.LATE_LOSER_BAR_BCD and r_mult <= self.LATE_LOSER_R_BCD:
                return ExitSignal(self.name, position.asset, "LATE_LOSER")

        if position.bars_held >= max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        profit_pts = position.entry_price - price
        if profit_pts > atr_target * atr:
            return ExitSignal(self.name, position.asset, "ATR_TARGET")

        if stage < 1 and r_mult >= p1r:
            return ExitSignal(self.name, position.asset, "PARTIAL_S1", metadata={
                "partial": True, "close_pct": self.PARTIAL1_PCT,
                "update_metadata": {"partial_stage": 1},
            })
        if stage < 2 and r_mult >= p2r:
            return ExitSignal(self.name, position.asset, "PARTIAL_S2", metadata={
                "partial": True, "close_pct": self.PARTIAL2_PCT,
                "update_metadata": {"partial_stage": 2},
            })
        if stage < 3 and r_mult >= p3r:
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

        risk = position.metadata.get("initial_stop_dist", atr * 1.5)
        if risk <= 0:
            risk = atr * 1.5
        r_mult = (position.entry_price - price) / risk
        sig_type = position.metadata.get("signal_type", "BCD")

        atr_p = last.get("ATR_pctile", np.nan)
        is_volatile = not pd.isna(atr_p) and atr_p >= self.VOL_THRESHOLD

        max_hold, trail_start, trail_end, _, be_r, _, _, _ = self._get_exit_params(sig_type, is_volatile)

        be_stop = position.entry_price if r_mult >= be_r else float("inf")

        hold_frac = min(position.bars_held / max_hold, 1.0)
        trail_mult = trail_start + (trail_end - trail_start) * hold_frac
        trail_stop = price + atr * trail_mult

        new_stop = min(trail_stop, be_stop)
        if new_stop < position.current_stop:
            return new_stop
        return None
