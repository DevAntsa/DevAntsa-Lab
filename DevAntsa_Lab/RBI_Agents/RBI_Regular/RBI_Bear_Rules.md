# RBI Bear Rules - Idea Creation & Strategy Review

Used by DevAntsa and Claude Code for creating BEAR REGIME strategy ideas.

---

## Goal

Profit from bear markets and crashes using SHORT positions on **4h timeframe**.
Short weak rallies and breakdowns in established downtrends.
Prop firm target: 15-25% over 5 years, DD under 8%. Crypto Fund Trader (Bybit API, 5-6% total DD).
**PRIMARY METRIC: Sharpe > 1.5 (portfolio level). Individual bear strategies target Sharpe > 1.0.**

---

## Current Bear Portfolio (9/9 - Diversity-Optimized, avg Sharpe 1.14)

| Slot | Strategy | Archetype | Asset-TF | 5yr Return | Sharpe | Max DD | WF Valid | File |
|------|----------|-----------|----------|-----------|--------|--------|----------|------|
| 1 | **StructuralFade** | RSI fade + structural | **ETH-4h** | **+18.65%** | **1.46** | **-1.24%** | -- | `bear_structural_fade.py` |
| 2 | **BearishLowerHigh** | Lower high + multi-exit | **ETH-4h** | **+56.7%** | **1.444** | **-3.4%** | **ETH PASS (OOS 1.47)** | `bear_bearish_lower_high.py` |
| 3 | **AccelBreakdown** | ROC accel + structural | **ETH-4h** | **+69.5%** | **1.354** | **-4.3%** | -- | `bear_accel_breakdown.py` |
| 4 | **EMARejectionADX** | EMA bounce + ADX | **ETH-4h** | **+13.58%** | **1.21** | **-1.64%** | -- | `bear_ema_rejection_adx.py` |
| 5 | **MFIDistribution** | MFI oversold + breakdown | **ETH-4h** | **+40.4%** | **1.12** | **-4.01%** | **Swept (297 BT)** | `bear_mfi_distribution.py` |
| 6 | **PanicAcceleration** | 3 red + panic vol | **BTC-4h** | **+26.6%** | **1.188** | **-2.6%** | **BTC PASS (9/9 WF+)** | `bear_panic_acceleration.py` |
| 7 | ExpansionBreakdown | ATR expansion | BTC-4h | +15.40% | 0.79 | -2.51% | -- | `bear_expansion_breakdown.py` |
| 8 | DualPlunge | Plunge OR RSI fade | SOL-4h | +7.63% | 0.67 | -3.15% | -- | `bear_dual_plunge.py` |
| 9 | **ExpandingBodyBear** | Expanding red bodies + vol | **SOL-4h** | **+18.4%** | **1.065** | **-2.9%** | **Swept (180 BT)** | `B12_ExpandingBodyBear_SOL4h_Sharpe1.07_DD-2.9pct.py` |

**DROPPED (diversity optimization, Feb 20 2026):**
- ~~StructuralBreakdown~~ S=1.33 -- r=0.879 with BearishLowerHigh (most redundant)
- ~~EscalatingPanic~~ S=1.16 -- r=0.663 with PanicAcceleration (redundant BTC panic)
- ~~DualBreakdown~~ S=0.48 -- 43% WR, 11 max consecutive losses (worst performer)

**Portfolio avg Sharpe: 1.14** (was 1.06 at 12 strats, 1.07 B11, 1.04 B10, 0.83 B7, 0.41 pre-B6). **7/9 strategies S>1.0 (78%).**
**Best:** StructuralFade S=1.46. **Best WF-validated:** BearishLowerHigh ETH OOS S=1.467 (+19% vs train).
**Best diversified:** AccelBreakdown avgS=1.011 (all 3 assets S>0.7).
**Newest:** ExpandingBodyBear SOL +18.4% S=1.065 DD=-2.9% (sweep-optimized from S=0.93, 180 backtests).
**Weakest links:** DualPlunge S=0.67 (kept for SOL diversification), ExpansionBreakdown S=0.79.
**Asset concentration:** ETH 5/9 (56%), BTC 2/9 (22%), SOL 2/9 (22%).
**Worst remaining correlation:** BearishLowerHigh<->AccelBreakdown r=0.69 (different entries: lower high vs ROC acceleration).

### Sweep Optimization Results (Feb 19, 2026)

**Sweep 1:** Manual parameter sweep on top 3 strategies (~225 backtests). All 3 now S>1.0.
| Strategy | Before | After | Key Changes | Biggest Lever |
|----------|--------|-------|-------------|---------------|
| StructuralFade | S=1.09 | **S=1.46** | vol 1.5x->2.0x, trail_r1 1.0R->0.8R | Volume 2.0x (+0.37 Sharpe) |
| EMARejectionADX | S=0.86 | **S=1.21** | RSI 48->45, ADX 20->18, risk 1%->0.7% | RSI<45 (+0.21 Sharpe) |
| EscalatingPanic | S=0.74 | **S=1.16** | stop 2.0x->1.8x, risk 1.5%->1.2%, dynATR trail | Dynamic ATR trail (+0.42 Sharpe) |

**Sweep 2:** Manual parameter sweep on Batch 8 top 2 (309 backtests).
| Strategy | Before | After | Key Changes | Biggest Lever |
|----------|--------|-------|-------------|---------------|
| AccelBreakdown | avgS=0.670 | **avgS=1.011** | stop 1.0->1.2, accel_lb 6->10 | Stop 1.2x ATR (+0.204 avgS) |
| StructuralBreakdown | avgS=0.639 | **avgS=0.692** | trail_m1 1.8->1.5, RSI 48->45 | Trail 1.5x mid (+0.047 avgS, ETH +0.270!) |

**Sweep 3:** Manual parameter sweep on Batch 9 top 2 (372 backtests + walk-forward validation).
| Strategy | Before | After | Key Changes | Biggest Lever |
|----------|--------|-------|-------------|---------------|
| BearishLowerHigh | ETH S=1.343 | **ETH S=1.444** | adx_thresh 18->20, stop_mult 1.8->1.2 | adx_thresh 20 (+0.019 avgS, ETH S +0.101) |
| PanicAcceleration | BTC S=0.927 | **BTC S=1.188** | stop_mult 1.8->2.0, rsi_entry 42->45 | stop_mult 2.0 (+0.184 avgS), rsi_entry 45 (+0.179 avgS) |

**Sweep 3 Walk-Forward Validation:**
| Strategy | Asset | OOS Train S | OOS Test S | Verdict | WF Stability (9 windows) |
|----------|-------|------------|-----------|---------|--------------------------|
| BearishLowerHigh | **ETH** | 1.230 | **1.467 (+19%)** | **STRONG PASS** | 8/9 positive |
| BearishLowerHigh | BTC | 0.814 | -1.041 | FAIL (overfit) | 6/9 positive |
| PanicAcceleration | **BTC** | 1.426 | **0.694 (-51%)** | **PASS** | **9/9 positive** |
| PanicAcceleration | SOL | 0.311 | 1.165 (+274%) | PASS (improves OOS) | 4/9 positive |

