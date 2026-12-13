"""
CB89 IV/RV scaler — Deribit DVOL vs BTC realized vol regime scaler.

Validated 2026-05-05, retro-validated through gauntlet 2026-05-06 (CB94).
Default OFF in config; flip on at Phase 1.5 alongside or independent of CB57.

Logic (T3 combined treatment, backtest):
    iv_rv >= CB89_IVRV_HIGH   → boost mean-rev strategies     × 1.20
    iv_rv <= CB89_IVRV_LOW    → suppress LONG entries         × 0.70
    otherwise                  → no change                     × 1.00

Mean-rev strategy set: CrossAssetBTCSignal, DailyCCI, EMABounce, BCDExitTune.
Bears stay neutral (CB73/74/82/85 correlated-stopout wall).
"""
from __future__ import annotations
import logging
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

# Strategies that take the mean-rev BOOST when IV/RV is high
MEAN_REV_STRATEGIES = frozenset({
    'CrossAssetBTCSignal',
    'DailyCCI',
    'EMABounce',
    'BCDExitTune',
})

# Default thresholds (validated values from CB89 batch + CB94 retro)
DEFAULT_IVRV_HIGH = 1.52       # p90 of historical IV/RV
DEFAULT_IVRV_LOW = 0.91        # p10 of historical IV/RV
DEFAULT_BOOST_MEAN_REV = 1.20  # Mean-rev boost when IV/RV high
DEFAULT_SUPPRESS_LONG = 0.70   # Long suppression when IV/RV low

# Realized-vol window matches backtest
RV_WINDOW_DAYS = 30
ANNUALIZATION_FACTOR = 365 ** 0.5


class CB89Scaler:
    """
    Computes IV/RV regime scaler for an entry signal.

    Stateless w.r.t. the engine — caller passes in the latest IV (from
    `DeribitDVOL.get_latest()`) and the recent BTC daily-close series.
    """

    def __init__(
        self,
        ivrv_high: float = DEFAULT_IVRV_HIGH,
        ivrv_low: float = DEFAULT_IVRV_LOW,
        boost_mean_rev: float = DEFAULT_BOOST_MEAN_REV,
        suppress_long: float = DEFAULT_SUPPRESS_LONG,
    ):
        self.ivrv_high = ivrv_high
        self.ivrv_low = ivrv_low
        self.boost_mean_rev = boost_mean_rev
        self.suppress_long = suppress_long

    @staticmethod
    def compute_realized_vol(btc_daily_closes: pd.Series, window: int = RV_WINDOW_DAYS) -> float:
        """Annualized realized vol from rolling-window BTC daily returns.

        Returns 0.0 if insufficient data.
        """
        if btc_daily_closes is None or len(btc_daily_closes) < window + 1:
            return 0.0
        log_returns = btc_daily_closes.pct_change().dropna().tail(window)
        if len(log_returns) < window:
            return 0.0
        return float(log_returns.std() * ANNUALIZATION_FACTOR * 100.0)

    def compute_iv_rv_ratio(self, dvol_iv_close: float, btc_daily_closes: pd.Series) -> Optional[float]:
        """Returns IV/RV ratio, or None if RV is unavailable."""
        if dvol_iv_close is None or dvol_iv_close <= 0:
            return None
        rv = self.compute_realized_vol(btc_daily_closes)
        if rv <= 0:
            return None
        return dvol_iv_close / rv

    def get_scaler(
        self,
        strategy_name: str,
        is_long: bool,
        dvol_iv_close: float,
        btc_daily_closes: pd.Series,
    ) -> float:
        """
        Returns the multiplier (1.0 = no change) to apply to base_risk.

        Args:
            strategy_name: Live strategy name (matches MEAN_REV_STRATEGIES).
            is_long: True for LONG, False for SHORT.
            dvol_iv_close: Latest DVOL IV close (annualized %), e.g. 47.85.
            btc_daily_closes: Recent BTC daily closes (>= 31 bars).
        """
        ivrv = self.compute_iv_rv_ratio(dvol_iv_close, btc_daily_closes)
        if ivrv is None:
            return 1.0      # Fail safe — no signal, no scaling

        # Regime A: high IV/RV → boost mean-rev
        if ivrv >= self.ivrv_high and strategy_name in MEAN_REV_STRATEGIES:
            logger.info(
                'CB89 boost mean-rev: %s ivrv=%.2f >= %.2f → x%.2f',
                strategy_name, ivrv, self.ivrv_high, self.boost_mean_rev,
            )
            return self.boost_mean_rev

        # Regime B: low IV/RV → suppress LONG entries (any strategy)
        if ivrv <= self.ivrv_low and is_long:
            logger.info(
                'CB89 suppress LONG: %s ivrv=%.2f <= %.2f → x%.2f',
                strategy_name, ivrv, self.ivrv_low, self.suppress_long,
            )
            return self.suppress_long

        return 1.0
