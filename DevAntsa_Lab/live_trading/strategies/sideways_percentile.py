"""
Sideways Regime Strategy: PercentileRSIReversion
=================================================
Translated from: DevAntsa_Best_Sideways/T00_PercentileRSIReversion_BEST_3.99pct.py

Entry: RSI percentile rank < 0.32 AND BB width percentile < 0.40 AND ADX < 25
Exit: Close >= BB_mid OR RSI percentile > 0.53 OR max_hold 28 bars
Direction: LONG
Asset: SOL-4h
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_rsi, calculate_adx,
    calculate_percentile_rank, calculate_bb_mid, calculate_bb_width,
)
from DevAntsa_Lab.live_trading.config import PERCENTILE_RSI_REVERSION


class PercentileRSIReversion(StrategyBase):
    """
    Sideways mean-reversion strategy.
    Direction: LONG only (buying oversold dips).
    Exit: Target-based (BB mid, RSI recovery, or max hold).
    NO trailing stop.
    """

    name = "PercentileRSIReversion"
    regime = "sideways"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "240"  # 4h

    rsi_period: int = PERCENTILE_RSI_REVERSION["rsi_period"]                    # 14
    percentile_lookback: int = PERCENTILE_RSI_REVERSION["percentile_lookback"]  # 60
    percentile_entry: float = PERCENTILE_RSI_REVERSION["percentile_entry"]      # 0.32
    exit_rsi_percentile: float = PERCENTILE_RSI_REVERSION["exit_rsi_percentile"]  # 0.53
    bb_width_percentile_entry: float = PERCENTILE_RSI_REVERSION["bb_width_percentile_entry"]  # 0.40
    adx_threshold: float = PERCENTILE_RSI_REVERSION["adx_threshold"]            # 25
    stop_atr_mult: float = PERCENTILE_RSI_REVERSION["stop_atr_mult"]            # 2.8
    max_hold: int = PERCENTILE_RSI_REVERSION["max_hold"]                        # 28
    has_trailing_stop = False
    has_target_exit = True

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["RSI_14"] = calculate_rsi(df["Close"], self.rsi_period)
        df["RSI_pct"] = calculate_percentile_rank(df["RSI_14"], self.percentile_lookback)
        df["BB_mid"] = calculate_bb_mid(df["Close"], 20)
        df["BB_width"] = calculate_bb_width(df["Close"], 20)
        df["BB_width_pct"] = calculate_percentile_rank(df["BB_width"], self.percentile_lookback)
        df["ADX_14"] = calculate_adx(df, 14)
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        """
        Backtest logic (T00):
            if (len(self.rsi_pct) >= 60 and
                self.rsi_pct[-1] < 0.32 and
                self.bb_width_pct[-1] < 0.40 and
                self.adx[-1] < 25):
        """
        if len(df) < self.percentile_lookback + 20:
            return None

        last = df.iloc[-1]
        rsi_pct = last["RSI_pct"]
        bb_width_pct = last["BB_width_pct"]
        adx = last["ADX_14"]
        atr = last["ATR_14"]

        if pd.isna(rsi_pct) or pd.isna(bb_width_pct) or pd.isna(adx) or pd.isna(atr):
            return None

        cond1 = rsi_pct < self.percentile_entry
        cond2 = bb_width_pct < self.bb_width_percentile_entry
        cond3 = adx < self.adx_threshold

        if cond1 and cond2 and cond3:
            entry_price = last["Close"]
            stop_dist = self.stop_atr_mult * atr
            stop_price = entry_price - stop_dist
            stop_dist_pct = stop_dist / entry_price
            # Store BB_mid at entry as the take-profit target (matches backtest)
            tp_price = last["BB_mid"]
            return Signal(
                strategy_name=self.name,
                regime=self.regime,
                direction=self.direction,
                asset="",
                entry_price=entry_price,
                stop_price=stop_price,
                stop_distance_pct=stop_dist_pct,
                metadata={"tp_price": tp_price},
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        """
        Backtest logic (T00):
            if (self.tp_price is not None and self.data.Close[-1] >= self.tp_price) or
               self.rsi_pct[-1] > 0.53:
                self.position.close()
            elif self.bars_in_trade >= 28:
                self.position.close()
        Also: stop loss checked via Close < stop.
        """
        last = df.iloc[-1]
        close = last["Close"]

        # Stop loss (LONG: close below stop)
        if close <= position.current_stop:
            return ExitSignal(self.name, position.asset, "STOP_LOSS")

        # Target: BB mid (set at entry)
        tp_price = position.metadata.get("tp_price")
        if tp_price is not None and close >= tp_price:
            return ExitSignal(self.name, position.asset, "TARGET_HIT")

        # RSI recovery
        rsi_pct = last.get("RSI_pct")
        if rsi_pct is not None and not pd.isna(rsi_pct):
            if rsi_pct > self.exit_rsi_percentile:
                return ExitSignal(self.name, position.asset, "RSI_RECOVERED")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """PercentileRSIReversion does not use trailing stops."""
        return None
