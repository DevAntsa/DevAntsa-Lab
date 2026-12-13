"""
BE28 ETH On-Chain Distribution Sizing-Scaler.

When 6-metric on-chain composite Z (active addresses, tx count, hash-rate,
mempool, tx-fees, DEX volume) MINUS BTC price Z >= +3.0σ, the network is
in distribution-to-retail regime. ExitMicroTune ETH bear entries during
this regime (active-day ±1) historically deliver 3.4× per-trade P&L and
WR +19.5pp vs out-of-cell entries.

Scaler hook: scale ExitMicroTune ETH risk_pct by 1.5× on cell-active days.
Identical pattern to CB57 (Thu-NY) and CB89 (IV/RV) sizing-scalers.

Cell-scaler gauntlet PASS (2026-05-07):
  Rule 0 (cell <=25%): 14.54% PASS
  Rule 0.5 (5-fold sign-stability): 80% consistency PASS
  Rule 2 (year-stability): 5/6 yrs positive PASS

Performance lift: Sharpe 1.030 → 1.157 (+0.127), Return +$56,585 (+18.4%).
"""
from __future__ import annotations
import logging
import os
from datetime import datetime, timezone, timedelta
from typing import Optional, Set, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Cache file paths (re-uses v15 on-chain ENS data already on disk).
# This file lives at .../DevAntsa_Lab/live_trading/risk/be28_eth_scaler.py;
# 3 dirname()s up = .../DevAntsa_Lab.
_CACHE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    'RBI_Agents', 'RBI_Regular', 'Claude_RBI_results'
)


def _load_metric_csv(filename: str, col: str = 'value') -> pd.Series:
    fp = os.path.join(_CACHE_DIR, filename)
    df = pd.read_csv(fp, parse_dates=['date'])
    if df['date'].dt.tz is None:
        df['date'] = df['date'].dt.tz_localize('UTC')
    s = df.set_index('date')[col].sort_index()
    s.index = s.index.floor('D')
    return s[~s.index.duplicated(keep='last')]


def _load_aa_tx() -> tuple:
    fp = os.path.join(_CACHE_DIR, 'CB_S5_onchain_history.csv')
    df = pd.read_csv(fp, parse_dates=['date'])
    if df['date'].dt.tz is None:
        df['date'] = df['date'].dt.tz_localize('UTC')
    df = df.set_index('date').sort_index()
    df.index = df.index.floor('D')
    df = df[~df.index.duplicated(keep='last')]
    return df['aa'], df['tx_count']


def _zscore(s: pd.Series, window: int = 30) -> pd.Series:
    return (s - s.rolling(window).mean()) / s.rolling(window).std()


