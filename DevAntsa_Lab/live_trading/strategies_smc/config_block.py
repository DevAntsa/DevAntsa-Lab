"""
Config block for SMC Pullback Continuation v1 — paste into config.py.

Mirror BE28 pattern: each cell has its own enable flag + sizing flag.
Default ALL OFF.

Revised phase schedule (LM 2026-05-07):
  Phase 1 — Bull SOL only @ 0.35% per trade (30 days)
  Phase 2 gate — full v15+SMC Monte Carlo (1000 paths × 5yr forward) must pass
  Phase 2 — All 3 cells @ 0.30% per trade (30 days)
  Phase 3 — All 3 cells @ 0.40% per trade (after 30d Phase 2 clean)
  Phase 4 — All 3 cells @ 0.50% per trade (final operating size)
"""

# ============================================================
# SMC Pullback Continuation v1 — VB09-corrected 8-filter version
# Validated 2026-05-07. Default OFF.
# Sharpe estimates (post-fee, post-slippage, post-VB09 correction):
#   Bull SOL: 5.06 FULL / 5.68 OOS
#   Bear ETH: 3.57 FULL / 3.15 OOS
#   Bull BTC: 3.44 FULL / 3.37 OOS
# Stack p99 MC DD at 0.5% per trade: -3.56% (well within CFT 12%)
# Combined v15+SMC at 0.5% per trade: ~-12% to -13.5% (BORDERLINE)
#
# REVISED PHASE SCHEDULE (LM 2026-05-07):
#   Phase 1 — Bull SOL ONLY @ 0.35% per trade (matches default below)
#   Pre-Phase-2 gate: full v15+SMC Monte Carlo run (1000 paths × 5yr forward) MUST PASS
#   Phase 2 — All 3 cells @ 0.30% per trade (ramp DOWN from Phase 1 SOL to control aggregate)
#   Phase 3 — All 3 cells @ 0.40% per trade (after 30d Phase 2 clean)
#   Phase 4 — All 3 cells @ 0.50% per trade (after 30d Phase 3 clean, final operating size)
# ============================================================

# Master enable (sub-cells gated by individual flags below)
SMC_PULLBACK_V1_ENABLED = False

# Bull SOL >=5 cell  -- Phase 1 default sizing (0.35%)
SMC_BULL_SOL_ENABLED = False
SMC_BULL_SOL_RISK_PCT = 0.0035  # Phase 1 = 0.35% (Bull SOL only). Phase 2 lowers all cells to 0.0030.
SMC_BULL_SOL_RUBRIC_THRESHOLD = 5

# Bear ETH >=5 cell  -- Phase 2+ sizing (0.30% start)
SMC_BEAR_ETH_ENABLED = False
SMC_BEAR_ETH_RISK_PCT = 0.0030  # Phase 2 entry size = 0.30%. Stays 0.30 until Phase 3 ramp.
SMC_BEAR_ETH_RUBRIC_THRESHOLD = 5

# Bull BTC >=4 cell  -- Phase 2+ sizing (0.30% start)
SMC_BULL_BTC_ENABLED = False
SMC_BULL_BTC_RISK_PCT = 0.0030  # Phase 2 entry size = 0.30%. Stays 0.30 until Phase 3 ramp.
SMC_BULL_BTC_RUBRIC_THRESHOLD = 4

# Universal SMC params
SMC_IMPULSE_WINDOW = 3
SMC_IMPULSE_ATR_MULT = 1.5
SMC_STRONG_IMPULSE_ATR_MULT = 2.5
SMC_ENTRY_WINDOW = 12
SMC_FRESHNESS_BARS = 18
SMC_STOP_BUFFER = 0.002
SMC_HOLDING_MAX_BARS_1H = 36

# Per-cell tripwires (post-deploy monitoring)
SMC_TRIPWIRE_30D_MIN_TRADES = 5  # if fewer than this in 30d, fire rate too low — investigate
SMC_TRIPWIRE_30D_MIN_AVG_R = 0.30  # if AvgR drops below this, alert
SMC_TRIPWIRE_30D_MAX_DD_R = -3.0  # if 30d cumulative R drops below -3R, alert
