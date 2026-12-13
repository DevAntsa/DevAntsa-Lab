"""
Bull Strategy: FundingMomentumLong (v12, alt-data)
===================================================
Translated from: BB_ALT1_S3_FundingMomentumLong
ETH-4h, LONG. S=1.32, +42.4%, DD=-3.01%, WF 86%.

ALTERNATIVE DATA STRATEGY — entry signal is Bybit funding rate sign change,
NOT an OHLCV indicator. First non-OHLCV strategy in the portfolio.

Entry: Funding rate crosses neg→pos (shorts capitulating)
       + RSI(14) > 50 (momentum confirmation)
       + Price > EMA(100) (established uptrend)
       + Price > SMA(200) (bull regime)

Exit:  Funding goes negative (sentiment reversal, THE key alt-data exit)
       OR adaptive trailing stop (1.5/2.0/2.5x ATR by R-multiple)
       OR max hold 20 bars

Risk:  1.5% per trade, 2.5x ATR(14) stop, 0.8R break-even

CRITICAL: No SMA50 gate (kills WF 86%→51%). No partials. No loser cuts.
          The funding<0 exit IS the risk management.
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


class FundingMomentumLong(StrategyBase):

    name = "FundingMomentumLong"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["ETHUSDT"]
    timeframe = "240"
    min_bars = 250

    has_trailing_stop = True
    has_target_exit = False

    # Indicators
    EMA_PERIOD = 100
    SMA_PERIOD = 200
    RSI_PERIOD = 14
    RSI_THRESHOLD = 50
    ATR_PERIOD = 14
    ATR_STOP_MULT = 2.5

    # Risk & position management
    RISK_PCT = 0.015
    MAX_HOLD = 20
    BE_R = 0.8

    # Adaptive trailing stop (by R-multiple)
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 1.5
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.0
    TRAIL_LOW_MULT = 2.5

    def __init__(self):
        super().__init__()
        self._data_fetcher = None
        self._funding_current: Optional[float] = None
        self._funding_previous: Optional[float] = None

    def set_data_fetcher(self, data_fetcher) -> None:
        """
        Provide access to the executor so this strategy can fetch
        funding rate data from Bybit V5 API.
        Called from SignalEngine.__init__.
        """
        self._data_fetcher = data_fetcher

    def _refresh_funding(self) -> bool:
        """
        Fetch the 2 most recent funding rate settlements for ETHUSDT.
        Updates self._funding_current and self._funding_previous.
        Returns True if data is available.
        """
        if self._data_fetcher is None:
            logger.warning("FundingMomentumLong: no data_fetcher, cannot fetch funding")
            return False

        try:
            history = self._data_fetcher.get_funding_history("ETHUSDT", limit=5)
            if len(history) < 2:
                logger.warning("FundingMomentumLong: insufficient funding history (%d)", len(history))
                return False

            self._funding_previous = history[-2]["fundingRate"]
            self._funding_current = history[-1]["fundingRate"]
            return True
        except Exception as e:
            logger.error("FundingMomentumLong: failed to fetch funding: %s", e)
            return False

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        self.compute_common_indicators(df)
        df["SMA_200"] = calculate_sma(df["Close"], self.SMA_PERIOD)
        df["EMA_100"] = df["Close"].ewm(span=self.EMA_PERIOD, adjust=False).mean()
        df["ATR"] = calculate_atr(df, self.ATR_PERIOD)
        df["RSI"] = calculate_rsi_rolling(df["Close"], self.RSI_PERIOD)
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

        # Gate 1: Fetch funding rate and check crossover (neg → pos)
        if not self._refresh_funding():
            return None
        if not (self._funding_previous < 0 and self._funding_current >= 0):
            return None

        # Gate 2: RSI > 50 (momentum confirmation)
        if rsi <= self.RSI_THRESHOLD:
            return None

        # Gate 3: Price > EMA(100) (established uptrend)
        if price <= last["EMA_100"]:
            return None

        # Gate 4: Price > SMA(200) (bull regime)
        if price <= last["SMA_200"]:
            return None

        stop_dist = self.ATR_STOP_MULT * atr
        if stop_dist <= 0:
            return None
        stop_price = price - stop_dist

        logger.info(
            "FundingMomentumLong ENTRY: funding %.5f→%.5f, RSI=%.1f, price=%.2f>EMA=%.2f",
            self._funding_previous, self._funding_current, rsi, price, last["EMA_100"],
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
                "risk_pct": self.RISK_PCT,
                "initial_stop_dist": stop_dist,
                "highest_since_entry": last["High"],
                "funding_at_entry": self._funding_current,
            },
        )

    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        price = last["Close"]
        atr = last.get("ATR", np.nan)
        if pd.isna(atr) or atr <= 0:
            return None

        # 1. Stop loss check
        if last["Low"] <= position.current_stop:
            return ExitSignal(self.name, position.asset, "TRAILING_STOP")

        # 2. Max hold
        if position.bars_held >= self.MAX_HOLD:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        # 3. Funding reversal exit (THE key alt-data exit)
        if self._refresh_funding() and self._funding_current is not None:
            if self._funding_current < 0:
                logger.info(
                    "FundingMomentumLong EXIT: funding=%.5f < 0 (sentiment reversal)",
                    self._funding_current,
                )
                return ExitSignal(self.name, position.asset, "FUNDING_REVERSAL")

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

        # Break-even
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
