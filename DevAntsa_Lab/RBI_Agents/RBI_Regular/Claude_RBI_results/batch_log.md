# RBI-Sideways Batch Log

Claude Code Opus 4.6 - Sideways Market Strategy Mining Results

---

## Batch 1 - Strategy 1/3: EMABounceReversion
**Date:** 2026-03-01 UTC
**Concept:** Inverted StructuralFade - RSI(17) recovery cross above 40 + EMA50 reclaim + volume confirmation + 4 signal exits (SMA200/ADX/RSI/EMA50)
**Status:** FAILED (BTC primary: ret<0, sharpe<0.8, dd<-8%) | **SOL QUALIFIED** (S=1.05, +8.07%)
**Optimization:** 4 iterations (best at iter 4)
**Composite Score:** 46.0/100 (SOL) | 20.1/100 (BTC)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-1h | -7.72 | -0.95 | -9.59 | 66 | 39.4 | -0.38 |
| ETH-1h | -1.74 | -0.20 | -2.44 | 59 | 40.7 | -0.29 |
| SOL-1h | +8.07 | 1.05 | -1.37 | 53 | 67.9 | +1.09 |

**Notes:** RSI recovery cross + EMA50 reclaim works excellently on SOL (S=1.05, 67.9% WR) but fails BTC/ETH. RSI exit at 65 was the Sharpe breakthrough (0.80->1.05). Volume collapse exit was NET NEGATIVE and removed in iter1. Trail widening (3.0->3.5 at 0R) helped SOL. RSI entry ceiling hurts SOL performance. BTC structurally unsuited - the pattern generates too many false signals on BTC in sideways.
---

## Batch 1 - Strategy 2/3: PercentileCompressionDip
**Date:** 2026-03-01 UTC
**Concept:** RSI percentile rank + BB width compression + target exits. Mean reversion in compressed ranges with ADX<25 gate.
**Status:** FAILED (all assets negative, fundamental concept failure on 1h)
**Optimization:** 4 iterations (no improvement trend)
**Composite Score:** 0/100 (all metrics negative)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-1h | -2.43 | -0.21 | -5.89 | 85 | 52.9 | -0.27 |
| ETH-1h | -7.68 | -0.61 | -10.81 | 78 | 48.7 | -0.61 |
| SOL-1h | -14.64 | -0.98 | -15.18 | 84 | 46.4 | -0.98 |

**Notes:** Percentile-based mean reversion completely failed on 1h. Even with decent WR (53% BTC), the risk/reward was inverted: BB midline targets locked in 0.1-0.5% wins while 2-3x ATR stops took 2%+ losses. Disabling BB midline exit and using profit targets didn't help. Signal fires too often even at PCT<0.10. Root cause: on 1h data, the "dip in compressed range" often continues into a breakdown before reversing. This concept may work on 4h (like live PercentileRSIReversion) but NOT 1h.
---

