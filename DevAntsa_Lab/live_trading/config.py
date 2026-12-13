"""
Live Trading Configuration -- Portfolio v12 (10 strategies, 3 regimes)
======================================================================
Bull (4): DonchianModern (BTC), EhlersInstantTrend (SOL), VolumeWeightedTSMOM (SOL),
          FundingMomentumLong (ETH, alt-data)
Sideways (3): CrossAssetBTCSignal (SOL-4h), DailyCCI (SOL-D), EMABounce (ETH)
Bear (3): ExitMicroTune (ETH), BCDExitTune (SOL), PanicSweepOpt (BTC)
"""

import os
from pathlib import Path

_BASE_DIR = Path(__file__).resolve().parent

# ---------------------------------------------------------------------------
# Global Risk Scale (portfolio-level dampener for CFT safety)
# Applied to ALL risk calculations. 0.85 = 15% haircut.
# ---------------------------------------------------------------------------
GLOBAL_RISK_SCALE = 0.40  # 2026-08-08 2nd de-risk cut (world-events survival, DD ~9.2pct). Was 0.43 (07-09 derisk), 0.85 orig. Revert: config.py.pre_dd_cut2_2026-08-08

# Per-strategy risk scale multipliers (applied on top of GLOBAL_RISK_SCALE)
# CrossAssetBTCSignal gets 0.65x because SOL is volatile and it's multi-signal
# DailyCCI gets 2.0x surgical boost: 100% WR, 12 trades, zero DD overlap (backtest validated)
STRATEGY_RISK_SCALE = {
    "CrossAssetBTCSignal": 0.65,
    "DailyCCI": 2.00,
}

# ---------------------------------------------------------------------------
# Regime Allocation (40/35/25 -- three regimes)
# Bull and sideways produce returns; bear hedges drawdowns.
# ---------------------------------------------------------------------------
REGIME_ALLOCATION = {
    "bull": 0.40,
    "sideways": 0.35,
    "bear": 0.25,
}

# ---------------------------------------------------------------------------
# Concurrent Position Limits (4 bull + 3 sideways + 3 bear = 10 max)
# ---------------------------------------------------------------------------
MAX_POSITIONS_PER_REGIME = {
    "bull": 4,
    "sideways": 3,
    "bear": 3,
}
MAX_TOTAL_POSITIONS = 10

# v15 expansion (per-asset subclass split — one strategy_name per asset):
#   Bull: v12 (4) + CB49_v14_{BTC,ETH,SOL} (3) + CB_S7_v2_{BTC,ETH} (2) = 9 max
#   Sideways: v12 (3) + CB_S6_{BTC,ETH,SOL} (3) + CB_S5_ENS_{BTC,ETH,SOL} (3)
#             + CB97_v2_{ETH,SOL} (2) = 11 max
#   Bear: v12 (3) unchanged
# Practical concurrent count is well below max (low cross-slot correlation).
# MAX_TOTAL caps the realistic stack — v15 backtest avg concurrent ≈ 5-7.
MAX_POSITIONS_PER_REGIME_V15 = {
    "bull": 9,       # was 4 (+CB49_v14×3, +CB-S7-v2×2)
    "sideways": 11,  # was 3 (+CB-S6×3, +CB-S5-ENS×3, +CB97-v2×2)
    "bear": 3,       # unchanged
}
MAX_TOTAL_POSITIONS_V15 = 20  # realistic max ≈ 7-10 concurrent in 5y backtest

# ---------------------------------------------------------------------------
# Risk Per Trade -- 0.5% global default (prop firm conservative)
# v11 strategies carry per-signal risk in Signal.metadata["risk_pct"].
# This is the fallback if metadata doesn't specify risk.
# ---------------------------------------------------------------------------
RISK_PER_TRADE = 0.005

# Per-strategy risk overrides (fallback values -- actual risk comes from
# Signal.metadata["risk_pct"] for multi-signal strategies)
STRATEGY_RISK_OVERRIDES = {
    # Bull (4)
    "DonchianModern":      0.011,   # BTC-4h, S=1.35
    "EhlersInstantTrend":  0.020,   # SOL-4h, S=1.86, Ehlers DSP crossover
    "VolumeWeightedTSMOM": 0.015,   # SOL-4h, S=1.84, volume-weighted momentum
    "FundingMomentumLong": 0.015,   # ETH-4h, S=1.32, alt-data funding rate
    # Sideways (3)
    "CrossAssetBTCSignal": 0.020,   # SOL-4h, 4 signals (2.0/1.0/0.5/0.5%) + BTC cross-asset
    "DailyCCI":            0.020,   # SOL-D, S=1.38
    "EMABounce":           0.010,   # ETH-4h, S=0.95
    # Bear (3)
    "ExitMicroTune":       0.012,   # ETH-4h, 4 signals (quality-stratified)
    "BCDExitTune":         0.012,   # SOL-4h, 4 signals (type-stratified)
    "PanicSweepOpt":       0.020,   # BTC-4h, S=1.17
}

# ---------------------------------------------------------------------------
# Daily Risk Limits (Prop Firm -- Crypto Fund Trader)
# ---------------------------------------------------------------------------
DAILY_DD_LIMIT_FIRM = 0.05
DAILY_DD_LIMIT_PERSONAL = 0.03
TOTAL_DD_LIMIT_FIRM = 0.10
TOTAL_DD_LIMIT_PERSONAL = 0.10

DD_ACTION_REVIEW = 0.01        # -1.0% -> review which regime is losing
DD_ACTION_REDUCE = 0.012       # -1.2% -> reduce to 1 position per regime

# ---------------------------------------------------------------------------
# Graduated Daily Close-All (Backtest-proven: 14-config sweep 2026-03-18)
# Instead of closing everything at one threshold, surgically remove worst losers
# as daily DD deepens. Preserves winners while cutting bleeders.
# Result: S=2.33 (+0.10), +870% (+62%), DD=-10.01% (-2.55%), worst day -4.81%
# Only 17 graduated + 11 close-all events in 5 years.
# ---------------------------------------------------------------------------
GRADUATED_CLOSE_TIER1 = 0.015  # -1.5% daily -> close worst losing position
GRADUATED_CLOSE_TIER2 = 0.020  # -2.0% daily -> close next worst losing position
GRADUATED_CLOSE_ALL = 0.025    # -2.5% daily -> close ALL + halt entries