**Key Sweep 3 findings:** Multi-exit systems (BearishLowerHigh) resist sweep optimization -- baseline optimal on 8/10 axes. PanicAcceleration had 3 high-impact axes (stop, RSI, vol_avg). Wider stop (2.0x) + looser RSI (45) = BTC synergy. See `SWEEP_OPTIMIZATION_PLAYBOOK.md` for full methodology.

**Sweep 5:** ExpandingBodyBear single-axis (84 backtests) + combo grid (96 backtests) = **180 backtests total**.
| Strategy | Before | After | Key Changes | Biggest Lever |
|----------|--------|-------|-------------|---------------|
| ExpandingBodyBear | SOL S=0.93 DD=-5.2% | **SOL S=1.065 DD=-2.9%** | trail 2.0->1.5, vol_sma 20->25, risk 1.5%->0.7%, atr 14->17 | trail_mult=1.5 (avgS +0.083) |

**Sweep 5 Single-Axis Findings (8 axes, 84 backtests):**
- trail_mult=1.5: avgS +0.083 (ETH S +0.196) -- tighter trail locks profits for candlestick entries
- vol_sma_period=25: avgS +0.090 (SOL S +0.149) -- smoother volume baseline helps SOL
- atr_period=17: SOL S +0.123 -- smoother ATR for volatile SOL
- risk_pct=0.007: DD compression without killing return
- max_hold: **DEAD AXIS** (zero effect, trades exit via trail/reversal)
- breakeven_r=1.5: **CATASTROPHIC** -- delayed breakeven destroys Sharpe
- Wider stops (1.8x, 2.0x): always hurt for candlestick pattern entries
- Wider trails (2.2x, 2.5x): always hurt (opposite of MFI result -- candlestick entries need tighter trails)

**Sweep 5 Combo Grid (32 combos x 3 assets = 96 backtests):**
- 8/32 qualified (DD>-8%, ETH R>5%, T>=20)
- **Winner:** trail=1.5, vol_sma=25, risk=0.007, atr=17
  - BTC: +7.4% S=0.492 DD=-2.0% 62T
  - ETH: +15.2% S=0.880 DD=-6.4% 69T
  - SOL: +18.4% S=1.065 DD=-2.9% 51T (CROSSES S>1.0 THRESHOLD)
- 4-way combo outperforms any 2-way: trail+vol_sma alone = S~0.98, adding risk+atr pushes to S=1.065

### Monte Carlo Portfolio Risk Analysis (5000 simulations, Feb 20, 2026)

**Pre-Pruning (12 strategies, 795 trades):**
- Portfolio Return: **+28.10%** over 5yr ($1M -> $1.281M, $83.3K per strategy)
- Portfolio Max DD: **-1.33%** (bar-level) -- misleadingly low
- 95th worst-case: **-8.06%**, 22.9% CFT breach, 5.4% hard breach
- Safe allocation: **74%** for <6% DD at 95th worst-case

**Correlation Analysis (informed pruning decision):**
| Pair | r | Action |
|------|---|--------|
| BearishLowerHigh <-> StructuralBreakdown | **0.879** | **DROPPED SB** (most redundant) |
| AccelBreakdown <-> StructuralBreakdown | **0.723** | **DROPPED SB** |
| BearishLowerHigh <-> AccelBreakdown | **0.695** | KEPT (different entries) |
| PanicAcceleration <-> EscalatingPanic | **0.663** | **DROPPED EP** (PA has higher S, WF validated) |
| BearishLowerHigh <-> MFIDistribution | **0.552** | KEPT (unique MFI signal) |
| ExpandingBodyBear (max r) | **0.290** | **BEST DIVERSIFIER** (lowest correlation of any strategy) |

**Per-Strategy Risk (12 strategies):**
| Strategy | Trades | WR | AvgWin | AvgLoss | WorstTrade | MaxConsecL |
|----------|--------|-----|--------|---------|------------|------------|
| StructuralFade | 33 | 70% | +1.05% | -0.56% | -1.12% | 2 |
| BearishLowerHigh | 108 | 56% | +1.67% | -0.96% | -2.47% | 3 |
| AccelBreakdown | 121 | 58% | +1.88% | -1.21% | -3.20% | 5 |
| EMARejectionADX | 61 | 56% | +0.59% | -0.24% | -1.01% | 3 |
| MFIDistribution | 49 | 55% | +2.27% | -0.95% | -2.76% | 3 |
| PanicAcceleration | 63 | 57% | +1.23% | -0.66% | -1.83% | 3 |
| ExpansionBreakdown | 40 | 57% | +1.02% | -0.47% | -1.10% | 3 |
| DualPlunge | 40 | 55% | +0.72% | -0.46% | -0.78% | 5 |
| ExpandingBodyBear | 51 | 59% | +1.15% | -0.76% | -2.28% | 4 |

**Post-Pruning (9 strategies):** Re-run Monte Carlo pending. Expected improvement: top 3 correlation pairs broken, avg Sharpe 1.06->1.14.

**Script:** `monte_carlo_bear_portfolio.py`

### Trade Timing Analysis (566 trades, 9 strategies, 5yr -- Feb 20, 2026)

**Crash vs Non-Crash PnL Split: 50/50 (NOT crash-dependent)**
| Period Type | Trades | % of Total | PnL | % of Profit | WR | Avg PnL/Trade |
|-------------|--------|-----------|-----|-------------|-----|---------------|
| **Crash periods (6 events)** | 265 | 47% | +132.4% | 49.6% | 61% | +0.50% |
| **Non-crash periods** | 301 | 53% | +134.5% | 50.4% | 55% | +0.45% |

**Year-over-Year Consistency (every year profitable):**
| Year | Trades | WR | PnL | Note |
|------|--------|----|-----|------|
| 2021 | 60 | 53% | +17.0% | Bull year -- still positive |
| 2022 | 139 | 63% | +80.2% | Bear year -- peak activity |
| 2023 | 76 | 51% | +17.1% | Recovery year -- still positive |
| 2024 | 120 | 55% | +51.2% | Mixed year -- strong |
| 2025 | 144 | 58% | +80.7% | Correction year -- peak return |
| 2026 | 27 | 63% | +20.7% | Q1 only -- on pace |

**Per-Strategy Crash Dependence:**
| Strategy | Crash PnL | Non-Crash PnL | Crash % | Verdict |
|----------|-----------|---------------|---------|---------|
| StructuralFade | +14.1% | +4.6% | 76% | CRASH-HEAVY |
| PanicAcceleration | +17.8% | +8.8% | 67% | CRASH-HEAVY |
| ExpansionBreakdown | +9.1% | +6.3% | 59% | BALANCED |
| BearishLowerHigh | +31.4% | +25.3% | 55% | BALANCED |
| ExpandingBodyBear | +8.7% | +9.7% | 47% | BALANCED |
| MFIDistribution | +16.6% | +23.8% | 41% | BALANCED |
| AccelBreakdown | +27.1% | +42.4% | 39% | SPREAD |
| EMARejectionADX | +5.3% | +8.3% | 39% | SPREAD |
| DualPlunge | +2.4% | +5.2% | 32% | SPREAD |