class BE28ETHScaler:
    """Computes ENS divergence active-day cell membership for live entries.

    Cache strategy: precompute the daily active-day set on init, refresh
    every 6h to pick up new on-chain data. Cell membership for any timestamp
    is O(1) set lookup.

    For live trading:
        scaler = BE28ETHScaler(threshold=3.0, window_days=1, multiplier=1.5)
        if scaler.is_active(now_utc):
            risk_pct *= scaler.multiplier
    """
    DEFAULT_THRESHOLD = 3.0
    DEFAULT_WINDOW_DAYS = 1
    DEFAULT_MULTIPLIER = 1.5
    REFRESH_TTL_SEC = 6 * 3600   # 6h cache TTL

    def __init__(
        self,
        threshold: float = DEFAULT_THRESHOLD,
        window_days: int = DEFAULT_WINDOW_DAYS,
        multiplier: float = DEFAULT_MULTIPLIER,
    ):
        self.threshold = threshold
        self.window_days = window_days
        self.multiplier = multiplier
        self._active_days: Optional[Set[pd.Timestamp]] = None
        self._cache_built_at: Optional[float] = None

    def _build_active_days(self) -> Set[pd.Timestamp]:
        """Compute the set of UTC days where ENS_DIV >= threshold (and ±window_days neighbors).

        Fixed 2026-05-19: previously read local-only cache CSVs that don't exist
        on Hetzner. Now uses the same live-API fetcher (`OnChainMetrics`) that
        CB-S5-ENS uses successfully on prod. BTC daily close pulled from Bybit
        executor instead of sibling-repo CSV.
        """
        try:
            from DevAntsa_Lab.live_trading.data_feeds.onchain_metrics import OnChainMetrics
            from DevAntsa_Lab.live_trading.execution import create_executor

            ocm = OnChainMetrics()
            raw = ocm.get_all_metrics()
            # Map BE28's metric names to OnChainMetrics keys.
            # 'dex' uses log-transform (matches original BE28 + CB-S5-ENS-mean).
            dex_raw = raw.get('dex_total', pd.Series(dtype=float))
            metrics = {
                'aa':      raw.get('aa', pd.Series(dtype=float)),
                'tx':      raw.get('tx_count', pd.Series(dtype=float)),
                'hash':    raw.get('hash_rate', pd.Series(dtype=float)),
                'mempool': raw.get('mempool', pd.Series(dtype=float)),
                'fees':    raw.get('tx_fees', pd.Series(dtype=float)),
                'dex':     np.log(dex_raw.replace(0, np.nan)) if len(dex_raw) > 0 else pd.Series(dtype=float),
            }

            # Sanity: need at least 4 of 6 metrics with usable history
            n_have = sum(1 for v in metrics.values() if len(v) > 60)
            if n_have < 4:
                logger.warning('BE28 scaler: only %d/6 on-chain metrics available, skip', n_have)
                return set()

            # BTC daily close from Bybit 4h candles (max 1000 → ~167 days)
            ex = create_executor()
            btc_4h_df = ex.get_ohlcv('BTCUSDT', '240', limit=1000)
            btc_4h_df = btc_4h_df.sort_values('Timestamp')
            btc_4h = btc_4h_df.set_index('Timestamp')['Close']
            if btc_4h.index.tz is None:
                btc_4h.index = btc_4h.index.tz_localize('UTC')
            btc_daily = btc_4h.resample('1D').last().dropna()
            btc_daily.index = btc_daily.index.floor('D')

            common = btc_daily.index
            for s in metrics.values():
                common = common.intersection(s.index)
            common = common.sort_values()
            if len(common) < 60:
                logger.warning('BE28 scaler: insufficient on-chain data (%d days)', len(common))
                return set()

            metric_zs = {k: _zscore(v.reindex(common).ffill()) for k, v in metrics.items()}
            p_z = _zscore(btc_daily.reindex(common))
            composite = pd.DataFrame(metric_zs).mean(axis=1) - p_z
            trigger_days = composite[composite >= self.threshold].index

            # Expand to ±window_days
            active = set()
            for d in trigger_days:
                for offset in range(-self.window_days, self.window_days + 1):
                    target = d + pd.Timedelta(days=offset)
                    active.add(target.normalize())
            logger.info(
                'BE28 scaler: %d trigger days expanded to %d active days '
                '(threshold=%.1f sigma, window=±%d days)',
                len(trigger_days), len(active), self.threshold, self.window_days
            )
            return active
        except Exception as e:
            logger.error('BE28 scaler: failed to build active-day set: %s', e)
            return set()

    def _ensure_cache(self) -> None:
        """Refresh the active-day set if TTL expired or first call."""
        import time
        now = time.time()
        if (self._active_days is None or
                self._cache_built_at is None or
                (now - self._cache_built_at) > self.REFRESH_TTL_SEC):
            self._active_days = self._build_active_days()
            self._cache_built_at = now

    def is_active(self, ts_utc: datetime) -> bool:
        """Returns True if ts_utc falls on a BE28 active-day (or within ±window_days)."""
        self._ensure_cache()
        if not self._active_days:
            return False
        if ts_utc.tzinfo is None:
            ts_utc = ts_utc.replace(tzinfo=timezone.utc)
        day = pd.Timestamp(ts_utc).normalize()
        if day.tz is None:
            day = day.tz_localize('UTC')
        return day in self._active_days

    def get_multiplier(self, ts_utc: datetime) -> float:
        """Returns multiplier (1.5 if active, 1.0 otherwise)."""
        return self.multiplier if self.is_active(ts_utc) else 1.0