# ---------------------------------------------------------------------------
# DD-Modulated Feedback Control (Hsieh & Barmish 2017)
# Smoothly reduces risk as drawdown deepens instead of hard kills.
# Formula: risk_scale = max(floor, 1 - (dd / dd_max)^power)
# At DD=0%: full risk. At -5%: 75%. At -8%: 36%. At -9.5%: ~10%.
# Backtest validated: DD -12.56% -> -9.35% (CFT safe). Sharpe 2.23 -> 2.11.
# Enable for CFT challenge, disable after funded for max returns.
# ---------------------------------------------------------------------------
DD_MOD_ENABLED = True           # Toggle for CFT mode
DD_MOD_MAX = 0.12               # CFT limit with 12% Max DD add-on
DD_MOD_POWER = 2.0              # Quadratic scaling (smooth)
DD_MOD_FLOOR = 0.10             # Never go below 10% of normal risk

# ---------------------------------------------------------------------------
# CB57/CB60 Thu-NY Risk Scaler (gauntlet-passed 2026-05-04)
# Boost entry risk on Thursday NY-session bars (16:00 + 20:00 UTC).
# CB57 isolation: Thu-NY = highest-quality DoW x session cell in 5yr backtest
#   (80 trades, 72.5% WR, avg $4,528, 6/6 yrs positive, 6/9 strategies confirm).
# CB60 bar-level v12 gauntlet vs production baseline:
#   Sharpe 2.232 -> 2.271 (+0.039)
#   Return +808.2% -> +935.9% (+127.7pp)
#   Max DD -12.56% -> -13.07% (-0.51pp)
#   Worst single day -5.03%   IDENTICAL to baseline (Thu-NY days never the worst)
#   Worst single week -6.60%  IDENTICAL to baseline
#   Profit factor 1.76 -> 1.80
# Strict v13 Pareto PASS. Simulator audit clean (simulator_audit_2026-05-04.md).
# Default OFF — flip to True at Phase 1.5 trigger (Phase 1's 8% target hit).
# ---------------------------------------------------------------------------
CB57_ENABLED = False            # Flip to True at Phase 1.5 trigger
CB57_SCALER = 1.3               # T1 = 1.3x (validated). T2 stretch = 1.5 (also passes).
CB57_HOURS_UTC = (16, 20)       # 4h-aligned NY-session bars

# ---------------------------------------------------------------------------
# CB89 IV/RV Volatility-Surface Scaler (gauntlet-passed retro 2026-05-06, CB94)
# Deribit DVOL vs BTC realized vol ratio. Two regimes:
#   IV/RV >= HIGH → boost mean-rev strategies (CrossAssetBTC, DailyCCI,
#                   EMABounce, BCDExitTune) × 1.20
#   IV/RV <= LOW  → suppress LONG entries × 0.70 (any strategy)
# Mechanism: high IV/RV = options market overpaying for vol that mean-reverts
#            (favors mean-rev edge); low IV/RV = options underpricing tail risk
#            (LONGs exposed to gap-down).
# CB89 backtest T3 combined: Sharpe Δ +0.033, Return +18.33pp, DD 0pp.
# Stacks orthogonally with CB57 (different cells: time-of-week vs vol-surface).
# Default OFF — flip to True at Phase 1.5 trigger alongside CB57.
# ---------------------------------------------------------------------------
CB89_ENABLED = False            # Flip to True at Phase 1.5 trigger
CB89_IVRV_HIGH = 1.52           # p90 of historical IV/RV — boost mean-rev above
CB89_IVRV_LOW = 0.91            # p10 of historical IV/RV — suppress LONGs below
CB89_BOOST_MEAN_REV = 1.20      # Mean-rev boost in high IV/RV regime
CB89_SUPPRESS_LONG = 0.70       # LONG suppression in low IV/RV regime

# ---------------------------------------------------------------------------
# BE28 ETH On-Chain Distribution → ExitMicroTune Sizing-Scaler
# (Path 3 of BE28 orthogonalization arc, validated 2026-05-07)
# ---------------------------------------------------------------------------
# Mechanism: when 6-metric on-chain composite Z (active addresses, tx count,
# hash-rate, mempool, tx-fees, DEX volume) MINUS BTC price Z >= +3.0σ
# (network FOMO regime, distribution-to-retail signal), scale ExitMicroTune
# ETH bear entries by 1.5×.
# Cell window: BE28 active day OR ±1 day (covers 14.5% of EMT trades).
# Validation: cell-scaler gauntlet ALL 3 RULES PASS:
#   Rule 0 (cell-size ≤25%):    PASS at 14.54%
#   Rule 0.5 (sign-stability):  PASS at 80% consistency
#   Rule 2 (year-stability):    5/6 yrs positive (2025 marginal -$734)
# Performance lift: Sharpe 1.030 → 1.157 (+0.127), Return +$56,585 (+18.4%).
# IN-CELL trade quality: avg $3,429 vs OUT-CELL $1,003 = 3.4× P&L per trade,
#                         WR 78.8% vs 59.3% = +19.5pp.
# Default OFF — flip to True after Day 28 of v15 monitoring window passes clean
# (target trigger date 2026-06-04 per loop-manager spec).
# ---------------------------------------------------------------------------
BE28_ETH_SCALER_ENABLED = True          # FLIPPED 2026-05-07 — risk-taker mode, defenses in place
BE28_ETH_SCALER_MULT = 1.5              # Cell-active boost multiplier
BE28_ETH_SCALER_THRESHOLD = 3.0         # ENS_DIV ≥ +3.0σ activates cell
BE28_ETH_SCALER_WINDOW_DAYS = 1         # ±1 day from active-trigger day
# Strategy this scaler boosts (must match exactly the strategy_name in signals)
BE28_ETH_SCALER_TARGET_STRATEGY = 'ExitMicroTune'
BE28_ETH_SCALER_TARGET_ASSET = 'ETHUSDT'

