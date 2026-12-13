"""
Sideways Strategy: CrossAssetBTCSignal (v11)
=============================================
Translated from: CB29_S2_CrossAssetBTCSignal
SOL-4h, LONG. S=1.97, +138.2%, DD=-3.88%, 159 trades, WR=81.1%.

4 signals (first match wins, tiered risk):
    CCI recovery (2%), Williams %R recovery (1%), ROC percentile recovery (0.5%),
    BTC Cross-Asset CCI Recovery (0.5%)
Gate: Close > SMA(200), ADX < 28 (CCI/WR/ROC only), CCI(60) > -20
Exit: Time-decay trail, hybrid CCI/RSI, ATR targets, partials, loser cuts

BTC Cross-Asset signal: When BTC CCI(20) dips below -100 in last 5 bars and
velocity (current - 2 bars ago) exceeds 120, SOL tends to follow. This signal
bypasses the ADX gate but still requires SOL > SMA200 and slow_CCI > -20.
"""

from __future__ import annotations
from typing import Optional, List
import logging
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import (
    calculate_sma, calculate_atr, calculate_atr_percentile,
    calculate_rsi_rolling, calculate_adx_rolling,
    calculate_cci, calculate_williams_r, calculate_roc_percentile,
)

logger = logging.getLogger(__name__)


