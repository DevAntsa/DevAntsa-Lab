# RBI Full Portfolio -- 3-Regime System

**Pipeline:** RBI (Research-Backtest-Iterate)
**Target:** Crypto Fund Trader 2-phase evaluation (8% then 4% profit, 10% total DD, 5% daily DD, Bybit 0.05% taker)
**Data:** BTC/ETH/SOL 4-hour OHLCV, Jan 2021 - Feb 2026 (5 years)
**Total R&D:** 76 batches, 229 strategies tested, ~1,540 optimization iterations + 876 grid sweep combos

---

## Portfolio Summary

| Regime | # Strats | Assets | Direction | Combined Trades/yr | Combined WR |
|--------|----------|--------|-----------|--------------------:|------------:|
| Bull (LONG) | 2 | SOL, BTC | LONG only | ~78 | ~66% |
| Sideways (Mean-reversion) | 3 | SOL, SOL Daily, ETH | LONG only | ~47 | ~77% |
| Bear (SHORT) | 3 | ETH, SOL, BTC | SHORT only | ~130 | ~72% |
| **TOTAL** | **8** | **3 assets, 2 TFs** | **LONG + SHORT** | **~255** | **~72%** |

---

## BULL PORTFOLIO (LONG-only, trend-following/momentum)

28 batches, 85 strategies, ~580 iterations. Pipeline COMPLETE -- record comp=74.6 held for 7 consecutive batches.

| # | Strategy | Asset | TF | Sharpe | Return | DD | WR | Trades | WF |
|---|----------|-------|----|--------|--------|-----|-----|--------|-----|
| B1 | BB21_S3 ElasticMultiSignal | SOL | 4h | 1.61 | +201.0% | -8.53% | 65.1% | 241 | 85% |
| B2 | BB23_S2 BTCDonchianModern | BTC | 4h | 1.35 | +58.0% | -5.60% | 68.5% | 149 | 103% |

ETH dropped (Keltner S=0.95 too weak for bull regime -- ETH earns its place in bear/sideways). TRIX on SOL rejected as 3rd slot (WF=73% barely robust, Test S=1.10 too low). FRAMA also rejected (WF 61% WEAK).

**Entry types:** EMA(25) pullback + Stochastic dip + Keltner breakout (SOL multi-signal), Donchian 20-bar breakout + ATR expansion filter (BTC).
**Common exit framework:** Three-stage partial cascade (20%@1.5R, 25%@2.5R, 35%@3.5R), adaptive trailing stop, patient loser cuts, break-even at 1.0R, SMA50>SMA200 gate.
**Key finding:** Exit architecture drives 80% of Sharpe. Entry signals saturated by B11. Return scales near-linearly with risk (3%->+614%, 5%->+1,080% SOL) but DD scales too. Supertrend risk tier (B28) useful for DD management if needed.

**Source files:**
- `Claude_RBI_results_bull/strategies/BB21_S3_ElasticMultiSignalPortfolio_RECORD_201.0pct.py`
- `Claude_RBI_results_bull/strategies/BB23_S2_BTCDonchianModern_QUAL_58.0pct.py`

---

## SIDEWAYS PORTFOLIO (LONG-only, mean-reversion)

28 batches, 84 strategies, ~560 iterations + 876 grid sweep combos. ALL-TIME RECORD holder (S=1.92).

| # | Strategy | Asset | TF | Sharpe | Return | DD | WR | Trades | WF |
|---|----------|-------|----|--------|--------|-----|-----|--------|-----|
| S1 | CB24_S2 MultiSignalTieredCCI | SOL | 4h | 1.92 | +135.3% | -3.88% | 81.6% | 147 | 85% |
| S2 | CB28 DailyCCI(8) Sweep | SOL | Daily | 1.38 | +41.3% | -3.70% | 89.2% | 37 | 141% |
| S3 | CB06_S2 MultiExitEMABounce | ETH | 4h | 0.98 | +31.8% | -3.83% | 61.1% | 52 | 122% |

**Entry types:** CCI(20) recovery + Williams %R + ROC percentile (SOL 4h multi-signal), CCI(8) recovery on daily bars (SOL daily), EMA(50) bounce + volume confirmation (ETH).
**Common exit framework:** Hybrid CCI/RSI exits, time-decay trailing stop, three-stage partial cascade (35%@1.5R, 40%@2.5R, 50%@3.5R), dynamic hold extension, break-even at 0.8R, CCI(60) trend filter.
**Key finding:** CCI(20) is the dominant oscillator for crypto mean-reversion. Multi-signal tiered portfolio (B24) adds lower-quality signals at proportionally lower risk.

**Source files:**
- `Claude_RBI_results/strategies/CB24_S2_MultiSignalTieredCCI_RECORD_135.3pct.py`
- `Claude_RBI_results/strategies/CB28_SWEEP_4_DailyCCI.py`
- `Claude_RBI_results/strategies/CB06_S2_MultiExitEMABounce_FAIL_31.8pct.py`

---

## BEAR PORTFOLIO (SHORT-only)

20 batches, 60 strategies, ~400+ iterations + grid sweeps.

