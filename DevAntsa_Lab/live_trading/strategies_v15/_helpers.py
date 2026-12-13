"""
Shared helpers for v15 strategies.

The Bybit executor returns OHLCV with RangeIndex (0,1,2,...) and a
"Timestamp" column. v15 strategies that use cross-asset / time-aligned
indicators expect a DatetimeIndex. This helper normalizes the dataframe
before it reaches v15 strategy logic.
"""
from __future__ import annotations
import logging
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


def ensure_datetime_index(df: pd.DataFrame, source_name: str = "OHLCV") -> pd.DataFrame:
    """
    Return a copy of df with a tz-aware UTC DatetimeIndex.

    Handles the two formats the executor may return:
      1. df has RangeIndex + "Timestamp" column (Bybit executor default)
      2. df already has DatetimeIndex (some legacy paths)

    The result always has:
      - DatetimeIndex (UTC tz-aware)
      - "Timestamp" column may or may not be present (idempotent)
    """
    if df is None or len(df) == 0:
        return df

    if isinstance(df.index, pd.DatetimeIndex):
        # Already DatetimeIndex — just ensure tz-aware UTC
        if df.index.tz is None:
            df = df.copy()
            df.index = df.index.tz_localize("UTC")
        return df

    # RangeIndex case — promote "Timestamp" column to index
    if "Timestamp" not in df.columns:
        raise RuntimeError(
            f"{source_name}: cannot construct DatetimeIndex — neither index "
            f"is DatetimeIndex nor 'Timestamp' column present. "
            f"Index type: {type(df.index).__name__}, columns: {list(df.columns)}"
        )

    df = df.copy()
    ts = pd.to_datetime(df["Timestamp"])
    if ts.dt.tz is None:
        ts = ts.dt.tz_localize("UTC")
    df.index = pd.DatetimeIndex(ts)
    # Drop the duplicate Timestamp column (it's now the index)
    df = df.drop(columns=["Timestamp"])
    return df


def fetch_ohlcv_with_dt_index(data_fetcher, asset: str, timeframe: str,
                               limit: int = 200) -> Optional[pd.DataFrame]:
    """
    Convenience wrapper: fetch OHLCV and guarantee DatetimeIndex.
    Returns None on fetch failure (caller should handle gracefully).
    """
    try:
        df = data_fetcher.get_ohlcv(asset, timeframe, limit=limit)
    except Exception as exc:
        logger.warning("OHLCV fetch failed for %s %s: %s", asset, timeframe, exc)
        return None
    if df is None or len(df) == 0:
        return None
    return ensure_datetime_index(df, source_name=f"{asset}-{timeframe}")