# ===========================================================================
# v15 PORTFOLIO UPGRADE — 5 new slots (CB_VPORT validated 2026-05-06)
# ===========================================================================
# CB_VPORT validation gauntlet 8/9 PASS at portfolio level (1 benign G7 fail):
#   v12 baseline:  Sharpe 2.23, Return +808%, Max DD -12.56%, 1,030 trades
#   v15 standard:  Sharpe 3.03, Return +1083%, Max DD -11.00%, 1,570 trades
#   Δ: +0.80 Sharpe, +275pp Return, +1.56pp DD better
#   WF retention 134% (train 3.00 → test 4.03 — strengthens OOS)
#   MC CFT-breach rate 88.1% (was 94.7%); MC DD p99 -53.69% (was -64.93%)
#   6/6 calendar years positive, 0/6 yearly CFT-12% breaches (worst -10.27%)
#
# All 5 default OFF. Flag-flip pattern matches CB57/CB89.
# Deploy sequencing post-funded: CB49_v14 first, then CB97-v2, CB-S6, CB-S7-v2,
# CB-S5-ENS last (most novel). Each slot starts at half-risk for first 4 weeks.
# ===========================================================================

# ===========================================================================
# v15 INITIAL DEPLOY = 50% SIZING (per R&D precision-review hand-off 2026-05-06)
# ---------------------------------------------------------------------------
# Finding #5 (CRITICAL): backtest tracked equity from realized P&L only —
# unrealized intra-trade DD invisible. Worst-realized 2021 DD was -10.27%
# vs CFT 12% limit (1.7pp buffer). With 3-5pp unrealized swings, 2021-style
# regime MAY BREACH 12% in production.
#
# Mitigation: deploy at 50% of "intended" risk-pcts. Ramp to full sizing
# only after F2 full bar-by-bar simulator confirms safety, OR after 90 days
# of live confirms unrealized DD stays below CFT limits.
#
# Each slot's _RISK_PCT_FULL = the validated full-sizing target
# Each slot's _RISK_PCT     = the deploy-day value (currently halved)
# When ramping to full: set _RISK_PCT = _RISK_PCT_FULL.
# ---------------------------------------------------------------------------
# v15 RAMP PROTOCOL — when to flip from 50% sizing to full sizing
# ---------------------------------------------------------------------------
# Initial state (current): _RISK_PCT = _RISK_PCT_FULL × 0.5
#
# RAMP TRIGGER A — F2 simulator confirmation:
#   F2 = bar-by-bar unrealized-DD-aware simulator (R&D R&D queue item).
#   When F2 confirms 2021-style year stays under -8% portfolio DD with
#   realistic unrealized swings, ramp is justified. Likely Q3 2026.
#
# RAMP TRIGGER B — 90 days live confirmation:
#   90 calendar days of live v15 trading with NO month showing portfolio
#   DD breach below -8%. Live data closes the gap that F2 simulator estimates.
#
# RAMP TRIGGER C — partial ramp (per-slot, faster path):
#   If a single slot fires ≥ expected count for first 30 days AND its
#   realized DD contribution is < 50% of backtest expectation, that
#   individual slot can ramp to 100% sizing while others stay at 50%.
#   Tracked via `risk/v15_tripwires.py`.
#
# RAMP ACTION:
#   Per-slot:    set CB_*_RISK_PCT = CB_*_RISK_PCT_FULL in this file
#   Whole portfolio: set all 5 _RISK_PCT = _RISK_PCT_FULL simultaneously
#   Restart loop. No code changes elsewhere — sizing flows through
#   STRATEGY_RISK_OVERRIDES auto-update at module load.
#
# RAMP HALT:
#   If any month during ramp shows portfolio DD ≥ -8%, immediately revert:
#     cp config.py.pre_v15_flip config.py
#   This restores 50% sizing AND disables all v15 flags. v12 baseline
#   resumes within seconds.
#
# DEFENSE-IN-DEPTH (always active, ramp-independent):
#   - DD-Mod feedback control (auto-scales risk down progressively above -8% DD)
#   - Graduated daily close-all (1.5% / 2.0% / 2.5%)
#   - Kill switch (3% daily / 7% total → permanent halt)
#   - Per-asset exposure caps (SOL 8%, BTC 5%, ETH 6%)
#   - MAX_AGGREGATE_EXPOSURE_PCT (15% v12 / 18% v15)
# ===========================================================================

# --- Slot #11: CB49_v14 RegimeRiderPyramid (Bull, BTC/ETH/SOL) -------------
# Recovery-zone breakout with regime-rider pyramid (validated April 2026).
# 2-unit pyramid at funded start (DD -6.7%, Sharpe 2.4-4.6× baseline).
# Saved at: G:\Algo Trading RBI\all_time_bests\CB49_v14_RegimeRiderPyramid_AMPLIFIED\
CB49_V14_ENABLED = True          # v15 LIVE 2026-05-07 — pyramid built + 9/9 tests PASS
CB49_V14_RISK_PCT_FULL = 0.025   # validated v14 source: 2.5% per first unit
CB49_V14_RISK_PCT = 0.0125       # 50% sizing initial deploy (1.25% per first unit)
CB49_V14_PYRAMID_UNITS = 2       # 2-unit pyramid (DD -6.7% backtest; v14 supports 3 = -10.9%)
CB49_V14_PYRAMID_TRIGGER_R = 1.0 # Add unit when r_mult > +1R favorable
CB49_V14_PYRAMID_SIZE_FRAC = 0.5 # Pyramid units are HALF size of unit 1
CB49_V14_MAX_HOLD = 500          # v14 regime-rider 500 bars (~83 days, regime-exit-driven)
CB49_V14_COOLDOWN = 0            # v14: zero cooldown (continuous re-entry)
CB49_V14_CONTINUOUS_ENTRY = True # v14: fire on every bar in zone (not just transition)
CB49_V14_STOP_ATR_MULT = 2.5     # v14 validated
CB49_V14_TRAIL_ATR_MULT = 3.5    # v14 validated (regime-rider wide trail)
CB49_V14_BE_R = 0.8              # break-even at 0.8R
CB49_V14_REGIME_EXIT_BUFFER = 0.03  # exit if MC_DIST < MC_LOW - 0.03 (regime ended)
CB49_V14_MC_LOW = -0.05
CB49_V14_MC_HIGH = 0.10
CB49_V14_VOL_MIN = 1.20
CB49_V14_FNG_LOW = 40
CB49_V14_FNG_HIGH = 70
CB49_V14_ASSETS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]

