"""
CB70 — Multi-account jitter smoke test.

Verifies:
1. Determinism — same input → same jitter
2. ACCOUNT_INDEX gives GUARANTEED 1.0s spacing for 4-5 accounts
3. ACCOUNT_INDEX takes precedence over ACCOUNT_ID
4. ACCOUNT_ID hash fallback still works (collisions documented)
5. Empty input → 0.0s (jitter disabled, single-account mode)
6. apply_jitter() actually sleeps the right duration
7. 4-account simulated entries via ACCOUNT_INDEX → ≥0.9s spacing

Run:
    python -m DevAntsa_Lab.live_trading.tests.test_multi_account_jitter
"""
from __future__ import annotations
import sys
import time
from pathlib import Path
from itertools import combinations

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from DevAntsa_Lab.live_trading.risk.multi_account_jitter import (
    compute_jitter_seconds, apply_jitter, DEFAULT_MAX_SLOTS, DEFAULT_SLOT_SECONDS,
)

MIN_PAIR_SPACING_TARGET = 0.9


def test_determinism() -> bool:
    print('  Test 1: Determinism (same inputs → same jitter)')
    j1a = compute_jitter_seconds(account_index=1)
    j1b = compute_jitter_seconds(account_index=1)
    j2a = compute_jitter_seconds(account_id='cft_account_1')
    j2b = compute_jitter_seconds(account_id='cft_account_1')
    ok = j1a == j1b and j2a == j2b
    print(f'    index=1 → {j1a:.4f}s twice (PASS)')
    print(f'    id="cft_account_1" → {j2a:.4f}s twice: {"PASS" if ok else "FAIL"}')
    return ok


def test_index_guaranteed_spacing() -> bool:
    print('\n  Test 2: ACCOUNT_INDEX 1-4 → guaranteed 1.0s spacing')
    jitters = [(i, compute_jitter_seconds(account_index=i)) for i in [1, 2, 3, 4]]
    for i, j in jitters:
        print(f'    index={i} → {j:.4f}s')
    pairs_ok = True
    min_dist = float('inf')
    for (i1, j1), (i2, j2) in combinations(jitters, 2):
        d = abs(j1 - j2)
        if d < min_dist:
            min_dist = d
        if d < MIN_PAIR_SPACING_TARGET:
            pairs_ok = False
    print(f'    Min pair spacing: {min_dist:.4f}s')
    print(f'    All pairs ≥{MIN_PAIR_SPACING_TARGET}s: {"PASS" if pairs_ok else "FAIL"}')
    return pairs_ok


def test_index_precedence() -> bool:
    print('\n  Test 3: ACCOUNT_INDEX takes precedence over ACCOUNT_ID')
    j_both = compute_jitter_seconds(account_id='cft_account_1', account_index=2)
    j_index_only = compute_jitter_seconds(account_index=2)
    ok = j_both == j_index_only == 1.0
    print(f'    index=2 + id="cft_account_1" → {j_both:.4f}s (expected 1.0s)')
    print(f'    Precedence: {"PASS" if ok else "FAIL"}')
    return ok


def test_id_hash_fallback() -> bool:
    print('\n  Test 4: ACCOUNT_ID hash fallback (collisions possible, documented)')
    ids = ['cft_account_1', 'cft_account_2', 'cft_account_3', 'cft_account_4']
    jitters = [(aid, compute_jitter_seconds(account_id=aid)) for aid in ids]
    distinct = len({j for _, j in jitters}) == len(jitters)
    for aid, j in jitters:
        print(f'    {aid:<20} → {j:.4f}s')
    print(f'    All 4 distinct: {"PASS" if distinct else "FAIL"} (sub-second tiebreaker working)')
    return distinct


def test_empty() -> bool:
    print('\n  Test 5: Empty/None inputs → 0.0s (jitter disabled)')
    j_none = compute_jitter_seconds()
    j_empty_id = compute_jitter_seconds(account_id='')
    j_zero_idx = compute_jitter_seconds(account_index=0)
    ok = j_none == 0.0 and j_empty_id == 0.0 and j_zero_idx == 0.0
    print(f'    no args → {j_none}s, id="" → {j_empty_id}s, index=0 → {j_zero_idx}s: '
          f'{"PASS" if ok else "FAIL"}')
    return ok


def test_apply_sleeps() -> bool:
    print('\n  Test 6: apply_jitter() actually sleeps')
    t0 = time.time()
    slept = apply_jitter(account_index=2)
    elapsed = time.time() - t0
    expected = compute_jitter_seconds(account_index=2)
    ok = abs(elapsed - expected) < 0.05 and abs(slept - expected) < 1e-6
    print(f'    expected={expected:.4f}s, returned={slept:.4f}s, elapsed={elapsed:.4f}s: '
          f'{"PASS" if ok else "FAIL"}')
    return ok


def test_simulated_entries_via_index() -> bool:
    print('\n  Test 7: 4 accounts × ACCOUNT_INDEX → simulated submission spacing ≥0.9s')
    base_t = time.time()
    timestamps = []
    for i in [1, 2, 3, 4]:
        j = compute_jitter_seconds(account_index=i)
        ts = base_t + j
        timestamps.append((i, ts))
    timestamps.sort(key=lambda x: x[1])
    for rank, (i, ts) in enumerate(timestamps):
        print(f'      [{rank+1}] index={i} t+{ts-base_t:.4f}s')
    pair_diffs = [abs(timestamps[k+1][1] - timestamps[k][1]) for k in range(len(timestamps)-1)]
    min_consecutive = min(pair_diffs)
    print(f'    Min consecutive spacing: {min_consecutive:.4f}s')
    ok = min_consecutive >= MIN_PAIR_SPACING_TARGET
    print(f'    ≥{MIN_PAIR_SPACING_TARGET}s spacing: {"PASS" if ok else "FAIL"}')
    return ok


def main() -> int:
    print('=' * 60)
    print('CB70 multi-account jitter smoke test')
    print(f'  max_slots={DEFAULT_MAX_SLOTS}, slot_seconds={DEFAULT_SLOT_SECONDS}')
    print('=' * 60)
    results = [
        test_determinism(),
        test_index_guaranteed_spacing(),
        test_index_precedence(),
        test_id_hash_fallback(),
        test_empty(),
        test_apply_sleeps(),
        test_simulated_entries_via_index(),
    ]
    n_pass = sum(results)
    print('\n' + '=' * 60)
    print(f'OVERALL: {n_pass}/{len(results)} tests pass')
    print('=' * 60)
    return 0 if n_pass == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
