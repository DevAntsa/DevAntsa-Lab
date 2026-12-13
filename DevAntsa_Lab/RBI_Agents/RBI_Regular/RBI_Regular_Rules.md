# RBI Regular Rules - Bull Regime Strategy System

Reference for DevAntsa and Claude Code. Idea creation, review, and deployment.
Last updated: Feb 21, 2026 (Portfolio v10 - DEPLOY 6 unique entries at 78% allocation. TripleMomentum added for SOL diversification).

---

## 1. PROVEN ALPHA (What Works)

### Portfolio v10 (11 strategies, 10 signal families, ALL S>=0.8)

| Slot | Strategy | Asset | Return | Sharpe | DD | Trades | Signal Family | Swept? |
|------|----------|-------|--------|--------|-----|--------|---------------|--------|
| 1 | **B14 DIBreakoutPyramid** | BTC-4h | **+82.1%** | **1.23** | -6.66% | 156 | DI spread + Donchian | Yes (57 BT) |
| 2 | **T09 DirectionalIgnition** | BTC-4h | **+17.0%** | **1.23** | **-2.73%** | 36 | ADX crossover | Yes (294 BT) |
| 3 | **T10 DualROCAlignment** | BTC-1h | **+61.6%** | **1.21** | -6.68% | 72 | ROC alignment | Yes (288 BT) |
| 4 | **B15 DualDonchianBreakout** | BTC-4h | **+60.0%** | **1.14** | -7.67% | 205 | Donchian dual breakout | Yes (93 BT) |
| 5 | **T07 ATRExpansionBreakout** | BTC-4h | **+35.2%** | **1.22** | **-3.55%** | 96 | ATR expansion | Yes (342 BT) |
| 6 | **B15 RelativeBreakout** | BTC-4h | **+48.7%** | **1.00** | -7.08% | 252 | Close/SMA ratio | Yes (90 BT) |
| 7 | **B16 SteepeningSlopeBreakout** | **SOL-4h** | +34.8% | **1.48** | **-3.3%** | 170 | EMA slope steepening | Yes (87 BT) |
| 8 | **B16 VolumePrecursor** | BTC-4h | +35.4% | **1.03** | -6.6% | 337 | OBV breakout near high | Yes (102 BT) |
| 9 | **B16 StructuralReclaim** | BTC-4h | +30.6% | **1.15** | **-3.7%** | 186 | Support flip retest | Yes (114 BT) |
| 10 | **B17 VortexSpread** | **ALL 3** | +65.2% BTC | **avgS=1.155** | -5.1% BTC | ~180 | Vortex spread new high | Yes (96 BT) |
| 11 | **B17 TripleMomentum** | **SOL-4h** | +7.8% | **1.14** | **-1.4%** | 49 | TRIX zero-crossover | Yes (198 BT) |

### Sweep Optimization Results