# --- Slot #12: CB-S6 Vol-Spike Absorption (Sideways, BTC/ETH/SOL) ----------
# Direction-faded mean-reversion at BTC 24h-return Z ≥ 3σ (S4 variant).
# Standalone gauntlet 8/9 (DD failure resolved at risk-pct 0.9%).
# Sharpe 2.08, WR 46.9%, WF retention 451%.
CB_S6_ENABLED = False             # v15 LIVE 2026-05-06 — 50% sizing initial deploy
CB_S6_RISK_PCT_FULL = 0.009      # validated target
CB_S6_RISK_PCT = 0.0045          # 50% sizing initial deploy
CB_S6_Z_THRESHOLD = 3.0          # 3σ BTC 24h-return (S4 variant)
CB_S6_DIRECTION_MODE = "both"    # fade UP shorts, fade DOWN longs
CB_S6_MAX_HOLD = 18              # 18 4h bars = 3 days
CB_S6_COOLDOWN = 6               # 6 4h bars = 24h cooldown
CB_S6_STOP_ATR_MULT = 2.0
CB_S6_TRAIL_ATR_MULT = 2.0
CB_S6_BE_R = 0.8
CB_S6_ASSETS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]

# --- Slot #13: CB-S5-ENS-mean (Sideways, BTC/ETH/SOL) ----------------------
# 6-metric on-chain ensemble divergence (active-addresses + tx-count +
# hash-rate + mempool + tx-fees + DEX-volume) Z vs BTC price Z.
# Inverted-direction (SHORT on positive divergence = retail FOMO).
# Sharpe 5.58, DD -1.65%, WR 84.6% — best edge in pipeline.
# Daily metrics → 4h trade grid via 1-bar shift.
# 6-metric ensemble is OPTIMAL — 8-metric variant fails (4.21 Sharpe), see CB-S5-ENSv3.
# 3-month paper-trade caveat for post-hoc direction flip (mid-batch).
CB_S5_ENS_ENABLED = True         # v15 LIVE 2026-05-06 — 50% sizing initial deploy
CB_S5_ENS_RISK_PCT_FULL = 0.010  # validated target (R&D revised down from 0.012)
CB_S5_ENS_RISK_PCT = 0.005       # 50% sizing initial deploy
CB_S5_ENS_Z_WINDOW = 30          # 30-day rolling Z baseline
CB_S5_ENS_THRESHOLD = 3.0        # |composite divergence| must exceed 3.0
CB_S5_ENS_MAX_HOLD = 30          # 30 4h bars = 5 days
CB_S5_ENS_COOLDOWN = 12          # 12 4h bars = 48h cooldown
CB_S5_ENS_STOP_ATR_MULT = 2.0
CB_S5_ENS_TRAIL_ATR_MULT = 2.0
CB_S5_ENS_BE_R = 0.8
CB_S5_ENS_METRICS = ["aa", "tx_count", "hash_rate", "mempool", "tx_fees", "dex_total"]
CB_S5_ENS_ASSETS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]

# --- Slot #14: CB-S7-v2 Funding Persistence R4 (Bull, BTC/ETH) -------------
# Sustained funding skew (ETH+BTC funding > threshold for N bars) + vol-gate.
# Standalone strategy, NOT a scaler (different from CB87 which was a scaler).
# Sharpe 2.00, DD -4.4%, H gate cleaned (worst×avg-win 1.06).
# 3-month paper-trade caveat for post-hoc direction flip + H gate refinement.
CB_S7_V2_ENABLED = True          # v15 LIVE 2026-05-06 — 50% sizing initial deploy
CB_S7_V2_RISK_PCT_FULL = 0.008   # validated target (R&D doc: 0.8% for H gate)
CB_S7_V2_RISK_PCT = 0.004        # 50% sizing initial deploy
CB_S7_V2_FUNDING_THRESHOLD = 0.05  # 0.05% per 8h funding minimum (refined R4)
CB_S7_V2_PERSISTENCE_BARS = 4    # 4 sustained funding prints (8h × 4 = 32h)
CB_S7_V2_VOL_GATE_PCTILE = 0.40  # only fire when ATR percentile > 40th
CB_S7_V2_MAX_HOLD = 24
CB_S7_V2_COOLDOWN = 12
CB_S7_V2_STOP_ATR_MULT = 2.5
CB_S7_V2_TRAIL_ATR_MULT = 2.0
CB_S7_V2_BE_R = 0.8
CB_S7_V2_ASSETS = ["BTCUSDT", "ETHUSDT"]

# --- Slot #15: CB97-v2 Cross-Asset Cascade (Sideways, ETH/SOL) -------------
# Cross-asset momentum cascade with vol-confirmation gate.
# Sharpe 2.54 (+64% over v1), DD -8.9% (-32% better than v1).
# Vol-confirmation gate prevents low-vol false cascades.
CB97_V2_ENABLED = True           # v15 LIVE 2026-05-06 — 25% sizing 2026-05-08 (CB104b post-ETF cascade inversion)
CB97_V2_RISK_PCT_FULL = 0.010    # validated target — held in reserve pending CB104c replacement
CB97_V2_RISK_PCT = 0.0025        # 25% sizing 2026-05-08 (was 0.005 = 50%) — CB104b 12σ post-ETF inversion
CB97_V2_CASCADE_LOOKBACK = 9     # 9 4h bars = 36h (per R&D handoff)
CB97_V2_CASCADE_THRESHOLD = 0.04  # 4% leader return (per R&D handoff)
CB97_V2_VOL_CONFIRM_RATIO = 1.20  # destination asset volume must be > 1.2x avg
CB97_V2_MAX_HOLD = 18
CB97_V2_COOLDOWN = 6
CB97_V2_STOP_ATR_MULT = 2.0
CB97_V2_TRAIL_ATR_MULT = 2.0
CB97_V2_BE_R = 0.8
CB97_V2_ASSETS = ["ETHUSDT", "SOLUSDT"]

