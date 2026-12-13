"""
Deribit DVOL fetcher — BTC implied-volatility index for CB89 scaler.

Public endpoint (no auth), free, daily resolution. Mirrors the pattern of
existing exchange fetchers in `live_trading/execution/`.

CB89 backtest used:
  https://www.deribit.com/api/v2/public/get_volatility_index_data
  ?currency=BTC&resolution=43200  (12-hour resolution = 43200s)

Live-deploy fetches the latest DVOL value with a 5-minute TTL cache
(matches signal cadence; DVOL only meaningfully updates intraday during
high-vol regimes).
"""
from __future__ import annotations
import json
import logging
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import List, Optional

import pandas as pd

logger = logging.getLogger(__name__)

DERIBIT_BASE = 'https://www.deribit.com/api/v2/public'


@dataclass
class DVOLPoint:
    """One DVOL observation."""
    timestamp: pd.Timestamp        # UTC
    iv_close: float                # annualized %, e.g. 47.85
    iv_high: float
    iv_low: float
    iv_open: float


class DeribitDVOL:
    """
    Fetches Deribit BTC volatility index (DVOL).

    Usage:
        dvol = DeribitDVOL()
        latest = dvol.get_latest()        # returns DVOLPoint or None
        history = dvol.get_history(days=35)  # last 35 days at 12h resolution

    Caching:
        Latest reading cached for `cache_ttl_sec` seconds (default 300 = 5 min).
        History is re-fetched only on cache miss.
    """

    DEFAULT_RESOLUTION_SEC = 43200          # 12h — matches CB89 backtest cadence
    DEFAULT_CACHE_TTL_SEC = 300             # 5 min (DVOL updates slowly)
    USER_AGENT = 'DevAntsa-Lab CB89 v1.0'
    REQUEST_TIMEOUT_SEC = 15

    def __init__(self, currency: str = 'BTC', cache_ttl_sec: int = DEFAULT_CACHE_TTL_SEC):
        if currency not in ('BTC', 'ETH'):
            raise ValueError(f'currency must be BTC or ETH, got {currency!r}')
        self.currency = currency
        self.cache_ttl_sec = cache_ttl_sec
        self._cache: Optional[List[DVOLPoint]] = None
        self._cache_ts: Optional[float] = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def get_latest(self) -> Optional[DVOLPoint]:
        """Most recent DVOL value (within last 24h). None if API fails."""
        history = self.get_history(days=2)
        return history[-1] if history else None

    def get_history(self, days: int = 35) -> List[DVOLPoint]:
        """Get DVOL history for `days`. Cached for `cache_ttl_sec`."""
        now = time.time()
        if (self._cache is not None and self._cache_ts is not None
                and now - self._cache_ts < self.cache_ttl_sec
                and len(self._cache) >= days * 2):    # 2 points/day at 12h res
            return self._cache[-days * 2:]

        end_ts_ms = int(now * 1000)
        start_ts_ms = end_ts_ms - days * 86400 * 1000
        try:
            points = self._fetch_chunk(start_ts_ms, end_ts_ms)
        except Exception as e:
            logger.error('DeribitDVOL fetch failed: %s', e)
            return self._cache or []   # return stale cache if we have one
        self._cache = points
        self._cache_ts = now
        return points

    def get_history_long(self, start_date: pd.Timestamp, end_date: pd.Timestamp) -> List[DVOLPoint]:
        """Fetch a long history window for backtest validation. Chunks 30-day
        windows under the hood to stay within API limits."""
        if start_date.tzinfo is None:
            start_date = start_date.tz_localize('UTC')
        if end_date.tzinfo is None:
            end_date = end_date.tz_localize('UTC')
        cur = int(start_date.timestamp() * 1000)
        end = int(end_date.timestamp() * 1000)
        chunk_ms = 30 * 86400 * 1000
        all_points: List[DVOLPoint] = []
        while cur < end:
            chunk_end = min(cur + chunk_ms, end)
            try:
                pts = self._fetch_chunk(cur, chunk_end)
                all_points.extend(pts)
            except Exception as e:
                logger.warning('DVOL chunk failed [%s..%s]: %s', cur, chunk_end, e)
            cur = chunk_end + 1
            time.sleep(0.1)   # rate-limit courtesy
        # Dedup by timestamp
        seen: dict[pd.Timestamp, DVOLPoint] = {}
        for p in all_points:
            seen[p.timestamp] = p
        return sorted(seen.values(), key=lambda p: p.timestamp)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _fetch_chunk(self, start_ts_ms: int, end_ts_ms: int) -> List[DVOLPoint]:
        params = (f'?currency={self.currency}&start_timestamp={start_ts_ms}'
                  f'&end_timestamp={end_ts_ms}&resolution={self.DEFAULT_RESOLUTION_SEC}')
        url = DERIBIT_BASE + '/get_volatility_index_data' + params
        req = urllib.request.Request(url, headers={'User-Agent': self.USER_AGENT})
        with urllib.request.urlopen(req, timeout=self.REQUEST_TIMEOUT_SEC) as resp:
            data = json.loads(resp.read())
        result = data.get('result', {}).get('data', [])
        points = []
        for entry in result:
            ts_ms, iv_open, iv_high, iv_low, iv_close = entry
            points.append(DVOLPoint(
                timestamp=pd.Timestamp(ts_ms, unit='ms', tz='UTC'),
                iv_close=float(iv_close),
                iv_high=float(iv_high),
                iv_low=float(iv_low),
                iv_open=float(iv_open),
            ))
        return points
