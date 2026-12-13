# Sideways Strategy Context - Evolving Knowledge Base

Last updated: 2026-03-13
Batch counter: 43

---

## Current Focus

### USER RETURN TARGET: 30% ANNUAL / 150% OVER 5 YEARS

**Buy & Hold baseline (Jan 2021 - Feb 2026):**
| Asset | B&H Return (backtesting.py) | B&H Max DD |
|-------|---------------------------|------------|
| BTC | +71.9% | -76.2% |
| ETH | +65.0% | -81.2% |
| SOL | +2,665% | -96.8% |

**Best sideways results so far (43 batches, 127 strategies, ~595 optimization iterations + 916 sweep combos + 10 ML veto sweep):**
| Strategy | Asset | Return | Sharpe | DD | Trades | WR | Risk | TF | Composite |
|----------|-------|--------|--------|-----|--------|----|------|----|-----------|
| **CB29 S2 CrossAssetBTCSignal** | **SOL** | **+138.2%** | **1.97** | **-3.9%** | **159** | **81.1%** | **2%** | **4h** | **81.1** |
| CB24 S2 MultiSignalTieredCCI | SOL | +135.3% | 1.92 | -3.9% | 147 | 81.6% | 2% | 4h | 80.5 |
| CB21 S3 SlowTrendFilterCCI | SOL | +127.2% | 1.87 | -3.9% | 122 | 85.2% | 2% | 4h | 79.9 |
| CB16 S1 ThreeStageCascadeCCI | SOL | +123.4% | 1.81 | -4.3% | 125 | 83.2% | 2% | 4h | 78.8 |
| CB15 S2 TwoStagePartialCCI | SOL | +118.3% | 1.79 | -4.3% | 117 | 82.0% | 2% | 4h | 78.3 |
| CB15 S1 TripleInnovationCCI | SOL | +118.9% | 1.78 | -4.3% | 89 | 76.4% | 2% | 4h | 77.6 |
| CB14 S2 PartialProfitCCI | SOL | +128.1% | 1.75 | -4.3% | 82 | 74.4% | 2% | 4h | 76.9 |
| CB14 S1 CombinedExitCCI | SOL | +121.8% | 1.76 | -4.3% | 65 | 67.7% | 2% | 4h | 76.4 |
| CB13 S2 DynamicMaxHoldCCI | SOL | +125.0% | 1.73 | -4.3% | 64 | 67.2% | 2% | 4h | 76.0 |
| CB13 S1 ATRProfitTargetCCI | SOL | +113.7% | 1.70 | -4.3% | 65 | 67.7% | 2% | 4h | 75.6 |
| CB12 S2 TimedDecayCCI | SOL | +115.4% | 1.65 | -4.3% | 64 | 67.2% | 2% | 4h | 74.8 |
| CB12 S1 CCIExitCCI | SOL | +110.0% | 1.59 | -4.3% | 64 | 65.6% | 2% | 4h | 73.7 |
| CB10 S3 MomentumQualityCCI | SOL | +104.9% | 1.50 | -5.3% | 64 | 62.5% | 2% | 4h | 71.6 |
| CB09 S3 AsymmetricExitCCI | SOL | +103.9% | 1.43 | -5.3% | 73 | 61.6% | 2% | 4h | 70.5 |
| CB08 S3 AdaptiveRegimeCCI | SOL | +95.6% | 1.42 | -5.3% | 74 | 62.2% | 2% | 4h | 69.3 |
| CB07 S3 CCIRecovery | SOL | +68.0% | 1.31 | -5.0% | 85 | 58.8% | 1.5% | 4h | 61.0 |