**Monthly Activity:** 89% of months have trades (54/61). 7 dry months (longest gap: 2 months).
61% winning months (avg +9.4%) vs 39% losing months (avg -2.1%).

**Best non-crash period:** Summer Chop 2024 (BTC 55K-65K) = +42.3% from 48 trades. Strategies found short opportunities in range-bound volatility.

**Per-Strategy Temporal Spread (all 9 active 5-6 of 6 years):**
| Strategy | Trades/yr | Max Gap | Active Yrs |
|----------|-----------|---------|------------|
| AccelBreakdown | 24.4 | 91d | 6/6 |
| BearishLowerHigh | 21.8 | 91d | 6/6 |
| EMARejectionADX | 13.3 | 183d | 5/6 |
| PanicAcceleration | 12.9 | 119d | 6/6 |
| ExpandingBodyBear | 11.1 | 150d | 6/6 |
| MFIDistribution | 10.6 | 105d | 6/6 |
| DualPlunge | 8.6 | 239d | 6/6 |
| ExpansionBreakdown | 8.3 | 256d | 6/6 |
| StructuralFade | 7.3 | 218d | 5/6 |

**Script:** `analyze_bear_trade_timing.py`

### Signal Diversity (9 strategies -- Why They Don't Fire on the Same Candle)
| Strategy | Unique Trigger | When It Fires |
|----------|---------------|---------------|
| StructuralFade | RSI crosses below 50 + 18-bar low break + vol>2x | Smooth momentum shift |
| BearishLowerHigh | Lower high + breakdown below 18-bar low + ADX>20 + multi-exit | Failed rally structure |
| AccelBreakdown | ROC(10) accelerating decline + close < 18-bar low + vol>2x | Momentum acceleration |
| EMARejectionADX | EMA50 proximity touch + rejection + ADX>20 (no vol filter) | Price bounces to EMA50 and rejects |
| MFIDistribution | MFI(17)<26 + close<21-bar low + vol>2x | Volume-weighted selling pressure |
| PanicAcceleration | 3 red candles + vol>2x + RSI<45 + EMA death cross | Panic selling cascade |
| ExpansionBreakdown | ATR > 1.3x avg + momentum collapse | Volatility spike + breakdown |
| DualPlunge | ROC crashes <-3% OR RSI fades below 50 | Momentum plunge or slow fade |
| ExpandingBodyBear | 2 expanding red bodies + vol>2x avg(25) + <SMA200 | Escalating sell conviction with volume confirmation |

---

## What Works (Proven 12 Batches + 5 Sweeps + Monte Carlo + Timing Analysis, 6400+ Backtests)

