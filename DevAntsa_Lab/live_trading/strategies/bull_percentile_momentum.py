"""
Bull Regime Strategy: PercentileMomentum
========================================
Translated from: STRONG_T10_PercentileMomentum

5yr validated: +38.32%, Sharpe 1.27, DD -3.76%, SOL-1h
Bear stress test: -1.05% (survived 94% crash with minimal damage)

Entry (4 conditions):
    1. ROC(12) percentile rank over 100 bars > 0.82   (extreme momentum)
    2. Close > SMA(100) + 5%                           (strong trend filter)
    3. EMA(20) > EMA(50)                               (trend confirmation)
    4. Volume > 1.5x 20-bar avg                        (volume confirmation)

Exit:
    - Stop loss: 4.0 x ATR(14)
    - Take profit: 6.0 x stop distance (1:6 R:R)
    - Max hold: 55 bars
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import (
    StrategyBase, Signal, ExitSignal,
    calculate_atr, calculate_ema, calculate_momentum, calculate_percentile_rank,
)
from DevAntsa_Lab.live_trading.config import PERCENTILE_MOMENTUM


class PercentileMomentum(StrategyBase):

    name = "PercentileMomentum"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "60"  # 1h

    roc_period: int = PERCENTILE_MOMENTUM["roc_period"]             # 12
    rank_window: int = PERCENTILE_MOMENTUM["rank_window"]           # 100
    momentum_threshold: float = PERCENTILE_MOMENTUM["momentum_threshold"]  # 0.82
    sma_period: int = PERCENTILE_MOMENTUM["sma_period"]             # 100
    trend_threshold: float = PERCENTILE_MOMENTUM["trend_threshold"] # 0.05
    ema_short: int = PERCENTILE_MOMENTUM["ema_short"]               # 20
    ema_long: int = PERCENTILE_MOMENTUM["ema_long"]                 # 50
    vol_avg_period: int = PERCENTILE_MOMENTUM["vol_avg_period"]     # 20
    vol_mult: float = PERCENTILE_MOMENTUM["vol_mult"]               # 1.5
    stop_atr_mult: float = PERCENTILE_MOMENTUM["stop_atr_mult"]    # 4.0
    tp_rr_mult: float = PERCENTILE_MOMENTUM["tp_rr_mult"]          # 6.0
    max_hold: int = PERCENTILE_MOMENTUM["max_hold"]                 # 55

    has_trailing_stop = False
    has_target_exit = True

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        roc = calculate_momentum(df["Close"], self.roc_period)
        df["roc_pct_rank"] = calculate_percentile_rank(roc, self.rank_window)
        df["sma_100"] = df["Close"].rolling(self.sma_period).mean()
        df["ema_20"] = calculate_ema(df["Close"], self.ema_short)
        df["ema_50"] = calculate_ema(df["Close"], self.ema_long)
        df["vol_avg_20"] = df["Volume"].rolling(self.vol_avg_period).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        min_bars = max(self.sma_period, self.rank_window + self.roc_period) + 2
        if len(df) < min_bars:
            return None

        last = df.iloc[-1]
        atr = last["ATR_14"]

        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["roc_pct_rank", "sma_100", "ema_20", "ema_50", "vol_avg_20"]:
            if pd.isna(last[col]):
                return None

        # 4 entry conditions
        cond1 = last["roc_pct_rank"] > self.momentum_threshold
        cond2 = (last["Close"] - last["sma_100"]) / last["sma_100"] > self.trend_threshold
        cond3 = last["ema_20"] > last["ema_50"]
        cond4 = last["Volume"] > self.vol_mult * last["vol_avg_20"]

        if cond1 and cond2 and cond3 and cond4:
            entry_price = last["Close"]
            stop_dist = self.stop_atr_mult * atr
            stop_price = entry_price - stop_dist
            stop_dist_pct = stop_dist / entry_price
            tp_dist = self.tp_rr_mult * stop_dist
            tp_price = entry_price + tp_dist
            return Signal(
                strategy_name=self.name,
                regime=self.regime,
                direction=self.direction,
                asset="",
                entry_price=entry_price,
                stop_price=stop_price,
                stop_distance_pct=stop_dist_pct,
                metadata={"tp1_price": tp_price},
            )
        return None

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        close = last["Close"]

        # Stop loss
        if close <= position.current_stop:
            return ExitSignal(self.name, position.asset, "STOP_LOSS")

        # Take profit
        if position.tp1_price is not None and close >= position.tp1_price:
            return ExitSignal(self.name, position.asset, "TARGET_HIT")

        # Max hold
        if position.bars_held >= self.max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        return None