| Strategy | Sweep BT | Before | After | Key Changes |
|----------|----------|--------|-------|-------------|
| B14 DIBreakoutPyramid | 57 | S=1.05, DD=-10.0% | **S=1.23, DD=-6.66%** | risk 1.0%->0.7%, DI entry 12->18 |
| T09 DirectionalIgnition | 294 | S=1.09, DD=-2.36% | **S=1.23, DD=-2.73%** | adx_thresh 22->25, ema_span 25->21 |
| T10 DualROCAlignment | 288 | S=1.01, DD=-7.45% | **S=1.21, DD=-6.68%** | roc_fast 6->8, stop 2.0->1.5 |
| T07 ATRExpansionBreakout | 342 | S=0.96, DD=-7.48% | **S=1.22, DD=-3.55%** | atr_slow 34->40, vol_mult 1.2->1.5 |
| B15 DualDonchianBreakout | 93 | S=1.04, DD=-9.25% | **S=1.14, DD=-7.67%** | stop 3.0x + EMA 14 |
| B15 RelativeBreakout | 90 | S=0.86, DD=-9.61% | **S=1.00, DD=-7.08%** | risk 0.7% + RS exit threshold 8 |
| B16 SteepeningSlopeBreakout | 87 | S=1.16, DD=-9.2% | **S=1.48, DD=-3.3%** | slope_period 5->3, volume_mult 1.3->2.0, risk 0.7%->0.5% |
| B16 VolumePrecursor | 102 | S=0.94, DD=-14.4% | **S=1.03, DD=-6.6%** | risk 0.7%->0.4%, obv_lookback 15->12, high_low_lookback 25->30 |
| B16 StructuralReclaim | 114 | S=0.90, DD=-6.0% | **S=1.15, DD=-3.7%** | risk 0.7%->0.5%, hh_ll_period 20->30 |
| B17 VortexSpread | 96 | avgS=0.957 | **avgS=1.155, ALL 3 S>1.0** | vi_period 14->21, spread_thresh 0.15->0.10 |
| B17 SlopeDivergence | 159 | avgS=0.798 | **avgS=0.989, BTC S>1.0** | slope_period 3->5, stop_mult 2.0->2.5 |
| B17 AcceleratingSlope | 108 | SOL S=0.97 | **SOL S=1.43, DD=-2.0%** | slope_avg 20->30, vol_mult 2.0->1.8. BUT r=0.846 w/ Steepening |
| B17 TripleMomentum | 117 | SOL S=0.98 | **SOL S=1.14, DD=-1.4%** | vol_mult 2.5->1.5, low_lookback 15->10. r=0.455 (good diversifier) |

### Walk-Forward Validation Summary

| Strategy | OOS (70/30) | WF (9 rolling 1yr) | WFO (2yr+1yr) | Overall |
|----------|-------------|---------------------|---------------|---------|
| T07 ATRExpansionBreakout | BTC MARGINAL | **BTC 7/9 PASS** | **BTC 2/3 PASS** | **PASS** |
| T09 DirectionalIgnition | BTC MARGINAL | BTC 6/9 MARGINAL+ | **BTC 2/3 PASS** | **MARGINAL+** |
| T10 DualROCAlignment | BTC FAIL | BTC 6/9 MARGINAL | BTC 1/3 MARGINAL | **MARGINAL** |
| B14, B15_Dual, B15_RS | -- | -- | -- | NOT VALIDATED |

### What Winners Have in Common

1. **Simple 3-4 condition entries** - breakout/expansion + momentum + trend filter
2. **80-250 trades covers the full sweet spot** - 30-80 for Sharpe focus, 100-180 for return maximization
3. **SMA(200) trend filter mandatory** - every winner has it
4. **Volume LOW or OPTIONAL for BTC** - DI spread, ADX, ATR work better
5. **Signal exits boost Sharpe by 0.1-0.3** - DI contraction, ADX drop, EMA break, Donchian low
6. **0.5-0.7% risk per unit = optimal Sharpe** - 0.5% for SOL, 0.7% for BTC (B14/B16 sweep proven)
7. **DI entry 18 > 12** -- selectivity INCREASES both return AND Sharpe
8. **Multi-exit systems resist sweep optimization** -- 5-7 of 11 axes already near-optimal
9. **Sweep optimization = 0.1-0.3 Sharpe improvement per strategy** -- single-axis then combine top 2-3
10. **Novel indicators = highest B17 hit rate (53%)** -- Vortex, Aroon, Elder Ray, Kaufman efficiency never tried before
11. **Multi-asset consistency = sweep-worthy** -- VortexSpread S>0.87 on ALL 3 assets (best B17 consistency)
12. **Slope strategies on same asset = inherently correlated** -- linreg slope (AcceleratingSlope) vs EMA slope (SteepeningSlopeBreakout) on SOL-4h = r=0.846, 78% entry overlap. Both measure price acceleration. TRIX zero-cross (TripleMomentum) = r=0.455, genuinely different family.

### Sweep Optimization Methodology (Proven: 9 strategies, ~1227 backtests)

1. **Read code** - identify all tunable parameters (typically 8-12 axes)
2. **Single-axis sweep** - test each parameter independently (~4 values x 3 assets per axis)
3. **Identify winners** - rank by avgS (average Sharpe across BTC/ETH/SOL) and BTC Sharpe
4. **Combo sweep** - combine top 2-4 changes (~15 combos x 3 assets = ~45 backtests)
5. **Walk-forward validation** - OOS 70/30, 9 rolling 1yr windows, 3 WFO windows (~120 backtests)
6. **Save best** - portfolio file + notes + results CSV