1. **RSI fade + structural break** -- BEST EVER. StructuralFade ETH **S=1.46** DD=-1.24% (sweep-optimized). RSI crossing below 50 from above + close below N-bar low + volume > 2.0x.
2. **Dual-archetype fusion (OR logic)** -- VALIDATED. ExpansionSequential BTC S=0.97 combines 2 entry paths. More trades without diluting quality.
3. **Momentum plunge + ATR expansion** -- PlungeAcceleration BTC +27.7% S=0.82. ExpansionBreakdown BTC S=0.71.
4. **Sequential candle patterns + rejection** -- SequentialRejection BTC S=0.87. 3 red bars + EMA rejection.
5. **Fading volatility reversal** -- FadingVolatilityReversal BTC S=0.86 DD=-3.48%. ATR contracting = novel pattern.
6. **Reversal exit** -- Close ALL units when price reclaims SMA200. MANDATORY. Single biggest alpha source.
7. **Break-even at 1R** -- Cap trailing stop at entry_price once profit >= 1R. Zero risk on winners. Confirmed Batch 5.
8. **30-60 trades = highest Sharpe zone.** 100+ trades = churning = negative.
9. **1-1.5% risk sizing** -- 1% floor, optimizer pushes to 1.5% when DD < -5%.
10. **Optimized lookbacks (17-24)** -- StructuralFade uses RSI(17), ATR(17), vol avg(24), structural low(18). Slightly larger than default = smoother.
11. **MAX_UNITS=2 > 3 for Sharpe** -- Proven in bull Batch 11. Less pyramiding = tighter DD = higher risk-adjusted returns. Applied to bear Batch 7+.
12. **2.0x ATR initial stop > 2.5x** -- Tighter stop = fewer losers run. Matched StructuralFade's proven parameters.
13. **ADX/DI directional confirmation** -- Bull DirectionalBreakout S=1.20 uses ADX(14)>25 + DI-/DI+. UNTESTED on bear (Batch 7).
14. **No-volume-filter experiment** -- VALIDATED. EMADX S=1.21 uses ADX instead of volume. Both work.
15. **Dual reversal exit (SMA200 + EMA50)** -- EMARejectionADX's multi-exit = 5 conditions. Aggressive exits = high Sharpe.
16. **Volume > 2.0x = highest-leverage single parameter** -- SF sweep: 1.5x->2.0x = +0.37 Sharpe (+34%). Cuts low-quality trades, WR 58%->70%.
17. **Dynamic ATR trail >> fixed trail** -- EP sweep: `trail_mult * atr[-1]` vs `trail_mult * (initial_stop - entry)` = +0.42 Sharpe. Current vol adapts.
18. **RSI < 45 = sharp cliff** -- EMADX sweep: RSI 45=S1.07, 46=S0.92, 48=S0.86. 3-point change = 24% Sharpe swing. Never use > 45.
19. **Stop 1.8x ATR > 2.0x** -- EP sweep: fewer losers run. +0.36 Sharpe.
20. **Trail trigger at 0.8R > 1.0R** -- SF sweep: locks profits faster. +0.07 Sharpe.
21. **Risk 1.0-1.2% is the sweet spot** -- EP sweep: 1.2% balances return vs DD. 1.5% = DD too high. 0.7% = good for tight DD (EMADX).
22. **Stop 1.2x ATR for volatile entries** -- AB sweep: 1.0x->1.2x = +0.204 avgS (+30%). Wider stop survives stop-hunts on volatile breakdown entries. 0.8x = worst (too tight).
23. **Accel lookback 10 > 6** -- AB sweep: +0.090 avgS. Longer ROC comparison = smoother acceleration signal.
24. **Trail_m1 1.5x > 1.8x for structural entries** -- SB sweep: ETH S 1.058->1.328 (+25%). Tighter mid-trail locks profits faster.
25. **ROC acceleration = novel high-alpha entry** -- ROC[-1] < ROC[-N] detects ACCELERATING decline. AccelBreakdown is the best diversified bear strategy (all 3 S>0.7).
26. **Lower high detection** -- high[-1] < max(high[-11:-5]) = market structure confirmation. StructuralBreakdown ETH S=1.328.
27. **Max hold and deep-profit trail are irrelevant** -- Most bear trades exit via trail or reversal. Max hold never triggers.
28. **ADX thresh 20 for multi-exit systems** -- BearishLowerHigh sweep: adx 18->20 = ETH S 1.343->1.444. Higher selectivity gate when multiple exits already handle edge cases.
29. **Stop 2.0x + RSI 45 = BTC panic synergy** -- PanicAcceleration sweep: wider stop lets BTC winners run, looser RSI captures more panic entries. Combined S=0.927->1.188 (+28%).
30. **Multi-exit systems resist sweep optimization** -- BearishLowerHigh baseline optimal on 8/10 axes. 5 exit conditions already handle parameter sensitivity. Only 2 axes showed improvement.
31. **Walk-forward validation catches asset-specific overfit** -- BearishLowerHigh: ETH STRONG PASS (OOS S=1.467 > train 1.230) but BTC FAIL (OOS S=-1.041). Deploy per-asset, not blindly.
32. **Historical DD is misleadingly low** -- Monte Carlo (5000 sims): historical -1.45% but 95th worst-case -8.28%. Trade ordering matters. Historical bar-level DD benefits from temporal spread.
33. **ETH concentration = correlated drawdowns** -- 5/10 strategies on ETH, top 3 ETH pairs r>0.69. When ETH moves against us, 50% of portfolio draws down simultaneously.
34. **Scale allocation to manage tail risk** -- 73% allocation guarantees <6% DD at 95th worst-case. Full allocation = 24.4% chance of breaching -6% CFT limit.
35. **StructuralBreakdown is the most redundant strategy** -- r=0.879 with BearishLowerHigh, r=0.723 with AccelBreakdown. Removing it reduces ETH correlation risk the most.
36. **Slow bleed ROC range = novel SOL signal** -- GradualBleed SOL S=1.03: ROC(24) between -4.5% and -1.0% targets moderate decline (NOT panic). Completely different timing from all existing strategies. RSI 45-65 = NOT oversold (opposite of portfolio norm). SOL-only specialist (BTC -9.7%, ETH -6.7%).
37. **SOL responds to volume-flow indicators** -- OBV (SOL +22.6%), MFI (SOL +11.8%), CompressionFade (SOL +11.0%). SOL has higher retail volume = flow signals carry more information.
38. **Agent re-generates existing strategies** -- B10: 3/6 qualifiers were EscalatingPanic, PanicAcceleration, DualBreakdown variants. Ideas must be MORE SPECIFIC to prevent this. Explicitly ban "3 consecutive red candles" and existing entry patterns.
39. **Fewer entry conditions = more trades = higher return potential** -- GradualBleed had 7 conditions and only 55 trades. B11 should target 4 conditions max for 60-100+ trades on SOL.
40. **MFI < 26 > MFI < 22** -- MFI sweep (297 BT): loosening from 22 to 26 = +4.29% avgR AND +0.137 avgS simultaneously. More entries = more return opportunities without diluting quality. But MFI < 30+ dilutes quality (Sharpe drops).
41. **Wider initial trail (2.2x) helps SOL specifically** -- MFI sweep: trail_m0 1.8->2.2 = SOL +10.4% -> +19.0%. SOL is more volatile, needs room to develop moves before tightening.
42. **Wider mid-trail (2.0x) helps ETH specifically** -- MFI sweep: trail_m1 1.4->2.0 = ETH +26.1% -> +40.4%. ETH winners run further when not cut by tight mid-trail.
43. **Triple combo synergy for MFI** -- MFI26 + trail_m0=2.2 + trail_m1=2.0 = avgR +10.2% AND avgS +0.150 (better than sum of individual changes). Combo improvement: avgR 13.55% -> 23.76%, avgS 0.599 -> 0.749.
44. **MAX_UNITS=1 MANDATORY for some strategies** -- MFI sweep: max_units=2 = SOL -100%, BTC -47%, ETH -45%. Pyramid on shorts can be CATASTROPHIC when all positions reverse together. Test pyramiding carefully.
45. **Many trail/hold parameters are dead axes** -- MFI sweep: trail_m2, trail_r2, low_lookback, max_hold had ZERO effect. Trades rarely reach 2.5R+ profit or 80+ bars. Skip these in future sweeps.
46. **ExpandingRedSequence = novel dual-asset qualifier** -- B11: BTC +21.9% S=0.83 + SOL +19.7% S=0.82. Expanding body candles (each bar body > previous) = escalating conviction. Different from "3 red candles" (no body size requirement).
47. **RegressionAcceleration = ETH specialist** -- B11: ETH +24.2% S=0.95 91 trades. Linear regression slope as trend signal.
48. **SOL needs wider trails than ETH/BTC** -- Confirmed across multiple sweeps. SOL volatility is higher, tighter trails get stopped out prematurely.
49. **Tighter trail (1.5x) for candlestick pattern entries** -- ExpandingBodyBear sweep: trail 2.0->1.5 = avgS +0.083, ETH S +0.196. Candlestick entries (expanding bodies) signal IMMINENT moves -- tighter trail locks profits faster. Opposite of MFI/flow entries that need wider trails.
50. **vol_sma_period=25 helps SOL** -- ExpandingBodyBear sweep: SOL S +0.149. 25-bar volume average = ~4 days on 4h, smooths SOL's spikey volume. Reduces false volume signals.
51. **0.7% risk viable for expanding body strategies** -- ExpandingBodyBear sweep: risk 1.5%->0.7% = DD compression (ETH -12.3%->-6.4%) without destroying return. Works because expanding bodies are high-conviction entries.
52. **ATR(17) > ATR(14) for SOL** -- Confirmed again. ExpandingBodyBear sweep: SOL S +0.123. 17-bar ATR smooths SOL's volatility spikes.
53. **Expanding red bodies = novel high-alpha candlestick signal** -- 2 consecutive red bars where each body > previous = escalating sell conviction. Different from "3 red candles" (no body SIZE requirement). SOL S=1.065 on 4h. Pattern RARELY fires in sideways/bull = natural self-gate.
54. **Candlestick vs flow entry trail rules are OPPOSITE** -- Candlestick entries (ExpandingBody): trail 1.5x best, 2.2x hurts. Flow entries (MFI): trail 2.2x best, 1.5x hurts. Candlestick = immediate momentum, lock fast. Flow = developing move, give room.
55. **B12 = best bear hit rate: 44% all-positive** -- 8/18 strategies positive on ALL 3 assets (was 43% B5, 29% B11). SOL-focused ideas with volume-flow signals produced highest consistency ever.
56. **Bear portfolio is NOT crash-dependent** -- 50/50 PnL split: 49.6% from crashes, 50.4% from non-crash periods. Strategies gather small wins consistently in minor pullbacks, corrections, and range-bound volatility.
57. **Every year profitable over 5yr** -- 2021 +17%, 2022 +80%, 2023 +17%, 2024 +51%, 2025 +81%. Even full bull years (2021, 2023) produce +17%. Self-gating works.
58. **89% of months have at least 1 trade** -- Only 7 dry months in 61 (longest gap: 2 months). 61% winning months (avg +9.4%) vs 39% losing (avg -2.1%). Consistent grind, not feast-or-famine.
59. **Only 2/9 strategies are crash-heavy** -- PanicAcceleration (67% crash PnL) and StructuralFade (76%). The other 7 earn MOST of their PnL outside major crashes. Portfolio diversity ensures crash AND non-crash alpha.
60. **Range-bound markets produce short opportunities** -- Summer Chop 2024 (BTC 55K-65K) = +42.3% from 48 trades = single best non-crash period. Bear strategies find pullbacks within ranges.