class CrossAssetBTCSignal(StrategyBase):

    name = "CrossAssetBTCSignal"
    regime = "sideways"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]
    timeframe = "240"
    min_bars = 350

    has_trailing_stop = True
    has_target_exit = True

    # Risk per signal
    CCI_RISK = 0.02
    WR_RISK = 0.01
    ROC_RISK = 0.005
    BTC_CROSS_RISK = 0.005

    STOP_MULT = 1.5
    ADX_CEIL = 28
    CCI_LOOKBACK = 5
    ATR_PCTILE_THRESH = 40

    # CCI entry
    CCI_OVERSOLD_QUIET = -60
    CCI_RECOVERY_QUIET = -10
    CCI_OVERSOLD_VOL = -80
    CCI_RECOVERY_VOL = -15
    CCI_VELOCITY = 70
    CCI_VEL_BARS = 2

    # Williams %R entry
    WR_OVERSOLD_QUIET = -70
    WR_RECOVERY_QUIET = -30
    WR_OVERSOLD_VOL = -75
    WR_RECOVERY_VOL = -35

    # ROC percentile entry
    ROC_OVERSOLD_QUIET = 15
    ROC_RECOVERY_QUIET = 60
    ROC_OVERSOLD_VOL = 12
    ROC_RECOVERY_VOL = 55

    # Slow CCI filter
    SLOW_CCI_PERIOD = 60
    SLOW_CCI_FLOOR = -20

    # BTC Cross-Asset CCI Recovery
    BTC_CCI_OVERSOLD = -100
    BTC_CCI_VELOCITY = 120
    BTC_CCI_VEL_BARS = 2
    BTC_CCI_LOOKBACK = 5

    # Time-decay trail
    QUIET_TRAIL_START = 2.0
    QUIET_TRAIL_END = 0.5
    QUIET_MAX_HOLD = 12
    VOL_TRAIL_START = 2.5
    VOL_TRAIL_END = 0.7
    VOL_MAX_HOLD = 13

    # Hybrid exits
    QUIET_CCI_EXIT = 190
    QUIET_RSI_EXIT = 68
    VOL_CCI_EXIT = 260
    VOL_RSI_EXIT = 75

    BREAKEVEN_R = 0.8

    # ATR targets
    QUIET_ATR_TARGET = 1.5
    VOL_ATR_TARGET = 2.5

    # Dynamic max hold
    WINNER_EXTEND_QUIET = 18
    WINNER_EXTEND_VOL = 20
    WINNER_R_THRESH = 0.3
    PARTIAL_EXTEND_BARS = 4

    # Loser cuts
    DEEP_LOSER_BAR = 7
    DEEP_LOSER_R = -0.9
    MOD_LOSER_BAR = 10
    MOD_LOSER_R = 0.0

    # Three-stage partials
    STAGE1_R = 1.5
    STAGE1_PCT = 0.35
    STAGE2_R = 2.5
    STAGE2_PCT = 0.40
    STAGE3_R = 3.5
    STAGE3_PCT = 0.50

    def __init__(self):
        super().__init__()
        self._data_fetcher = None

    def set_data_fetcher(self, data_fetcher) -> None:
        """
        Provide access to the data fetcher so this strategy can fetch BTC OHLCV
        for the cross-asset signal.
        Called from SignalEngine.__init__ after creating the strategy instance.
        """
        self._data_fetcher = data_fetcher

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = calculate_sma(df["Close"], 200)
        df["ADX"] = calculate_adx_rolling(df, 14)
        df["ATR"] = calculate_atr(df, 14)
        df["RSI"] = calculate_rsi_rolling(df["Close"], 14)
        df["CCI"] = calculate_cci(df, 20)
        df["CCI_min5"] = df["CCI"].rolling(self.CCI_LOOKBACK).min()
        df["CCI_prev2"] = df["CCI"].shift(self.CCI_VEL_BARS)
        df["ATR_pctile"] = calculate_atr_percentile(df, 14, 100)
        df["slow_CCI"] = calculate_cci(df, self.SLOW_CCI_PERIOD)

        # Williams %R
        df["WR"] = calculate_williams_r(df, 14)
        df["WR_min5"] = df["WR"].rolling(self.CCI_LOOKBACK).min()

        # ROC percentile
        df["ROC_pctile"] = calculate_roc_percentile(df["Close"], 10, 100)
        df["ROC_pctile_min5"] = df["ROC_pctile"].rolling(self.CCI_LOOKBACK).min()
        return df

    def _check_btc_cross_signal(self) -> bool:
        """
        Fetch BTC 4h OHLCV, compute CCI(20), and check if BTC CCI dipped
        below -100 in last 5 bars with velocity > 120.
        Returns True if BTC cross-asset signal fires.
        """
        if self._data_fetcher is None:
            return False

        try:
            btc_df = self._data_fetcher.get_ohlcv("BTCUSDT", "240", limit=100)
        except Exception as exc:
            logger.warning("BTC data fetch failed for cross-asset signal (%s) -- skipping", exc)
            return False

        if btc_df is None or len(btc_df) < 30:
            return False

        btc_cci = calculate_cci(btc_df, 20)
        if len(btc_cci) < self.BTC_CCI_LOOKBACK + self.BTC_CCI_VEL_BARS:
            return False

        current_cci = btc_cci.iloc[-1]
        if pd.isna(current_cci):
            return False

        # Check if BTC CCI dipped below -100 in last 5 bars
        btc_cci_window = btc_cci.iloc[-self.BTC_CCI_LOOKBACK:]
        min_cci = btc_cci_window.min()
        if pd.isna(min_cci) or min_cci >= self.BTC_CCI_OVERSOLD:
            return False

        # Check BTC CCI velocity (current - 2 bars ago)
        prev_cci = btc_cci.iloc[-1 - self.BTC_CCI_VEL_BARS]
        if pd.isna(prev_cci):
            return False
        velocity = current_cci - prev_cci
        if velocity <= self.BTC_CCI_VELOCITY:
            return False

        return True

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 250:
            return None
        last = df.iloc[-1]
        atr = last["ATR"]
        if pd.isna(atr) or atr <= 0:
            return None

        required = ["SMA_200", "ADX", "CCI", "CCI_min5", "CCI_prev2", "RSI",
                     "ATR_pctile", "slow_CCI", "WR", "WR_min5",
                     "ROC_pctile", "ROC_pctile_min5"]
        for col in required:
            if pd.isna(last.get(col, np.nan)):
                return None

        price = last["Close"]

        # Common gates (SMA200 + slow CCI -- required for ALL signals)
        if price <= last["SMA_200"]:
            return None
        if last["slow_CCI"] < self.SLOW_CCI_FLOOR:
            return None

        atr_pct = last["ATR_pctile"]
        regime = "QUIET" if atr_pct < self.ATR_PCTILE_THRESH else "VOL"

        signal_name = None
        risk_pct = None

        # ADX gate applies to CCI/WR/ROC signals only (not BTC_CROSS)
        adx_ok = last["ADX"] < self.ADX_CEIL

        # CCI signal (highest priority)
        if adx_ok:
            if regime == "QUIET":
                cci_os, cci_rec = self.CCI_OVERSOLD_QUIET, self.CCI_RECOVERY_QUIET
            else:
                cci_os, cci_rec = self.CCI_OVERSOLD_VOL, self.CCI_RECOVERY_VOL
            if (last["CCI_min5"] < cci_os and last["CCI"] > cci_rec and
                    (last["CCI"] - last["CCI_prev2"]) >= self.CCI_VELOCITY):
                signal_name = "CCI"
                risk_pct = self.CCI_RISK

        # Williams %R signal
        if signal_name is None and adx_ok:
            if regime == "QUIET":
                wr_os, wr_rec = self.WR_OVERSOLD_QUIET, self.WR_RECOVERY_QUIET
            else:
                wr_os, wr_rec = self.WR_OVERSOLD_VOL, self.WR_RECOVERY_VOL
            if last["WR_min5"] < wr_os and last["WR"] > wr_rec:
                signal_name = "WR"
                risk_pct = self.WR_RISK

        # ROC percentile signal
        if signal_name is None and adx_ok:
            if regime == "QUIET":
                roc_os, roc_rec = self.ROC_OVERSOLD_QUIET, self.ROC_RECOVERY_QUIET
            else:
                roc_os, roc_rec = self.ROC_OVERSOLD_VOL, self.ROC_RECOVERY_VOL
            if last["ROC_pctile_min5"] < roc_os and last["ROC_pctile"] > roc_rec:
                signal_name = "ROC"
                risk_pct = self.ROC_RISK

        # BTC Cross-Asset CCI Recovery signal (bypasses ADX gate)
        if signal_name is None:
            if self._check_btc_cross_signal():
                signal_name = "BTC_CROSS"
                risk_pct = self.BTC_CROSS_RISK

        if signal_name is None:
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
                "risk_pct": risk_pct,
                "initial_stop_dist": stop_dist,
                "entry_atr": atr,
                "entry_regime": regime,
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

        entry_atr = position.metadata.get("entry_atr", atr)
        if entry_atr <= 0:
            entry_atr = atr
        r_mult = (price - position.entry_price) / entry_atr

        regime = position.metadata.get("entry_regime", "QUIET")
        stage = position.metadata.get("partial_stage", 0)

        if regime == "QUIET":
            cci_exit = self.QUIET_CCI_EXIT
            rsi_exit = self.QUIET_RSI_EXIT
            atr_target = self.QUIET_ATR_TARGET
            base_max_hold = self.QUIET_MAX_HOLD
            winner_extend = self.WINNER_EXTEND_QUIET
        else:
            cci_exit = self.VOL_CCI_EXIT
            rsi_exit = self.VOL_RSI_EXIT
            atr_target = self.VOL_ATR_TARGET
            base_max_hold = self.VOL_MAX_HOLD
            winner_extend = self.WINNER_EXTEND_VOL

        effective_max_hold = winner_extend if r_mult > self.WINNER_R_THRESH else base_max_hold
        if stage > 0:
            effective_max_hold += self.PARTIAL_EXTEND_BARS

        # Stop hit
        if price <= position.current_stop:
            return ExitSignal(self.name, position.asset, "STOP")

        # ATR profit target
        profit_in_atr = (price - position.entry_price) / atr if atr > 0 else 0
        if profit_in_atr >= atr_target:
            return ExitSignal(self.name, position.asset, "ATR_TARGET")

        # CCI/RSI exits
        cci_val = last.get("CCI", np.nan)
        rsi_val = last.get("RSI", np.nan)
        if not pd.isna(cci_val) and cci_val > cci_exit:
            return ExitSignal(self.name, position.asset, "CCI_EXIT")
        if not pd.isna(rsi_val) and rsi_val > rsi_exit:
            return ExitSignal(self.name, position.asset, "RSI_EXIT")

        # SMA200 break
        sma = last.get("SMA_200", np.nan)
        if not pd.isna(sma) and price < sma:
            return ExitSignal(self.name, position.asset, "SMA200_BREAK")

        # Loser cuts
        if position.bars_held >= self.DEEP_LOSER_BAR and r_mult <= self.DEEP_LOSER_R:
            return ExitSignal(self.name, position.asset, "DEEP_LOSER")
        if position.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
            return ExitSignal(self.name, position.asset, "MOD_LOSER")

        # Max hold
        if position.bars_held >= effective_max_hold:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        # Partials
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
            trail_start = self.QUIET_TRAIL_START
            trail_end = self.QUIET_TRAIL_END
            base_max_hold = self.QUIET_MAX_HOLD
        else:
            trail_start = self.VOL_TRAIL_START
            trail_end = self.VOL_TRAIL_END
            base_max_hold = self.VOL_MAX_HOLD

        # Time-decay trail
        decay_frac = min(position.bars_held / max(base_max_hold, 1), 1.0)
        trail_mult = trail_start - (trail_start - trail_end) * decay_frac
        new_trail = price - trail_mult * atr

        # Break-even
        if stage > 0 or r_mult >= self.BREAKEVEN_R:
            new_trail = max(new_trail, position.entry_price)

        if new_trail > position.current_stop:
            return new_trail
        return None
