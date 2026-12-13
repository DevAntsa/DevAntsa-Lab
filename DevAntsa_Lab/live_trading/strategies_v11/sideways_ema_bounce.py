"""
Sideways Strategy: EMABounce (v11)
===================================
Translated from: CB06_S2_MultiExitEMABounce
ETH-4h, LONG. S=0.95, +24.8%, DD=-6.31%, WF 168%.

Entry: EMA50 bounce (was below within 2 bars, now above) + volume + RSI>50
Gate: Close > SMA(200), ADX < 28
Exit: R-based adaptive trail, RSI>70, SMA200 break, BE at 1R, max hold 10
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import (
    calculate_sma, calculate_ema, calculate_atr,
    calculate_rsi_ewm, calculate_adx_di_ewm,
)


class EMABounce(StrategyBase):

    name = "EMABounce"
    regime = "sideways"
    direction = "LONG"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "240"
    min_bars = 300

    has_trailing_stop = True
    has_target_exit = False

    SMA_PERIOD = 200
    EMA_PERIOD = 50
    ADX_PERIOD = 14
    ADX_CEIL = 28
    RSI_PERIOD = 17
    RSI_EXIT_OB = 70
    ATR_PERIOD = 14
    STOP_ATR_MULT = 1.5
    MAX_HOLD = 10
    RISK_PCT = 0.01
    VOL_MULT = 1.5

    # Adaptive trail (R-based)
    TRAIL_WIDE_MULT = 2.0    # R < 1.0
    TRAIL_MID_MULT = 1.8     # 1.0 <= R < 2.5
    TRAIL_TIGHT_MULT = 1.5   # R >= 2.5
    BE_R = 1.0

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = calculate_sma(df["Close"], self.SMA_PERIOD)
        df["EMA_50"] = calculate_ema(df["Close"], self.EMA_PERIOD)
        df["ATR"] = calculate_atr(df, self.ATR_PERIOD)
        df["RSI"] = calculate_rsi_ewm(df["Close"], self.RSI_PERIOD)
        adx, plus_di, minus_di = calculate_adx_di_ewm(df, self.ADX_PERIOD)
        df["ADX"] = adx
        df["vol_avg_20"] = df["Volume"].rolling(20).mean()
        df["close_s1"] = df["Close"].shift(1)
        df["close_s2"] = df["Close"].shift(2)
        df["ema50_s1"] = df["EMA_50"].shift(1)
        df["ema50_s2"] = df["EMA_50"].shift(2)
        return df

    def _check_entry_conditions(self, last) -> bool:
        price = last["Close"]
        sma = last["SMA_200"]
        ema = last["EMA_50"]
        adx = last["ADX"]
        vol = last["Volume"]
        vol_avg = last["vol_avg_20"]
        rsi = last["RSI"]

        # Gate 1: Bull floor
        if price <= sma:
            return False
        # Gate 2: Sideways
        if adx >= self.ADX_CEIL:
            return False
        # Gate 3: Was below EMA50 within 2 bars
        was_below = False
        p1, e1 = last.get("close_s1", np.nan), last.get("ema50_s1", np.nan)
        if not pd.isna(p1) and not pd.isna(e1) and p1 < e1:
            was_below = True
        p2, e2 = last.get("close_s2", np.nan), last.get("ema50_s2", np.nan)
        if not pd.isna(p2) and not pd.isna(e2) and p2 < e2:
            was_below = True
        if not was_below:
            return False
        # Gate 4: Now above EMA50
        if price <= ema:
            return False
        # Gate 5: Volume
        if not pd.isna(vol_avg) and vol_avg > 0 and vol < self.VOL_MULT * vol_avg:
            return False
        # Gate 6: RSI > 50
        if pd.isna(rsi) or rsi <= 50:
            return False
        return True

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.SMA_PERIOD + 5:
            return None
        last = df.iloc[-1]
        atr = last["ATR"]
        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_200", "EMA_50", "ADX", "RSI", "vol_avg_20"]:
            if pd.isna(last.get(col, np.nan)):
                return None

        if not self._check_entry_conditions(last):
            return None

        price = last["Close"]
        stop_dist = self.STOP_ATR_MULT * atr
        if stop_dist <= 0:
            return None

        return Signal(
            strategy_name=self.name,
            regime=self.regime,
            direction=self.direction,
            asset="",
            entry_price=price,
            stop_price=price - stop_dist,
            stop_distance_pct=stop_dist / price,
            metadata={
                "risk_pct": self.RISK_PCT,
                "initial_stop_dist": stop_dist,
                "highest_since_entry": last["High"],
                "breakeven_set": False,
            },
        )

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        price = last["Close"]
        rsi = last.get("RSI", np.nan)
        sma = last.get("SMA_200", np.nan)

        # Trail hit
        if price <= position.current_stop and position.current_stop > 0:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")
        # SMA200 break
        if not pd.isna(sma) and price < sma:
            return ExitSignal(self.name, position.asset, "SMA200_BREAK")
        # RSI overbought
        if not pd.isna(rsi) and rsi > self.RSI_EXIT_OB:
            return ExitSignal(self.name, position.asset, "RSI_OVERBOUGHT")
        # Max hold
        if position.bars_held >= self.MAX_HOLD:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")
        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        last = df.iloc[-1]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        price = last["Close"]
        initial_risk = position.metadata.get("initial_stop_dist", self.STOP_ATR_MULT * atr)
        if initial_risk <= 0:
            initial_risk = self.STOP_ATR_MULT * atr
        r_mult = (price - position.entry_price) / initial_risk

        # Adaptive trail
        if r_mult >= 2.5:
            trail_mult = self.TRAIL_TIGHT_MULT
        elif r_mult >= 1.0:
            trail_mult = self.TRAIL_MID_MULT
        else:
            trail_mult = self.TRAIL_WIDE_MULT

        new_trail = price - trail_mult * atr

        # Break-even at 1R
        if r_mult >= self.BE_R:
            new_trail = max(new_trail, position.entry_price)
            if not position.metadata.get("breakeven_set", False):
                position.metadata["breakeven_set"] = True

        if new_trail > position.current_stop:
            return new_trail
        return None