## What Fails (BANNED)

1. **Stochastic entries** -- StochasticRejection: all 3 assets negative (Batch 4).
2. **Bollinger Band walk** -- LowerBandWalk: all 3 negative, high churn 107-123 trades (Batch 4).
3. **Failed SMA200 reclaim** -- FailedReclaim: 2/3 negative (Batch 4).
4. **Wide bar without momentum** -- WideBarBreakdown: BTC/ETH negative, high churn (Batch 4).
5. **Divergence entries** -- HiddenDivergence -39% to -58%. ALL divergence fails on crypto.
6. **Cascade/waterfall patterns** -- All negative.
7. **DualROCConvergence** -- 88-117 trades, all negative = churn (Batch 4).
8. **1h timeframe** -- Every 1h short tested NEGATIVE on 5yr.
9. **Volume-only signals** -- Volume is CONFIRMATION, not signal.
10. **SMA > 200** -- Warmup tax wastes early data.
11. **Slow momentum (lookback > 25 bars)** -- False signals.
12. **AcceleratingPlunge / ThrustRejection** -- Signal starvation (1-6 trades). Too selective.
13. **EMA ribbon (8/13/21/34 alignment)** -- StackedDeathFade: 161-186 trades, BTC -27%. Churning.
14. **Wick rejection / volatility fade on 4h** -- 0-7 trades = signal starvation. Too rare on 4h.
15. **7+ entry conditions** -- GradualBleed had 7 conditions = only 55 trades in 5yr. Keep to 4-5 max.

---

## Idea Creation Rules

### Format
- **18 ideas per batch.** All SHORT-ONLY on 4h data.
- **1-2 sentences per idea.** Simple = highest Sharpe.
- **3-5 entry conditions:** Bear gate + structural signal + momentum/volume confirmation.
- **DUAL-ARCHETYPE OK:** Use OR logic to combine 2 proven entry paths in one strategy.

### Mandatory Components
- **PRIMARY BEAR GATE:** Price < SMA(200). Non-negotiable.
- **REVERSAL EXIT:** Close ALL units when price reclaims SMA200. MANDATORY.
- **BREAK-EVEN AT 1R:** Cap trailing stop at entry_price once profit >= 1R.
- **VOLUME CONFIRMATION:** Volume > 1.8-2.5x rolling average. (OPTIONAL in Batch 7 -- some ideas test without volume, using ADX instead.)

### Architecture (Batch 9 - Dual-Stop + ROC-Adaptive Trail)
- **SHORT PYRAMID + DYNAMIC ATR TRAIL + BREAK-EVEN + REVERSAL EXIT**
- MAX_UNITS = **2**, **1.0-1.2% risk** per unit
- `self.sell(size=size)` for entries. NEVER `self.buy()`.
- **DYNAMIC ATR trail**: `trail_mult * self.atr[-1]` (current ATR, NOT fixed entry-time ATR)
- Adaptive trail: **2.0x** ATR at 0R, **1.5x** at **0.8R**, **1.5x** at **2.5R+**
- **ROC-adaptive trail variant** (for acceleration entries): if ROC[-1] > ROC[-10] (recovering) = 1.5x, else 2.0x. Only activates at 1R+.
- Break-even: cap trail at entry_price when profit >= 1R
- Initial stop: **1.2x ATR for acceleration/momentum entries** (AB sweep: +0.204 avgS), **1.8x ATR for structural/fade entries**
- ATR period: **17** (matched StructuralFade)
- Max hold: **150** bars
- Volume: **> 2.0x** avg minimum (sweep: SF S 1.09->1.38)
- RSI entry: **< 45** (sweep: EMADX S 0.86->1.07. Cliff at 45/46)
- ADX: **> 18** (sweep: slightly better than 20)
- Accel lookback: **10** bars (AB sweep: 6->10 = +0.090 avgS)

### Qualification Targets (Batch 8 - raised)

| Metric | Auto-Save | Manual Review |
|--------|-----------|---------------|
| Return % | > 5% | > 10% |
| Sharpe | > 0.80 | > 1.0 |
| Max DD | > -8% | > -5% |
| Trades | >= 20 | 25-60 |

### Agent Config (Batch 9 - Dual-Stop + ROC-Adaptive)
- TARGET_RETURN: **75**
- Commission: **0.001** (1.67x buffer over Bybit taker 0.06%)
- Composite: **60% Sharpe / 15% Return / 15% DD / 10% WR**
- Sharpe floor in optimizer: **0.8**
- Sharpe target in optimizer: **1.5**
- Trade target: **25-60** (ideal: 30-45)
- Break-even stop at 1R: in template code
- MAX_OPTIMIZATION_ITERATIONS: 6
- MAX_UNITS = **2**
- Initial stop: **1.2x ATR** (acceleration/momentum entries) or **1.8x ATR** (structural/fade entries)
- Trail: **DYNAMIC ATR** at 2.0x/1.5x/1.5x at 0R/**0.8R**/2.5R
- **ROC-adaptive trail**: if ROC recovering then 1.5x else 2.0x (at 1R+ only)
- Risk: **1.0-1.2%** per unit
- Volume: **> 2.0x** avg default
- RSI: **< 45** default
- ADX: **> 18** default
- Accel lookback: **10** bars

---

## Proven Winner Templates

### AccelBreakdown (BEST DIVERSIFIED: avgS=1.011, ETH +69.5% S=1.354, DD=-4.3%)
- Signal: SMA200 gate + ROC(10) < -2% + ROC[-1] < ROC[-10] (accelerating decline) + close < 18-bar low + volume > 2.0x avg(20)
- SWEEP OPT: stop 1.0x->1.2x (+0.204 avgS = biggest single lever), accel_lb 6->10 (+0.090 avgS)
- Stop: 1.2x ATR. Trail: ROC-adaptive (if ROC recovering -> 1.5x, else 2.0x). Activates at 1R only.
- ALL 3 S>0.7: BTC +37.4% S=0.957, ETH +69.5% S=1.354, SOL +30.1% S=0.722
- **ONLY bear strategy with all 3 assets S>0.7.** Best diversification ever. Novel acceleration pattern.