**Key sweep findings:**
- Risk sizing is the #1 DD lever (DD scales linearly with risk)
- Selectivity often INCREASES return (fewer but better trades)
- Trailing stops HURT Donchian strategies (signal exits handle exits)
- Donchian 20 > 18 (more selective = higher return AND lower DD)
- Stop 3.0x HELPS Donchian strategies (wider stop prevents premature ATR-trail exits)
- Break-even at 1R hurts bull strategies (cuts winners too early)
- ROC(8) > ROC(6) on 1h data -- catches sustained moves not spikes
- Tighter stop (1.5x) helps 1h strategies (opposite of 4h)
- ADX threshold 25 > 22 for BTC -- fewer but higher-conviction entries
- OOS (70/30 split) is unreliable for 1h strategies -- trust WF over OOS
- Ultra-selective volume (2.0x) is the #1 DD fixer -- SteepeningSlopeBreakout DD -9.2% -> -5.3% alone
- slope_period=3 > 5 for 4h EMA slope -- 3-bar diff = ~12h momentum, biggest single-axis B16 gain (+0.163)
- 0.4% risk viable for high-trade-count strategies -- VolumePrecursor 337 trades, 0.4% fixes DD -14.4% -> -6.6%
- Wider structural levels (30-bar > 20-bar) help BTC -- StructuralReclaim BTC S +0.172
- breakdown_window is FRAGILE -- StructuralReclaim: changing from 3 to 2/4/5 kills SOL (-0.5 Sharpe). DO NOT TOUCH
- Dead axes exist -- obv_min_lookback, max_hold had ZERO effect (never trigger). Skip in future sweeps
- Triple combos outperform doubles -- slope3+vol2.0+risk0.005 > any 2-way combo (S=1.478 vs max 1.293)
- **B17 53% hit rate = best ever** -- novel indicators (Vortex, Aroon, Elder Ray, Kaufman) + 0.5% risk + mandatory volume
- **VortexSpread = best multi-asset consistency in B17** -- S>0.87 on ALL 3 assets (BTC 1.23, ETH 1.11, SOL 0.87)
- **SlopeDivergence = SOL-dominant** -- SOL S=1.23 but BTC only 0.64. Dual EMA slope divergence favors faster assets
- **vi_period=21 > 14 for Vortex** -- longer VI period = smoother, ALL 3 assets improve. Biggest single-axis gain (+0.160 avgS)
- **spread_thresh=0.10 > 0.15** -- looser threshold = more entries. Combined with vi_period=21: avgS 0.957->1.155
- **VortexSpread has NO trailing stop by design** -- signal exits (VI crossover + support break) handle everything. Trail HURTS BTC/ETH
- **slope_period=5 > 3 for SlopeDivergence** -- opposite of B16 SteepeningSlopeBreakout where 3>5. Divergence needs slower diff
- **stop_mult=2.5 > 2.0 for SlopeDivergence** -- wider stop + 5-bar slope = BTC crosses S=1.0 (0.835->1.017)
- **Most Vortex axes are dead** -- 6/8 axes baseline-optimal. Only vi_period and spread_thresh matter
- **Combo sweep diminishing returns** -- triple combos often WORSE than doubles (VortexSpread triple avgS=1.093 vs double 1.155)

---

## 2. ANTI-PATTERNS (What Fails)

