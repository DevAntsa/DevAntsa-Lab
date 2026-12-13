"""
Bull Strategy: FundingSlopeETH (v12 candidate, alt-data)
========================================================
Translated from: BB_ALT7_FundingSlopeETH_FINAL_86.9pct.py
ETH-4h, LONG. S=1.347, +86.9%, DD=-7.44%, WF 116%.

ALT-DATA STRATEGY — entry signal is Bybit funding rate 3-bar slope > 0,
with risk scaling by candle color, OI, and volume spike.

Entry: Funding slope > 0 (derivatives sentiment improving)
       + RSI(14) > 50 (momentum confirmation)
       + Price > EMA(100) (established uptrend)
       + Price > SMA(200) (bull regime)
       + SOL > SMA(50) (cross-asset: crypto risk-on environment)

Exit:  Adaptive trailing stop (1.5/2.0/2.5x ATR by R-multiple)
       + Three-stage partial cascade (20%@1.5R, 25%@2.5R, 35%@3.5R)
       + Break-even at 1.5R (delayed — Ehlers IT lesson)
       + Max hold 20 bars

Risk:  1.0% base per trade, scaled by 3 conviction signals:
       - Bullish candle: 1.3x / bearish: 0.7x
       - OI rising >2% in 24h: 1.3x / not: 0.8x
       - Volume spike >1.5x avg: 1.2x / normal: 0.9x
       High conviction: ~2.0% (1.3*1.3*1.2), Low conviction: ~0.5% (0.7*0.8*0.9)
"""

from __future__ import annotations
from typing import Optional, List
import logging
import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
from DevAntsa_Lab.live_trading.strategies_v11.indicators import (
    calculate_sma, calculate_atr, calculate_rsi_rolling,
)

logger = logging.getLogger(__name__)