### StructuralBreakdown (ETH SPECIALIST: ETH +37.9% S=1.328, DD=-4.0%)
- Signal: SMA200 gate + lower high (high[-1] < max(high[-11:-5])) + close < 18-bar low + RSI(17) < 45 + volume > 2.0x avg(20)
- SWEEP OPT: trail_m1 1.8x->1.5x (+0.047 avgS, ETH S 1.058->1.328 = +25%), RSI 48->45 (marginal)
- Trail: 1.5x at 0.8R (tighter than default). Reversal exit: SMA200 reclaim OR RSI > 55. Stop: 1.8x ATR.
- ETH specialist: ETH S=1.328, BTC S=0.368, SOL S=0.381
- **Lower high detection = market structure confirmation.** Novel entry pattern proven at S>1.3.

### StructuralFade (BEST SHARPE EVER: ETH +18.65%, S=1.46, DD=-1.24%, 33 trades, WR=69.7%)
- Signal: SMA200 gate + RSI(17) faded below 50 from above + close < 18-bar low + volume > **2.0x** avg(24)
- SWEEP OPT: vol 1.5x->2.0x (+0.37 Sharpe, biggest single lever), trail_r1 1.0R->0.8R (+0.07)
- Trail: 2.0x ATR initial, 1.8x at **0.8R**, 1.5x at 2.5R. Break-even at 1R.
- ALL 3 POSITIVE: ETH +18.65% S=1.46, SOL +4.78% S=0.62, BTC +1.42% S=0.21
- **TEMPLATE for Batch 8.** Volume selectivity = highest-leverage single parameter.

### ExpansionSequential (DUAL ARCHETYPE: BTC +26.3%, S=0.97, DD=-5.34%, 56 trades)
- DUAL ENTRY: ATR expansion breakdown OR 3 consecutive red with declining closes
- OR logic combines 2 proven entry paths = more trades without quality loss
- ALL 3 POSITIVE: BTC +26.3% S=0.97, ETH +8.8% S=0.34, SOL +9.0% S=0.34

### SequentialRejection (BTC +15.6%, S=0.87, DD=-2.96%, 51 trades)
- Signal: SMA200 gate + 3 red bars declining + EMA rejection + volume spike
- TIGHT DD (-2.96%) with good Sharpe. ALL 3 POSITIVE.

### FadingVolatilityReversal (BTC +16.4%, S=0.86, DD=-3.48%, 31 trades)
- Signal: SMA200 gate + ATR contracting from high to low (volatility fade) + RSI < 45
- BTC-specialist. Low trade count = highest conviction entries.

### PlungeAcceleration (HIGHEST RETURN: BTC +27.7%, S=0.82, DD=-6.24%)
- Signal: SMA200 gate + ROC(14) plunged from > -2% to < -4% in 5 bars + ATR > avg + volume
- BTC-only winner (ETH is -14.6% = breaks on ETH). 38 trades, 1.5% risk per unit.

### ExpansionBreakdown (BEST ALL-ASSET: BTC +13.60%, S=0.71, DD=-2.65%)
- Signal: SMA200 gate + ATR(14) > 1.3x ATR_SMA(50) + close < 20-bar low + momentum(10) < -0.5*ATR + volume > 2.0x avg
- Reversal exit + 1.5% risk per unit, MAX_UNITS=4
- ALL 3: BTC +13.60%, ETH +3.54%, SOL +5.74%

### EMARejectionFade (Batch 6: ETH +11.02%, S=0.85, DD=-3.33%, 41 trades)
- Signal: SMA200 gate + close rejected from EMA(50) + RSI fade confirmation + volume > 1.8x avg
- EMA(50) acts as dynamic resistance. RSI confirms bearish momentum.
- ALL 3 POSITIVE: ETH +11.02% S=0.85, SOL +2.37% S=0.32, BTC +1.32% S=0.12
- ETH specialist. Tight DD and excellent Sharpe in the sweet spot (41 trades).

### EscalatingPanic (Sweep-Opt: BTC +23.07%, S=1.16, DD=-2.94%, 33 trades, WR=66.7%)
- Signal: SMA(230) gate + 3 red candles + volume > 2.3x + breakdown + RSI<42 + momentum<0 + EMA20<EMA50
- SWEEP OPT: stop 2.0x->1.8x (+0.36 Sharpe), **dynamic ATR trail** (+0.42 Sharpe, biggest lever), risk 1.5%->1.2%
- **DYNAMIC ATR TRAIL is the critical change**: `trail_mult * self.atr[-1]` (current vol) vs fixed entry-time ATR.
- BTC specialist: BTC S=1.16, ETH S=0.17, SOL S=0.30.

### DualPlunge (Batch 6: SOL +7.63%, S=0.67, DD=-3.15%, 40 trades)
- DUAL ENTRY: Momentum plunge (ROC < -3%) OR structural fade (RSI fade + structural break)
- ALL 3 POSITIVE: SOL +7.63% S=0.67, BTC +6.46% S=0.57, ETH +4.83% S=0.32
- BEST DIVERSIFIER in portfolio. All DDs under -4.21%. 40-48 trades in sweet spot.

### EMARejectionADX (Sweep-Opt: ETH +13.58%, S=1.21, DD=-1.64%, 61 trades, WR=55.7%)
- Signal: SMA200 gate + EMA(50) proximity touch (0.5%) + rejection below EMA50 by 0.5%+ + ADX(14) > **18** + DI-(14) > DI+(14) + RSI(17) < **45**. NO VOLUME FILTER. Risk **0.7%**.
- SWEEP OPT: RSI 48->45 (+0.21 Sharpe, sharpest cliff), ADX 20->18 (+0.07), risk 1%->0.7% (tighter DD)
- Multi-exit: SMA200 reclaim OR close > EMA50*1.005 OR ADX < **18** OR RSI > 52 OR +DI > -DI. Aggressive exit = high Sharpe.
- ALL 3 POSITIVE: ETH +13.58% S=1.21, BTC +5.71% S=0.60, SOL +1.04% S=0.12
- **MULTI-EXIT SYSTEM is the key differentiator.** 5 exit conditions = aggressive profit-taking.

### BearishLowerHigh (SWEEP-OPT + WF VALIDATED: ETH +56.7%, S=1.444, DD=-3.4%, WF 8/9)
- Signal: SMA200 gate + lower high (high[-1] < max(high[-11:-5])) + close < 18-bar low + ADX(17) > **20** + RSI(17) < 45 + volume > 2.0x avg(20)
- SWEEP OPT: adx_thresh 18->20 (+0.019 avgS, ETH S +0.101), stop_mult 1.8->1.2 (volatile entry = tighter stop works). Baseline optimal on 8/10 axes.
- Multi-exit: SMA200 reclaim OR close > EMA50*1.005 OR ADX < 18 OR RSI > 52. Stop: **1.2x ATR**.
- WF VALIDATED: ETH OOS S=1.467 (STRONG PASS, +19% vs train). BTC FAIL (OOS S=-1.041). Deploy ETH-4h ONLY.
- Trail: 2.0x/1.8x/1.5x at 0R/0.8R/2.5R. Break-even at 1R. ROC-adaptive at 1R+.
- **Multi-exit system is the key differentiator.** Resists sweep optimization = already near-optimal architecture.

