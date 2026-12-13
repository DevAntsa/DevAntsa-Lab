"""
CB70 — Multi-account entry-time jitter.

PURPOSE: prevent simultaneous fills across multiple CFT accounts running the
same v12 strategy slate. Per CB70 batch finding: 4× simultaneous fills produce
9.4% alpha haircut (ETH 11.6% / SOL 9.5% / BTC 5.6%).

MECHANISM: each account sleeps a deterministic offset before submitting an
ENTRY order. Exits, stop replacements, and emergency-closes are NOT jittered.

CONFIG (env vars on each Hetzner / VPS):
  ACCOUNT_INDEX = "1" | "2" | "3" | "4" | "5"   # PREFERRED — guarantees 1.0s spacing
  ACCOUNT_ID    = "cft_account_1"                # hash-based fallback if ACCOUNT_INDEX unset

If both unset → jitter disabled (single-account legacy mode).

Why two mechanisms:
  - ACCOUNT_INDEX gives operator-controlled, guaranteed integer-second
    spacing. Cleanest for production (4-5 known accounts).
  - ACCOUNT_ID hash is the fallback when operator forgets to set INDEX
    or for ad-hoc test accounts. Hash collisions possible (smoke test
    confirmed 3 of 4 hashed names land in same slot).
"""
from __future__ import annotations
import hashlib
import logging
import os
import time

logger = logging.getLogger(__name__)

DEFAULT_MAX_SLOTS = 5
DEFAULT_SLOT_SECONDS = 1.0


def compute_jitter_seconds(
    account_id: str | None = None,
    account_index: int | None = None,
    max_slots: int = DEFAULT_MAX_SLOTS,
    slot_seconds: float = DEFAULT_SLOT_SECONDS,
) -> float:
    """Deterministic jitter offset for an account.

    Resolution order:
      1. account_index (int 1-N)  → (index - 1) * slot_seconds.
         GUARANTEES 1.0s spacing for sequentially-numbered accounts.
      2. account_id (str hash)    → hash-based slot + sub-second tiebreaker.
         Sub-second tiebreaker prevents collisions, but slot-collisions
         are possible — same-slot pairs spaced only by sub-second
         component (typically 0.0-1.0s, NOT guaranteed ≥0.9s).
      3. Both empty/None → 0.0s (jitter disabled).

    Output in [0, max_slots * slot_seconds) seconds.
    """
    if account_index is not None:
        idx = int(account_index)
        if idx < 1:
            return 0.0
        # Modulo max_slots so accounts beyond the configured pool wrap around
        return ((idx - 1) % max_slots) * slot_seconds
    if account_id:
        h = int(hashlib.md5(account_id.encode('utf-8')).hexdigest(), 16)
        slot = h % max_slots
        sub = (h // max_slots % 1000) / 1000.0
        return slot * slot_seconds + sub * slot_seconds
    return 0.0


def apply_jitter(
    account_id: str | None = None,
    account_index: int | None = None,
    reason: str = 'entry',
) -> float:
    """Sleep the deterministic jitter, log it. Returns seconds slept.

    Call immediately BEFORE submitting an entry order:
        apply_jitter(account_index=ACCOUNT_INDEX, reason='entry')
        executor.place_market_order(...)
    """
    jitter = compute_jitter_seconds(account_id=account_id, account_index=account_index)
    if jitter > 0:
        label = f'index={account_index}' if account_index is not None else f'id={account_id}'
        logger.info('CB70 jitter: %s reason=%s sleep=%.3fs', label, reason, jitter)
        time.sleep(jitter)
    return jitter


def get_account_id() -> str:
    """Read ACCOUNT_ID from env. Empty string means hash-based jitter disabled."""
    return os.getenv('ACCOUNT_ID', '').strip()


def get_account_index() -> int | None:
    """Read ACCOUNT_INDEX from env (1-N). Returns None if unset/invalid."""
    raw = os.getenv('ACCOUNT_INDEX', '').strip()
    if not raw:
        return None
    try:
        idx = int(raw)
        return idx if idx >= 1 else None
    except ValueError:
        return None
