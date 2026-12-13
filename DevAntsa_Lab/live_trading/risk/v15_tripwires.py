"""
v15 deploy-time tripwire monitor.

Reads `trades.csv`, counts trades per v15 slot in a rolling window, and
compares against the expected monthly trade count from CB_VPORT validation.
Flags divergence > V15_TRIPWIRE_DIVERGENCE_PCT during V15_TRIPWIRE_FIRST_N_DAYS
post-deploy.

Usage:
  from DevAntsa_Lab.live_trading.risk.v15_tripwires import check_v15_tripwires
  alerts = check_v15_tripwires(deploy_date_utc)
  for alert in alerts:
      send_telegram(alert)

Each v15 slot has 2-3 per-asset subclasses (e.g., CB_S5_ENS_{BTC,ETH,SOL}).
Tripwire compares the AGGREGATE count across all per-asset subclasses against
V15_EXPECTED_TRADES_PER_MONTH (per-slot total).
"""
from __future__ import annotations
import csv
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from DevAntsa_Lab.live_trading.config import (
    V15_EXPECTED_TRADES_PER_MONTH,
    V15_TRIPWIRE_DIVERGENCE_PCT,
    V15_TRIPWIRE_FIRST_N_DAYS,
    TRADE_LOG_FILE,
)

logger = logging.getLogger(__name__)

# Slot-name -> per-asset class names
_V15_SLOT_TO_CLASSES = {
    "CB49_v14_RegimeRiderPyramid":  ["CB49_v14_BTC", "CB49_v14_ETH", "CB49_v14_SOL"],
    "CB_S6_VolSpikeAbsorption":      ["CB_S6_BTC", "CB_S6_ETH", "CB_S6_SOL"],
    "CB_S5_ENS_OnChainEnsemble":     ["CB_S5_ENS_BTC", "CB_S5_ENS_ETH", "CB_S5_ENS_SOL"],
    "CB_S7_v2_FundingPersistence":   ["CB_S7_v2_BTC", "CB_S7_v2_ETH"],
    "CB97_v2_CrossAssetCascade":     ["CB97_v2_SOL"],
}


def _count_entries_per_class(
    deploy_date_utc: datetime, now_utc: Optional[datetime] = None,
) -> Dict[str, int]:
    """Count ENTRY actions per strategy_name in trade log since deploy_date."""
    if now_utc is None:
        now_utc = datetime.now(timezone.utc)
    counts: Dict[str, int] = {}
    if not os.path.exists(TRADE_LOG_FILE):
        logger.warning("Trade log not found at %s", TRADE_LOG_FILE)
        return counts

    with open(TRADE_LOG_FILE, "r", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("action") != "ENTRY":
                continue
            try:
                ts = datetime.fromisoformat(row["timestamp"])
            except (ValueError, KeyError):
                continue
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts < deploy_date_utc or ts > now_utc:
                continue
            strat = row.get("strategy", "")
            counts[strat] = counts.get(strat, 0) + 1
    return counts


def check_v15_tripwires(
    deploy_date_utc: datetime, now_utc: Optional[datetime] = None,
) -> List[str]:
    """
    Inspect trade log and return a list of human-readable alerts for any
    v15 slot whose live trade count diverges > V15_TRIPWIRE_DIVERGENCE_PCT
    from expectation, while still inside the V15_TRIPWIRE_FIRST_N_DAYS
    monitoring window.

    Returns empty list if no alerts (or if outside monitoring window).
    """
    if now_utc is None:
        now_utc = datetime.now(timezone.utc)
    days_live = (now_utc - deploy_date_utc).days
    if days_live <= 0:
        return []
    if days_live > V15_TRIPWIRE_FIRST_N_DAYS:
        return []

    counts = _count_entries_per_class(deploy_date_utc, now_utc)
    alerts: List[str] = []

    # Per R&D handoff (2026-05-06): asymmetric alarm bands.
    # <50% expected → under-firing (regime change / signal stale / engine bug)
    # >200% expected → over-firing (regime mismatch / config bug / spurious fires)
    UNDER_THRESHOLD = 0.50
    OVER_THRESHOLD = 2.00

    for slot, classes in _V15_SLOT_TO_CLASSES.items():
        actual = sum(counts.get(c, 0) for c in classes)
        expected_per_month = V15_EXPECTED_TRADES_PER_MONTH.get(slot, 0)
        expected_in_window = expected_per_month * (days_live / 30.0)
        if expected_in_window <= 0:
            continue
        # Need at least 7 days of accumulation for the comparison to mean anything
        if days_live < 7:
            continue
        lower = expected_in_window * UNDER_THRESHOLD
        upper = expected_in_window * OVER_THRESHOLD
        if actual < lower:
            alerts.append(
                f"v15 TRIPWIRE [UNDER]: {slot} day {days_live}/{V15_TRIPWIRE_FIRST_N_DAYS}: "
                f"actual={actual} vs expected_in_window={expected_in_window:.1f} "
                f"(<50% band: {lower:.1f}). "
                f"Possible: regime change, signal stale, or engine bug."
            )
        elif actual > upper:
            alerts.append(
                f"v15 TRIPWIRE [OVER]: {slot} day {days_live}/{V15_TRIPWIRE_FIRST_N_DAYS}: "
                f"actual={actual} vs expected_in_window={expected_in_window:.1f} "
                f"(>200% band: {upper:.1f}). "
                f"Possible: regime mismatch, config bug, or spurious fires."
            )
    return alerts


def get_v15_status_report(deploy_date_utc: datetime,
                          now_utc: Optional[datetime] = None) -> str:
    """
    Generate a human-readable per-slot status report. Use in pulse / dashboard.
    """
    if now_utc is None:
        now_utc = datetime.now(timezone.utc)
    days_live = max(0, (now_utc - deploy_date_utc).days)
    counts = _count_entries_per_class(deploy_date_utc, now_utc)

    lines = [f"v15 STATUS — day {days_live}"]
    for slot, classes in _V15_SLOT_TO_CLASSES.items():
        actual = sum(counts.get(c, 0) for c in classes)
        per_class = ", ".join(f"{c.split('_')[-1]}={counts.get(c, 0)}" for c in classes)
        expected_per_month = V15_EXPECTED_TRADES_PER_MONTH.get(slot, 0)
        if days_live > 0:
            expected_in_window = expected_per_month * (days_live / 30.0)
            ratio_str = f"{actual / max(expected_in_window, 0.1):.0%}"
        else:
            ratio_str = "n/a"
        lines.append(
            f"  {slot}: {actual} trades ({per_class}) | "
            f"expected ~{expected_per_month}/mo | live ratio {ratio_str}"
        )
    return "\n".join(lines)
