"""
On-chain metrics fetcher for CB-S5-ENS-mean (6-metric on-chain ensemble).

Fetches free-tier blockchain.com daily charts for the 6 confirmed on-chain
proxies validated in CB-S5-ENS reformulation:
  - Active addresses                (n-unique-addresses)
  - Transaction count               (n-transactions)
  - Hash-rate                       (hash-rate)
  - Mempool size                    (mempool-size)
  - Transaction fees USD            (transaction-fees-usd)
  - DEX volume — total (placeholder; DefiLlama integration pending)

Data is daily-resolution. Live strategy fires on 4h trade grid; daily Z-scores
are forward-filled and shifted by 1 bar to prevent look-ahead.

Endpoint pattern (free, no auth):
  https://api.blockchain.info/charts/<metric>?timespan=400days&format=json&sampled=false

Caching:
  90-day rolling history cached on disk (matches CB-S5-ENS Z_WINDOW=30 + buffer).
  Refresh interval: 12h (daily metrics update at most once/24h).
  Fail-safe: on outage, return stale cache; if cache missing, return empty
  composite → strategy emits no entries (no false signals).
"""
from __future__ import annotations
import json
import logging
import os
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

BLOCKCHAIN_BASE = 'https://api.blockchain.info/charts'

# Metric name -> blockchain.info chart slug
BLOCKCHAIN_METRICS = {
    'aa':           'n-unique-addresses',
    'tx_count':     'n-transactions',
    'hash_rate':    'hash-rate',
    'mempool':      'mempool-size',
    'tx_fees':      'transaction-fees-usd',
}
# DEX volume comes from a different source (DefiLlama). Handled separately.
ALL_METRICS = list(BLOCKCHAIN_METRICS.keys()) + ['dex_total']


@dataclass
class OnChainSnapshot:
    """One daily on-chain reading across all 6 metrics."""
    date: pd.Timestamp           # UTC, floored to day
    aa: float
    tx_count: float
    hash_rate: float
    mempool: float
    tx_fees: float
    dex_total: float