### PanicAcceleration (SWEEP-OPT + WF VALIDATED: BTC +26.6%, S=1.188, DD=-2.6%, WF 9/9)
- Signal: SMA230 gate + 3 consecutive red candles + volume > **2.0x** avg(10) + RSI(17) < **45** + momentum(8) < 0 + EMA20 < EMA50 (death cross)
- SWEEP OPT: stop_mult 1.8->**2.0** (+0.184 avgS, biggest lever), rsi_entry 42->**45** (+0.179 avgS). Wider stop lets BTC winners run, looser RSI captures more panic entries.
- Single reversal exit: SMA230 reclaim only. Stop: **2.0x ATR**. Risk: 1.2%.
- WF VALIDATED: BTC **9/9 windows positive** (avg OPT S=1.255 vs BL S=1.024). SOL OOS improves +274%. All assets DD within -8%.
- Trail: ROC-adaptive (if ROC recovering -> 1.5x, else 2.0x). Activates at 1R only.
- **BTC panic specialist.** Wider stop + looser RSI = proven synergy for volatile crash entries.

### GradualBleed (Batch 10: SOL +25.25%, S=1.03, DD=-3.75%, 55 trades)
- Signal: SMA200 gate + ROC(24) between -4.5% and -1.0% (MODERATE decline, not panic) + ROC[-1] < ROC[-2] (accelerating) + close < EMA(60) + EMA(60) < SMA200 (stacked bear) + ADX(17) > 22 + volume > 2.0x avg(24) + 45 <= RSI(14) <= 65 (NOT oversold)
- Novel: RSI 45-65 targets mid-trend continuation, not panic/oversold entries. Slow bleed = different timing from ALL other portfolio strategies.
- Stop: 2.0x ATR. Trail: 1.0x ATR after break-even (very tight). Risk: 1.5%. MAX_UNITS=2.
- SOL SPECIALIST: SOL +25.25% S=1.03, BTC -9.65% S=-0.45, ETH -6.65% S=-0.31
- **Sweep candidate:** Trail 1.0x may be cutting winners. 7 conditions may be too selective.

### DualBreakdown (Batch 7: SOL +18.60%, S=0.71, DD=-7.37%, 63 trades)
- DUAL ENTRY: Path A: ADX(17)>28 + DI- > DI+ + close < 24-bar low + vol > 2x + close < EMA50. Path B: 3 red candles + vol > 3x + RSI(17) < 42 + close < 18-bar low + close < EMA50.
- ETH +32.01% S=0.92 (HIGHEST ETH BEAR RETURN EVER), SOL +18.60% S=0.71, BTC -1.59%
- 1.8x ATR initial stop (tighter than template). 120-bar max hold. Dual-archetype fusion VALIDATED again.

### ExpandingBodyBear (SWEEP-OPT: SOL +18.4%, S=1.065, DD=-2.9%, 51 trades)
- Signal: SMA200 gate + 2 consecutive red candles with **expanding bodies** (body_n > body_n1 > body_n2) + volume > 2.0x avg(25)
- SWEEP OPT (180 backtests): trail 2.0->1.5 (+0.083 avgS), vol_sma 20->25 (+0.090 avgS), risk 1.5%->0.7% (DD fix), atr 14->17 (SOL smoother)
- Stop: 1.5x ATR(17). Trail: 1.5x ATR after 1R breakeven. Break-even at 1R. Risk: 0.7%. MAX_UNITS=1.
- ALL 3 POSITIVE: SOL +18.4% S=1.065, ETH +15.2% S=0.880, BTC +7.4% S=0.492
- **Novel candlestick signal: expanding body SIZE requirement distinguishes from generic "3 red candles". Naturally selective = 51-69 trades in 5yr. SOL specialist crossing S>1.0 threshold.**

---

## Run Command

```
conda activate tflow
cd DevAntsa_Lab/RBI_Agents/RBI_Regular
python rbi_bear.py
```

## Output Paths

| Path | Purpose |
|------|---------|
| `ideas_bear.txt` | Bear strategy ideas |
| `results_bear/` | Multi-data result CSVs |
| `winners_bear/` | Qualified winning strategies |
| `data/backtest_stats_bear.csv` | Master stats log |
| `portfolio/bear/` | Curated portfolio strategies |

---

## Batch History (Condensed)

**Batch 2 (Feb 19):** 18 ideas. Winners: DecliningSlopeRejection BTC +3.46%, ObvBreakdown SOL +7.80%.

**Batch 3 (Feb 19):** 18 ideas. 3.9x improvement. Winners: ExpansionBreakdown BTC +13.60% (S=0.71), MidlineRejection BTC +12.33%, SequentialBreakdown BTC +9.19%. Key: 1% risk floor, reversal exit, tighter trails.

**Batch 4 (Feb 19):** 18 ideas. Winners: PlungeAcceleration BTC +27.7% S=0.82 (HIGHEST RETURN), ATRExpansionBreakdown BTC +9.1%. All-asset: StructuralRSIFade (BTC+5.6%, ETH+9.6%, SOL+9.7%). Confirmed banned: Stochastic, Bollinger walk, failed reclaim, wide bar.

**Batch 5 (Feb 19):** 14/18 completed. BREAKTHROUGH. Changes: Commission 0.001, composite 60% Sharpe, break-even at 1R, dual-archetype fusion. Results: StructuralFade ETH S=1.09 (FIRST S>1.0), ExpansionSequential BTC S=0.97, SequentialRejection BTC S=0.87, FadingVolatilityReversal BTC S=0.86. 6/14 strategies positive on ALL 3 assets (43% hit rate). StructuralFade saved to portfolio. Dual-archetype validated.

**Batch 6 (Feb 19):** 15/18 completed. PORTFOLIO UPGRADE. Changes: TARGET_RETURN 50, qualify Sharpe 0.50, optimizer Sharpe target 1.2. Results: EMARejectionFade ETH S=0.85, EscalatingPanic BTC S=0.74 +23.87%, DualPlunge SOL S=0.67 ALL 3 positive. 4/15 signal starvation (StructuralFade variants too selective). Fading volatility ideas mostly failed. Slots 1-3 upgraded: portfolio avg Sharpe 0.41 -> 0.77 (1.9x improvement). No strategy beat StructuralFade S=1.09.

**Batch 7 (Feb 19):** 16/18 completed. CROSS-POLLINATION BREAKTHROUGH. Changes: MAX_UNITS=2, initial stop 2.0x ATR, trail 2.0x/1.8x/1.5x at 0R/1R/2.5R, ATR(17), ADX/DI from bull winners, no-volume experiments. Results: **EMARejectionADX ETH S=1.07** (SECOND S>1.0 EVER, ADX replaced volume), **DualReversalFade ETH S=1.02** (skipped -- same candle as StructuralFade), **DualBreakdown ETH +32% S=0.92** (HIGHEST ETH RETURN EVER), **KeltnerBreakdown ETH S=0.83** (all 3 positive). Slots 1+5 upgraded. Portfolio avg Sharpe 0.77->0.83.