# ============================================================
# SMC Pullback Continuation v1 — VB09-corrected 8-filter version
# Validated 2026-05-07. Default OFF.
# Sharpe estimates (post-fee, post-slippage, post-VB09 correction):
#   Bull SOL: 5.06 FULL / 5.68 OOS (96% retention, n=64)
#   Bear ETH: 3.57 FULL / 3.15 OOS (107% retention, n=35)
#   Bull BTC: 3.44 FULL / 3.37 OOS (89% retention, n=96)
# Stack p99 MC DD at 0.5% per trade: -3.56% (well within CFT 12%)
# Combined v15+SMC at 0.5% per trade: ~-12% to -13.5% (BORDERLINE)
#
# COMPRESSED RAMP (LM 2026-05-07, Option B — ~14 days vs original 90):
#   Phase 1 — Bull SOL ONLY @ 0.35% for 10-14 days (catches infrastructure
#             bugs, slippage reality, 1h feed reliability — NOT meant to
#             confirm edge; n≈1 trade in this window is statistical noise)
#   Phase 2 GATE — mandatory v15+SMC bar-level MC sim (1000 paths × 5yr).
#             Runs in parallel during Phase 1. Determines safe Phase 2 sizing.
#   Phase 2 — All 3 cells at MC-recommended sizing (likely 0.50% if MC passes).
#             No intermediate 0.30%/0.40% rungs — those were calendar-based
#             theater (30-day windows have insufficient power to learn anything).
#             Tripwires (30d/90d/180d Sharpe gates) auto-halt on edge collapse
#             regardless of phase. Continuous monitoring is the safety net,
#             NOT incremental sizing steps.
# ============================================================

# Master enable (sub-cells gated by individual flags below)
SMC_PULLBACK_V1_ENABLED = True       # Phase 1 ACTIVATED 2026-05-07

# --- Slot #16: Bull SOL ≥5 × 1h MSS Pullback (Bull, SOL) -------------------
SMC_BULL_SOL_ENABLED = True          # Phase 1 ACTIVATED 2026-05-07; Phase 2 BUMPED 2026-05-08
SMC_BULL_SOL_RISK_PCT = 0.0050       # Phase 2 = 0.50% (was 0.35% Phase 1)
SMC_BULL_SOL_RUBRIC_THRESHOLD = 5

# --- Slot #17: Bear ETH ≥5 × 1h MSS Pullback (Bear, ETH) -------------------
SMC_BEAR_ETH_ENABLED = True          # Phase 2 ACTIVATED 2026-05-08
SMC_BEAR_ETH_RISK_PCT = 0.0050       # Phase 2 = 0.50% (MC gate cleared)
SMC_BEAR_ETH_RUBRIC_THRESHOLD = 5

# --- Slot #18: Bull BTC ≥4 × 1h MSS Pullback (Bull, BTC) -------------------
SMC_BULL_BTC_ENABLED = True          # Phase 2 ACTIVATED 2026-05-08
SMC_BULL_BTC_RISK_PCT = 0.0050       # Phase 2 = 0.50% (MC gate cleared)
SMC_BULL_BTC_RUBRIC_THRESHOLD = 4

# Per-cell tripwires (post-deploy monitoring)
SMC_TRIPWIRE_30D_MIN_TRADES = 3       # if fewer in 30d, fire-rate alert
SMC_TRIPWIRE_30D_MIN_AVG_R = 0.30     # if AvgR drops below, quality alert
SMC_TRIPWIRE_30D_MAX_DD_R = -3.0      # if 30d cumulative R < -3R, cell-level DD alert

# --- v15 Aggregate Portfolio Bumps -----------------------------------------
# 5 new slots may push aggregate exposure above old 15% cap; v15 backtest
# sat at ~15%. Bump to 18% per CB_VPORT outstanding considerations.
# (Old MAX_AGGREGATE_EXPOSURE_PCT = 0.15 — reset below.)
V15_ENABLED_FLAGS = (
    CB49_V14_ENABLED, CB_S6_ENABLED, CB_S5_ENS_ENABLED,
    CB_S7_V2_ENABLED, CB97_V2_ENABLED,
)
V15_ANY_ENABLED = any(V15_ENABLED_FLAGS)

SMC_ENABLED_FLAGS = (
    SMC_BULL_SOL_ENABLED, SMC_BEAR_ETH_ENABLED, SMC_BULL_BTC_ENABLED,
)
SMC_ANY_ENABLED = any(SMC_ENABLED_FLAGS) and SMC_PULLBACK_V1_ENABLED

# --- Per-slot first-month tripwires (live monitoring) ----------------------
# Expected trade counts per month (from backtest). If live trade count
# diverges > 50% from expectation in first 4 weeks, pause that slot and
# investigate. Per CB_VPORT outstanding considerations.
V15_EXPECTED_TRADES_PER_MONTH = {
    "CB49_v14_RegimeRiderPyramid": 17,
    "CB_S6_VolSpikeAbsorption":     28,
    "CB_S5_ENS_OnChainEnsemble":    12,
    "CB_S7_v2_FundingPersistence":   7,
    "CB97_v2_CrossAssetCascade":    42,
}
V15_TRIPWIRE_DIVERGENCE_PCT = 0.50  # > 50% off backtest = pause + investigate
V15_TRIPWIRE_FIRST_N_DAYS = 28      # First 28 days = monitoring window

# Auto-apply v15 portfolio limits when any v15 slot enabled.
# Pre-existing constants (MAX_POSITIONS_PER_REGIME, MAX_TOTAL_POSITIONS) stay
# untouched at v12 values when all v15 slots OFF — preserves v12 production
# behavior bit-for-bit when no flags flipped.
if V15_ANY_ENABLED:
    MAX_POSITIONS_PER_REGIME = MAX_POSITIONS_PER_REGIME_V15
    MAX_TOTAL_POSITIONS = MAX_TOTAL_POSITIONS_V15