| Pattern | Result |
|---------|--------|
| BTC on 1h timeframe | 90 ideas, 1 qualifier. Best Sharpe 0.59 vs 1.23 on 4h |
| Mean reversion (RSI<30) | Always fails in crypto |
| Percentile rank thresholds | Compile failures from Grok |
| Mandatory volume > 1.5x on BTC | Kills BTC entries without edge |
| Two SLOW lookbacks together | Signal starvation |
| Full-equity sizing | -45% to -89% DD |
| 5+ entry conditions | Halves returns vs 3 conditions |
| Stochastic/Bollinger walk/divergence | All fail on crypto. BANNED |
| 300+ trades with low return | Churning. Commission eats alpha |
| Closing strength / body dominance | T03 S=0.33, T18 11 trades. Don't use as primary |
| MACD histogram exit | Too sensitive: 231 trades with low Sharpe |
| Break-even at 1R on bull | Cuts winners too early |
| Over-leveraged pyramid (no risk %) | DD=-36% to -85%. Always use risk sizing |
| DI exit 8-10 (tighter) | KILLS return. Hold through DI contractions |
| Keltner 2.0x on 4h | Churning: 338 trades, DD=-16.5% |
| ATR ratio > 1.35x | Signal starvation: 12-34 trades |
| Donchian period > 25 bars | Zero trades on 4h |
| EMA slope alone without breakout | Churning, 324+ trades |
| ATR compression ignition (strict) | Zero trades on 4h (T12 B15) |
| Changing breakdown_window (B16) | Kills SOL (-0.5 Sharpe). Fragile parameter, never touch |
| obv_min_lookback / max_hold axes | Dead axes: ZERO effect. Never trigger in practice |
| RSI overbought continuation (B17) | T03 +59.6% BTC but DD=-32.9%. Riding without stops |
| Hull MA crossover (B17) | SOL +76.9% but DD=-15.2%. Insufficient risk sizing |
| Sequential bar strength (B17) | T13 SOL +119% but DD=-28.4%, only 29 trades. Misleading small sample |
| Deviation/acceleration without stop (B17) | T15 DD=-38.2% SOL. Max pain when over-leveraged |
| VWCP breakout (B17) | T18 BTC -2.3%. Negative return, weak signal |

### Volume Rules

**ALL ASSETS (B17+):** Volume filter **MANDATORY** at 1.5-2.0x rolling 20-bar average.
B17 proven: mandatory volume = 53% hit rate. B16 proven: ultra-selective volume (2.0x) = #1 DD fixer.
Boolean only, never percentile rank.

---

## 3. AGENT CONFIGURATION (Current - Batch 17 SOL ALPHA HUNTER)

### Bull Agent (`rbi_agent_pp_multi_devantsa.py`)

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| TARGET_RETURN | 100 | Aspirational. B14 raw was 92.4% |
| MAX_UNITS | 2 | Proven > 3 for Sharpe in Batch 11 |
| Initial stop | 2.5x ATR | Tighter than 3.0x = higher Sharpe |
| Trail | 1.5R/3R adaptive | Locks profits faster than 2R/4R |
| Risk per unit | **0.5%** (template) | SOL-optimized (B16: 0.5% SOL S=1.48). Was 0.7% |
| MAX_OPTIMIZATION_ITERATIONS | 6 | v6+ degrades. Saves 40% API |
| Commission | 0.001 | Bybit futures ~0.1% per side |
| Composite weights | 50/15/25/10 | Sharpe/Return/DD/WR |
| Data | 4h ONLY (BTC/ETH/SOL) | 4h is non-negotiable for BTC |
| Qualification | Return>0%, Sharpe>0.8, DD>-8%, Trades>=20 | |
| Model | Grok-4-Fast (OpenRouter) | |
| Volume filter | **MANDATORY 1.5-2.0x** | SOL needs volume confirmation |
| Indicator periods | **Shorter: 3-10 bars for SOL** | SOL moves fast, long lookbacks = lag |

### Trade Frequency Targets (5yr, 4h data)

- **BTC-4h:** 30-260 trades (ideal: 80-180 for return, 30-80 for Sharpe)
  B14 has 156 at S=1.23. B15_RS has 252 at S=1.00. High count is FINE if Sharpe holds.
- **SOL/ETH-4h:** 50-300 trades (ideal: 100-200)
- Under 20 = statistically meaningless
- Over 300 = likely churning on 4h

---

## 4. IDEA CREATION RULES

### Batch Composition

- 18 ideas per batch (fills all 18 threads)
- Long only for bull regime
- 4h data ONLY (BTC/ETH/SOL, ~5yr from Jan 2021)
- Full-data approach: entry conditions self-gate during wrong regimes
- **Keep ideas SIMPLE: 1-2 sentences, 3 conditions**
- Pyramid + adaptive trailing stop architecture (all strategies)

