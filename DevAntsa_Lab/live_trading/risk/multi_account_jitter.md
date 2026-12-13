# CB70 — Multi-Account Entry-Time Jitter

## Why this exists

Per CB70 batch (memory: `project_cb70_multi_account_dispersion.md`):
- 4× simultaneous fills across CFT accounts produce **9.4% alpha haircut**
  (ETH 11.6% / SOL 9.5% / BTC 5.6%)
- Hard prerequisite for Account #2 buy — without jitter, the second account
  doesn't add 100% of expected alpha
- Cause: identical signals → identical entry timing → market impact stacks
  on the same liquidity → worse fills

## What this does

Each Hetzner / VPS instance sleeps a deterministic offset before submitting
**ENTRY orders only**. Exits, stop-loss replacements, and emergency closes
are NOT jittered — only entries are alpha-sensitive to fill clustering.

## Configuration

Set these env vars on each Hetzner / VPS instance:

```bash
# PREFERRED: integer-based, GUARANTEED 1.0s spacing
export ACCOUNT_INDEX=1   # account #1
export ACCOUNT_INDEX=2   # account #2
export ACCOUNT_INDEX=3   # account #3
export ACCOUNT_INDEX=4   # account #4

# FALLBACK (hash-based; collisions possible — see below):
export ACCOUNT_ID=cft_account_1
```

If both unset → jitter disabled (single-account mode, backwards compatible).

## Resolution precedence

1. `ACCOUNT_INDEX` (int 1-N) → `(index - 1) * 1.0s`
   - GUARANTEES 1.0s spacing for sequentially-numbered accounts
   - Modulo 5 wraps if you ever exceed 5 accounts (slot reuse)
2. `ACCOUNT_ID` (string) → `hash % 5 * 1.0s + sub-second tiebreaker`
   - Hash collisions possible: smoke test confirmed 3 of 4 names like
     `cft_account_{1..4}` land in same slot. Sub-second tiebreaker prevents
     identical jitters but spacing is NOT guaranteed ≥0.9s.
3. Both empty/None → `0.0s` (no sleep, single-account mode)

## Where it's wired

- Module: `live_trading/risk/multi_account_jitter.py`
- Bybit executor: `bybit_executor.py:place_market_order(is_entry=True)`
- Binance executor: `binance_executor.py:place_market_order(is_entry=True)`
- Caller (entries only): `engine/main_loop.py:746` calls
  `place_market_order(..., is_entry=True)` for entry orders
- All other order paths (exits, stop replacements, force-close) call
  `place_market_order(...)` without `is_entry` → no jitter

## Smoke test

`live_trading/tests/test_multi_account_jitter.py` — 7 tests, all pass:
1. Determinism (identical jitter on repeat call)
2. ACCOUNT_INDEX guaranteed 1.0s spacing for indices 1-4
3. ACCOUNT_INDEX precedence over ACCOUNT_ID
4. ACCOUNT_ID hash fallback (4 distinct values via sub-second tiebreaker)
5. Empty inputs → 0.0s
6. `apply_jitter()` actually sleeps the expected duration
7. 4-account simulated entry submission spaced ≥1.0s apart

Run:
```bash
cd C:\Users\user\MoneyGlich\DevAntsa-Lab
conda run -n tflow python -m DevAntsa_Lab.live_trading.tests.test_multi_account_jitter
```

## Production deploy procedure

For each new Hetzner / VPS instance:

1. Edit `/root/trading/.env` (or systemd service file) and add:
   ```
   ACCOUNT_INDEX=N        # 1, 2, 3, 4, or 5 — unique per machine
   ```
2. Restart `devantsa-loop` service.
3. Verify in logs: first entry should show
   `CB70 jitter: index=N reason=entry sleep=X.XXXs`.
4. After 10 entries on each account, compare entry timestamps in
   `trades.csv` across machines — the sub-second portion should differ
   by ≥1.0s for any two co-firing entries.

## Cost of jitter

- Per entry: 0-4 seconds added latency before order submission.
- On 4h-bar trading: negligible vs. typical alpha decay window.
- Exits NOT jittered — TP / SL / trailing are time-sensitive, kept fast.

## What this does NOT solve

- Shared liquidity at the SAME exchange — accounts on different machines
  hitting the same Bybit orderbook still consume the same liquidity,
  just sequentially instead of simultaneously. This converts simultaneous
  market impact (4× quantity hits at once → big slippage) into sequential
  market impact (4× separate fills → smaller per-fill slippage, but
  later fills get worse prices than earlier ones).
- For 5+ accounts: slot reuse (`(index - 1) % 5`) means accounts 1 and 6
  share slot 0. Acceptable for 4-5 account pool; expand `DEFAULT_MAX_SLOTS`
  in `multi_account_jitter.py` if scaling beyond.

## Related memory

- `project_cb70_multi_account_dispersion.md` — original 9.4% haircut finding
- `project_phased_roadmap.md` — Phase 2 multi-account scaling track
