"""
Bear Regime Strategy: SurgeBreakdown
====================================
Translated from: DevAntsa_Best_Bear/T02_SurgeBreakdown_TIER1_DEPLOY_11.5pct.py

Entry: Close breaks 14-bar low + volume surge > 1.65x average
Exit: TP1 (4.0x stop_dist, close 50%) -> TP2 (7.0x, close rest) -> max_hold 85 bars
Direction: SHORT
Asset: SOL-1h
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr,
)
from DevAntsa_Lab.live_trading.config import SURGE_BREAKDOWN


class SurgeBreakdown(StrategyBase):
    """
    Bear breakdown strategy.
    Direction: SHORT only.
    Exit: Two take-profit levels (TP1 at 50%, TP2 at 50%) + max hold.
    """

    name = "SurgeBreakdown"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "60"  # 1h

    low_period: int = SURGE_BREAKDOWN["low_period"]            # 14
    vol_surge_mult: float = SURGE_BREAKDOWN["vol_surge_mult"]  # 1.65
    vol_avg_period: int = SURGE_BREAKDOWN["vol_avg_period"]    # 20
    stop_atr_mult: float = SURGE_BREAKDOWN["stop_atr_mult"]    # 2.7
    tp1_mult: float = SURGE_BREAKDOWN["tp1_mult"]              # 4.0
    tp2_mult: float = SURGE_BREAKDOWN["tp2_mult"]              # 7.0
    max_hold: int = SURGE_BREAKDOWN["max_hold"]                # 85
    has_trailing_stop = False
    has_target_exit = True

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        # rolling_low_14 shifted by 1 (prior bar's 14-bar low)
        df["rolling_low_14"] = df["Low"].rolling(self.low_period).min().shift(1)
        df["vol_avg_20"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        """
        Backtest logic (T02):
            if (self.data.Close[-1] < self.prior_low14[-1] and
                self.data.Volume[-1] > 1.65 * self.vol_avg[-1]):
        """
        if len(df) < max(self.low_period + 2, self.vol_avg_period + 1):
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or pd.isna(last["rolling_low_14"]) or pd.isna(last["vol_avg_20"]):
            return None

        breakdown = last["Close"] < last["rolling_low_14"]
        vol_surge = last["Volume"] > (self.vol_surge_mult * last["vol_avg_20"])

        if breakdown and vol_surge:
            entry_price = last["Close"]
            stop_dist = self.stop_atr_mult * atr
            stop_price = entry_price + stop_dist  # SHORT -> stop above
            stop_dist_pct = stop_dist / entry_price
            tp1 = entry_price - (self.tp1_mult * atr)
            tp2 = entry_price - (self.tp2_mult * atr)
            return Signal(
                strategy_name=self.name,
                regime=self.regime,
                direction=self.direction,
                asset="",
                entry_price=entry_price,
                stop_price=stop_price,
                stop_distance_pct=stop_dist_pct,
                metadata={"tp1_price": tp1, "tp2_price": tp2},
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        """
        Backtest logic (T02):
            if not self.tier1_hit and self.data.Close[-1] <= self.tp1_price:
                self.position.close(0.5)
                self.tier1_hit = True
            elif self.data.Close[-1] <= self.tp2_price:
                self.position.close()
            elif self.bars_in_trade >= 85:
                self.position.close()
        Also: stop loss checked via Close > stop (exchange handles intra-bar).
        """
        last = df.iloc[-1]
        close = last["Close"]

        # Stop loss (SHORT: close above stop)
        if close >= position.current_stop:
            return ExitSignal(self.name, position.asset, "STOP_LOSS")

        # TP1: partial close 50%
        if not position.tp1_hit and position.tp1_price is not None:
            if close <= position.tp1_price:
                return ExitSignal(
                    self.name, position.asset, "TP1_HIT",
                    metadata={"partial": True, "close_pct": 0.5},
                )

        # TP2: full close
        if position.tp2_price is not None and close <= position.tp2_price:
            return ExitSignal(self.name, position.asset, "TP2_HIT")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """SurgeBreakdown does not use trailing stops."""
        return None