### Proven Idea Structure

1. **Expansion/breakout signal** - ATR ratio, Donchian break, HH break, ADX cross, EMA ribbon, DI spread
2. **Momentum confirmation** - ROC > 0, +DI > -DI, EMA slope positive, consecutive closes
3. **Trend filter** - SMA(200) mandatory, stacked EMA or ADX > 25 optional extra
4. **Volume** - OPTIONAL for BTC, recommended for SOL/ETH (1.5x+)

### Mandatory Architecture

All ideas must specify: MAX_UNITS=2, **0.5% risk** (SOL-optimized), 2.5x ATR initial stop, 150 bar max hold, adaptive trail at 1.5R/3R.

### Signal Exits (Critical for Sharpe)

Ideas should include strategy-specific exit conditions, not just rely on trailing stop:
- Indicator reversal (DI contraction, ADX dropping, EMA cross back)
- Price structure break (close below N-bar low, below EMA)
- Momentum death (ROC negative, slope turning, consecutive lower closes)

### Archetype Rotation (max 2 consecutive from same class)

1. Trend Continuation Engines
2. Breakout / Volatility Expansion
3. Volatility Compression -> Expansion
4. Momentum Acceleration / Stacking
5. Regime Switching Models
6. Candlestick Structure / Price Action

### Portfolio Signal Families (9 in portfolio + 5 B17 candidates)

**In Portfolio (9 families, DO NOT DUPLICATE):**

| Family | Portfolio Strategy | Key Signal |
|--------|-------------------|-----------|
| DI spread + Donchian | B14 DIBreakoutPyramid (S=1.23) | DI spread > 18 + D20 |
| ADX crossover | T09 DirectionalIgnition (S=1.23) | ADX crosses 25 + EMA21 |
| ROC alignment (1h) | T10 DualROCAlignment (S=1.21) | ROC8 > ROC17 + EMA stack |
| ATR expansion | T07 ATRExpansionBreakout (S=1.22) | ATR9/ATR40 > 1.5 + D20 |
| Donchian dual breakout | B15 DualDonchianBreakout (S=1.14) | D12 + D20 simultaneous |
| Close/SMA ratio | B15 RelativeBreakout (S=1.00) | Close/SMA50 at new 10-bar high |
| EMA slope steepening | B16 SteepeningSlopeBreakout (S=1.48) | EMA21 slope > 2x avg + vol 2.0x |
| OBV breakout near high | B16 VolumePrecursor (S=1.03) | OBV 12-bar max + price near 30-bar high |
| **Vortex spread** | **B17 VortexSpread (avgS=1.155)** | **VI+ - VI- new 9-bar high + vol 1.5x** |

**B17 Remaining Candidates (not yet in portfolio):**

| Family | B17 Strategy | Best Sharpe | Asset |
|--------|-------------|-------------|-------|
| Dual EMA slope divergence | T14 SlopeDivergence (swept avgS=0.989) | 1.19 SOL | SOL+BTC |
| Elder Ray bull power | T06 BullPowerExpansion | 1.10 | BTC |
| Aroon dominance | T02 AroonDominance | 0.92 | BTC |
| Kaufman efficiency | T07 EfficiencyBreakout | 0.95 | SOL |
| Triple ROC stacking | T08 TripleMomentum | 1.04 | SOL |

---

## 5. REVIEW RULES

### Qualification Gate (Auto-Save)

| Metric | Threshold |
|--------|-----------|
| Return | > 0% |
| Sharpe | > 0.8 |
| Max Drawdown | > -8% |
| Trade Count | >= 20 |

### Winner Quality Tiers

| Tier | Criteria | Action |
|------|----------|--------|
| **A - Deploy** | Positive on 2+ assets, Sharpe > 1.0 on BTC, DD < -7% | Portfolio candidate |
| **B - Sweep** | BTC Sharpe > 0.8, DD between -8% and -11%, return > 50% | Manual sweep optimization |
| **C - Archive** | Sharpe 0.8-1.0, DD < -8%, or < 50 trades | Archive for reference |

### Red Flags

