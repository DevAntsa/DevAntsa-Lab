"""Live-data feeds (cross-asset signals).

Each feed module exposes a fetcher class with cache + TTL. Used by
risk-scaler hooks in `live_trading/risk/` (e.g. cb89_scaler.py reads
DeribitDVOL for IV/RV computation).
"""
from .deribit_dvol import DeribitDVOL

__all__ = ['DeribitDVOL']
