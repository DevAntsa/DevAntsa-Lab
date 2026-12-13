"""
Bear Strategy: ExitMicroTune (v11)
===================================
Translated from: BE19_S1_ExitMicroTune
ETH-4h, SHORT. 4 signals: AccelBreakdown, LowerHigh, MFIDistribution, RSIFailureSwing.

Gate: Close < SMA(200), dual ROC regime filter (500-bar + 50-bar)
Exit: Quality-stratified (HIGH/MED), time-decay trail, ultra-fast partials,
      three-tier loser cut (bar3/-0.7, bar6/-0.2, bar9/0.0)
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import (
    calculate_sma, calculate_atr, calculate_atr_percentile,
    calculate_rsi_ewm, calculate_adx_ewm, calculate_mfi,
    calculate_roc, calculate_volume_ratio,
)


class ExitMicroTune(StrategyBase):

    name = "ExitMicroTune"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "240"
    min_bars = 600

    has_trailing_stop = True
    has_target_exit = True

    SMA_PERIOD = 200
    ATR_PERIOD = 14
    VOL_THRESHOLD = 0.5

    # Regime filter
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6
    SHORT_ROC_PERIOD = 50
    SHORT_BULL_THRESH = 3.0
    DUAL_SCALE = 0.0

    # Exit params (HIGH quality = MED quality in this strategy)
    P1R = 0.2
    BE_R = 1.2
    HOLD_Q = 11
    HOLD_V = 9
    TRAIL_QS = 1.3
    TRAIL_VS = 1.8
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 1.5
    VOL_ATR_TARGET = 2.3

    DEEP_LOSER_BAR = 3
    DEEP_LOSER_R = -0.7
    MOD_LOSER_BAR = 6
    MOD_LOSER_R = -0.2
    MILD_LOSER_BAR = 9
    MILD_LOSER_R = 0.0

    PARTIAL1_PCT = 0.60
    PARTIAL2_R = 1.2
    PARTIAL2_PCT = 0.60
    PARTIAL3_R = 2.0
    PARTIAL3_PCT = 0.55

    # Signal 1: AccelBreakdown
    SIG1_RISK = 0.012
    SIG1_STOP_MULT = 1.2
    SIG1_ROC_PERIOD = 10
    SIG1_ROC_THRESH = -4.0
    SIG1_STRUCT_SHIFT = 8
    SIG1_VOL_RATIO = 2.0
    SIG1_VOL_LB = 20

    # Signal 2: LowerHighPattern
    SIG2_RISK = 0.012
    SIG2_STOP_MULT = 1.5
    SIG2_RSI_THRESH = 47
    SIG2_ADX_THRESH = 15
    SIG2_HIGH_WIN = (14, 5)   # (start, end)
    SIG2_LOW_WIN = (18, 1)
    SIG2_VOL_RATIO = 2.0

    # Signal 3: MFI Distribution
    SIG3_RISK = 0.012
    SIG3_STOP_MULT = 1.3
    SIG3_MFI_PERIOD = 13
    SIG3_MFI_THRESH = 30
    SIG3_STRUCT_SHIFT = 19
    SIG3_VOL_RATIO = 2.0
    SIG3_VOL_LB = 23

    # Signal 4: RSI Failure Swing
    SIG4_RISK = 0.012
    SIG4_STOP_MULT = 1.3
    SIG4_OLD_PEAK_THRESH = 57
    SIG4_BOUNCE_MIN = 40
    SIG4_RSI_ENTRY_MAX = 48
    SIG4_OLD_WIN = (7, 10)  # (shift, size)
    SIG4_RECENT_WIN = (1, 4)
    SIG4_VOL_MULT = 1.5

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = calculate_sma(df["Close"], self.SMA_PERIOD)
        df["ATR"] = calculate_atr(df, self.ATR_PERIOD)
        df["ATR_pctile"] = calculate_atr_percentile(df, self.ATR_PERIOD, 100)
        df["ROC_long"] = calculate_roc(df["Close"], self.REGIME_ROC_PERIOD)
        df["ROC_short"] = calculate_roc(df["Close"], self.SHORT_ROC_PERIOD)

        # Signal 1
        df["ROC_10"] = calculate_roc(df["Close"], self.SIG1_ROC_PERIOD)
        df["ROC_10_prev"] = df["ROC_10"].shift(self.SIG1_ROC_PERIOD)
        df["struct_low_8"] = df["Low"].shift(self.SIG1_STRUCT_SHIFT)
        df["vol_ratio_20"] = calculate_volume_ratio(df["Volume"], self.SIG1_VOL_LB)

        # Signal 2
        df["RSI"] = calculate_rsi_ewm(df["Close"], 17)
        df["ADX"] = calculate_adx_ewm(df, 14)
        df["high_window"] = df["High"].shift(self.SIG2_HIGH_WIN[1]).rolling(
            self.SIG2_HIGH_WIN[0] - self.SIG2_HIGH_WIN[1], min_periods=1).max()
        df["low_window"] = df["Low"].shift(self.SIG2_LOW_WIN[1]).rolling(
            self.SIG2_LOW_WIN[0] - self.SIG2_LOW_WIN[1], min_periods=1).min()

        # Signal 3
        df["MFI"] = calculate_mfi(df, self.SIG3_MFI_PERIOD)
        df["struct_low_19"] = df["Low"].shift(self.SIG3_STRUCT_SHIFT)
        df["vol_ratio_23"] = calculate_volume_ratio(df["Volume"], self.SIG3_VOL_LB)

        # Signal 4
        df["RSI_prev"] = df["RSI"].shift(1)
        df["RSI_old_peak"] = df["RSI"].shift(self.SIG4_OLD_WIN[0]).rolling(
            self.SIG4_OLD_WIN[1], min_periods=self.SIG4_OLD_WIN[1]).max()
        df["RSI_recent_peak"] = df["RSI"].shift(self.SIG4_RECENT_WIN[0]).rolling(
            self.SIG4_RECENT_WIN[1], min_periods=self.SIG4_RECENT_WIN[1]).max()
        df["vol_ratio_s4"] = calculate_volume_ratio(df["Volume"], 20)
        return df

    def _get_regime_scale(self, last) -> float:
        roc_l = last.get("ROC_long", np.nan)
        if pd.isna(roc_l):
            return 1.0
        if roc_l > self.REGIME_BULL_THRESH:
            roc_s = last.get("ROC_short", np.nan)
            if not pd.isna(roc_s) and roc_s > self.SHORT_BULL_THRESH:
                return self.DUAL_SCALE
            return self.REGIME_SCALE
        return 1.0

    def _nan(self, val):
        return val is None or (isinstance(val, float) and val != val) or pd.isna(val)

    def _check_accel(self, last) -> bool:
        roc = last.get("ROC_10", np.nan)
        roc_prev = last.get("ROC_10_prev", np.nan)
        struct = last.get("struct_low_8", np.nan)
        vr = last.get("vol_ratio_20", np.nan)
        if self._nan(roc) or roc >= self.SIG1_ROC_THRESH:
            return False
        if self._nan(roc_prev) or roc >= roc_prev:
            return False
        if self._nan(struct) or last["Close"] >= struct:
            return False
        if self._nan(vr) or vr < self.SIG1_VOL_RATIO:
            return False
        return True

    def _check_lower_high(self, last) -> bool:
        rsi = last.get("RSI", np.nan)
        adx = last.get("ADX", np.nan)
        high_ref = last.get("high_window", np.nan)
        low_ref = last.get("low_window", np.nan)
        vr = last.get("vol_ratio_20", np.nan)
        if self._nan(rsi) or rsi >= self.SIG2_RSI_THRESH:
            return False
        if self._nan(adx) or adx < self.SIG2_ADX_THRESH:
            return False
        if self._nan(high_ref) or last["High"] >= high_ref:
            return False
        if self._nan(low_ref) or last["Close"] >= low_ref:
            return False
        if self._nan(vr) or vr < self.SIG2_VOL_RATIO:
            return False
        return True

    def _check_mfi(self, last) -> bool:
        mfi = last.get("MFI", np.nan)
        struct = last.get("struct_low_19", np.nan)
        vr = last.get("vol_ratio_23", np.nan)
        if self._nan(mfi) or mfi >= self.SIG3_MFI_THRESH:
            return False
        if self._nan(struct) or last["Close"] >= struct:
            return False
        if self._nan(vr) or vr < self.SIG3_VOL_RATIO:
            return False
        return True

    def _check_rsi_failure(self, last) -> bool:
        old_peak = last.get("RSI_old_peak", np.nan)
        recent_peak = last.get("RSI_recent_peak", np.nan)
        rsi = last.get("RSI", np.nan)
        rsi_prev = last.get("RSI_prev", np.nan)
        vr = last.get("vol_ratio_s4", np.nan)
        if self._nan(old_peak) or old_peak < self.SIG4_OLD_PEAK_THRESH:
            return False
        if self._nan(recent_peak) or recent_peak < self.SIG4_BOUNCE_MIN:
            return False
        if recent_peak >= old_peak:
            return False
        if self._nan(rsi) or self._nan(rsi_prev):
            return False
        if rsi >= self.SIG4_RSI_ENTRY_MAX or rsi >= rsi_prev:
            return False
        if self._nan(vr) or vr < self.SIG4_VOL_MULT:
            return False
        return True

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

        regime_scale = self._get_regime_scale(last)
        if regime_scale <= 0:
            return None

        # Signal priority: AccelBreakdown -> LowerHigh -> MFI -> RSI FailureSwing
        risk_pct = 0.0
        stop_mult = 0.0
        quality = "MED"
        signal_name = None

        if self._check_accel(last):
            risk_pct, stop_mult, quality, signal_name = self.SIG1_RISK, self.SIG1_STOP_MULT, "MED", "AccelBreakdown"
        elif self._check_lower_high(last):
            risk_pct, stop_mult, quality, signal_name = self.SIG2_RISK, self.SIG2_STOP_MULT, "MED", "LowerHigh"
        elif self._check_mfi(last):
            risk_pct, stop_mult, quality, signal_name = self.SIG3_RISK, self.SIG3_STOP_MULT, "MED", "MFIDistrib"
        elif self._check_rsi_failure(last):
            risk_pct, stop_mult, quality, signal_name = self.SIG4_RISK, self.SIG4_STOP_MULT, "HIGH", "RSIFailure"
        else:
            return None

        risk_pct *= regime_scale
        stop_dist = atr * stop_mult
        if stop_dist <= 0:
            return None
        stop_price = price + stop_dist  # SHORT: stop above entry

        return Signal(
            strategy_name=self.name,
            regime=self.regime,
            direction=self.direction,
            asset="",
            entry_price=price,
            stop_price=stop_price,
            stop_distance_pct=stop_dist / price,
            metadata={
                "risk_pct": risk_pct,
                "initial_stop_dist": stop_dist,
                "signal_quality": quality,
                "partial_stage": 0,
                "signal_name": signal_name,
            },
        )

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        price = last["Close"]
        high = last["High"]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        risk = position.metadata.get("initial_stop_dist", atr * 1.2)
        if risk <= 0:
            risk = atr * 1.2
        r_mult = (position.entry_price - price) / risk  # SHORT: profit when price falls
        stage = position.metadata.get("partial_stage", 0)

        atr_p = last.get("ATR_pctile", np.nan)
        is_volatile = not pd.isna(atr_p) and atr_p >= self.VOL_THRESHOLD

        max_hold = self.HOLD_V if is_volatile else self.HOLD_Q
        atr_target = self.VOL_ATR_TARGET if is_volatile else self.QUIET_ATR_TARGET

        # Stop hit (HIGH >= trail_stop for SHORT)
        if high >= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # Three-tier loser cut
        if position.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
            return ExitSignal(self.name, position.asset, "DEEP_LOSER")
        if position.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
            return ExitSignal(self.name, position.asset, "MOD_LOSER")
        if position.bars_held >= self.MILD_LOSER_BAR and r_mult <= self.MILD_LOSER_R:
            return ExitSignal(self.name, position.asset, "MILD_LOSER")

        # Max hold
        if position.bars_held >= max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        # ATR target
        profit_pts = position.entry_price - price
        if profit_pts > atr_target * atr:
            return ExitSignal(self.name, position.asset, "ATR_TARGET")

        # Partials
        if stage < 1 and r_mult >= self.P1R:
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
        """SHORT trailing stop: starts above price, moves DOWN as profit grows."""
        last = df.iloc[-1]
        price = last["Close"]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        risk = position.metadata.get("initial_stop_dist", atr * 1.2)
        if risk <= 0:
            risk = atr * 1.2
        r_mult = (position.entry_price - price) / risk

        atr_p = last.get("ATR_pctile", np.nan)
        is_volatile = not pd.isna(atr_p) and atr_p >= self.VOL_THRESHOLD

        max_hold = self.HOLD_V if is_volatile else self.HOLD_Q
        trail_start = self.TRAIL_VS if is_volatile else self.TRAIL_QS
        trail_end = self.VOL_TRAIL_END if is_volatile else self.QUIET_TRAIL_END

        # Break-even (SHORT: move trail_stop DOWN to entry price)
        be_stop = position.entry_price if r_mult >= self.BE_R else float("inf")

        # Time-decay trail
        hold_frac = min(position.bars_held / max_hold, 1.0)
        trail_mult = trail_start + (trail_end - trail_start) * hold_frac
        trail_stop = price + atr * trail_mult  # SHORT: stop above price

        # For SHORT, new stop must be LOWER (tighter) than current
        new_stop = min(trail_stop, be_stop)
        if new_stop < position.current_stop:
            return new_stop
        return None