- SOL-only winners (2600% B&H inflates). BTC performance is primary metric.
- 300+ trades on 4h = churning
- Sharpe > 2.0 with < 20 trades = small sample
- DD worse than -7% for portfolio review (-8% auto-save limit still applies)

---

## 6. PORTFOLIO STATUS (v9 - Feb 20, 2026)

### Bull Portfolio (10 strategies, 9 signal families, ALL S>=0.8, ALL SWEPT)

See Section 1 table above.

**v8->v9:** 2 strategies swept from Batch 17 (255 backtests). VortexSpread: ALL 3 assets S>1.0 (first ever). Total sweep backtests: ~1482.
**v7->v8:** 3 strategies swept from Batch 16 (303 backtests). First non-BTC strategy (SteepeningSlopeBreakout SOL S=1.48).
**v6->v7:** T10 DualROCAlignment sweep-optimized (S=1.01->1.21, ~288 BT). All 3 sweepable strategies now optimized.
**v5->v6:** T09 DirectionalIgnition sweep-optimized (S=1.09->1.23, 294 BT).
**v4->v5:** T07 ATRExpansionBreakout sweep-optimized (S=0.96->1.22, 342 BT). All 6 strategies now S>=1.0.
**v3->v4:** T11 DonchianMomentum REMOVED (S=0.98, overlap). Replaced by B15 DualDonchianBreakout (S=1.14) + B15 RelativeBreakout (S=1.00).

### Batch 17 Results (SOL ALPHA HUNTER) - 53% Hit Rate

18 ideas ran, 17 produced results (T10 ConsecutiveHigherLows: no output). **9 qualifiers = 53% hit rate (BEST EVER).**

| Strategy | Best Asset | Return | Sharpe | DD | Trades | Status |
|----------|-----------|--------|--------|-----|--------|--------|
| **T05 VortexSpread** | **ALL 3** | **+65.2% BTC** | **avgS=1.155** | -5.1% BTC | ~180 | **SWEPT -> Portfolio v9** |
| **T06 BullPowerExpansion** | BTC-4h | +31.4% | **1.10** | -6.5% | 243 | Qualifier |
| **T14 SlopeDivergence** | BTC+SOL | +22.5% BTC | **avgS=0.989** | -3.6% BTC | ~140 | **SWEPT (BTC S=1.02)** |
| T09 AcceleratingSlope | SOL-4h | +27.5% | 1.09 | **-4.7%** | 264 | Qualifier |
| T08 TripleMomentum | SOL-4h | +17.2% | 1.04 | **-3.5%** | 52 | Qualifier |
| T07 EfficiencyBreakout | SOL-4h | +19.6% | 0.95 | -3.6% | 101 | Qualifier |
| T11 NarrowExpansion | SOL-4h | +24.6% | 0.95 | -6.7% | 41 | Qualifier |
| T02 AroonDominance | BTC-4h | +24.1% | 0.92 | **-3.6%** | 218 | Qualifier |
| T01 ChaikinSurge | SOL-4h | +25.3% | 0.80 | -6.3% | 280 | Borderline |

**Near-misses (S=0.72-0.77):** T12 PersistenceCluster, T16 MADExpansion, T17 RankBreakout
**Failures (DD or S):** T03 OverboughtContinuation (-32.9% DD), T04 HullMomentum (-15.2% DD), T13 SequentialBarStrength (-28.4% DD), T15 DeviationAcceleration (-38.2% DD), T18 VWCPBreakout (negative return)

**B17 new signal families:** Vortex spread (T05), Elder Ray bull power (T06), Aroon dominance (T02), Kaufman efficiency (T07), triple ROC stacking (T08), dual EMA slope divergence (T14)

**Cross-asset consistency:**
- T05 VortexSpread: BTC S=1.23, ETH S=1.11, SOL S=0.87 -- best multi-asset consistency, SOL DD needs sweep fix
- T06 BullPowerExpansion: BTC S=1.10, ETH S=0.73, SOL S=0.86 -- BTC strong, ETH weak
- T14 SlopeDivergence: SOL S=1.23, ETH S=0.76, BTC S=0.64 -- SOL-dominant, BTC weak