| # | Strategy | Asset | TF | Sharpe | Return | DD | WR | Trades | WF |
|---|----------|-------|----|--------|--------|-----|-----|--------|-----|
| R1 | BE19 ExitMicroTune (4-signal) | ETH | 4h | 2.15 | +81.2% | -4.12% | 77.2% | 334 | 112% |
| R2 | BE20 BCDExitTune (4-signal) | SOL | 4h | 1.42 | +50.1% | -3.94% | 68.7% | 227 | 149% |
| R3 | BE11 PanicSweepOpt | BTC | 4h | 1.17 | +45.8% | -5.08% | 70.5% | 88 | 85% |

**Entry types:** AccelBreakdown + LowerHigh + MFI Distribution + RSI Failure Swing (ETH 4-signal), EmaRejection + TSI Decay + ExpandingBody + MicroBreakdown (SOL 4-signal), PanicCascade 3-red-candle panic (BTC single signal).
**Common exit framework:** Ultra-fast partial cascade (0.2R/1.2R/2.0R), three-tier loser cut (bar3/bar6/bar9), SMA200 bear gate, volume 2.0x conviction filter.
**Key finding:** Bear exit asymmetry is EXTREME vs bull -- partials at 0.2R (vs 1.5R), hold 10-11 bars (vs 200), BE at 1.2R (vs 1.0R). Volume 2.0x is non-negotiable for shorts.

**Source files:**
- `Claude_RBI_results_bear/strategies/BE19_PRODUCTION_ETH_S2.16.py`
- `Claude_RBI_results_bear/strategies/BE20_S1_BCDExitTune_QUAL_50.1pct.py`
- `Claude_RBI_results_bear/strategies/BE11_S1_PanicSweepOpt_QUAL_45.8pct.py`

---

## Regime Switching Logic (TO BE IMPLEMENTED)

The 8 strategies run independently. Regime detection determines which set is active:

| Regime | Detection Signal (TBD) | Active Strategies | Direction |
|--------|------------------------|-------------------|-----------|
| Bull | Price > SMA200, uptrend confirmed | B1, B2 | LONG only |
| Sideways | Price near SMA200, range-bound | S1, S2, S3 | LONG only (mean-reversion) |
| Bear | Price < SMA200, downtrend confirmed | R1, R2, R3 | SHORT only |

**Open questions:**
1. Regime detection method -- SMA200 cross? ADX-based? Multi-indicator vote? Hysteresis to avoid whipsaw?
2. Transition handling -- close all positions on regime switch? Gradual scale-down?
3. Overlap period -- can sideways + bull or sideways + bear strategies run simultaneously during transitions?
4. Risk budget allocation across regimes -- equal or regime-weighted?

---

## Portfolio-Level Risk Budget

**CFT Constraints:**
- Max total DD: 10% (personal buffer: 8%)
- Max daily DD: 5%
- Max simultaneous risk: TBD (sum of all position sizes across active strategies)

**Per-strategy risk allocation:**

| Strategy | Risk/Trade | Stop | Cap | Max Concurrent Risk |
|----------|-----------|------|-----|---------------------|
| B1 SOL Bull | 1.2-1.9% | 2.5x ATR | 0.7 | ~3.8% |
| B2 BTC Bull | 1.1% | 2.5x ATR | 0.7 | ~1.1% |
| S1 SOL Sideways | 0.5-2.0% | 1.5x ATR | 0.5 | ~3.5% |
| S2 SOL Daily | 2.0% | 1.5x ATR | 0.5 | ~2.0% |
| S3 ETH Sideways | 1.0% | 1.5x ATR | 0.5 | ~2.0% |
| R1 ETH Bear | 1.2% | 1.2-1.5x ATR | 0.5 | ~4.8% |
| R2 SOL Bear | 0.5-2.0% | 1.3-1.5x ATR | 0.5 | ~5.5% |
| R3 BTC Bear | 2.0% | 1.5x ATR | 0.5 | ~2.0% |

**Note:** Only one regime active at a time, so max concurrent risk is the sum within one regime block, not all 9.

---

## Cross-Regime Correlation Analysis (TODO)

Need to verify:
1. Bull strategies don't overlap with sideways strategies on same candles
2. Bear strategies are truly independent from bull/sideways (different direction, different timing)
3. Transition periods don't cause conflicting signals (e.g., bull LONG + bear SHORT on same asset)
4. Combined DD across all strategies in worst-case scenario stays within CFT 10% limit

---

## Implementation Roadmap (TODO)

### Phase 1: Strategy Integration
- [ ] Copy all 8 production strategy files into Strategies_2/
- [ ] Standardize interface (common base class, unified signal format)
- [ ] Verify each strategy runs independently on fresh data

### Phase 2: Regime Detection
- [ ] Build regime classifier (SMA200 + ADX + trend confirmation)
- [ ] Backtest regime detection accuracy on 5-year data
- [ ] Define transition rules and hysteresis

### Phase 3: Portfolio Orchestrator
- [ ] Build orchestrator that activates/deactivates strategies based on regime
- [ ] Implement portfolio-level risk management (DD throttle, daily DD limit, position aggregation)
- [ ] Handle conflicting signals across strategies

### Phase 4: Live Integration
- [ ] Connect to Bybit via existing exchange manager
- [ ] Paper trade for validation period
- [ ] Go live on CFT evaluation account

---

## Data & Execution

**Data:** `C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data\`
**Execution:** `C:/Users/user/miniconda3/Scripts/conda.exe run -n tflow python "<file>"`
**All source strategies (base path):** `C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\`