class OnChainMetrics:
    """
    Fetches and caches the 6 on-chain metrics CB-S5-ENS depends on.

    Usage:
        feed = OnChainMetrics(cache_dir='/path/to/data/onchain_cache')
        composite = feed.get_composite_divergence(btc_price_history)
        # composite is daily Series of (mean_metric_z - price_z)

    The caller is responsible for providing BTC daily close history aligned
    to UTC midnight. CB-S5-ENS computes its 30-day Z-scores from this.
    """

    DEFAULT_CACHE_TTL_SEC = 12 * 3600       # 12h — daily metrics update once/24h
    USER_AGENT = 'DevAntsa-Lab CB-S5-ENS v1.0'
    REQUEST_TIMEOUT_SEC = 20
    DEFAULT_TIMESPAN = '400days'            # > 30d Z window + safety buffer
    Z_WINDOW = 30                           # CB-S5-ENS standard

    def __init__(self, cache_dir: Optional[str] = None,
                 cache_ttl_sec: int = DEFAULT_CACHE_TTL_SEC) -> None:
        if cache_dir is None:
            base_dir = Path(__file__).resolve().parents[1]
            cache_dir = str(base_dir / 'data' / 'onchain_cache')
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_ttl_sec = cache_ttl_sec

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def get_metric_history(self, metric: str, force_refresh: bool = False) -> pd.Series:
        """
        Daily series for `metric` (one of ALL_METRICS).
        Indexed by UTC midnight Timestamp, values float.
        Returns empty Series on persistent fetch failure.
        """
        if metric not in ALL_METRICS:
            raise ValueError(f'Unknown metric {metric!r}. Valid: {ALL_METRICS}')

        cache_path = self.cache_dir / f'{metric}.csv'
        if not force_refresh and self._cache_fresh(cache_path):
            return self._load_cache(cache_path)

        try:
            if metric == 'dex_total':
                series = self._fetch_dex_total()
            else:
                series = self._fetch_blockchain(BLOCKCHAIN_METRICS[metric])
            if len(series) > 0:
                self._save_cache(cache_path, series)
                return series
        except Exception as e:
            logger.error('OnChainMetrics %s fetch failed: %s', metric, e)

        # Fall back to stale cache
        if cache_path.exists():
            logger.warning('Using stale cache for %s', metric)
            return self._load_cache(cache_path)
        return pd.Series(dtype=float)

    def get_all_metrics(self, force_refresh: bool = False) -> Dict[str, pd.Series]:
        """Fetch all 6 metrics. Each is a daily-indexed Series."""
        out: Dict[str, pd.Series] = {}
        for m in ALL_METRICS:
            out[m] = self.get_metric_history(m, force_refresh=force_refresh)
        return out

    def get_composite_divergence(
        self,
        btc_daily_close: pd.Series,
        z_window: Optional[int] = None,
    ) -> pd.Series:
        """
        Compute the 6-metric ensemble divergence used by CB-S5-ENS-mean.

        Formula: composite = mean(metric_z_scores) - price_z_score
        where each z is rolling mean/std over `z_window` (default 30 days).

        DEX-volume is log-transformed (matches CB-S5-ENS-mean reformulation).
        Returns daily Series indexed by UTC midnight, NaN where any metric
        has insufficient history.
        """
        z_win = z_window if z_window is not None else self.Z_WINDOW
        metrics = self.get_all_metrics()

        # Sanity check: need at least 4 of 6 metrics with data
        n_available = sum(1 for v in metrics.values() if len(v) > z_win)
        if n_available < 4:
            logger.warning(
                'CB-S5-ENS composite: only %d/6 metrics available, returning empty',
                n_available,
            )
            return pd.Series(dtype=float)

        # Align all metrics + BTC price on common date index
        if btc_daily_close.index.tz is None:
            btc_daily_close = btc_daily_close.tz_localize('UTC')
        btc_daily = btc_daily_close.copy()
        btc_daily.index = btc_daily.index.floor('D')
        btc_daily = btc_daily[~btc_daily.index.duplicated(keep='last')]

        common = btc_daily.index
        for s in metrics.values():
            if len(s) > 0:
                common = common.intersection(s.index)
        common = common.sort_values()

        if len(common) < z_win * 2:
            logger.warning(
                'CB-S5-ENS composite: only %d common days, need at least %d',
                len(common), z_win * 2,
            )
            return pd.Series(dtype=float)

        # Build per-metric Z-scores aligned to common index
        metric_zs: Dict[str, pd.Series] = {}
        for k, s in metrics.items():
            if len(s) == 0:
                continue
            aligned = s.reindex(common).ffill()
            if k == 'dex_total':
                # log-transform per CB-S5-ENS-mean spec
                aligned = np.log(aligned.replace(0, np.nan))
            mean_w = aligned.rolling(z_win).mean()
            std_w = aligned.rolling(z_win).std()
            metric_zs[k] = (aligned - mean_w) / std_w

        df_z = pd.DataFrame(metric_zs)

        # Price Z
        price = btc_daily.reindex(common)
        p_mean = price.rolling(z_win).mean()
        p_std = price.rolling(z_win).std()
        p_z = (price - p_mean) / p_std

        # Composite: mean of available metric Zs minus price Z
        composite = df_z.mean(axis=1) - p_z
        return composite

    # ------------------------------------------------------------------
    # Internal — blockchain.info fetch
    # ------------------------------------------------------------------
    def _fetch_blockchain(self, slug: str) -> pd.Series:
        url = (f'{BLOCKCHAIN_BASE}/{slug}'
               f'?timespan={self.DEFAULT_TIMESPAN}&format=json&sampled=false')
        req = urllib.request.Request(url, headers={'User-Agent': self.USER_AGENT})
        with urllib.request.urlopen(req, timeout=self.REQUEST_TIMEOUT_SEC) as resp:
            data = json.loads(resp.read())
        values = data.get('values', [])
        if not values:
            return pd.Series(dtype=float)
        ts = pd.to_datetime([v['x'] for v in values], unit='s', utc=True)
        ts = ts.floor('D')
        vals = [float(v['y']) for v in values]
        s = pd.Series(vals, index=ts).sort_index()
        return s[~s.index.duplicated(keep='last')]

    # ------------------------------------------------------------------
    # Internal — DEX volume (DefiLlama)
    # ------------------------------------------------------------------
    def _fetch_dex_total(self) -> pd.Series:
        """
        DefiLlama free DEX-overview endpoint.
        Returns daily total DEX volume across all chains.

        Endpoint: https://api.llama.fi/overview/dexs?excludeTotalDataChart=false
        """
        url = ('https://api.llama.fi/overview/dexs'
               '?excludeTotalDataChart=false&excludeTotalDataChartBreakdown=true')
        req = urllib.request.Request(url, headers={'User-Agent': self.USER_AGENT})
        with urllib.request.urlopen(req, timeout=self.REQUEST_TIMEOUT_SEC) as resp:
            data = json.loads(resp.read())
        chart = data.get('totalDataChart', [])
        if not chart:
            return pd.Series(dtype=float)
        ts = pd.to_datetime([row[0] for row in chart], unit='s', utc=True)
        ts = ts.floor('D')
        vals = [float(row[1]) for row in chart]
        s = pd.Series(vals, index=ts).sort_index()
        return s[~s.index.duplicated(keep='last')]

    # ------------------------------------------------------------------
    # Internal — cache I/O
    # ------------------------------------------------------------------
    def _cache_fresh(self, path: Path) -> bool:
        if not path.exists():
            return False
        age = time.time() - path.stat().st_mtime
        return age < self.cache_ttl_sec

    def _save_cache(self, path: Path, series: pd.Series) -> None:
        df = pd.DataFrame({'date': series.index, 'value': series.values})
        df.to_csv(path, index=False)

    def _load_cache(self, path: Path) -> pd.Series:
        df = pd.read_csv(path, parse_dates=['date'])
        if df['date'].dt.tz is None:
            df['date'] = df['date'].dt.tz_localize('UTC')
        return df.set_index('date')['value'].sort_index()