# Extend per-strategy mappings with v15 entries. Defined here (after v15
# constants) rather than inline above so v12 dicts stay untouched when reading
# the file top-to-bottom for v12-only diffs.
STRATEGY_RISK_OVERRIDES.update({
    "CB49_v14_RegimeRiderPyramid":  CB49_V14_RISK_PCT,
    "CB_S6_VolSpikeAbsorption":      CB_S6_RISK_PCT,
    "CB_S5_ENS_OnChainEnsemble":     CB_S5_ENS_RISK_PCT,
    "CB_S7_v2_FundingPersistence":   CB_S7_V2_RISK_PCT,
    "CB97_v2_CrossAssetCascade":     CB97_V2_RISK_PCT,
})

# NOTE: STRATEGY_ASSETS, STRATEGY_TIMEFRAMES, BACKTEST_MAX_DD, and
# STRATEGY_LEVERAGE_CAPS v15 entries are appended at end of this file
# (those dicts are defined further down in the v12 block).

# ---------------------------------------------------------------------------
# Adaptive Leverage Phases (equity-based)
# ---------------------------------------------------------------------------
LEVERAGE_PHASES = [
    # (equity_ratio_min, equity_ratio_max, leverage, risk_per_trade)
    (0.00, 0.95, 1.0, 0.0025),   # SURVIVAL (<95%)
    (0.95, 1.00, 1.5, 0.004),    # RECOVERY (95-100%)
    (1.00, 1.05, 2.0, 0.005),    # BUILDING (100-105%)  <- start here
    (1.05, 1.10, 2.5, 0.0065),   # ACCELERATING (105-110%)
    (1.10, 9.99, 1.5, 0.004),    # PROTECTING (>110%)
]

DEFAULT_LEVERAGE = 2.0

# Bear strategies: phase multiplier applied to risk.
BEAR_PHASE_RISK_MULTIPLIER = {
    "SURVIVAL":      0.35,
    "RECOVERY":      0.50,
    "BUILDING":      1.0,
    "ACCELERATING":  1.0,
    "PROTECTING":    0.75,
}

# ---------------------------------------------------------------------------
# Per-Strategy Leverage Caps (DD-Budget Optimized)
# Formula: max_prop_leverage = floor(DD_BUDGET / (backtest_DD * GLOBAL_RISK_SCALE), 0.25)
# DD_BUDGET = 7% personal limit. Only strategies with backtest DD < 4% get >1x.
# Effective max DD at cap: strategy_DD * risk_scale * leverage < 7%
# ---------------------------------------------------------------------------
STRATEGY_LEVERAGE_CAPS = {
    # Bull (4)
    "DonchianModern":      {"prop": 1.0, "funded": 1.5, "personal": 2.0},  # DD=5.60%*0.85=4.76%@1x
    "EhlersInstantTrend":  {"prop": 1.0, "funded": 1.5, "personal": 2.0},  # DD=5.99%*0.85=5.09%@1x
    "VolumeWeightedTSMOM": {"prop": 1.0, "funded": 1.5, "personal": 2.0},  # DD=8.00%*0.85=6.80%@1x
    "FundingMomentumLong": {"prop": 1.5, "funded": 2.0, "personal": 2.5},  # DD=3.01%*0.85*1.5=3.84%
    # Sideways (3) -- low DD = leverage opportunity
    "CrossAssetBTCSignal": {"prop": 1.5, "funded": 2.0, "personal": 2.5},  # DD=3.90%*0.85*1.5=4.97%
    "DailyCCI":            {"prop": 1.5, "funded": 2.0, "personal": 2.5},  # DD=3.70%*0.85*1.5=4.72%
    "EMABounce":           {"prop": 1.0, "funded": 1.5, "personal": 2.0},  # DD=6.31%*0.85=5.36%@1x
    # Bear (3)
    "ExitMicroTune":       {"prop": 1.0, "funded": 1.5, "personal": 2.0},  # DD=6.53%*0.85=5.55%@1x
    "BCDExitTune":         {"prop": 1.0, "funded": 1.5, "personal": 2.0},  # DD=5.00%*0.85=4.25%@1x
    "PanicSweepOpt":       {"prop": 1.0, "funded": 1.5, "personal": 2.0},  # DD=5.08%*0.85=4.32%@1x
}

# ---------------------------------------------------------------------------
# Strategy -> Asset Mapping (Portfolio v11)
# ---------------------------------------------------------------------------
STRATEGY_ASSETS = {
    # Bull (4)
    "DonchianModern":      ["BTCUSDT"],    # BTC-4h
    "EhlersInstantTrend":  ["SOLUSDT"],    # SOL-4h
    "VolumeWeightedTSMOM": ["SOLUSDT"],    # SOL-4h
    "FundingMomentumLong": ["ETHUSDT"],    # ETH-4h (alt-data: Bybit funding rate)
    # Sideways (3)
    "CrossAssetBTCSignal": ["SOLUSDT"],    # SOL-4h (also fetches BTCUSDT for cross-asset)
    "DailyCCI":            ["SOLUSDT"],    # SOL-D
    "EMABounce":           ["ETHUSDT"],    # ETH-4h
    # Bear (3)
    "ExitMicroTune":       ["ETHUSDT"],    # ETH-4h
    "BCDExitTune":         ["SOLUSDT"],    # SOL-4h
    "PanicSweepOpt":       ["BTCUSDT"],    # BTC-4h
}

# Timeframe per strategy (kline interval string)
STRATEGY_TIMEFRAMES = {
    # Bull (4)
    "DonchianModern":      "240",    # 4h
    "EhlersInstantTrend":  "240",    # 4h
    "VolumeWeightedTSMOM": "240",    # 4h
    "FundingMomentumLong": "240",    # 4h (funding checked via API, candles for indicators)
    # Sideways (3)
    "CrossAssetBTCSignal": "240",    # 4h
    "DailyCCI":            "D",      # daily
    "EMABounce":           "240",    # 4h
    # Bear (3)
    "ExitMicroTune":       "240",    # 4h
    "BCDExitTune":         "240",    # 4h
    "PanicSweepOpt":       "240",    # 4h
}

# ---------------------------------------------------------------------------
# Signal Priority -- Bull > Sideways > Bear on same asset
# ---------------------------------------------------------------------------
REGIME_PRIORITY = {"bull": 0, "sideways": 1, "bear": 2}