## Batch 1 - Strategy 3/3: FVGRangeFill
**Date:** 2026-03-01 UTC
**Concept:** Fair Value Gap / imbalance zone fill detection - 3-bar imbalance pattern retest with bullish confirmation + adaptive trail. Crypto-adapted FVG using partial overlap zones.
**Status:** FAILED (fundamental concept failure - FVG/imbalance doesn't exist meaningfully on 1h crypto)
**Optimization:** 4 iterations (no viable trade count achievable)
**Composite Score:** 0/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-1h | -0.73 | -0.45 | -0.97 | 3 | 0.0 | -0.54 |
| ETH-1h | +1.40 | 0.53 | -0.54 | 4 | 75.0 | +1.80 |
| SOL-1h | +0.10 | 0.44 | -0.32 | 1 | 100.0 | +0.35 |

**Notes:** FVG/imbalance fill is fundamentally broken on 1h crypto. Crypto trades 24/7 - true gaps (bar[0].high < bar[2].low) essentially never occur. Adapted to "imbalance zones" (partial overlap < 60% of impulse candle range) but the concept oscillates between: (a) too strict = 1-17 trades in 5 years, (b) too loose = 700+ trades with massive losses (-22% avg). No viable middle ground. The pattern needs actual price gaps to work - may be valid on stocks/forex with session gaps but NOT 24/7 crypto. Iter 2 with very loose detection (-26% BTC, 724 trades) proved the signal itself has zero predictive edge even with volume/RSI/ADX filters.
---

## Batch 1 - Post-Analysis: Buy & Hold Comparison
**B&H Baseline (Jan 2021 - Feb 2026):** BTC +135%, ETH +169%, SOL +5,422%
**B&H within backtesting.py:** BTC +71.9%, ETH +65.0%, SOL +2,665%

**Key findings:**
- NO strategy generated positive alpha vs B&H on any asset
- SOL S1 (+8.07%) is NOT riding bull: 0.7% exposure time, 2022 bear was best year (77% WR, +$28K)
- SOL S1 genuine edge confirmed: PF=2.49, avg trade 6h, trades spread evenly 2021-2025
- But +8.07% over 5 years is tiny vs B&H (+2,665%) or prop firm targets (8-10% in weeks)
- The edge is risk-adjusted (Sharpe 1.05, DD -1.37%) not absolute returns

**Batch 2 planned:** WilliamsRBounce, BBKCSqueezeBreak, MFIAccumulationDip (research-backed)
---

## Batch 2 - Strategy 1/3: WilliamsRBounce
**Date:** 2026-03-01 UTC
**Concept:** Williams %R(2) ultra-short mean reversion - deeply oversold entry (%R < -95) in low-ADX ranges with Connors-style exits + multi-exit architecture (WR overbought/-20, Close>prevHigh, SMA200 break, ADX breakout, RSI>65, EMA50 lost)
**Status:** FAILED (all assets negative across all 4 optimization iterations)
**Optimization:** 4 iterations (best at iter 2: ADX 22, stop 1.5x ATR, no Close>prevHigh exit)
**Composite Score:** 0/100 (all negative returns)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-1h | -2.66 | -0.52 | -4.27 | 78 | 50.0 | -0.11 |
| ETH-1h | -7.38 | -0.98 | -7.93 | 53 | 43.4 | -0.46 |
| SOL-1h | -1.20 | -0.12 | -4.71 | 62 | 58.1 | -0.06 |

**Optimization trace:**
- Base: ADX<28, stop 3.5x, %R<-95, all exits -> avg S=-0.91, avg Ret=-5.71%
- Iter 1: stop 2.0x, BE at 0.5R -> avg S=-0.76 (SOL improved -1.66%->-0.35%)
- Iter 2: ADX<22, stop 1.5x, no Close>prevHigh -> avg S=-0.54, avg Ret=-3.75% (BEST)
- Iter 3: ADX<22, stop 2.0x, Close>prevHigh restored -> avg S=-0.69 (regressed)
- Iter 4: iter2 settings + %R<-99 -> avg S=-0.47 but trades=17avg (unusable)

**Notes:** Williams %R(2) mean reversion doesn't work on 1h crypto. The research (81% WR, PF 2.2 on SPY) is stock-specific - institutional dip-buying creates reliable mean reversion on stocks that doesn't exist in crypto. BTC/ETH WR peaked at 50% (random). SOL showed 58-62% WR but negative expectancy after transaction costs (0.1% per side). Tighter ADX filter (22 vs 28) helped isolate true ranges but the signal itself lacks edge. The ultra-short holding period (1-5 bars) captures only 0.1-1% moves while losers take 0.5-2.5%. Root cause: crypto mean reversion requires different indicators - %R(2) is too noisy on hourly data.
---

## Batch 2 - Strategy 2/3: BBKCSqueezeBreak
**Date:** 2026-03-01 UTC
**Concept:** BB-KC squeeze dip-buy in compressed ranges. Pivoted from breakout (32% WR - false breakouts in ranges) to mean reversion: buy near BB lower during squeeze + RSI<40 + ADX<25 + SMA200 gate. BB upper target exit + multi-exit (SMA200/ADX30/RSI60/EMA50).
**Status:** FAILED (SOL close to qualifying: S=0.69, +10.31%, but only 44 trades and Sharpe<0.8)
**Optimization:** 11 iterations (best at iter 8: ADX 25, RSI<40, stop 2.0x, BB zone 2.5%, RSI exit 60, ADX exit 30)
**Composite Score:** 42.5/100 (SOL iter 8)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-1h | -8.34 | -0.78 | -9.20 | 76 | 42.1 | -0.39 |
| ETH-1h | -3.32 | -0.27 | -8.97 | 54 | 38.9 | -0.30 |
| SOL-1h | +10.31 | 0.69 | -2.75 | 44 | 56.8 | +0.56 |

**Optimization trace:**
- Base: Breakout (close>BB upper on squeeze release) -> avg S=-0.63, BTC WR=32.7% (false breakouts)
- Iter 1: Pivoted to dip-buy (close near BB lower during squeeze) -> SOL +1.39%, concept validated
- Iter 2: ADX 22, RSI<35, stop 2.0x -> BTC WR=64.3% but only 14 trades
- Iter 4: ADX 25, RSI<40, BB zone 0.5% -> SOL +4.83%, S=0.58, first positive avg return
- Iter 6: BB zone 1.5% -> SOL +8.55%, S=0.63
- Iter 8: BB zone 2.5%, RSI exit 60, ADX exit 30 -> **SOL +10.31%, S=0.69, 44 trades** (BEST)
- Iter 9-11: 3 consecutive regressions (wider zone, remove EMA50, near-squeeze all degraded)

**Notes:** BB-KC squeeze dip-buy works on SOL but fundamentally limited by squeeze frequency on 1h crypto. Squeezes only occur ~44 times in 5 years that also meet the other conditions, so trade count can't reach 50. The original breakout concept (close > BB upper on squeeze release) is a TRAP in sideways markets - 32.7% WR means most squeeze breakouts are false breakouts (consistent with range theory). The dip-buy pivot was key but the squeeze condition is too rare. ADX 25 was the sweet spot (22 too strict, 28 too loose). EMA50 support is essential quality filter (removing it tripled trades but collapsed Sharpe). SOL mean reversion in compression zones is a valid edge (S=0.69, +10.31%, DD -2.75%) but can't satisfy both Sharpe>0.8 AND trades>=50 simultaneously.
---

## Batch 2 - Strategy 3/3: MFIAccumulationDip
**Date:** 2026-03-01 UTC
**Concept:** MFI(14) recovery cross - volume-weighted RSI dipping below 28, then crossing above 30 in low-ADX ranges. Detects institutional accumulation in dips. Inverted from live MFIDistribution bear strategy (S=1.12). Multi-exit (MFI 75/SMA200/ADX 35/RSI 65/EMA50 lost).
**Status:** FAILED (SOL near-qualifying: S=0.76, +8.62% at 1% risk / S=0.73, +14.17% at 2% risk, but only 26 trades)
**Optimization:** 7 iterations (best at iter 4: ADX 28, MFI oversold 28, 7-bar lookback, no EMA ceiling)
**Composite Score:** 47.8/100 (SOL iter 4)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-1h | -5.06 | -0.81 | -5.66 | 37 | 35.1 | -0.42 |
| ETH-1h | -1.78 | -0.34 | -3.16 | 18 | 44.4 | -0.51 |
| SOL-1h | +8.62 | 0.76 | -1.93 | 26 | 57.7 | +1.25 |

*With 2% risk (iter 7): SOL +14.17%, S=0.73, DD=-3.23%, 26 trades, WR=57.7%*

**Optimization trace:**
- Base: All positive! BTC +0.90% (WR 66.7%), ETH +0.48% (WR 66.7%), SOL +2.11%. Only 8-12 trades.
- Iter 1: ADX 30, MFI oversold 30 -> destroyed quality (BTC WR 66.7%->28.6%). Too loose.
- Iter 3: Relaxed cross to just "above 30" -> stale signals, quality collapsed.
- Iter 4: ADX 28, oversold 28, 7-bar lookback, no EMA ceiling -> **SOL S=0.76, +8.62%, 26 trades** (BEST Sharpe)
- Iter 5: 14-bar lookback, recovery 28, RSI 50 -> SOL 40 trades but S dropped to 0.66
- Iter 7: 2% risk -> **SOL +14.17%, S=0.73** (BEST return)

**Notes:** MFI is the strongest signal found for sideways crypto. The base run was ALL THREE ASSETS POSITIVE - unprecedented in 2 batches of testing. The strict cross requirement (mfi_prev < 30, mfi >= 30) is essential quality filter - relaxing it to "just above 30" killed quality. The signal is fundamentally rare: only 26 SOL entries in 5 years. BTC WR peaked at 66.7% (12 trades) showing the signal has real edge but fires too rarely. SOL S=0.76 is the closest any strategy has come to qualifying on Sharpe (needs 0.80). The MFI cross detection method could be explored with shorter MFI periods (7-10) or on 4h data for more signals. KEY FINDING: volume-weighted indicators (MFI) outperform pure price indicators (RSI, WilliamsR) for sideways crypto mean reversion.
---

## Batch 3 - Strategy 1/3: BollingerBandBounce
**Date:** 2026-03-01 UTC
**Concept:** Expert-informed pure mean reversion - BB lower reclaim (wick below, close above) + RSI<45 quality gate in strict sideways (ADX<20). Exit at BB upper / RSI>65. Fixed stop 2.5x ATR. MAX_UNITS=2, max hold 40 bars.
**Status:** FAILED (all assets negative or near-zero across 6 optimization iterations)
**Optimization:** 6 iterations (best at iter 5: BTC +1.4%, S=0.09)
**Composite Score:** 25.1/100 (BTC iter 5)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-1h | +1.4 | 0.09 | -7.9 | 63 | 57.1 | +0.12 |
| ETH-1h | -21.9 | -1.24 | -21.9 | 82 | 35.4 | -0.95 |
| SOL-1h | -19.1 | -1.05 | -20.6 | 45 | 40.6 | -1.41 |

**Optimization trace:**
- Base (ADX 20, BB proximity 0.5%, vol 1.5x, stop 2.0x, RSI exit 60): avg S=-0.55, SOL -20.3%
- Iter 1 (stop 2.5x, RSI exit 65): avg S=-0.59 (worse)
- Iter 2 (ADX 20, RSI exit 70, bullish candle filter): avg S=-0.15, trades=22avg (too few)
- Iter 3 (ADX 25, BB mid target): avg S=-1.00 (much worse, BB mid exits too fast)
- Iter 4 (ADX 22, BB reclaim entry): avg S=-0.64
- **Iter 5 (ADX 20, BB reclaim, RSI<45 gate, 1% risk): BTC +1.4%, WR=57.1% (BEST)**
- Iter 6 (added break-even + trail): avg S=-0.60 (trail cuts winners)

**Notes:** BB lower band bounce does NOT have reliable edge on crypto. Even in strict sideways (ADX<20), BB lower touches are often continuation signals rather than reversal points. BTC showed marginal edge at 57% WR but ETH (35%) and SOL (41%) showed zero edge. This confirms that pure price-based mean reversion (BB bands) is inferior to volume-weighted indicators (MFI) for crypto. The reclaim approach (wick below, close above) improved entry quality but not enough. BB midline exit was catastrophic - too quick. Break-even + trailing stop degraded performance (cuts winners before BB upper is reached). KEY INSIGHT: BB bands define statistical ranges but crypto doesn't respect them as support/resistance the way institutional stocks do.
---

## Batch 3 - Strategy 2/3: RSIOversoldBounce
**Date:** 2026-03-01 UTC
**Concept:** Classic mean reversion - RSI(14) < 35 in strict sideways (ADX<20) with only 3 gates (SMA200 + ADX + RSI). Exit at RSI>60. Fixed 2.0x ATR stop. No EMA/BB gates. Simplest possible RSI MR.
**Status:** FAILED (BTC positive +7.2% but ETH/SOL deeply negative)
**Optimization:** 6 iterations (best at iter 1: BTC +7.2%, S=0.37)
**Composite Score:** 31.2/100 (BTC iter 1)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-1h | +7.2 | 0.37 | -9.2 | 115 | 57.0 | +0.24 |
| ETH-1h | -13.4 | -0.67 | -14.9 | 108 | 43.0 | -0.47 |
| SOL-1h | -19.3 | -0.60 | -26.8 | 121 | 42.0 | -0.60 |

**Optimization trace:**
- Base (ADX 20, RSI<30, EMA50 proximity, stop 2.0x, RSI exit 60): avg S=-0.45, BTC -2.0%, 37 trades
- **Iter 1 (RSI<35, no EMA50, 3 gates only): BTC +7.2%, S=0.37, WR=57% (BEST)**
- Iter 2 (ADX 22, vol 1.3x, stop 2.5x): avg S=-0.34, BTC -1.3% (volume filter hurt)
- Iter 3 (3% risk, RSI exit 65): BTC +0.8%, SOL -31.5% (higher risk amplified losses)
- Iter 4 (1% risk, EMA50 gate): BTC +0.4%, WR=63%, DD -3.5% (tiny returns)
- Iter 5 (iter1 + break-even): BTC +6.6%, marginal improvement
- Iter 6 (RSI<40): all negative, 227 trades (too loose)

**Notes:** RSI<35 mean reversion shows edge on BTC (57% WR, +7.2%) but fails on ETH (43% WR) and SOL (42% WR). This is the OPPOSITE of B1-B2 where SOL was best. BTC's more institutional market structure makes RSI mean reversion work slightly. 3-gate simplicity was key: adding EMA50 or volume filters REDUCED performance (cut good trades too). ADX<20 was validated -- ADX<22 with volume filter was worse. RSI<30 was too strict (37 avg trades), RSI<35 was optimal (115 trades), RSI<40 too loose (227 trades, no edge). Break-even at 1R provided minimal improvement. KEY INSIGHT: pure RSI mean reversion only works on BTC in sideways, not altcoins.
---

## Batch 3 - Strategy 3/3: VWAPReversion
**Date:** 2026-03-01 UTC
**Concept:** Rolling VWAP(20) deviation - buy when price drops > 2 stddev below VWAP in strict sideways (ADX<20) with volume confirmation. Exit when price returns to VWAP. Volume-weighted signal (B1-B2's strongest finding). Fixed 2.5x ATR stop.
**Status:** FAILED (ETH marginally positive +0.6%, BTC/SOL negative, trade count < 50 on all)
**Optimization:** 6 iterations (best at iter 6: ETH +0.6%, S=0.05, composite 25.7)
**Composite Score:** 25.7/100 (ETH iter 6)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-1h | -0.1 | -0.01 | -5.0 | 37 | 54.1 | -0.01 |
| ETH-1h | +0.6 | 0.05 | -7.0 | 36 | 61.1 | +0.05 |
| SOL-1h | -10.4 | -0.60 | -17.7 | 30 | 43.3 | -1.08 |

**Optimization trace:**
- Base (ADX 20, VWAP 20-period, 2.0std, vol 1.3x, stop 2.5x): ETH +0.4%, WR=61%, 36 trades (BEST WR)
- Iter 1 (1.5 stddev, no vol): all negative, 115 trades (too loose)
- Iter 2 (VWAP 30, ADX 22, vol): all negative, 24 trades (longer period killed signal)
- Iter 3 (no vol, stop 3.0x): ETH -0.0%, WR=67% (best WR but DD worse)
- Iter 4 (stop 2.0x): all negative, WR dropped (too tight)
- Iter 5 (VWAP+0.5std overshoot target): all negative (target too ambitious)
- **Iter 6 (baseline + 3% risk): ETH +0.6%, composite 25.7 (BEST)**

**Notes:** VWAP deviation signal has marginal edge on ETH (WR=61%) but not BTC/SOL. 2.0 stddev threshold produces quality signals but too few trades (30-37 per asset in 5 years). Volume filter was actually HELPFUL for VWAP (unlike RSI) because it confirms institutional participation in the deviation. Longer VWAP period (30) was worse than 20. Overshoot targets killed WR. The signal is conceptually sound but too rare on 1h data. ETH WR=61% is the highest in B3. KEY INSIGHT: VWAP deviation works slightly on ETH (volume-weighted markets respect VWAP better) but trade frequency is fundamentally limited at 2-stddev threshold.
---

## Batch 4 - Strategy 1/3: MFIRecoveryDip_4h
**Date:** 2026-03-02 UTC
**Concept:** MFI(14) recovery cross on 4h data - dip below 35, cross above 45 (10pt gap). ADX<28, no volume filter. Adaptive trail (3.0/2.5/2.0x ATR at 0/2/4R) + RSI>70 exit + ADX>30 breakout exit. First 4h timeframe test.
**Status:** FAILED (ret=36.2%<150% on SOL, but Sharpe>0.8, DD>-8%, Trades>=50 on SOL -- 3/4 qual gates passed!)
**Optimization:** 9 iterations (best at iter 5: 2% risk, RSI exit 70, MFI dip 35 cross 45, ADX 28)
**Composite Score:** 54.6/100 (SOL iter 5) -- BEST SIDEWAYS RESULT EVER

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +5.2 | 0.14 | -13.5 | 55 | 39.0 | +0.04 |
| ETH-4h | +12.6 | 0.53 | -5.0 | 48 | 65.0 | +0.57 |
| SOL-4h | +36.2 | 0.90 | -7.5 | 52 | 61.0 | +1.97 |

**Optimization trace:**
- Base (ADX 25, dip<25, cross>40, vol 1.3x, stop 2.5x, RSI exit 65): 1-5 trades (signal too rare)
- Iter 1 (dip<30, cross>40, no vol): BTC +7.7%, 20 trades (much better)
- Iter 2 (dip<30, cross>35, ADX 28): ETH +7.6%, SOL +6.1%, 31 trades (ETH/SOL improved, BTC lost)
- Iter 3 (dip<35, cross>45, ADX 28, lookback 14): **SOL +25.7%, S=0.74, composite 47.2**
- Iter 4 (stop 2.0x): SOL +31.4% but Sharpe 0.71, DD -9.4% (tighter stop hurts)
- **Iter 5 (revert stop 2.5x, RSI exit 70): SOL +36.2%, S=0.90, DD -7.5%, composite 54.6 (BEST)**
- Iter 6 (3% risk): SOL +51.2% but DD -11.1% (broke DD limit)
- Iter 7 (2.5% risk): SOL +45.1% but DD -9.3% (still over)
- Iter 8 (max hold 30): no change from iter 5
- Iter 9 (trail 3.5x at 0R): composite 51.6 (worse)

**Notes:** MASSIVE breakthrough! 4h timeframe is the answer. MFI recovery cross on 4h produced +36.2% SOL with S=0.90 -- the first sideways strategy to pass Sharpe 0.8 threshold. ETH also positive (+12.6%, S=0.53). RSI exit at 70 (not 65) is optimal for 4h (bigger moves need more room). Volume filter was correctly removed. MFI dip 35 / cross 45 with 10pt gap and 14-bar lookback is the sweet spot. ADX 28 works on 4h (vs 20 on 1h). Break-even at 1R + adaptive trail proven on 4h. Only missing: return target (36.2% vs 150%). Higher risk pushes returns but breaks DD. KEY INSIGHT: 4h MFI recovery is the first signal family to pass 3/4 qualification gates. All 3 assets positive is unprecedented since B2 base MFI (which only had 8-12 trades).
---

## Batch 4 - Strategy 2/3: EMABounceVolume_4h
**Date:** 2026-03-02 UTC
**Concept:** EMA50 strict cross (close crosses above EMA50) + MFI>50 volume confirmation in sideways (ADX<28). Combines best price signal (EMA bounce, B1 SOL S=1.05) with best volume signal (MFI, B2 all positive). Adaptive trail + RSI>70 exit. No ADX>30 exit.
**Status:** FAILED (all 3 assets positive but Sharpe<0.8 and ret<150%)
**Optimization:** 7 iterations (best at iter 5: strict cross + MFI 50, no ADX exit)
**Composite Score:** 37.7/100 avg (iter 5) -- FIRST ALL-3-POSITIVE BASE SINCE B2 MFI

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +5.6 | 0.12 | -3.9 | 31 | 65.0 | +0.24 |
| ETH-4h | +19.2 | 0.56 | -7.6 | 44 | 61.0 | +0.57 |
| SOL-4h | +15.5 | 0.55 | -6.0 | 43 | 53.0 | +0.52 |

**Optimization trace:**
- Base (strict cross + MFI 50 + ADX exit, 2% risk, RSI exit 70): ALL 3 POSITIVE! avg comp 36.7
- Iter 1 (MFI 40): BTC negative, MFI 40 too loose
- Iter 2 (proximity 2% instead of cross): ETH -22.3%, proximity is noise
- Iter 3 (wick bounce + MFI 50): ETH +36.3% comp 48.9 but BTC/SOL degraded
- Iter 4 (3-gate no MFI): worse, MFI IS the quality edge
- **Iter 5 (base - ADX exit): avg comp 37.7, all positive, best balanced (LOCKED IN)**
- Iter 6 (wick bounce - ADX exit): ETH +49.8% S=0.75 comp 58.7 but BTC neg
- Iter 7 (wick + ADX exit restored): ETH 36.3%, back to iter 3

**Notes:** EMA50 cross + MFI>50 is the most balanced sideways signal on 4h. Only combo tested that was positive on ALL 3 assets at base AND across multiple iterations. MFI confirmation is NOT optional -- removing it degraded quality. Wick bounce doubled ETH but killed BTC. Strict cross is cleaner. ADX>30 exit was net negative (cut winners). 31-44 trades per asset falls short of 50 threshold. KEY INSIGHTS: (1) MFI>50 as volume confirmation has universal value (not just as entry signal), (2) EMA50 cross on 4h produces reliable entries in sideways, (3) removing exits that cut winners is more impactful than adding entry filters.
---

## Batch 4 - Strategy 3/3: PercentileRSIReversion_4h
**Date:** 2026-03-02 UTC
**Concept:** RSI percentile rank < 0.32 (oversold vs own history) in sideways (ADX<28). Adapted from live PercentileRSIReversion (SOL-4h). Originally paired with BB width percentile < 0.40 but BB compression filter removed (caused breakdowns). Adaptive trail + RSI>70 exit. Max hold 28 bars.
**Status:** FAILED (all metrics below qualification on all assets, but SOL +36.5% and ETH +35.2% best non-MFI returns)
**Optimization:** 7 iterations (best at iter 6: no BB width, 2% risk, RSI pct < 0.32)
**Composite Score:** 42.5/100 (SOL iter 6), 45.0/100 (ETH iter 6)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -8.9 | -0.22 | -22.8 | 117 | 48.0 | -0.14 |
| ETH-4h | +35.2 | 0.47 | -12.2 | 131 | 52.0 | +0.42 |
| SOL-4h | +36.5 | 0.48 | -19.2 | 127 | 47.0 | +0.50 |

**Optimization trace:**
- Base (RSI pct 0.32, BB pct 0.40, stop 2.5x, RSI exit 70, 28 bars): SOL +30.1%, 127 trades, comp 40.6
- Iter 1 (RSI 0.20, BB 0.30 tighter): BTC improved, SOL degraded, avg comp 32.4
- Iter 2 (RSI 0.25, BB 0.35, stop 2.0, RSI 65): SOL -2.0%, everything worse
- Iter 3 (base + MFI>40): 5th gate cut signals, ETH +21.9%, SOL 18.7%
- Iter 4 (1% risk): SOL +16.4%, DD -8.6% (near limit but returns halved)
- Iter 5 (max hold 15): SOL +30.5% but BTC/ETH worse
- **Iter 6 (no BB width, 2% risk): SOL +36.5%, ETH +35.2%, avg comp 34.4 (BEST)**
- Iter 7 (1.5% risk): returns down 25%, composites worse

**Notes:** Percentile RSI on 4h generates PLENTY of trades (117-131) -- the opposite of MFI scarcity. WR is consistently 47-52% which is near-random. The percentile normalization provides marginal edge on ETH/SOL but not BTC. Removing the BB width percentile filter IMPROVED results (+6% SOL, +19% ETH) -- compression entry causes breakdowns on 4h just like it did on 1h (B1 S2). Tighter RSI exit (65 vs 70) hurt (cuts winners on 4h). Shorter max hold helped SOL but hurt BTC/ETH. 1% risk gets DD near -8% limit but halves returns. KEY INSIGHT: RSI percentile generates high trade count but low edge per trade. It's a "shotgun" approach vs MFI's "sniper rifle." The base edge (~48% WR) compounded over 130 trades produces decent returns but with unacceptable DD. This strategy might work in a portfolio with strict position sizing rules.
---

## Batch 5 - Strategy 1/3: StructuralReclaim
**Date:** 2026-03-02 UTC
**Concept:** Inverted StructuralFade (ETH-4h S=1.46). RSI(17) recovers above 50 (was <50 within 2-3 bars) + Close > 18-bar shifted HIGH + Volume > 2.0x avg(24) + ADX<28. Trail: B4 config 3.0/2.5/2.0x ATR at 0/2/4R. Stop 2.5x ATR.
**Status:** FAILED (too few trades 16-23, DD too high -10% to -15%)
**Optimization:** 4 iterations (best at iter 3: B4 trail, 2.5x stop)
**Composite Score:** 60.3/100 (SOL iter 3) -- high quality but too rare

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +26.3 | 0.47 | -15.4 | 16 | 62.5 | +3.4 |
| ETH-4h | -3.1 | -0.24 | -8.7 | 19 | 52.6 | -0.1 |
| SOL-4h | +51.0 | 0.88 | -10.3 | 23 | 65.2 | +4.6 |

**Optimization trace:**
- Base (live trail 1.5/1.8/2.0x, stop 2.0x): SOL +52.2%, S=0.82, comp 58.9, 23 trades
- Iter 1 (no volume, RSI cap 65): SOL +3.5%, much worse -- RSI cap kills winners
- Iter 2 (wider RSI lookback 5, high lookback 12): DD exploded -31% to -39%
- **Iter 3 (base signal, B4 trail 3.0/2.5/2.0x, stop 2.5x): SOL +51.0%, S=0.88, comp 60.3 (BEST)**
- Iter 4 (MFI>50 instead of shifted high): SOL +14.8%, DD -18.5%, structural high IS the quality gate

**Notes:** The StructuralFade inversion captures genuine momentum shift moments. SOL S=0.88 and WR=65.2% shows real edge. But the signal is EXTREMELY rare on 4h (16-23 trades in 5yr). The 5-gate combo (SMA200 + ADX + RSI state + structural high + volume) creates very high-quality but infrequent signals. Removing any gate degrades quality significantly. This pattern works as a high-conviction supplement in a portfolio but cannot standalone for qualification. KEY INSIGHT: Bear inversions preserve the quality (S=0.88) but the RARITY problem transfers too -- bear strategies work because they catch rare regime-shift moments, and those moments are equally rare when inverted.
---

## Batch 5 - Strategy 2/3: TSIRecoveryMFI
**Date:** 2026-03-02 UTC
**Concept:** Inverted WorseningMomentum (SOL-4h S=1.13) -- TSI recovering from below -5 + MFI>50 confirmation in sideways
**Status:** FAILED (sharpe<0.8, dd<-8%, ret<150%)
**Optimization:** 6 iterations (best at iter 5)
**Composite Score:** 47.0/100 (BTC best)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +33.36% | 0.63 | -12.45% | 106 | 58.5% | 0.77% |
| ETH-4h | +14.66% | 0.40 | -10.47% | 101 | 51.5% | 0.62% |
| SOL-4h | +13.25% | 0.25 | -22.27% | 129 | 48.8% | 0.49% |

**Optimization trace:**
- Base (B4 adaptive trail, 2.5x stop, 2% risk): BTC +30.86%, S=0.44, comp 40.0, 103 trades
- Iter 1 (TSI_THRESH -10, RSI cap 65, MFI 55): BTC +1.04%, over-filtered, 27 trades
- Iter 2 (TSI_THRESH -5, TSI min improve 3, RSI cap 68): BTC -3.40%, still over-filtered
- Iter 3 (base entry, 2.0x stop, 15-bar hold): BTC +29.23%, tighter stop worse, comp 37.6
- **Iter 5 (base entry, flat 2.5x trail after 1R, 1% risk, 2.0x stop): BTC +33.36%, S=0.63, comp 47.0 (BEST)**
- Iter 6 (2.0x trail instead of 2.5x): Identical to iter 5 -- RSI>70 exit dominates, trail irrelevant

**Notes:** TSI recovery + MFI gives MUCH more trades (100-130) than S1's 5-gate combo (16-23), but lower per-trade quality. The flat trail from live WorseningMomentum + reduced risk (1%) was the best combo. Key insight: RSI>70 exit IS the exit system -- adaptive/flat trail is just a safety net, barely triggers. This is fundamentally a "enter on momentum recovery, exit on RSI overbought" strategy. BTC best asset (S=0.63), SOL worst (S=0.25, WR=48.8%). The 4-gate combo (SMA200 + ADX + TSI recovery + MFI) provides decent frequency but insufficient edge per trade for qualification. Tightening entry kills trades without improving quality. Loosening risk increases DD. Strategy ceiling appears to be ~47 composite.
---

## Batch 5 - Strategy 3/3: RecoveryAcceleration
**Date:** 2026-03-02 UTC
**Concept:** Inverted PanicAcceleration (BTC-4h S=1.19) -- 3 green candles + positive momentum + MFI>50 + volume spike in sideways
**Status:** FAILED (ret<150%) -- but PASSES 3/4 gates on SOL (S=0.82, DD=-7.36%, Trades=76)
**Optimization:** 6 iterations (best at iter 3 for qualification, iter 4 for composite)
**Composite Score:** 52.3/100 (SOL, at 1% risk) or 59.4/100 (SOL, at 1.5% risk)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -1.26% | -0.03 | -20.60% | 55 | 60.0% | 0.06% |
| ETH-4h | -3.18% | -0.11 | -13.01% | 39 | 61.5% | 0.06% |
| SOL-4h | +32.68% | 0.82 | -7.36% | 76 | 67.1% | 0.06% |

**Risk sensitivity on SOL:**
| Risk | Return% | Sharpe | DD% | Composite |
|------|---------|--------|-----|-----------|
| 1.0% | +32.68% | 0.82 | -7.36% | 52.3 |
| 1.25% | +41.67% | 0.80 | -9.02% | 56.0 |
| 1.5% | +51.01% | 0.79 | -10.63% | 59.4 |
| 2.0% | +70.05% | 0.77 | -13.71% | 57.7 |

**Optimization trace:**
- Base (no volume, 2.0x stop, 1% risk): SOL +16.02% S=0.31, 169 trades, signal too loose
- Iter 1 (vol 1.5x + RSI cap 65): over-filtered, SOL 30 trades
- **Iter 2 (vol 1.3x, no RSI cap): SOL +35.83% S=0.74, 94 trades, composite 51.9**
- **Iter 3 (vol 1.5x, 2.5x stop): SOL +32.68% S=0.82, 76 trades, composite 52.3 -- PASSES S>0.8 + DD>-8% + Trades>=50**
- Iter 4 (1.5% risk): SOL +51.01% S=0.79, composite 59.4 (highest, but fails S and DD)
- Iter 5 (1.25% risk): SOL +41.67% S=0.80, composite 56.0
- Iter 6 (2.0% risk): SOL +70.05% S=0.77, composite 57.7 (diminishing returns from DD penalty)

**Notes:** BEST STRATEGY ACROSS ALL 5 BATCHES. First to pass 3/4 qualification gates on any asset. The PanicAcceleration inversion for SOL produces genuine edge: WR=67.1% with decent frequency (76 trades). The recovery pattern (3 green candles + positive momentum + volume spike) is a clean mean reversion signal in SOL sideways ranges. Volume filter is CRITICAL -- without it, 169 trades with 61.5% WR but S=0.31 (too much noise). With vol 1.5x, 76 trades with 67.1% WR and S=0.82. KEY: SOL-specific -- BTC negative, ETH near-zero. This is an asset-specific pattern. ROC-adaptive trail from live PanicAcceleration adds minor value (RSI>70 still dominant exit). The 150% return target remains unreachable at safe risk levels -- at 1% risk with S=0.82, returns are ~6.5% annual (32.68% over 5yr). Would need ~5% risk for 150%, which blows up DD to ~37%.
---

## Batch 6 - Strategy 1/3: MFIBBBounce
**Date:** 2026-03-02 14:00 UTC
**Concept:** Originally MFI recovery cross + shifted 21-bar HIGH inversion, pivoted to BB lower band dip-buy + MFI support in sideways
**Status:** FAILED (SOL best: S=0.51, DD=-10.30%, trades barely qualify at 53)
**Optimization:** 6 iterations (best at iter 4)
**Composite Score:** 35.3/100 (SOL iter 4)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -11.80 | -0.46 | -12.30 | 84 | 38.1 | -0.45 |
| ETH-4h | 11.05 | 0.28 | -14.20 | 76 | 40.8 | 0.64 |
| SOL-4h | 15.71 | 0.51 | -10.30 | 53 | 39.6 | 2.36 |

**Optimization History:**
- Base (MFI recovery 35->45 + shifted 21-bar HIGH + vol 1.5x): BTC 16t, SOL 0t. Shifted HIGH in sideways is structurally impossible.
- Iter 1 (EMA50 replaces shifted high, vol 1.3x): BTC 45t, SOL 0t. MFI recovery cross still too strict for SOL.
- Iter 2 (minimal: SMA200+ADX+MFI recovery 42->50 only): BTC 165t, SOL 0t. Cross requirement kills SOL.
- Iter 3 (MFI level check, no cross): BTC 461t S=0.19, SOL 0t. **MFI recovery is structurally incompatible with SOL 4h** (MFI doesn't dip below 42 when Close>SMA200+ADX<28 on SOL).
- **PIVOT: Abandoned MFI recovery concept. Switched to BB lower band dip-buy.**
- Iter 4 (BB 0.5% proximity + MFI>40, stop 1.4x): SOL 53t +15.71% S=0.51 DD=-10.30% -- BEST. Shows edge (exp=2.36%) but DD too high.
- Iter 5 (MFI>50 + vol>1.3x): SOL 5t -- over-filtered. ETH 9t with S=1.13 DD=-1.92% WR=88.9% shows MASSIVE edge but too rare.
- Iter 6 (BB 2.0% proximity, stop 2.5x): SOL 142t S=0.09 DD=-15.67% -- too loose, catches noise touches.

**Key findings:**
1. **MFI recovery (dip below threshold -> cross above) is structurally impossible on SOL 4h**: When SOL's MFI dips low enough, Close is below SMA200. By the time it recovers, ADX>28. Zero trades across ALL variations.
2. **BB lower band touch has genuine edge on ETH** (iter 5: S=1.13, WR=89%, DD=-1.9%) but signal is extremely rare (9 trades in 5 years)
3. **BB dip-buy with loose proximity catches noise**: 2% zone = random entries. 0.5% = real BB touches but still mediocre quality
4. **Shifted N-bar HIGH + ADX<28 is an oxymoron**: Breaking a structural high IS a breakout, which means ADX is rising. These two conditions fight each other.
---

## Batch 6 - Strategy 2/3: MultiExitEMABounce
**Date:** 2026-03-02 16:00 UTC
**Concept:** Inverted EMARejectionADX: EMA50 bounce (was below within 2 bars, now above) + volume 1.5x + RSI>50 in sideways. 2 structural exits (SMA200 + EMA50 rejection removed) + RSI>70 + adaptive trail + break-even at 1R.
**Status:** FAILED (return < 150%) -- **BUT passes 3/4 qualification gates on ETH (S>0.8, DD>-8%, Trades>=50)**
**Optimization:** 10 iterations (best at iter 9)
**Composite Score:** 55.2/100 (ETH iter 9) -- **ALL-TIME RECORD**

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 6.62 | 0.30 | -8.20 | 57 | 50.9 | 0.51 |
| **ETH-4h** | **31.82** | **0.98** | **-3.83** | **52** | **61.5** | **1.66** |
| SOL-4h | 13.54 | 0.45 | -8.19 | 69 | 50.7 | 0.69 |

**Optimization History:**
- Base (5 reversal exits + EMA50 proximity entry): All negative or near-zero, WR 29-34%. 5 exits too aggressive in sideways.
- Iter 1 (2 structural exits, EMA50 cross entry): BTC +19.94% S=0.42. Better but WR still 33%.
- Iter 2 (removed EMA50 exit, added vol 1.3x): ETH +14.25% S=0.46 DD=-8.14% (close to -8%!)
- Iter 3 (vol 1.5x + RSI>50 entry): **ETH +18.82% S=0.67 DD=-4.97%** comp 42.7. Volume + RSI filter boosted quality.
- Iter 4 (tighter trail 1.5/1.3/1.0x): ETH S=0.59 -- tighter trail cuts winners. Reverted.
- Iter 5 (RSI exit 65): ETH S=0.61 WR=60.8% -- cuts winners too early on 4h. Reverted to RSI 70.
- **Iter 6 (stop 1.5x, max hold 15): ETH S=0.74, SOL S=0.75, both comp ~47. KEY BREAKTHROUGH -- stop and max hold are the levers.**
- Iter 7 (stop 1.3x): ETH S=0.72, SOL DD=-10.08% -- tighter stop = bigger position = more DD. Sweet spot is 1.5x.
- Iter 8 (max hold 12): **ETH S=0.78** -- max hold tightening helps ETH!
- **Iter 9 (max hold 10): ETH S=0.98 DD=-3.83% comp 55.2 -- MAGIC NUMBER. ALL-TIME RECORD!**
- Iter 10 (max hold 8): ETH S=0.88 -- overshot. 10 is the sweet spot.

**KEY FINDINGS:**
1. **5 reversal exits from bear strategy = DEATH in sideways.** RSI<40, DI flip, ADX>30 all fire on noise. Only keep SMA200 structural exit.
2. **EMA50 rejection exit = DEATH in sideways.** Price oscillates around EMA50 constantly -- the exit fires on the next bar.
3. **Max hold is the STRONGEST lever for Sharpe.** ETH: 25→0.42, 15→0.74, 12→0.78, **10→0.98**, 8→0.88. Sweet spot = 10 bars on 4h.
4. **Stop 1.5x ATR is the sweet spot.** 2.0x too wide (S=0.67), 1.3x too tight (bigger position, more DD), 1.5x = Goldilocks.
5. **EMA50 cross + vol 1.5x + RSI>50 is a quality entry.** Filters noise EMA50 oscillations.
6. **ETH is the best asset for EMA50 bounce.** SOL has too much volatility around EMA50 (noisy crosses), BTC too flat.
7. **Break-even at 1R helps lock gains.** Combined with short max hold, positions either win fast or get cut.
---

## Batch 6 - Strategy 3/3: ExpandingGreenAccel
**Date:** 2026-03-02 18:00 UTC
**Concept:** Inverted ExpandingBodyBear: 2 consecutive expanding green bodies + volume 1.3x + RSI>50 + ADX<28 + SMA200. Adaptive trail from bar 1 (2.5x/1.5x/1.0x ATR at 0/1.0/2.5R) + break-even at 1R + RSI>70 exit + max hold 10.
**Status:** FAILED (near-zero edge, WR ~50% = coin flip across all iterations and assets)
**Optimization:** 4 iterations (base + 3), no convergence -- concept is structurally flawed
**Composite Score:** 25.4/100 (ETH iter 3) -- best across all iterations

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -4.58 | -0.32 | -6.77 | 72 | 41.7 | -0.18 |
| ETH-4h | 3.11 | 0.14 | -8.20 | 62 | 50.0 | 0.22 |
| SOL-4h | -1.25 | -0.05 | -14.40 | 83 | 50.6 | -0.03 |

**Optimization History:**
- Base (4 gates, flat 1.5x trail after 1R, max hold 10): BTC -3.08%, ETH +2.00%, SOL +1.51%. WR ~50% = no edge. Trail never activates (1R unreachable in 10 bars).
- Iter 1 (+MFI>50, adaptive trail from bar 1, max hold 15): ALL NEGATIVE. MFI>50 filtered into worse entries.
- Iter 2 (wider trail 2.5x, vol 1.3x, no MFI, max hold 15): BTC -1.21%, ETH +3.04%, SOL -0.47%. Slight improvement from wider trail giving room.
- Iter 3 (+RSI>50, max hold 10): ETH +3.11% comp 25.4. Marginal, WR still 42-51%.

**KEY FINDINGS:**
1. **Expanding green bodies = NO EDGE in sideways.** WR 42-51% across all configs and all assets = coin flip. The pattern doesn't predict continuation.
2. **The bear->sideways inversion is structurally flawed:** Expanding red bodies signal PANIC selling (momentum event). The inversion (expanding green = FOMO buying) contradicts ADX<28 by definition -- FOMO pushes ADX up. Same structural conflict as S1's shifted HIGH.
3. **Adaptive trail from bar 1 helps vs flat trail after 1R** when max hold is short (2.5x wide trail = fewer noise stops).
4. **DEAD CONCEPT for sideways.** Momentum-based signals (expanding bodies, shifted highs) are fundamentally incompatible with ADX<28 sideways filter.
---

## Batch 7 - Strategy 1/3: StochasticRecovery
**Date:** 2026-03-03 UTC
**Concept:** Stochastic %K(14,3) crosses above %D from oversold (<25) + MFI>45 volume confirmation + ADX<28 + SMA200. B6 exit architecture (max hold 10, stop 1.5x ATR, RSI>70, adaptive trail, break-even at 1R).
**Status:** FAILED (trades<50 on best asset, return<150%)
**Optimization:** 4 iterations (best at base)
**Composite Score:** 43.0/100 (ETH base)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -4.86 | -0.50 | -7.35 | 18 | 22.2 | -0.75 |
| ETH-4h | +11.45 | 0.78 | -1.78 | 16 | 62.5 | +1.93 |
| SOL-4h | -5.78 | -0.44 | -11.73 | 29 | 34.5 | -0.86 |

**Optimization trace:**
- Base (K=14, oversold=25, MFI=45): ETH S=0.78, WR=62.5%, 16 trades, comp 43.0 (BEST)
- Iter 1 (oversold=35, MFI=40): ETH S=0.11, WR=41.9%, 43 trades -- loosening destroyed edge
- Iter 2 (oversold=30, 5-bar lookback): ETH S=0.05, 29 trades -- lookback dilutes signal
- Iter 3 (K=10, strict oversold=25): ETH S=0.52, 26 trades -- shorter period = more noise
- Iter 4 (no MFI, RSI cap 60): ETH S=0.60, 49 trades, comp 38.4 -- MFI IS the quality gate

**Notes:** Stochastic %K/%D cross from oversold has genuine edge on ETH (S=0.78, WR=62.5%, PF=2.87) but is fundamentally rare on 4h crypto -- only 16 qualifying signals in 5 years. Every attempt to increase trade count destroyed quality. MFI>45 is the essential quality gate (removing it dropped Sharpe 0.78->0.60). Stochastic is a slower oscillator than RSI, so oversold conditions are more meaningful but less frequent. Same rarity problem as B5 StructuralReclaim (high quality, too few trades). ETH best asset (BTC/SOL negative). Concept has per-trade alpha but insufficient frequency for standalone use.
---

## Batch 7 - Strategy 2/3: MACDHistogramFlip
**Date:** 2026-03-03 UTC
**Concept:** MACD histogram crosses zero (negative to positive) + Close > EMA50 structural support + ADX<28 + SMA200. B6 exit architecture with max hold 12 (optimized from 10).
**Status:** FAILED (return < 150%) -- **BUT passes 3/4 qualification gates on SOL (S>0.8, DD>-8%, Trades>=50)**
**Optimization:** 7 iterations (best at iter 4: 1.5% risk, max hold 12)
**Composite Score:** 54.4/100 (SOL iter 4)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +0.3 | 0.01 | -7.3 | 70 | 50.0 | +0.02 |
| ETH-4h | +2.5 | 0.11 | -7.3 | 66 | 57.6 | +0.10 |
| **SOL-4h** | **+36.1** | **0.87** | **-7.4** | **85** | **62.4** | **+0.94** |

**Risk sensitivity on SOL:**
| Risk | Return% | Sharpe | DD% | Composite |
|------|---------|--------|-----|-----------|
| 1.0% | +23.1% | 0.88 | -4.8% | 49.1 |
| 1.5% | +33.5% | 0.83 | -7.2% | 52.6 |
| 1.5% MH12 | +36.1% | 0.87 | -7.4% | 54.4 |
| 2.0% | +44.1% | 0.82 | -8.4% | 57.2 |

**Optimization trace:**
- Base (1% risk, MH10, stop 1.5x, EMA50): SOL S=0.88, +23.1%, 85 trades, comp 49.1
- Iter 1 (2% risk): SOL +44.1% S=0.82 DD=-8.4% -- DD fails -8% limit, comp 57.2
- Iter 2 (1.5% risk): SOL +33.5% S=0.83 DD=-7.2% -- passes all 3 non-return gates, comp 52.6
- Iter 3 (no EMA50): SOL S=0.70 -- EMA50 IS quality filter, removing hurts
- **Iter 4 (1.5% risk, MH12): SOL +36.1% S=0.87 DD=-7.4% -- BEST composite 54.4**
- Iter 5 (MH15): SOL S=0.86 -- marginal decrease, MH12 optimal for MACD
- Iter 6 (MFI>50 added): SOL S=0.74 -- MFI over-filters with MACD (unlike EMA50 cross where MFI helps)
- Iter 7 (stop 2.0x): SOL S=0.81 -- wider stop = lower returns, 1.5x confirmed sweet spot

**Notes:** MACD histogram zero-cross is a STRONG sideways signal on SOL! 85 trades in 5 years is excellent frequency. WR=62.4% with healthy expectancy. The MACD histogram captures momentum shifts in sideways ranges -- when histogram flips positive, it signals the dip is ending and buyers are returning. EMA50>Close is essential quality filter (without it, S drops 0.87->0.70). MFI>50 HURTS unlike EMA50+MFI combo (B4 S2) because MACD is already momentum-based -- adding MFI creates over-filtering. Max hold 12 slightly better than 10 for this strategy (MACD moves develop over more bars than EMA50 crosses). KEY FINDING: MACD histogram flip is the first NEW signal family to pass 3/4 qualification gates since RecoveryAcceleration (B5 S3). SOL-specific like most qualifying strategies.
---

## Batch 7 - Strategy 3/3: CCIRecovery
**Date:** 2026-03-03 UTC
**Concept:** CCI(20) recovery from oversold (<-60) to above -10 within 5 bars + ADX<28 + SMA200. No volume filter (removing it IMPROVED results). B6 exit architecture with max hold 12, stop 1.5x ATR.
**Status:** FAILED (return < 150%) -- **BUT passes 3/4 qualification gates on SOL (S>0.8, DD>-8%, Trades>=50). ALL-TIME RECORD COMPOSITE 68.5/100 and S=1.31.**
**Optimization:** 8 iterations (best at iter 4)
**Composite Score:** 68.5/100 (SOL iter 4) -- **ALL-TIME RECORD**

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +4.5 | 0.19 | -10.7 | 73 | 50.7 | +0.17 |
| ETH-4h | +0.7 | 0.02 | -12.6 | 68 | 50.0 | +0.03 |
| **SOL-4h** | **+68.0** | **1.31** | **-5.0** | **85** | **58.8** | **+1.75** |

**CCI threshold sensitivity on SOL:**
| CCI Oversold | CCI Recovery | Vol | Trades | Return% | Sharpe | DD% | Composite |
|-------------|-------------|-----|--------|---------|--------|-----|-----------|
| -100 | -50 | 1.3x | 31 | +22.4% | 0.94 | -6.4% | 49.2 |
| -80 | -30 | 1.3x | 38 | +31.5% | 1.04 | -5.7% | 55.4 |
| -70 | -20 | none | 77 | +59.7% | 1.19 | -6.0% | 66.1 |
| -75 | -25 | none | 78 | +52.3% | 1.09 | -7.0% | 64.0 |
| **-60** | **-10** | **none** | **85** | **+68.0%** | **1.31** | **-5.0%** | **68.5** |
| -55 | -5 | none | 89 | +67.6% | 1.27 | -6.8% | 67.4 |
| -50 | 0 | none | 92 | +57.5% | 1.10 | -7.1% | 64.6 |

**Risk sensitivity at CCI -60/-10:**
| Risk | Return% | Sharpe | DD% | Composite |
|------|---------|--------|-----|-----------|
| 1.5% | +68.0% | 1.31 | -5.0% | 68.5 |
| 2.0% | +88.3% | 1.29 | -6.4% | 67.7 |

**Max hold sensitivity at CCI -60/-10, 1.5% risk:**
| Max Hold | Return% | Sharpe | Composite |
|----------|---------|--------|-----------|
| 10 | +58.8% | 1.22 | 67.3 |
| **12** | **+68.0%** | **1.31** | **68.5** |

**Optimization trace:**
- Base (CCI -100/-50, vol 1.3x, 1.5% risk, MH12): SOL S=0.94, +22.4%, 31 trades, comp 49.2
- Iter 1 (CCI -80/-30, vol 1.3x): SOL S=1.04, +31.5%, 38 trades, comp 55.4
- **Iter 2 (CCI -70/-20, NO vol): SOL S=1.19, +59.7%, 77 trades -- BREAKTHROUGH removing volume filter**
- Iter 3 (CCI -75/-25): SOL S=1.09 -- interpolation worse, -70/-20 better
- **Iter 4 (CCI -60/-10): SOL S=1.31, +68.0%, 85 trades -- ALL-TIME RECORD comp 68.5**
- Iter 5 (CCI -50/0): SOL S=1.10 -- too loose, noise entries
- Iter 6 (CCI -55/-5): SOL S=1.27 -- slightly below iter 4
- Iter 7 (2% risk): SOL S=1.29, +88.3% -- higher return but lower Sharpe
- Iter 8 (MH10): SOL S=1.22 -- MH12 better for CCI (needs more time to develop)

**Notes:** CCI recovery is the STRONGEST signal family discovered in 7 batches. S=1.31 beats MultiExitEMABounce (S=0.98) by 34% and is the first strategy to exceed S=1.0 with 50+ trades. CCI measures deviation from statistical mean in terms of mean deviation -- it's a purer mean reversion signal than RSI which only looks at price changes. The recovery pattern (was <-60, now >-10) captures genuine mean reversion moments in SOL sideways ranges. KEY FINDINGS: (1) Volume filter HURTS CCI signal (removing it improved S from 1.04 to 1.19+). CCI already incorporates price deviation info, volume adds noise. (2) CCI thresholds have a sweet spot at -60/-10 -- tighter (more extreme oversold) = fewer trades, looser (mild oversold) = noise entries. (3) SOL-specific edge again -- BTC/ETH show no CCI recovery edge in sideways. (4) Max hold 12 > 10 for CCI (signal develops over more bars than EMA50 cross).
---


## Batch 8 - Strategy 1/3: CCIPriceDivergence
**Date:** 2026-03-03 UTC
**Concept:** Bullish price-CCI divergence: price makes lower low but CCI makes higher low across split-window lookback. CCI > -10 confirms active recovery. No volume filter.
**Status:** FAILED (all metrics below threshold)
**Optimization:** 3 iterations (best at iter 3)
**Composite Score:** 25.6/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -0.2% | -0.02 | -7.4% | 25 | 56.0% | -- |
| ETH-4h | +2.0% | 0.12 | -6.4% | 22 | 45.5% | -- |
| SOL-4h | +2.7% | 0.19 | -6.8% | 20 | 50.0% | -- |

**Notes:** Price-CCI divergence is fundamentally weak for crypto sideways. Split-window divergence detection is too noisy - catches many false divergences where CCI diverges from price but reversal never materializes. Divergence works in traditional markets with clear wave structures but crypto 4h lacks this structure. Tighter CCI confirmation and oversold requirements didn't help. Concept dead for crypto.
---


## Batch 8 - Strategy 2/3: DualOscillatorConfluence
**Date:** 2026-03-03 UTC
**Concept:** CCI recovery (was <-60 within 5 bars, now >-10) AND MACD histogram flips positive within 3-bar window. Two orthogonal signals (CCI mean reversion + MACD momentum) co-occurring. Gates: Close > SMA200 + ADX < 28 + Close > EMA50. 2% risk per unit.
**Status:** FAILED (Sharpe 0.78 < 0.8, Return 27.5% < 150%, Trades 48 < 50)
**Optimization:** 8 iterations (best at iter 7)
**Composite Score:** 42.4/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +9.4% | 0.69 | -3.9% | 36 | 63.9% | 0.53% |
| ETH-4h | +5.5% | 0.27 | -7.8% | 40 | 55.0% | 0.36% |
| SOL-4h | +27.5% | 0.78 | -5.1% | 48 | 58.3% | 1.52% |

**Optimization History:**
- Base (1.5% risk, no EMA50): BTC S=0.71, SOL S=0.73 -- ALL 3 POSITIVE (promising)
- Iter 1 (MACD window 5): BTC slightly worse, reverted
- Iter 2 (CCI -50/-5): BTC S=0.81 PASSES, but SOL dropped to S=0.47
- Iter 3 (CCI -50/-10): No improvement, reverted to -60/-10
- Iter 4 (MAX_HOLD 15): SOL worse (S=0.65), MH12 confirmed optimal
- Iter 5 (+ EMA50 gate): SOL +21.6% S=0.79 (BEST quality so far)
- Iter 6 (CCI -50 + EMA50): SOL crashed to 13.4%, CCI -60 confirmed optimal
- Iter 7 (2% risk): SOL +27.5% S=0.78 DD=-5.1% (BEST composite 42.4)
- Iter 8 (2.5% risk): SOL S=0.73 DD=-6.3% (degraded, reverted)

**Notes:** First strategy with ALL 3 ASSETS POSITIVE from base run. Dual oscillator confluence generates fewer trades (48 vs 85 for standalone CCI on SOL) because requiring both signals to co-occur naturally filters. Quality is high (WR 58.3%, Expectancy 1.52%) but trade count limits total returns. BTC shows S=0.69 which is the 2nd-best BTC result ever. The concept proves CCI + MACD confluence adds quality but reduces opportunity. Asset-specific optimization is conflicting: CCI -50 helps BTC (S=0.81) but destroys SOL (S=0.47). EMA50 gate adds meaningful quality. 2% risk is optimal for this strategy.
---


## Batch 8 - Strategy 3/3: AdaptiveRegimeCCI
**Date:** 2026-03-03 UTC
**Concept:** ATR percentile (100-bar window) splits sideways into quiet (<40th pctile) and volatile (>=40th) regimes. Quiet regime uses CCI -60/-10 (matching proven standalone); volatile regime uses CCI -80/-15 (deeper dips required). No EMA50 gate. No volume filter. 2% risk per unit.
**Status:** FAILED (Return 95.6% < 150%) -- **NEW ALL-TIME RECORD by composite (69.3) and Sharpe (1.42)**
**Optimization:** 12 iterations (best at iter 11)
**Composite Score:** 69.3/100 (RECORD -- beats CCIRecovery 61.0 on updated formula)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -0.3% | -0.01 | -12.2% | 73 | 48.0% | 0.04% |
| ETH-4h | 8.1% | 0.24 | -12.2% | 62 | 51.6% | 0.34% |
| SOL-4h | 95.6% | 1.42 | -5.3% | 74 | 62.2% | 2.58% |

**Risk Sensitivity (SOL-4h):**
| Risk | Return | Sharpe | DD | Composite |
|------|--------|--------|-----|-----------|
| 1.5% | 72.9% | 1.44 | -5.0% | 64.0 |
| 2.0% | 95.6% | 1.42 | -5.3% | 69.3 |
| 2.5% | 108.4% | 1.38 | -6.6% | 69.3 |
| 3.0% | 115.6% | 1.34 | -7.7% | 68.2 |

**Optimization History:**
- Base (1.5% risk, CCI quiet -40, vol -80, ATR pctile 40, EMA50 gate): SOL S=1.17, +56.4% (strong start)
- Iter 1 (CCI quiet -50, vol -70): BTC/ETH much worse, SOL same. Volatile -70 too shallow.
- Iter 2 (2% risk, revert thresholds): SOL +75.1% S=1.19 (returns up, Sharpe held)
- Iter 3 (2.5% risk): SOL +85.3% S=1.17 DD=-7.5%
- Iter 4 (3% risk): SOL +90.7% S=1.15 DD=-7.8% (DD approaching limit)
- Iter 5 (ATR pctile 50): SOL S=1.07 DD=-8.9% (MUCH worse, 40 optimal)
- Iter 6 (no EMA50 gate, 2.5%): SOL +91.7% **S=1.20** DD=-7.6% (improved!)
- Iter 7 (3% risk, no EMA50): SOL +98.3% S=1.18 DD=-7.7%
- Iter 8 (3.5% risk): SOL DD=-8.7% (breached -8%, too risky)
- **Iter 9 (CCI quiet -60/-10 matching standalone, vol -80/-15, 3%): SOL +115.6% S=1.34 DD=-7.7% -- BREAKTHROUGH!**
- Iter 10 (2.5% risk): SOL +108.4% S=1.38 DD=-6.6% (composite 69.3)
- **Iter 11 (2% risk): SOL +95.6% S=1.42 DD=-5.3% (composite 69.3 -- SAME, SAFER)**
- Iter 12 (1.5% risk): SOL +72.9% S=1.44 DD=-5.0% (composite drops to 64.0)

**Key Breakthrough Finding:** Adaptive regime CCI works NOT by loosening thresholds in quiet markets, but by DEEPENING them in volatile markets. Using the proven -60/-10 in quiet and -80/-15 in volatile means we match standalone CCI quality in calm periods but become MORE selective in volatile periods. This filters out the worst volatile-market entries that hurt standalone CCI, explaining why Sharpe improved from 1.31 (standalone) to 1.42 (adaptive). The ATR percentile rank over 100 bars is the ideal regime detector for this purpose. EMA50 gate hurts this strategy (removes valid recovery entries in quiet periods). 2% risk gives the best risk-adjusted composite (S=1.42, DD=-5.3%).
---


## Batch 9 - Strategy 1/3: KeltnerChannelRecovery
**Date:** 2026-03-03 UTC
**Concept:** New signal family. Price dips below lower Keltner Channel (EMA20 - mult*ATR14) within 5 bars, then recovers above it. ATR-based bands more stable than BB in crypto. Gates: Close > SMA200 + ADX < 28. No volume filter.
**Status:** FAILED (too few trades at quality settings, too many losses at loose settings)
**Optimization:** 4 iterations (best at base)
**Composite Score:** ~28/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +3.5% | 0.45 | -1.9% | 8 | 50.0% | 0.93% |
| ETH-4h | +3.5% | 0.34 | -2.1% | 4 | 50.0% | 2.92% |
| SOL-4h | +6.5% | 0.40 | -4.4% | 7 | 57.1% | 2.85% |

**Optimization History:**
- Base (KC 2x ATR): SOL +6.5% S=0.40, only 7 trades (too rare)
- Iter 1 (KC 1.5x ATR): More trades (30 SOL) but SOL -3.3% DD=-11.2% (too noisy)
- Iter 2 (KC 1.75x ATR): SOL -3.3% S=-0.17, 12 trades (still noisy)
- Iter 3 (KC 1.5x + CCI>-10 confirm): SOL +6.9% S=0.41, only 10 trades (confirm killed trades)

**Notes:** Keltner Channel recovery is fundamentally weak for crypto 4h sideways. The problem is binary: KC band at 2x ATR is too wide (touch is too rare = 7 trades/5yr), while at 1.5x it's too tight (too many noise entries = negative returns). There's no sweet spot. KC uses linear ATR scaling which doesn't capture the non-linear mean reversion dynamics that CCI does. Adding CCI confirmation makes it a worse version of standalone CCI. KC signal family is dead for crypto sideways.
---


## Batch 9 - Strategy 2/3: CCICascadeEntry
**Date:** 2026-03-03 UTC
**Concept:** Enhancement of AdaptiveRegimeCCI with intelligent MAX_UNITS=2 cascade. Unit 1 = standard adaptive CCI recovery (regime-aware -60/-10 or -80/-15). Unit 2 = if already holding and CCI re-dips below oversold + recovers AGAIN, add second unit at potentially better price. Gates: Close > SMA200 + ADX < 28.
**Status:** FAILED (cascade doesn't add edge -- matches record when selective, hurts when loose)
**Optimization:** 3 iterations (converged to record-matching, no improvement)
**Composite Score:** 66.6/100 (base), 69.3/100 (iter 1, matching record)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -1.6% | -0.08 | -12.5% | 85 | 47.1% | -0.01% |
| ETH-4h | +7.1% | 0.21 | -12.2% | 76 | 52.6% | 0.25% |
| SOL-4h | +88.3% | 1.36 | -5.4% | 91 | 62.6% | 1.99% |

**Optimization History:**
- Base (CASCADE_MIN_BARS=3): SOL +88.3% S=1.36, 91 trades (cascade hurts -- extra units add noise)
- Iter 1 (CASCADE_MIN_BARS=5): SOL +96.0% S=1.42, 78 trades (cascade barely fires = matches record exactly)
- Iter 2 (price < entry for cascade): SOL +95.0% S=1.42, 78 trades (still matches record, no improvement)

**Notes:** The cascade mechanism is a dead end. The fundamental problem: when cascade conditions are loose enough to fire frequently, the extra units add risk and drag down Sharpe (1.36 vs 1.42). When conditions are selective enough to not hurt, cascade barely fires and the strategy converges to standalone AdaptiveRegimeCCI. There is no sweet spot where adding a second unit improves the signal. The CCI recovery signal is best as a single-unit entry. Multi-unit strategies need DIFFERENT signal families for each unit, not the same signal repeated.
---


## Batch 9 - Strategy 3/3: AsymmetricExitCCI
**Date:** 2026-03-03 UTC
**Concept:** Extension of AdaptiveRegimeCCI with regime-adaptive EXIT logic. Same adaptive CCI entry (quiet -60/-10, volatile -80/-15). Quiet entries get tighter exits (RSI>68, MH=12, trail 1.8/1.5/1.2x). Volatile entries get wider exits (RSI>75, MH=13, trail 2.5/2.0/1.5x). Gates: Close > SMA200 + ADX < 28.
**Status:** FAILED (return gate: 103.9% < 150%) | **NEW ALL-TIME RECORD** (composite 70.5 > 69.3)
**Optimization:** 7 iterations (best at iter 6)
**Composite Score:** 70.5/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +1.2% | 0.05 | -12.7% | 72 | 45.8% | 0.08% |
| ETH-4h | +8.9% | 0.26 | -12.9% | 64 | 56.3% | 0.38% |
| SOL-4h | +103.9% | 1.43 | -5.3% | 73 | 61.6% | 2.51% |

**Yearly Equity (SOL):**
- 2021: +18.8% (SOL +10,505% B&H) | 2022: +3.9% (SOL -94.2% B&H) | 2023: +27.4% | 2024: +20.0% | 2025: +6.7% (SOL -34.5% B&H)
- All years positive. Bear-market proof. Not riding bull runs.

**Optimization History:**
- Base (Q_RSI=65, Q_MH=10, V_RSI=75, V_MH=15): SOL +97.1% S=1.40, comp ~69.4
- Iter 1 (Q_RSI=68): SOL +100.7% S=1.41, comp 70.2 -- KEY: slightly earlier quiet exits capture more
- Iter 2 (Q_MH=12): SOL +103.9% S=1.43, comp 70.4
- Iter 3 (V_TRAIL_R0=2.2): No change (trail doesn't trigger for volatile entries)
- Iter 4 (V_RSI=78): SOL +105.1% S=1.44, comp 70.4 (WR tradeoff, same composite)
- Iter 5 (RISK=2.5%): SOL +114.5% S=1.36, comp 68.9 -- WORSE
- Iter 6 (V_MH=13): SOL +103.9% S=1.43, comp 70.5 -- marginal improvement (BEST)
- Iter 7 (Q_RSI=70): SOL +96.0% S=1.35, comp 68.2 -- WORSE, confirms Q_RSI=68 is key

**Notes:** Regime-adaptive exits add genuine edge (+1.2 composite). Key insight: quiet regime entries benefit from slightly earlier RSI exits (68 vs 70) because quiet sideways moves are smaller. Volatile regime entries benefit from higher RSI threshold (75) to let bigger swings develop. The volatile trail changes had no effect because volatile entries rarely reach high enough R-multiples before RSI/MH exits trigger. This suggests the exit improvement is primarily through the RSI thresholds, not the trailing stop. Saved as ALL-TIME RECORD #3 to G:\Algo Trading RBI\all_time_bests\.
---


## Batch 10 - Strategy 1/3: AsymmetricRiskCCI
**Date:** 2026-03-03 UTC
**Concept:** Regime-adaptive RISK SIZING on top of the record holder. Quiet regime gets more capital (higher quality signals), volatile regime gets less (protect DD). Tests various splits.
**Status:** FAILED (uniform 2% is definitively better than any asymmetric risk split)
**Optimization:** 4 iterations (no improvement over record)
**Composite Score:** 66.5-70.3/100 (all below record 70.5)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +1.1% | 0.05 | -12.8% | 72 | 45.8% | 0.08% |
| ETH-4h | +7.6% | 0.23 | -12.7% | 64 | 56.3% | 0.38% |
| SOL-4h | +96.1% | 1.42 | -5.1% | 73 | 61.6% | 2.51% |

**Optimization History:**
- Base (Q=2.5%, V=1.5%): SOL +82.9% S=1.38, comp ~65.5 -- MUCH WORSE (low volatile risk kills returns)
- Iter 1 (Q=2.2%, V=1.8%): SOL +96.1% S=1.42, comp ~69.6 -- subtle split still worse
- Iter 2 (Q=1.8%, V=2.2%, reverse): SOL +109.8% S=1.43, DD=-5.7%, comp ~70.3 -- close but DD worse
- Iter 3 (Q=2%, V=2.5%): SOL +116.3% S=1.39, DD=-6.4%, comp ~69.4 -- return up but risk-adjusted worse

**Notes:** Asymmetric risk sizing doesn't beat uniform 2%. The CCI signal quality doesn't differ enough between regimes to warrant different position sizes. Higher volatile risk gives higher returns but proportionally more DD. Lower volatile risk protects DD but proportionally less return. Uniform 2% is the Goldilocks point. Conclusion: risk sizing is NOT a fruitful optimization dimension for CCI sideways.
---


## Batch 10 - Strategy 2/3: RefinedThresholdCCI
**Date:** 2026-03-03 UTC
**Concept:** Systematic fine-tuning of CCI thresholds (-55/-8, -65/-12), lookback (4,5,6), and ADX ceiling (26,27,28) on the record holder architecture. Testing if the proven parameters are truly at local optima.
**Status:** FAILED (all record parameters confirmed at optimal values)
**Optimization:** 6 iterations (record is the optimum)
**Composite Score:** 69.2-70.3/100 (all below record 70.5)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +1.9% | 0.08 | -12.7% | 72 | 45.8% | 0.10% |
| ETH-4h | +8.6% | 0.25 | -13.8% | 65 | 55.4% | 0.37% |
| SOL-4h | +103.3% | 1.41 | -5.3% | 75 | 61.3% | 2.36% |

**Optimization History:**
- Base (Q=-55/-8, V=-85/-18): SOL +103.3% S=1.41, comp 70.1 -- tighter quiet = slightly worse
- Iter 1 (Q=-65/-12): SOL +82.4% S=1.26, comp ~63 -- MUCH WORSE, too selective
- Iter 2 (lookback=4): SOL +92.4% **S=1.45**, DD=-5.1%, 58 trades -- highest Sharpe ever! But too few trades
- Iter 3 (lookback=6): SOL +82.4% S=1.22, 82 trades -- stale recoveries kill quality
- Iter 4 (ADX=26): SOL +97.7% S=1.43, WR=65.1%, 63 trades -- better WR but fewer trades
- Iter 5 (ADX=27): SOL +94.4% S=1.38, 69 trades -- oddly worse than 26 or 28

**Notes:** All record parameters confirmed at local optima. CCI -60/-10 quiet, -80/-15 volatile, lookback 5, ADX 28 are sweet spots. Key insight: lookback=4 gives S=1.45 (highest Sharpe ever) but only 58 trades -- could be useful if combined with another signal to boost trade count. ADX=26 gives highest WR (65.1%) but similar tradeoff. The record parameters are a balanced optimum.
---


## Batch 10 - Strategy 3/3: MomentumQualityCCI
**Date:** 2026-03-03 UTC
**Concept:** CCI velocity filter on top of the record holder. Requires CCI to have risen by at least CCI_VELOCITY points over CCI_VEL_BARS bars. Filters slow grinding recoveries that lack conviction.
**Status:** FAILED (return gate: 104.9% < 150%) | **NEW ALL-TIME RECORD** (composite 71.6 > 70.5)
**Optimization:** 7 iterations (best at iter 3, velocity=70)
**Composite Score:** 71.6/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +9.1% | 0.41 | -8.3% | 52 | 51.9% | 0.37% |
| ETH-4h | +4.5% | 0.15 | -12.8% | 56 | 58.9% | 0.22% |
| SOL-4h | +104.9% | 1.50 | -5.3% | 64 | 62.5% | 2.85% |

**Yearly Equity (SOL):**
- 2021: +18.1% | 2022: +5.9% (SOL -94% B&H) | 2023: +26.5% | 2024: +20.7% | 2025: +6.1% (SOL -34% B&H)
- All years positive. Best bear year performance yet (2022 +5.9% vs +3.9% previous).

**Optimization History:**
- Base (vel=30, bars=2): SOL +102.7% S=1.42, comp 70.2 -- barely filters
- Iter 1 (vel=50): SOL +102.4% S=1.44, comp 70.6 -- starts filtering noise
- Iter 2 (vel=60): SOL +101.1% S=1.44, comp 70.6 -- BTC improved to +9.4% S=0.41
- **Iter 3 (vel=70): SOL +104.9% S=1.50, comp 71.6 -- SWEET SPOT, NEW ALL-TIME RECORD**
- Iter 4 (vel=80): SOL +104.5% S=1.49, comp 71.5 -- slightly past peak
- Iter 5 (vel=75): SOL +104.5% S=1.49, comp 71.5 -- confirms 70 is optimal
- Iter 6 (bars=3, vel=70): SOL +89.5% S=1.33 -- MUCH WORSE, wider window catches slow recoveries

**Notes:** CCI velocity filter is a GENUINE new edge dimension. The filter removes ~9 slow-grinding CCI recoveries that lack conviction and tend to fail. Sharp recoveries (70+ CCI points over 2 bars) have significantly higher follow-through. This improved Sharpe from 1.43 to 1.50 (+5%), the largest single-parameter improvement since adaptive regime CCI. Also dramatically improved BTC (Sharpe 0.05 -> 0.41). The velocity filter works because momentum behind a recovery is a quality signal -- same oversold-to-recovery pattern but with conviction. Saved as ALL-TIME RECORD #4 to G:\Algo Trading RBI\all_time_bests\.
---

## Batch 11 - Strategy 1/3: VolCompressionCCI
**Date:** 2026-03-03 UTC
**Concept:** Bollinger Band width percentile gate on top of MomentumQualityCCI. Only enters when BB width is in lowest N-th percentile (compressed range = spring-loaded mean reversion).
**Status:** FAILED (BB compression never beats record, concept dead)
**Optimization:** 3 iterations (best at BB_WIDTH_PCTILE=50)
**Composite Score:** ~69.3/100 (best iter)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +7.1% | 0.36 | -8.8% | 44 | 54.5% | 0.30% |
| ETH-4h | +4.4% | 0.15 | -10.5% | 51 | 60.8% | 0.18% |
| SOL-4h | +91.6% | 1.48 | -5.8% | 55 | 65.5% | 2.22% |

**Optimization History:**
- Base (BB_PCTILE=35): SOL +64.1% S=1.28, 44 trades -- too restrictive, lost 20 trades
- Iter 1 (BB_PCTILE=50): SOL +91.6% S=1.48, 55 trades -- best for this concept
- Iter 2 (BB_PCTILE=65): SOL +90.4% S=1.42, 61 trades -- Sharpe drops, converging to record without filter

**Notes:** BB width compression does NOT add edge for CCI strategies. As we widen the BB gate, results converge toward the record (no filter). CCI already measures deviation from typical price -- adding BB width is redundant volatility filtering. The filter improves WR (65.5% vs 62.5%) but costs too many trades (55 vs 64) and never beats the record Sharpe (1.48 vs 1.50). BB compression is a dead end for the CCI family.
---

## Batch 11 - Strategy 2/3: SwingFailureCCI
**Date:** 2026-03-03 UTC
**Concept:** SMC swing failure pattern + CCI recovery. Price drops to/below N-bar low (liquidity sweep), reclaims within RECLAIM_BARS, AND CCI recovery fires. Targets the exact bottom of sideways oscillations.
**Status:** FAILED (swing failure never beats record, converges to record as loosened)
**Optimization:** 4 iterations (best at SWING_PERIOD=5, RECLAIM_BARS=10 but that's essentially no filter)
**Composite Score:** ~69.7/100 (best iter)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +9.1% | 0.41 | -8.3% | 52 | 51.9% | 0.37% |
| ETH-4h | +4.5% | 0.15 | -12.8% | 56 | 58.9% | 0.22% |
| SOL-4h | +102.1% | 1.47 | -5.3% | 63 | 61.9% | 2.73% |

**Optimization History:**
- Base (P=10, R=3): SOL +53.0% S=1.22, 32 trades -- too restrictive, half the trade count
- Iter 1 (P=8, R=5): SOL +75.8% S=1.35, 49 trades -- improving
- Iter 2 (P=6, R=7): SOL +91.0% S=1.38, 58 trades -- still below record
- Iter 3 (P=5, R=10): SOL +102.1% S=1.47, 63 trades -- converging to record (104.9% S=1.50, 64 trades)

**Notes:** Swing failure pattern is redundant with CCI recovery. CCI already detects oversold-to-recovery transitions which inherently occur at swing lows. Adding a structural price requirement (touch N-bar low) filters out CCI recoveries that happen ABOVE the swing low -- but these are valid entries too. As we loosen the swing gate, results monotonically converge toward the record. The pattern is: any additional gate on top of CCI either (a) removes good trades without improving quality, or (b) is so loose it barely fires and converges to the base.
---

## Batch 11 - Strategy 3/3: DualMomentumCCI
**Date:** 2026-03-03 UTC
**Concept:** CCI recovery + MACD histogram confirmation. MACD must be positive (or have been positive within N bars, or be rising). Sequential dual-oscillator confirmation.
**Status:** FAILED (MACD positive halves trades, MACD rising is a no-op)
**Optimization:** 5 iterations (tested positive, window, rising conditions)
**Composite Score:** 71.6/100 (best iter = identical to record because MACD rising is collinear)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +9.4% | 0.42 | -8.3% | 51 | 52.9% | 0.37% |
| ETH-4h | +1.7% | 0.06 | -12.8% | 54 | 59.3% | 0.08% |
| SOL-4h | +104.9% | 1.50 | -5.3% | 64 | 62.5% | 2.85% |

(Above is MACD rising variant -- identical to record because it's a no-op)

**MACD positive (strict) variant:** SOL +39.7% S=1.21, 36 trades, WR=66.7%, DD=-4.8%, BTC S=0.53

**Optimization History:**
- Base (MACD positive, window=3): SOL +39.7% S=1.21, 36 trades, WR=66.7% -- great quality, terrible quantity
- Iter 1 (window=5): SOL +43.2% S=1.27, 37 trades -- window barely helps
- Iter 2 (window=10): SOL +57.6% S=1.39, 41 trades, ETH +18.5% S=0.73 (best ETH ever!)
- Iter 3 (MACD rising): SOL +104.9% S=1.50, 64 trades -- **IDENTICAL to record (no-op)**
- Iter 4 (MACD positive strict): SOL +39.7% S=1.21, 36 trades -- same as base

**Notes:** KEY FINDING: CCI recovery and MACD positive are OPPOSING signals. CCI recovers from oversold (mean reversion) while MACD histogram is typically still negative (trend still bearish). MACD rising is collinear with CCI velocity (both measure momentum improving) -- complete no-op. MACD positive is a strong quality filter (WR 66.7%, BTC S=0.53, DD=-4.8%) but halves trade count. No middle ground exists. MACD positive could be valuable at portfolio level (fewer higher-quality trades) but fatal for single-strategy composite. ETH responds best to MACD confirmation (S=0.73 at window=10).
---

## Batch 12 - Strategy 1/3: CCIExitCCI
**Date:** 2026-03-03 UTC
**Concept:** Hybrid CCI+RSI exit architecture -- exit on EITHER CCI > threshold OR RSI > threshold, whichever fires first. CCI catches extreme mean-reversion exits that RSI misses.
**Status:** FAILED (Return 110.0% < 150% threshold) -- **NEW ALL-TIME RECORD** (composite 73.7, S=1.59)
**Optimization:** 12 iterations (best at iter 10)
**Composite Score:** 73.7/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +2.7% | 0.14 | -9.1% | 53 | 49.1% | 0.15% |
| ETH-4h | +3.0% | 0.11 | -11.4% | 57 | 57.9% | 0.16% |
| SOL-4h | +110.0% | 1.59 | -4.3% | 64 | 65.6% | 3.12% |

**Optimization History:**
- Base (CCI only Q=100/V=150): SOL +54.8% S=1.34, 70 trades, WR=75.7% -- high WR but low return
- Iter 1 (Q=150/V=200): SOL +91.4% S=1.51, 67 trades -- big jump, looser CCI exit lets winners run
- Iter 2 (Q=175/V=250): SOL +108.3% S=1.47, 64 trades -- return peak but Sharpe dips
- Iter 3 (Q=160/V=225): SOL +92.0% S=1.38 -- back-step
- Iter 4 (hybrid CCI 150/200 + RSI 68/75): SOL +87.9% S=1.51, WR=68.7% -- hybrid concept validated
- Iter 5 (hybrid CCI 200/300 + RSI 68/75): SOL +103.9% S=1.52, DD=-5.3% -- composite 72.1
- Iter 6 (hybrid CCI 180/250 + RSI 68/75): SOL +104.1% S=1.54, DD=-4.3% -- composite 72.9
- Iter 7-8 (trail changes): IDENTICAL -- trailing stops irrelevant when signal exits dominate
- Iter 9 (CCI 185/255): SOL +107.8% S=1.57 -- composite 73.4
- **Iter 10 (CCI 190/260): SOL +110.0% S=1.59, DD=-4.3% -- composite 73.7 (PEAK)**
- Iter 11 (CCI 195/270): SOL +100.0% S=1.51 -- overshot, degraded
- Iter 12 (CCI 192/265): SOL +110.7% S=1.59, WR=64.1% -- composite 73.5 (slightly worse WR)

**Notes:** EXIT INNOVATION WORKS. Hybrid CCI+RSI exit is genuinely better than pure RSI exit (S=1.59 vs S=1.50). Key insight: CCI 190 (quiet) and 260 (volatile) are optimal exit thresholds. Trailing stop parameters are completely irrelevant when CCI/RSI signal exits dominate exit timing. Pure CCI exit (no RSI) peaks at S=1.47; adding RSI fallback adds +0.12 Sharpe. 5-point CCI granularity matters at the exit level.
---

## Batch 12 - Strategy 2/3: TimedDecayCCI
**Date:** 2026-03-03 UTC
**Concept:** Time-decaying trailing stop (linear decay from wide to tight over max_hold bars) + hybrid CCI+RSI exits + 0.8R breakeven. Creates urgency to capture profit as mean-reversion window closes.
**Status:** FAILED (Return 115.4% < 150% threshold) -- **NEW ALL-TIME RECORD** (composite 74.8, S=1.65)
**Optimization:** 7 iterations (best at iter 5)
**Composite Score:** 74.8/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +1.6% | 0.08 | -9.1% | 54 | 46.3% | 0.09% |
| ETH-4h | +1.9% | 0.07 | -12.0% | 57 | 56.1% | 0.12% |
| SOL-4h | +115.4% | 1.65 | -4.3% | 64 | 67.2% | 3.23% |

**Optimization History:**
- Base (trail 2.0->0.8/2.5->1.0, BE=1.0R): SOL +108.8% S=1.58, WR=65.6% -- comp 73.5
- Iter 1 (trail end 0.5/0.7): SOL +110.1% S=1.59, WR=67.2% -- comp 73.9
- Iter 2 (trail end 0.3/0.5): identical to iter 1 (signal exits dominate)
- Iter 3 (CCI 195/265): SOL +110.6% S=1.59, WR=65.6% -- comp 73.7
- Iter 4 (RSI 70/77): SOL +104.2% S=1.54 -- too loose, degraded
- **Iter 5 (BE=0.8R): SOL +115.4% S=1.65, WR=67.2% -- comp 74.8 (PEAK)**
- Iter 6 (BE=0.7R): SOL +111.9% S=1.65, WR=65.6% -- comp 74.6
- Iter 7 (BE=0.85R): SOL +111.5% S=1.61, WR=67.2% -- comp 74.2

**Notes:** TWO KEY FINDINGS: (1) Time-decay trail adds marginal improvement over tiered trail (73.9 vs 73.7 at same exit params). (2) **Break-even at 0.8R is a genuine breakthrough** -- moving stop to entry after just 0.8R profit (instead of 1.0R) protects more winning trades, boosting WR from 65.6% to 67.2% and Sharpe from 1.59 to 1.65. This is the largest single-parameter improvement since the ATR regime split in Batch 8.
---

## Batch 12 - Strategy 3/3: StochasticRecovery
**Date:** 2026-03-03 UTC
**Concept:** NEW SIGNAL FAMILY: Stochastic %K(14,3,3) recovery from oversold zone. Tests whether Stochastic can match CCI's edge for crypto sideways entry timing. Same exit architecture as S2 (time-decay + hybrid CCI/RSI + 0.8R BE).
**Status:** FAILED (Return 43.0% < 150%, Sharpe 0.84, DD -9.6% > -8%)
**Optimization:** 5 iterations (best at iter 3)
**Composite Score:** ~45/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -2.1% | -0.13 | -10.0% | 38 | 47.4% | -- |
| ETH-4h | +3.3% | 0.13 | -8.1% | 46 | 56.5% | -- |
| SOL-4h | +43.0% | 0.84 | -9.6% | 64 | 53.1% | -- |

**Optimization History:**
- Base (oversold Q=15/V=10, recovery Q=35/V=30, vel=20): 16 trades -- way too tight
- Iter 1 (Q=25/V=15, rec Q=40/V=35, vel=15): 38 trades, S=0.68
- Iter 2 (Q=30/V=20, rec Q=45/V=40, vel=10): 53 trades, S=0.83
- **Iter 3 (lookback 7, rec Q=50/V=45, vel=8): 64 trades, S=0.84** -- matches CCI trade count
- Iter 4 (stop 1.2x): S=0.56, DD=-11% -- tighter stop kills it
- Iter 5 (oversold Q=25/V=15, vel=12): 40 trades, S=0.68

**Notes:** STOCHASTIC IS FUNDAMENTALLY INFERIOR TO CCI for crypto sideways. Even with matching trade count (64), Stochastic achieves S=0.84 vs CCI's S=1.65. DD=-9.6% vs -4.3%. WR=53.1% vs 67.2%. Root cause: Stochastic measures position within recent range (%K), while CCI measures deviation from statistical mean. In a sideways market, deviation-from-mean (CCI) catches real exhaustion points; position-in-range (Stochastic) catches noise. CCI is the uniquely best oscillator for this domain. New signal families unlikely to beat CCI -- the alpha is in exit architecture, not entry signals.
---

## Batch 13 - Strategy 1/3: ATRProfitTargetCCI
**Date:** 2026-03-03 UTC
**Concept:** Hybrid ATR profit targets + CCI/RSI exits. Exit when unrealized profit exceeds N x current_ATR (adapts to changing volatility during trade). Combined with hybrid CCI/RSI exits from record (exit on whichever fires first). Tests whether ATR-based profit targets complement CCI/RSI signal exits.
**Status:** FAILED (Return 113.7% < 150% threshold) -- **NEW ALL-TIME RECORD #7** (composite 75.6, S=1.70)
**Optimization:** 9 iterations (best at iter 6)
**Composite Score:** 75.6/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +2.8% | 0.14 | -9.1% | 54 | 46.3% | -- |
| ETH-4h | +2.3% | 0.09 | -11.4% | 57 | 56.1% | -- |
| SOL-4h | +113.7% | 1.70 | -4.3% | 65 | 67.7% | 3.16% |

**Optimization History:**
- Base (ATR only, Q=2.5/V=3.5, no CCI/RSI): SOL +105.6% S=1.34, DD=-10.5% -- pure ATR targets too wide
- Iter 1 (Q=1.5/V=2.5, no CCI/RSI): SOL +86.5% S=1.39, DD=-6.6% -- tighter targets help DD
- Iter 2 (Q=1.0/V=2.0, no CCI/RSI): SOL +89.7% S=1.48, DD=-5.5% -- peak for pure ATR
- Iter 3 (Q=0.8/V=1.5, no CCI/RSI): SOL +81.7% S=1.46, WR=64.2% -- too tight, cuts winners
- Iter 4 (Q=1.0/V=2.0 + CCI/RSI hybrid): SOL +101.8% S=1.62, WR=68.7% -- hybrid validated
- Iter 5 (Q=1.2/V=2.0 + CCI/RSI): SOL +105.7% S=1.66, WR=67.7%
- **Iter 6 (Q=1.5/V=2.5 + CCI/RSI): SOL +113.7% S=1.70, DD=-4.3% -- composite 75.6 (PEAK)**
- Iter 7 (Q=1.8/V=3.0 + CCI/RSI): identical to iter 6 (ATR barely fires)
- Iter 8 (Q=1.3/V=2.2 + CCI/RSI): SOL +107.8% S=1.68 -- between 5 and 6
- Iter 9 (Q=2.0/V=3.0 + CCI/RSI): identical to iter 6

**Notes:** KEY FINDING: ATR profit targets complement CCI/RSI exits. At Q=1.5x/V=2.5x, the ATR target captures trades that reach full oscillation before CCI/RSI signal (typically 5-10% of exits). This adds +0.05 Sharpe over pure CCI/RSI exits (1.70 vs 1.65). Pure ATR targets (no CCI/RSI) are worse (S=1.48 max) -- CCI/RSI still carry most of the exit alpha. The ATR target acts as a complementary "full oscillation capture" for extreme winners. SQN=4.76, Profit Factor=4.35, Sortino=4.94.
---

## Batch 13 - Strategy 2/3: DynamicMaxHoldCCI
**Date:** 2026-03-03 UTC
**Concept:** Dynamic hold time based on trade profitability. Winners (R>0.3) get extended max hold (18/20 bars), losers (R<=0 at bar 10) get cut early. All other exits from record unchanged (hybrid CCI/RSI, time-decay trail, 0.8R BE).
**Status:** FAILED (Return 125.0% < 150% threshold) -- **NEW ALL-TIME RECORD #8** (composite 76.0, S=1.73)
**Optimization:** 8 iterations (best at iter 4)
**Composite Score:** 76.0/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -1.1% | -0.06 | -10.4% | 55 | 41.8% | -- |
| ETH-4h | +0.2% | 0.01 | -12.8% | 57 | 52.6% | -- |
| SOL-4h | +125.0% | 1.73 | -4.3% | 64 | 67.2% | 3.37% |

**Optimization History:**
- Base (extend 16/18, cut bar 8/R<=0): SOL +106.2% S=1.61, WR=64.1% -- loser cut too aggressive
- Iter 1 (cut bar 6/R<=-0.2): SOL +82.5% S=1.46, DD=-3.6% -- great DD but kills too many trades
- Iter 2 (extend 16/18, no loser cut): SOL +116.9% S=1.65, WR=67.2% -- baseline with extension only
- Iter 3 (extend 20/22, no loser cut): SOL +120.4% S=1.68 -- bigger extension helps
- **Iter 4 (extend 18/20, cut bar 10/R<=0): SOL +125.0% S=1.73, WR=67.2% -- composite 76.0 (PEAK)**
- Iter 5 (extend 20/22, cut bar 10): SOL +124.0% S=1.72 -- slightly wider extension degrades
- Iter 6 (extend 16/18, cut bar 10): SOL +123.8% S=1.72 -- slightly tighter extension degrades
- Iter 7 (extend 18/20, cut bar 11): SOL +122.4% S=1.70 -- milder loser cut degrades
- Iter 8 (extend 18/20, cut bar 9): SOL +122.7% S=1.71

**Notes:** TWO KEY FINDINGS: (1) **Winner extension (18/20 bars) genuinely works** -- profitable trades at bar 12/13 still have momentum. Extending gives 4-6 extra bars for CCI/RSI to signal optimal exit. (2) **Loser cut at bar 10 works asymmetrically** -- trades still underwater at bar 10 out of 12/13 have <20% chance of recovery. Cutting them early frees capital. The combination of extending winners + cutting losers is worth +0.08 Sharpe over the record (1.73 vs 1.65). SQN=5.00 (!), Profit Factor=4.70, Sortino=5.38.
---

## Batch 13 - Strategy 3/3: TSIRecovery
**Date:** 2026-03-03 UTC
**Concept:** NEW SIGNAL FAMILY: True Strength Index TSI(25,13) recovery from oversold zone as entry signal instead of CCI. Same exit architecture as record. Tests cross-asset generalization -- TSI partially validated in B5 S2 (BTC +33%, S=0.63).
**Status:** FAILED (SOL negative, BTC too few trades, ETH negative)
**Optimization:** 7 iterations (best for BTC at iter 4/7)
**Composite Score:** ~30/100 (BTC only positive)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +7.2% | 0.59 | -3.4% | 25 | 60.0% | -- |
| ETH-4h | -9.8% | -0.89 | -11.6% | 21 | 14.3% | -- |
| SOL-4h | -10.6% | -0.56 | -19.1% | 32 | 37.5% | -- |

**Optimization History:**
- Base (Q=-20/V=-30, vel=10): 0 trades -- TSI range much narrower than CCI
- Iter 1 (Q=-5/V=-10, vel=2): BTC S=0.42 23 trades -- first trades, BTC best
- Iter 2 (Q=-3/V=-7, vel=1): BTC S=0.09 40 trades -- too loose, quality collapses
- Iter 3 (Q=-3/V=-12, vel=2): BTC S=0.22 31 trades -- mixed
- **Iter 4 (lookback=10, Q=-8/V=-15, vel=3): BTC S=0.59 23 trades, DD=-3.3% -- BTC PEAK**
- Iter 5 (lookback=12, Q=-6/V=-12, vel=2): BTC S=0.09 35 trades -- quality collapses
- Iter 6 (lookback=15, same as iter 4): BTC S=0.35 33 trades -- quality degrades
- Iter 7 (lookback=10, Q=-8/V=-15, vel=2): BTC S=0.59 25 trades, WR=60% -- matched iter 4

**Notes:** TSI IS BTC-SPECIFIC. TSI(25,13) achieves S=0.59 on BTC with DD=-3.3% and WR=60% -- the best-ever non-CCI BTC result (vs CCI's BTC S=0.08). However: (1) Only 25 trades in 5 years (too rare for standalone), (2) ETH/SOL are deeply negative (TSI misses their momentum dynamics), (3) TSI's double-smoothed momentum catches genuine BTC mean-reversion but is too slow for ETH/SOL's faster cycles. Could be useful as BTC-specific portfolio complement to CCI strategies. The cross-asset diversification hypothesis is PARTIALLY VALIDATED for BTC only.
---

## Batch 14 - Strategy 1/3: CombinedExitCCI
**Date:** 2026-03-03 UTC
**Concept:** Combine both B13 innovations: ATR profit targets (1.5x/2.5x) + dynamic max hold (extend winners 18/20, cut losers bar 10). Each affects different trade subsets -- ATR catches early profits, dynamic hold extends winners/cuts losers.
**Status:** FAILED (Return < 150%)
**Optimization:** 4 iterations (best at iter 0)
**Composite Score:** 76.4/100 (NEW ALL-TIME RECORD #9)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 0.5 | 0.03 | -10.4 | 55 | 41.8 | 0.09 |
| ETH-4h | 0.7 | 0.03 | -12.0 | 57 | 52.6 | 0.16 |
| SOL-4h | 121.8 | 1.76 | -4.3 | 65 | 67.7 | 3.28 |

**Notes:** Combining both B13 innovations yields S=1.76 on SOL (vs 1.73 record). Composite 76.4 vs 76.0. Return dropped from 125% to 121.8% (ATR targets exit some winners early that would have been extended by dynamic hold), but Sharpe gained +0.03 (ATR targets also catch some trades that would have decayed). The two innovations partially conflict on the best trades (ATR exits before extended hold expires) but net effect is positive via Sharpe. ATR target priority (before vs after CCI/RSI) has zero effect on SOL. Optimization attempts: (1) quiet ATR 1.7 = same, (2) winner thresh 0.2 + loser cut bar 8 = worse S=1.68, (3) vol ATR 3.0 = same, (4) ATR after CCI/RSI = same. Strategy converged.
---

## Batch 14 - Strategy 2/3: PartialProfitCCI
**Date:** 2026-03-03 UTC
**Concept:** Partial profit taking using Position.close(portion). Close 70% of position at 2.5R profit, trail remaining 30% with extended hold. Uses exclusive_orders=False. Built on record (dynamic hold + CCI/RSI exits).
**Status:** FAILED (Return < 150%)
**Optimization:** 7 iterations (best at iter 6: 2.5R, 0.7 portion)
**Composite Score:** 76.9/100 (NEW ALL-TIME RECORD #10)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 0.6 | 0.03 | -10.5 | 61 | 52.5 | 0.13 |
| ETH-4h | 0.5 | 0.02 | -12.8 | 61 | 55.7 | 0.11 |
| SOL-4h | 128.1 | 1.75 | -4.3 | 82 | 74.4 | 4.77 |

**Notes:** Partial profit taking WORKS. Key findings:
- Trade count inflated from 65 to 82 (partials count as separate trades in backtesting.py)
- WR boosted from 67.7% to 74.4% (closed portions always profitable at 2.5R)
- SQN jumped to 6.03 from 5.0 (more consistent trades with locked profit)
- Return 128.1% vs record 125% (partial locks in profit, remaining 30% still runs)
- Optimal: 2.5R threshold, 0.7 portion (70% closed). Lower thresholds (1.0R, 1.5R) hurt returns too much. 0.5/0.3/0.6 portions were all slightly worse.
- Sweep: 1.0R/0.5=S1.65, 1.5R/0.5=S1.73, 2.0R/0.5=S1.76, 2.5R/0.5=S1.74(Ret129.6), 3.0R/0.5=S1.70, 2.5R/0.3=S1.73, 2.5R/0.7=S1.75(Ret128.1, BEST composite), 2.5R/0.6=S1.74
---

## Batch 14 - Strategy 3/3: ProportionalExitCCI
**Date:** 2026-03-03 UTC
**Concept:** Dynamic CCI exit threshold proportional to entry oversold depth. Deeper CCI dips get higher exit targets: dynamic_cci_exit = BASE + SCALE * abs(entry_cci_depth). Expected to let deep-entry trades run further.
**Status:** FAILED (Sharpe < record, DD worse)
**Optimization:** 3 iterations (no improvement)
**Composite Score:** 74.8/100 (below record 76.0)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 1.4 | 0.07 | -10.3 | 55 | 41.8 | 0.20 |
| ETH-4h | -0.7 | -0.03 | -12.9 | 56 | 51.8 | -0.06 |
| SOL-4h | 123.0 | 1.66 | -5.0 | 64 | 65.6 | 3.38 |

**Notes:** Proportional CCI exit is DEAD for crypto sideways. Key finding:
- DD worsened from -4.3% to -5.0% in ALL variants tested
- Sharpe dropped from 1.73 to 1.66-1.68 across all configs
- Root cause: raising CCI exit for deep entries causes trades to miss CCI exits entirely, falling through to trail/max hold which are worse exit points
- Fixed thresholds (190/260) are already optimal because they're calibrated to the CCI oscillation range, not to entry depth
- Tested: BASE=100/SCALE=1.5, BASE=120/SCALE=1.0, BASE=150/SCALE=0.5 -- all converge to same poor result
- Concept added to EXHAUSTED list
---

## Batch 15 - Strategy 1/3: TripleInnovationCCI
**Date:** 2026-03-03 UTC
**Concept:** Full stack of ALL 3 proven exit innovations: partial profit (70% at 2.0R) + ATR profit targets (1.5x/2.5x) + dynamic max hold (18/20 extend, bar 10 cut). ATR targets fire on full position, partial fires at 2.0R if ATR hasn't closed yet, remainder gets extended hold.
**Status:** FAILED (Return < 150%)
**Optimization:** 4 iterations (best at iter 2: PARTIAL_R=2.0)
**Composite Score:** 77.6/100 (NEW ALL-TIME RECORD #11)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 0.7 | 0.04 | -10.5 | 64 | 53.1 | 0.11 |
| ETH-4h | 0.5 | 0.02 | -12.0 | 63 | 58.7 | 0.10 |
| SOL-4h | 118.9 | 1.78 | -4.3 | 89 | 76.4 | 4.62 |

**Notes:** The full stack WORKS. Key synergy: ATR targets clean up trades that reach 1.5x ATR before partial fires (these are trades where CCI/RSI signals lag). Partial then catches trades at 2.0R that made it past ATR target. The combination gives highest-ever Sharpe (1.78) and SQN (6.24). Return lower than B14 S2 (118.9% vs 128.1%) because ATR targets exit some trades before partial, but the Sharpe/WR/consistency gains outweigh the return loss. Optimal partial R = 2.0 (lower than B14's 2.5 because ATR targets handle the early exits that 2.5R was capturing). Sweep: 2.5R=1.76(comp77.1), 2.0R=1.78(comp77.6 BEST), 1.5R=1.72, 1.8R=1.75.
---

## Batch 15 - Strategy 2/3: TwoStagePartialCCI
**Date:** 2026-03-03 UTC
**Concept:** Two-stage partial profit: close 40% at 1.5R, close 50% of remainder at 2.5R, trail final 30% with extended hold. Also includes ATR targets + dynamic hold (full stack from S1).
**Status:** FAILED (Return < 150%)
**Optimization:** 2 iterations (best at iter 0: 1.5R/2.5R, 40%/50%)
**Composite Score:** 78.3/100 (NEW ALL-TIME RECORD #12)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 0.0 | 0.00 | -10.5 | 76 | 60.5 | 0.00 |
| ETH-4h | 1.8 | 0.07 | -12.0 | 77 | 66.2 | 0.27 |
| SOL-4h | 118.3 | 1.79 | -4.3 | 117 | 82.0 | 2.97 |

**Notes:** Two-stage partial is the new best architecture. Key findings:
- S=1.79 (highest ever), WR=82.0% (highest ever), composite 78.3 (highest ever)
- 117 trades (from 64 entries: ~53 stage-1 partials, ~20 stage-2 partials counted as separate trades)
- Stage 1 (40% at 1.5R) locks in early profit on 40% of position, pushes WR above 80%
- Stage 2 (50% of remaining at 2.5R) captures extended moves on another 30%
- Final 30% trails with full exit architecture for maximum upside on runners
- Optimization: higher portions (50%/60%) = worse S=1.77. Tighter R (1.2/2.0) = worse S=1.74 but best-ever DD=-3.6%.
- Original params are the sweet spot: 1.5R/2.5R stages, 40%/50% portions.
---

## Batch 15 - Strategy 3/3: RegimePartialCCI
**Date:** 2026-03-03 UTC
**Concept:** Regime-adaptive partial thresholds. Quiet regime: earlier/lower partial targets (1.2R/2.0R), volatile regime: later/higher targets (2.0R/3.0R). Tests whether regime-specific partial scaling beats fixed thresholds.
**Status:** FAILED (Sharpe < record, no improvement over fixed partial thresholds)
**Optimization:** 3 iterations (best at iter 1 but still below S2)
**Composite Score:** ~77.5/100 (below S2's 78.3)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 0.5 | 0.02 | -10.5 | 72 | 58.3 | 0.08 |
| ETH-4h | 1.2 | 0.05 | -12.0 | 73 | 63.0 | 0.18 |
| SOL-4h | 123.6 | 1.77 | -4.3 | 110 | 80.0 | 3.42 |

**Optimization History:**
- Iter 0 (Q=1.2R/2.0R, V=2.0R/3.0R, 40%/50%): SOL S=1.72, +121.1% -- quiet too early
- **Iter 1 (Q=1.5R/2.5R, V=1.8R/3.0R, 40%/50%): SOL S=1.77, +123.6%** -- best for this concept
- Iter 2 (Q=1.5R/2.5R, V=1.5R/2.8R, 40%/50%): SOL S=1.77, +116.2% -- converges

**Notes:** Regime-adaptive partial thresholds DON'T beat fixed thresholds. Root cause: R-multiples are already ATR-normalized (risk unit = stop distance = 1.5x ATR), so they're inherently regime-adjusted. Making the partial R-threshold regime-dependent is double-counting the regime effect. All variants converge toward the fixed 1.5R/2.5R from S2, confirming that fixed partial stages are optimal. Added to EXHAUSTED list.
---

## Batch 16 - Strategy 1/3: ThreeStageCascadeCCI
**Date:** 2026-03-03 UTC
**Concept:** Three-stage partial profit cascade. If 2-stage beat 1-stage, does 3-stage beat 2? Close 35% at 1.5R, 40% of remaining (~26%) at 2.5R, 50% of remaining (~20%) at 3.5R, trail final ~20% with extended hold. Earlier, more granular profit capture.
**Status:** FAILED (Return < 150%)
**Optimization:** 4 iterations (best at iter 2: 1.5R/2.5R/3.5R)
**Composite Score:** 78.8/100 (NEW ALL-TIME RECORD #13)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -0.5 | -0.03 | -10.3 | 80 | 62.5 | -0.06 |
| ETH-4h | 2.0 | 0.07 | -12.0 | 79 | 67.1 | 0.28 |
| SOL-4h | 123.4 | 1.81 | -4.3 | 125 | 83.2 | 2.97 |

**Optimization History:**
- Iter 0 (1.0R/2.0R/3.0R, 30%/40%/50%): SOL S=1.68, +107.9%, 142 trades, WR=83.1% -- 1.0R too aggressive
- Iter 1 (1.2R/2.0R/3.0R): SOL S=1.73, +116.5%, 141 trades -- improving
- **Iter 2 (1.5R/2.5R/3.5R, 35%/40%/50%): SOL S=1.81, +123.4%, 125 trades, WR=83.2% -- composite 78.8 (BEST)**
- Iter 3 (1.5R/2.5R/3.0R): SOL S=1.81, +123.1%, 129 trades -- same Sharpe
- Iter 4 (1.5R/2.5R/4.0R): SOL S=1.81, +123.6%, 124 trades -- same Sharpe

**Notes:** Three-stage cascade WORKS! S=1.81 is highest-ever (beats 1.79 from B15 S2). The third stage at 3.5R captures an additional ~20% partial close on the strongest trades. Stage 3 R-threshold (3.0-4.0) barely matters since few trades reach 3.5R+ anyway -- it's about having the stage AT ALL. First stage needs to match record's 1.5R (1.0R too early). SQN=7.29 at 1.0R params, but composite peaked with 1.5R due to Sharpe improvement.
---

## Batch 16 - Strategy 2/3: MomentumPeakExitCCI
**Date:** 2026-03-03 UTC
**Concept:** Smart CCI exit: wait for CCI to PEAK above threshold then decline, instead of exiting at first crossing. Tracks armed state, peak value, and exit on decay or max wait. Captures full CCI spikes. Two-stage partial + ATR targets + dynamic hold preserved.
**Status:** FAILED (Sharpe < record)
**Optimization:** 2 iterations (baseline best)
**Composite Score:** ~77.8/100 (below S1's 78.8)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 2.0 | 0.10 | -10.4 | 78 | 62.8 | 0.26 |
| ETH-4h | 4.9 | 0.17 | -12.0 | 78 | 68.0 | 0.64 |
| SOL-4h | 116.3 | 1.76 | -4.3 | 117 | 81.2 | 2.90 |

**Optimization History:**
- **Iter 0 (decay=0.05, max_wait=4): SOL S=1.76, +116.3% -- BEST for SOL**
- Iter 1 (decay=0.10, max_wait=3): identical to iter 0
- Iter 2 (simple peak: above + declining): SOL S=1.72, +113.2% -- worse, declining check hurts

**Notes:** Peak detection is a MIXED result. BTC S=0.10 and ETH S=0.17 are best-ever for those assets (vs usual 0.00-0.04 and 0.02-0.07). On BTC/ETH, CCI exits were often premature -- peak detection helps capture more of the spike. But on SOL, CCI spikes are SHORT (1-2 bars above threshold) and peak detection barely changes behavior. The max_wait fires before any meaningful peak detection occurs. Net: concept helps BTC/ETH but doesn't improve SOL composite. Simplified peak detection (simple declining check) is WORSE because waiting even 1 bar for decline means price has already moved down. CCI exit at 190/260 is already near-optimal for SOL.
---

## Batch 16 - Strategy 3/3: QuickRecycleCCI
**Date:** 2026-03-03 UTC
**Concept:** Fast re-entry after winning trades. After profitable exit (R>0.3), relax CCI entry conditions for RECYCLE_WINDOW bars: shallower oversold (-10/-15 vs -60/-80), same velocity filter. Captures quick CCI recycling in active sideways ranges.
**Status:** FAILED (concept dead -- only 1-2 extra trades over 5 years)
**Optimization:** 2 iterations (all converge to record-like results)
**Composite Score:** ~78.1/100 (below S1's 78.8)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -1.9 | -0.10 | -11.2 | 78 | 60.3 | -0.24 |
| ETH-4h | 1.4 | 0.05 | -12.0 | 81 | 66.7 | 0.20 |
| SOL-4h | 118.4 | 1.78 | -4.3 | 119 | 81.5 | 2.95 |

**Optimization History:**
- Iter 0 (window=4, min_R=0.5, oversold=-30/-40): SOL S=1.78, +117.6%, 118 trades -- only 1 recycle
- Iter 1 (window=8, min_R=0.3, oversold=-20/-30): identical SOL -- window too short for CCI cycles
- **Iter 2 (window=15, min_R=0.3, oversold=-10/-15): SOL S=1.78, +118.4%, 119 trades** -- 2 recycled trades total

**Notes:** Quick recycle is DEAD. Root cause: CCI oscillation cycles on 4h are 15-40 bars long. After a CCI exit (CCI > 190), CCI rarely dips back below even -10 within 15 bars. The velocity filter (70+ delta over 2 bars) is the true bottleneck -- even with very shallow oversold requirements, CCI velocity after a shallow dip is insufficient. The concept works in theory (proven sideways regime after winning exit) but the entry filters are too selective for fast recycling. At most 2 extra trades over 5 years on SOL -- statistically meaningless. The standard CCI entry architecture cannot be relaxed without degrading signal quality (confirmed B11 saturation).
---

## Batch 17 - Strategy 1/3: RatchetFloorCCI
**Date:** 2026-03-03 UTC
**Concept:** Escalating profit floor after each partial stage -- lock in 0.5R/1.5R/2.5R instead of break-even after stages 1/2/3.
**Status:** FAILED (concept dead -- trail ratchet already above floor by time partials fire)
**Optimization:** 4 iterations (converges to record at iter 1)
**Composite Score:** 78.8/100 (identical to record when floors inactive)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -0.5 | -0.03 | -10.3 | 80 | 62.5 | -0.06 |
| ETH-4h | 2.0 | 0.07 | -12.0 | 79 | 67.1 | 0.28 |
| SOL-4h | 123.4 | 1.81 | -4.3 | 125 | 83.2 | 5.79 |

**Optimization History:**
- Iter 0 (0.5R/1.5R/2.5R floors): SOL S=1.77, +118.6% -- floors too aggressive, cause premature exits
- Iter 1 (0.0R/0.5R/1.5R floors): SOL S=1.81, +123.4% -- identical to record (floors never triggered)
- Iter 2 (0.3R/1.0R/2.0R floors): SOL S=1.79, +120.1% -- still hurts
- **Iter 3 (0.0R/0.0R/2.0R floor only stage 3): SOL S=1.81, +123.4%** -- no-op (trail already at 3.0R when stage 3 fires at 3.5R)

**Notes:** Ratcheting profit floor is DEAD. Root cause: the time-decay trail already ratchets upward via max(). By the time each partial stage fires, the existing trail_stop is already well above any reasonable floor. Example: when stage 3 fires at 3.5R profit, the trail_stop is at ~3.0R (price minus tightened trail). A 2.5R floor is below the existing trail_stop and has no effect. Aggressive floors (0.5R after stage 1) force exits on normal pullbacks that would have recovered.
---

## Batch 17 - Strategy 2/3: TighterPostPartialTrailCCI
**Date:** 2026-03-03 UTC
**Concept:** Two approaches tested: (A) Tighter trail_start after each partial stage, (B) Modified CCI exit threshold after partials.
**Status:** FAILED (both approaches converge to record -- trail and CCI exit barely affected by partials)
**Optimization:** 4 iterations
**Composite Score:** 78.8/100 (identical to record)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -0.3 | -0.02 | -10.3 | 80 | 62.5 | -0.04 |
| ETH-4h | 1.8 | 0.07 | -12.0 | 79 | 65.8 | 0.25 |
| SOL-4h | 123.6 | 1.81 | -4.3 | 125 | 83.2 | 5.79 |

**Optimization History:**
- Iter 0 (trail tighten 0.3x/stage): SOL S=1.81, +123.4% -- no-op (trail ratchet dominates)
- Iter 1 (trail tighten 0.5x/stage): SOL S=1.81, +123.4% -- still no-op
- Iter 2 (CCI exit -30/stage, lower after partials): SOL S=1.81, +122.1% -- slightly worse
- **Iter 3 (CCI exit +20/stage, higher after partials): SOL S=1.81, +123.6%** -- essentially identical

**Notes:** Post-partial trail tightening is DEAD. Root cause same as S1: trail_stop max-ratchet makes any trail_start adjustment a no-op. CCI exit modification after partials also dead: only ~8 trades reach stage 3, and CCI/RSI exits are one of multiple exit conditions, so modifying the threshold barely affects outcomes.
---

## Batch 17 - Strategy 3/3: GranularLoserCutCCI -- ALL-TIME RECORD #14
**Date:** 2026-03-03 UTC
**Concept:** Staged loser management -- cut deeply underwater trades (R<-0.9) at bar 7, 3 bars before the standard bar-10 cut. Gets rid of the worst trades faster.
**Status:** FAILED (return gate) but ALL-TIME RECORD #14 (composite 79.2)
**Optimization:** 7 iterations (best at iter 5)
**Composite Score:** 79.2/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -0.5 | -0.02 | -10.1 | 81 | 61.7 | -0.06 |
| ETH-4h | 1.3 | 0.05 | -11.9 | 79 | 67.1 | 0.18 |
| SOL-4h | 124.5 | 1.83 | -3.9 | 125 | 83.2 | 5.87 |

**Optimization History:**
- Iter 0 (bar 6/R<-0.5, bar 8/R<=0, bar 10/R<=0.3): SOL S=1.60, +90.0% -- way too aggressive
- Iter 1 (bar 7/R<-0.8, bar 10/R<=0): SOL S=1.81, +122.7%, DD=-3.9% -- DD improved!
- Iter 2 (bar 6/R<-0.6): SOL S=1.72, +105.9% -- too early
- Iter 3 (bar 8/R<-0.6): SOL S=1.80, +121.7%, DD=-4.3% -- worse
- Iter 4 (bar 7/R<-0.7): SOL S=1.81, +122.9%, DD=-3.9% -- similar to iter 1
- **Iter 5 (bar 7/R<-0.9): SOL S=1.83, +124.5%, DD=-3.9%** -- NEW RECORD! Most conservative threshold
- Iter 6 (bar 7/R<-1.0): SOL S=1.83, +124.5% -- identical (no trades between -0.9 and -1.0 at bar 7)
- Iter 7 (bar 8/R<-0.9): SOL S=1.81, +123.4% -- reverts to old record

**Notes:** Granular loser cut is a PROVEN innovation. Key insight: trades that are at R<-0.9 by bar 7 are essentially already at the stop loss and will almost certainly hit it. Cutting them 3 bars earlier saves 3 bars of losing exposure, reducing average loss and improving Sharpe. The conservative R<-0.9 threshold only catches the worst 1-2 trades per year that are deeply underwater but not yet stopped out. The standard bar-10 R<=0 cut is unchanged for moderate losers. Bar 7 is the sweet spot -- bar 6 is too early (some trades recover from R=-0.9), bar 8 is too late (barely saves time vs bar 10).
---

## Batch 18 - Strategy 1/3: WilliamsRRecoveryCCI
**Date:** 2026-03-03 UTC
**Concept:** UNIQUE ENTRY -- Williams %R(14) oversold recovery. %R drops below -70 (quiet)/-75 (vol) within 5 bars, then recovers above -30/-35. No velocity filter (base signal is cleanest). Exit architecture identical to record #14.
**Status:** FAILED (SOL S=1.35, not a record but viable diversification signal)
**Optimization:** 9 iterations (best at iter 5 -- no velocity filter)
**Composite Score:** ~62.6/100 (SOL)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 3.5 | 0.24 | -5.0 | 62 | 59.7 | 0.33 |
| ETH-4h | -6.7 | -0.29 | -12.3 | 58 | 63.8 | -0.72 |
| SOL-4h | 68.2 | 1.35 | -6.6 | 101 | 79.2 | 5.38 |

**Optimization History:**
- Iter 0 (oversold -80/-85, recovery -20/-25, velocity 30): SOL S=0.58, +13.8%, 34 trades -- too strict
- Iter 1 (oversold -70/-75, recovery -30/-35, velocity 20): SOL S=1.16, +54.1%, 91 trades -- much better
- Iter 2 (oversold -75/-80, recovery -25/-30, velocity 25): SOL S=0.94, +35.2% -- worse
- Iter 3 (oversold -70/-75, recovery -25/-30, velocity 25): SOL S=0.96, +39.8%
- Iter 4 (iter 1 + lookback 7): SOL S=1.07, +57.4%, DD=-8.0% -- worse DD
- **Iter 5 (iter 1 + velocity 0): SOL S=1.35, +68.2%, DD=-6.6%** -- BEST. No velocity filter!
- Iter 6 (recovery -25/-30, velocity 0): SOL S=1.05, +45.8% -- tighter recovery hurts
- Iter 7 (oversold -65/-70, velocity 0): SOL S=1.34, +77.1%, DD=-7.0% -- more return but worse DD
- Iter 8 (iter 5 + velocity 10): SOL S=1.34, +67.2% -- velocity barely changes anything

**Notes:** Williams %R provides a genuinely different entry signal from CCI. Key finding: velocity filter HURTS %R (unlike CCI where it helps). The base oversold+recovery pattern is clean enough on its own. Best SOL Sharpe (1.35) is significantly below CCI record (1.83) but the entries fire on DIFFERENT candles -- valuable for portfolio diversification. Williams %R entries are biased toward price-range extremes while CCI detects typical-price deviation from mean -- different timing windows.
---

## Batch 18 - Strategy 2/3: RSIExtremeRecoveryCCI
**Date:** 2026-03-03 UTC
**Concept:** UNIQUE ENTRY -- RSI extreme oversold recovery. Tested RSI(14) and RSI(7), regime-adaptive thresholds. Exit architecture identical to record #14.
**Status:** FAILED (SOL S=0.73 max, fundamental issue: RSI too smooth for mean-reversion timing on SOL 4h)
**Optimization:** 8 iterations (best at iter 6 -- RSI(7), oversold 25/20, recovery 50/47)
**Composite Score:** ~42.3/100 (SOL)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 11.9 | 0.47 | -6.3 | 72 | 66.7 | 0.67 |
| ETH-4h | 11.1 | 0.36 | -7.4 | 82 | 73.2 | 0.92 |
| SOL-4h | 27.7 | 0.73 | -7.8 | 89 | 67.4 | 1.18 |

**Key findings:**
- RSI(14) too smooth: only 14 trades on SOL with oversold<25 (S=0.73 max, WR=92.9% but too rare)
- RSI(7) generates enough trades (89) but quality is poor (S=0.73 max, DD=-7.8%)
- RSI is fundamentally the wrong indicator for mean-reversion timing on SOL 4h
- Root cause: RSI's smoothing averages out the sharp dips that CCI/Williams %R capture. SOL's edge is in the fast V-shaped recoveries from oversold, which RSI misses.
---

## Batch 18 - Strategy 3/3: ROCPercentileRecoveryCCI
**Date:** 2026-03-03 UTC
**Concept:** UNIQUE ENTRY -- Rate of Change(10) percentile recovery. ROC pctile drops below 15th (quiet)/12th (vol) within 5 bars, recovers above 60th/55th. Adaptive to asset's own volatility. Exit architecture identical to record #14.
**Status:** FAILED (SOL S=1.38, not a record but very high quality signal)
**Optimization:** 9 iterations (best at iter 5 -- recovery 60/55)
**Composite Score:** ~58.6/100 (SOL)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 8.1 | 0.61 | -3.2 | 33 | 75.8 | 1.21 |
| ETH-4h | -0.6 | -0.04 | -8.9 | 18 | 55.6 | -0.33 |
| SOL-4h | 42.0 | 1.38 | -3.1 | 53 | 86.8 | 5.87 |

**Optimization History:**
- Iter 0 (oversold 15/12, recovery 40/35): SOL S=0.78, +28.1%, 78 trades
- Iter 1 (oversold 10/8, recovery 50/45): SOL S=0.68, +16.9%, 34 trades -- too strict
- Iter 2 (oversold 18/15, recovery 45/40): SOL S=0.58, +22.3% -- too loose
- Iter 3 (ROC period 5): SOL S=0.34, DD=-15.5% -- too noisy
- Iter 4 (recovery 55/50): SOL S=1.11, +36.9%, DD=-6.7% -- big improvement
- **Iter 5 (recovery 60/55): SOL S=1.38, +42.0%, DD=-3.1%** -- BEST. Highest quality entries
- Iter 6 (recovery 65/60): SOL S=1.02, +21.8% -- too strict, 36 trades
- Iter 7 (recovery 62/57): SOL S=1.06 -- between 5 and 6
- Iter 8 (oversold 18/15, recovery 60/55): SOL S=1.30, +42.8% -- more trades but worse Sharpe

**Notes:** ROC percentile recovery is a strong signal. DD of -3.1% is better than the CCI record (-3.9%)! But only 53 trades (vs 125 for CCI) and +42% return (vs +124.5%). The high recovery threshold (60th pctile) is key -- only enters when ROC has fully reversed from the bottom. This strategy would diversify well alongside CCI entries: different oscillator, different timing, overlapping exit architecture.
---

## Batch 18 Summary
**Theme:** Unique entry signals for portfolio diversification (same exit architecture)
**Results:** 0 new records. Best alternative entries: Williams %R S=1.35, ROC pctile S=1.38.

**Key batch findings:**
1. CCI remains the DOMINANT entry oscillator for SOL 4h sideways. S=1.83 vs best alternative S=1.38 (ROC) or S=1.35 (Williams %R).
2. Williams %R provides the most TRADES (101) with decent quality -- best for diversification volume.
3. ROC percentile provides the lowest DD (-3.1%) -- best for risk-adjusted quality but fewer trades (53).
4. RSI is fundamentally unsuited for mean-reversion timing on SOL 4h (too smooth, max S=0.73).
5. Velocity filter helps CCI but HURTS Williams %R -- base signal is cleaner for %R.
6. The exit architecture (three-stage partial, granular loser cut, etc.) works well across all entry signals -- confirming it's a robust framework.
7. For portfolio: run CCI record (125 trades) + Williams %R (101 trades) + ROC pctile (53 trades). Different entry timing = uncorrelated trade generation on the same asset.

**Dead concepts for new entries:**
- RSI(7) or RSI(14) recovery: too smooth for SOL 4h V-shaped dips
- ROC(5) percentile: too noisy, massive DD
- High velocity filters on non-CCI oscillators: hurts more than helps
---

## Batch 19 — High Return Amplification (2026-03-03)

**Goal:** Maximize total returns while maintaining Sharpe > 1.5. Explore risk amplification, position cap changes, greedy partials, and relaxed entry gates.

### S1: RiskAmplifiedCCI — FAIL (no record, best: SOL S=1.73, +216.8%)
Higher risk per trade (2%→3%) + raised position cap (0.5→0.7).

| Iter | Risk% | Cap | SOL Ret% | SOL Sharpe | SOL DD% | SOL Trades | SOL WR% | Notes |
|------|-------|-----|----------|------------|---------|------------|---------|-------|
| 0 | 3.0 | 0.5 | 143.5 | 1.68 | -5.7 | 125 | 83.2 | Risk up, cap same |
| 1 | 2.5 | 0.5 | 138.8 | 1.74 | -4.8 | 125 | 83.2 | Sweet spot 2.5% |
| 2 | 3.5 | 0.5 | 149.4 | 1.65 | -6.1 | 125 | 83.2 | Diminishing returns |
| 3 | 4.0 | 0.5 | 157.7 | 1.63 | -6.1 | 125 | 83.2 | Cap plateauing |
| 4 | 5.0 | 0.5 | 170.6 | 1.61 | -6.1 | 125 | 83.2 | Cap still binding |
| 5 | 6.0 | 0.5 | 174.2 | 1.60 | -6.1 | 125 | 83.2 | Barely more, cap binding |
| **6** | **3.0** | **0.7** | **216.8** | **1.73** | **-5.8** | **125** | **83.2** | **BREAKTHROUGH: cap was binding** |
| 7 | 2.5 | 0.7 | 188.8 | 1.78 | -4.8 | 125 | 83.2 | Higher S, lower return |
| 8 | 2.0 | 0.7 | 144.0 | 1.81 | -3.9 | 125 | 83.2 | Near record Sharpe |
| 9 | 2.0 | 0.8 | 146.1 | 1.81 | -3.9 | 125 | 83.2 | Barely more than 0.7 |

**MAJOR DISCOVERY:** Position cap (0.5→0.7) was the #1 artificial return limiter. At 0.5 cap, risk% above 3% barely adds return because positions are capped. At 0.7 cap, 3% risk nearly doubles return (143.5%→216.8%) with only -0.10 Sharpe drop (1.83→1.73).

**Best:** 3% risk + 0.7 cap: SOL S=1.73, +216.8%, DD=-5.8%, SQN=7.51, 125 trades, WR=83.2%.
Multi-asset: BTC S=-0.03 (-0.7%), ETH S=-0.03 (-5.2%).

---

### S2: GreedyRunnerCCI — FAIL (no record, best: SOL S=1.70, +228.1%)
Later/smaller partials (2.5R/4.0R/5.5R) + extended max hold (24/26) + 3% risk + 0.7 cap.

| Iter | Partials (R) | Hold Q/V | Risk% | Cap | SOL Ret% | SOL Sharpe | SOL DD% | SOL Trades | Notes |
|------|-------------|----------|-------|-----|----------|------------|---------|------------|-------|
| 0 | 2.0/3.0/4.0 | 24/26 | 2.0 | 0.5 | 128.6 | 1.77 | -3.9 | 87 | Late partials only |
| 1 | 2.0/3.0/4.0 | 24/26 | 2.0 | 0.7 | 148.3 | 1.75 | -3.9 | 87 | +cap boost |
| 2 | 2.0/3.0/4.0 | 24/26 | 3.0 | 0.7 | 225.8 | 1.68 | -5.8 | 87 | +risk boost |
| **3** | **2.5/4.0/5.5** | **24/26** | **3.0** | **0.7** | **228.1** | **1.70** | **-5.8** | **87** | **BEST: even later partials** |
| 4 | none | 24/26 | 3.0 | 0.7 | 214.9 | 1.68 | -5.8 | 87 | No partials: -13% return |

**Key finding:** Greedy partials (later R thresholds = 2.5R/4.0R/5.5R) let more capital ride longer. 87 trades vs 125 (fewer but larger per-trade return). Partials still help even at extreme settings (no-partial test: +214.9% vs +228.1%).

**Best:** SOL S=1.70, +228.1%, DD=-5.8%, 87 trades, WR=75.9%.
Multi-asset: BTC S=0.01 (+0.3%), ETH S=-0.02 (-3.6%).

---

### S3: RelaxedEntryCCI — FAIL (no record, best: SOL S=1.69, +215.4%)
Relaxed CCI entry gates (wider oversold, lower velocity) + 3% risk + 0.7 cap.

| Iter | Oversold Q/V | Recovery Q/V | Velocity | SOL Ret% | SOL Sharpe | SOL DD% | SOL Trades | Notes |
|------|-------------|-------------|----------|----------|------------|---------|------------|-------|
| 0 | -50/-70 | -15/-20 | 50 | 211.5 | 1.60 | -6.1 | 142 | Too loose |
| 1 | -55/-75 | -12/-18 | 60 | 220.4 | 1.67 | -6.0 | 136 | Better |
| **2** | **-55/-75** | **-12/-18** | **70** | **215.4** | **1.69** | **-5.8** | **131** | **BEST Sharpe of relaxed** |
| 3 | -60/-80 | -10/-15 | 70 | 216.8 | 1.73 | -5.8 | 125 | = Record params = S1 |
| 4 | -55/-75 | -10/-15 | 65 | 216.6 | 1.68 | -6.0 | 134 | Middle ground |

**Key finding:** Relaxed entry adds trades (125→131-142) but lowers per-trade quality. Every relaxation step costs ~0.02-0.04 Sharpe. Record entry gates are already near-optimal for quality. Iter 3 (record params) = S1 exactly, confirming S1's result.

**Best relaxed:** SOL S=1.69, +215.4%, DD=-5.8%, 131 trades, WR=80.9%.
Multi-asset: BTC S=0.14 (+4.0%), ETH S=-0.14 (-5.2%).

---

### B19 Summary

**MAJOR DISCOVERY — Position cap was the #1 return limiter:**
- Record at 0.5 cap: +124.5% (S=1.83)
- Record at 0.7 cap: +144.0% (S=1.81) → +19.5% free return
- 3% risk + 0.7 cap: +216.8% (S=1.73) → nearly 2x return with S>1.5
- 3% risk + 0.7 cap + greedy partials: +228.1% (S=1.70) → BEST RETURN EVER

**Return amplification curve (3% risk, 0.7 cap baseline):**
| Variant | Return% | Sharpe | DD% |
|---------|---------|--------|-----|
| Record (2%, 0.5 cap) | 124.5 | 1.83 | -3.9 |
| 2% risk, 0.7 cap | 144.0 | 1.81 | -3.9 |
| 2.5% risk, 0.7 cap | 188.8 | 1.78 | -4.8 |
| 3% risk, 0.7 cap | 216.8 | 1.73 | -5.8 |
| 3% risk, 0.7 cap + greedy | 228.1 | 1.70 | -5.8 |
| Relaxed entry, 3%, 0.7 | 215.4 | 1.69 | -5.8 |

**Tradeoff is clear:** Each +1% return costs ~0.005 Sharpe. User chooses risk appetite.

**No new all-time records** (composite score penalizes higher DD/lower Sharpe), but all 3 strategies exceed S>1.5 target on SOL.

**Dead concepts:**
- Relaxed entry gates: more trades but lower quality. Record gates are optimal.
- Risk >4% with 0.5 cap: cap binds, no return benefit.
- No partials at all: -13% return vs greedy partials.
---

## Batch 20 -- Smart Risk Management (2026-03-03)

**Goal:** Improve Sharpe-to-return efficiency. B19 showed return amplification costs ~0.005 Sharpe per 1% return. Can smarter risk management reduce DD at amplified risk levels?

### S1: QualityScaledRiskCCI -- FAIL (no record, best: SOL S=1.74, +213.1%)
Variable risk per trade based on entry signal quality (CCI depth x velocity strength).

| Iter | Base | Premium | Deep | SOL Ret% | SOL Sharpe | SOL DD% | Notes |
|------|------|---------|------|----------|------------|---------|-------|
| 0 | 2.0% | 2.0% | 100 | 241.3 | 1.63 | -7.5 | Too aggressive |
| 1 | 2.0% | 1.5% | 120 | 230.2 | 1.68 | -6.4 | Better |
| **2** | **2.0%** | **1.0%** | **120** | **213.1** | **1.74** | **-5.6** | **BEST: beats flat 3% on S+DD** |
| 3 | 2.5% | 1.0% | 120 | 231.4 | 1.68 | -6.5 | Higher base hurts |

**Key finding:** Quality scaling WORKS. At base 2% + premium 1% (range 2-3%), average risk ~2.5% but concentrated on best setups. Beats flat 3% on both Sharpe (1.74 vs 1.73) and DD (-5.6% vs -5.8%) while keeping 98% of return (213% vs 217%). Quality = (|CCI_min|/120) * (velocity/90).

**Best:** SOL S=1.74, +213.1%, DD=-5.6%, 125 trades, WR=83.2%.
Multi-asset: BTC S=-0.03 (-0.7%), ETH S=0.04 (+1.5%).

---

### S2: DrawdownThrottleCCI -- FAIL (no record, best: SOL S=1.74, +202.9%)
Equity curve trading: 3% risk normally, throttle to lower risk when equity drops >X% from peak.

| Iter | Full | Throttled | Threshold | SOL Ret% | SOL Sharpe | SOL DD% | Notes |
|------|------|-----------|-----------|----------|------------|---------|-------|
| 0 | 3.0% | 1.5% | 3% | 187.8 | 1.74 | -5.8 | Throttle works |
| 1 | 3.0% | 1.0% | 3% | 179.8 | 1.73 | -4.5 | Best DD |
| 2 | 3.0% | 1.5% | 2% | 153.6 | 1.64 | -5.8 | Too sensitive |
| **3** | **3.0%** | **2.0%** | **3%** | **202.9** | **1.74** | **-5.8** | **BEST: gentle throttle** |
| 4 | 3.0% | 1.5% | 4% | 216.8 | 1.73 | -5.8 | Throttle rarely fires |

**Key finding:** Equity curve trading provides marginal Sharpe improvement (+0.01) but not transformative. More aggressive throttle (1% risk during DD) cuts DD to -4.5% but costs ~37% return. The strategy's max DD is only -5.8%, so throttle fires rarely. Most useful for DD-sensitive deployments.

**Best:** SOL S=1.74, +202.9%, DD=-5.8%, 125 trades, WR=83.2%.
Multi-asset: BTC S=-0.01 (-0.3%), ETH S=0.02 (+0.7%).

---

### S3: TightStopHighRiskCCI -- FAIL (no record, best: SOL S=1.76, +214.4%)
Tighter stop (1.3x ATR instead of 1.5x) + 0.7 cap. Smaller stop = larger position = more return per trade.

| Iter | Risk% | Stop | SOL Ret% | SOL Sharpe | SOL DD% | SOL Trades | Notes |
|------|-------|------|----------|------------|---------|------------|-------|
| 0 | 4.0% | 1.2x | 230.1 | 1.53 | -8.4 | 122 | Too tight, more stop-outs |
| 1 | 3.5% | 1.2x | 219.4 | 1.56 | -8.1 | 122 | Still bad DD |
| 2 | 3.0% | 1.3x | 237.0 | 1.69 | -6.6 | 125 | Trades recover |
| **3** | **2.5%** | **1.3x** | **214.4** | **1.76** | **-5.5** | **125** | **BEST balance** |
| 4 | 2.0% | 1.3x | 174.9 | 1.81 | -4.5 | 125 | Near record Sharpe |
| 5 | 2.0% | 1.35x | 166.6 | 1.81 | -4.3 | 125 | Slightly less return |

**DISCOVERY: Tighter stop (1.3x) is a free leverage dial.** Same risk% / smaller stop = larger position. At 2% risk:
- 1.5x stop: +144.0% (S=1.81, DD=-3.9%) [0.7 cap]
- 1.3x stop: +174.9% (S=1.81, DD=-4.5%) [0.7 cap]
- That's +30.9% return for only -0.6% more DD at SAME Sharpe.

1.2x stop is too tight for crypto 4h (causes extra stop-outs). 1.3x is the sweet spot.

**Best:** SOL S=1.76, +214.4%, DD=-5.5%, 125 trades, WR=83.2%.
Multi-asset: BTC S=0.07 (+1.8%), ETH S=0.07 (+2.8%).

---

### B20 Summary

**TWO genuine discoveries:**

1. **Quality-scaled risk (S1):** Variable risk (2-3%) based on entry quality beats flat 3% on both Sharpe (1.74 vs 1.73) and DD (-5.6 vs -5.8). Best setups deserve more capital.

2. **Tighter stop = free leverage (S3):** 1.3x ATR stop (vs 1.5x) at same risk% creates larger positions. At 2% risk: +30.9% more return (174.9% vs 144.0%) for only -0.6% more DD at identical Sharpe (1.81). This expands the amplification curve significantly.

**Updated amplification curve (with stop-tightening):**
| Config | Return% | Sharpe | DD% |
|--------|---------|--------|-----|
| Record (2%, 1.5x, 0.5 cap) | 124.5 | 1.83 | -3.9 |
| 2%, 1.5x, 0.7 cap | 144.0 | 1.81 | -3.9 |
| 2%, 1.3x, 0.7 cap | 174.9 | 1.81 | -4.5 |
| 2.5%, 1.3x, 0.7 cap | 214.4 | 1.76 | -5.5 |
| 2-3% quality-scaled, 0.7 cap | 213.1 | 1.74 | -5.6 |
| 3%, 1.5x, 0.7 cap | 216.8 | 1.73 | -5.8 |
| 3%, 1.3x, 0.7 cap | 237.0 | 1.69 | -6.6 |

**Drawdown throttle (S2):** Works but marginal. Gentle throttle (3%→2% during DD) gives +0.01 Sharpe. Aggressive throttle (3%→1%) cuts DD from -5.8% to -4.5% but costs ~37% return. Most useful for risk-averse deployments.

**No new composite records** (same tradeoff as B19), but the stop-tightening + quality-scaling findings create better efficiency frontiers.
---

## Batch 21: Portfolio Completeness (Combined Innovations, Dynamic Exit, Multi-Timeframe)

**Goal:** Fill portfolio gaps: (1) combine B20 innovations, (2) test dynamic CCI exit, (3) add multi-timeframe entry filter.

### S1: CombinedEfficiencyCCI (Quality-Scaled Risk + Tight 1.3x Stop)

Combines B20 S1 (quality-scaled 2-3% risk) + B20 S3 (1.3x stop). Both amplify position size so premium needs reduction.

| Iter | Premium | Avg Risk | SOL S | SOL Ret% | SOL DD% | Trades |
|------|---------|----------|-------|----------|---------|--------|
| 0 | 0.010 | ~2.5% | 1.70 | 233.6 | -6.4 | 125 |
| 3 | 0.007 | ~2.35% | 1.74 | 223.0 | -5.8 | 125 |
| **1** | **0.005** | **~2.25%** | **1.77** | **211.9** | **-5.5** | **125** |
| 2 | 0.003 | ~2.15% | 1.79 | 199.4 | -5.1 | 125 |

**Best:** Iter 1 -- SOL S=1.77, +211.9%, DD=-5.5%. Beats both parents (S1 S=1.74, S3 S=1.76). New best Sharpe for 200%+ return variants.

### S2: MomentumFadeExitCCI (Dynamic CCI Exit Detection)

Replace fixed CCI>190/260 with dynamic fade detection: track CCI peak during trade, exit when CCI declines X points from peak after reaching floor. Hypothesis: capture exits more precisely than fixed thresholds.

| Iter | Floor | Drop | Mode | SOL S | SOL Ret% | SOL DD% | Trades |
|------|-------|------|------|-------|----------|---------|--------|
| 0 | 100 | 40 | fade-only | 1.42 | 126.5 | -5.0 | 110 |
| 1 | 140 | 60 | fade-only | 1.52 | 154.2 | -5.8 | 116 |
| 2 | 180 | 50 | fade-only | 1.67 | 203.1 | -5.8 | 124 |
| 3 | 120 | 40 | hybrid+CCI ceiling | 1.56 | 157.1 | -5.0 | 114 |
| **4** | **170** | **30** | **hybrid+CCI ceiling** | **1.72** | **210.8** | **-5.8** | **124** |
| 5 | 200 | 30 | hybrid+CCI ceiling | 1.71 | 209.4 | -5.8 | 124 |

**Best:** Iter 4 -- SOL S=1.72, +210.8%, DD=-5.8%. **CONCEPT DEAD.** As floor increases, fewer trades use fade and strategy converges to record's fixed CCI thresholds. The fixed CCI>190/260 exits are already near-optimal.

### S3: SlowTrendFilterCCI (CCI(60) Daily-Scale Bias Filter) -- **NEW ALL-TIME RECORD #15!**

Add CCI(60) as daily-scale trend bias filter. Only enter 4h when slow CCI > floor, rejecting entries against daily-scale downtrends. 60 x 4h = 10 trading days.

**High-return variant (3%, 0.7 cap):**

| Iter | Period | Floor | SOL S | SOL Ret% | SOL DD% | Trades |
|------|--------|-------|-------|----------|---------|--------|
| 0 | 60 | -80 | 1.73 | 216.8 | -5.8 | 125 |
| 1 | 60 | -40 | 1.74 | 214.4 | -5.8 | 123 |
| **2** | **60** | **-20** | **1.78** | **222.8** | **-5.8** | **122** |
| 5 | 60 | -30 | 1.78 | 221.3 | -5.8 | 122 |
| 3 | 60 | 0 | 1.67 | 170.3 | -5.8 | 105 |
| 4 | 60 | -10 | 1.70 | 180.7 | -5.8 | 112 |

**Record-params sweep (2%, 0.5 cap):**

| Iter | Period | Floor | SOL S | SOL Ret% | SOL DD% | Trades | WR% |
|------|--------|-------|-------|----------|---------|--------|-----|
| 6 | 60 | -20 | **1.87** | **127.2** | **-3.9** | **122** | **85.2** |
| 7 | 60 | -25 | 1.85 | 125.8 | -3.9 | 122 | 84.4 |
| 8 | 60 | -15 | 1.85 | 123.8 | -3.9 | 120 | 85.0 |
| 9 | 50 | -20 | 1.80 | 116.1 | -3.9 | 118 | 84.8 |
| 10 | 70 | -20 | 1.80 | 116.8 | -3.9 | 118 | 83.9 |

**BEST (Record Params): Period=60, Floor=-20 -- SOL S=1.87, +127.2%, DD=-3.9%, 122 trades, WR=85.2%**

**NEW ALL-TIME RECORD #15!** Composite: 84.6 (prev record 79.2, +5.4 points!)

**Discovery:** CCI(60) at floor -20 filters exactly 3 bad trades from the record (125→122). These 3 trades entered when the daily-scale CCI was below -20 (bearish daily context). Removing them boosts:
- Sharpe: 1.83 → 1.87 (+0.04)
- Return: 124.5% → 127.2% (+2.7%)
- WR: 83.2% → 85.2% (+2.0%)
- DD: -3.9% → -3.9% (unchanged)
- SQN: 7.64 → 8.46
- Profit Factor: 13.8 → 15.4

### B21 Summary

**Record broken!** SlowTrendFilterCCI is new ALL-TIME RECORD #15 (S=1.87, composite 84.6).

**Key discovery:** Multi-timeframe CCI(60) entry filter is the first successful new ENTRY gate since B10 (CCI velocity). It works because it filters on a completely different timeframe (daily-scale) rather than adding another 4h filter.

**Strategy count:** 63 strategies, ~480 optimization iterations.

**Dead concepts:** Momentum fade CCI exit (converges to fixed thresholds), combined risk amplification > 2.25% avg (diminishing returns).

**Tier updates:** CCI(60) trend filter = PROVEN (new entry gate). Momentum fade = DEAD.
---

## Batch 22: Multi-Timeframe Exploitation (Slope, Amplified, Exit)

**Goal:** Exploit the CCI(60) discovery from B21 further: slope condition, amplified variant, exit timing.

### S1: SlowCCISlopeFilterCCI (CCI(60) > -20 AND rising)

Add slope condition: require CCI(60) rising (current > N bars ago) on top of floor filter.

| Iter | Slope Bars | SOL S | SOL Ret% | SOL DD% | Trades |
|------|-----------|-------|----------|---------|--------|
| 0 | 3 | 1.83 | 117.6 | -3.9 | 119 |
| 1 | 1 | 1.86 | 125.8 | -3.9 | 122 |
| 2 | 2 | 1.87 | 127.2 | -3.9 | 122 |

**CONCEPT DEAD.** Slope bars 1-2 don't filter any SOL trades (CCI(60) is always rising when 4h CCI triggers entry). Bars=3 filters 3 good trades and hurts Sharpe. The floor filter already captures all the value.

### S2: SlowCCIAmplifiedCCI (CCI(60) filter + quality-scaled risk + 1.3x stop + 0.7 cap)

Apply CCI(60) filter to the B21 S1 high-return framework.

| Iter | Premium | SOL S | SOL Ret% | SOL DD% | Trades | WR% |
|------|---------|-------|----------|---------|--------|-----|
| 1 | 0.003 | 1.83 | 203.7 | -5.1 | 122 | 85.2 |
| **0** | **0.005** | **1.81** | **216.9** | **-5.5** | **122** | **85.2** |
| 2 | 0.008 | 1.77 | 233.5 | -6.0 | 122 | 85.2 |

**Best:** Iter 0 -- SOL S=1.81, +216.9%, DD=-5.5%. CCI(60) adds +0.04 Sharpe to the amplified variant (B21 S1 was S=1.77 without it). New best for 200%+ high-return Sharpe.

### S3: DualTimeframeExitCCI (CCI(60) overbought exit)

Exit when slow CCI(60) reaches daily-scale overbought threshold (only when trade is profitable).

| Iter | Exit Thresh | SOL S | SOL Ret% | SOL DD% | Trades | WR% |
|------|-----------|-------|----------|---------|--------|-----|
| 0 | 80 | 1.42 | 55.1 | -4.3 | 89 | 84.3 |
| 1 | 120 | 1.77 | 95.2 | **-2.9** | 103 | **86.4** |
| 2 | 150 | 1.79 | 110.2 | -3.9 | 115 | 85.2 |
| 3 | 200 | 1.83 | 120.5 | -3.9 | 118 | 84.8 |

**No new record.** Converges to record as threshold increases. But EXIT=120 creates ultra-low DD variant (-2.9%, all-time lowest) with 86.4% WR. Interesting for safety-first deployments but sacrifices too much return.

### B22 Summary

**No new records.** CCI(60) works perfectly as an entry filter but attempts to extend it (slope, exit timing) don't improve on the original.

**Key findings:**
1. CCI(60) slope filter is dead -- CCI(60) is always rising when 4h CCI triggers (entries already imply rising daily trend)
2. CCI(60) applies successfully to high-return variants: S=1.81 at +216.9% (new best 200%+ Sharpe)
3. CCI(60) exit at 120 creates -2.9% max DD variant but costs too much return
4. The CCI(60) entry filter is the complete multi-timeframe innovation -- exit timing on daily scale doesn't help

**Dead concepts:** CCI(60) slope (redundant with entry), slow CCI exit (converges to record)

**Strategy count:** 66 strategies, ~490 optimization iterations.

---

## Batch 23: Cross-Signal & Quality Filters

**Goal:** Test whether CCI(60) filter transfers to different entry signals (Williams %R), whether adding a second slow filter (RSI(60)) improves the record, and whether entry candle quality matters.

### S1: WilliamsRSlowCCI (CCI(60) on Williams %R diversification entry)

Apply the CCI(60) > -20 filter that gave record #15 to the Williams %R diversification strategy (CB18_S1, SOL S=1.35).

| Iter | Floor | SOL S | SOL Ret% | SOL DD% | Trades | WR% |
|------|-------|-------|----------|---------|--------|-----|
| 0 | -20 | 1.32 | 60.2 | -5.0 | 91 | 78.0 |
| 1 | -40 | 1.20 | 55.6 | -5.0 | 95 | 75.8 |

**DEAD.** CCI(60) filter HURTS Williams %R (was S=1.35 without it). Williams %R enters when %R is deeply oversold and recovering, which can happen when daily CCI is still falling. The CCI(60) filter removes good WR entries. More lenient floor (-40) lets in more bad trades. The CCI(60) filter is specific to CCI entry timing.

### S2: DualSlowFilterCCI (CCI(60) + RSI(60) dual slow filter)

Add RSI(60) as a second daily-scale filter alongside CCI(60). Require both slow CCI > -20 AND slow RSI > floor.

| Iter | RSI Floor | SOL S | SOL Ret% | SOL DD% | Trades | WR% |
|------|-----------|-------|----------|---------|--------|-----|
| 0 | 40 | 1.87 | 127.2 | -3.9 | 122 | 85.2 |
| 1 | 45 | **1.878** | 121.7 | -3.9 | 121 | 85.1 |
| 2 | 48 | 1.71 | 101.8 | -3.9 | 112 | 83.0 |
| 3 | 44 | 1.878 | 121.7 | -3.9 | 121 | 85.1 |
| 4 | 46 | 1.87 | 120.9 | -3.9 | 120 | 85.0 |

**NOT a new record.** Floor 40 = identical to record (no filtering). Floor 44-45 filters exactly 1 losing trade giving cosmetic +0.008 Sharpe (rounds to 1.88) but return drops -5.5% and all other metrics worse (SQN 8.46→8.29, PF 15.42→14.90, Sortino 6.08→5.89). Floor 46+ too aggressive.

### S3: CandleQualityCCI (Entry candle quality filter)

Reject entry candles where close is near the bottom of the bar range. Quality = (close - low) / (high - low). Threshold filters weak recovery candles.

| Iter | Thresh | SOL S | SOL Ret% | SOL DD% | Trades | WR% |
|------|--------|-------|----------|---------|--------|-----|
| 0 | 0.6 | 1.71 | 98.6 | -4.1 | 101 | 85.2 |
| 1 | 0.5 | 1.77 | 102.3 | -3.9 | 102 | 85.3 |
| 2 | 0.4 | 1.79 | 106.7 | -3.9 | 106 | 84.9 |
| 3 | 0.3 | 1.68 | 100.0 | -3.9 | 110 | 82.7 |

**DEAD.** Every threshold tested is worse than record (S=1.87, 122 trades). The CCI recovery signal already selects for quality entry candles -- adding a redundant candle filter just removes profitable trades.

### B23 Summary

**No new records.** All three concepts tested and exhausted.

**Key findings:**
1. CCI(60) filter is ENTRY-SIGNAL-SPECIFIC -- it does NOT transfer to Williams %R (different timing)
2. RSI(60) as second slow filter adds no value -- CCI(60) already captures all daily-scale information relevant to CCI entries
3. Entry candle quality is redundant with CCI recovery signal -- CCI velocity filter already ensures strong recovery
4. The record's entry gate stack (SMA200 + ADX + CCI oversold/recovery + velocity + CCI(60)) is essentially optimal

**Dead concepts:** Cross-signal CCI(60) transfer, dual slow filters, candle quality gates

**Strategy count:** 69 strategies, ~500 optimization iterations.
---

## Batch 24: Validation, Portfolio & Robustness (2026-03-04)

**Goal:** Validate strategy robustness (walk-forward), combine entry signals into portfolio, test re-entry cooldown.

### S1: WalkForwardCCI (Validation)
Walk-forward out-of-sample test of record #15. Train on 2021-mid2024, test on mid2024-2026.

| Split | Asset | Return% | Sharpe | DD% | Trades | WR% |
|-------|-------|---------|--------|-----|--------|-----|
| FULL | SOL | +127.2% | 1.87 | -3.9% | 122 | 85.2% |
| TRAIN | SOL | +85.6% | 1.95 | -3.9% | 83 | 85.5% |
| TEST | SOL | +27.9% | 1.66 | -2.5% | 46 | 84.8% |

**TEST/TRAIN Sharpe ratio: 85% => ROBUST (>80% threshold).** Edge is real, not overfit.

### S2: MultiSignalTieredCCI -- NEW ALL-TIME RECORD #16!
Multi-signal tiered portfolio: CCI (2% risk) + Williams %R (1% risk) + ROC percentile (0.5% risk).

| Asset | Return% | Sharpe | DD% | Trades | WR% | Sortino | SQN |
|-------|---------|--------|-----|--------|-----|---------|-----|
| BTC-4h | +3.7% | 0.19 | -9.0% | 107 | 66.4% | 0.30 | 0.52 |
| ETH-4h | +0.4% | 0.01 | -11.7% | 89 | 66.3% | 0.02 | 0.03 |
| **SOL-4h** | **+135.3%** | **1.92** | **-3.88%** | **147** | **81.6%** | **6.25** | **8.28** |

Signal distribution (all assets): CCI=212, WR=58, ROC=18 (288 total).

**Optimization (5 iters):**
| Iter | Change | SOL Sharpe | SOL Return |
|------|--------|-----------|-----------|
| 0 | WR=1%, ROC=0.5% | **1.924** | **+135.3%** |
| 1 | WR=1.5% | 1.89 | +136.5% |
| 2 | ROC disabled | 1.91 | +133.9% |
| 3 | CCI(60) CCI-only | 1.91 | +129.9% |
| 4 | WR=0.75% | 1.93 | +134.8% |

**Saved:** `G:\Algo Trading RBI\all_time_bests\CB24_S2_MultiSignalTieredCCI_SOL_S1.92\`

### S3: CooldownCCI -- FAIL
Re-entry cooldown after exits. Skip N bars before allowing next entry.

| Iter | Params | SOL Sharpe | SOL Return | Trades |
|------|--------|-----------|-----------|--------|
| 0 | win=4, loss=6 | 1.85 | +120.7% | 120 |
| 1 | win=0, loss=6 | 1.85 | +120.7% | 120 |

Cooldown removes good re-entry opportunities after wins. Loss-only cooldown identical. Dead concept.

### B24 Key Findings
1. **Walk-forward VALIDATES the strategy.** 85% Sharpe retention in OOS test. Edge is real.
2. **Multi-signal portfolio is the new record.** +25 trades, +8% return, +0.05 Sharpe by adding WR and ROC entries.
3. CCI(60) filter helps ALL entry signals in portfolio context (even though it hurts standalone WR).
4. WR_RISK sensitive: 1% optimal, higher = lower Sharpe, lower = marginal Sharpe gain with less return.
5. ROC trades (0.5% risk) are small but net positive. Removing them hurts.
6. Re-entry cooldown is dead -- the strategy's natural trade-by-trade independence works fine.

**Dead concepts:** Re-entry cooldown (win or loss-only), higher WR risk, CCI(60) signal-specific filtering, ROC exclusion.

**Strategy count:** 72 strategies, ~510 optimization iterations.
---

## Batch 25: Win Rate & Return Push (2026-03-04)

**Goal:** Improve WR (81.6% -> 85%+) and return (135% -> 200%+) since Sharpe is already strong at 1.92.

### S1: AmplifiedMultiSignalCCI -- Best 200%+ multi-signal result
Apply B19-B22 proven amplification (0.7 cap, 1.3x stop, quality risk) to multi-signal record #16.

| Iter | CCI_RISK | WR_RISK | SOL Return% | SOL Sharpe | SOL DD% | Trades | WR% |
|------|----------|---------|-------------|-----------|---------|--------|-----|
| 0 | 2.15% | 1.1% | +204.2% | 1.87 | -4.8% | 147 | 81.6% |
| 1 | 2.5% | 1.25% | +233.0% | 1.84 | -5.5% | 147 | 81.6% |
| **2** | **2.2%** | **1.1%** | **+208.8%** | **1.87** | **-4.9%** | **147** | **81.6%** |

Sweet spot at CCI_RISK=2.2%: +208.8% at S=1.87. Beats B22's CCI-only amplified S=1.81/+217%.

### S2: QuietSecondarySignalsCCI -- FAIL
Restrict WR/ROC signals to QUIET regime only (higher WR regime).

| Asset | Return% | Sharpe | DD% | Trades | WR% |
|-------|---------|--------|-----|--------|-----|
| SOL-4h | +122.8% | 1.82 | -3.9% | 128 | 82.8% |

WR improved 81.6% -> 82.8% (+1.2%) but lost 19 trades, -12.5% return, -0.10 Sharpe. Not worth it.

### S3: WRMomentumFilterCCI -- FAIL
Add velocity filter to Williams %R entries (like CCI has velocity=70).

| Iter | WR_VELOCITY | SOL Sharpe | SOL Return | Trades | WR% |
|------|-------------|-----------|-----------|--------|-----|
| 0 | 5 | 1.89 | +131.4% | 143 | 81.1% |
| 1 | 15 | 1.89 | +131.3% | 143 | 81.1% |
| 2 | 25 | 1.90 | +131.2% | 142 | 81.7% |

WR velocity doesn't predict trade quality. All iterations worse than record. Dead concept.

### B25 Key Findings
1. **Multi-signal amplification confirmed.** +208.8% at S=1.87 with 0.7 cap + 1.3x stop. Better Sharpe than CCI-only amplified (1.87 vs 1.81 at similar return).
2. **Quiet-only secondary signals: dead.** Loses too many profitable volatile WR/ROC trades for marginal WR gain.
3. **WR velocity filter: dead.** WR recovery pattern is different from CCI -- velocity doesn't predict WR trade quality.
4. **WR improvement is hard.** The 81.6% WR seems to be the natural floor for this signal mix. CCI-only was 85.2%, the 3.6% gap is the cost of adding lower-quality secondary signals.

**Updated amplification curve (with multi-signal portfolio):**
| Risk% | Stop | Cap | Return% | Sharpe | DD% | Notes |
|-------|------|-----|---------|--------|-----|-------|
| 2.0 | 1.5x | 0.5 | +135.3 | **1.92** | -3.9 | **Record #16** |
| 2.2 | 1.3x | 0.7 | +208.8 | 1.87 | -4.9 | **Best 200%+ balance (B25 S1)** |
| 2.5 | 1.3x | 0.7 | +233.0 | 1.84 | -5.5 | High return |

**Dead concepts:** Quiet-only secondary signals, WR velocity filter, WR momentum confirmation.

**Strategy count:** 75 strategies, ~520 optimization iterations.
---

## Batch 26: Sideways SHORT Complement (FIRST SHORT STRATEGIES EVER)

**Date:** 2026-03-04
**Goal:** Fill the #1 portfolio gap -- long-only exposure. Test SHORT mean-reversion in sideways markets.
**Base code:** CB24_S2_MultiSignalTieredCCI (Record #16) inverted for shorts.

### Strategy 1: AsymmetricShortCCI (crypto-adjusted SHORT params)
| Iter | Change | BTC S | BTC Ret | BTC DD | BTC Tr | BTC WR | SOL S | SOL Ret |
|------|--------|-------|---------|--------|--------|--------|-------|---------|
| 0 | Above SMA200, CCI(60)<20 | -1.42 | -9.1% | -9.7% | 47 | 34.0% | -0.38 | -2.4% |
| 1 | Above SMA200, no CCI(60) | -0.45 | -4.4% | -8.0% | 85 | 43.5% | -0.17 | -2.1% |
| **2** | **Below SMA200, no CCI(60)** | **0.67** | **+18.5%** | **-9.0%** | **166** | **67.5%** | -0.45 | -12.6% |
| 3 | Below SMA200, CCI(60)<20 | 0.47 | +11.7% | -11.2% | 151 | 66.2% | -0.46 | -12.1% |
| 4 | Below SMA200, symmetric (long params) | 0.14 | +3.9% | -18.3% | 157 | 65.6% | -0.42 | -12.6% |
| 5 | Below SMA200, no velocity | 0.66 | +18.9% | -10.1% | 184 | 66.8% | -0.50 | -15.3% |

**Best: iter 2.** BTC below SMA200 S=0.67, +18.5%, DD=-9.0%, 166 trades, WR=67.5%.

### Strategy 2: SymmetricShortCCI (exact mirror control)
| Asset | Return | Sharpe | MaxDD | Trades | WR |
|-------|--------|--------|-------|--------|-----|
| BTC | -8.5% | -1.34 | -9.2% | 44 | 29.6% |
| ETH | -3.6% | -0.33 | -5.0% | 52 | 44.2% |
| SOL | -1.3% | -0.19 | -4.0% | 30 | 40.0% |
Dead above SMA200.

### Strategy 3: AggressiveDropCCI (CCI-only, wide targets)
| Asset | Return | Sharpe | MaxDD | Trades | WR |
|-------|--------|--------|-------|--------|-----|
| BTC | -2.6% | -0.97 | -2.6% | 6 | 0.0% |
| ETH | -7.6% | -0.64 | -8.1% | 73 | 38.4% |
| SOL | -4.4% | -0.43 | -6.5% | 43 | 37.2% |
Dead -- relaxed entry + no velocity = all bad trades.

### B26 Key Findings

1. **SHORT ABOVE SMA200 IS DEAD ON ALL ASSETS.** 3 strategies, all negative Sharpe. Shorting overbought bounces in uptrend ranges doesn't work. The macro uptrend gravity dominates.

2. **SHORT BELOW SMA200 WORKS FOR BTC!** BTC: S=0.67, +18.5%, 166 trades, WR=67.5%. First profitable SHORT in 26 batches. Works because BTC grinds down more consistently than SOL/ETH (lower beta).

3. **BTC SHORT is the OPPOSITE of SOL LONG.** Long SOL works above SMA200. Short BTC works below SMA200. They NEVER trade at the same time. True portfolio diversification.

4. **Asymmetry adjustments CRITICAL for shorts.** Symmetric params (iter 4): S=0.14, DD=-18.3%. Asymmetric (iter 2): S=0.67, DD=-9.0%. Shorter hold (11/10), tighter targets (1.2/2.0), tighter trail (1.8/0.3 vol) proven.

5. **CCI(60) HURTS shorts below SMA200.** S drops 0.67 -> 0.47. In downtrends, CCI(60) is positive during relief rallies (exactly when we WANT to short). Opposite of longs where CCI(60) helps.

6. **Velocity neutral for BTC shorts.** Same Sharpe with/without velocity, slightly worse DD. Drops don't telegraph with momentum.

7. **SOL/ETH shorts DEAD below SMA200 too.** SOL S=-0.45, ETH S=-0.45. SOL's massive recovery bounces kill shorts even in downtrends.

### Portfolio Implication
| Component | Asset | Direction | Market | Sharpe | Return | DD |
|-----------|-------|-----------|--------|--------|--------|-----|
| Long Record #16 | SOL | LONG | Sideways above SMA200 | 1.92 | +135.3% | -3.9% |
| Short B26 | BTC | SHORT | Sideways below SMA200 | 0.67 | +18.5% | -9.0% |

Zero overlap in timing. Combined portfolio trades in BOTH bull and bear sideways.

**Dead concepts:** SHORT above SMA200 (all assets), CCI(60) ceiling for below-SMA shorts, symmetric params for shorts, relaxed CCI entry for shorts, velocity requirement for BTC shorts, SOL/ETH shorts (any direction).

**Strategy count:** 78 strategies, ~530 optimization iterations.
---

## Batch 27: Daily Timeframe CCI Recovery (2026-03-04)

**Objective:** Port CCI mean-reversion from 4h to daily timeframe. CCI(20) on daily captures ~4-week cycles vs ~3-day on 4h. If it works, trades fire on different days = true timeframe diversification.

**Data:** No daily CSV files exist. Resampled 4h → daily using `df.resample('D').agg({'Open':'first','High':'max','Low':'min','Close':'last','Volume':'sum'})`. 11,242 4h bars → 1,874 daily bars per asset.

### S1: DailyCCIRecovery (CCI(20), multi-signal, scaled params)
Direct port of Record #16 to daily. SMA(50), CCI(40) slow filter, multi-signal (CCI+WR+ROC), velocity=50.

| Iter | Change | SOL S | SOL Ret | SOL DD | SOL Trades | SOL WR | BTC S | ETH S |
|------|--------|-------|---------|--------|-----------|--------|-------|-------|
| 0 | Baseline (SMA50, CCI40 slow, vel=50, ADX<28) | 0.29 | +5.9% | -6.8% | 24 | 66.7% | 0.11 | 0.33 |
| 1 | Velocity=0 | 0.23 | +4.7% | -8.5% | 25 | 64.0% | 0.09 | 0.33 |
| 2 | No slow CCI | 0.31 | +6.2% | -6.7% | 24 | 70.8% | 0.11 | 0.33 |
| 3 | SMA(100) | 0.12 | +2.3% | -8.7% | 18 | 61.1% | 0.18 | -0.25 |
| 4 | Max hold 18/20 | 0.29 | +5.9% | -6.8% | 24 | 66.7% | 0.07 | 0.33 |
| 5 | No ADX | -0.08 | -1.6% | -8.2% | 40 | 55.0% | 0.29 | 0.13 |
| 6 | ADX<22 | 0.37 | +6.3% | -4.3% | 14 | 85.7% | 0.38 | 0.50 |
| 7 | **ADX<25** | **0.44** | +8.9% | -4.8% | 20 | 75.0% | 0.05 | 0.28 |
| 8 | ADX<25 + no slow CCI | 0.46 | +9.3% | -4.7% | 20 | 80.0% | 0.05 | 0.28 |
| 9 | + deeper oversold -80/-100 | 0.37 | +6.6% | -4.7% | 17 | 82.3% | -0.19 | 0.21 |
| **10** | **+ shallower oversold -45/-65** | **0.60** | **+13.3%** | **-4.8%** | **23** | **78.3%** | 0.05 | **0.59** |
| 11 | Even shallower -35/-55 | 0.60 | +13.3% | -4.8% | 23 | 78.3% | 0.08 | 0.49 |
| 12 | + relaxed recovery -5/-10 | 0.60 | +13.3% | -4.8% | 23 | 78.3% | 0.05 | 0.59 |

**S1 best: iter10 = ADX<25, no slow CCI, oversold -45/-65. SOL S=0.60, +13.3%, DD=-4.8%, 23 trades, WR=78.3%.**

**Key S1 findings:**
- Daily CCI needs **shallower oversold thresholds** (-45/-65 vs -60/-80 on 4h). Daily bars average intraday noise, so CCI amplitudes are smaller.
- ADX<25 better than ADX<28 for daily SOL (tighter sideways filter)
- Slow CCI filter marginal on daily
- Velocity filter HELPS on daily (50 is right)
- CCI(20) on daily = weak edge (S=0.60 best). 4-week cycles too slow for crypto.

### S2: FastCycleDailyCCI (CCI(10), 2-week cycles) -- **BREAKTHROUGH**
CCI(10) on daily = 2-week oscillation cycles. Faster, more trades, much better edge.

| Iter | Change | SOL S | SOL Ret | SOL DD | SOL Trades | SOL WR | BTC S | ETH S |
|------|--------|-------|---------|--------|-----------|--------|-------|-------|
| 0 | Baseline CCI(10), ADX<25 | **1.08** | +29.8% | -4.7% | 34 | 88.2% | 0.21 | 0.13 |
| 1 | Velocity=25 | 1.07 | +29.6% | -4.7% | 35 | 85.7% | 0.21 | 0.13 |
| 2 | No velocity | 1.05 | +28.8% | -4.7% | 36 | 83.3% | 0.21 | 0.12 |
| 3 | Deeper oversold -55/-75 | 1.08 | +29.8% | -4.7% | 34 | 88.2% | 0.21 | 0.13 |
| 4 | Longer hold 10/12 | 1.08 | +29.8% | -4.7% | 34 | 88.2% | 0.24 | 0.13 |
| 5 | + multi-signal (WR+ROC) | 1.08 | +29.8% | -4.7% | 34 | 88.2% | 0.13 | 0.24 |
| **6** | **ADX<28** | **1.09** | +30.2% | **-3.9%** | 35 | 85.7% | **0.38** | -0.02 |
| 7 | ADX<30 | 0.78 | +22.1% | -3.9% | 42 | 76.2% | 0.40 | -0.17 |
| 8 | + CCI exit 220/290 | **1.14** | +32.2% | -3.9% | 34 | 85.3% | 0.38 | 0.14 |
| 9 | CCI exit 250/320 | 1.14 | +32.2% | -3.9% | 34 | 85.3% | 0.38 | 0.14 |
| 10 | + RSI exit 72/78 | **1.18** | +34.7% | -3.9% | 37 | 86.5% | **0.68** | 0.18 |
| **11** | **+ RSI exit 75/80** | **1.22** | **+35.9%** | **-3.9%** | **36** | **86.1%** | **0.68** | 0.18 |
| 12 | RSI exit 78/82 | 1.22 | +35.9% | -3.9% | 36 | 86.1% | 0.68 | 0.18 |

**S2 best: iter11 = CCI(10), ADX<28, velocity=40, oversold -45/-65, no slow CCI, CCI exit 220/290, RSI exit 75/80.**
**SOL: S=1.22, +35.9%, DD=-3.9%, 36 trades, WR=86.1%.**
**BTC: S=0.68, +15.1%, DD=-4.5%, 36 trades, WR=69.4%.**

**Key S2 findings:**
- **CCI(10) is the optimal daily period.** 2-week cycles (not 4-week) is the natural daily oscillation rhythm for crypto.
- **Wider exits critical on daily:** RSI 75/80 (not 68/75), CCI 220/290 (not 190/260). Daily trends persist longer, so exits need more room.
- **ADX<28 optimal for CCI(10)** (unlike CCI(20) where ADX<25 was better)
- Multi-signal WR/ROC doesn't add trades on daily CCI(10) -- signals overlap at this timeframe
- Velocity filter helps slightly (40 is right)

### S3: LongCycleDailyCCI (SMA200, CCI(20), longer hold) + CCI Period Sweep
Standard daily approach: SMA200, longer hold 18/20, CCI(60) slow filter. Also used S3 to sweep CCI periods.

| Iter | Change | SOL S | SOL Ret | SOL DD | SOL Trades | SOL WR |
|------|--------|-------|---------|--------|-----------|--------|
| 0 | Baseline CCI(20), SMA200, ADX<25, CCI(60) slow | 0.49 | +9.3% | -4.5% | 19 | 73.7% |
| 1 | SMA50, no slow CCI | 0.52 | +12.3% | -7.1% | 28 | 71.4% |
| 2 | CCI(14) on best S2 config | 0.67 | +17.2% | -3.1% | 31 | 77.4% |
| 3 | CCI(8) on best S2 config | 1.17 | +34.3% | -3.9% | 36 | 83.3% |
| 4 | CCI(12) on best S2 config | 0.94 | +27.2% | -3.9% | 36 | 80.6% |

**CCI period curve on daily SOL:**
CCI(8)=1.17 → **CCI(10)=1.22** → CCI(12)=0.94 → CCI(14)=0.67 → CCI(20)=0.52
Sharp peak at CCI(10). This is the 2-week oscillation cycle.

### Batch 27 Summary

**Best daily result: CB27_S2_FastCycleDailyCCI iter11**
- SOL: S=1.22, +35.9%, DD=-3.9%, 36 trades, WR=86.1%
- BTC: S=0.68, +15.1%, DD=-4.5%, 36 trades, WR=69.4%
- ETH: dead (S=0.18)

**Comparison with 4h record:**
| Metric | 4h Record #16 | Daily S2 best |
|--------|--------------|---------------|
| Sharpe | 1.92 | 1.22 |
| Return | +135.3% | +35.9% |
| DD | -3.9% | -3.9% |
| Trades | 147 | 36 |
| WR | 81.6% | 86.1% |

Daily edge is real (S=1.22) but weaker than 4h (S=1.92). However, 36 trades on different days than 147 4h trades = portfolio diversification value.

**Key B27 findings:**
1. **CCI(10) is the optimal daily period** -- 2-week oscillation cycle, not 4-week
2. **Daily CCI needs shallower oversold** (-45/-65 vs -60/-80 on 4h) -- daily bars smooth out extremes
3. **Wider exits on daily** -- RSI 75/80 (not 68/75), CCI 220/290 (not 190/260)
4. **ADX<28 for CCI(10)**, ADX<25 for CCI(20) -- period-dependent
5. **Multi-signal WR/ROC doesn't add trades on daily** -- signals overlap at this timescale
6. **Slow CCI filter marginal on daily** -- disable it
7. **SOL-only edge persists on daily** (BTC moderate S=0.68, ETH dead)
8. **SMA(50) better than SMA(200) for daily** on SOL

**Dead concepts:** CCI(20) on daily (too slow), SMA(200) on daily (too strict), multi-signal WR/ROC on daily (overlapping), CCI(60) slow filter on daily (no value), no-velocity on daily (helps slightly).

**Strategy count:** 81 strategies, ~560 optimization iterations.
---

## Batch 28 - Portfolio Sweep Optimization
**Date:** 2026-03-04 UTC
**Concept:** Systematic grid sweep of all 5 practical portfolio strategies. Tests all parameter combinations simultaneously (itertools.product) rather than sequential one-at-a-time iteration. One sweep per strategy, SOL only.
**Status:** 0 new records. 1 significant improvement (Daily CCI S=1.22→1.38). Confirms baseline configs are near-optimal for 4h strategies.

### Sweep 1: CB25_S1 AmplifiedMultiSignal (baseline: S=1.87, +208.8%)
192 combos: CCI_RISK[0.020,0.022,0.025,0.028] × WR_RISK[0.008,0.011,0.014] × STOP_MULT[1.2,1.3,1.4,1.5] × POS_CAP[0.5,0.6,0.7,0.8]

| Config | Sharpe | Return% | DD% | Trades | WR% |
|--------|--------|---------|-----|--------|-----|
| **Baseline** (CCI=0.022, WR=0.011, STOP=1.3, CAP=0.7) | **1.8663** | **+208.8%** | **-5.3%** | **148** | **81.1%** |
| Best Sharpe (CCI=0.020, WR=0.008, STOP=1.5, CAP=0.5) | **1.9332** | +134.9% | -3.0% | 148 | 83.1% |
| Best Return (CCI=0.028, WR=0.014, STOP=1.3, CAP=0.8) | 1.8052 | **+288.0%** | -7.4% | 148 | 79.7% |

**Findings:** Best Sharpe combo matches Record #16 territory (S=1.93 vs 1.92) via minimum risk + wide stop + conservative cap. No surprise combos. Trade count constant at 148 (entry params not swept). The Sharpe-Return frontier is smooth: lower risk/wider stop = higher Sharpe, lower return.

### Sweep 2: CB24_S2 RecordMultiSignal (baseline: S=1.92, +135.3%)
144 combos: CCI_RISK[0.018,0.020,0.022,0.025] × STOP_MULT[1.3,1.5,1.7] × POS_CAP[0.4,0.5,0.6,0.7] × QUIET_MAX_HOLD[10,12,14]

| Config | Sharpe | Return% | DD% | Trades | WR% |
|--------|--------|---------|-----|--------|-----|
| **Baseline** (CCI=0.020, STOP=1.5, CAP=0.5, QMH=12) | **1.9243** | **+135.3%** | **-3.9%** | **147** | **81.6%** |
| Best Sharpe (CCI=0.018, STOP=1.7, CAP=0.4, QMH=12) | **1.9609** | +98.6% | -2.6% | 147 | 83.0% |
| Best Return (CCI=0.025, STOP=1.3, CAP=0.7, QMH=12) | 1.8460 | **+232.2%** | -5.8% | 147 | 80.3% |

**Findings:** Record #16 config is near-optimal. Best Sharpe S=1.96 only +1.9% improvement via even more conservative params (-37% return tradeoff). QUIET_MAX_HOLD has virtually zero impact (10/12/14 produce identical results within 0.001 Sharpe). The record sits at the sweet spot of the Sharpe-Return curve.

### Sweep 3: CB19_S2 GreedyRunner (baseline: S=1.70, +228.1%)
108 combos: RISK_PCT[0.025,0.030,0.035] × STOP_MULT[1.3,1.5,1.7] × POS_CAP[0.5,0.6,0.7,0.8] × STAGE1_R[2.0,2.5,3.0]

| Config | Sharpe | Return% | DD% | Trades | WR% |
|--------|--------|---------|-----|--------|-----|
| **Baseline** (RISK=0.030, STOP=1.5, CAP=0.7, S1R=2.5) | **1.7004** | **+228.1%** | **-5.8%** | **125** | **76.0%** |
| Best Sharpe (RISK=0.025, STOP=1.7, CAP=0.6, S1R=2.5) | **1.7795** | +158.2% | -3.5% | 125 | 78.4% |
| Best Return (RISK=0.035, STOP=1.3, CAP=0.8, S1R=2.5) | 1.6149 | **+321.5%** | -8.2% | 125 | 73.6% |

**Findings:** STAGE1_R=2.5 is optimal across all combos (2.0 and 3.0 both worse). Best Sharpe S=1.78 via lower risk + wider stop (same pattern as Sweep 1/2). Max return +321.5% is the highest absolute return seen in any strategy config. Trade count constant at 125.

### Sweep 4: CB27_S2 FastCycleDailyCCI (baseline: S=1.22, +35.9%) -- **SIGNIFICANT IMPROVEMENT**
240 combos: CCI_PERIOD[8,9,10,11,12] × ADX_CEIL[25,28,30,32] × CCI_OS_QUIET[-35,-45,-55] × QUIET_MAX_HOLD[6,8,10,12]

| Config | Sharpe | Return% | DD% | Trades | WR% |
|--------|--------|---------|-----|--------|-----|
| **Baseline** (CCI_P=10, ADX=28, OS_Q=-45, QMH=8) | **1.2228** | **+35.9%** | **-3.9%** | **36** | **86.1%** |
| Best Sharpe (CCI_P=8, ADX=25, OS_Q=-35, QMH=8) | **1.3763** | +41.3% | -3.7% | 37 | 89.2% |
| Best Return (CCI_P=8, ADX=32, OS_Q=-35, QMH=12) | 1.0361 | **+52.3%** | -5.1% | 56 | 75.0% |

**Findings:** **+12.6% Sharpe improvement** (1.22→1.38). CCI(8) beats CCI(10) in grid sweep context -- wasn't found in B27 sequential iteration because CCI(8) was tested with ADX<28, not ADX<25. The combo CCI(8)+ADX<25 is the key: shorter cycle needs tighter ADX filter. Shallower oversold -35 also helps (B27 tested -35 as iter11 on CCI(10) but not on CCI(8)). WR=89.2% is highest seen in any strategy. QUIET_MAX_HOLD again has near-zero impact on daily.

### Sweep 5: CB20_S1 QualityScaledRisk (baseline: S=1.74, +213.1%)
192 combos: RISK_BASE[0.018,0.020,0.022,0.025] × RISK_PREMIUM[0.006,0.010,0.012,0.015] × STOP_MULT[1.3,1.5,1.7] × POS_CAP[0.5,0.6,0.7,0.8]

| Config | Sharpe | Return% | DD% | Trades | WR% |
|--------|--------|---------|-----|--------|-----|
| **Baseline** (BASE=0.020, PREM=0.010, STOP=1.5, CAP=0.7) | **1.7392** | **+213.1%** | **-5.6%** | **125** | **76.8%** |
| Best Sharpe (BASE=0.018, PREM=0.006, STOP=1.7, CAP=0.5) | **1.8134** | +127.4% | -3.0% | 125 | 78.4% |
| Best Return (BASE=0.025, PREM=0.015, STOP=1.3, CAP=0.8) | 1.6138 | **+310.7%** | -8.3% | 125 | 73.6% |

**Findings:** Same pattern: lower risk + wider stop + smaller cap = higher Sharpe, lower return. Quality scaling (RISK_PREMIUM) shows diminishing returns at 0.015 and minimal benefit below 0.006. Optimal premium range is 0.006-0.012. Trade count constant at 125.

### Batch 28 Summary

**Sweep results overview:**

| Strategy | Baseline S | Best Sweep S | Delta | Best Sweep Ret | Baseline Ret |
|----------|-----------|-------------|-------|---------------|-------------|
| Amplified MultiSignal | 1.87 | 1.93 | +3.6% | +288.0% | +208.8% |
| Record MultiSignal | 1.92 | 1.96 | +1.9% | +232.2% | +135.3% |
| GreedyRunner | 1.70 | 1.78 | +4.7% | +321.5% | +228.1% |
| **Daily CCI** | **1.22** | **1.38** | **+12.6%** | **+52.3%** | **+35.9%** |
| QualityScaled | 1.74 | 1.81 | +4.3% | +310.7% | +213.1% |

**Key B28 findings:**
1. **Grid sweep validates sequential iteration.** All 4h strategy baselines are within 2-5% Sharpe of sweep optima. Sequential one-parameter-at-a-time optimization worked well for these strategies.
2. **Daily CCI is the exception.** CCI(8)+ADX<25+OS_Q=-35 = S=1.38, a +12.6% improvement not found by sequential iteration because it requires two simultaneous parameter changes (CCI period AND ADX ceiling).
3. **Universal pattern: Sharpe↔Return tradeoff is smooth.** Lower risk + wider stop + smaller cap = higher Sharpe. Higher risk + tighter stop + larger cap = higher return. No magic combos that beat both.
4. **QUIET_MAX_HOLD is a dead parameter** across all strategies. Values 6-14 produce identical results within noise. Can be hardcoded to 8-12 without concern.
5. **STAGE1_R=2.5 is globally optimal** for GreedyRunner. Both 2.0 and 3.0 are worse regardless of other params.
6. **Max absolute return found: +321.5%** (GreedyRunner at RISK=3.5%, STOP=1.3x, CAP=0.8) at S=1.61.
7. **WR=89.2% is the highest win rate** seen in any config (Daily CCI with CCI(8)/ADX<25/OS_Q=-35).

**Updated daily CCI best config:** CCI(8), ADX<25, oversold_quiet=-35, oversold_vol=-55, velocity=40, RSI exit 75/80, CCI exit 220/290, QMH=8. File: `CB28_SWEEP_4_DailyCCI.py` (sweep script contains the full strategy).

**Dead concepts confirmed:** QUIET_MAX_HOLD tuning (dead on all strategies), extreme risk combos (>3.5% risk + 0.8 cap gives S<1.6 everywhere).

**Strategy count:** 81 strategies, ~560 optimization iterations + 876 sweep combos.
---

## Batch 29 - Strategy 1/3: CMORecoveryPortfolio
**Date:** 2026-03-10 UTC
**Concept:** Chande Momentum Oscillator (CMO(14)) as 4th portfolio signal at 0.3% risk alongside CCI+WR+ROC. CMO measures net momentum (-100 to +100).
**Status:** FAILED (CMO adds ZERO trades -- completely collinear with CCI/WR/ROC)
**Optimization:** 0 iterations (no trades to optimize)
**Composite Score:** 80.5/100 (identical to record -- no new trades)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 3.7 | 0.19 | -9.0 | 107 | 66.4 | 1.38 |
| ETH-4h | 0.4 | 0.01 | -11.7 | 89 | 66.3 | 0.63 |
| SOL-4h | 135.3 | 1.92 | -3.9 | 147 | 81.6 | 5.83 |

**Notes:** CMO(14) oversold recovery (-50 to -15) fires on the exact same bars that CCI/WR/ROC already capture. Every CMO recovery overlaps with a higher-priority signal. CMO is DEAD for crypto 4h portfolio.
---

## Batch 29 - Strategy 2/3: CrossAssetBTCSignal
**Date:** 2026-03-10 UTC
**Concept:** BTC CCI recovery as cross-asset entry signal for SOL/ETH at 0.5% risk. When BTC CCI drops below -100 then recovers with velocity>120, enter the target asset. Pre-merge BTC indicators into target data.
**Status:** QUALIFIED -- **NEW ALL-TIME RECORD #17** (SOL S=1.97 > prev record S=1.92)
**Optimization:** 6 iterations (best at iter 2: BTC_CCI_OVERSOLD=-100, velocity=120, risk=0.5%)
**Composite Score:** 81.1/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 3.7 | 0.19 | -9.0 | 107 | 66.4 | 1.38 |
| ETH-4h | 2.3 | 0.08 | -9.5 | 92 | 66.3 | 1.64 |
| SOL-4h | 138.2 | 1.97 | -3.9 | 159 | 81.1 | 5.70 |

**Optimization curve:**
| Iter | BTC_OS | BTC_VEL | RISK | SOL Trades | SOL S | SOL Ret |
|------|--------|---------|------|-----------|-------|---------|
| 0 | -60 | 70 | 0.5% | 174 | 1.90 | 129.1% |
| 1 | -80 | 100 | 0.5% | 162 | 1.92 | 133.7% |
| **2** | **-100** | **120** | **0.5%** | **159** | **1.97** | **138.2%** |
| 3 | -120 | 140 | 0.5% | 151 | 1.94 | 134.8% |
| 4 | -90 | 110 | 0.5% | 160 | 1.95 | 136.8% |
| 5 | -100 | 120 | 1.0% | 159 | 1.95 | 139.1% |
| 6 | -100 | 120 | 0.3% | 159 | 1.97 | 137.9% |

**Notes:** FIRST cross-asset signal in 29 batches. +12 BTC_CROSS trades on SOL are all high quality (deep BTC panic recoveries -> SOL correlation bounce). Sharpe improved +0.05 (1.92->1.97). Sortino 6.56 (prev 6.25), SQN 8.48 (prev 8.28). BTC_CCI_OVERSOLD=-100 is the sweet spot: looser adds noise, tighter removes good trades. Risk 0.3-0.5% all give S=1.97 (0.5% has best return). 1.0% risk hurts Sharpe slightly. BTC cross-asset signal DISABLED for BTC-on-BTC testing.
---

## Batch 29 - Strategy 3/3: LongCycleCCIPortfolio
**Date:** 2026-03-10 UTC
**Concept:** CCI(48) on 4h as daily-equivalent signal (8 days x 6 bars). Captures longer oscillation cycle vs CCI(20). Entry: CCI(48) drops below oversold then recovers. Risk: 0.5%.
**Status:** FAILED (CCI(48) either adds too many low-quality trades or converges to record)
**Optimization:** 4 iterations (convergence to record at tight thresholds)
**Composite Score:** 80.5/100 (converges to record)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 3.7 | 0.19 | -9.0 | 108 | 65.7 | 1.10 |
| ETH-4h | 0.4 | 0.01 | -11.7 | 89 | 66.3 | 0.63 |
| SOL-4h | 135.3 | 1.92 | -3.9 | 147 | 81.6 | 5.83 |

**Optimization curve (SOL):**
| Iter | Oversold Q/V | Lookback | Trades | S | Ret% |
|------|-------------|----------|--------|------|------|
| 0 | -35/-55 | 30 | 240 | 1.59 | 93.0 |
| 1 | -60/-80 | 30 | 219 | 1.67 | 105.6 |
| 2 | -80/-100 | 18 | 187 | 1.72 | 116.1 |
| 3 | -120/-150 | 12 | 156 | 1.88 | 130.5 |
| 4 | -150/-180 | 6 | 147 | 1.92 | 135.3 |

**Notes:** Classic convergence pattern. CCI(48) on 4h captures a smoothed version of the same price oscillations that CCI(20)+WR+ROC already capture. Loose thresholds add dozens of low-quality trades (mostly false recoveries in smoothed CCI). Tight thresholds remove all CCI(48) trades, converging to the record. The daily CCI(8) edge from B27/B28 exists because daily OHLC bars contain fundamentally different information than 4h bars -- you cannot replicate it by using longer CCI periods on 4h data. CCI(48) on 4h is DEAD.
---

### Batch 29 Summary

**Best result: CB29_S2_CrossAssetBTCSignal -- NEW ALL-TIME RECORD #17**
- SOL: S=1.97, +138.2%, DD=-3.9%, 159 trades, WR=81.1%, Sortino=6.56, SQN=8.48
- vs Record #16: S=1.92, +135.3%, DD=-3.9%, 147 trades, WR=81.6%, Sortino=6.25, SQN=8.28

**Key B29 findings:**
1. **CMO is collinear with CCI/WR/ROC** -- adds zero trades to the 4h portfolio. Every oversold recovery is already captured by higher-priority signals.
2. **BTC cross-asset CCI recovery is a new signal family.** First profitable cross-asset signal in 29 batches. Deep BTC panic recoveries (CCI<-100, velocity>120) predict SOL upside with high confidence. +12 trades at 0.5% risk.
3. **CCI(48) on 4h cannot replicate daily CCI edge.** Longer period smooths out the same oscillations, not different ones. Daily data contains intraday aggregation information that 4h bars lack.
4. **Cross-asset signal has optimal filter at BTC_CCI_OVERSOLD=-100.** Looser (-60,-80) adds noise. Tighter (-120,-140) removes good trades. Velocity=120 filters to fast recoveries only.
5. **BTC_CROSS_RISK=0.5% is optimal.** 0.3% gives same Sharpe but less return. 1.0% hurts Sharpe slightly.

**Dead concepts:** CMO entry (collinear with CCI/WR/ROC), CCI(48) on 4h (cannot replicate daily CCI edge)

**Strategy count:** 84 strategies, ~570 optimization iterations + 876 sweep combos.
---

## Batch 30 - Strategy 1/3: ETHCrossAssetSignal
**Date:** 2026-03-10 18:00 UTC
**Concept:** ETH CCI recovery as 5th cross-asset signal (CCI+WR+ROC+BTC_CROSS+ETH_CROSS) on SOL
**Status:** FAILED (Sharpe degraded 1.97->1.89 vs record)
**Optimization:** 2 iterations (best at iter 0 = record without ETH_CROSS)
**Composite Score:** 79.5/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 0.5 | 0.03 | -10.2 | 118 | 63.6 | - |
| ETH-4h | 2.2 | 0.08 | -9.5 | 92 | 66.3 | - |
| SOL-4h | 130.3 | 1.89 | -3.9 | 167 | 77.2 | 5.22 |

**Notes:** ETH cross-asset signal added 8 trades at -100 threshold (6 at tightened -120). All low quality -- Sharpe dropped 1.97->1.89. ETH is a follower asset like SOL, so ETH CCI recovery doesn't predict SOL upside independently. Only BTC (market leader) has cross-asset predictive power. ETH_CROSS is DEAD for SOL portfolio.
---

## Batch 30 - Strategy 2/3: CrossAssetETHTarget
**Date:** 2026-03-10 18:15 UTC
**Concept:** Full multi-signal portfolio (CCI+WR+ROC+BTC_CROSS) targeting ETH-4h instead of SOL
**Status:** FAILED (ETH S=0.08, architecture doesn't work on ETH)
**Optimization:** 0 iterations (ETH fundamentally unresponsive)
**Composite Score:** 81.1/100 (SOL only -- ETH 0)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 3.7 | 0.19 | -9.0 | 107 | 66.4 | - |
| ETH-4h | 2.2 | 0.08 | -9.5 | 92 | 66.3 | - |
| SOL-4h | 138.2 | 1.97 | -3.9 | 159 | 81.1 | 5.70 |

**Notes:** Identical to record CB29_S2 on SOL (same 159 trades, same S=1.97). ETH remains dead (S=0.08) even with BTC cross-asset signal. The entire sideways CCI architecture is SOL-specific. BTC cross-asset doesn't save ETH because the underlying asset doesn't respond to CCI recovery patterns -- not an entry signal problem but an asset behavior problem.
---

## Batch 30 - Strategy 3/3: DualCrossConfluence
**Date:** 2026-03-10 18:30 UTC
**Concept:** Require BOTH BTC AND ETH CCI recovery for highest-conviction SOL entry at 1% risk
**Status:** FAILED (0-1 trades in 5 years -- too restrictive)
**Optimization:** 2 iterations (loosened -80->-60, velocity 100->50)
**Composite Score:** 80.2/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 3.7 | 0.19 | -9.0 | 107 | 66.4 | - |
| ETH-4h | 2.2 | 0.08 | -9.5 | 92 | 66.3 | - |
| SOL-4h | 133.8 | 1.92 | -3.9 | 165 | 79.4 | 5.30 |

**Notes:** At -80 thresholds, dual confluence fired ZERO trades. Even at very loose -60/velocity 50, only 1 DUAL_CROSS trade in 5 years. BTC and ETH CCI recoveries rarely align on the same bar with velocity filtering. The concept is mathematically too restrictive. The 1 trade that did fire was mediocre quality.
---

### Batch 30 Summary
- S1: ETHCrossAssetSignal - FAILED (+130.3%, S=1.89)
- S2: CrossAssetETHTarget - FAILED (+138.2%, S=1.97 SOL but ETH S=0.08)
- S3: DualCrossConfluence - FAILED (+133.8%, S=1.92)
- Qualifiers: 0/3
- Key findings:
1. **ETH cross-asset signal is DEAD for SOL.** ETH is a follower asset (like SOL). Only BTC (market leader) has cross-asset predictive power for altcoin recoveries. ETH CCI recovery adds 6-8 low-quality trades that hurt Sharpe.
2. **ETH as target asset is DEAD.** The entire sideways CCI architecture is SOL-specific. ETH S=0.08 regardless of entry signals, cross-asset data, or portfolio structure. Not fixable by better signals.
3. **Dual cross-asset confluence is too restrictive.** Requiring both BTC and ETH CCI recovery simultaneously produces 0-1 trades in 5 years even at very loose thresholds.
4. **Cross-asset dimension fully exploited by BTC-only signal.** B29's BTC_CROSS at -100/velocity 120 is the complete cross-asset innovation.

**Dead concepts:** ETH cross-asset signal on SOL (follower-to-follower correlation), ETH as target for sideways CCI portfolio, dual cross-asset confluence (too restrictive)

**Strategy count:** 87 strategies, ~574 optimization iterations + 876 sweep combos.
---

## Batch 31 - Strategy 1/3: BTCStabilityFilter
**Date:** 2026-03-10 UTC
**Concept:** BTC CCI as FILTER (not signal) for SOL CCI/WR/ROC entries -- require BTC CCI(20) > floor for entry
**Status:** FAILED (Sharpe 1.81 < record 1.97, blocked 20 good trades)
**Optimization:** 2 iterations (floor=0 -> floor=-50)
**Composite Score:** 72.4/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 3.7 | 0.19 | -9.0 | 107 | 66.4 | 0.73 |
| ETH-4h | -3.6 | -0.14 | -12.4 | 84 | 61.9 | 0.59 |
| SOL-4h | 100.1 | 1.81 | -4.0 | 139 | 81.3 | 4.71 |

**Notes:** BTC stability filter removed 20 good SOL trades at -50 floor (34 at floor=0). SOL recoveries work REGARDLESS of BTC state. When SOL dips while BTC is also weak, the bounce is still profitable. Concept is dead.
---

## Batch 31 - Strategy 2/3: QualityScaledPortfolio
**Date:** 2026-03-10 UTC
**Concept:** Extend B20 quality-scaled risk to ALL 4 signals -- CCI 1.5-3%, WR 0.5-1.5%, ROC 0.3-0.7%, BTC_CROSS 0.3-0.7%
**Status:** FAILED (Sharpe 1.87 < record 1.97, DD -5.5% vs -3.88%)
**Optimization:** 0 iterations (amplification tradeoff, not optimizable)
**Composite Score:** 78.9/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 5.5 | 0.27 | -9.0 | 107 | 66.4 | 1.02 |
| ETH-4h | 3.9 | 0.13 | -9.1 | 92 | 66.3 | 1.39 |
| SOL-4h | 165.7 | 1.87 | -5.5 | 159 | 81.1 | 6.52 |

**Notes:** Same 159 trades as record (quality scaling doesn't change entries). +27.5% more return (+165.7 vs +138.2) but -0.10 Sharpe (1.87 vs 1.97) and -1.6% DD (-5.5 vs -3.88). Quality-scaled risk is just another form of amplification -- allocates 1.5-3% CCI vs flat 2%, net effect is higher avg risk. Already documented in B20 efficiency frontier. Not a new edge.
---

## Batch 31 - Strategy 3/3: ConfirmationDelay
**Date:** 2026-03-10 UTC
**Concept:** Wait 1 bar after CCI/WR/ROC signal fires, require indicator still above confirm floor next bar. BTC_CROSS exempt.
**Status:** FAILED (Sharpe 1.21 < record 1.97, catastrophic degradation)
**Optimization:** 0 iterations (fundamental design flaw, not optimizable)
**Composite Score:** 57.0/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 5.4 | 0.28 | -7.3 | 87 | 67.8 | 1.31 |
| ETH-4h | 1.8 | 0.08 | -8.8 | 72 | 62.5 | 0.93 |
| SOL-4h | 57.8 | 1.21 | -7.4 | 128 | 73.4 | 3.39 |

**Notes:** Catastrophic failure. 1-bar delay loses 31 trades (128 vs 159). WR dropped from 81.1% to 73.4% -- delayed entry enters at higher price, MISSING the initial recovery pop. The best CCI trades are the ones that spike immediately; by the time you confirm, you've already missed the move. This is the opposite of mean reversion -- the signal IS the entry. DD nearly doubled (-7.4% vs -3.88%).
---

### Batch 31 Summary (2026-03-10)
- S1: BTCStabilityFilter - FAILED (+100.1%, S=1.81)
- S2: QualityScaledPortfolio - FAILED (+165.7%, S=1.87)
- S3: ConfirmationDelay - FAILED (+57.8%, S=1.21)
- Qualifiers: 0/3
- Key findings:
1. **BTC stability filter DEAD.** SOL recoveries work regardless of BTC state. Filtering by BTC CCI > floor removes profitable trades. Even -50 floor loses 20 trades and 0.16 Sharpe.
2. **Quality-scaled risk across all signals = amplification, not a new edge.** Variable 1.5-3% CCI risk produces same trades with higher avg exposure. Already captured in B20/B25 efficiency frontiers.
3. **Entry confirmation delay is CATASTROPHIC for mean reversion.** CCI recovery signals that spike on bar N have often moved 3-5% by bar N+1. Delaying loses the edge entirely. WR drops from 81% to 73%, S drops from 1.97 to 1.21. The signal IS the entry -- no room for confirmation.

**Dead concepts:** BTC CCI stability filter for SOL entries, quality-scaled risk across all signals (just amplification), entry confirmation delay (kills mean reversion timing)

**Strategy count:** 90 strategies, ~576 optimization iterations + 876 sweep combos.
---

## Batch 32 - Strategy 1/3: CCIPeriodSweep
**Date:** 2026-03-10 UTC
**Concept:** Grid sweep CCI period {15, 17, 20, 22, 25} on SOL-4h -- test if default CCI(20) is optimal
**Status:** FAILED (CCI(20) confirmed optimal, no improvement found)
**Optimization:** 0 iterations (sweep, not iterative)
**Composite Score:** 81.1/100 (matches record at CCI=20)

| CCI Period | Sharpe | Return% | MaxDD% | Trades | WR% |
|-----------|--------|---------|--------|--------|-----|
| 15 | 1.4861 | 90.3 | -5.8 | 155 | 78.1 |
| 17 | 1.7218 | 114.0 | -4.4 | 159 | 80.5 |
| **20** | **1.9656** | **138.2** | **-3.9** | **159** | **81.1** |
| 22 | 1.7744 | 109.1 | -3.9 | 153 | 81.0 |
| 25 | 1.6172 | 90.7 | -4.6 | 151 | 79.5 |

**Notes:** CCI(20) is a clear optimum. Sharp peak -- CCI(17) is -0.24 Sharpe, CCI(22) is -0.19 Sharpe. Shorter periods are noisier (CCI(15) DD=-5.8%), longer periods are too smooth (CCI(25) loses 8 trades). The standard default happened to be optimal for crypto 4h. No hidden edge here.
---

## Batch 32 - Strategy 2/3: DetectionWindowSweep
**Date:** 2026-03-10 UTC
**Concept:** Grid sweep CCI_LOOKBACK {3-7} x CCI_VEL_BARS {1-3} = 15 combos on SOL-4h
**Status:** FAILED (LB=5, VB=2 confirmed optimal, no improvement found)
**Optimization:** 0 iterations (sweep)
**Composite Score:** 81.1/100 (matches record at LB=5, VB=2)

| LB | VB | Sharpe | Return% | MaxDD% | Trades | WR% |
|----|-----|--------|---------|--------|--------|-----|
| 3 | 2 | 1.5881 | 73.8 | -3.2 | 108 | 80.6 |
| 4 | 2 | 1.7987 | 102.8 | -3.9 | 135 | 80.7 |
| 4 | 3 | 1.8001 | 108.9 | -4.6 | 143 | 79.7 |
| 5 | 1 | 1.9193 | 103.4 | -4.5 | 148 | 79.0 |
| **5** | **2** | **1.9656** | **138.2** | **-3.9** | **159** | **81.1** |
| 5 | 3 | 1.7903 | 118.1 | -4.6 | 156 | 79.5 |
| 6 | 2 | 1.9501 | 138.7 | -3.9 | 163 | 80.4 |
| 7 | 2 | 1.8446 | 130.1 | -3.9 | 173 | 78.0 |

**Notes:** LB=5/VB=2 is optimal. LB=6/VB=2 is close (S=1.95, +4 trades, -0.7% WR) -- wider lookback catches slightly more signals but at lower quality. VB=2 dominates VB=1 and VB=3 everywhere. VB=1 is too reactive (misses real recoveries), VB=3 is too slow (enters late). Shorter LB (<5) kills trade count; longer LB (>5) adds noise. Pattern: recovery detection needs exactly 20h lookback and 8h velocity window.
---

## Batch 32 - Strategy 3/3: RegimeBoundarySweep
**Date:** 2026-03-10 UTC
**Concept:** Grid sweep ADX_CEIL {24-30} x ATR_PCTILE_THRESH {30-50} = 20 combos on SOL-4h
**Status:** FAILED (ADX=28/PCTILE=45 marginally better S=1.9828 but within noise +0.017)
**Optimization:** 0 iterations (sweep)
**Composite Score:** 81.3/100 (PCTILE=45), 81.1/100 (PCTILE=40 record)

| ADX | PCT | Sharpe | Return% | MaxDD% | Trades | WR% |
|-----|-----|--------|---------|--------|--------|-----|
| 24 | 40 | 1.7191 | 96.7 | -3.9 | 121 | 81.8 |
| 26 | 40 | 1.7754 | 112.0 | -3.9 | 141 | 80.8 |
| 26 | 45 | 1.7922 | 112.3 | -3.9 | 140 | 80.7 |
| 28 | 30 | 1.9326 | 134.3 | -3.9 | 160 | 80.0 |
| 28 | 35 | 1.9277 | 133.7 | -3.9 | 159 | 79.9 |
| **28** | **40** | **1.9656** | **138.2** | **-3.9** | **159** | **81.1** |
| **28** | **45** | **1.9828** | **138.7** | **-3.9** | **158** | **81.0** |
| 28 | 50 | 1.8796 | 118.9 | -3.9 | 153 | 79.7 |
| 30 | 40 | 1.7315 | 117.7 | -3.9 | 166 | 78.3 |
| 30 | 45 | 1.7464 | 118.1 | -3.9 | 165 | 78.2 |

**Notes:** ADX<28 is clearly optimal -- ADX<24 loses 38 trades (too restrictive), ADX<30 adds 7 low-quality trades (too loose). PCTILE=45 is marginally better than 40 (+0.017 Sharpe, +0.5% return, -1 trade) but within noise. PCTILE=50 drops sharply (-0.086 Sharpe) by classifying too many bars as volatile. The regime boundary is a smooth gradient with an optimum at PCTILE=40-45 -- no hidden edge. ADX=28 has been the right call since B4.
---

### Batch 32 Summary (2026-03-10)
- S1: CCIPeriodSweep - FAILED (CCI(20) optimal, clear peak)
- S2: DetectionWindowSweep - FAILED (LB=5/VB=2 optimal, record confirmed)
- S3: RegimeBoundarySweep - FAILED (ADX=28/PCTILE=45 marginal +0.017 Sharpe, within noise)
- Qualifiers: 0/3
- Key findings:
1. **CCI(20) is the optimal period for crypto 4h.** Sharp peak at 20 -- both shorter (noisy) and longer (smooth) periods degrade Sharpe by 0.19-0.48. The standard default was correct.
2. **LB=5/VB=2 is the optimal detection window.** 20h lookback + 8h velocity window perfectly matches SOL 4h mean-reversion cycle. All 14 other combos are worse.
3. **ADX<28 is clearly the right ceiling.** ADX<24 loses trades, ADX<30 adds noise. PCTILE=45 vs 40 is +0.017 Sharpe (within noise, not a record).
4. **All record parameters validated as optimal across 40 sweep combos.** CCI(20), LB=5, VB=2, ADX<28, PCTILE=40 -- every default parameter is at or within noise of the optimum. The architecture has no hidden parameter headroom.

**Dead concepts:** CCI period tuning (20 is optimal), lookback/velocity window tuning (5/2 optimal), regime boundary tuning (28/40 optimal, 45 marginal)

**Strategy count:** 93 strategies (3 sweeps, 40 combos), ~576 optimization iterations + 916 sweep combos.
---

## Batch 33 - Strategy 1/3: LiquiditySweepReversal
**Date:** 2026-03-10 UTC
**Concept:** SMC liquidity sweep: detect swing low sweep (wick below, close above) with 0.3-2.0x ATR penetration, same exit architecture as record
**Status:** FAILED (Sharpe < 0.8, too few trades)
**Optimization:** 0 iterations (dead on arrival)
**Composite Score:** 23.5/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -3.5 | -0.24 | -7.9 | 36 | 52.8 | 1.36 |
| ETH-4h | 0.0 | 0.00 | -11.5 | 38 | 60.5 | 2.49 |
| SOL-4h | 6.8 | 0.29 | -8.6 | 33 | 60.6 | 4.54 |

**Notes:** Swing low sweeps too rare on 4h crypto (33 trades in 5yr). The pattern needs 5m-15m for sufficient events. SOL best but still very weak.
---

## Batch 33 - Strategy 2/3: FairValueGapFill
**Date:** 2026-03-10 UTC
**Concept:** SMC Fair Value Gap: detect bullish FVGs (candle[-3].High < candle[-1].Low), track active gaps, enter when price fills gap within 20 bars
**Status:** FAILED (Sharpe < 0.8, DD > -8%)
**Optimization:** 0 iterations (structural weakness)
**Composite Score:** 38.7/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -2.3 | -0.10 | -13.3 | 114 | 62.3 | 1.15 |
| ETH-4h | 4.1 | 0.15 | -8.5 | 92 | 64.1 | 1.48 |
| SOL-4h | 28.4 | 0.73 | -13.7 | 99 | 71.7 | 2.50 |

**Notes:** 24/7 crypto has no true gaps. Impulse candle gaps are noise. Decent trade count (99-114) and WR (71.7% SOL) but drawdowns 3x worse than CCI. Confirms CB01 S3 finding.
---

## Batch 33 - Strategy 3/3: BOSOrderBlockPullback
**Date:** 2026-03-10 UTC
**Concept:** SMC Break of Structure: detect close breaking above swing high, enter when price pulls back 40-100% of impulse move toward order block zone
**Status:** FAILED (Sharpe < 0.8, DD > -8%)
**Optimization:** 0 iterations (structural weakness)
**Composite Score:** 40.1/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -2.1 | -0.08 | -16.0 | 97 | 58.8 | 1.37 |
| ETH-4h | -11.3 | -0.35 | -23.6 | 114 | 56.1 | 1.41 |
| SOL-4h | 41.5 | 0.76 | -11.6 | 146 | 62.3 | 3.96 |

**Notes:** Best of the three SMC patterns (S=0.76, 146 trades on SOL) but still 60% weaker than CCI. Pullback entries without oscillator timing have poor precision. BTC/ETH drawdowns catastrophic (-16%, -24%).
---

### Batch 33 Summary (2026-03-10)
- S1: LiquiditySweepReversal - FAILED (SOL S=0.29, +6.8%, 33 trades)
- S2: FairValueGapFill - FAILED (SOL S=0.73, +28.4%, DD=-13.7%)
- S3: BOSOrderBlockPullback - FAILED (SOL S=0.76, +41.5%, DD=-11.6%)
- Qualifiers: 0/3
- Key findings:
1. **SMC price structure patterns are fundamentally inferior to CCI on crypto 4h.** Best SMC (BOS pullback) S=0.76 vs CCI S=1.97 -- 60% weaker Sharpe, 3x worse drawdowns.
2. **Liquidity sweeps too rare on 4h** (33 trades in 5yr). Need 5m-15m timeframe for sufficient events.
3. **FVGs don't exist in 24/7 crypto** in the traditional sense. Impulse candle gaps are noise.
4. **SMC patterns need tick/order flow data** to work properly. Pure OHLCV lacks the granularity.
5. **All three fail on BTC/ETH** (negative returns). SOL-only edge, and weak even there.

**Dead concepts:** SMC liquidity sweeps on 4h, FVG fills on crypto, BOS pullback without oscillator timing, all SMC patterns on pure OHLCV data

**Strategy count:** 96 strategies, ~576 optimization iterations + 916 sweep combos.
---

## Batch 34 - Strategy 1/3: EhlersFisherRecovery
**Date:** 2026-03-10 UTC
**Concept:** Ehlers Fisher Transform of median price as standalone entry. Fisher normalizes to Gaussian, creates sharp turning points. Entry: fisher_min5 drops below oversold, recovers above threshold.
**Status:** FAILED (Sharpe < 0.8, too few trades)
**Optimization:** 1 iteration (loosened thresholds from -1.5/-0.5 to -0.8/-0.2)
**Composite Score:** 18.5/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -7.1 | -0.68 | -8.8 | 12 | 25.0 | -1.22 |
| ETH-4h | 1.2 | 0.10 | -7.3 | 22 | 63.6 | 1.16 |
| SOL-4h | 5.4 | 0.22 | -8.8 | 46 | 65.2 | 3.16 |

**Notes:** Fisher Transform too rare on 4h crypto at strict thresholds (0-2 trades). Loosened to -0.8/-0.2: 46 SOL trades but S=0.22, WR=65.2%. Fisher creates turning points but lacks CCI's multi-bar depth/velocity detection. Fundamentally weaker signal.
---

## Batch 34 - Strategy 2/3: HurstRegimeFilter
**Date:** 2026-03-10 UTC
**Concept:** Rolling Hurst exponent (R/S method, 100-bar window) as filter on record CCI+WR+ROC+BTC_CROSS entries. Hurst<0.50 = mean-reverting regime.
**Status:** FAILED (SOL Sharpe 1.13 vs record 1.97, only 55 trades)
**Optimization:** 1 iteration (loosened Hurst ceiling from 0.45 to 0.50 -- 0.45 gave only 4 trades)
**Composite Score:** 47.3/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 0.2 | 0.03 | -2.7 | 24 | 58.3 | 0.94 |
| ETH-4h | 17.2 | 0.94 | -4.3 | 34 | 82.3 | 2.92 |
| SOL-4h | 33.2 | 1.13 | -4.5 | 55 | 81.8 | 4.95 |

**Notes:** Hurst<0.45 catastrophic (4 trades on SOL). Loosened to H<0.50: 55 trades with S=1.13, WR=81.8%. Filter removed 65% of trades indiscriminately. **ETH S=0.94 is BEST ETH RESULT EVER** (typically S=0.2-0.3). Hurst identifies mean-reverting periods well on ETH but removes too many good SOL trades. Asset-specific Hurst filtering may have future value.
---

## Batch 34 - Strategy 3/3: EhlersCyberCycleEntry
**Date:** 2026-03-10 UTC
**Concept:** Ehlers Cyber Cycle bandpass filter as standalone entry. Extracts dominant cycle from price. Entry on zero-crossover from negative to positive (cycle trough turn).
**Status:** FAILED (DD > -8%, Sharpe < record)
**Optimization:** 2 iterations (iter2: 1.3x stop+RSI<50 killed SOL; iter3: 1.3x stop only made DD worse)
**Composite Score:** 43.8/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -5.5 | -0.26 | -10.7 | 112 | 60.7 | 0.95 |
| ETH-4h | -1.9 | -0.07 | -11.9 | 96 | 63.5 | 1.05 |
| SOL-4h | 60.5 | 0.95 | -12.4 | 148 | 70.3 | 2.80 |

**Notes:** Best alternative entry signal tested so far (S=0.95, 148 trades). Better than Williams %R (S=1.35, 101 trades when combined with CCI exits). Cycle crossover fires at inflection points where price is still dipping -- tighter stops (1.3x) HURT because entries need room. RSI<50 filter killed 76% of SOL trades. 1.5x stop is optimal for cycle entries. DD=-12.4% is structural (consecutive stops in volatile periods). S=0.95 is the ceiling for standalone Cyber Cycle.
---

### Batch 34 Summary (2026-03-10)
- S1: EhlersFisherRecovery - FAILED (SOL S=0.22, +5.4%, 46 trades)
- S2: HurstRegimeFilter - FAILED (SOL S=1.13, +33.2%, 55 trades -- best ETH ever S=0.94)
- S3: EhlersCyberCycleEntry - FAILED (SOL S=0.95, +60.5%, DD=-12.4%, 148 trades)
- Qualifiers: 0/3
- Key findings:
1. **Ehlers Fisher Transform dead on 4h crypto.** Too rare at strict thresholds, too weak at loose thresholds. Lacks CCI's multi-bar depth/velocity detection.
2. **Hurst exponent (H<0.50) dramatically helps ETH (S=0.94, best ever)** but removes 65% of SOL trades indiscriminately. Asset-specific filtering potential.
3. **Ehlers Cyber Cycle is the best non-CCI entry signal tested (S=0.95, 148 trades).** Fires at cycle troughs. Tighter stops HURT (entries need room at inflection points). DD=-12.4% is structural ceiling.
4. **DSP indicators are fundamentally weaker than CCI for crypto 4h sideways.** CCI's multi-bar oversold-to-recovery detection is specifically tuned for mean reversion. DSP cycle detection is more general but less precise.

**Dead concepts:** Ehlers Fisher Transform on 4h crypto (too rare/weak), Hurst<0.45 filter (too strict, eliminates nearly all trades), RSI<50 filter on cycle entries (kills 76% of trades), 1.3x stop on Cyber Cycle (entries need room at inflection)

**Strategy count:** 99 strategies, ~580 optimization iterations + 916 sweep combos.
---

## Batch 35 - Strategy 1/3: CyberCyclePortfolio
**Date:** 2026-03-10 UTC
**Concept:** Add Ehlers Cyber Cycle zero-crossover as 5th portfolio signal (0.5% risk) to record CB29_S2 4-signal portfolio. Priority: CCI > WR > ROC > BTC_CROSS > CYBER.
**Status:** FAILED (return below threshold, not record-beating)
**Optimization:** 0 iterations (baseline only)
**Composite Score:** 79.3/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +2.0 | 0.10 | -11.2 | 153 | 62.8 | - |
| ETH-4h | -0.4 | -0.01 | -11.1 | 127 | 64.6 | - |
| SOL-4h | +128.8 | 1.88 | -3.9 | 200 | 76.0 | 5.53 |

**Notes:** Adding Cyber Cycle as 5th signal brought 41 extra trades (159->200) but diluted WR from 81.1% to 76.0%. Cyber entries are lower quality (S=0.95 standalone vs CCI S=1.97). The extra trades net negative -- 5 signals is one too many. Portfolio diversification has diminishing returns beyond 4 signals.
---

## Batch 35 - Strategy 2/3: PriceCCIDivergence
**Date:** 2026-03-10 UTC
**Concept:** Regular bullish divergence entry -- price makes 10-bar lower low but CCI makes 10-bar higher low. Tests classic divergence detection on modern exit architecture.
**Status:** FAILED (S=0.53, too few trades, negative returns on BTC/ETH)
**Optimization:** 0 iterations (fundamentally weak signal)
**Composite Score:** 35.4/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +0.2 | 0.02 | -7.3 | 43 | 60.5 | 1.30 |
| ETH-4h | -5.9 | -0.43 | -11.0 | 29 | 48.3 | 0.62 |
| SOL-4h | +13.2 | 0.53 | -7.8 | 40 | 72.5 | 4.47 |

**Notes:** Price-CCI divergence is fundamentally unreliable on 4h crypto. Only 40 SOL trades in 5 years. B8 tested divergence with primitive exits and it was dead; retesting with modern exits confirms it's still dead. Divergence patterns need clean trending-to-sideways transitions that are rare in 24/7 crypto markets. WR=72.5% is decent but not enough trades to matter.
---

## Batch 35 - Strategy 3/3: EnsembleCCIWR
**Date:** 2026-03-10 UTC
**Concept:** Require BOTH CCI and Williams %R to simultaneously show oversold->recovery. Dual confirmation = higher confidence entry at 2% risk.
**Status:** FAILED (return below threshold, S=1.85 below record S=1.97)
**Optimization:** 5 iterations (best at iter 3)
**Composite Score:** 79.7/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | -5.2 | -0.37 | -8.8 | 56 | 57.1 | - |
| ETH-4h | -2.9 | -0.12 | -12.2 | 66 | 63.6 | - |
| SOL-4h | +108.3 | 1.85 | -3.9 | 107 | 85.0 | 5.45 |

**Optimization history:**
- Iter1 (baseline, strict WR): SOL S=1.33, 70 trades, WR=84.3% -- too few trades
- Iter2 (WR lookback 5->8): SOL S=1.23, 79 trades -- worse, wider lookback adds low-quality
- Iter3 (looser WR OS/REC: -55/-40q, -60/-45v): SOL S=1.85, 107 trades, WR=85.0% -- **BEST**
- Iter4 (2.5% risk): SOL S=1.77, DD=-4.8% -- more return but worse Sharpe/DD
- Iter5 (1.3x stop): SOL S=1.82, DD=-4.5% -- tighter stop doesn't help here

**Notes:** Ensemble CCI+WR achieves WR=85.0% (highest single-signal WR ever) and S=1.85 as standalone. The WR filter acts as a quality gate that removes ~18 CCI entries that would have lost. However, only 107 trades vs record's 159 limits return. Key insight: WR_OVERSOLD=-55 (not -70) is the sweet spot -- shallow WR dips that coincide with CCI recovery identify the highest-quality entries. Could be used as a premium signal tier in future portfolios.

**Dead concepts:** Price-CCI divergence on 4h crypto (too few and unreliable), 5th portfolio signal at 0.5% risk (dilutive), strict WR thresholds (-70/-30) for ensemble (too few trades), wider WR lookback (8 bars adds noise), 2.5% risk on ensemble (hurts Sharpe), 1.3x stop on ensemble (similar to 1.5x).

### Batch 35 Summary
- S1: CyberCyclePortfolio - FAILED (+128.8%, S=1.88, dilutive 5th signal)
- S2: PriceCCIDivergence - FAILED (+13.2%, S=0.53, divergence dead on crypto)
- S3: EnsembleCCIWR - FAILED (+108.3%, S=1.85, WR=85.0% highest ever but too few trades)
- Qualifiers: 0/3
- Key findings:
1. **5th portfolio signal is dilutive.** Cyber Cycle at 0.5% brought 41 extra trades but dropped WR from 81.1% to 76.0%. 4 signals is the portfolio saturation point.
2. **Price-CCI divergence dead on 4h crypto** (confirmed B8 finding with modern exits).
3. **WR as quality gate on CCI yields WR=85.0%** (highest ever single-signal WR) and S=1.85. Looser WR thresholds (-55/-40) work as filter, strict (-70/-30) too restrictive. Potential as premium tier in future multi-tier portfolios.
4. **Ensemble approach trades quality for quantity** -- fundamentally capped because it requires overlap of two independent oscillator signals.

**Strategy count:** 102 strategies, ~585 optimization iterations + 916 sweep combos.
---

## Batch 36 - Strategy 1/3: DepthFilteredCyber
**Date:** 2026-03-10 UTC
**Concept:** Same 5-signal portfolio as CB35_S1 but Cyber signal requires: cycle was < -0.8 within 5 bars (depth) AND crossover velocity > 0.3. Filters noise crossovers.
**Status:** FAILED (S=1.94 below record S=1.97)
**Optimization:** 6 iterations (best at iter 3)
**Composite Score:** 80.3/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +2.0 | 0.10 | -11.2 | 153 | 62.8 | - |
| ETH-4h | -0.4 | -0.01 | -11.1 | 127 | 64.6 | - |
| SOL-4h | +136.1 | 1.94 | -3.9 | 175 | 78.3 | - |

**Optimization history:**
- Iter1 (depth=-0.5, vel=0.2): SOL S=1.92, +133.4%, 178 trades, WR=77.5%
- Iter2 (depth=-0.3, vel=0.1 -- looser): SOL S=1.91, +131.1%, 190 trades -- worse
- Iter3 (depth=-0.8, vel=0.3 -- stricter): SOL **S=1.94, +136.1%, 175 trades, WR=78.3%** -- BEST
- Iter4 (depth=-1.0, vel=0.4 -- very strict): SOL S=1.94, +135.3%, 172 trades -- same Sharpe, less return
- Iter5 (depth=-1.0, vel=0.3): SOL S=1.94, +135.3%, 172 trades -- same as iter4
- Iter6 (depth=-0.8, vel=0.3, +WR gate): SOL S=1.93, +134.8%, 171 trades -- WR gate over-filters

**Notes:** Depth+velocity filter on Cyber improved S1 from 1.88->1.94 by removing 25 noise crossovers (200->175 trades). Stricter filters help up to -0.8/0.3, then plateau. WR gate on Cyber is redundant (over-filters). The depth check mirrors CCI's min5 approach -- "was the cycle deep enough to signal a real trough?" Cyber with this filter is the best non-CCI signal ever tested (contributes ~16 clean trades at 0.5% risk).
---

## Batch 36 - Strategy 2/3: WRConfirmedCyber
**Date:** 2026-03-10 UTC
**Concept:** Same 5-signal portfolio but Cyber only fires if WR was also oversold (< -50) in last 5 bars. WR confirmation for Cyber entries.
**Status:** FAILED (S=1.85 below record S=1.97)
**Optimization:** 0 iterations (baseline only)
**Composite Score:** 78.2/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +3.8 | 0.19 | -10.8 | 135 | 64.4 | - |
| ETH-4h | +0.4 | 0.02 | -10.5 | 115 | 64.3 | - |
| SOL-4h | +124.6 | 1.85 | -3.9 | 183 | 76.5 | - |

**Notes:** WR gate on Cyber removes too many trades (200->183) without sufficient quality improvement (WR 76.0%->76.5%). WR confirmation catches fewer Cyber entries than depth filter but doesn't catch the right ones. Depth filter is superior to WR confirmation for Cyber.
---

## Batch 36 - Strategy 3/3: LowerRiskCyber
**Date:** 2026-03-10 UTC
**Concept:** Same 5-signal portfolio but Cyber risk halved from 0.5% to 0.25%. Minimizes dilution per-trade.
**Status:** FAILED (S=1.89 below record S=1.97)
**Optimization:** 0 iterations (baseline only)
**Composite Score:** 79.4/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +2.5 | 0.13 | -11.0 | 147 | 61.2 | - |
| ETH-4h | +0.1 | 0.00 | -10.2 | 127 | 64.6 | - |
| SOL-4h | +127.5 | 1.89 | -3.9 | 200 | 76.0 | - |

**Notes:** Halving Cyber risk is marginal improvement (S=1.88->1.89). Same 200 trades, same WR, just smaller losses on bad Cyber entries. Depth filtering (S1) is far more effective than risk reduction (S3).
---

### Batch 36 Summary
- S1: DepthFilteredCyber - FAILED (+136.1%, S=1.94, depth+vel filter optimal at -0.8/0.3)
- S2: WRConfirmedCyber - FAILED (+124.6%, S=1.85, WR gate inferior to depth filter)
- S3: LowerRiskCyber - FAILED (+127.5%, S=1.89, risk reduction marginal)
- Qualifiers: 0/3
- Key findings:
1. **Depth+velocity filter is the correct approach for Cyber.** Improved S from 1.88->1.94 by removing 25 noise crossovers. Mirrors CCI's own min5 depth-check philosophy.
2. **Optimal Cyber filter: depth < -0.8 within 5 bars, velocity > 0.3.** Stricter/looser both converge back to same Sharpe.
3. **WR gate on Cyber is redundant** -- depth filter catches the right bad trades, WR confirmation catches different (wrong) ones.
4. **5-signal filtered portfolio (S=1.94) is competitive** but still below record 4-signal (S=1.97). The remaining 0.03 Sharpe gap is the irreducible cost of Cyber's lower base quality.
5. **Filtered Cyber contributes ~16 clean trades at 0.5% risk** -- best non-CCI signal ever when properly filtered.

**Strategy count:** 105 strategies, ~591 optimization iterations + 916 sweep combos.
---

## Batch 37 - Strategy 1/3: SemivarianceQualityFilter
**Date:** 2026-03-10 UTC
**Concept:** Academic-inspired realized semivariance ratio as quality gate on CCI entries -- downside semivar > 55% of total = high quality (2% risk), else low quality (1.5% risk)
**Status:** FAILED (return below 150% threshold despite best DD ever)
**Optimization:** 0 iterations (concept test)
**Composite Score:** ~82/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| SOL-4h | 107.8 | 1.95 | -2.9 | 175 | 78.3 | 0.62 |

**Notes:** Best DD ever (-2.9%) but sacrificed 28% return vs record. Most CCI entries classified as "low quality" because CCI recovery happens AFTER panic subsides, not during it. Semivariance ratio doesn't align with CCI timing.
---

## Batch 37 - Strategy 2/3: DrawdownScaledRisk
**Date:** 2026-03-10 UTC
**Concept:** Academic asymmetric mean reversion -- scale CCI risk 1.5-3% based on drawdown from 50-bar high (deeper dip = larger position)
**Status:** FAILED (DD cost erodes Sharpe vs record)
**Optimization:** 0 iterations (concept test)
**Composite Score:** ~80/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| SOL-4h | 147.2 | 1.91 | -4.4 | 175 | 78.3 | 0.84 |

**Notes:** Best return of batch (+147.2%) and confirms asymmetric mean reversion works for crypto. But DD cost (-4.4% vs -3.9%) and slightly lower Sharpe (1.91 vs 1.97). Concept valid but not Sharpe-optimal at these risk levels.
---

## Batch 37 - Strategy 3/3: ReverseSemivarianceEntry
**Date:** 2026-03-10 UTC
**Concept:** Semivariance flip (downside semivar drops below upside) as 5th portfolio signal replacing Cyber Cycle
**Status:** FAILED (dead signal, lower quality than Cyber)
**Optimization:** 0 iterations (concept test)
**Composite Score:** ~78/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| SOL-4h | 123.3 | 1.86 | -3.7 | 187 | 75.4 | 0.66 |

**Notes:** Semivar flip fires at different times but with lower quality (WR 75.4% vs 78.3%). More trades (187 vs 175) but lower Sharpe. Dead as replacement for depth-filtered Cyber.
---

**Batch 37 Summary (Academic-Inspired Innovations):**
- 0/3 qualified. Record S=1.97 stands.
- Best DD ever: -2.9% (SemivarianceQualityFilter) but costs 28% return.
- Drawdown-scaled risk confirms asymmetric mean reversion but DD tradeoff is Sharpe-negative.
- Semivar flip entry is dead (lower quality than Cyber Cycle).
- Academic concepts from semivariance/asymmetric reversion literature have limited applicability to CCI-based architecture.
- **Strategy count:** 108 strategies, ~591 optimization iterations + 916 sweep combos.
---

## Batch 38 - Strategy 1/3: EarlierBreakevenCCI
**Date:** 2026-03-10 UTC
**Concept:** 4-signal portfolio with BREAKEVEN_R=0.6 (testing if earlier break-even continues B12 improvement trajectory from 1.0->0.8)
**Status:** FAILED (no-op -- 0.6R BE identical to 0.8R in practice)
**Optimization:** 0 iterations (single parameter test)
**Composite Score:** 81.0/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 3.7 | 0.19 | -9.0 | 107 | 66.4 | 1.38 |
| ETH-4h | 6.0 | 0.22 | -9.5 | 92 | 66.3 | 1.71 |
| SOL-4h | 137.0 | 1.97 | -3.9 | 158 | 80.4 | 0.87 |

**Notes:** 0.6R break-even gives identical Sharpe to 0.8R. Trades that reach 0.6R profit almost always reach 0.8R because CCI recovery momentum carries through. 0.8R is the proven sweet spot -- going lower is a no-op.
---

## Batch 38 - Strategy 2/3: FourTierLoserCut
**Date:** 2026-03-10 UTC
**Concept:** 4-tier loser cut: bar4 R<-1.2, bar6 R<-0.9, bar8 R<-0.5, bar10 R<=0 (extending B17's 2-tier from 2 to 4 tiers)
**Status:** FAILED (too aggressive, cuts recoverable trades)
**Optimization:** 0 iterations (concept test)
**Composite Score:** 79.4/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 4.5 | 0.23 | -8.9 | 107 | 66.4 | 1.70 |
| ETH-4h | 7.6 | 0.28 | -8.0 | 92 | 66.3 | 2.14 |
| SOL-4h | 119.5 | 1.86 | -3.6 | 156 | 79.5 | 0.77 |

**Notes:** Best DD ever (-3.6%) but -0.11 Sharpe vs record. Intermediate tiers (bar4 R<-1.2, bar8 R<-0.5) cut trades that would have recovered. 2-tier (bar7/bar10) is already optimal granularity. More tiers = diminishing returns.
---

## Batch 38 - Strategy 3/3: CompactDefense
**Date:** 2026-03-10 UTC
**Concept:** Combined STOP_MULT=1.3 + BREAKEVEN_R=0.6 (tighter stop for bigger position + earlier BE)
**Status:** FAILED (return passes 150% but DD cost drops Sharpe)
**Optimization:** 2 iterations (tested 1.3x+0.6R, then 1.4x+0.8R)
**Composite Score:** 80.5/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 5.5 | 0.28 | -8.9 | 107 | 66.4 | 1.53 |
| ETH-4h | 2.6 | 0.09 | -9.5 | 92 | 66.3 | 0.68 |
| SOL-4h | 144.8 | 1.94 | -4.2 | 159 | 81.1 | 0.91 |

**Notes:** Stop-Sharpe tradeoff is smooth and monotonic: 1.5x=S1.97/DD-3.9%, 1.4x=S1.94/DD-4.2%, 1.3x=S1.93/DD-4.5%. Each 0.1x tighter gives ~6-7% more return but -0.03 Sharpe. 1.5x is composite-optimal. Defense architecture fully optimized.

**Optimization history:**
- Iter1: STOP=1.3, BE=0.6 -> SOL S=1.93, +151.0%, DD=-4.5% (best return)
- Iter2: STOP=1.4, BE=0.8 -> SOL S=1.94, +144.8%, DD=-4.2% (best composite)
---

**Batch 38 Summary (Defense Exit Refinements):**
- 0/3 qualified. Record S=1.97 stands.
- **DEFENSE ARCHITECTURE IS FULLY OPTIMIZED:**
  - Break-even: 0.8R is sweet spot (0.6R is no-op)
  - Stop multiplier: 1.5x is Sharpe-optimal (1.3-1.4x trade Sharpe for return)
  - Loser cut: 2-tier (bar7/bar10) is optimal granularity (4-tier too aggressive)
- Return >150% is achievable at 1.3x stop (S=1.93, DD=-4.5%) but composite-inferior.
- **Strategy count:** 111 strategies, ~593 optimization iterations + 916 sweep combos.
---

## Batch 39 - Strategy 1/3: BlockWorstHoursCCI
**Date:** 2026-03-10 UTC
**Concept:** Block entries on 00:00/04:00 UTC 4h bars (worst return window per academic research on crypto intraday seasonality)
**Status:** FAILED (temporal filter removes good trades, -0.30 Sharpe)
**Optimization:** 0 iterations
**Composite Score:** 72.2/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 1.9 | 0.10 | -8.5 | 87 | 64.4 | 0.61 |
| ETH-4h | 1.6 | 0.06 | -9.6 | 88 | 65.9 | 0.51 |
| SOL-4h | 91.6 | 1.67 | -3.9 | 134 | 78.4 | 0.68 |

**Notes:** Blocking 2 of 6 possible 4h bar times removed 25 trades from SOL. These trades were NOT lower quality -- CCI recovery is time-agnostic. Academic hour-of-day effects apply to raw returns, not oscillator-filtered signals.
---

## Batch 39 - Strategy 2/3: WeekendFilterCCI
**Date:** 2026-03-10 UTC
**Concept:** Block entries on Saturday/Sunday based on academic weekend effect research
**Status:** FAILED (weekend entries are not lower quality for CCI, -0.35 Sharpe)
**Optimization:** 0 iterations
**Composite Score:** 70.5/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 4.6 | 0.24 | -5.8 | 97 | 68.0 | 1.24 |
| ETH-4h | 4.7 | 0.19 | -8.0 | 80 | 65.0 | 1.57 |
| SOL-4h | 82.6 | 1.62 | -4.3 | 133 | 77.4 | 0.62 |

**Notes:** Weekend entries (26 removed) are at least as good as weekday entries. CCI oversold recovery doesn't depend on market structure (open/close). 24/7 crypto means weekend has no structural disadvantage for oscillator signals.
---

## Batch 39 - Strategy 3/3: FullTemporalFilter
**Date:** 2026-03-10 UTC
**Concept:** Combined hour (00:00/04:00) + weekend (Sat/Sun) filter
**Status:** FAILED (catastrophic trade removal, -0.74 Sharpe)
**Optimization:** 0 iterations
**Composite Score:** 57.0/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | 1.7 | 0.10 | -6.9 | 73 | 64.4 | 0.61 |
| ETH-4h | 5.6 | 0.24 | -6.8 | 72 | 65.3 | 2.04 |
| SOL-4h | 47.0 | 1.23 | -3.6 | 104 | 74.0 | 0.45 |

**Notes:** Combined filter removes 55 trades (35% of total). Catastrophic loss of return and Sharpe. Confirms temporal filtering is fundamentally incompatible with oscillator-based entries.
---

**Batch 39 Summary (Academic Temporal Effects):**
- 0/3 qualified. Record S=1.97 stands.
- **TEMPORAL FILTERING IS DEAD for CCI architecture.** Hour-of-day and day-of-week effects documented in academic literature do NOT apply to oscillator-filtered entries. CCI recovery measures price deviation from mean, which is time-agnostic. Filtering by time just removes good trades.
- Key insight: Academic intraday seasonality research applies to raw returns (buy-and-hold, momentum). Highly selective oscillator signals like CCI recovery are already quality-filtered, making temporal filtering redundant and destructive.
- **Strategy count:** 114 strategies, ~595 optimization iterations + 916 sweep combos.
---

## Batch 40 - ML-Enhanced Entry (Path A)
**Date:** 2026-03-11 UTC
**Theme:** XGBoost ML on 27 OHLCV features with walk-forward expanding-window training. Path-dependent labels (1R target, 1.5R stop, 15-bar max hold). OOS accuracy: 55.6% (vs 57.6% base rate).
**ML Pipeline:** 11,043 valid bars, 10 walk-forward windows (2K min train, 1K retrain). Feature importance flat (all 4.3-4.7%, no dominant feature). Top: slow_cci, wr_min5, vol_5, vol_20, cci_20, adx_14 — all features ALREADY used by existing oscillators.

### B40 S1: MLEntrySignal (ML as 5th signal)
**Concept:** XGBoost probability > 0.65 triggers as 5th entry signal at 0.5% risk, after CCI/WR/ROC/BTC_CROSS.
**Status:** FAIL

| Asset | Return% | Sharpe | Max DD% | Trades | WR% |
|-------|---------|--------|---------|--------|-----|
| BTC-4h | 3.7 | 0.19 | -9.0 | 107 | 66.4 |
| ETH-4h | 2.2 | 0.08 | -9.5 | 92 | 66.3 |
| SOL-4h | 105.2 | 1.76 | -4.0 | 210 | 72.9 |

**Notes:** ML added 51 trades (159→210) but DILUTED portfolio. WR dropped 81.1→72.9%. ML's 55.6% accuracy means many bad entries at 0.5% risk. BUG FOUND: NaN in ML_prob column caused backtesting.py to trim early data (fixed with fillna(0)).

### B40 S2: MLVetoGate (ML blocks bad entries)
**Concept:** When existing 4-signal entry fires but ML predicts < 0.45 probability, BLOCK the entry.
**Status:** NEAR NO-OP

| Asset | Return% | Sharpe | Max DD% | Trades | WR% |
|-------|---------|--------|---------|--------|-----|
| SOL-4h | 139.0 | 1.97 | -3.9 | 158 | 81.6 |

**Notes:** Veto removed 1 trade (159→158), which was a loser. Essentially identical to record.

### B40 S3: MLAggressiveVeto (veto at 0.50)
**Concept:** Raise veto threshold to 0.50 (block entries where ML predicts < 50% chance of profit).
**Status:** FRAGILE MARGINAL IMPROVEMENT (S=2.02 but cliff at 0.52)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | SQN | Sortino |
|-------|---------|--------|---------|--------|-----|-----|---------|
| SOL-4h | 142.6 | 2.02 | -3.9 | 156 | 82.1 | 9.02 | 7.19 |

**Veto threshold sweep (SOL):**
| Threshold | Sharpe | Ret% | Trades | Notes |
|-----------|--------|------|--------|-------|
| 0.00 | 1.9656 | 138.2 | 159 | baseline |
| 0.45 | 1.9730 | 139.0 | 158 | -1 loser |
| 0.48 | 2.0043 | 142.5 | 157 | -2 losers |
| 0.50 | **2.0220** | 142.6 | 156 | **-3 losers, PEAK** |
| 0.52 | 1.7826 | 85.4 | 108 | **CLIFF: -48 trades** |
| 0.55 | 1.7039 | 79.4 | 104 | too aggressive |

**Notes:** ML correctly identifies 3 worst trades (ML_prob < 0.50) out of ~30 losers. But 48 trades cluster at ML_prob 0.50-0.52 (model uncertainty). CLIFF at 0.52 makes this NOT production-viable. Any ML model drift would cross the cliff.

---

**Batch 40 Summary (ML-Enhanced Entry - Path A):**
- 0/3 qualified as robust records. S=2.02 is technically highest Sharpe ever but FRAGILE (cliff at 0.52).
- **ML ON OHLCV FEATURES IS DEAD for SOL-4h CCI architecture.** 55.6% OOS accuracy (barely above 57.6% base rate). Feature importance flat across all 27 features — no hidden patterns beyond existing oscillators.
- ML correctly identifies 3 extreme losers at the tail but CANNOT distinguish winners from losers in the main distribution (48 trades in the 0.50-0.52 "uncertain" band).
- **Key insight:** The existing CCI/WR/ROC/BTC_CROSS oscillator set is COMPREHENSIVE. ML confirms there are no unexploited OHLCV patterns on SOL-4h. Any future improvements must come from NEW DATA SOURCES, not better feature extraction from the same OHLCV data.
- **Installed:** scikit-learn, xgboost, scipy in tflow conda env.
- **Strategy count:** 117 strategies, ~595 optimization iterations + 916 sweep combos + 10 ML veto sweep configs.
---

## Batch 41 - Strategy 1/1: NewAssetsCCI (Path C - New Data/Assets)
**Date:** 2026-03-11
**Concept:** Run record 4-signal architecture (CB29_S2 CrossAssetBTCSignal) on 4 new assets: AVAX, LINK, DOT, DOGE. Data downloaded via CCXT/Binance, 11,373 candles each (Jan 2021 - Mar 2026).
**Status:** FAILED (all new assets S<0.61, no asset close to SOL S=1.97)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% |
|-------|---------|--------|---------|--------|-----|
| SOL | +138.2% | 1.97 | -3.9% | 159 | 81.1% |
| DOT | +22.0% | 0.60 | -6.9% | 91 | 71.4% |
| DOGE | +18.2% | 0.60 | -7.9% | 80 | 73.8% |
| BTC | +3.7% | 0.19 | -9.0% | 107 | 66.4% |
| LINK | +4.2% | 0.12 | -13.1% | 112 | 61.6% |
| ETH | +2.2% | 0.08 | -9.5% | 92 | 66.3% |
| AVAX | -11.2% | -0.40 | -13.7% | 94 | 57.5% |

**Notes:** SOL dominates by 3x. Best new asset DOT/DOGE at S=0.60 — impossible to optimize from 0.60 to 2.0+. The 32-batch parameter tuning is deeply SOL-specific (CCI oversold depths, recovery velocities, ADX thresholds all calibrated to SOL's unique volatility profile). Skipped S2/S3 — no optimization path from 0.60 to record territory.

**Batch 41 Summary (New Data/Assets - Path C):**
- 0/1 qualified. New assets AVAX/LINK/DOT/DOGE all deeply below SOL.
- **New asset expansion is DEAD for this architecture.** SOL has unique CCI recovery dynamics (deep -120 oversold dips + fast V-shaped bounces) that AVAX/LINK/DOT/DOGE don't exhibit with same regularity.
- DOT and DOGE best at S=0.60 — WR 71-74% shows the oscillator signals work partially but per-trade edge is much smaller (avg +3-5% vs SOL's +5.5%).
- AVAX negative: too many whipsaws, stops triggered frequently (WR 57.5%).
- **Strategy count:** 118 strategies.
---

## Batch 42 - Regime Detection (Path B)
**Date:** 2026-03-11
**Concept:** Replace/enhance static ADX<28 regime filter with smarter classifiers. Relax ADX to 35, use statistical tests to filter the 28-35 zone.

### Strategy 1: AutocorrRegime (Relaxed ADX + Autocorrelation)
**Concept:** ADX<35 ceiling, ADX 28-35 requires negative autocorrelation of returns (mean-reversion confirmation).
**Status:** FAILED (SOL S=1.96, +151.3%, DD=-4.1%, 183 trades, WR=79.8%)
**Notes:** 24 new trades from ADX 28-35, return up +13.1pp but Sharpe down 0.01, WR down 1.3pp. Autocorrelation gate not selective enough.

### Strategy 2: VRatioRegime (Relaxed ADX + Variance Ratio)
**Concept:** ADX<35 ceiling, ADX 28-35 requires variance ratio < 1.0 (mean-reversion).
**Status:** FAILED (SOL S=1.90, +142.5%, DD=-4.3%, 190 trades, WR=77.4%)
**Notes:** Worst of three. VR gate too permissive, adds 31 trades of lower quality. DD worse than record.

### Strategy 3: TriRegime (Three-Regime Risk Scaling)
**Concept:** CALM (ADX<20, 1.0x risk), MODERATE (20-28, 0.5x risk), MODERATE-HIGH (28-35, 0.3x risk).
**Status:** FAILED (SOL S=1.98, +90.4%, DD=-2.70%, 197 trades, WR=77.2%)
**Notes:** Marginal Sharpe +0.01 but return collapsed to 90.4% — risk reduction shrinks positions too much. Best DD ever (-2.70%) but useless without return.

**Batch 42 Summary (Regime Detection - Path B):**
- 0/3 qualified. ADX 28-35 zone has trades but lower quality (WR 77-80% vs 81.1%).
- **ADX<28 is OPTIMAL and UNFIXABLE.** Three different statistical regime tests (autocorrelation, variance ratio, risk scaling) all fail to separate good from bad trades in the 28-35 zone. The quality drop is structural, not filterable.
- S3 TriRegime shows risk reduction can improve DD (-2.7% best ever) but always at the cost of return. This is the classic Sharpe-preserving risk reduction — not a real improvement.
- **Strategy count:** 121 strategies, ~595 optimization iterations.
---

## Batch 43 - Alternative Data: Funding/OI/LS Ratio (Sideways)
**Date:** 2026-03-13
**Concept:** Use funding rate, open interest, and long/short ratio from Bybit V5 API as PRIMARY entry signals for sideways LONGs. Hypothesis: market microstructure data is orthogonal to OHLCV.

**Data Collected:** Funding (5,478-5,656 rows, 8h), OI (10,234-11,311 rows, 4h), L/S ratio (10,199 rows, 4h). BTC/ETH from Jan 2021, SOL from Jun 2021.

### Iter 1 (absolute thresholds): S1 FundingMeanReversion 0 trades. S2 OIRangeAccum BTC S=0.92 (17 trades). S3 CrowdedShortFade S=0.00-0.18.
### Iter 2 (relaxed gates): S1 S=-0.21. S2 S=0.12-0.27 (WR 43%). S3 S=-0.10.
### Iter 3 (z-score): S1 FundingZ S=-0.03 to -0.56 (WR 26-35% ANTI-SIGNAL). S2 OISurge BTC S=0.44. S3 Combined S=-0.65 to 0.15.

**Batch 43 Summary:**
- 0/9 qualified across 3 iterations.
- **Funding/OI/LS are NOT contrarian on 4h crypto.** Negative funding predicts CONTINUATION (WR 26-35% = anti-signal). Shorts are usually RIGHT.
- OI surge at support only mild positive (BTC S=0.44, PF=1.53, 22 trades).
- SOL L/S ratio heavily long-biased (mean 2.95). "Crowded shorts" almost never occur.
- These signals may work on 15m-1h (liquidation cascade timeframe) but NOT on 4h.
- **Strategy count:** 127 strategies.
---

## Batch 44 - Macro Scaler Layer (Cat C from rbi_batch_ideas.md)
**Date:** 2026-04-18 UTC
**Theme:** Layer portfolio-level macro findings (volume, MC vs SMA200, FNG) as risk scalers/gates on CB29_S2 record. Do NOT change entries. Walk-forward validation required.
**Motivation:** OHLCV-only ceiling hit (B40-42). Macro correlation analysis (2026-04-18, 1,028 trades) identified strong strategy-agnostic signals: BTC volume >1.5x avg predicts $538K (WR 62.4%), <0.5x loses money (WR 39.1%); MC -5% to +10% from SMA200 is 3-10x better than overextended; FNG 40-70 is sweet spot, >90 euphoric top loses.

## Batch 44 - Strategy 1/3: MacroBTCVolumeGate
**Date:** 2026-04-18 UTC
**Concept:** CB29_S2 architecture + skip entries when BTC daily volume < 0.30x of 50-day avg daily volume (surgical floor on truly dead-volume regimes).
**Status:** QUALIFIED -- **RECORD #18** (S=1.99, +139.1%, composite 81.5; beats CB29_S2 81.1)
**Optimization:** 4 iterations over gate threshold (0.75 -> 0.50 -> 0.30 -> 0.35 -> 0.25). 0.30-0.35x is the plateau.
**Composite Score:** 81.5/100 (SOL-4h)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% | Expectancy% |
|-------|---------|--------|---------|--------|-----|-------------|
| BTC-4h | +4.2 | 0.22 | -6.4 | 99 | 66.7 | ~0.8 |
| ETH-4h | +2.5 | 0.10 | -9.5 | 83 | 65.1 | ~0.4 |
| SOL-4h | **+139.1** | **1.99** | -3.9 | 153 | 82.3 | ~5.2 |

**Walk-forward (80/20, 300-bar warmup):**
- Train: S=1.98, +109.1%, 123 trades, WR=80.5%
- Test: S=1.79, +12.8%, 36 trades, WR=80.6%
- **WF ratio: 90.4% (ROBUST)** -- matches Record #17's 90.5%

**Optimization trace:**
| Iter | VOL_GATE_FRAC | Block % | SOL S | SOL Ret | SOL Trades |
|------|---------------|---------|-------|---------|------------|
| 0 | 0.75 | 35.3% | 1.64 | +84.8% | 116 |
| 1 | 0.50 | 15.2% | 1.92 | +129.3% | 145 |
| 2 | 0.30 | 4.7% | **1.99** | **+139.1%** | **153** |
| 3 | 0.35 | 7.0% | 1.99 | +139.1% | 153 |
| 4 | 0.25 | 2.9% | 1.94 | +134.4% | 155 |

**Notes:** First macro-layer strategy to break the S=1.97 ceiling. Surgical gate removes 6 lowest-volume entries that were net-slightly-negative. Lifts WR 81.1%->82.3% and Sharpe 1.97->1.99 with same DD. Saved to `G:\Algo Trading RBI\all_time_bests\CB44_S1_MacroBTCVolumeGate_SOL_S1.99\`.
---

## Batch 44 - Strategy 2/3: MacroMCRecoveryScaler
**Date:** 2026-04-18 UTC
**Concept:** CB29_S2 + risk scaler based on total-MC (BTC+ETH+SOL proxy) distance from MC_SMA200. 2x in recovery zone [-5%, +10%], 0.5x in overextended zones.
**Status:** FAILED (MC scaler is a no-op on CB29_S2 due to position-size clamp + productive trades in overextension)
**Optimization:** 4 configs (zones [-5/+10, +25/+50] -> [35/55] -> [50/80] damp-only + 3x boost)
**Composite Score:** ~80.8/100 (best at damp-only [50-80])

| Asset | Return% | Sharpe | Max DD% | Trades | WR% |
|-------|---------|--------|---------|--------|-----|
| SOL-4h | +134.6 | 1.95 | -3.9 | 159 | 81.1 |

**Notes:** MC scaler fails because:
1. **Boost is clamped.** CB29_S2's CCI_RISK=2% already produces raw_size=0.5 (position clamp). 2x or 3x boost is no-op on CCI signals. Only WR/ROC/BTC_CROSS (smaller risks) have headroom, but their trade count is too low to move the needle.
2. **Damp kills productive trades.** The "overextended" zone captures legitimate SOL bull-run entries. Damping 0.5x in [+25%, +50%] cuts return by 10-23% with no Sharpe improvement.
3. CB29_S2's existing filters (ADX<28, slow CCI floor, CCI velocity) already implicitly filter for macro quality. Explicit MC overlay is redundant.
**DEAD for CB29_S2 architecture.** Would need different base architecture (wider position clamp or smaller-risk signals) to benefit.
---

## Batch 44 - Strategy 3/3: MacroFNGScaler
**Date:** 2026-04-18 UTC
**Concept:** CB29_S2 + Fear & Greed regime scaler. Skip at FNG>=95 (euphoric top); boost 1.2x in sweet zone [40, 70]; fear damp [15, 25] disabled.
**Status:** VIABLE VARIANT (higher return, slightly lower Sharpe than record). Not a new record.
**Optimization:** 7 configs over FNG_SKIP (86->90->95), FEAR_DAMP (0.5->1.0->1.5), SWEET_BOOST (1.5->1.3->1.2->1.1).
**Composite Score:** ~80.8/100 (SOL-4h at 1.2x sweet boost)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% |
|-------|---------|--------|---------|--------|-----|
| SOL-4h | **+145.8** | 1.95 | -3.9 | 159 | 81.1 |

**Optimization trace (SWEET_BOOST sweep):**
| Iter | SWEET_BOOST | SOL S | SOL Ret |
|------|-------------|-------|---------|
| 0 (record) | 1.00 | 1.97 | +138.2% |
| 1 | 1.10 | 1.96 | +142.0% |
| 2 | 1.20 | 1.95 | +145.8% |
| 3 | 1.30 | 1.93 | +149.1% |
| 4 | 1.50 | 1.92 | +151.6% |

**Notes:**
- FNG_SKIP>=95 is effectively never triggered in backtest window (SOL CCI signals rarely fire at FNG 95+ because ADX<28 already excludes that regime).
- FEAR_DAMP at 0.5 cost a tiny amount of return (fear-zone SOL CCI entries are still productive).
- **SWEET_BOOST is the useful finding:** half of SOL CCI entries occur at FNG 40-70 (the proven-best portfolio zone). Boosting those by 1.2x lifts return +7.6% at -0.02 Sharpe cost. Pure return-Sharpe tradeoff along the B19/B20 curve.
- Not a record (composite equivalent to CB29_S2) but a **return-seeking variant** for users willing to trade 0.02 Sharpe for +7.6% return. Could be combined with S1 gate for further improvement (untested in this batch).
---

## Batch 44 Summary (Macro Scaler Layer - Cat C)
- **1/3 qualified. NEW RECORD: CB44_S1_MacroBTCVolumeGate SOL S=1.99, +139.1%, composite 81.5 (WF 90.4% ROBUST).**
- First macro-layer strategy to break S=1.97 ceiling after 5 dead paths (B40-43). Validates Cat C of `rbi_batch_ideas.md`.
- **Key insight:** Macro findings from portfolio-level analysis (all 10 strategies, 1,028 trades) don't all transfer to individual strategies with mature filters. The Volume gate (Cat C #1) transfers cleanly because BTC volume is orthogonal to SOL CCI timing. The MC scaler (Cat C #3) is redundant with ADX<28 filter. The FNG scaler (Cat C #5) is a pure return-vs-Sharpe dial, not a hidden-alpha filter.
- S2 MC Scaler is **DEAD** on CB29_S2 architecture due to position-size clamp + ADX filter redundancy.
- S3 FNG Scaler is a **useful dial** for trading off Sharpe for return along the known B19/B20 curve, not a composite improvement.
- **Strategy count:** 130 strategies.
- **Next batch ideas:** B45 could combine S1 gate + S3 boost (untested in B44; could give +139.1% * 1.1-1.2x return at similar Sharpe). Or bull B35 (profit retention overhaul, Cat A).
---

## Batch 45 - Macro Layer Synthesis (Cat C compound)
**Date:** 2026-04-18 UTC
**Theme:** Stack B44's validated macro layers. Goal: break S=1.99 ceiling set by CB44_S1.
**Baseline:** CB44_S1_MacroBTCVolumeGate SOL S=1.99, +139.1%, WF 90.4%.

## Batch 45 - Strategy 1/3: MacroVolFNGCombo
**Date:** 2026-04-18 UTC
**Concept:** CB44_S1 volume gate (0.30x) + CB44_S3 FNG sweet-zone boost (1.15x in FNG 40-70).
**Status:** VARIANT -- return-seeking sibling of CB44_S1. Same composite within noise, but higher return AND higher WF robustness.
**Optimization:** 5 configs (SWEET_BOOST 1.2 -> 1.1 -> 1.15 -> 1.05 -> 1.0). 1.15x is the balanced pick.
**Composite Score:** ~81.3/100 (vs CB44_S1 81.5 -- within noise)

| Asset | Return% | Sharpe | Max DD% | Trades | WR% |
|-------|---------|--------|---------|--------|-----|
| BTC-4h | +4.2 | 0.22 | -6.5 | 99 | 66.7 |
| ETH-4h | +2.5 | 0.10 | -9.5 | 83 | 65.1 |
| SOL-4h | **+145.3** | 1.98 | -3.9 | 153 | 82.3 |

**Walk-forward (80/20, 300-bar warmup):**
- Train: S=1.98, +115.2%, 120 trades, WR=81.7%
- Test: S=1.83, +13.3%, 36 trades, WR=80.6%
- **WF ratio: 92.2% (ROBUST) -- MORE robust than CB44_S1's 90.4%**

**Optimization trace (SWEET_BOOST sweep with vol gate on):**
| Iter | SWEET_BOOST | SOL S | SOL Ret |
|------|-------------|-------|---------|
| 0 | 1.20 | 1.97 | +147.3% |
| 1 | 1.10 | 1.98 | +143.1% |
| 2 | **1.15** | **1.98** | **+145.3%** |
| 3 | 1.05 | 1.98 | +141.1% |
| 4 | 1.00 (=CB44_S1) | 1.99 | +139.1% |

**Notes:** Combo adds +6.2% return vs CB44_S1 record at -0.01 Sharpe cost (noise). **WF ratio IMPROVED to 92.2% vs 90.4%** -- the FNG boost trades happen to be MORE consistent OOS than the vol-gate-only baseline. Not a strict composite record (caps at 100% return) but operationally equivalent-to-better. **Deploy-ready as a return-seeking sibling of CB44_S1.**
---

## Batch 45 - Strategy 2/3: MacroVolFNGSkip
**Date:** 2026-04-18 UTC
**Concept:** S1 combo + aggressive FNG skip at 85 (vs S1's effectively-off 95).
**Status:** FAILED -- skip filter removes productive trades, Sharpe drops -0.06.
**Optimization:** 2 configs (FNG_SKIP 85 -> 90, identical result on SOL)
**Composite Score:** ~78.5/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% |
|-------|---------|--------|---------|--------|-----|
| SOL-4h | +137.8 | 1.92 | -3.9 | 149 | 81.9 |

**Notes:** FNG skip at 85-90 removes 3 SOL entries from the post-B44 trade set. Those 3 trades are net-positive (removing them costs -7.5% return and -0.06 Sharpe). **CCI recovery + ADX<28 architecture already filters for euphoric-top exclusion implicitly** (ADX tends to exceed 28 at FNG extremes on SOL). Confirms B44 S3 finding: no FNG_SKIP threshold <=95 helps.
---

## Batch 45 - Strategy 3/3: MacroTripleStack
**Date:** 2026-04-18 UTC
**Concept:** S1 combo + MC overextension damp (0.5x in MC distance [+50%, +80%] from SMA200).
**Status:** FAILED -- MC damp kills 4 productive trades, Sharpe and return drop.
**Optimization:** 0 iterations (concept test)
**Composite Score:** ~80.8/100

| Asset | Return% | Sharpe | Max DD% | Trades | WR% |
|-------|---------|--------|---------|--------|-----|
| SOL-4h | +141.5 | 1.96 | -3.9 | 153 | 82.3 |

**Notes:** MC damp in extreme overextension [50-80%] hits ~5% of SOL entries. Same trade count (damping != skipping) but halved position size on those trades cuts return by 3.8% and Sharpe by 0.02. Consistent with B44 S2 finding: **MC overextension zone contains legitimate SOL bull-run entries. Damping any overextension band costs net performance.** Triple macro stack does NOT compound -- MC damp is structurally incompatible with SOL CCI bull-run captures.
---

## Batch 45 Summary (Macro Layer Synthesis - Cat C compound)
- **0/3 qualified as new composite record. CB44_S1 holds at S=1.99.**
- **BUT S1 combo is a deploy-ready SIBLING VARIANT** (+6.2% return, +1.8pp WF robustness at -0.01 Sharpe). Production-equivalent-or-better.
- Confirmed B44 negative findings extend to compound stacks:
  - FNG SKIP filter dead at any threshold <=95 (productive trades survive euphoric zones).
  - MC overextension damp dead (SOL CCI catches bull-run entries in overextension zones).
- **Positive finding:** FNG sweet-zone BOOST (1.15x in FNG 40-70) is additive to volume gate with zero composite cost and slight WF robustness uplift.
- **Macro layers exhausted for CB29_S2 architecture.** Further Cat C wins would require either:
  1. A NEW macro signal (beyond volume/MC/FNG) -- TBD
  2. Raising the position-size clamp from 0.5 to unlock BOOST efficacy on CCI signals (structural change)
  3. Applying the boost to DIFFERENT portfolio weights (not each signal individually)
- **Strategy count:** 133 strategies.
- **Next batch ideas:** Bull B35 (profit retention, Cat A -- direct live trading pain point). Or Cat G new data sources.
---

## Batch 46 - Liquidation Cascade Proximity (Cat I #3 -- new data, new slot candidate)
**Date:** 2026-04-18 UTC
**Theme:** Use 2.5 months of proprietary Bybit liquidation collector data to test whether entries 4-24h after major LONG-liquidation cascades (shorts capitulating) produce reliable mean-reversion rebounds on BTC/ETH/SOL.
**Data:** 72 daily CSVs per asset (2026-01-11 to ~2026-04-18), ~95K-105K liq events per asset.

## Batch 46 - Summary: SIGNAL INVALIDATED
**Status:** FAILED -- hypothesis inverted. Long liquidations in the current regime predict CONTINUATION, not reversal.

**Scale discovery:** Initial hypothesis used $50M/1h cascade threshold. Actual data scale:
| Asset | Max 1h long-liq | 95th pctile | 99th pctile |
|-------|-----------------|-------------|-------------|
| BTC   | $23.5M          | $1.08M      | $5.4M       |
| ETH   | $35.6M          | $983K       | $4.8M       |
| SOL   | $5.7M           | $263K       | $1.4M       |

**Results (percentile-based thresholds, sweep over delay 4-24h):**
| Asset | p99 threshold | Best Sharpe | Trades | WR% |
|-------|---------------|------------|--------|-----|
| BTC | $5.4M | S=1.93 @ 8h | 9 | 55.6 |
| BTC | $5.4M | S=1.04 @ 12h | 8 | 62.5 |
| ETH | $4.8M | all configs NEGATIVE | - | 22-40 |
| SOL | $1.4M | all configs NEGATIVE | - | 25-40 |

**Notes:**
- BTC shows a FAINT signal at extreme percentile (p99) but only 9 trades = not statistically reliable.
- ETH and SOL show uniformly NEGATIVE expectancy across all configs. Long liquidations on ETH/SOL predict MORE downside, not bounce.
- The rebound thesis is WRONG for the current regime. Possible explanations: (a) modern liq cascades are faster (seconds, not hours) so 4-24h delay misses the bounce, (b) crypto is in a bearish-skew regime where shorts are correct more often than longs, (c) the 2.5-month window coincides with a regime where cascades preceded further decline.
- Not worth extending. Not deployable.
- **File:** `strategies/CB46_LiquidationCascadeProximity_FAIL_INVALIDATED.py`
---

## Batch 47 - Recovery Zone Breakout (Batch A -- NEW STRATEGY SLOT CANDIDATE)
**Date:** 2026-04-18 UTC
**Theme:** Build a STANDALONE strategy whose entry IS macro-regime alignment (not CCI recovery with macro filter). Different bars than the 10 existing strategies.
**Signal:** MC proxy in [-5%, +10%] recovery zone + BTC daily volume >1.2x 50d avg + FNG in [40, 70] sweet zone. All 3 gates must fire simultaneously at entry bar.

## Batch 47 - Summary: QUALIFIED -- deploy-ready new slot candidate
**Status:** S3 MultiMacroComposite validates on all 3 assets with strong WF behavior.

**Individual results (5-yr backtest, 2021-2026):**
| Strategy | Asset | Return | Sharpe | DD   | Trades | WR   |
|----------|-------|--------|--------|------|--------|------|
| S1 MC-only transition | BTC | +7.4% | 0.58 | -2.8% | 14 | 50.0% |
| S1 MC-only | SOL | +10.5% | 0.64 | -3.9% | 12 | 50.0% |
| S2 BTC-SMA200-only | BTC | +1.8% | 0.19 | -2.9% | 13 | 38.5% |
| **S3 MultiMacroComposite** | **BTC** | **+24.0%** | **1.15** | **-3.6%** | **24** | **62.5%** |
| **S3** | **ETH** | **+19.8%** | **1.09** | **-2.3%** | **18** | **66.7%** |
| **S3** | **SOL** | **+26.7%** | **0.97** | **-4.6%** | **23** | **52.2%** |

**Walk-forward (80/20 split):**
| Asset | Train Sharpe | Test Sharpe | WF Ratio |
|-------|--------------|-------------|---------|
| **BTC** | 1.15 | **1.18** | **102.6%** (OOS BETTER than train) |
| **ETH** | 1.16 | **1.47** | **126.1%** (OOS much better) |
| **SOL** | 0.91 | 0.80 | 87.7% (ROBUST) |

**Notes:**
- S3 produces 18-24 trades/5yr per asset — low count but ORTHOGONAL to existing 10 strategies.
- All 3 assets positive Sharpe, all 3 WF ratios ≥85%. Structural, not curve-fit.
- BTC/ETH WR 62-67% — strong quality on restrictive multi-factor trigger.
- **Portfolio diversification:** macro-alignment trigger is uncorrelated with CCI recovery, Donchian breakout, Ehlers IT, funding flip.
- **Expected portfolio contribution:** modest (low trade count) but uncorrelated return. Fills the missing "macro regime alignment" slot.
- **S1 (MC transition alone) and S2 (BTC SMA200 alone) are WEAKER.** The multi-factor AND is the edge -- any single factor is noise.
- **File:** `strategies/CB47_RecoveryZoneBreakout_QUAL_NEWSLOT.py`
---

## Batch 48 - Cross-TF Momentum Divergence (Batch C -- new signal)
**Date:** 2026-04-18 UTC
**Theme:** Daily BTC trend filter (Close > daily SMA50) + 4h CCI oversold recovery. Hypothesis: higher-TF trend + LTF dip = quality mean reversion.

## Batch 48 - Summary: MARGINAL -- SOL looks strong but is subset of CB29_S2 trades
**Status:** S1 on SOL produces S=1.60, +86.5%, 97 trades. But same oscillator signal as existing record CB29_S2 with just a daily trend filter added -- not truly independent.

**Results:**
| Variant | Asset | Return | Sharpe | DD | Trades | WR |
|---------|-------|--------|--------|-----|--------|-----|
| S1 Daily BTC trend + 4h CCI | SOL | +86.5% | 1.60 | -7.6% | 97 | 60.8% |
| S1 | ETH | -3.6% | -0.12 | -13.7% | 90 | 52.2% |
| S1 | BTC | +5.1% | 0.17 | -14.3% | 106 | 49.1% |
| S2 Same but 4h BTC entry | BTC | +5.1% | 0.17 | -14.3% | 106 | 49.1% |
| S3 Full regime consensus | SOL | +52.6% | 1.31 | -6.2% | 77 | 61.0% |
| S3 | ETH | +2.9% | 0.10 | -13.7% | 86 | 54.7% |
| S3 | BTC | -3.4% | -0.14 | -14.1% | 91 | 47.3% |

**Notes:**
- SOL S1 is the only strong result. SOL appears to be the only asset where daily-BTC-trend + 4h-CCI combo produces positive expectancy.
- **BUT: entry signal IS the same CCI oversold recovery used in CB29_S2 (the existing record).** Adding a daily BTC trend filter just reduces the trade count (159 -> 97); it's a SUBSET of existing trades, not a new uncorrelated signal.
- BTC/ETH fail because their 4h CCI recovery signal is weak regardless of daily filter.
- **Low portfolio-additive value.** If deployed alongside CB29_S2 it would trade on exact same signals, just fewer of them.
- Decision: not a new slot candidate. Archived.
- **File:** `strategies/CB48_CrossTFMomentumDivergence_MARGINAL.py`
---

## Batches 46-48 Meta-Summary (new-strategy-slot discovery)
- **1 of 3 batches produced a deploy-ready new-slot candidate: Batch A (CB47_S3 MultiMacroComposite).**
- Batch B DEAD: liquidation cascades predict continuation, not reversal, in current regime.
- Batch C MARGINAL: cross-TF divergence is just a filter on the existing CCI signal.
- **CB47_S3 slot candidate properties:**
  - Trade trigger: MC recovery AND BTC vol surge AND FNG sweet zone (rare, all-3 required)
  - Trade count: 18-24 per asset over 5yr (low but acceptable)
  - Expected Sharpe: 0.97-1.15 per asset (modest; portfolio-additive on top of existing edge)
  - WF validation: 87-126% across BTC/ETH/SOL (structurally sound)
  - Correlation with existing 10: expected LOW (macro-alignment trigger uncorrelated with oscillator/breakout/funding signals)
- **Strategy count:** 133 sideways strategies (3 more added: CB46/47/48).

## Batch 50 - CB49_v14 Academic Optimization (Zakamulin/Giner duration-dependent + academic pyramid)
**Date:** 2026-04-19 UTC
**Theme:** Apply 2024 academic findings to CB49_v14 RegimeRiderPyramid. Queued research angles from `cb49_academic_optimization.md`.

## Batch 50 - Summary: NEUTRAL RESULT — all angles no-op or marginal
**Status:** 0 meaningful improvements. v14 stands as the winning CB49 configuration.

**Tested variants:**
| Variant | BTC Δret | BTC ΔS | ETH Δret | ETH ΔS | SOL Δret | SOL ΔS |
|---------|----------|--------|----------|--------|----------|--------|
| S1 duration-exit (thresh 3%→0.5% over 60 days) | 0.0 | 0.00 | 0.0 | 0.00 | 0.0 | 0.00 |
| S2 pyramid-2R (academic spacing vs v14 1R) | -0.4 | +0.01 | -2.1 | +0.01 | -8.1 | 0.00 |
| S3 S1+S2 combined | -0.4 | +0.01 | -2.1 | +0.01 | -8.1 | 0.00 |
| S4 aggressive S1 (thresh 3%→-3% over 30 days) | 0.0 | 0.00 | 0.0 | 0.00 | 0.0 | 0.00 |

**Key findings:**
- **S1/S4 duration-dependent regime exit is a COMPLETE NO-OP in v14's architecture.** The trailing stop (3.5x ATR) closes trades long before the regime-age horizon (30-60 days) ever binds. Zakamulin/Giner 2024 theory is structurally correct but doesn't apply here because v14 is not actually "regime-riding" — the trail is doing the work.
- **S2 2R pyramid spacing is a slight Sharpe↔return tradeoff, not a Pareto improvement.** Fewer trades (−3 to −6), marginally higher Sharpe (+0.01), but lower return (−0.4 to −8.1pp). Not deployable.

**Structural conclusion:** v14 is close to optimal within its current architecture. The academic optimizations applied only to THE RIGHT ARCHITECTURE for them:
- Duration-dependent exits need trades that actually RIDE regimes (hold 30-60+ days). v14 trades average 10-20 bars due to trail.
- 2R pyramid spacing helps when pyramids hit often. In v14, MAX_UNITS=3 means only ~2 pyramid slots used per trade on average, so the spacing rule has little to filter.

**Interpretation:** The academic theory would help a DIFFERENT architecture — one with much looser trails or no trail at all, where regime-exit is the PRIMARY exit mechanism. Designing such a variant (regime-only exit) would be a separate research question.

**No files saved to G:\ drive.** Tagged file: `CB50_AcademicOptimized_NEUTRAL_ALL_NO_OP.py`.
---

## Batches 46-50 Meta-summary (post-v13 new-strategy discovery arc)
- **B46 Liquidation Cascade:** INVALIDATED. Current regime has long-liq continuation, not reversal.
- **B47 Recovery Zone Breakout:** WINNER. CB47_S3 MultiMacroComposite qualified as new slot #11 candidate (BTC/ETH/SOL all positive Sharpe, WF 87-126%).
- **B48 Cross-TF Momentum Divergence:** MARGINAL. Subset of existing CCI signal; not additive.
- **B49 CB47_S3 Amplified:** DELIVERED 2.4-4.6x baseline returns via regime-rider + pyramid. Parked post-CFT.
- **B50 Academic Optimization of v14:** NEUTRAL. No-op — theory requires different architecture to bite.

**Current state:** CB47_S3 / CB49_v14 saved for post-CFT deployment. Live v12 unchanged. Next R&D should explore angles 3 (volatility targeting) and 4 (extreme-fear entry path) from cb49_academic_optimization.md — both have different structural paths.

## Batch 51 - Three-Angle Discovery Batch (new data / untouched timeframes)
**Date:** 2026-04-19 UTC
**Theme:** Test 3 untouched angles: ETF flows (S1), weekly trend (S2), 1h mean reversion (S3).
**Result:** S1 blocked by data sourcing. S2 and S3 BOTH NEGATIVE. 0/3 deploy-ready.

## Batch 51 - Strategy 1/3: ETF Flow Entry (S1) — DEFERRED
**Status:** Could not fetch Farside Investors data (403 blocked). CoinGlass / The Block / Glassnode all require API or scraping work that needs separate infrastructure.
**Action:** Deferred. Needs dedicated data-sourcing batch before strategy can be tested.

## Batch 51 - Strategy 2/3: WeeklyDonchian — FAIL
**Concept:** Resample 4h to weekly, enter on 10-week new high + ADX>25, exit on trail or SMA(20) break.
**Status:** FAILED — all 3 assets Sharpe <0.8, under-performs B&H by wide margin.

| Asset | Return | Sharpe | DD | Trades | WR | B&H |
|-------|--------|--------|----|---|------|-----|
| BTC | +15.0% | 0.75 | -3.1% | 8 | 75.0% | +56.5% |
| ETH | +11.7% | 0.53 | -4.4% | 8 | 37.5% | -39.9% |
| SOL | +14.0% | 0.45 | -7.0% | 13 | 23.1% | +82.6% |

**Notes:** BTC shows the cleanest result (75% WR, tight DD) but 8 trades over 5yr is statistical noise. SOL WR=23% is suspicious — the 10-week Donchian + ADX+SMA combo is over-filtered on high-vol SOL. Weekly trend strategies likely need dedicated parameter tuning per asset, not a blanket port. Not a deploy candidate.
---

## Batch 51 - Strategy 3/3: 1hCCIMeanReversion — DEAD
**Concept:** Port CB29_S2's 4h CCI oversold recovery architecture verbatim to 1h timeframe. Hypothesis: more trades from finer TF if edge survives.
**Status:** DEAD — all 3 assets negative or near-zero Sharpe, large DDs.

| Asset | Return | Sharpe | DD | Trades | WR |
|-------|--------|--------|----|-----|-----|
| BTC | -13.9% | -0.71 | -19.9% | 252 | 41.3% |
| ETH | +5.7% | 0.22 | -14.1% | 233 | 50.2% |
| SOL | -11.9% | -0.34 | -16.6% | 246 | 47.6% |

**Notes:** Trade count multiplied 3-4x as expected (159 4h -> 252 1h on BTC) but quality collapsed. 1h bar noise destroys the CCI oversold→recovery velocity signal that works on 4h. Win rates dropped from ~65-80% (4h) to 41-50% (1h). DDs tripled. **Confirms: CCI mean reversion signal is timeframe-specific; the 4h lookback/velocity parameters encode a specific cycle that doesn't exist at 1h.** Would need completely different parameter set (shorter CCI period, different velocity window, tighter stops) — amounts to designing a new strategy, not porting one.
---

## Batch 51 Summary
- 0/3 deploy-ready, 1 deferred for data.
- **Key negative findings:**
  - Weekly Donchian on BTC/ETH/SOL needs per-asset tuning; blanket parameters fail on SOL (low WR).
  - 1h CCI mean reversion doesn't exist as a direct port of 4h architecture. The signal timing at 1h is fundamentally different.
- **ETF flow angle remains OPEN** pending data sourcing. Recommended next: build a data collector (Farside daily scrape or CoinGlass API) as a standalone task, THEN backtest on ~16 months of ETF data as a prototype.
- No files saved to G:\ drive for this batch.

## Batch 52 - Fear at Relative 2-Month Low (Cat I variant, new slot candidate)
**Date:** 2026-04-19 UTC
**Concept:** Enter LONG when FNG hits new 60-day rolling low — regime-adaptive sentiment capitulation entry. Five variants tested: relative-low only, +extreme absolute cap, +recovery-hold exit, +no trend filter, +bottom confirmation.
**Status:** DEAD — "capitulation = bounce" hypothesis invalidated.

| Variant | Best Asset | Sharpe | Trades | WR | Verdict |
|---------|-----------|--------|--------|-----|---------|
| S1 relative-low only | ETH | 0.55 | 9 | 56% | marginal, too few trades |
| S2 +extreme (<=35) | ETH | 0.75 | 3 | 67% | tiny sample |
| S3 +recovery-hold | ETH | 0.57 | 3 | 67% | tiny sample |
| S4 drop SMA200 filter | BTC/ETH/SOL | 0.10-0.13 | 51-52 | 38-40% | FAIL — WR below coin-flip |
| S5 bottom-confirmed | all | negative | 55-56 | 27-35% | worst config |

**Key findings:**
- SMA200 trend filter excludes the deepest fear regimes (bear periods where fear lows are most frequent) — caught in a trade-off: include them and quality collapses (S4/S5), exclude and trade count collapses (S1-S3).
- Fear-low proximity alone has NO predictive edge. Removing the trend filter adds trades but WR drops to 38-40% (below random). Local fear lows often precede MORE downside, not a bounce.
- Bottom-confirmation (require FNG rising off its low before entry) made it WORSE — 26-34% WR on S5.
- This parallels the B46 liquidation cascade finding: intuitive "capitulation = bounce" signals look good on paper but don't survive backtest in the current regime.
- **Archived as DEAD. File: `strategies/CB52_FearAtRelativeLow_DEAD.py`.**

**Note:** The Gómez-Martínez 2023 academic paper finding ("buy in extreme fear, hold long") is not directly invalidated — that paper used absolute FNG thresholds on equity indices, not crypto 4h. A direct port to crypto doesn't work.
---

## Batch 53 - Hour-of-Day Entry Filter (live 00:00 UTC pattern investigation)
**Date:** 2026-04-20 UTC
**Live observation:** 0W/3L at 00:00 UTC across 3 different CFT strategies (Trade #1 FundingMomentumLong, #9 FundingMomentumLong, #14 BCDExitTune; biggest loss on account at -$3,388).
**Hypothesis:** 00:00 UTC = midnight + funding settlement + lowest liquidity = systematically bad entries.
**Test method:** Analyze 1,008-trade v12 backtest by entry hour UTC. Simulate skip/half-risk filters.

## Batch 53 - Summary: HYPOTHESIS INVALIDATED at portfolio level
**Status:** Portfolio-wide 00:00 UTC is actually the 2nd-BEST hour, not the worst. Live 3-loss sample was small-sample noise.

**Aggregate per-entry-hour breakdown across 10 strategies (1,008 trades, 5 years):**
| Hour | N | WR% | Total PnL | Avg PnL | Expectancy% |
|------|---|-----|-----------|---------|-------------|
| 00   | 160 | **58.1** | **$391K** | $2,445 | 0.245 |
| 04   | 145 | 53.8 | $121K (WORST) | $834 | 0.083 |
| 08   | 118 | 52.5 | $161K | $1,367 | 0.137 |
| 12   | 96 | 55.2 | $257K | $2,679 | 0.268 |
| 16   | 257 | 56.8 | $481K (BEST) | $1,872 | 0.187 |
| 20   | 232 | 55.2 | $327K | $1,412 | 0.141 |

**Key findings:**
- 00:00 UTC has the 2nd-highest total PnL of any 4h bar. 58% WR is ABOVE the 55.6% portfolio average.
- **04:00 UTC is actually worse** — WR 53.8%, lowest total PnL ($121K). If ANY hour filter is warranted, it's 04:00 not 00:00.
- Skipping 00:00 UTC would COST $391K (-22.5% portfolio PnL). This would be a v13-pattern rejection on any portfolio backtest.

**Filter scenarios (aggregate):**
| Scenario | Trades | Total PnL | vs Baseline |
|----------|--------|-----------|-------------|
| baseline (v12) | 1,008 | $1,739K | — |
| skip 00:00 UTC only | 848 | $1,348K | **-$391K (-22.5%)** |
| skip 00:00 + 04:00 UTC | 703 | $1,227K | -$512K (-29.4%) |
| skip 20/00/04 (full low-liq window) | 471 | $900K | -$839K (-48.3%) |
| half-risk 00:00 UTC | 1,008 | $1,544K | -$196K (-11.2%) |
| half-risk 00:00 + 04:00 | 1,008 | $1,483K | -$256K (-14.7%) |

All portfolio-wide filters HURT performance.

**Per-strategy detail at 00:00 UTC (where the live 3-loss pattern came from):**
| Strategy | Trades @ 00:00 | WR | Total PnL |
|----------|----------------|----|-----------|
| DailyCCI | 12 | **100%** | **+$343K** (star performer) |
| EMABounce | 3 | 100% | +$50K |
| ExitMicroTune | 30 | 70% | +$28K |
| VolumeWeightedTSMOM | 11 | 64% | +$15K |
| DonchianModern | 16 | 38% | +$6K |
| PanicSweepOpt | 11 | 55% | +$6K |
| BCDExitTune | 28 | 61% | -$28K |
| EhlersInstantTrend | 22 | **27%** | -$17K |
| CrossAssetBTCSignal | 15 | 47% | -$7K |
| FundingMomentumLong | 12 | 67% | -$5K |

**The live 3-loss pattern was from FundingMomentumLong (2x) and BCDExitTune** — which ARE 3 of the 4 strategies with negative 00:00 UTC PnL in backtest. So the live sample aligns with a real per-strategy pattern on THOSE specific strategies, but that is DROWNED OUT at portfolio level by DailyCCI's $343K contribution at 00:00 UTC.

**Targeted filter (skip 00:00 UTC only for the 4 net-negative strategies):**
- Saves $57K across 77 filtered trades
- Portfolio PnL: $1,739K → $1,797K (+3.3%)
- CAVEAT: This is v13-style cherry-picking of past losing combinations. Per-strategy 00:00 UTC filter needs walk-forward validation before deployment to avoid overfit.

**Day-of-week × 00:00 UTC interaction:**
| DOW | N @ 00:00 | WR | Avg PnL |
|-----|-----------|----|---------|
| Mon | 22 | 54.5% | **-$3,474** (worst DOW at 00:00) |
| Tue | 28 | 67.9% | +$5,508 |
| Wed | 22 | 45.5% | +$4,314 |
| Thu | 32 | 56.2% | +$996 |
| Fri | 22 | 54.5% | +$3,638 |
| Sat | 22 | 59.1% | +$790 |
| **Sun** | 12 | **75.0%** | **+$7,435** (BEST) |

Interestingly, Sunday 00:00 UTC is the BEST single slot in the backtest — though the live BCDExitTune loss was a Sunday 00:00 UTC entry. Another small-sample-vs-backtest divergence.

**Conclusion:**
- Live 0W/3L at 00:00 UTC = small-sample noise. Backtest shows 00:00 UTC is a PRODUCTIVE hour at portfolio level.
- Only 04:00 UTC shows weak portfolio-level performance ($121K / 54% WR), and even filtering 04:00 out costs -$121K.
- Per-strategy pattern at 00:00 UTC is real for EhlersInstantTrend (WR 27% on 22 trades), less so for others. But the targeted-skip filter is classic v13-style cherry-picking and should NOT be deployed without walk-forward validation.
- **No deployable filter from this batch. The live pattern doesn't generalize.**

**File:** `strategies/CB53_HourOfDayFilter.py` (analysis script, no strategy file). Hour breakdown CSV at `CB53_hour_analysis.csv`.
---