### Monte Carlo Portfolio Risk (5000 sims, Feb 20, 2026)

- Portfolio Return: +46.56% over 5yr, bar-level DD: -3.09% (misleadingly low)
- Trade-level sequential DD: -14.12% (trade ordering matters!)
- **95th worst-case DD: -7.74%** (trade-level shuffling)
- 18.6% chance of breaching -6% CFT limit at full allocation
- **78% allocation guarantees <6% DD at 95th worst-case**
- 65% allocation guarantees <5% DD (conservative)
- BTC concentration: **9/10 strategies** (90%), worst-case correlated drawdown
- Top correlation: DIBreakoutPyramid <-> VortexSpread r=0.829
- Most redundant: DIBreakoutPyramid (dropping it IMPROVES 95th DD by 0.29%)
- **Most valuable: SteepeningSlopeBreakout** (only SOL, dropping worsens 95th DD by 0.78%)
- DualROCAlignment uniquely decorrelated (r=0.03-0.14 with all others, 1h timeframe)
- **Mitigation: 78% allocation OR drop most redundant BTC strategy**
- Script: `monte_carlo_bull_portfolio.py`

### Recommended Deployment: 5 Strategies (Unique Entries, max pairwise r=0.61)

| Deploy | Strategy | Asset | Sharpe | DD | Why unique |
|--------|----------|-------|--------|-----|-----------|
| 1 | **SteepeningSlopeBreakout** | SOL-4h | **1.48** | -3.3% | Only SOL. r<0.12 with everything. Most valuable (MC). |
| 2 | **DualROCAlignment** | BTC-1h | 1.21 | -6.7% | Only 1h. r<0.14 with everything. |
| 3 | **DirectionalIgnition** | BTC-4h | **1.23** | **-2.7%** | Ultra-selective (36 trades). r=0.36-0.60. |
| 4 | **ATRExpansionBreakout** | BTC-4h | 1.22 | -3.6% | Volatility expansion signal. WF validated (7/9). |
| 5 | **DIBreakoutPyramid** | BTC-4h | **1.23** | -6.7% | Highest return (+82.1%). Best cluster A rep. |