# ---------------------------------------------------------------------------
# Kill Switch Rules
# ---------------------------------------------------------------------------
KILL_SWITCH = {
    "daily_dd_pct": 0.03,
    "total_dd_pct": 0.07,
    "weekly_dd_pct": 0.15,
    # MONITORING ONLY (downgraded 2026-05-04): warning logged when below threshold,
    # but does NOT trigger hard kill in risk_manager.evaluate_kill_switch. The hard
    # kill cut a winning Thu-NY BTC entry (+$1,492 unrealized) because regime
    # drawdowns mechanically drop rolling Sharpe. Total DD 7% remains the real safety.
    "min_sharpe_after_n_trades": 0.5,
    "min_trades_for_sharpe": 20,
    "max_dd_vs_backtest_ratio": 1.5,
    "max_consecutive_losing_days": 5,
}

# Backtest max DD baselines (5yr-validated, positive decimals)
BACKTEST_MAX_DD = {
    # Bull (4)
    "DonchianModern":      0.0560,  # -5.60% on BTC-4h
    "EhlersInstantTrend":  0.0599,  # -5.99% on SOL-4h
    "VolumeWeightedTSMOM": 0.0800,  # -8.00% on SOL-4h
    "FundingMomentumLong": 0.0301,  # -3.01% on ETH-4h (alt-data)
    # Sideways (3)
    "CrossAssetBTCSignal": 0.0390,  # -3.90% on SOL-4h
    "DailyCCI":            0.0370,  # -3.70% on SOL-D
    "EMABounce":           0.0631,  # -6.31% on ETH-4h
    # Bear (3)
    "ExitMicroTune":       0.0653,  # -6.53% on ETH-4h
    "BCDExitTune":         0.0500,  # -5.00% on SOL-4h (estimated)
    "PanicSweepOpt":       0.0508,  # -5.08% on BTC-4h
}

# ---------------------------------------------------------------------------
# Exchange Selection — "binance" for demo validation, "bybit" for CFT prop firm
# ---------------------------------------------------------------------------
EXCHANGE = "bybit"   # "binance" or "bybit" — BYBIT TEST on personal account

# ---------------------------------------------------------------------------
# Binance Futures Demo Connection
# ---------------------------------------------------------------------------
BINANCE_FUTURES_DEMO = True
BINANCE_BASE_URL = "https://demo-fapi.binance.com"
BINANCE_MARGIN_TYPE = "CROSSED"

# ---------------------------------------------------------------------------
# Bybit V5 Connection (for Crypto Fund Trader prop firm)
# ---------------------------------------------------------------------------
BYBIT_TESTNET = False
BYBIT_BASE_URL = "https://api-demo.bybit.com"  # CFT demo trading account
BYBIT_MARGIN_TYPE = "CROSSED"
BYBIT_ACCOUNT_TYPE = "UNIFIED"  # "UNIFIED" for Unified Trading Account, "CONTRACT" for standard

# ---------------------------------------------------------------------------
# Portfolio-Level Safety (CFT Foolproofing)
# ---------------------------------------------------------------------------
# Max risk exposure per asset as fraction of equity.
# SOL has 5 strategies (EhlersInstantTrend, VolumeWeightedTSMOM,
#   CrossAssetBTCSignal, DailyCCI, BCDExitTune). Cap prevents concentrated SOL blowup.
MAX_ASSET_EXPOSURE_PCT = {
    "SOLUSDT": 0.08,   # 8% of equity max across all SOL strategies (6 strats now)
    "BTCUSDT": 0.05,   # 5% of equity max across all BTC strategies
    "ETHUSDT": 0.06,   # 6% of equity max across all ETH strategies (3: FundingMomentum+EMABounce+ExitMicroTune)
}
MAX_ASSET_EXPOSURE_DEFAULT = 0.05  # fallback for unlisted assets

# Per-strategy single-trade notional cap (fraction of equity).
# Default for any strategy NOT in this dict = 1.0 (no cap). Only add a strategy
# here if it has an empirically demonstrated tight-stop high-notional failure mode.
# Set 2026-05-13 after BCDExitTune Apr 20 trade hit 72% notional ($144K / $200K),
# took a $3,388 loss on a $1.96 adverse move. Cap to 30% would have reduced it to ~$1,409.
STRATEGY_NOTIONAL_CAPS = {
    "BCDExitTune": 0.30,
}

# Telegram alert filter — selectively mute noisy notifications during drawdown.
# Defaults preserve full alert behavior. Set False to mute that category.
# Critical alerts (halt, dd_warning, system_error, outlier_loss) should stay True.
# Set 2026-05-13 — user requested weekly-digest mode to reduce drawdown-anxiety
# emotional load. System self-protects via DD-Mod + tripwires + kill switch.
NOTIFICATION_LEVELS = {
    "entry":            False,   # mute — per-trade entries
    "exit":             False,   # mute — per-trade exits
    "partial_exit":     False,   # mute — partial closes
    "pyramid":          False,   # mute — pyramid adds
    "trail":            False,   # mute — trailing-stop adjustments
    "emergency":        True,    # KEEP — emergency signals
    "regime_change":    True,    # KEEP — regime transitions
    "summary_daily":    False,   # mute — replaced by weekly
    "summary_weekly":   True,    # KEEP — Sunday digest
    "halt":             True,    # KEEP — kill switch / halt
    "dd_warning":       True,    # KEEP — DD breach
    "system_error":     True,    # KEEP — service / executor errors
    "reconcile":        True,    # KEEP — orphan / mismatch (usually means bug)
    "fng_threshold":    True,    # KEEP — FNG crossings (account-buy trigger)
    "outlier_loss":     True,    # KEEP — single-trade loss > 2% account
    "entry_rejected":   True,    # KEEP — silent-failure detector
}

# Max aggregate notional (all positions combined) as fraction of equity.
# At 8 positions with avg 1% risk, aggregate ~8% notional is normal.
# This caps extreme scenarios where multiple high-risk signals fire together.
# v12 baseline: 15%. v15 (5 new slots) backtest sits at ~15% aggregate; bump
# to 18% per CB_VPORT outstanding considerations (auto-applied if any v15 slot
# is enabled).
MAX_AGGREGATE_EXPOSURE_PCT_V12 = 0.15
MAX_AGGREGATE_EXPOSURE_PCT_V15 = 0.18
MAX_AGGREGATE_EXPOSURE_PCT = (
    MAX_AGGREGATE_EXPOSURE_PCT_V15 if V15_ANY_ENABLED
    else MAX_AGGREGATE_EXPOSURE_PCT_V12
)

