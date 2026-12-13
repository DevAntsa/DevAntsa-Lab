"""
Bull Regime Strategy: VolSpikeBreakout
======================================
Translated from: DevAntsa_Best_Bull/T20_VolSpikeBreakout_SOL_237pct.py

Entry: Volume spike (>1.5x 20-bar avg) + Higher High
Exit: Trailing stop only (no max_hold)
Direction: LONG
Asset: SOL-4h (primary)

HIGH-RETURN STRATEGY with REDUCED SIZING:
- Backtest DD: -28.66% -> Target live DD: ~9.5% (1/3 sizing)
- Risk per trade: 0.22% (vs normal 0.65%)
- Leverage cap: 0.8x prop (vs normal 2.5x)

This is the aggressive bull strategy paired with the safe grinders
(CascadeHighMomentum, ElasticReclaim).
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr,
)
from DevAntsa_Lab.live_trading.config import VOL_SPIKE_BREAKOUT


class VolSpikeBreakout(StrategyBase):
    """
    Bull volume-confirmed breakout strategy.
    Direction: LONG only.
    Exit: Trailing stop based on ATR. No max_hold.

    Different from CascadeHighMomentum: requires VOLUME confirmation,
    not just momentum. Only enters when there's actual buying pressure.
    """

    name = "VolSpikeBreakout"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "240"  # 4h

    vol_avg_period: int = VOL_SPIKE_BREAKOUT["vol_avg_period"]        # 20
    vol_spike_mult: float = VOL_SPIKE_BREAKOUT["vol_spike_mult"]      # 1.5
    stop_atr_mult: float = VOL_SPIKE_BREAKOUT["stop_atr_mult"]        # 2.5
    trail_atr_mult: float = VOL_SPIKE_BREAKOUT["trail_atr_mult"]      # 2.0
    has_trailing_stop = True
    has_target_exit = False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        # Volume average for spike detection
        df["vol_avg_20"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        """
        Backtest logic (T20):
            cond1 = self.data.Volume[-1] > self.vol_avg[-1] * 1.5
            cond2 = self.data.High[-1] > self.data.High[-2]
            entry_signal = cond1 and cond2
        """
        if len(df) < self.vol_avg_period + 2:
            return None

        last = df.iloc[-1]
        prev = df.iloc[-2]
        atr = last["ATR_14"]

        if pd.isna(atr) or pd.isna(last["vol_avg_20"]):
            return None

        # Volume spike: current volume > 1.5x 20-bar average
        vol_spike = last["Volume"] > last["vol_avg_20"] * self.vol_spike_mult
        # Higher high: current high > previous high
        higher_high = last["High"] > prev["High"]

        if vol_spike and higher_high:
            entry_price = last["Close"]
            stop_distance = self.stop_atr_mult * atr
            if stop_distance <= 0:
                stop_distance = entry_price * 0.01
            stop_price = entry_price - stop_distance
            stop_dist_pct = stop_distance / entry_price
            return Signal(
                strategy_name=self.name,
                regime=self.regime,
                direction=self.direction,
                asset="",  # filled by signal engine
                entry_price=entry_price,
                stop_price=stop_price,
                stop_distance_pct=stop_dist_pct,
                metadata={"highest_since_entry": last["High"]},
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        """
        Backtest logic (T20):
            if self.data.Close[-1] < self.trailing_stop:
                self.position.close()
        No max_hold in backtest.
        """
        last = df.iloc[-1]
        if last["Close"] < position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")
        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        """
        Backtest logic (T20):
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]
                new_stop = self.highest_since_entry - (2.0 * self.atr[-1])
                self.trailing_stop = max(self.trailing_stop, new_stop)
        """
        last = df.iloc[-1]
        atr = last["ATR_14"]
        if pd.isna(atr) or atr <= 0:
            return None

        highest = position.metadata.get("highest_since_entry", position.entry_price)
        if last["High"] > highest:
            highest = last["High"]
            position.metadata["highest_since_entry"] = highest

        new_stop = highest - (self.trail_atr_mult * atr)
        if new_stop > position.current_stop:
            return new_stop
        return None