class FundingSlopeETH(StrategyBase):

    name = "FundingSlopeETH"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "240"
    min_bars = 250

    has_trailing_stop = True
    has_target_exit = True  # partials

    # Indicators
    EMA_PERIOD = 100
    SMA_PERIOD = 200
    RSI_PERIOD = 14
    RSI_THRESHOLD = 50
    ATR_PERIOD = 14
    ATR_STOP_MULT = 2.5

    # Base risk (before scaling)
    BASE_RISK_PCT = 0.010  # 1.0%
    MAX_HOLD = 20

    # Break-even (delayed at 1.5R — Ehlers IT lesson)
    BE_R = 1.5

    # Adaptive trailing stop (by R-multiple)
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 1.5
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.0
    TRAIL_LOW_MULT = 2.5

    # Three-stage partial cascade
    STAGE1_R = 1.5
    STAGE1_PCT = 0.20
    STAGE2_R = 2.5
    STAGE2_PCT = 0.25
    STAGE3_R = 3.5
    STAGE3_PCT = 0.35

    # Risk scalers
    CANDLE_UP = 1.3
    CANDLE_DOWN = 0.7
    OI_UP = 1.3
    OI_DOWN = 0.8
    VOL_UP = 1.2
    VOL_DOWN = 0.9

    # SOL trending gate
    SOL_SMA_PERIOD = 50

    def __init__(self):
        super().__init__()
        self._data_fetcher = None
        self._funding_slope: Optional[float] = None

    def set_data_fetcher(self, data_fetcher) -> None:
        """Provide access to executor for funding rate + OI + SOL data."""
        self._data_fetcher = data_fetcher

    # ── Alt-Data Helpers ─────────────────────────────────────────────

    def _compute_funding_slope(self) -> Optional[float]:
        """Compute 3-bar slope of funding rate from recent settlements."""
        if self._data_fetcher is None:
            return None
        try:
            history = self._data_fetcher.get_funding_history("ETHUSDT", limit=5)
            if len(history) < 3:
                return None
            rates = [h["fundingRate"] for h in history[-3:]]
            # Linear regression slope over 3 points
            x = np.array([0, 1, 2], dtype=float)
            y = np.array(rates, dtype=float)
            slope = np.polyfit(x, y, 1)[0]
            return slope
        except Exception as e:
            logger.error("FundingSlopeETH: failed to compute funding slope: %s", e)
            return None

    def _get_oi_rising(self) -> Optional[bool]:
        """Check if ETH open interest rose >2% in last 24h (6 bars at 4h)."""
        if self._data_fetcher is None:
            return None
        try:
            history = self._data_fetcher.get_oi_history("ETHUSDT", limit=7)
            if len(history) < 7:
                return None
            current_oi = history[-1]["openInterest"]
            past_oi = history[-7]["openInterest"]
            if past_oi <= 0:
                return None
            pct_change = (current_oi - past_oi) / past_oi
            return pct_change > 0.02
        except Exception:
            return None

    def _get_sol_trending(self) -> Optional[bool]:
        """Check if SOL > SMA(50) — cross-asset risk-on gate."""
        if self._data_fetcher is None:
            return None
        try:
            sol_df = self._data_fetcher.get_ohlcv("SOLUSDT", "240", limit=self.SOL_SMA_PERIOD + 5)
            if sol_df is None or len(sol_df) < self.SOL_SMA_PERIOD:
                return None
            sol_close = sol_df["Close"].iloc[-1]
            sol_sma50 = sol_df["Close"].rolling(self.SOL_SMA_PERIOD).mean().iloc[-1]
            if pd.isna(sol_sma50):
                return None
            return sol_close > sol_sma50
        except Exception:
            return None

    # ── Standard Interface ───────────────────────────────────────────

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = calculate_sma(df["Close"], self.SMA_PERIOD)
        df["EMA_100"] = df["Close"].ewm(span=self.EMA_PERIOD, adjust=False).mean()
        df["ATR"] = calculate_atr(df, self.ATR_PERIOD)
        df["RSI"] = calculate_rsi_rolling(df["Close"], self.RSI_PERIOD)
        df["vol_sma20"] = df["Volume"].rolling(20).mean()
        return df

    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < self.SMA_PERIOD + 2:
            return None

        last = df.iloc[-1]
        price = last["Close"]
        atr = last["ATR"]
        rsi = last["RSI"]

        if pd.isna(atr) or atr <= 0 or pd.isna(rsi):
            return None
        for col in ["SMA_200", "EMA_100"]:
            if pd.isna(last.get(col, np.nan)):
                return None

        # Gate 1: Funding slope > 0
        slope = self._compute_funding_slope()
        if slope is None or slope <= 0:
            return None

        # Gate 2: RSI > 50
        if rsi <= self.RSI_THRESHOLD:
            return None

        # Gate 3: Price > EMA(100)
        if price <= last["EMA_100"]:
            return None

        # Gate 4: Price > SMA(200)
        if price <= last["SMA_200"]:
            return None

        # Gate 5: SOL > SMA(50) — cross-asset risk-on
        sol_trending = self._get_sol_trending()
        if sol_trending is None or not sol_trending:
            return None

        # Risk scaling by conviction signals
        risk = self.BASE_RISK_PCT

        # Candle structure
        bullish = last["Close"] > last["Open"]
        risk *= self.CANDLE_UP if bullish else self.CANDLE_DOWN

        # OI rising
        oi_rising = self._get_oi_rising()
        if oi_rising is not None:
            risk *= self.OI_UP if oi_rising else self.OI_DOWN
        else:
            risk *= self.OI_DOWN  # conservative when no data

        # Volume spike
        vol_sma = last.get("vol_sma20", np.nan)
        if not pd.isna(vol_sma) and vol_sma > 0:
            vol_spike = last["Volume"] > vol_sma * 1.5
            risk *= self.VOL_UP if vol_spike else self.VOL_DOWN
        else:
            risk *= self.VOL_DOWN

        stop_dist = self.ATR_STOP_MULT * atr
        if stop_dist <= 0:
            return None
        stop_price = price - stop_dist

        logger.info(
            "FundingSlopeETH ENTRY: slope=%.6f, RSI=%.1f, risk=%.3f%%, price=%.2f",
            slope, rsi, risk * 100, price,
        )

        return Signal(
            strategy_name=self.name,
            regime=self.regime,
            direction=self.direction,
            asset="",
            entry_price=price,
            stop_price=stop_price,
            stop_distance_pct=stop_dist / price,
            metadata={
                "risk_pct": risk,
                "initial_stop_dist": stop_dist,
                "highest_since_entry": last["High"],
                "funding_slope": slope,
                "partial_stage": 0,
            },
        )

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        price = last["Close"]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        initial_risk = position.metadata.get("initial_stop_dist", self.ATR_STOP_MULT * atr)
        if initial_risk <= 0:
            initial_risk = self.ATR_STOP_MULT * atr
        r_mult = (price - position.entry_price) / initial_risk

        # 1. Three-stage partial cascade
        stage = position.metadata.get("partial_stage", 0)
        if stage < 1 and r_mult >= self.STAGE1_R:
            position.metadata["partial_stage"] = 1
            return ExitSignal(self.name, position.asset, "PARTIAL_1",
                              metadata={"partial": True, "close_pct": self.STAGE1_PCT})
        if stage < 2 and r_mult >= self.STAGE2_R:
            position.metadata["partial_stage"] = 2
            return ExitSignal(self.name, position.asset, "PARTIAL_2",
                              metadata={"partial": True, "close_pct": self.STAGE2_PCT})
        if stage < 3 and r_mult >= self.STAGE3_R:
            position.metadata["partial_stage"] = 3
            return ExitSignal(self.name, position.asset, "PARTIAL_3",
                              metadata={"partial": True, "close_pct": self.STAGE3_PCT})

        # 2. Stop loss / trailing stop
        if last["Low"] <= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # 3. Max hold
        if position.bars_held >= self.MAX_HOLD:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        last = df.iloc[-1]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        highest = position.metadata.get("highest_since_entry", position.entry_price)
        if last["High"] > highest:
            highest = last["High"]
            position.metadata["highest_since_entry"] = highest

        initial_risk = position.metadata.get("initial_stop_dist", self.ATR_STOP_MULT * atr)
        if initial_risk <= 0:
            initial_risk = self.ATR_STOP_MULT * atr
        r_mult = (highest - position.entry_price) / initial_risk

        # Break-even at 1.5R (delayed)
        be_stop = position.entry_price if r_mult >= self.BE_R else 0.0

        # Adaptive trail by R-multiple
        if r_mult >= self.TRAIL_HIGH_R:
            trail_mult = self.TRAIL_HIGH_MULT
        elif r_mult >= self.TRAIL_MID_R:
            trail_mult = self.TRAIL_MID_MULT
        else:
            trail_mult = self.TRAIL_LOW_MULT

        new_stop = max(highest - trail_mult * atr, be_stop)
        if new_stop > position.current_stop:
            return new_stop
        return None
