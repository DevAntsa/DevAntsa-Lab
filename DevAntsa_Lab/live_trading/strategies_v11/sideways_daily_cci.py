"""
Sideways Strategy: DailyCCI (v11)
=================================
Translated from: CB28_SWEEP_4_DailyCCI (sweep-optimized)
SOL-Daily, LONG. S=1.38, +41.3%, DD=-3.7%, 37 trades, WR=89.2%.

Sweep-optimized params: CCI(8), ADX<25, OS_Q=-35.
Entry: CCI(8) oversold recovery on daily bars.
Exit: Time-decay trail, CCI/RSI exits, ATR targets, loser cuts, partials.

NOTE: Uses daily timeframe ("D") -- BinanceExecutor supports this.
"""

from __future__ import annotations
from typing import Optional, List
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import (
    calculate_sma, calculate_atr, calculate_atr_percentile,
    calculate_rsi_rolling, calculate_adx_rolling, calculate_cci,
)


class DailyCCI(StrategyBase):

    name = "DailyCCI"
    regime = "sideways"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "D"       # Daily candles
    min_bars = 250

    has_trailing_stop = True
    has_target_exit = True

    # Sweep-optimized params (B28)
    CCI_RISK = 0.02
    CCI_PERIOD = 8        # SWEEP: 10->8
    SMA_PERIOD = 50
    STOP_MULT = 1.5
    ADX_CEIL = 25          # SWEEP: 28->25
    CCI_LOOKBACK = 5
    ATR_PCTILE_THRESH = 40

    CCI_OVERSOLD_QUIET = -35     # SWEEP: -45->-35
    CCI_RECOVERY_QUIET = -10
    CCI_OVERSOLD_VOL = -55       # Auto: OS_QUIET - 20
    CCI_RECOVERY_VOL = -15
    CCI_VELOCITY = 40
    CCI_VEL_BARS = 2

    QUIET_TRAIL_START = 2.0
    QUIET_TRAIL_END = 0.5
    QUIET_MAX_HOLD = 8
    VOL_TRAIL_START = 2.5
    VOL_TRAIL_END = 0.7
    VOL_MAX_HOLD = 10

    QUIET_CCI_EXIT = 220
    QUIET_RSI_EXIT = 75
    VOL_CCI_EXIT = 290
    VOL_RSI_EXIT = 80

    BREAKEVEN_R = 0.8
    QUIET_ATR_TARGET = 1.5
    VOL_ATR_TARGET = 2.5

    WINNER_EXTEND_QUIET = 12
    WINNER_EXTEND_VOL = 14
    WINNER_R_THRESH = 0.3
    PARTIAL_EXTEND_BARS = 3

    DEEP_LOSER_BAR = 4
    DEEP_LOSER_R = -0.9
    MOD_LOSER_BAR = 6
    MOD_LOSER_R = 0.0

    STAGE1_R = 1.5
    STAGE1_PCT = 0.35
    STAGE2_R = 2.5
    STAGE2_PCT = 0.40
    STAGE3_R = 3.5
    STAGE3_PCT = 0.50

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_50"] = calculate_sma(df["Close"], self.SMA_PERIOD)
        df["ADX"] = calculate_adx_rolling(df, 14)
        df["ATR"] = calculate_atr(df, 14)
        df["RSI"] = calculate_rsi_rolling(df["Close"], 14)
        df["CCI"] = calculate_cci(df, self.CCI_PERIOD)
        df["CCI_min5"] = df["CCI"].rolling(self.CCI_LOOKBACK).min()
        df["CCI_prev2"] = df["CCI"].shift(self.CCI_VEL_BARS)
        df["ATR_pctile"] = calculate_atr_percentile(df, 14, 100)
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 120:
            return None
        last = df.iloc[-1]
        atr = last["ATR"]
        if pd.isna(atr) or atr <= 0:
            return None
        for col in ["SMA_50", "ADX", "CCI", "CCI_min5", "CCI_prev2", "RSI", "ATR_pctile"]:
            if pd.isna(last.get(col, np.nan)):
                return None

        price = last["Close"]
        if price <= last["SMA_50"]:
            return None
        if last["ADX"] >= self.ADX_CEIL:
            return None

        atr_pct = last["ATR_pctile"]
        regime = "QUIET" if atr_pct < self.ATR_PCTILE_THRESH else "VOL"

        if regime == "QUIET":
            cci_os, cci_rec = self.CCI_OVERSOLD_QUIET, self.CCI_RECOVERY_QUIET
        else:
            cci_os, cci_rec = self.CCI_OVERSOLD_VOL, self.CCI_RECOVERY_VOL

        if not (last["CCI_min5"] < cci_os and last["CCI"] > cci_rec and
                (last["CCI"] - last["CCI_prev2"]) >= self.CCI_VELOCITY):
            return None

        stop_dist = self.STOP_MULT * atr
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
                "risk_pct": self.CCI_RISK,
                "initial_stop_dist": stop_dist,
                "entry_atr": atr,
                "entry_regime": regime,
                "partial_stage": 0,
            },
        )

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        price = last["Close"]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        entry_atr = position.metadata.get("entry_atr", atr)
        if entry_atr <= 0:
            entry_atr = atr
        r_mult = (price - position.entry_price) / entry_atr
        stage = position.metadata.get("partial_stage", 0)
        regime = position.metadata.get("entry_regime", "QUIET")

        if regime == "QUIET":
            cci_exit, rsi_exit = self.QUIET_CCI_EXIT, self.QUIET_RSI_EXIT
            atr_target = self.QUIET_ATR_TARGET
            base_max_hold, winner_extend = self.QUIET_MAX_HOLD, self.WINNER_EXTEND_QUIET
        else:
            cci_exit, rsi_exit = self.VOL_CCI_EXIT, self.VOL_RSI_EXIT
            atr_target = self.VOL_ATR_TARGET
            base_max_hold, winner_extend = self.VOL_MAX_HOLD, self.WINNER_EXTEND_VOL

        effective_max_hold = winner_extend if r_mult > self.WINNER_R_THRESH else base_max_hold
        if stage > 0:
            effective_max_hold += self.PARTIAL_EXTEND_BARS

        if price <= position.current_stop:
            return ExitSignal(self.name, position.asset, "STOP")

        profit_in_atr = (price - position.entry_price) / atr if atr > 0 else 0
        if profit_in_atr >= atr_target:
            return ExitSignal(self.name, position.asset, "ATR_TARGET")

        cci_val = last.get("CCI", np.nan)
        rsi_val = last.get("RSI", np.nan)
        if not pd.isna(cci_val) and cci_val > cci_exit:
            return ExitSignal(self.name, position.asset, "CCI_EXIT")
        if not pd.isna(rsi_val) and rsi_val > rsi_exit:
            return ExitSignal(self.name, position.asset, "RSI_EXIT")

        sma = last.get("SMA_50", np.nan)
        if not pd.isna(sma) and price < sma:
            return ExitSignal(self.name, position.asset, "SMA_BREAK")

        if position.bars_held >= self.DEEP_LOSER_BAR and r_mult <= self.DEEP_LOSER_R:
            return ExitSignal(self.name, position.asset, "DEEP_LOSER")
        if position.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
            return ExitSignal(self.name, position.asset, "MOD_LOSER")
        if position.bars_held >= effective_max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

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

        price = last["Close"]
        entry_atr = position.metadata.get("entry_atr", atr)
        if entry_atr <= 0:
            entry_atr = atr
        r_mult = (price - position.entry_price) / entry_atr
        stage = position.metadata.get("partial_stage", 0)

        regime = position.metadata.get("entry_regime", "QUIET")
        if regime == "QUIET":
            trail_start, trail_end = self.QUIET_TRAIL_START, self.QUIET_TRAIL_END
            base_max_hold = self.QUIET_MAX_HOLD
        else:
            trail_start, trail_end = self.VOL_TRAIL_START, self.VOL_TRAIL_END
            base_max_hold = self.VOL_MAX_HOLD

        decay_frac = min(position.bars_held / max(base_max_hold, 1), 1.0)
        trail_mult = trail_start - (trail_start - trail_end) * decay_frac
        new_trail = price - trail_mult * atr

        if stage > 0 or r_mult >= self.BREAKEVEN_R:
            new_trail = max(new_trail, position.entry_price)

        if new_trail > position.current_stop:
            return new_trail
        return None