**Bench:** StructuralReclaim (1st alt), VortexSpread (r=0.83 w/ #5), DualDonchianBreakout, RelativeBreakout, VolumePrecursor.
**Alt: Swap #5 for VortexSpread** if prefer asset diversification (ALL 3 S>1.0) over raw return.
Full correlation clusters and bench rationale in `portfolio/PORTFOLIO.md`.

### Trade Distribution: Consistency Across 5 Years (Feb 21, 2026)

All 5 deployed strategies fire consistently -- not just in major bull runs. They catch intermediate momentum moves in any uptrend, including bear market relief rallies.

| Strategy | Asset | Trades/yr | Qtrs active | Positive Qtrs | 2022 (Bear) PnL | Max gap (days) |
|----------|-------|-----------|-------------|---------------|-----------------|----------------|
| **SteepenSlope** | SOL-4h | 33 | **95%** (20/21) | **65%** (13/20) | **-0.12%** (15 trades) | 142 |
| **DualROC** | BTC-1h | 14 | 95% (20/21) | 50% (10/20) | **+14.31%** (10 trades) | 155 |
| **DirIgnition** | BTC-4h | 7 | 86% (18/21) | **67%** (12/18) | **+0.45%** (6 trades) | 165 |
| **ATRExpansion** | BTC-4h | 19 | **90%** (19/21) | **68%** (13/19) | **-0.39%** (14 trades) | 167 |
| **DIBreakout** | BTC-4h | 30 | **100%** (21/21) | 57% (12/21) | -1.73% (23 trades) | 88 |

**Yearly PnL (% of $1M portfolio):**

| Strategy | 2021 | 2022 | 2023 | 2024 | 2025 |
|----------|------|------|------|------|------|
| SteepenSlope | +5.78% | **-0.12%** | +4.63% | +3.03% | +4.18% |
| DualROC | +17.41% | **+14.31%** | +19.81% | +13.59% | -5.46% |
| DirIgnition | +3.50% | **+0.45%** | +6.91% | +5.13% | +1.71% |
| ATRExpansion | +2.85% | **-0.39%** | +11.96% | +6.63% | +1.55% |
| DIBreakout | +1.78% | **-1.73%** | +33.24% | +7.48% | +1.87% |

**Key findings:**
- **2022 bear: 4/5 strategies lost <0.5%**. DualROC made +14.3% catching the Oct-Nov rally.
- **2023 was the best year for all 5** (post-bear recovery), but they also earn steadily in "meh" years (2024-2025).
- **SteepenSlope is the steadiest earner** -- positive every year except 2022 (-0.12%), never droughts >142 days.
- **DirIgnition is the most patient** -- 7 trades/year but 67% positive quarters. Sits and waits for quality.
- **DIBreakout is the most active** -- 30 trades/year, every single quarter. Slightly more 2022 exposure (-1.73%).
- **DualROC 2025 underperformance** -- -5.46% in 2025, 30% win rate. Monitor for possible regime shift on 1h.
- Script: `trade_distribution_analysis.py`

### Bear Portfolio (10 strategies, sweep-optimized, avg Sharpe: 1.04)

| Slot | Strategy | Asset | Return | Sharpe | DD |
|------|----------|-------|--------|--------|-----|
| 1 | StructuralFade | ETH-4h | +18.7% | 1.46 | -1.24% |
| 2 | **BearishLowerHigh** | ETH-4h | **+56.7%** | **1.44** | -3.40% |
| 3 | AccelBreakdown | ETH-4h | +69.5% | 1.35 | -4.30% |
| 4 | StructuralBreakdown | ETH-4h | +37.9% | 1.33 | -4.00% |
| 5 | EMARejectionADX | ETH-4h | +13.6% | 1.21 | -1.64% |
| 6 | **PanicAcceleration** | BTC-4h | **+26.6%** | **1.19** | -2.60% |
| 7 | EscalatingPanic | BTC-4h | +23.1% | 1.16 | -2.94% |
| 8 | DualBreakdown | SOL-4h | +18.6% | 0.71 | -7.37% |
| 9 | ExpansionBreakdown | BTC-4h | +13.6% | 0.71 | -2.65% |
| 10 | DualPlunge | SOL-4h | +7.6% | 0.67 | -3.15% |

---

## 7. BATCH HISTORY (Condensed)

| Batch | Focus | Best BTC Result | Key Lesson |
|-------|-------|----------------|------------|
| 1-6 | General, 1h | DualROCAlignment S=1.01 | Only qualifier in 6 batches |
| 7-9 | BTC-1h hunt | S=0.59 (90 ideas, 1 qualifier) | BTC-1h is structurally hostile |
| 10 | BTC-4h pivot | S=1.09, 6 winners | 4h IS the BTC timeframe |
| 11 | MAX_UNITS=2 + 2.5x ATR | S=1.20, 11 winners | MAX_UNITS=2 > 3, DirectionalBreakout |
| 12 | Keltner/ADX fusions | S=1.16 (AccelerationBreakout) | Keltner = tightest DD |
| 13 | Donchian+ADX/DI | S=1.17 (StackedVol), 56% hit rate | Donchian 20>18, signal exits |
| **14** | **Pyramid return maximizer** | **S=1.23 (DIBreakoutPyramid swept)** | **DI>18 selectivity, 0.7% risk** |
| **15** | **New signal hunter** | S=1.14 (DualDonchianBreakout swept) | **2 new strategies swept to portfolio, new Close/SMA family** |
| **16** | **Signal diversification** | S=1.15 (StructuralReclaim swept) | **3 strategies swept (303 BT). 28% hit rate. First SOL strategy (S=1.48).** |
| **17** | **SOL ALPHA HUNTER** | BTC S=1.23 (VortexSpread), SOL S=1.23 (SlopeDivergence) | **53% hit rate (9/17). BEST BATCH EVER. 6 SOL + 3 BTC qualifiers. 2 sweeping.** |

**Cumulative: 90 BTC-1h ideas = 1 qualifier. ~126 BTC-4h ideas = 40+ qualifiers. 11 sweep optimizations = 10 portfolio-grade strategies. ~1482 total sweep backtests.**