**Sweep 1 (Feb 19):** Manual parameter sweep on top 3 bear strategies (~225 backtests). Single-axis sweep then combine top 2-3 changes. Results: **StructuralFade ETH S=1.09->1.46** (vol 2.0x + trail_r1 0.8R), **EMARejectionADX ETH S=0.86->1.21** (RSI<45 + ADX>18 + risk 0.7%), **EscalatingPanic BTC S=0.74->1.16** (stop 1.8x + risk 1.2% + dynamic ATR trail). Portfolio avg Sharpe 0.83->1.05. **3 bear strategies with S>1.0 (first time ever).**

**Batch 8 (Feb 19):** 14/18 completed. **50% hit rate (best ever)**. Changes: TARGET_RETURN 75, qualify Sharpe 0.80, stop 1.8x, trail 0.8R, RSI<45, risk 1.2%, all sweep defaults baked in. Results: **AccelBreakdown BTC +42.5% S=1.059 (novel ROC acceleration pattern)**, **StructuralBreakdown ETH +28.4% S=1.058 (novel lower high pattern)**, ADXStructuralFade ETH S=0.999, EscalatingPanic BTC S=0.984, DualRejection ETH S=0.891, EscalatingADX BTC S=0.818. All 6 qualifiers positive on ALL 3 assets. T16 DualStructuralBreakdown catastrophically broken (BTC -56%, DD -68%).

**Sweep 2 (Feb 19):** Manual parameter sweep on Batch 8 top 2 (309 backtests). Results: **AccelBreakdown avgS=0.670->1.011** (stop 1.0->1.2 +0.204, accel_lb 6->10 +0.090). **StructuralBreakdown ETH S=1.058->1.328** (trail_m1 1.8->1.5 +0.047). AccelBreakdown = best diversified bear strategy ever (all 3 S>0.7). **5 bear strategies with S>1.0.**

**Batch 9 (Feb 19):** RBI agent run. Winners: **BearishLowerHigh ETH S=1.343** (lower high + multi-exit system, novel structural pattern), **PanicAcceleration BTC S=0.927** (3 red + panic volume + EMA death cross). Both qualified for sweep optimization.

**Sweep 3 (Feb 19):** Manual parameter sweep on Batch 9 top 2 (372 backtests) + walk-forward validation. Results: **BearishLowerHigh ETH S=1.343->1.444** (adx 20 + stop 1.2, baseline optimal 8/10 axes). **PanicAcceleration BTC S=0.927->1.188** (stop 2.0 + RSI 45, 3 high-impact axes). Walk-forward: BearishLowerHigh ETH = STRONG PASS (OOS S=1.467, 8/9 windows). PanicAcceleration BTC = PASS (9/9 windows positive, OOS S=0.694). Portfolio avg Sharpe 1.00->1.04. **7 bear strategies with S>1.0.** Comprehensive playbook written: `SWEEP_OPTIMIZATION_PLAYBOOK.md`.

**Batch 10 (Feb 20):** SOL/BTC DIVERSIFICATION HUNTER. 19 strategies from 18 ideas. 6 qualifiers (32% hit rate). **1 novel qualifier: GradualBleed SOL +25.25% S=1.03 DD=-3.75% 55tr (slow bleed, ROC -4.5 to -1.0, RSI 45-65).** Agent re-generated 3 existing strategies (EscalatingPanic, PanicAcceleration, DualBreakdown=AB+SB combo). Novel near-qualifiers: BounceExhaustion ETH S=0.71, MFIDistribution SOL S=0.67, CompressionFade SOL S=0.61. HiddenDivergence BLEW UP -100% SOL. StackedDeathFade (EMA ribbon) churned -27% BTC. 4/19 signal starvation.

**Batch 11 (Feb 20):** HIGH RETURN HUNTER. 14/18 ideas completed. 4 qualifiers (29% hit rate). 5/14 positive on ALL 3 assets. **MFIDistribution ETH +26.1% S=1.02 (best B11 Sharpe)**, ExpandingRedSequence BTC +21.9% S=0.83 + SOL +19.7% S=0.82 (dual-asset qualifier, novel signal), RegressionAcceleration ETH +24.2% S=0.95, DualVolumeBreakdown ETH +20.0% S=0.81. 3 catastrophic: OBVSellCollapse (ETH -32.9%), WilliamsExtremeShort (BTC -67.6%), ChaikinOutflow (zero trades). Key: expanding body candles and regression slope are novel alpha. Volume-flow indicators (OBV, MFI, CMF) produce mixed results -- MFI best, CMF worst.

**Sweep 4 (Feb 20):** MFI Distribution sweep optimization (297 backtests: 153 single-axis + 144 combo). **ETH S=1.02->1.12, return +26.1%->+40.4%, DD -4.35%->-4.01%.** Triple combo: mfi_thresh 22->26 + trail_m0 1.8->2.2 + trail_m1 1.4->2.0. avgR +13.55%->+23.76% (+75%), avgS 0.599->0.749 (+25%). MAX_UNITS=2 CATASTROPHIC (SOL -100%). Dead axes: trail_m2/trail_r2/low_lookback/max_hold (zero effect). Portfolio avg Sharpe 1.04->1.07. **8 bear strategies with S>1.0.** Saved: `bear_mfi_distribution.py`.

**Batch 12 (Feb 20):** SOL RETURN HUNTER. 18 ideas, all completed. **44% hit rate (8/18 all-positive = BEST EVER)**. 1 auto-saved winner (InstitutionalSelling). Theme: SOL-focused novel signals with volume-flow indicators (expanding bodies, institutional selling, dual momentum, persistence flow). Best: **ExpandingBodyBear SOL S=0.93** (sweep-worthy), **InstitutionalSelling ETH S=0.87**, **ExpandingRedSequence dual BTC S=0.83 + SOL S=0.82**, **PersistenceFlow avgS=0.64 all 3 positive**. 3 catastrophic: IntraBarConviction, ChaikinOutflow, WilliamsExtremeShort. Key: expanding body candles = novel high-alpha signal, SOL responds to candlestick patterns better than flow indicators.

**Sweep 5 (Feb 20):** ExpandingBodyBear sweep optimization (180 backtests: 84 single-axis + 96 combo). **SOL S=0.93->1.065, DD=-5.2%->-2.9%.** 4-way combo: trail 2.0->1.5 + vol_sma 20->25 + risk 1.5%->0.7% + atr 14->17. Dead axis: max_hold. breakeven_r=1.5 CATASTROPHIC. Key insight: candlestick entries need TIGHTER trails (1.5x) vs flow entries that need WIDER (2.2x). Portfolio avg Sharpe 1.07->1.06 (slight dilution from adding S=1.065 to portfolio of S=1.07 avg). **9 bear strategies with S>1.0.** Saved: `B12_ExpandingBodyBear_SOL4h_Sharpe1.07_DD-2.9pct.py`.