**Gap to target: Best +138.2% (27.6% annual) vs target 150% (30% annual) = need ~1.09x more. Sharpe at 1.97 (record #17).**

**B37 findings:** Academic-inspired semivariance/asymmetric reversion concepts don't directly improve CCI architecture. Best DD ever (-2.9%) from semivar quality gate but costs 28% return. Drawdown-scaled risk confirms asymmetric mean reversion but DD tradeoff is Sharpe-negative. All 3 concepts dead.
**Suggested next directions:** (1) Tube oscillator from arxiv literature, (2) Bollinger regime insights (BB width as regime classifier), (3) structural exit innovations (new exit mechanisms beyond current CCI/RSI/trail/partial architecture).

**B35 discovery:** WR quality gate (OS=-55, REC=-40) on CCI yields WR=85.0% S=1.85 -- potential premium tier for future multi-tier risk portfolio (3% risk for high-confidence entries).

**Batch 29 findings (CROSS-ASSET BTC SIGNAL -- NEW ALL-TIME RECORD #17!):**
1. **CMO is collinear with CCI/WR/ROC.** Chande Momentum Oscillator(14) adds ZERO trades. Every oversold recovery fires same bar as higher-priority signal. DEAD for crypto 4h.
2. **BTC cross-asset CCI recovery = first profitable cross-asset signal!** BTC CCI drops below -100 then recovers with velocity>120 predicts SOL bounce. +12 trades at 0.5% risk.
3. **CrossAssetBTCSignal = RECORD #17!** SOL S=1.97, +138.2%, DD=-3.9%, 159 trades, WR=81.1%, Sortino=6.56, SQN=8.48. +0.05 Sharpe, +2.9% return vs record #16.
4. **BTC_CCI_OVERSOLD=-100 is the sweet spot.** Looser (-60) adds 27 low-quality trades. Tighter (-120) removes good trades. Velocity=120 ensures fast recovery only.
5. **CCI(48) on 4h CANNOT replicate daily CCI edge.** Longer period smooths the same oscillations. At tight thresholds, converges to record (zero trades). Daily OHLC contains different information than 4h OHLC.
6. **Risk 0.3-0.5% both give S=1.97** for BTC_CROSS. Insensitive to risk level. Signal quality is the driver.
**Key: Cross-asset correlation is a new signal dimension. BTC panic recovery predicts SOL upside with high confidence because of structural market correlation.**

**Batch 30 findings (CROSS-ASSET EXPANSION -- fully explored, no records):**
1. **ETH cross-asset signal is DEAD for SOL.** Added 8 trades at -100 threshold, 6 at -120 tightened. ALL low quality -- Sharpe dropped 1.97->1.89. ETH is a follower like SOL; follower-to-follower correlation has no predictive edge.
2. **Only BTC has cross-asset predictive power.** BTC leads the crypto market. BTC panic recovery = structural market bottom signal. ETH panic recovery = just another follower dipping.
3. **ETH as target asset remains DEAD.** S=0.08 regardless of entry signals or cross-asset data. The sideways CCI architecture is SOL-specific (asset behavior, not signal quality).
4. **Dual cross-asset confluence (BTC+ETH both recovering) = 0-1 trades in 5 years.** Even at -60 oversold + velocity 50, nearly impossible for both to align on same bar with velocity filtering.
5. **Cross-asset dimension is FULLY EXPLOITED by B29's BTC_CROSS.** BTC_CCI<-100, velocity>120, 0.5% risk on SOL. No further cross-asset signals add value.
**Key: The cross-asset signal space is BTC-only, SOL-target-only. B29's implementation is the complete innovation.**

**Batch 26 findings (FIRST SHORT STRATEGIES -- BTC edge discovered):**
1. **SHORT above SMA200 is DEAD on ALL assets.** 3 strategies, 5 iterations, all negative Sharpe. Uptrend gravity kills shorts.
2. **SHORT below SMA200 works for BTC!** S=0.67, +18.5%, DD=-9.0%, 166 trades, WR=67.5%. First profitable SHORT in 26 batches.
3. **BTC SHORT = opposite of SOL LONG.** Different asset, different direction, different market condition. Zero timing overlap. True diversification.
4. **Asymmetry adjustments CRITICAL:** Symmetric params S=0.14. Asymmetric (shorter hold 11/10, tighter targets 1.2/2.0, tighter trail vol 1.8/0.3) S=0.67.
5. **CCI(60) HURTS shorts below SMA200.** S drops 0.67→0.47. In downtrends, CCI(60) is positive during relief rallies = exactly when we want to short.
6. **SOL/ETH shorts DEAD** in all configurations (above and below SMA200). SOL's recovery bounces kill shorts.
**Key: SHORT portfolio component is BTC-only below SMA200. Provides coverage in bear sideways markets when SOL long is idle.**

**Batch 27 findings (DAILY TIMEFRAME CCI -- S=1.22 on daily SOL!):**
1. **CCI(10) is the optimal daily period.** 2-week oscillation cycle. CCI(20)=4-week too slow (S=0.52 vs 1.22).
2. **SOL daily S=1.22, +35.9%, DD=-3.9%, 36 trades, WR=86.1%.** Real edge, different timeframe from 4h.
3. **Daily CCI needs shallower oversold** (-45/-65 vs -60/-80 on 4h) -- daily bars smooth extremes.
4. **Wider exits on daily:** RSI 75/80 (not 68/75), CCI 220/290 (not 190/260). Daily trends persist.
5. **ADX<28 optimal for daily CCI(10).** No ADX = dead (S=-0.08). ADX<25 for CCI(20).
6. **Multi-signal WR/ROC doesn't add trades on daily** -- signals overlap at daily timescale.
7. **Slow CCI filter marginal on daily.** Disable it.
8. **BTC S=0.68 on daily** (moderate edge, 36 trades). ETH dead (S=0.18).
9. **CCI period curve on daily SOL:** CCI(8)=1.17 → CCI(10)=1.22 → CCI(12)=0.94 → CCI(14)=0.67 → CCI(20)=0.52.
**Key: Daily CCI(10) provides 36 trades on DIFFERENT days than 4h. Portfolio diversification value is high.**

**Batch 25 findings (win rate & return push -- no records, amplification confirmed):**
1. Multi-signal amplification works: +208.8% at S=1.87 with 0.7 cap + 1.3x stop + 2.2% CCI risk. Beats CCI-only amplified (S=1.81/+217%).
2. **Quiet-only secondary signals DEAD:** Removes 19 trades for +1.2% WR -- costs -12.5% return, -0.10 Sharpe.
3. **WR velocity filter DEAD:** WR recovery doesn't need momentum confirmation. Velocity doesn't predict WR trade quality.
4. **WR 81.6% is the natural floor** for this signal mix. The 3.6% gap from CCI-only (85.2%) is the cost of diversification.
**Key: The amplification curve shifts UP with multi-signal -- same return at higher Sharpe vs CCI-only amplified.**

**Batch 24 findings (validation, portfolio & robustness -- NEW ALL-TIME RECORD #16!):**
1. **Walk-forward VALIDATES the strategy.** Train S=1.95, Test S=1.66, ratio=85% => robust. Edge is real, not overfit.
2. **MultiSignalTieredCCI = RECORD #16!** CCI (2%) + Williams %R (1%) + ROC pctile (0.5%) portfolio. SOL S=1.92, +135.3%, DD=-3.88%, 147 trades, WR=81.6%. +25 trades, +8% return, +0.05 Sharpe.
3. CCI(60) filter helps ALL entry signals in portfolio (even though it hurts standalone WR in B23).
4. WR_RISK optimal at 1%. Higher = lower Sharpe. Lower = marginal gain with less return.
5. ROC trades (0.5% risk) small but net positive.
6. **Re-entry cooldown DEAD.** Both symmetric and loss-only cooldown worse than record.
**Key: Multi-signal portfolio is the path forward. Adding lower-quality signals at proportionally lower risk improves the whole.**

**Batch 23 findings (cross-signal & quality filters -- no records):**
1. CCI(60) filter is ENTRY-SIGNAL-SPECIFIC -- does NOT transfer to Williams %R (WR S=1.35→1.32 with CCI(60), hurts it).
2. RSI(60) dual slow filter: cosmetic +0.008 Sharpe by removing 1 trade, but -5.5% return. All other metrics worse.
3. Entry candle quality filter: redundant with CCI recovery. Every threshold tested is worse than record.
**Key: The record's entry gate stack is essentially optimal. No additional filters improve it.**

**Batch 22 findings (multi-timeframe exploitation -- no records):**
1. CCI(60) slope filter DEAD -- CCI(60) always rising when 4h CCI triggers (entries already imply rising daily trend).
2. CCI(60) + amplified variant: S=1.81, +216.9% (new best 200%+ Sharpe). CCI(60) adds +0.04 Sharpe to high-return.
3. CCI(60) exit at 120: ultra-low DD variant (-2.9%) but costs too much return. Slow CCI exit converges to record.
**Key: CCI(60) entry filter IS the complete multi-timeframe innovation. Slope and exit extensions don't help.**

**Batch 21 findings (portfolio completeness -- NEW ALL-TIME RECORD #15!):**
1. **SlowTrendFilterCCI = RECORD #15!** CCI(60) daily-scale trend filter at floor -20 filters 3 bad trades. SOL S=1.87, +127.2%, DD=-3.9%, 122 trades, WR=85.2%, composite 84.6 (+5.4 from prev record).
2. CombinedEfficiencyCCI: Quality-scaled risk (0.005 premium) + 1.3x stop. SOL S=1.77, +211.9%, DD=-5.5%. Beats both B20 parents. Best Sharpe for 200%+ returns.
3. **Momentum fade CCI exit: DEAD.** Dynamic CCI fade detection converges to fixed CCI>190/260 thresholds as you raise the floor. Fixed thresholds are already optimal.
**Key discovery: Multi-timeframe CCI(60) entry filter is the first successful new ENTRY gate since B10 (CCI velocity). Works because it filters on daily-scale (10 trading days) rather than 4h -- completely different information.**

**Batch 20 findings (smart risk management -- TWO discoveries):**
1. **Quality-scaled risk:** Variable 2-3% based on entry quality (CCI depth x velocity) beats flat 3% on Sharpe (1.74 vs 1.73) AND DD (-5.6 vs -5.8). Best setups deserve more capital.
2. **Tighter stop = free leverage:** 1.3x ATR stop (vs 1.5x) at same risk creates larger positions. At 2% risk: +30.9% more return (174.9% vs 144.0%) at identical Sharpe (1.81), only -0.6% more DD. 1.2x too tight (extra stop-outs). 1.3x is sweet spot.
3. Drawdown throttle: works but marginal. Gentle (3%→2% during DD) = +0.01 Sharpe. Aggressive (3%→1%) cuts DD -5.8%→-4.5% but costs ~37% return.
**Updated efficiency frontier: 2.5%/1.3x/0.7 = S=1.76, +214.4%, DD=-5.5% (best balance for high returns).**

**Batch 19 findings (return amplification -- MAJOR DISCOVERY):**
1. **Position cap (0.5→0.7) was the #1 artificial return limiter.** At record params (2%, 0.5 cap): +124.5%. At 0.7 cap: +144.0% (+19.5% free return, Sharpe 1.81→1.81). 3% risk + 0.7 cap: +216.8% (S=1.73).
2. S1 RiskAmplifiedCCI: 3% risk + 0.7 cap. SOL S=1.73, +216.8%, DD=-5.8%, 125 trades, WR=83.2%, SQN=7.51.
3. S2 GreedyRunnerCCI: Later partials (2.5R/4.0R/5.5R) + extended hold (24/26) + 3% risk + 0.7 cap. SOL S=1.70, +228.1%, DD=-5.8%, 87 trades. BEST RETURN EVER.
4. S3 RelaxedEntryCCI: Relaxed CCI entry (-55/-75 oversold, -12/-18 recovery). SOL S=1.69, +215.4%, DD=-5.8%, 131 trades. Relaxation adds trades but lowers quality.
**Key: Return amplification is smooth -- each +1% return costs ~0.005 Sharpe. User chooses risk appetite. No composite records (DD/Sharpe tradeoff), but all exceed S>1.5. Return target of 150% now achievable at 2.5% risk + 0.7 cap (S=1.78, +188.8%).**

**Batch 18 findings (unique entry signals for portfolio diversification):**
1. S1 WilliamsRRecoveryCCI: %R(14) oversold recovery. SOL S=1.35, +68.2%, DD=-6.6%, 101 trades, WR=79.2%. DIFFERENT timing than CCI. No velocity filter works best for %R (unlike CCI).
2. S2 RSIExtremeRecoveryCCI: RSI(7) extreme recovery. SOL S=0.73, +27.7%. FAILED -- RSI too smooth for SOL 4h V-shaped dips. Fundamental mismatch.
3. S3 ROCPercentileRecoveryCCI: ROC(10) percentile recovery. SOL S=1.38, +42.0%, DD=-3.1%, 53 trades, WR=86.8%. Lowest DD of any strategy! High recovery threshold (60th pctile) is key.
**Key: CCI remains dominant (S=1.83). Best alternatives: Williams %R S=1.35 (most trades), ROC pctile S=1.38 (lowest DD). Portfolio: CCI + %R + ROC = 279 trades on different candles.**

**Batch 16 findings:** One record from three-stage partial cascade + two dead concepts:
1. **S1 ThreeStageCascadeCCI: Three-stage partial (35% at 1.5R, 40%rem at 2.5R, 50%rem at 3.5R, trail 20%). SOL S=1.81, +123.4%, DD=-4.3%, 125 trades, WR=83.2%, composite 78.8.** Highest-ever Sharpe. Third stage captures extra profit on strongest trades.
2. S2 MomentumPeakExitCCI: CCI peak detection (wait for CCI to peak then decline). MIXED: best-ever BTC/ETH (S=0.10/0.17) but SOL S=1.76 (below record). CCI spikes too short in crypto for peak detection to matter on SOL.
3. S3 QuickRecycleCCI: Relaxed re-entry after winning exits. DEAD: only 1-2 extra trades over 5 years. CCI oscillation cycles too long, velocity filter too strict for fast recycling.

**Batch 15 breakthrough:** TWO more records from advanced partial profit architectures:
1. **S2 TwoStagePartialCCI: Two-stage partial (40% at 1.5R, 50% of remainder at 2.5R, trail final 30%). SOL S=1.79, +118.3%, DD=-4.3%, 117 trades, WR=82.0%, composite 78.3.** Highest-ever Sharpe, WR, and composite. Stage 1 locks in early, stage 2 captures extended moves, remainder trails for runners.
2. S1 TripleInnovationCCI: Full stack (partial 70% at 2.0R + ATR targets + dynamic hold). SOL S=1.78, +118.9%, DD=-4.3%, 89 trades, composite 77.6. Synergy: ATR targets clean up before partial, partial captures mid-trades.
3. S3 RegimePartialCCI: Regime-adaptive partial thresholds. FAILED (S=1.77, composite ~77.5). R-multiples already ATR-normalized, regime adaptation is double-counting.

**Batch 14 breakthrough:** TWO more records from combining B13 innovations + partial profit taking:
1. S2 PartialProfitCCI: Partial close 70% at 2.5R profit, trail remainder. SOL S=1.75, +128.1%, DD=-4.3%, 82 trades, WR=74.4%, SQN=6.03, composite 76.9.
2. S1 CombinedExitCCI: Both B13 innovations merged (ATR targets + dynamic hold). SOL S=1.76, +121.8%, DD=-4.3%, composite 76.4.
3. S3 ProportionalExitCCI: Dynamic CCI exit proportional to entry depth. FAILED (S=1.66, DD=-5.0%). Fixed thresholds already optimal.

**Batch 13 breakthrough:** TWO new all-time records in one batch from EXIT + HOLD INNOVATIONS:
1. **S2 DynamicMaxHoldCCI: Dynamic hold (extend winners 18/20 bars, cut losers at bar 10). SOL S=1.73, +125.0%, DD=-4.3%, SQN=5.00, composite 76.0.** Winner extension lets profitable trades run beyond fixed max hold. Loser cut frees capital from dead trades.
2. S1 ATRProfitTargetCCI: Hybrid ATR profit targets (Q=1.5x/V=2.5x) + CCI/RSI exits. SOL S=1.70, +113.7%, DD=-4.3%, composite 75.6. ATR target captures ~5-10% of exits that reach full oscillation before CCI/RSI signals.
3. S3 TSIRecovery: TSI(25,13) works for BTC only (S=0.59, DD=-3.3%, 25 trades, WR=60%). Fails ETH/SOL. Best-ever non-CCI BTC result but too few trades for standalone.

**Exit innovation continues to dominate.** B13 added TWO more dimensions: (1) ATR profit targets complement CCI/RSI, (2) dynamic hold time (extend winners + cut losers) is the new biggest improvement (+0.08 Sharpe). Entry (CCI) still saturated.

**Previous Batch 7 breakthrough:** S3 CCIRecovery on SOL achieves S=1.31, DD=-5.0%, 85 trades, +68.0% return (composite 61.0 on updated formula). **CCI(20) is the strongest oscillator for sideways crypto.** S2 MACDHistogramFlip also passes 3/4 gates (SOL S=0.87, 85 trades).

### Batch 5 Results: Bear Inversion Batch (Opus Advantage)

### Batch 7 Strategy: Next Steps

**HARD CONSTRAINT: DD < -8%** (Crypto Fund Trader prop firm limit is 10%, we use 8% personal buffer)

**What we have that PASSES DD < -8% AND S>0.8:**
- **CB06 S2 MultiExitEMABounce ETH: DD=-3.83%, S=0.98, WR=61.5%, 52 trades (ALL-TIME RECORD)**
- CB05 S3 RecoveryAcceleration SOL: DD=-7.36%, S=0.82, WR=67.1%, 76 trades (at 1% risk)
- CB04 S1 MFIRecoveryDip SOL: DD=-7.5%, S=0.90, 52 trades (at 2% risk)

**All 5 invertible bear strategies now exhausted (Batch 5: StructuralFade, WorseningMomentum, PanicAcceleration; Batch 6: EMARejection, ExpandingBody)**

**Batch 7 Direction Options:**
- **Option A: Portfolio stacking** -- combine best uncorrelated strategies (S2 ETH + S3/S1 SOL) for higher total return
- **Option B: New signal families** -- explore non-bear-inversion signals (Stochastic, MACD, OBV, Chaikin)
- **Option C: Risk optimization** -- S2 ETH at 2% risk might push returns toward 60%+ while DD stays under 8%
- **Option D: Timeframe/asset expansion** -- try 1d timeframe, or S2's EMA bounce on BTC/SOL with tuning

**Optimization priority: DD first, then Sharpe, then trades.**

### Lessons Carried Forward (Batches 1-5)

**HARD DD CONSTRAINT: < -8% for CFT prop firm (10% limit, 2% buffer)**

**Confirmed across 18 batches, 54 strategies, ~410 iterations:**
- **4h >> 1h** for sideways crypto. 4h gave 2-3x better returns and first Sharpe>0.8.
- **CCI(20) is the strongest oscillator for crypto sideways** (S=1.42 adaptive, S=1.31 standalone on SOL). CCI measures deviation from typical price mean deviation -- purer mean reversion than RSI.
- **Adaptive regime CCI beats standalone CCI** (S=1.42 vs S=1.31). ATR percentile 40th splits quiet/volatile. Quiet uses proven -60/-10, volatile requires deeper -80/-15. Filters noise in volatile sideways.
- **MACD histogram zero-cross is a strong momentum recovery signal** (S=0.87 on SOL, B7). Combined with EMA50>Close confirmation.
- **Dual oscillator confluence (CCI+MACD) adds quality but reduces opportunity** (WR 58.3% but only 48 trades). First strategy with ALL 3 ASSETS POSITIVE.
- **Price-CCI divergence is dead for crypto sideways** -- split-window divergence catches false divergences. Crypto 4h lacks wave structure needed for divergence.
- Volume-weighted indicators (MFI) > pure price (RSI, BB, WilliamsR) for crypto
- **Volume filter HURTS CCI and MACD signals** (they already encode momentum/deviation info). Only helps EMA50 cross and candle patterns.
- Bear inversions produce quality signals but rarity often transfers from the bear side. All 5 bear inversions exhausted.
- SOL most responsive to sideways strategies; ETH responds to EMA50+MFI; BTC responds to TSI
- RSI entry cap (< 65-68) KILLS quality -- best entries at moderate RSI
- 3-4 gates optimal for frequency; 5 gates works if each gate is high-quality
- ADX < 28 on 4h, ADX < 20 on 1h
- RSI exit at 70 on 4h = THE exit system (trail is just safety net, irrelevant)
- **2% risk is composite-optimal for S>1.0 strategies with adaptive CCI** (composite 69.3 at 2%, 64.0 at 1.5%)
- **1.5% risk gives highest raw Sharpe** (S=1.44 at 1.5% vs 1.42 at 2%) but composite favors 2% due to return boost
- 3% risk max safe level for SOL (DD=-7.7%), 3.5% breaches -8% DD limit
- 1h sideways mean reversion produces near-zero returns (best: 2.7% annual)
- **Max hold 12 > 10 for CCI/MACD signals** (they need more time to develop than EMA50 cross)
- **Stochastic %K/%D cross has per-trade alpha on ETH (S=0.78, WR=63%) but too rare** (16 trades/5yr)
- **Max hold 10 bars on 4h = THE strongest Sharpe lever** (ETH: 25→0.42, 15→0.74, 12→0.78, 10→0.98)
- **Stop 1.5x ATR = sweet spot** for sideways (2.0x too wide, 1.3x too tight = bigger position = more DD)
- **EMA50 gate helps DualOscillatorConfluence but HURTS AdaptiveRegimeCCI** -- removes valid quiet-period recovery entries
- **ATR_PCTILE_THRESH=40 optimal for regime split** (50 too aggressive, generates more volatile-regime entries)
- **Regime-adaptive exits improve composite by +1.2** (70.5 vs 69.3). Quiet: RSI>68, Volatile: RSI>75. Exits adapt to oscillation amplitude.
- **Keltner Channel recovery dead for crypto** -- KC band either too wide (7 trades) or too tight (negative returns). No sweet spot.
- **Cascade multi-unit is a dead end for CCI** -- when selective enough to not hurt, barely fires (converges to standalone). CCI is best as single-unit signal.
- **Volatile trail changes have no effect** -- volatile entries exit via RSI/MH before trail triggers. Exit improvement is RSI-driven.
- **Hybrid CCI+RSI exit > pure RSI exit** (S=1.59 vs S=1.50, B12 S1). CCI 190/260 catches extreme mean-reversion exits RSI misses. Exit on whichever fires first.
- **Break-even at 0.8R > 1.0R** (S=1.65 vs S=1.59, B12 S2). Earlier break-even protects more winners, +1.6% WR, +0.06 Sharpe. Biggest single-param improvement since ATR regime split.
- **Time-decay trail marginally > tiered trail** (73.9 vs 73.7 at same exits). Linear decay from 2.0x->0.5x (quiet) and 2.5x->0.7x (volatile) over max_hold bars.
- **Dynamic max hold: extend winners 18/20, cut losers at bar 10** (S=1.73 vs 1.65, B13 S2). Trades profitable at bar 12/13 still have momentum; extending gives CCI/RSI more time to find optimal exit. Trades underwater at bar 10 have <20% recovery chance.
- **ATR profit targets (1.5x Q/2.5x V) complement CCI/RSI exits** (S=1.70 vs 1.65, B13 S1). Captures ~5-10% of trades that reach full oscillation before CCI/RSI signal. Pure ATR targets (no CCI/RSI) top out at S=1.48.
- **TSI(25,13) is BTC-specific** (S=0.59 BTC, -0.56 SOL, -0.89 ETH, B13 S3). Best-ever non-CCI BTC result but only 25 trades. Double-smoothed momentum catches BTC mean-reversion but is too slow for ETH/SOL. Potential BTC portfolio complement.
- **Depth+velocity filter for Cyber Cycle:** depth<-0.8 within 5 bars + velocity>0.3 removes 25 noise crossovers (S 1.88->1.94). Mirrors CCI's min5 depth-check approach. Best 5-signal result but still 0.03 below 4-signal record.
- **Dead concepts (updated):** volume filter, Keltner, cascade units, asymmetric risk, price divergence, Stochastic, pure ATR targets (no signal exits), proportional CCI exit (entry-depth scaling), TSI on ETH/SOL, regime-adaptive partial thresholds, CCI peak detection exit (SOL spikes too short), quick recycle entry (CCI cycles too long), ratcheting profit floor (trail ratchet dominates), post-partial trail/CCI exit mods (trail max-ratchet makes adjustments no-op), RSI entry for SOL 4h (too smooth for V-shaped dips), ROC(5) percentile (too noisy), high velocity filters on non-CCI oscillators, CMO entry (collinear with CCI/WR/ROC, adds zero trades on crypto 4h), CCI(48) on 4h (cannot replicate daily CCI edge, smooths same oscillations), ETH cross-asset signal (follower-to-follower, low quality trades hurt Sharpe), ETH as target for sideways portfolio (S=0.08 regardless of signals), dual cross-asset confluence BTC+ETH (0-1 trades in 5 years, too restrictive), BTC CCI stability filter for SOL entries (removes profitable trades, SOL recovers regardless of BTC state), quality-scaled risk across all signals (just amplification in disguise, trades Sharpe for return), entry confirmation delay (misses initial recovery pop, WR drops 81->73%, catastrophic S=1.21), CCI period tuning on 4h (CCI(20) is clear peak, 15/17/22/25 all worse), detection window tuning LB/VB (5/2 optimal, 14 other combos worse), regime boundary tuning ADX/PCTILE (28/40 optimal, 45 marginal +0.017 noise), WR confirmation gate on Cyber entries (B36 inferior to depth filter), Cyber risk reduction to 0.25% (B36 marginal vs depth filtering), combined depth+WR gate on Cyber (B36 over-filters, redundant), semivariance quality gate on CCI (B37 misaligns with CCI timing), semivar flip entry (B37 lower quality than Cyber), drawdown-scaled risk 1.5-3% (B37 DD cost exceeds Sharpe gain), break-even at 0.6R (B38 no-op vs 0.8R, CCI momentum carries through), 4-tier loser cut bar4/6/8/10 (B38 too aggressive, 2-tier bar7/10 optimal), STOP_MULT 1.3-1.4x (B38 trades Sharpe for return, 1.5x composite-optimal), DEFENSE ARCHITECTURE FULLY OPTIMIZED (B38 confirmed: BE 0.8R + stop 1.5x + 2-tier loser cut are all at their optimal values), TEMPORAL FILTERING DEAD (B39: hour-of-day and weekend filters remove good trades, CCI is time-agnostic, S drops 1.97->1.67/1.62/1.23, academic intraday seasonality only applies to raw returns not oscillator signals), ML ON OHLCV FEATURES DEAD (B40: XGBoost on 27 features, walk-forward OOS accuracy 55.6% vs 57.6% base rate, feature importance flat at 4.3-4.7% each, ML as 5th signal dilutes portfolio S=1.97->1.76, ML veto identifies 3 extreme losers but cliff at 0.52 threshold makes it non-production-viable, existing CCI/WR/ROC/BTC_CROSS oscillators ALREADY capture all predictable OHLCV structure), NEW ASSET EXPANSION DEAD (B41: AVAX/LINK/DOT/DOGE all S<0.61, SOL dominates 3x, CCI recovery dynamics unique to SOL volatility profile, impossible to optimize from S=0.60 to S=2.0), REGIME DETECTION ENHANCEMENT DEAD (B42: relaxed ADX to 35 with autocorrelation/variance-ratio/risk-scaling filters, all 3 fail — ADX 28-35 zone has structural quality drop WR 77-80% vs 81.1%, no statistical filter can separate good from bad trades in that zone, ADX<28 is the provably optimal threshold), ALT DATA MICROSTRUCTURE ON 4H DEAD (B43: funding rate/OI/LS ratio from Bybit as primary entry signals, 9 configs across 3 iterations all fail, negative funding is ANTI-PREDICTIVE WR 26-35%, these signals are trend-confirming not contrarian on 4h, may only work on 15m-1h timeframes)
- **Trailing stop parameters are irrelevant when CCI/RSI signal exits dominate** (B12 S1 iters 7-8 proved this). The trail is a safety net, not the primary exit mechanism.
- **Stochastic %K is fundamentally inferior to CCI for crypto sideways** (S=0.84 vs S=1.65 at 64 trades, B12 S3). CCI measures deviation-from-mean (catches exhaustion); Stochastic measures position-in-range (catches noise).
- **Momentum-based signals (expanding bodies, shifted highs) incompatible with ADX<28** -- structural conflict
- **5 reversal exits from bear = DEATH in sideways** -- keep only SMA200 structural exit + RSI>70
- **EMA50 rejection exit kills sideways positions** -- price oscillates around EMA50, exit fires on noise
- **BB lower band on ETH has massive rare edge** (S=1.13, WR=89%, 9 trades) -- too rare for standalone

**DD-control techniques (proven across live portfolio + 6 batches):**
- **Max hold 10 bars** is strongest DD reducer on 4h (S2 ETH DD=-3.83%)
- **Stop 1.5x ATR** limits per-trade loss without inflating position size
- Lower risk (1% vs 2%) reduces DD ~40% while only reducing Sharpe ~0.02-0.03
- Break-even at 1R + short max hold = positions win fast or get cut

### Hard-Won Rules (Batches 1-2 + Expert Review)

**What works (updated Batch 6):**
- **EMA50 cross + vol 1.5x + RSI>50 on ETH 4h** = ALL-TIME RECORD (S=0.98, DD=-3.83%, comp 55.2)
- **Max hold 10 bars on 4h** = THE strongest Sharpe lever ever found (ETH: 25→0.42, 10→0.98)
- **Stop 1.5x ATR** = sweet spot for sideways (not 2.0x, not 1.3x)
- **MFI recovery cross on 4h** = BEST signal for SOL (S=0.90, +36.2%)
- **4h timeframe >> 1h** for sideways crypto (2-3x better returns, first Sharpe>0.8)
- **Volume-weighted indicators** (MFI) > pure price (RSI, BB, WilliamsR) for crypto
- **EMA50 strict cross + MFI>50** = most balanced multi-asset (only combo with all 3 positive on 4h)
- **RSI exit 70 on 4h** (not 65). Bigger candles need more room. THE Sharpe driver on 4h.
- **ADX 28 on 4h** (not 20). 4h ADX reads lower; 20 is too strict on 4h.
- **Adaptive trail works on 4h** (3.0/2.5/2.0x ATR at 0/2/4R). Failed on 1h MR.
- **Strict cross requirements** essential for quality (relaxing kills WR 66.7%->28.6%)
- **SOL most responsive** to sideways strategies; BTC is hardest
- **MFI gap 10 points** (35->45) with 14-bar lookback optimal on 4h

**Architecture Principles (Batches 1-6):**
- **Fewer gates (3-4) > more gates (5-6).** More gates = signal starvation + clustering
- **MAX_UNITS 2 > 3** for Sharpe consistency
- **Max hold 10 bars on 4h** for best Sharpe (B6 proven: 10 >> 15 >> 25). 40 on 1h.
- **Wide indicator gaps** for signal quality (MFI gap needs 10+ points, not 2)
- **No ADX>30 breakout exit** on 4h (cuts winners in early transitions)
- **No BB width compression filter** (compression leads to breakdowns, not bounces)
- **No volume entry filter** on structural signals (reduces trades without improving quality)
- **Only keep SMA200 structural exit** from multi-exit systems -- other exits fire on sideways noise
- **Break-even at 1R + adaptive trail** (2.0/1.8/1.5x at 0/1.0/2.5R) -- proven on S2 ETH

**Avoid (confirmed failures across 2 batches + expert):**
- Williams %R(2) on crypto (stock-specific, BTC WR=50%)
- BB-KC squeeze BREAKOUT in ranges (32.7% WR - false breakouts)
- Relaxed MFI signal without strict cross (stale signals)
- FVG/imbalance fill on 1h crypto (no true gaps in 24/7)
- Percentile compression on 1h (works on 4h only)
- RSI mean reversion on BTC (only 3 trades possible)
- Volume collapse exit (NET NEGATIVE)
- Liquidity sweeps on ETH (50+ param sets negative)
- Order blocks with ffill() (stale zones)
- TARGET_RETURN > 15% with Grok optimizer (destroys strategies)
- **"Accumulation" framing** -- this is breakout logic. In true sideways there IS no markup phase.
- **Adaptive trailing stops for sideways** -- trend-following exit for a non-trending market
- **ADX ceiling 28+** for sideways isolation -- too loose, catches early trends
- **6+ entry gates** -- causes signal starvation and clustering in bad spots

---

## Live Portfolio Reference (15 strategies deployed)

### 3 Existing Sideways Strategies (live_trading/strategies/)
These are already running but NOT from the RBI sideways pipeline. Study them for what works:

1. **PercentileRSIReversion** (SOL-4h) - RSI percentile < 0.32 + BB width percentile < 0.40 + ADX < 25
   - Mean reversion into BB midline. Target exit (not trailing). Max hold 28 bars. Stop 2.8x ATR.
   - NOTE: Uses ADX < 25 as sideways gate (same concept as our ADX < 28-30)
   - NOTE: RSI PERCENTILE rank works (not raw RSI < 30 which failed). Percentile normalizes RSI.

2. **MomentumAcceleration** (BTC-4h) - 3-bar momentum accelerating AND mom3 > 1%
   - Simple momentum catch. Trailing stop 2.0x ATR. Max hold 50 bars. Stop 2.5x ATR.
   - NOTE: Only 2 conditions - might be too loose. But momentum acceleration is a valid signal family.

3. **DiscountedStochasticExtension** (XRP-15m) - Close < VWAP(20)*0.97 + Stoch %K < 20
   - Deep discount mean reversion. Target-based exits (+1% profit or indicator recovery).
   - NOTE: 15m timeframe, XRP asset. Different regime than our BTC/ETH/SOL 1h focus.

### Bear Strategy Patterns Invertible for Sideways LONG -- ALL EXHAUSTED (Batches 5-6)

All 5 bear strategies have been inverted. Results summary:

1. **StructuralFade** -> B5 S1 StructuralReclaim (SOL +51%, S=0.88, 23 trades -- quality but rare)
2. **WorseningMomentum** -> B5 S2 TSIRecoveryMFI (BTC +33%, S=0.63, 106 trades -- frequency but low edge)
3. **PanicAcceleration** -> B5 S3 RecoveryAcceleration (SOL +32.7%, S=0.82, 76 trades -- **3/4 qual gates**)
4. **EMARejectionADX** -> B6 S2 MultiExitEMABounce (ETH +31.8%, **S=0.98**, 52 trades -- **ALL-TIME RECORD**)
5. **ExpandingBodyBear** -> B6 S3 ExpandingGreenAccel (ETH +3.1%, S=0.14 -- **DEAD, no edge**)

**Also failed:** B6 S1 attempted MFIDistribution hybrid but pivoted to BB dip-buy (SOL +15.7%, S=0.51)

### Key Architecture Patterns from Live Portfolio
- **StrategyBase class** with compute_indicators(), check_entry(), check_exit(), calculate_trail()
- All configs in external config.py dictionaries (easy parameter tuning)
- Signal and ExitSignal dataclasses for clean entry/exit communication
- Break-even at 1R is standard on bear strategies (move stop to entry after 1R profit)
- Multi-exit systems (5 signal exits on EMARejectionADX) boost Sharpe significantly
- Sweep-optimized trail multipliers: different R-thresholds per strategy

---

## Proven Patterns (ranked by edge)

### 1. CCI Recovery on 4h (CB07 S3 - ALL-TIME RECORD)
- **Edge:** SOL S=1.31, +68.0%, DD=-5.0%, 85 trades, WR=58.8%, composite 68.5. **Passes 3/4 qualification gates. Best Sharpe and composite ever.**
- **Pattern:** CCI(20) was below -60 within 5 bars, now above -10 + ADX < 28 + Close > SMA200. No volume filter.
- **Exit:** SMA200 structural + RSI>70 + adaptive trail (2.0/1.8/1.5x at 0/1.0/2.5R) + break-even at 1R + max hold 12
- **Key discoveries:** CCI is the strongest oscillator for crypto sideways. Volume filter HURTS CCI (unlike MFI/EMA50). CCI -60/-10 is sweet spot. Max hold 12 > 10 for CCI.
- **Limitation:** SOL-specific (BTC +4.5% S=0.19, ETH +0.7% S=0.02). +68.0% vs 150% target. At 2% risk: +88.3%.
- **Code reference:** `CB07_S3_CCIRecovery_FAIL_68.0pct.py`

### 2. MACD Histogram Flip on 4h (CB07 S2 - BEST trade frequency)
- **Edge:** SOL S=0.87, +36.1%, DD=-7.4%, 85 trades, WR=62.4%, composite 54.4. **Passes 3/4 qualification gates.**
- **Pattern:** MACD histogram crosses zero (neg to pos) + Close > EMA50 + ADX < 28 + Close > SMA200. No volume filter.
- **Exit:** Same as CCI Recovery but max hold 12.
- **Key:** EMA50 is essential quality filter. MFI over-filters with MACD (unlike EMA50 cross).
- **Limitation:** SOL-specific. +36.1% vs 150% target.
- **Code reference:** `CB07_S2_MACDHistogramFlip_FAIL_36.1pct.py`

### 3. EMA50 Bounce + Vol + RSI on 4h (CB06 S2 - BEST ETH result)
- **Edge:** ETH S=0.98, +31.8%, DD=-3.83%, 52 trades, WR=61.5%, composite 55.2. **Passes 3/4 qualification gates.**
- **Pattern:** Close was below EMA50 within 2 bars, now above + Volume > 1.5x avg + RSI > 50 + ADX < 28 + Close > SMA200
- **Exit:** SMA200 structural only + RSI>70 + adaptive trail (2.0/1.8/1.5x at 0/1.0/2.5R) + break-even at 1R + max hold 10
- **Key discoveries:** Max hold 10 is THE Sharpe lever (25→0.42, 10→0.98). Stop 1.5x ATR sweet spot. Only SMA200 exit survives from bear's 5-exit system.
- **Limitation:** ETH-specific (BTC +6.6% S=0.30, SOL +13.5% S=0.45). Still only +31.8% vs 150% target.
- **Code reference:** `CB06_S2_MultiExitEMABounce_FAIL_31.8pct.py`

### 4. MFI Recovery Cross on 4h (CB04 S1 - original SOL benchmark)
- **Edge:** SOL S=0.90, +36.2%, DD=-7.5%, 52 trades, WR=61%. First to pass 3/4 qualification gates.
- **Pattern:** MFI(14) dips below 35, crosses above 45 within 14-bar lookback + ADX < 28 + Close > SMA200
- **Exit:** Adaptive trail (3.0/2.5/2.0x ATR at 0/2/4R) + RSI>70 + SMA200 break + max hold 25
- **Key:** Volume-weighted signal on 4h timeframe. 10-point MFI gap (35->45) with 14-bar lookback optimal.
- **Limitation:** SOL +36.2% vs 150% target. 2% risk is max before DD breaks -8%. Need portfolio stacking.
- **Code reference:** `CB04_S1_MFIRecoveryDip_4h_FAIL_36.2pct.py`

### 3. EMA50 Cross + MFI Confirmation on 4h (CB04 S2 - most balanced multi-asset)
- **Edge:** ALL 3 assets positive (BTC +5.6%, ETH +19.2%, SOL +15.5%). Only strategy achieving this on 4h.
- **Pattern:** Close crosses above EMA50 (strict prev<EMA, curr>EMA) + MFI>50 + ADX<28 + Close>SMA200
- **Exit:** Adaptive trail + RSI>70 + SMA200 break + max hold 25 (no ADX>30 exit -- it cuts winners)
- **Key:** MFI>50 confirmation is the quality edge. Removing MFI makes BTC negative.
- **Limitation:** 31-44 trades per asset (short of 50 threshold). Returns modest per asset.
- **Code reference:** `CB04_S2_EMABounceVolume_4h_FAIL_19.2pct.py`

### 4. MFI Recovery Cross on 1h (CB02 S3 - SOL best, all positive at base)
- **Edge:** SOL S=0.76, +14.17% (2% risk), DD=-3.23%, 26 trades, WR=57.7%
- **Pattern:** MFI(14) dips below 28, crosses above 30 + ADX < 28 + Close > SMA200 + RSI < 45 + Close > EMA50
- **Key:** ONLY 1h strategy with ALL 3 ASSETS POSITIVE at baseline. Superseded by 4h version (CB04 S1).
- **Limitation:** MFI recovery cross too rare on 1h crypto (26 SOL trades in 5yr).
- **Code reference:** `CB02_S3_MFIAccumulationDip_FAIL_14.2pct.py`

### 5. Liquidity Sweep Reversal (BTC/SOL ONLY)
- **Edge:** 57% WR, positive expectancy, tiny DD
- **ETH does NOT respond** - negative across ALL 50+ parameter sets tested
- **Best params:** LB=15, ADX<28, CLOSE_PCT>0.7, RSI<45, Vol>1.5x, near EMA50
- **Results (best v3):** BTC +4.85% S=0.53, SOL +8.33% S=0.71
- **Code reference:** `claude_sweep_shift.py`

### 6. RSI Recovery Cross + EMA50 Reclaim (CB01 S1 - SOL only)
- **Edge:** SOL S=1.05, +8.07%, DD=-1.37%, 53 trades, WR=67.9%
- **Pattern:** RSI(17) crosses above 40 from below + Close > EMA50 + ADX < 30 + Volume > 1.3x
- **Key:** RSI exit at 65 was the Sharpe breakthrough (0.80->1.05). Multi-exit system essential.
- **Limitation:** BTC -7.72%, ETH -1.74%. Pattern only works on SOL.
- **Code reference:** `CB01_S1_EMABounceReversion_FAIL_-7.7pct.py`

### 7. Confluent Order Block (Batch 3 T13 - Grok agent)
- **First strategy positive on ALL 3 assets** (BTC +2.22%, ETH +1.35%, SOL +1.47%)
- **Pattern:** OB zone + near EMA(50) + bullish candle confirmation
- **Limitation:** Low returns per asset (~1-2%)

---

## Failed Patterns & Why

| Pattern | Batches Tried | Root Cause |
|---------|--------------|------------|
| ADX < 25 + indicator entries | Batch 1 | Double signal starvation (too strict ADX + rare indicator signals) |
| RSI < 30 above SMA200 | Batch 2, 3 | RSI < 30 too rare. RSI < 35 gives 115 trades on BTC (WR=57%) but ETH/SOL no edge |
| BB lower band bounce | Batch 3 | BB lower touch/reclaim has no reliable edge on crypto (37-51% WR). Not support. |
| VWAP 2-stddev deviation | Batch 3 | ETH WR=61% but only 36 trades in 5yr. Signal too rare at 2-stddev. |
| Pure mean reversion exits (no trail) | Batch 3 | Expert said no trail, but per-trade edge is ~0% net. Exits aren't the problem. |
| "Accumulation -> markup" framing | Batch 3 | Expert identified as breakout logic, not sideways. True sideways has no markup. |
| TARGET_RETURN = 100% | Batch 2 | Optimizer destroyed working strategies chasing impossible target |
| MSS + Sweep combined | Batch 5 study | MSS just adds noise entries, dilutes sweep quality |
| Order blocks with ffill() | Batch 4 | OB zones persist indefinitely, create stale/false retests |
| BollingerReclaim via Grok-4-Fast | Batch 4 | Grok can't handle complex SMC pattern code (catastrophic -19%) |
| Liquidity sweeps on ETH | 50+ param sets | ETH does not respond to sweep patterns at all |
| Volume percentile ranks | General | Lognormal distribution, chaotic percentiles, signal starvation |
| FVG/Imbalance fill on 1h | CB01 S3 | 24/7 crypto has no true gaps. Strict detection = 0-17 trades, loose = 700+ with no edge |
| Percentile compression dip on 1h | CB01 S2 | Works on 4h but 1h dips continue into breakdowns. BB midline targets lock tiny wins vs 2-3% losses |
| Volume collapse exit | CB01 S1 | Averaged -0.30% per exit (8 trades, 1 positive). Net negative. Remove from all strategies |
| Williams %R(2) on 1h crypto | CB02 S1 | Stock-specific signal (81% WR SPY). BTC/ETH WR=46-50% (random). SOL 58-62% but neg expectancy. Ultra-short captures 0.1-1% but loses 0.5-2.5% |
| BB-KC squeeze breakout in ranges | CB02 S2 | Breakouts FAIL in sideways (32.7% WR). Pivoted to dip-buy which works on SOL (S=0.69) but squeeze too rare (44 trades max). Near-squeeze doesn't help |
| Relaxed MFI signal (no strict cross) | CB02 S3 | Removing cross requirement lets in stale signals. BTC WR dropped 66.7%->28.6%. Strict cross is essential quality gate |
| BB width percentile filter on 4h | CB04 S3 | Same breakdown as 1h (B1 S2). Compression entries lead to breakdowns. Removing BB filter improved S3 from ~18% to ~36% return |
| RSI percentile as standalone signal on 4h | CB04 S3 | High trade count (127-131) but near-random WR (47-52%). Shotgun approach vs MFI's sniper. No edge without additional filters |
| ADX>30 breakout exit on 4h | CB04 S2 | Cuts winners during early trend transitions. Removing it improved all 3 assets. Net negative exit signal |
| Volume filter on 4h entry | CB04 S1 | Same as B3 finding on 1h. Removing volume threshold improved trade count without degrading quality |
| Risk >2% on single strategy | CB04 S1 | 2.5% risk -> DD -9.3%, 3% risk -> DD -11.1%. Both break -8% DD limit. 2% is max safe risk per strategy |
| MFI recovery cross on SOL 4h | CB06 S1 | MFI recovery (dip→cross) structurally impossible on SOL 4h. When MFI dips low, Close<SMA200. By recovery, ADX>28. Zero trades across ALL variations. |
| Shifted N-bar HIGH + ADX<28 | CB06 S1 | Breaking a structural high IS a breakout (ADX rising). These conditions fight each other. Oxymoron. |
| Expanding green bodies in sideways | CB06 S3 | WR 42-51% across all configs = coin flip. Expanding bodies signal momentum (FOMO), which contradicts ADX<28. Dead concept. |
| Stochastic %K/%D cross on 4h crypto | CB07 S1 | ETH S=0.78, WR=63%, PF=2.87 but only 16 trades in 5yr. Every loosening destroyed quality. Too rare for standalone. |
| MFI>50 combined with MACD | CB07 S2 | MACD already encodes momentum, adding MFI = over-filtering (S 0.87->0.74). MFI helps EMA50 cross but not MACD. |
| Volume filter on CCI signal | CB07 S3 | Removing volume improved CCI from S=1.04 to S=1.19+. CCI already measures price deviation, volume adds noise. |
| 5 reversal exits from bear in sideways | CB06 S2 | RSI<40, DI flip, ADX>30 all fire on noise in sideways. Only SMA200 structural exit survives. |
| EMA50 rejection exit in sideways | CB06 S2 | Price oscillates around EMA50 constantly in sideways. Close<EMA50*0.995 fires on every normal dip. |
| Proportional CCI exit (scaled by entry depth) | CB14 S3 | Raising CCI exit for deep entries causes trades to miss CCI exits entirely, falling to inferior trail/max hold exits. Fixed 190/260 already optimal because calibrated to CCI oscillation range, not entry depth. DD worsened -4.3% to -5.0%. |
| Regime-adaptive partial thresholds | CB15 S3 | R-multiples already divide by ATR (stop distance), making them inherently regime-normalized. Adding regime-specific partial R-thresholds double-counts the regime effect. All variants converge toward fixed 1.5R/2.5R thresholds. |
| CCI peak detection exit | CB16 S2 | CCI spikes above threshold last only 1-2 bars in crypto sideways. Peak detection (wait for declining CCI) barely changes behavior because max_wait fires first. Helps BTC/ETH (S=0.10/0.17 best ever) but hurts SOL composite. |
| Quick recycle entry after winners | CB16 S3 | CCI oscillation cycles are 15-40 bars long. After CCI exit (>190), CCI rarely dips below -10 within 15 bars. Velocity filter (70+ delta) is the true bottleneck for fast re-entry. Only 1-2 extra trades over 5 years = statistically meaningless. |
| Liquidity sweep reversal on 4h crypto | CB33 S1 | Only 33 trades in 5yr (swing low sweeps too rare on 4h). S=0.29. Need 5m-15m timeframe for sufficient sweep events. |
| Fair Value Gap fill on 4h crypto | CB33 S2 | 24/7 crypto has no true gaps. Impulse candle gaps are noise (S=0.73, DD=-13.7%). Same finding as CB01 S3 on 1h. |
| BOS + Order Block pullback on 4h crypto | CB33 S3 | Best SMC pattern (S=0.76, 146 trades) but 60% weaker than CCI. Pullback entries without oscillator confirmation have poor timing. BTC/ETH negative returns. |
| SMC patterns on OHLCV data | CB33 all | SMC (sweeps, FVGs, BOS) designed for order flow / tick data. Pure OHLCV lacks the granularity for reliable structural detection on crypto. |
| Ehlers Fisher Transform on 4h crypto | CB34 S1 | Too rare at strict thresholds (0-2 trades), too weak at loose thresholds (S=0.22, 46 trades). Lacks CCI's multi-bar oversold-to-recovery pattern. |
| Hurst exponent filter on CCI entries | CB34 S2 | H<0.45 eliminates nearly all trades (4 on SOL). H<0.50 removes 65% indiscriminately. Helps ETH (S=0.94) but hurts SOL (S=1.13 vs 1.97). Not selective enough. |
| Ehlers Cyber Cycle standalone on 4h crypto | CB34 S3 | Best non-CCI signal (S=0.95, 148 trades) but DD=-12.4% structural. Tighter stops HURT because entries fire at inflection points. S=0.95 is the ceiling. |
| RSI<50 filter on cycle-based entries | CB34 S3 | Removes 76% of SOL trades (S=-0.03). Cycle crossover often coincides with RSI 50-70 (valid recoveries). |
| Tighter stop (1.3x ATR) on non-CCI entries | CB34 S3 | Works for CCI (entries at recovery) but hurts cycle entries (entries at inflection, price still dipping). Entry timing determines optimal stop width. |
| 5th portfolio signal at 0.5% risk | CB35 S1 | Dilutive -- WR drops 81->76%, net negative. 4 signals is saturation for the portfolio architecture. |
| Price-CCI divergence | CB35 S2 | Confirmed B8 finding. Only 40 trades in 5 years, WR=72.5% insufficient. Divergence dead on crypto 4h. |
| Strict ensemble WR thresholds -70/-30 | CB35 S3 | Only 70 trades, too restrictive. Filters out too many valid CCI entries for marginal WR improvement. |
| Wider WR lookback 8 bars for ensemble | CB35 S3 | Adds noise, S drops 1.33->1.23. Longer lookback dilutes signal quality. |
| WR confirmation gate on Cyber entries | CB36 S2 | Inferior to depth filter, removes wrong trades. WR gate doesn't identify noise crossovers that depth filter catches. |
| Cyber risk reduction to 0.25% | CB36 S3 | Marginal vs depth filtering. Risk reduction treats symptom (noise trades) not cause. Depth filter removes noise directly. |
| Combined depth+WR gate on Cyber | CB36 S1 iter6 | Over-filters. WR gate is redundant with depth filter -- both target the same noisy crossovers. Net trade removal excessive. |
| Semivariance quality gate on CCI | CB37 S1 | CCI recovery happens AFTER panic subsides, not during it. Semivar ratio doesn't align with CCI entry timing. Best DD (-2.9%) but -28% return. |
| Semivar flip as entry signal | CB37 S3 | Fires at different times than CCI but with lower quality (WR 75.4% vs 78.3%). Dead as 5th portfolio signal replacement. |
| Drawdown-scaled risk (DD cost exceeds Sharpe gain) | CB37 S2 | Asymmetric mean reversion works for return (+147.2%) but DD cost (-4.4% vs -3.9%) erodes Sharpe (1.91 vs 1.97). |

---

## Parameter Ranges That Work

### Entry Filters (4h default, Batch 4+)
| Parameter | Range | Default (4h) | Default (1h) | Notes |
|-----------|-------|-------------|-------------|-------|
| SMA period | 200 | 200 | 200 | MANDATORY, do not change |
| ADX ceiling | 20-28 | 28 | 20 | 4h ADX reads lower. 28 proven optimal on 4h (B4). 20 for 1h. |
| Volume multiplier | 1.3-2.0x | 1.5x | 1.5x | Boolean only, NEVER percentile |
| Entry gates | 3-4 | 3-4 | 3-4 | Fewer = more signals. 5-6 = starvation. |
| Preferred signals | MFI, VWAP, EMA | MFI, EMA | MFI, RSI | Volume-weighted > pure price on crypto |

### Risk Management (Batch 4+)
| Parameter | Range | Default (4h) | Default (1h) | Notes |
|-----------|-------|-------------|-------------|-------|
| Risk per unit | 2.0-3.0% | 2.0% | 2.0% | 2% risk doubles returns with moderate Sharpe cost |
| MAX_UNITS | 2 | 2 | 2 | Expert: 2 > 3 for Sharpe. All close at once on exit |
| ATR stop mult | 1.5-2.5 | 1.5 | 2.0 | **1.5x is sweet spot on 4h (B6).** 2.0x too wide, 1.3x too tight. |
| Max hold | 8-15 (4h) / 30-50 (1h) | 10 | 40 | **10 is sweet spot on 4h (B6).** ETH: 25→S=0.42, 10→S=0.98, 8→S=0.88. |

### Exit System (4h: Adaptive Trail + Signal Exits)
4h timeframe produces bigger per-trade moves, so adaptive trailing stops work here.
| Exit Type | Condition | Notes |
|-----------|-----------|-------|
| Adaptive trail | 2.0x/1.8x/1.5x ATR at 0R/1.0R/2.5R | **B6 S2 proven (S=0.98).** Tighter than B1 trail. |
| Signal: RSI | RSI(14) > 70 | THE Sharpe driver. 70 on 4h (B4), 65 on 1h (B1). |
| Signal: ADX breakout | ADX(14) > 30 | NET NEGATIVE on 4h (B4 S2 finding). NEVER use. |
| Safety: regime | Close < SMA(200) | Bear regime change |
| Safety: max hold | bars_held >= 10 | **10 bars = sweet spot on 4h (B6).** Short hold = fast win or cut. |
| Break-even | Move stop to entry at 1R profit | Standard on live portfolio strategies |

### Exit System (1h: Mean Reversion Targets -- Batch 3 approach)
1h sideways doesn't trend, so use target-based exits (not trails).
| Exit Type | Condition | Notes |
|-----------|-----------|-------|
| BB upper | Close >= BB upper band | Full range capture |
| RSI target | RSI(14) > 60 | Overbought in sideways context |
| VWAP return | Close >= rolling VWAP | Return to fair value |
| Safety: regime | Close < SMA(200) | Bear regime change |
| Safety: max hold | bars_held >= 40 | Prevent stale positions |
| Stop loss | Fixed 2.0x ATR below entry | Hard stop, no adaptive trail |

### Trade Frequency Targets (5 years of data)
**4h data (~10,950 bars per asset):**
- 30-150 trades = healthy range
- >200 trades = CHURNING (tighten filters)
- <20 trades = too strict (loosen parameters)
- 20-30 high-quality trades acceptable if WR > 55% and positive expectancy

**1h data (~43,800 bars per asset):**
- 50-300 trades = healthy range
- >400 trades = CHURNING (auto-reject, tighten filters)
- <30 trades = too strict (loosen detection parameters)

---

## Qualification Criteria

| Metric | Threshold | Notes |
|--------|-----------|-------|
| Return % | > 150% | 30% annual over 5 years (user requirement) |
| Sharpe Ratio | > 0.8 | Risk-adjusted quality gate |
| Max Drawdown | > -8% | Conservative for CFT prop firm |
| Trade Count | >= 50 | Statistical significance (relaxed for sideways) |

**User Return Target (updated Batch 4):**
- MINIMUM 30% annual return = 150% over 5 years
- Current best: SOL MFI on 4h at 2% risk = +36.2% over 5yr (~7.2% annual). Need ~4x more.
- 2% risk is max safe (DD constraint). Compound sizing or portfolio stacking needed.
- Consider: compound position sizing, multi-asset portfolio stacking, dual signal confirmation

**Prop Firm Context (Crypto Fund Trader):**
- Max total DD: 5-6% depending on challenge type
- Target profit: 8-10% to pass challenge
- High Sharpe (>1.0) and tight DD prioritized over high returns

---

## Composite Score Formula

```
45% Sharpe (normalized: min(max(Sharpe, 0), 3.0) / 3.0)
25% Return (normalized: min(max(Return, 0), 100.0) / 100.0)
20% DD Protection (normalized: 1.0 - min(|DD|, 50.0) / 50.0)
10% Win Rate (normalized: min(max(WR, 0), 100.0) / 100.0)

Composite = weighted_sum * 100 (range: 0-100)
```
(Return cap increased from 50 to 100 since CCIRecovery hit 68%. Batch 8+.)

Score > 70 is excellent. Score > 50 with qualification = solid strategy.

---

## Core SMC Concepts (all codeable with OHLCV)

1. **LIQUIDITY SWEEP:** Price wicks below recent swing low (stop hunt), closes back above. The sweep bar itself = signal.
2. **FAIR VALUE GAP (FVG):** 3-candle imbalance where candle[i-2].low > candle[i].high (gap). Price returning to fill = entry.
3. **ORDER BLOCK:** Last bearish candle before a significant rally = institutional buy zone on retest.
4. **MARKET STRUCTURE SHIFT (MSS):** Break above last lower high = trend reversal.
5. **SUPPORT RECLAIM (Fakeout):** Price breaks below key level then reclaims it with volume.
6. **SMC CONFLUENCE:** Multiple concepts aligning (OB + FVG + EMA = highest conviction).

---

## Code Templates

### ADX Function (define OUTSIDE class)
```python
def calc_adx(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, abs(h-c.shift(1)), abs(l-c.shift(1))], axis=1).max(axis=1)
    plus_dm = ((h - h.shift(1)).clip(lower=0)).where((h - h.shift(1)) > (l.shift(1) - l), 0)
    minus_dm = ((l.shift(1) - l).clip(lower=0)).where((l.shift(1) - l) > (h - h.shift(1)), 0)
    atr = tr.rolling(period).mean()
    plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    return dx.rolling(period).mean()
```

### ATR Function (define OUTSIDE class)
```python
def calc_atr(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, abs(h-c.shift(1)), abs(l-c.shift(1))], axis=1).max(axis=1)
    return tr.rolling(period).mean()
```

### RSI Function (define OUTSIDE class)
```python
def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))
```

### Williams %R Function (define OUTSIDE class)
```python
def calc_williams_r(high, low, close, period=2):
    """Williams %R: 0 to -100. Below -80 = oversold, above -20 = overbought."""
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    highest = h.rolling(period).max()
    lowest = l.rolling(period).min()
    wr = -100 * (highest - c) / (highest - lowest).clip(lower=0.0001)
    return wr
```

### MFI Function (define OUTSIDE class)
```python
def calc_mfi(high, low, close, volume, period=14):
    """Money Flow Index: volume-weighted RSI. 0-100 scale."""
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close); v = pd.Series(volume)
    typical_price = (h + l + c) / 3
    money_flow = typical_price * v
    delta = typical_price.diff()
    pos_flow = (money_flow.where(delta > 0, 0)).rolling(period).sum()
    neg_flow = (money_flow.where(delta < 0, 0)).rolling(period).sum()
    mfi = 100 - (100 / (1 + pos_flow / neg_flow.clip(lower=1)))
    return mfi
```

### TSI - True Strength Index (define OUTSIDE class)
```python
def calc_tsi(close, r=25, s=13):
    """TSI: Double-smoothed price change ratio. From live WorseningMomentum (SOL-4h S=1.13).
    Range: -100 to +100. Below -5 = bearish momentum. Above +5 = bullish.
    Inversion for sideways: TSI improving from negative = momentum turning bullish."""
    c = pd.Series(close)
    pc = c.diff()
    smoothed_pc = pc.ewm(span=r).mean().ewm(span=s).mean()
    smoothed_abs_pc = pc.abs().ewm(span=r).mean().ewm(span=s).mean()
    return 100 * (smoothed_pc / smoothed_abs_pc.clip(lower=0.0001))
```

### Momentum Pct Change (define OUTSIDE class)
```python
def calc_momentum_pct(close, period=8):
    """Price pct change over N bars. From live PanicAcceleration (BTC-4h S=1.19)."""
    c = pd.Series(close)
    return c.pct_change(period)
```

### ROC - Rate of Change (define OUTSIDE class)
```python
def calc_roc_pct(close, period=10):
    """ROC percentage. From live PanicAcceleration ROC-conditional trail."""
    c = pd.Series(close)
    return c.pct_change(period) * 100
```

### Bollinger Band Width + Keltner Channel (define OUTSIDE class)
```python
def calc_bb_kc_squeeze(close, high, low, bb_period=20, bb_std=2.0, kc_period=20, kc_mult=1.5):
    """Returns: squeeze signal (1.0 when BB inside KC), momentum histogram."""
    c = pd.Series(close); h = pd.Series(high); l = pd.Series(low)
    # Bollinger Bands
    bb_mid = c.rolling(bb_period).mean()
    bb_std_val = c.rolling(bb_period).std()
    bb_upper = bb_mid + bb_std * bb_std_val
    bb_lower = bb_mid - bb_std * bb_std_val
    # Keltner Channels
    tr = pd.concat([h - l, abs(h - c.shift(1)), abs(l - c.shift(1))], axis=1).max(axis=1)
    atr = tr.rolling(kc_period).mean()
    kc_upper = bb_mid + kc_mult * atr
    kc_lower = bb_mid - kc_mult * atr
    # Squeeze: BB inside KC
    squeeze = ((bb_lower > kc_lower) & (bb_upper < kc_upper)).astype(float)
    # Momentum: close position relative to midline of highest high / lowest low channel
    hh = h.rolling(kc_period).max()
    ll = l.rolling(kc_period).min()
    momentum = c - (hh + ll) / 2 - (bb_upper + bb_lower) / 2
    return squeeze, momentum
```

### Rolling VWAP + Standard Deviation (define OUTSIDE class)
```python
def calc_rolling_vwap(high, low, close, volume, period=20):
    """Rolling VWAP for 24/7 crypto (no session reset needed).
    Returns: vwap, vwap_upper (vwap + 1 stddev), vwap_lower (vwap - 1 stddev)"""
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close); v = pd.Series(volume)
    typical_price = (h + l + c) / 3
    tp_vol = typical_price * v
    cum_tp_vol = tp_vol.rolling(period).sum()
    cum_vol = v.rolling(period).sum()
    vwap = cum_tp_vol / cum_vol.clip(lower=1)
    # Rolling standard deviation of price from VWAP
    vwap_diff_sq = ((typical_price - vwap) ** 2 * v).rolling(period).sum()
    vwap_std = np.sqrt(vwap_diff_sq / cum_vol.clip(lower=1))
    vwap_upper = vwap + vwap_std
    vwap_lower = vwap - vwap_std
    return vwap, vwap_upper, vwap_lower, vwap_std
```

### Sweep Reversal Detection (define OUTSIDE class)
```python
def detect_sweep_v2(o, h, l, c, lookback=20):
    """Wick below N-bar low, close recovers above it, close in top 40% of bar, bullish candle."""
    op = pd.Series(o); hi = pd.Series(h); lo = pd.Series(l); cl = pd.Series(c)
    swing_low = lo.shift(1).rolling(lookback).min()
    wicks_below = lo < swing_low
    closes_above = cl > swing_low
    bar_range = hi - lo
    close_pct = (cl - lo) / bar_range.clip(lower=0.0001)
    strong_close = close_pct > 0.6
    bullish = cl > op
    signal = wicks_below & closes_above & strong_close & bullish
    return signal.astype(float)
```

### FVG Detection (define OUTSIDE class)
```python
def detect_bullish_fvg(high, low, close, max_age=10):
    """Bullish FVG: gap between candle[i-2].high and candle[i].low.
    Returns 1.0 when price fills back into a recent FVG zone."""
    hi = pd.Series(high); lo = pd.Series(low); cl = pd.Series(close)
    # FVG exists when 2-bars-ago high < current low (gap up)
    fvg_top = lo  # current candle low = top of gap
    fvg_bottom = hi.shift(2)  # 2-bars-ago high = bottom of gap
    has_gap = fvg_bottom < fvg_top
    # Price fills into gap: close enters the gap zone
    # We need to track recent FVGs and check if price returns
    # Simplified: check if any of last max_age bars had a gap and current price is in zone
    signal = pd.Series(0.0, index=cl.index)
    for i in range(max_age + 2, len(cl)):
        for lookback in range(2, max_age + 2):
            gap_bar = i - lookback
            if gap_bar >= 2:
                gap_top = lo.iloc[gap_bar]
                gap_bot = hi.iloc[gap_bar - 2]
                if gap_bot < gap_top:  # valid FVG
                    if gap_bot <= cl.iloc[i] <= gap_top:  # price in gap zone
                        if cl.iloc[i] > cl.iloc[i-1]:  # bullish close
                            signal.iloc[i] = 1.0
                            break
    return signal
```

### Strategy Skeleton (Batch 7+: 4h with B6-proven params)
```python
import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest

# [Include helper functions: calc_adx, calc_atr, RSI, calc_mfi, calc_tsi, etc.]

class MySidewaysStrategy(Strategy):
    # --- TUNABLE PARAMETERS (Batch 6 proven defaults for 4h) ---
    ADX_CEILING = 28       # 28 proven optimal on 4h (B4). 20 for 1h.
    ATR_STOP_MULT = 1.5    # **1.5x is sweet spot (B6).** 2.0x too wide, 1.3x too tight.
    MAX_UNITS = 2           # Expert: 2 > 3 for Sharpe
    MAX_HOLD = 10           # **10 bars = sweet spot on 4h (B6).** 25→S=0.42, 10→S=0.98.
    RSI_EXIT = 70           # THE Sharpe driver. 70 on 4h (B4 finding).
    RISK_PCT = 0.01         # **1% risk (B6 DD-first).** 2% pushes DD to limit.
    # Trail config (B6 S2 proven: 2.0/1.8/1.5x at 0/1.0/2.5R):
    TRAIL_TIGHT_R = 2.5     # R-multiple threshold for tight trail
    TRAIL_MID_R = 1.0       # R-multiple threshold for mid trail
    TRAIL_TIGHT_MULT = 1.5  # ATR multiplier at tight
    TRAIL_MID_MULT = 1.8    # ATR multiplier at mid
    TRAIL_WIDE_MULT = 2.0   # ATR multiplier at wide (default)

    def init(self):
        # Core indicators (ALL wrapped in self.I())
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)  # RSI(17) from live portfolio
        self.mfi = self.I(calc_mfi, self.data.High, self.data.Low, self.data.Close, self.data.Volume, 14)
        # Add strategy-specific indicators (TSI, shifted highs, EMA, momentum, ROC, etc.)

        # State tracking (NO self.position.entry_price -- it doesn't exist!)
        self.entry_price = None
        self.stop_price = None
        self.trail_price = None
        self.bars_held = 0
        self.units = 0

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # --- PYRAMID ENTRY (max 2 units) ---
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            # GATE 1: Bear floor (MANDATORY)
            bear_guard = self.data.Close[-1] > self.sma200[-1]
            # GATE 2: Sideways isolation (MANDATORY, ADX < 28 for 4h)
            sideways_gate = self.adx[-1] < self.ADX_CEILING

            # SIGNAL: Inverted bear pattern (multi-bar state detection OK)
            # Example: RSI recovery -- RSI > 50 now, was < 50 within 2-3 bars
            # Example: TSI improving -- TSI[-1] > TSI[-3]
            # Example: 3 green candles -- check Open/Close for bars [-1],[-2],[-3]
            inverted_signal = False  # Replace with actual bear inversion logic

            # CONFIRM: MFI > 50 or volume or structural break
            confirm = True  # Replace with actual confirmation

            if bear_guard and sideways_gate and inverted_signal and confirm:
                entry_price = self.data.Close[-1]
                stop_dist = self.ATR_STOP_MULT * atr
                raw_size = self.RISK_PCT / max(stop_dist / entry_price, 0.001)
                size = max(0.01, min(0.5, raw_size))

                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.stop_price = entry_price - stop_dist
                        self.trail_price = self.stop_price
                        self.bars_held = 0

        # --- ADAPTIVE TRAIL + SIGNAL EXITS (live portfolio style) ---
        if self.position and self.entry_price:
            self.bars_held += 1
            close = self.data.Close[-1]

            # Calculate R-multiple (same as live portfolio)
            initial_risk = self.ATR_STOP_MULT * atr
            r_mult = (close - self.entry_price) / max(initial_risk, 0.001)

            # Adaptive trail from live portfolio config
            if r_mult >= self.TRAIL_TIGHT_R:
                trail_mult = self.TRAIL_TIGHT_MULT
            elif r_mult >= self.TRAIL_MID_R:
                trail_mult = self.TRAIL_MID_MULT
            else:
                trail_mult = self.TRAIL_WIDE_MULT
            new_trail = close - trail_mult * atr
            if new_trail > self.trail_price:
                self.trail_price = new_trail

            # Break-even at 1R (standard on live portfolio)
            if r_mult >= 1.0 and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price

            # Signal exit: RSI overbought (THE Sharpe driver)
            rsi_val = self.rsi[-1]
            if rsi_val == rsi_val and rsi_val > self.RSI_EXIT:
                self.position.close()
                print(f"Devantsa: EXIT RSI>{self.RSI_EXIT} at {close:.2f}, held {self.bars_held} bars, R={r_mult:.1f}")
                self._reset_state()
                return

            # Safety: Regime change (Close < SMA200)
            if close < self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT regime change at {close:.2f}")
                self._reset_state()
                return

            # Safety: Max hold
            if self.bars_held >= self.MAX_HOLD:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {close:.2f}")
                self._reset_state()
                return

            # Trailing stop (use higher of fixed stop and trail)
            effective_stop = max(self.stop_price, self.trail_price)
            if self.data.Low[-1] <= effective_stop:
                self.position.close()
                print(f"Devantsa: EXIT stop at {close:.2f}, held {self.bars_held} bars, R={r_mult:.1f}")
                self._reset_state()
                return

    def _reset_state(self):
        self.entry_price = None
        self.stop_price = None
        self.trail_price = None
        self.units = 0
        self.bars_held = 0


if __name__ == "__main__":
    import os

    data_dir = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

    # Primary backtest on BTC-4h
    print("Running initial backtest on BTC-USD-4h...")
    data = pd.read_csv(os.path.join(data_dir, 'BTC-USD-4h.csv'))
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, MySidewaysStrategy, cash=1_000_000, commission=0.001)
    stats = bt.run()

    print("\n" + "=" * 80)
    print("BACKTEST STATISTICS")
    print("=" * 80)
    print(stats)
    print("=" * 80 + "\n")

    # Multi-data testing on all 4h CSVs
    csv_files = sorted([f for f in os.listdir(data_dir) if f.endswith('.csv') and '4h' in f])

    print("\n" + "=" * 80)
    print(f"MULTI-DATA BACKTEST - Testing on {len(csv_files)} data sources")
    print("=" * 80)

    results = []
    for csv_file in csv_files:
        try:
            test_data = pd.read_csv(os.path.join(data_dir, csv_file))
            test_data['datetime'] = pd.to_datetime(test_data['datetime'])
            test_data = test_data.set_index('datetime')
            test_data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

            bt_test = Backtest(test_data, MySidewaysStrategy, cash=1_000_000, commission=0.001)
            test_stats = bt_test.run()

            row = {
                'Data_Source': csv_file.replace('.csv', ''),
                'Return_%': float(test_stats['Return [%]']),
                'Buy_Hold_%': float(test_stats['Buy & Hold Return [%]']),
                'Max_DD_%': float(test_stats['Max. Drawdown [%]']),
                'Sharpe': float(test_stats['Sharpe Ratio']) if test_stats['Sharpe Ratio'] == test_stats['Sharpe Ratio'] else 0.0,
                'Trades': int(test_stats['# Trades']),
                'Win_Rate_%': float(test_stats['Win Rate [%]']) if test_stats['Win Rate [%]'] == test_stats['Win Rate [%]'] else 0.0,
                'Expectancy_%': float(test_stats['Expectancy [%]']) if test_stats['Expectancy [%]'] == test_stats['Expectancy [%]'] else 0.0,
            }
            results.append(row)
            print(f"  {csv_file}: Return={row['Return_%']:.2f}%, Sharpe={row['Sharpe']:.2f}, DD={row['Max_DD_%']:.2f}%, Trades={row['Trades']}, WR={row['Win_Rate_%']:.1f}%")
        except Exception as e:
            print(f"  {csv_file}: ERROR - {str(e)}")

    if results:
        results_df = pd.DataFrame(results)
        print(f"\n{'='*80}")
        print("SUMMARY")
        print(f"{'='*80}")
        print(f"  Avg Return:  {results_df['Return_%'].mean():.2f}%")
        print(f"  Avg Sharpe:  {results_df['Sharpe'].mean():.2f}")
        print(f"  Avg Max DD:  {results_df['Max_DD_%'].mean():.2f}%")
        print(f"  Avg Trades:  {results_df['Trades'].mean():.0f}")
        positive = (results_df['Return_%'] > 0).sum()
        print(f"  Positive:    {positive}/{len(results)} assets")

        print(f"\n{'='*80}")
        print("QUALIFICATION (Return>150%, Sharpe>0.8, DD>-8%, Trades>=50)")
        print(f"{'='*80}")
        for _, r in results_df.iterrows():
            ret_ok = r['Return_%'] > 150
            sharpe_ok = r['Sharpe'] > 0.8
            dd_ok = r['Max_DD_%'] > -8
            trades_ok = r['Trades'] >= 50
            status = "PASS" if (ret_ok and sharpe_ok and dd_ok and trades_ok) else "FAIL"
            flags = []
            if not ret_ok: flags.append(f"ret={r['Return_%']:.1f}%<150%")
            if not sharpe_ok: flags.append(f"sharpe={r['Sharpe']:.2f}<0.8")
            if not dd_ok: flags.append(f"dd={r['Max_DD_%']:.1f}%<-8%")
            if not trades_ok: flags.append(f"trades={int(r['Trades'])}<50")
            flag_str = f" ({', '.join(flags)})" if flags else ""
            print(f"  {r['Data_Source']}: {status}{flag_str}")
```

---

## Batch History

(Updated automatically after each /rbi-sideways invocation)

### Pre-Claude Batches (RBI Agent with Grok-4-Fast/DeepSeek)
- **Batch 1:** ADX < 25 + indicator entries = signal starvation. 6/18 zero trades. FAILED.
- **Batch 2:** RSI < 30 oversold too rare. TARGET_RETURN=100% destroyed strategies. FAILED.
- **Batch 3:** Switched to SMC. T13 ConfluentOB positive ALL 3 assets. T02 BullishGapFill 2nd. PARTIAL SUCCESS.
- **Batch 4:** Added ADX(14)<30 gate. Killed bull-riding but no all-asset winner. Grok broke complex patterns. FAILED.
- **Batch 5:** Same ideas, DeepSeek R1. A/B test for code quality comparison. FAILED.
- **Batch 6:** Claude direct backtesting of sweep reversal. Proved BTC/SOL edge but not ETH. RESEARCH.

### Claude Code Batches

#### Claude Batch 1 (2026-03-01) - Deep Analysis

**Per-asset results vs Buy & Hold:**
| Strategy | Asset | Return | B&H | Alpha | Sharpe | DD | Trades | WR |
|----------|-------|--------|-----|-------|--------|-----|--------|----|
| S1 EMABounceReversion | BTC | -7.72% | +71.9% | -79.6% | -0.95 | -9.59% | 66 | 39.4% |
| S1 EMABounceReversion | ETH | -1.74% | +65.0% | -66.7% | -0.20 | -2.44% | 59 | 40.7% |
| S1 EMABounceReversion | SOL | **+8.07%** | +2665% | -2657% | **1.05** | **-1.37%** | 53 | **67.9%** |
| S2 PercentileCompDip | BTC | -2.43% | +71.9% | -74.3% | -0.21 | -5.89% | 85 | 52.9% |
| S2 PercentileCompDip | ETH | -7.68% | +65.0% | -72.7% | -0.61 | -10.81% | 78 | 48.7% |
| S2 PercentileCompDip | SOL | -14.64% | +2665% | -2680% | -0.98 | -15.18% | 84 | 46.4% |
| S3 FVGRangeFill | BTC | -0.73% | +71.9% | -72.6% | -0.45 | -0.97% | 3 | 0.0% |
| S3 FVGRangeFill | ETH | +1.40% | +65.0% | -63.6% | 0.53 | -0.54% | 4 | 75.0% |
| S3 FVGRangeFill | SOL | +0.10% | +2665% | -2665% | 0.44 | -0.32% | 1 | 100% |

- Qualifiers: 0/3 (BTC primary) | 1/3 (SOL secondary - S1)
- **SOL S1 bull-riding analysis: NOT riding bull** (0.7% exposure, 2022 bear was best year, PF=2.49)
- **SOL S1 is genuine sideways edge** but +8.07% over 5yr is tiny for prop firm targets
- **No strategy generated positive alpha vs B&H** on any asset
- Key findings:
  - RSI exit at 65 is THE Sharpe breakthrough (+0.25 improvement)
  - Volume collapse exit is NET NEGATIVE (always remove)
  - Multi-exit architecture (SMA200/ADX/RSI/EMA50) proven essential
  - Break-even at 1R prevents profitable trades becoming losers
  - Trail widening (3.5/3.0/2.5 at 0R/2R/4R) better for sideways
  - Percentile mean reversion works on 4h NOT 1h
  - FVG/imbalance concept doesn't apply to 24/7 crypto
  - RSI mean reversion on BTC confirmed: only 3 trades possible (QuantifiedStrategies study)

#### Claude Batch 2 (2026-03-01) - Research-Backed Mean Reversion

**Per-asset results (best iteration per strategy):**
| Strategy | Asset | Return | Sharpe | DD | Trades | WR |
|----------|-------|--------|--------|-----|--------|----|
| S1 WilliamsRBounce | BTC | -2.66% | -0.52 | -4.27% | 78 | 50.0% |
| S1 WilliamsRBounce | ETH | -7.38% | -0.98 | -7.93% | 53 | 43.4% |
| S1 WilliamsRBounce | SOL | -1.20% | -0.12 | -4.71% | 62 | 58.1% |
| S2 BBKCSqueezeBreak | BTC | -8.34% | -0.78 | -9.20% | 76 | 42.1% |
| S2 BBKCSqueezeBreak | ETH | -3.32% | -0.27 | -8.97% | 54 | 38.9% |
| S2 BBKCSqueezeBreak | SOL | **+10.31%** | **0.69** | **-2.75%** | 44 | **56.8%** |
| S3 MFIAccumulationDip | BTC | -5.06% | -0.81 | -5.66% | 37 | 35.1% |
| S3 MFIAccumulationDip | ETH | -1.78% | -0.34 | -3.16% | 18 | 44.4% |
| S3 MFIAccumulationDip | SOL | **+14.17%** | **0.73** | **-3.23%** | 26 | **57.7%** |

- S1 WilliamsRBounce: FAILED (4 iters, stock-specific signal doesn't work on crypto)
- S2 BBKCSqueezeBreak: FAILED (11 iters, SOL S=0.69 close but squeeze too rare, 44 trades)
- S3 MFIAccumulationDip: FAILED (7 iters, SOL S=0.76 closest to qual but only 26 trades)
- Qualifiers: 0/3 (again)
- Key findings:
  - **MFI is the strongest sideways crypto indicator found** (only one with all 3 assets positive at base)
  - Volume-weighted indicators (MFI) > pure price indicators (RSI, WilliamsR) for crypto MR
  - BB-KC squeeze breakout is a TRAP in sideways (32.7% WR), but dip-buy in squeeze works
  - Williams %R(2) stock research doesn't transfer to 1h crypto (BTC WR=50% = random)
  - Strict MFI cross requirement essential (relaxing it kills quality from 66.7% to 28.6% WR)
  - SOL remains most responsive to sideways strategies across both batches
  - ADX 25-28 confirmed as sweet spot (22 too strict, 30 too loose)
  - 2% risk roughly doubles returns with ~0.03 Sharpe cost
  - All strategies show similar bottleneck: quality signals are too rare on 1h for 50+ trades

#### Claude Batch 3 (2026-03-01) - Expert-Informed Pure Mean Reversion

**Paradigm shift:** Expert review revealed Batches 1-2 were building breakout strategies with sideways gates.
Batch 3 applied: ADX < 20 (true sideways), 3-4 gates max, mean reversion exits (not adaptive trail),
MAX_UNITS=2, max hold 30-50 bars, fixed stops only.

**Per-asset results (best iteration per strategy):**
| Strategy | Asset | Return | Sharpe | DD | Trades | WR |
|----------|-------|--------|--------|-----|--------|----|
| S1 BollingerBandBounce | BTC | +1.4% | 0.09 | -7.9% | 63 | 57.1% |
| S1 BollingerBandBounce | ETH | -21.9% | -1.24 | -21.9% | 82 | 35.4% |
| S1 BollingerBandBounce | SOL | -19.1% | -1.05 | -20.6% | 45 | 40.6% |
| S2 RSIOversoldBounce | BTC | +7.2% | 0.37 | -9.2% | 115 | 57.0% |
| S2 RSIOversoldBounce | ETH | -13.4% | -0.67 | -14.9% | 108 | 43.0% |
| S2 RSIOversoldBounce | SOL | -19.3% | -0.60 | -26.8% | 121 | 42.0% |
| S3 VWAPReversion | BTC | -0.1% | -0.01 | -5.0% | 37 | 54.1% |
| S3 VWAPReversion | ETH | +0.6% | 0.05 | -7.0% | 36 | 61.1% |
| S3 VWAPReversion | SOL | -10.4% | -0.60 | -17.7% | 30 | 43.3% |

- S1 BollingerBandBounce: FAILED (6 iters, BB lower touch has no reliable edge on crypto)
- S2 RSIOversoldBounce: FAILED (6 iters, BTC +7.2% S=0.37 but ETH/SOL deeply negative)
- S3 VWAPReversion: FAILED (6 iters, ETH +0.6% WR=61% but only 36 trades)
- Qualifiers: 0/3
- Key findings:
  - **ADX < 20 validated as correct threshold** (ADX 22 with volume filter was worse)
  - **3-gate simplicity was key** for RSI (adding EMA50/volume REDUCED performance)
  - **Mean reversion exits (RSI>60, BB upper, VWAP) work but per-trade edge is tiny**
  - **BTC responds to RSI mean reversion** (57% WR) but NOT altcoins (opposite of B1-B2 SOL pattern)
  - **VWAP deviation on ETH has best WR (61%)** but too few trades (36 in 5yr)
  - **BB lower band touch has ZERO edge on crypto** (37-51% WR, often continuation not reversal)
  - **The expert's paradigm was correct** (simpler is better) but the UNDERLYING edge is too weak
  - **Pure mean reversion in sideways crypto produces returns near zero** (+7.2% best, 1.4% annual)
  - **Critical realization: sideways crypto mean reversion may be fundamentally unprofitable on 1h**

#### Claude Batch 4 (2026-03-02) - 4h Timeframe Pivot
- S1: MFIRecoveryDip_4h - FAILED (SOL +36.2%, S=0.90, DD -7.5%, composite **54.6** -- BEST EVER at that time)
- S2: EMABounceVolume_4h - FAILED (all 3 positive: BTC +5.6%, ETH +19.2%, SOL +15.5%, avg comp 37.7)
- S3: PercentileRSIReversion_4h - FAILED (SOL +36.5%, ETH +35.2%, but DD too high -12%/-19%)
- Qualifiers: 0/3 (on strict 150% return gate), but S1 SOL passed Sharpe/DD/Trades gates
- Key findings:
  - **4h timeframe is dramatically better** than 1h. S1 SOL S=0.90 is first to pass Sharpe 0.8.
  - **MFI on 4h is the strongest signal** (SOL +36.2%, S=0.90, all 3 positive). Validates B2 MFI finding.
  - **RSI exit 70 > 65** on 4h (bigger candles need more room to run)
  - **ADX 28** works on 4h (vs 20 on 1h)
  - **ADX>30 breakout exit hurts** (cuts winners in early trend transitions)
  - **EMA50 cross + MFI>50** = most balanced multi-asset signal (only combo all 3 positive)
  - **BB width compression filter hurts** on 4h -- same breakdown problem as 1h (B1 S2)
  - **RSI percentile** = high trade count (130) but near-random WR (48%). Shotgun vs MFI sniper.
  - Return target 150% unreachable with 2% risk. Need portfolio stacking or higher risk (which breaks DD).

#### Claude Batch 5 (2026-03-02) - Bear Inversion Batch
- S1: StructuralReclaim - FAILED (SOL +51.0%, S=0.88, DD -10.3%, 23 trades -- quality but too rare)
- S2: TSIRecoveryMFI - FAILED (BTC +33.4%, S=0.63, DD -12.5%, 106 trades -- frequency but low edge)
- S3: RecoveryAcceleration - FAILED (SOL +32.7%, **S=0.82**, **DD -7.4%**, **76 trades**, **WR=67.1%**)
- Qualifiers: 0/3 (on strict 150% return gate), but **S3 SOL passed S>0.8 + DD>-8% + Trades>=50 (3/4 gates)**
- **S3 is NEW BEST overall**: composite 52.3 at 1% risk, 59.4 at 1.5% risk
- Key findings:
  - **Bear inversions work** -- they preserve proven signal quality (S1 S=0.88, S3 S=0.82)
  - **Rarity transfers** -- bear strategies catch rare regime shifts, inversions are equally rare (S1: 23 trades)
  - **Volume entry filter is context-dependent** -- helps S3 (+0.51 Sharpe) but hurts S1 (degrades quality)
  - **RSI entry cap KILLS quality** -- best entries come at moderate RSI (60-70), not low RSI
  - **RSI>70 exit dominates all exits** -- trail type (adaptive/flat/none) is irrelevant when RSI>70 fires
  - **1% risk > 2% risk for Sharpe** when signal frequency is sufficient (76+ trades)
  - **TSI recovery + MFI = high-frequency but low-edge** combo (BTC 106 trades, S=0.63)
  - **3 green candles + mom>0 + vol>1.5x = strongest entry for SOL** (WR=67.1%, best ever)
  - **SOL-specific**: S3 is SOL-only (BTC negative, ETH near-zero). Asset-specific patterns dominate.
  - **150% return target structurally unreachable** at safe risk. 32.7% over 5yr = 5.8% annual at 1% risk.

#### Claude Batch 6 (2026-03-02) - DD-First + Signal Hybridization + Final Bear Inversions
- S1: MFIBBBounce - FAILED (SOL +15.7%, S=0.51, DD=-10.3%, 53 trades, 6 iters)
- S2: MultiExitEMABounce - FAILED (ETH +31.8%, **S=0.98**, **DD=-3.83%**, 52 trades, **comp 55.2 ALL-TIME RECORD**, 10 iters)
- S3: ExpandingGreenAccel - FAILED (ETH +3.1%, S=0.14, DD=-8.2%, 62 trades, 4 iters -- dead concept)
- Qualifiers: 0/3 (on strict 150% return gate), but **S2 ETH passes 3/4 gates (S>0.8, DD>-8%, Trades>=50)**
- Key findings:
  - **Max hold 10 on 4h is THE strongest Sharpe lever** (ETH: 25→0.42, 15→0.74, 12→0.78, **10→0.98**, 8→0.88)
  - **Stop 1.5x ATR** confirmed sweet spot (2.0x too wide S=0.67, 1.3x too tight DD worsens)
  - **EMA50 cross + vol 1.5x + RSI>50** = quality entry for ETH sideways
  - **5 reversal exits from bear = DEATH in sideways** -- only keep SMA200 structural + RSI>70
  - **EMA50 rejection exit = DEATH** -- price oscillates around EMA50 in sideways, fires on noise
  - **MFI recovery impossible on SOL 4h** (structural conflict: MFI dip = Close<SMA200, recovery = ADX>28)
  - **Shifted N-bar HIGH + ADX<28 = oxymoron** (breaking high = breakout = ADX rising)
  - **Expanding green bodies = no edge** (WR 42-51%, momentum signal contradicts ADX<28)
  - **BB lower band on ETH** has massive rare edge (S=1.13, WR=89%) but only 9 trades in 5yr
  - **All 5 invertible bear strategies now exhausted.** Need new signal families for Batch 7.

#### Claude Batch 7 (2026-03-03) - New Oscillator Families (Non-Inversion)
- S1: StochasticRecovery - FAILED (ETH +11.4%, S=0.78, DD=-1.8%, 16 trades -- quality but too rare, 4 iters)
- S2: MACDHistogramFlip - FAILED (SOL +36.1%, **S=0.87**, DD=-7.4%, 85 trades, comp 54.4, **passes 3/4 qual gates**, 7 iters)
- S3: CCIRecovery - FAILED (SOL +68.0%, **S=1.31**, DD=-5.0%, 85 trades, **comp 61.0 (updated formula)**, 8 iters)
- Qualifiers: 0/3 (on strict 150% return gate), but **S2 and S3 both pass 3/4 gates on SOL**
- Key findings:
  - **CCI(20) is the strongest oscillator for sideways crypto** -- S=1.31
  - **CCI -60/-10 with 5-bar lookback** is the sweet spot (tested -100/-50 through -50/0)
  - **MACD histogram zero-cross + EMA50** is a clean momentum recovery signal (S=0.87, 85 trades)
  - **Volume filter HURTS CCI and MACD** -- these indicators already encode deviation/momentum info
  - **Max hold 12 > 10 for CCI/MACD** (slower signals need more bars to develop than EMA50 cross)
  - **Stochastic cross is too rare on 4h crypto** (16 ETH trades/5yr with quality, loosening kills edge)
  - **1.5% risk optimal for S>1.0 strategies** -- better risk/return than 1% or 2%
  - **68% return = 13.6% annual** -- halved the gap to 150% target compared to previous best (31.8%)

#### Claude Batch 8 (2026-03-03) - Complex Signal Architectures (CCI Extensions)
- S1: CCIPriceDivergence - FAILED (SOL +2.7%, S=0.19, comp 25.6, 3 iters -- divergence dead for crypto)
- S2: DualOscillatorConfluence - FAILED (SOL +27.5%, **S=0.78**, DD=-5.1%, 48 trades, comp 42.4, 8 iters)
- S3: AdaptiveRegimeCCI - FAILED (SOL +95.6%, **S=1.42**, DD=-5.3%, 74 trades, **comp 69.3 NEW ALL-TIME RECORD**, 12 iters)
- Qualifiers: 0/3 (on strict 150% return gate), but **S3 passes 3/4 gates and sets new ALL-TIME RECORD**
- Key findings:
  - **Adaptive regime CCI beats standalone CCI** (S=1.42 vs 1.31). ATR percentile 40th splits quiet/volatile regimes.
  - **Innovation: deeper CCI in volatile markets** (-80/-15 vs -60/-10) filters noise entries, NOT looser in quiet
  - **Price-CCI divergence is dead for crypto** -- split-window approach catches false divergences on 4h
  - **Dual oscillator confluence (CCI+MACD) is quality but rare** -- ALL 3 assets positive, but only 48 trades
  - **EMA50 gate: helps DualOsc, hurts AdaptiveCCI** -- context-dependent, not universal
  - **2% risk is composite-optimal for S>1.0 adaptive CCI** (composite 69.3, vs 64.0 at 1.5%)
  - **95.6% return = 19.1% annual** -- closed gap further to 150% target (need ~1.6x more)

#### Claude Batch 9 (2026-03-03) - Entry/Exit Optimization & New Signal Families
- S1: KeltnerChannelRecovery - FAILED (SOL +6.5%, S=0.40, 7 trades, 4 iters -- KC dead for crypto)
- S2: CCICascadeEntry - FAILED (SOL +88.3%, S=1.36, 91 trades, 3 iters -- cascade hurts, converges to standalone)
- S3: AsymmetricExitCCI - FAILED (SOL +103.9%, **S=1.43**, DD=-5.3%, 73 trades, **comp 70.5 NEW ALL-TIME RECORD**, 7 iters)
- Qualifiers: 0/3 (on strict 150% return gate), but **S3 passes 3/4 gates and sets new ALL-TIME RECORD**
- Key findings:
  - **CCI velocity filter (70+ rise over 2 bars) is the biggest single-parameter improvement since adaptive regime CCI** (S=1.43->1.50, comp 70.5->71.6). Filters slow grinding recoveries lacking conviction. Also improves BTC dramatically (S=0.05->0.41).
  - **Regime-adaptive exits add genuine edge** (comp 70.5 vs 69.3). Quiet RSI>68, volatile RSI>75.
  - **KC signal family dead for crypto** -- linear ATR scaling can't capture non-linear mean reversion
  - **Cascade multi-unit is a dead end** -- no sweet spot between helpful and harmful for CCI
  - **Asymmetric risk sizing is a dead end** -- uniform 2% beats all splits (B10 S1, 4 iterations)
  - **All CCI/lookback/ADX params confirmed at optima** -- -60/-10, -80/-15, lookback 5, ADX 28 (B10 S2, 6 iterations)
  - **CCI record is saturated for additional entry gates** (B11: 3 complex gates all converge to record or are no-ops)
  - **BB compression gate is redundant with CCI** -- CCI already measures deviation from typical price (B11 S1)
  - **Swing failure gate is redundant with CCI** -- CCI recovery inherently catches swing lows (B11 S2)
  - **CCI recovery and MACD positive are opposing signals** -- no middle ground between quality and quantity (B11 S3)
  - **MACD rising is collinear with CCI velocity** -- both measure momentum improving, complete no-op (B11 S3)
  - **MACD positive is a strong multi-asset quality filter** -- BTC S=0.53 (best), ETH S=0.73 (best), WR 66.7% -- but halves trades (B11 S3)
  - **Volatile trail parameter changes have zero effect** -- exits happen via RSI before trail triggers
  - **103.9% return = 20.8% annual** -- need ~1.4x more to hit 150% target

#### Claude Batch 10 (2026-03-03) - Parameter Confirmation & Quality Filtering
- S1: AsymmetricRiskCCI - FAILED (SOL +96.1%, S=1.42, 4 iters -- uniform 2% definitively optimal)
- S2: RefinedThresholdCCI - FAILED (SOL +103.3%, S=1.41, 6 iters -- all params confirmed at optima)
- S3: MomentumQualityCCI - FAILED (SOL +104.9%, **S=1.50**, DD=-5.3%, 64 trades, **comp 71.6 NEW ALL-TIME RECORD**, 7 iters)
- Qualifiers: 0/3 (on strict 150% return gate), but **S3 passes 3/4 gates and sets new ALL-TIME RECORD**
- Key findings:
  - **CCI velocity filter is a breakthrough** (S=1.43->1.50, +5%). Requiring CCI rise 70+ points over 2 bars removes slow grinding recoveries.
  - **Uniform 2% risk is definitively optimal** -- any asymmetric split (quiet vs volatile) either hurts returns or hurts DD
  - **All CCI/lookback/ADX parameters confirmed at local optima** -- -60/-10, -80/-15, lookback 5, ADX 28 are all sweet spots
  - **CCI velocity also dramatically improves BTC** (S=0.05->0.41) by filtering low-quality signals
  - **104.9% return = 21.0% annual** -- need ~1.4x more to hit 150% target

#### Claude Batch 11 (2026-03-03) - Complex Signal Architecture (BB Compression, Swing Failure, MACD Dual)
- S1: VolCompressionCCI - FAILED (SOL +91.6%, S=1.48, 55 trades, 3 iters -- BB compression dead, converges to record)
- S2: SwingFailureCCI - FAILED (SOL +102.1%, S=1.47, 63 trades, 4 iters -- swing failure dead, converges to record)
- S3: DualMomentumCCI - FAILED (SOL +104.9%, S=1.50, 64 trades, 5 iters -- MACD rising=no-op, MACD positive=half trades)
- Qualifiers: 0/3
- Key findings:
  - **CCI record is SATURATED for additional entry gates.** Every additional filter either (a) reduces trades without beating record quality, or (b) is so weak it's a no-op.
  - **BB compression is redundant with CCI** -- CCI already measures deviation from typical price
  - **Swing failure is redundant with CCI** -- CCI recovery inherently catches swing lows
  - **CCI recovery and MACD positive are OPPOSING signals** -- CCI recovers from oversold while MACD is still bearish. No middle ground.
  - **MACD rising is collinear with CCI velocity** -- both measure momentum improving, complete no-op
  - **MACD positive dramatically improves multi-asset quality** (BTC S=0.53, ETH S=0.73, SOL WR=66.7%) but halves trade count
  - **The path forward is NOT more entry gates** -- need either new signal families, exit innovations, or portfolio-level approaches

#### Claude Batch 12 (2026-03-03) - Exit Innovations (Hybrid CCI/RSI Exit, Time-Decay Trail, Stochastic)
- S1: CCIExitCCI - FAILED (SOL +110.0%, S=1.59, 64 trades, 12 iters -- **NEW ALL-TIME RECORD** composite 73.7)
- S2: TimedDecayCCI - FAILED (SOL +115.4%, S=1.65, 64 trades, 7 iters -- **NEW ALL-TIME RECORD** composite 74.8)
- S3: StochasticRecovery - FAILED (SOL +43.0%, S=0.84, 64 trades, 5 iters -- Stochastic dead for crypto sideways)
- Qualifiers: 0/3 (return gate 150% still unmet)
- Key findings:
  - **Exit innovations are the proven path forward** -- two records in one batch from exit changes alone
  - **Hybrid CCI+RSI exit** (exit on whichever fires first) adds +0.09 Sharpe over pure RSI (1.59 vs 1.50)
  - **CCI 190/260 optimal exit thresholds** for SOL-4h (fine-grained 5-point sensitivity)
  - **Break-even at 0.8R > 1.0R** -- protects more winners, biggest single-param improvement since ATR regime split
  - **Time-decay trail > tiered trail** (marginal: 73.9 vs 73.7), but trail parameters irrelevant when signal exits dominate
  - **Stochastic fundamentally inferior to CCI** (S=0.84 vs S=1.65 at 64 trades). New entry oscillators unlikely to beat CCI.
  - **Next directions:** (1) Apply 0.8R breakeven back to S1's architecture, (2) explore non-oscillator exits (e.g., ATR-based profit target, % gain target), (3) portfolio stacking of best strategies

#### Claude Batch 13 (2026-03-03) - Exit + Hold Innovations (ATR Profit Targets, Dynamic Max Hold, TSI)
- S1: ATRProfitTargetCCI - FAILED (SOL +113.7%, S=1.70, 65 trades, 8 iters -- **NEW ALL-TIME RECORD** composite 75.6)
- S2: DynamicMaxHoldCCI - FAILED (SOL +125.0%, S=1.73, 64 trades, 6 iters -- **NEW ALL-TIME RECORD** composite 76.0)
- S3: TSIRecovery - FAILED (BTC S=0.59, 25 trades -- BTC-specific only, fails ETH/SOL)
- Qualifiers: 0/3 (return gate 150% still unmet)
- Key findings:
  - **Dynamic max hold is biggest single-innovation gain (+0.08 Sharpe):** extend winners 18/20 bars if R>0.3, cut losers at bar 10 if R<=0
  - **ATR profit targets complement CCI/RSI (+0.05 Sharpe):** exit at 1.5x/2.5x current ATR, catches ~5-10% of trades where price reaches target before signals fire
  - **TSI(25,13) BTC-specific:** S=0.59, DD=-3.3%, 25 trades, WR=60%. Best non-CCI BTC result but too rare for standalone. Fails ETH/SOL.
  - **Pure ATR targets without CCI/RSI = worse (S=1.48):** hybrid needed
  - Entry (CCI) still saturated. All gains from exit/hold innovations.

#### Claude Batch 14 (2026-03-03) - Combined Innovations + Partial Profit Taking
- S1: CombinedExitCCI - FAILED (SOL +121.8%, S=1.76, 65 trades, 4 iters -- **NEW ALL-TIME RECORD** composite 76.4)
- S2: PartialProfitCCI - FAILED (SOL +128.1%, S=1.75, 82 trades, 7 iters -- **NEW ALL-TIME RECORD** composite 76.9)
- S3: ProportionalExitCCI - FAILED (SOL +123.0%, S=1.66, 64 trades, 3 iters -- proportional CCI exit dead)
- Qualifiers: 0/3 (return gate 150% still unmet)
- Key findings:
  - **Partial profit taking is a new proven technique:** close 70% at 2.5R profit, trail remaining 30% with extended hold. Locks in profit, boosts WR from 67.2% to 74.4%, SQN from 5.0 to 6.03.
  - **Combining B13 innovations (S1):** ATR targets + dynamic hold together give S=1.76 (highest pure Sharpe) but return drops to 121.8% (ATR targets exit some winners before dynamic hold extends them). Net effect: +0.03 Sharpe vs B13 S2 record.
  - **Proportional CCI exit is DEAD:** scaling CCI exit by entry depth hurts because deep entries get too-high thresholds, missing CCI exits entirely and falling to inferior trail/max hold exits. Fixed 190/260 already optimal.
  - **Partial portion sweep:** 0.7 > 0.5 > 0.6 > 0.3 (for 2.5R threshold). Higher portion = more profit locked = better composite via WR/consistency.
  - **PARTIAL_R sweet spot = 2.5R:** 1.0R too aggressive (kills return), 3.0R too conservative (barely fires)
  - **exclusive_orders=False is safe** with our entry guard (returns early when position.is_long). No double-position issues.

#### Claude Batch 15 (2026-03-03) - Advanced Partial Profit Architectures
- S1: TripleInnovationCCI - FAILED (SOL +118.9%, S=1.78, 89 trades, 4 iters -- **NEW ALL-TIME RECORD** composite 77.6)
- S2: TwoStagePartialCCI - FAILED (SOL +118.3%, S=1.79, 117 trades, 2 iters -- **NEW ALL-TIME RECORD** composite 78.3)
- S3: RegimePartialCCI - FAILED (SOL +123.6%, S=1.77, 110 trades, 3 iters -- regime-adaptive partial dead)
- Qualifiers: 0/3 (return gate 150% still unmet)
- Key findings:
  - **Two-stage partial is the new best architecture:** 40% at 1.5R, 50% of remaining at 2.5R, trail final 30%. Highest-ever Sharpe (1.79), WR (82.0%), and composite (78.3). Stage 1 locks in early profit, stage 2 captures extensions, remainder trails for runners.
  - **Full stack synergy (S1):** Partial (2.0R) + ATR targets + dynamic hold together give S=1.78 and SQN=6.24. Optimal PARTIAL_R drops to 2.0 (from 2.5) because ATR targets handle early exits. ATR targets clean up trades before partial fires.
  - **Regime-adaptive partial is DEAD (S3):** R-multiples already divide by ATR (=stop distance), making them inherently regime-normalized. Adding regime-specific partial R-thresholds double-counts the regime effect. All variants converge toward fixed thresholds.
  - **Return vs Sharpe tradeoff:** B15 strategies sacrifice return (118% vs 128%) for higher Sharpe/WR/consistency. This is net positive for composite score but widens the gap to 150% return target.
  - **Trade count inflation note:** 117 trades from ~64 entries. Each partial close counted as separate trade. WR=82% inflated by guaranteed-profitable partial closes.

#### Claude Batch 16 (2026-03-03) - Three-Stage Cascade + Exit Innovations
- S1: ThreeStageCascadeCCI - FAILED (SOL +123.4%, S=1.81, 125 trades, 4 iters -- **NEW ALL-TIME RECORD** composite 78.8)
- S2: MomentumPeakExitCCI - FAILED (SOL +116.3%, S=1.76, 117 trades, 2 iters -- CCI peak detection doesn't help SOL)
- S3: QuickRecycleCCI - FAILED (SOL +118.4%, S=1.78, 119 trades, 2 iters -- recycle entry concept dead)
- Qualifiers: 0/3 (return gate 150% still unmet)
- Key findings:
  - **Three-stage partial is the new best architecture:** 35% at 1.5R, 40%rem at 2.5R, 50%rem at 3.5R, trail final ~20%. S=1.81 is highest-ever Sharpe, composite 78.8 is highest-ever. Third stage at 3.5R captures extra profit on the ~8 strongest trades per 5 years. Stage 3 R-threshold (3.0-4.0) barely matters -- it's about having the stage at all.
  - **CCI peak detection helps BTC/ETH but not SOL:** BTC S=0.10, ETH S=0.17 (both best-ever) but SOL S=1.76 (below record). CCI spikes are 1-2 bars above threshold in crypto -- too short for peak detection to capture meaningful extra movement.
  - **Quick recycle entry is dead:** CCI oscillation cycles are 15-40 bars long. After a CCI exit, CCI rarely dips below -10 within 15 bars. The velocity filter (70+ delta) prevents any fast re-entry. At most 2 extra trades in 5 years.
  - **Return recovering:** 123.4% is best return since B14's 128.1%, while maintaining highest Sharpe. Three-stage captures more profit than two-stage without sacrificing consistency.

#### Claude Batch 17 (2026-03-03) - Trade Management Refinements
- S1: RatchetFloorCCI - FAILED (SOL +123.4%, S=1.81, 125 trades, 4 iters -- concept dead, trail ratchet dominates)
- S2: TighterPostPartialTrailCCI - FAILED (SOL +123.6%, S=1.81, 125 trades, 4 iters -- trail/CCI exit mods are no-ops)
- S3: GranularLoserCutCCI - FAILED (SOL +124.5%, S=1.83, 125 trades, 7 iters -- **NEW ALL-TIME RECORD** composite 79.2)
- Qualifiers: 0/3 (return gate 150% still unmet)
- Key findings:
  - **Granular loser cut is PROVEN:** Cut deeply underwater trades (R<-0.9) at bar 7 instead of waiting to bar 10. Saves 3 bars of losing exposure on the worst 1-2 trades/year. Improves Sharpe 1.81->1.83 and DD -4.34%->-3.88%.
  - **Ratcheting profit floor is dead:** Time-decay trail already ratchets upward via max(). By the time partials fire, trail_stop is above any reasonable profit floor. Aggressive floors cause premature exits.
  - **Post-partial trail/CCI exit mods are dead:** Trail_start adjustments and CCI exit threshold changes after partials have zero or negative effect. The trail ratchet mechanism and multi-exit architecture make these modifications redundant.
  - **Bar 7 is the sweet spot for deep loser cuts:** Bar 6 is too early (some R=-0.9 trades recover), bar 8 is too late (barely saves time vs bar 10).

#### Claude Batch 18-22 (2026-03-03) - Portfolio Variants, Risk Management, Multi-Timeframe
- See detailed batch_log.md for full results (B18-B22)
- Key records: B19 (high-return amplification), B20 (smart risk), B21 (CCI(60) filter = Record #15)
- B22: CCI(60) exploitation (slope dead, amplified variant S=1.81/+216.9%, exit converges)

### Claude Batch 43 (2026-03-13) -- Alternative Data: Funding/OI/LS Ratio
- S1-S3 x3 iterations (9 configs total): ALL FAIL, best S=0.44 (BTC OISurge, 22 trades)
- Qualifiers: 0/9
- Key findings:
  - **Funding/OI/LS ratio are NOT contrarian on 4h crypto.** Negative funding z-score is ANTI-PREDICTIVE (WR 26-35%). When shorts pile on, they're usually RIGHT. These are trend-confirming signals, not mean-reversion signals on 4h.
  - OI surge at support is the only mild positive (BTC S=0.44, PF=1.53) but too few trades (22).
  - SOL L/S ratio is heavily long-biased (mean 2.95). "Crowded shorts" almost never occur on SOL.
  - **Alt data microstructure signals may work on 15m-1h (liquidation cascade timeframe) but are DEAD on 4h.** Information decays over multi-hour horizons.
  - Data downloaded and stored at `RBI_AltData/data/` for future use (funding 5K+ rows, OI 10K+ rows, LS 10K+ rows per asset).

### Claude Batch 42 (2026-03-11) -- Regime Detection (Path B)
- S1: AutocorrRegime (relaxed ADX 35 + autocorrelation) - FAIL (+151.3%, S=1.96, 183 trades)
- S2: VRatioRegime (relaxed ADX 35 + variance ratio) - FAIL (+142.5%, S=1.90, 190 trades)
- S3: TriRegime (3-regime risk scaling) - FAIL (+90.4%, S=1.98, 197 trades)
- Qualifiers: 0/3
- Key findings:
  - **ADX<28 is OPTIMAL and UNFIXABLE.** Three statistical regime filters all fail to selectively improve the ADX 28-35 zone. Quality drop is structural.
  - ADX 28-35 adds 24-38 trades at WR 77-80% (vs 81.1% base). Not bad but not good enough to boost Sharpe.
  - Risk scaling (S3) can improve DD to -2.7% (best ever) but at the cost of return (90.4% vs 138.2%).
  - **ALL 3 PATHS EXHAUSTED:** ML (B40 DEAD), New Assets (B41 DEAD), Regime Detection (B42 DEAD). S=1.97 is the ceiling for OHLCV-only data.

### Claude Batch 41 (2026-03-11) -- New Data/Assets (Path C)
- S1: NewAssetsCCI (record 4-signal arch on AVAX/LINK/DOT/DOGE) - DEAD (best new asset DOT/DOGE S=0.60, 3x below SOL)
- Qualifiers: 0/1 (skipped S2/S3 — impossible to optimize from S=0.60 to S=2.0)
- Key findings:
  - **New asset expansion DEAD.** SOL dominates by 3x: DOT S=0.60, DOGE S=0.60, BTC S=0.19, LINK S=0.12, ETH S=0.08, AVAX S=-0.40.
  - SOL has unique CCI recovery dynamics (deep oversold dips + fast V-bounces) absent in other assets.
  - AVAX worst (S=-0.40, WR=57.5%) — too many whipsaws, stops triggered frequently.
  - Downloaded 11,373 candles per asset via CCXT/Binance (Jan 2021 - Mar 2026).

### Claude Batch 40 (2026-03-11) -- ML-Enhanced Entry (Path A)
- S1: MLEntrySignal (XGBoost as 5th signal) - FAIL (105.2%, S=1.76, 210 trades -- ML added 51 bad trades, dilution)
- S2: MLVetoGate (block entries ML_prob<0.45) - NEAR NO-OP (139.0%, S=1.97, 158 trades -- 1 loser removed)
- S3: MLAggressiveVeto (block entries ML_prob<0.50) - FRAGILE (142.6%, S=2.02, 156 trades -- 3 losers removed, cliff at 0.52)
- Qualifiers: 0/3 (S3 is technically S=2.02 but not production-viable due to threshold fragility)
- Key findings:
  - **ML on OHLCV features is DEAD for SOL-4h CCI architecture.** Walk-forward OOS accuracy 55.6% (vs 57.6% base rate). XGBoost on 27 features barely beats random.
  - **Feature importance flat (all 4.3-4.7%):** slow_cci, wr_min5, vol_5, vol_20, cci_20, adx_14 all equally important. No hidden dominant feature. Confirms existing oscillators already capture all predictable OHLCV structure.
  - **ML correctly identifies 3 extreme losers** (ML_prob<0.50) out of ~30 total losers. Probability of all 3 being losers by chance: <1%. Model IS useful at the extreme tail.
  - **CLIFF at 0.52:** 48 trades cluster at ML_prob 0.50-0.52 (model uncertainty). Veto at 0.52 removes 48 trades (too many winners), S crashes to 1.78. Optimal window 0.48-0.50 is too narrow for production.
  - **Installed scikit-learn, xgboost, scipy in tflow conda env.**
  - Veto sweep: 0.00→S=1.97 | 0.45→S=1.97 | 0.48→S=2.00 | 0.50→**S=2.02** | 0.52→S=1.78 | 0.55→S=1.70

### Claude Batch 37 (2026-03-10) -- Academic-Inspired Innovations
- S1: SemivarianceQualityFilter - FAILED (107.8%, S=1.95, DD=-2.9% BEST EVER but return sacrificed)
- S2: DrawdownScaledRisk - FAILED (147.2%, S=1.91, DD=-4.4% -- asymmetric reversion confirmed but DD cost)
- S3: ReverseSemivarianceEntry - FAILED (123.3%, S=1.86 -- semivar flip dead signal)
- Qualifiers: 0/3
- Key finding: Semivariance quality gate gives best DD (-2.9%) but CCI recovery timing misaligns with semivar ratio. Drawdown-scaled risk works for return but DD tradeoff is Sharpe-negative. Academic concepts don't directly improve the CCI architecture.

#### Claude Batch 36 (2026-03-10)
- S1: DepthFilteredCyber - FAILED (+136.1%, S=1.94) -- depth+vel filter optimal at -0.8/0.3, best 5-signal result
- S2: WRConfirmedCyber - FAILED (+124.6%, S=1.85) -- WR gate inferior to depth filter
- S3: LowerRiskCyber - FAILED (+127.5%, S=1.89) -- risk reduction marginal
- Qualifiers: 0/3
- Key finding: Depth+velocity filter improved Cyber from S=1.88->1.94. Optimal: depth<-0.8, vel>0.3. 5-signal filtered is competitive (S=1.94) but 0.03 below 4-signal record (S=1.97). Cyber contributes ~16 clean trades when filtered.

#### Claude Batch 35 (2026-03-10)
- S1: CyberCyclePortfolio - FAILED (+128.8%, S=1.88) -- 5th portfolio signal dilutive
- S2: PriceCCIDivergence - FAILED (+13.2%, S=0.53) -- divergence dead on crypto
- S3: EnsembleCCIWR - FAILED (+108.3%, S=1.85) -- WR=85.0% highest WR ever but too few trades
- Qualifiers: 0/3
- Key finding: 5th portfolio signal dilutive (4 signals is saturation). WR quality gate yields WR=85.0% at S=1.85. Price-CCI divergence confirmed dead (B8+B35).

#### Claude Batch 34 (2026-03-10) - Ehlers DSP & Statistical Regime Detection
- S1: EhlersFisherRecovery - FAILED (SOL S=0.22, +5.4%, 46 trades -- Fisher too rare/weak on 4h crypto)
- S2: HurstRegimeFilter - FAILED (SOL S=1.13, +33.2%, 55 trades -- ETH S=0.94 best ever! But SOL 65% trades removed)
- S3: EhlersCyberCycleEntry - FAILED (SOL S=0.95, +60.5%, DD=-12.4% -- best non-CCI signal, 148 trades)
- Qualifiers: 0/3
- Key findings:
  - **Ehlers Fisher dead on 4h crypto.** Lacks multi-bar depth/velocity detection.
  - **Hurst<0.50 helps ETH dramatically (S=0.94)** but removes 65% of SOL trades indiscriminately.
  - **Cyber Cycle is the best non-CCI entry (S=0.95, 148 trades).** Tighter stops HURT cycle entries.
  - **DSP indicators fundamentally weaker than CCI** for crypto 4h mean reversion.

#### Claude Batch 33 (2026-03-10) - SMC Price Structure Entries (Liquidity Sweep, FVG, BOS Pullback)
- S1: LiquiditySweepReversal - FAILED (SOL S=0.29, +6.8%, 33 trades -- too few, weak signal)
- S2: FairValueGapFill - FAILED (SOL S=0.73, +28.4%, DD=-13.7% -- decent trades but no edge)
- S3: BOSOrderBlockPullback - FAILED (SOL S=0.76, +41.5%, DD=-11.6% -- best SMC but still far below CCI)
- Qualifiers: 0/3
- Key findings:
  - **SMC price structure patterns are fundamentally inferior to CCI oscillator entries on crypto 4h.** Best SMC (BOS pullback) S=0.76 vs CCI S=1.97 -- 60% weaker.
  - **Liquidity sweeps too rare on 4h crypto** (33 trades in 5yr vs CCI 125). Need 5m-15m for sufficient sweeps.
  - **FVGs don't exist in 24/7 crypto** in the traditional sense (no overnight gaps). Impulse candle gaps are noise.
  - **BOS pullback best of three** (146 trades, S=0.76) but drawdowns 3x worse than CCI (-11.6% vs -3.9%).
  - **All three SMC patterns fail on BTC/ETH** (negative returns). SOL-only edge, and weak even there.
  - SMC patterns need tick/order flow data to work properly. Pure OHLCV is insufficient.

#### Claude Batch 32 (2026-03-10) - Hidden Parameter Frontier (Indicator Periods & Windows)
- S1: CCIPeriodSweep - FAILED (CCI(20) optimal, sharp peak, CCI(17)=1.72, CCI(22)=1.77)
- S2: DetectionWindowSweep - FAILED (LB=5/VB=2 optimal, all 14 other combos worse)
- S3: RegimeBoundarySweep - FAILED (ADX=28/PCTILE=45 marginal +0.017 Sharpe, noise)
- Qualifiers: 0/3
- Key findings:
  - **All record parameters validated as optimal across 40 sweep combos.** CCI(20), LB=5, VB=2, ADX<28, PCTILE=40 -- no hidden parameter headroom.
  - **CCI(20) is a clear peak** for crypto 4h. Standard default was correct.
  - **ADX=28 was the right call since B4** despite 28 batches of architecture changes.
  - PCTILE=45 is within noise of 40 (+0.017 Sharpe), not worth changing.

#### Claude Batch 31 (2026-03-10) - Micro-Optimization (BTC Filter, Quality Risk, Confirmation Delay)
- S1: BTCStabilityFilter - FAILED (SOL +100.1%, S=1.81, 139 trades -- BTC CCI filter blocks good trades)
- S2: QualityScaledPortfolio - FAILED (SOL +165.7%, S=1.87, 159 trades -- quality scaling = amplification)
- S3: ConfirmationDelay - FAILED (SOL +57.8%, S=1.21, 128 trades -- delay kills mean reversion timing)
- Qualifiers: 0/3
- Key findings:
  - **BTC stability filter is dead.** SOL recoveries work regardless of BTC state. Filter at -50 still loses 20 trades.
  - **Quality-scaled risk = amplification.** Same trades, higher avg risk -> more return but worse Sharpe/DD.
  - **Entry confirmation delay is fatal for mean reversion.** Best CCI trades spike immediately; delaying 1 bar means entering 3-5% higher. WR drops 81->73%.
  - **The record architecture is fully optimized.** Entry, exit, risk, timing all saturated after 31 batches.

#### Claude Batch 29 (2026-03-10) - CROSS-ASSET BTC SIGNAL (NEW RECORD #17!)
- S1: CMORecoveryPortfolio - FAILED (CMO adds ZERO trades, collinear with CCI/WR/ROC)
- S2: CrossAssetBTCSignal - **RECORD #17** (SOL +138.2%, S=1.97, DD=-3.9%, 159 trades, WR=81.1%, 6 iters)
- S3: LongCycleCCIPortfolio - FAILED (CCI(48) converges to record at tight thresholds)
- Qualifiers: 1/3
- Key findings:
  - **BTC cross-asset CCI recovery is the first new signal dimension since multi-signal portfolio (B24)**
  - **BTC_CCI_OVERSOLD=-100 with velocity=120** filters to only deep BTC panic recoveries that predict SOL upside
  - **CMO is collinear** with CCI/WR/ROC on crypto 4h (all measure similar oversold recovery moments)
  - **CCI(48) on 4h cannot replicate daily CCI edge** (smooths same oscillations, not different ones)
  - **Cross-asset correlation is a genuine new signal family** (different information source than same-asset oscillators)

#### Claude Batch 27 (2026-03-04) - DAILY TIMEFRAME CCI (S=1.22 on daily SOL!)
- S1: DailyCCIRecovery - CCI(20) port to daily (SOL +13.3%, S=0.60, 23 trades, 12 iters -- weak, 4-week cycle too slow)
- S2: FastCycleDailyCCI - **DISCOVERY** (SOL +35.9%, S=1.22, DD=-3.9%, 36 trades, WR=86.1%, 12 iters -- CCI(10) 2-week cycle)
- S3: LongCycleDailyCCI - CCI period sweep (confirmed CCI(10) peak, SMA200+CCI(20) too restrictive, 4 iters)
- Qualifiers: 0/3 (S=1.22 is best daily result, but not 4h quality record)
- Key findings:
  - **CCI(10) = 2-week cycles is optimal daily period.** Sharp peak: CCI(8)=1.17, CCI(10)=1.22, CCI(12)=0.94, CCI(14)=0.67, CCI(20)=0.52
  - **Daily needs shallower oversold** (-45/-65 vs -60/-80 on 4h), **wider exits** (RSI 75/80, CCI 220/290)
  - **Multi-signal WR/ROC doesn't add trades on daily** (signals overlap at this timescale)
  - **BTC S=0.68 on daily** (moderate), ETH dead (S=0.18). SOL-only edge persists.
  - **36 daily trades on DIFFERENT days than 147 4h trades.** True timeframe diversification.

#### Claude Batch 26 (2026-03-04) - FIRST SHORT STRATEGIES (BTC edge found)
- S1: AsymmetricShortCCI - DISCOVERY (BTC below SMA200: +18.5%, S=0.67, DD=-9.0%, 166 trades, WR=67.5%, 6 iters)
- S2: SymmetricShortCCI - FAILED (all assets negative above SMA200)
- S3: AggressiveDropCCI - FAILED (CCI-only relaxed entry, all assets negative)
- Qualifiers: 0/3 (S=0.67 is not a quality record, but first SHORT edge ever found)
- Key findings:
  - **SHORT above SMA200 is DEAD on ALL assets** -- uptrend gravity dominates
  - **SHORT below SMA200 works for BTC** -- S=0.67, 166 trades, 67.5% WR. BTC grinds down consistently (low beta)
  - **Asymmetry critical:** symmetric params S=0.14, asymmetric S=0.67. Shorter hold/tighter targets/tighter trail proven.
  - **CCI(60) HURTS shorts** (S drops 0.67→0.47). In downtrends, CCI(60) positive during relief rallies.
  - **SOL/ETH shorts DEAD** in all configurations. SOL recovery bounces kill shorts.
  - **Portfolio complement:** Long SOL above SMA200 + Short BTC below SMA200 = zero timing overlap, true diversification.

#### Claude Batch 25 (2026-03-04) - Win Rate & Return Push
- S1: AmplifiedMultiSignalCCI - AMPLIFICATION (SOL +208.8%, S=1.87, DD=-4.9%, 147 trades, 3 iters -- best 200%+ multi-signal)
- S2: QuietSecondarySignalsCCI - FAILED (SOL +122.8%, S=1.82, 128 trades, 1 iter -- quiet-only loses too many trades)
- S3: WRMomentumFilterCCI - FAILED (SOL +131.2%, S=1.90, 142 trades, 3 iters -- WR velocity dead)
- Qualifiers: 0/3 (no Sharpe record; S1 is amplification variant)
- Key findings:
  - **Multi-signal amplification beats CCI-only amplification:** S=1.87/+208.8% vs S=1.81/+217% (same return range, better Sharpe)
  - **WR improvement approaches exhausted:** Quiet-only, velocity filter both dead. 81.6% WR is natural floor for 3-signal mix.
  - Updated amplification curve: 2%/1.5x/0.5→S=1.92/+135% | 2.2%/1.3x/0.7→S=1.87/+209% | 2.5%/1.3x/0.7→S=1.84/+233%

#### Claude Batch 24 (2026-03-04) - Validation, Portfolio & Robustness
- S1: WalkForwardCCI - VALIDATION (Train S=1.95, Test S=1.66, ratio=85% => ROBUST. Edge is real.)
- S2: MultiSignalTieredCCI - **RECORD #16** (SOL +135.3%, S=1.92, DD=-3.88%, 147 trades, WR=81.6%, 5 iters)
- S3: CooldownCCI - FAILED (SOL +120.7%, S=1.85, 120 trades, 2 iters -- cooldown removes good re-entries)
- Qualifiers: 1/3 (NEW RECORD!)
- Key findings:
  - **Walk-forward validates:** 85% OOS Sharpe retention proves edge is not overfit
  - **Multi-signal portfolio works:** CCI(2%) + WR(1%) + ROC(0.5%) = +25 trades, +8% return, +0.05 Sharpe
  - **CCI(60) helps ALL signals in portfolio:** Unlike standalone (B23), portfolio-context WR benefits from CCI(60)
  - **Re-entry cooldown dead:** Both symmetric and loss-only versions worse than record
  - **Signal tiering is key:** Quality-proportional risk sizing (2%/1%/0.5%) better than equal risk

#### Claude Batch 23 (2026-03-03) - Cross-Signal & Quality Filters
- S1: WilliamsRSlowCCI - FAILED (SOL +60.2%, S=1.32, 91 trades, 2 iters -- CCI(60) HURTS Williams %R)
- S2: DualSlowFilterCCI - FAILED (SOL +121.7%, S=1.878, 121 trades, 5 iters -- cosmetic +0.008 Sharpe, -5.5% return)
- S3: CandleQualityCCI - FAILED (SOL +98.6%, S=1.71, 101 trades, 4 iters -- candle quality redundant with CCI)
- Qualifiers: 0/3
- Key findings:
  - **CCI(60) is entry-signal-specific:** Does NOT transfer to Williams %R. The daily CCI context is only useful when the 4h entry itself is CCI-based.
  - **Dual slow filters (CCI+RSI) don't compound:** RSI(60) floor 45 filters 1 losing trade for cosmetic Sharpe gain (+0.008) but loses 5.5% return. CCI(60) already captures all relevant daily-scale information.
  - **Entry candle quality is dead:** CCI recovery + velocity filter already ensures strong recovery candles. Explicit candle quality check is redundant.
  - **The record's entry gate stack is essentially optimal.** After 23 batches, no additional entry filter has beaten the combination: SMA200 + ADX<28 + CCI oversold/recovery + velocity + CCI(60).

---

## Research Sources (Batch 2 Strategy Design)

**Williams %R mean reversion:**
- QuantifiedStrategies: Williams %R(2) on SPY: CAGR 11.9%, PF 2.2, 598 trades, risk-adj return 52%
- Outperforms RSI(2) on same data (11.9% vs 7.3% CAGR)
- Multi-indicator filter on QQQ: Sharpe 2.9, 78% WR, PF 3.2, 251 trades
- Key: period=2 is optimal, entry at -90/-95, exit on close > prev high or %R > -20/-30

**BB-KC Squeeze:**
- Superalgos study: beat BTC B&H (87.65% vs 61%) with indicator confirmation + multi-TF
- PyQuantLab: 243 parameter combos optimized, Sharpe > 1.0 achievable
- Settings for crypto 1h: BB(20,2.0-2.5), KC(20,1.5-2.0), momentum histogram for direction

**MFI (Money Flow Index):**
- LiberatedStockTrader: 23,524 trades tested, total return 1690% vs 881% B&H over 26 years
- Short lookback period is best. 43% chance of beating B&H per trade but compounding works.
- Volume-weighted RSI = captures institutional accumulation that pure price misses.

**TSI mean reversion (SSRN paper):**
- Resilient across market phases including bear periods (1996-2022 SPY/QQQ)
- Avg holding period ~5 days, signal line crossover outperformed SPY by 55%
- Higher timeframe reduces false signals.

**Bitcoin-specific RSI finding:**
- QuantifiedStrategies: RSI mean reversion (buy < 30, sell > 80) on BTC = ONLY 3 trades. Useless.
- RSI momentum (buy > 50, sell < 50) works better on BTC. Mean reversion needs different indicators.
- Connors RSI(3,2,100) with %R(2) component may work where pure RSI fails.

**QuantPedia Bitcoin study (2015-2024):**
- 10-day max rule (trend following) beats mean reversion on BTC
- Mean reversion "yielded low or even negative returns" during bear periods
- Confirms: BTC is hard for mean reversion. SOL/ETH may be better targets.

---

## Liquidation Data Integration (FUTURE)

**Status: NOT ACTIVE**
**Requirement:** 90+ days of data (currently ~50 days, started Jan 11, 2026)
**Target activation:** Mid-April 2026

**Data location:** `C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\liquidation_collector\data\`
**Assets:** BTCUSDT, ETHUSDT, SOLUSDT (Binance Futures)
**Format:** tick-level CSV with timestamp_ms, symbol, side (BUY/SELL), price, quantity, value_usd
**Total events:** ~188K across 50 days

**Planned integration:**
- Aggregate ticks to 1h bars: liq_sell_usd (longs liquidated), liq_buy_usd (shorts liquidated)
- Compute liq_net (positive = short squeeze), liq_zscore (normalized spike)
- Use as additional entry confirmation: e.g., high sell liquidations near sweep low = exhaustion signal
- Will need separate data merge step before backtesting (liq data only covers recent period)