# ---------------------------------------------------------------------------
# Operational
# ---------------------------------------------------------------------------
ACCOUNT_MODE = "prop"  # CFT $200K production. Was "personal" for test account.
LOG_DIR = str(_BASE_DIR / "data" / "logs")
# Per-account override via env (Account #2 systemd service sets these);
# Account #1 (default) uses the canonical paths.
STATE_FILE = os.environ.get("STATE_FILE") or str(_BASE_DIR / "data" / "state.json")
TRADE_LOG_FILE = os.environ.get("TRADE_LOG_FILE") or str(_BASE_DIR / "data" / "trades.csv")

# ===========================================================================
# v15 STRATEGY DICT EXTENSIONS (appended last so v12 dicts are defined first)
# ===========================================================================
  # Per-asset subclass names (live framework rule: one position per
  # strategy_name → multi-asset slots split into one class per asset).
STRATEGY_ASSETS.update({
    # Slot #11 — CB49_v14 RegimeRiderPyramid (3 assets) [pending port]
    "CB49_v14_BTC":    ["BTCUSDT"],
    "CB49_v14_ETH":    ["ETHUSDT"],
    "CB49_v14_SOL":    ["SOLUSDT"],
    # Slot #12 — CB-S6 VolSpikeAbsorption (3 assets) [pending port]
    "CB_S6_BTC":       ["BTCUSDT"],
    "CB_S6_ETH":       ["ETHUSDT"],
    "CB_S6_SOL":       ["SOLUSDT"],
    # Slot #13 — CB-S5-ENS OnChainEnsemble (3 assets) [PORTED]
    "CB_S5_ENS_BTC":   ["BTCUSDT"],
    "CB_S5_ENS_ETH":   ["ETHUSDT"],
    "CB_S5_ENS_SOL":   ["SOLUSDT"],
    # Slot #14 — CB-S7-v2 FundingPersistence (2 assets) [pending port]
    "CB_S7_v2_BTC":    ["BTCUSDT"],
    "CB_S7_v2_ETH":    ["ETHUSDT"],
    # Slot #15 — CB97-v2 CrossAssetCascade (ETH→SOL only, per R&D handoff)
    "CB97_v2_SOL":     ["SOLUSDT"],
})

STRATEGY_TIMEFRAMES.update({
    "CB49_v14_BTC":    "240",
    "CB49_v14_ETH":    "240",
    "CB49_v14_SOL":    "240",
    "CB_S6_BTC":       "240",
    "CB_S6_ETH":       "240",
    "CB_S6_SOL":       "240",
    "CB_S5_ENS_BTC":   "240",
    "CB_S5_ENS_ETH":   "240",
    "CB_S5_ENS_SOL":   "240",
    "CB_S7_v2_BTC":    "240",
    "CB_S7_v2_ETH":    "240",
    "CB97_v2_SOL":     "240",
})

# Risk-pct per asset subclass (each shares the slot's RISK_PCT).
STRATEGY_RISK_OVERRIDES.update({
    "CB49_v14_BTC":    CB49_V14_RISK_PCT,
    "CB49_v14_ETH":    CB49_V14_RISK_PCT,
    "CB49_v14_SOL":    CB49_V14_RISK_PCT,
    "CB_S6_BTC":       CB_S6_RISK_PCT,
    "CB_S6_ETH":       CB_S6_RISK_PCT,
    "CB_S6_SOL":       CB_S6_RISK_PCT,
    "CB_S5_ENS_BTC":   CB_S5_ENS_RISK_PCT,
    "CB_S5_ENS_ETH":   CB_S5_ENS_RISK_PCT,
    "CB_S5_ENS_SOL":   CB_S5_ENS_RISK_PCT,
    "CB_S7_v2_BTC":    CB_S7_V2_RISK_PCT,
    "CB_S7_v2_ETH":    CB_S7_V2_RISK_PCT,
    "CB97_v2_SOL":     CB97_V2_RISK_PCT,
})

# Backtest DD baselines (per slot, applied to all asset subclasses).
BACKTEST_MAX_DD.update({
    "CB49_v14_BTC":    0.0670,  # -6.7% at 2-unit pyramid (full sizing); 50% sizing ~ -3.4%
    "CB49_v14_ETH":    0.0670,
    "CB49_v14_SOL":    0.0670,
    "CB_S6_BTC":       0.1400,
    "CB_S6_ETH":       0.1400,
    "CB_S6_SOL":       0.1400,
    "CB_S5_ENS_BTC":   0.0165,
    "CB_S5_ENS_ETH":   0.0165,
    "CB_S5_ENS_SOL":   0.0165,
    "CB_S7_v2_BTC":    0.0440,
    "CB_S7_v2_ETH":    0.0440,
    "CB97_v2_SOL":     0.0890,
})

# Conservative leverage caps — prop=1.0× for first-month live behavior.
_V15_LEVERAGE_CAP = {"prop": 1.0, "funded": 1.5, "personal": 2.0}
STRATEGY_LEVERAGE_CAPS.update({
    "CB49_v14_BTC":    _V15_LEVERAGE_CAP,
    "CB49_v14_ETH":    _V15_LEVERAGE_CAP,
    "CB49_v14_SOL":    _V15_LEVERAGE_CAP,
    "CB_S6_BTC":       _V15_LEVERAGE_CAP,
    "CB_S6_ETH":       _V15_LEVERAGE_CAP,
    "CB_S6_SOL":       _V15_LEVERAGE_CAP,
    "CB_S5_ENS_BTC":   _V15_LEVERAGE_CAP,
    "CB_S5_ENS_ETH":   _V15_LEVERAGE_CAP,
    "CB_S5_ENS_SOL":   _V15_LEVERAGE_CAP,
    "CB_S7_v2_BTC":    _V15_LEVERAGE_CAP,
    "CB_S7_v2_ETH":    _V15_LEVERAGE_CAP,
    "CB97_v2_SOL":     _V15_LEVERAGE_CAP,
})
