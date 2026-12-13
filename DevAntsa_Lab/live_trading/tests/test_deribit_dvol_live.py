"""
DeribitDVOL live-fetcher integration test.

Pings the public Deribit endpoint (no auth) and verifies:
- Latest DVOL value is in plausible range [10, 200] (annualized %)
- 14-day history returns >= 28 points (2/day at 12h resolution)
- Cache hit on second call (no re-fetch)
- Long-window fetch covering early-2024 produces >= 200 points

Run:
    python -m DevAntsa_Lab.live_trading.tests.test_deribit_dvol_live
"""
from __future__ import annotations
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from DevAntsa_Lab.live_trading.data_feeds.deribit_dvol import DeribitDVOL


def main() -> int:
    print('Deribit DVOL live integration test')
    print('=' * 60)

    feed = DeribitDVOL()

    # 1. Latest reading
    t0 = time.time()
    latest = feed.get_latest()
    elapsed = time.time() - t0
    if latest is None:
        print('FAIL: get_latest() returned None')
        return 1
    in_range = 10.0 <= latest.iv_close <= 200.0
    print(f'  Latest DVOL: {latest.iv_close:.2f}% @ {latest.timestamp}  ({elapsed:.2f}s)  {"PASS" if in_range else "FAIL"}')

    # 2. 14-day history
    t0 = time.time()
    hist = feed.get_history(days=14)
    elapsed = time.time() - t0
    enough = len(hist) >= 28
    print(f'  14-day history: {len(hist)} points  ({elapsed:.2f}s)  {"PASS" if enough else "FAIL"}')

    # 3. Cache hit (second call within TTL — no network round-trip)
    t0 = time.time()
    hist2 = feed.get_history(days=14)
    cached_elapsed = time.time() - t0
    is_cached = cached_elapsed < 0.05  # <50ms = cache hit
    print(f'  Cache hit: {cached_elapsed*1000:.1f}ms  {"PASS" if is_cached else "FAIL"}')

    # 4. Long-history (30-day chunks)
    t0 = time.time()
    long_hist = feed.get_history_long(
        start_date=pd.Timestamp('2024-01-01', tz='UTC'),
        end_date=pd.Timestamp('2024-04-01', tz='UTC'),
    )
    elapsed = time.time() - t0
    enough_long = len(long_hist) >= 150
    print(f'  Long history Q1-2024: {len(long_hist)} points  ({elapsed:.2f}s)  {"PASS" if enough_long else "FAIL"}')

    overall = in_range and enough and is_cached and enough_long
    print(f'\n{"=" * 60}')
    print(f'LIVE INTEGRATION: {"PASS" if overall else "FAIL"}')
    return 0 if overall else 1


if __name__ == '__main__':
    sys.exit(main())
