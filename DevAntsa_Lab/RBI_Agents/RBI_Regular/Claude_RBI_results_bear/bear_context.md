# Bear SHORT Strategy Context (Evolving Knowledge Base)

**Last updated:** 2026-03-13
**Batches completed:** 27 + 2 alt-data batches
**Current record:** BE19_S1_ExitMicroTune on ETH-4h: S=2.15, +81.2%, DD=-4.12%, 334 trades, WR=77.2%, comp 96.1 [RECORD #10]
**SOL bear record:** BE20_S1_BCDExitTune on SOL-4h: S=1.416, +50.14%, DD=-3.94%, 227 trades, WR=68.7%, comp 82.2

---

## Current Focus

B14 was a breakthrough SOL batch. 3-signal portfolio with entry-specific exits pushed SOL from comp 75.2 to 79.6 (+4.4). Key innovation: exit architecture is QUALITY-STRATIFIED (high-quality entries get room, medium-quality entries get locked in quickly). Risk sweep found TSI Decay should get less risk (0.5% not 1.0%) and ExpandingBody deserves more (2.0%).

### PRODUCTION BEAR PORTFOLIO (3 strategies)
1. **ETH 4h: ExitMicroTune** -- S=2.15, comp 96.1, 334 trades. Walk-forward 3/3 ROBUST (112/100/91%). 4-signal portfolio + micro-tuned exits (TRAIL_QS=1.3, TRAIL_VS=1.8, VOL_ATR=2.3, HOLD_Q=11, P1_PCT=0.60). **B19 pushed Sharpe to 2.15, DD to -4.12%! Record #10.**
2. **BTC 4h: PanicSweepOpt** -- S=1.169, comp 74.2, 88 trades. Walk-forward 3/3 ROBUST (85%/112%/100%). PanicCascade entry + sweep-optimized exits (STOP=1.5, BE=1.2, ATQ=1.0).
3. **SOL 4h: BCDExitTune** -- S=1.416, comp 82.2, 227 trades. Walk-forward 3/3 ROBUST (149/131/116%). 4-signal portfolio with B20 BCD exit optimization: P1_PCT 0.70, P2_PCT 0.60, BE_BCD 0.20, HOLD_Q 11, trail tightened (QS 1.0, VS 1.1), ATR_TARGET 2.3. **B20 improved SOL from comp 80.4 to 82.2 (+1.8).**

### KEY FINDING: Exit architecture is QUALITY-STRATIFIED (B14 DISCOVERY)
- **"Universal" SOL exits are NOT truly universal** (B14 S1 proved this).
- EmaRejection (high quality, WR=74.5%, 51 trades) needs B12 params: STOP=1.5, BE=0.6, P1R=1.2, hold 12/11, trail 1.8/2.0, single loser bar5/-0.5
- TSI Decay + ExpandingBody (medium quality, WR=68-75%) need tighter params: STOP=1.3, BE=0.15, P1R=0.6, hold 10/9, trail 1.1/1.3, three-tier loser bar2/5/6
- High-quality entries: give room to develop (wider stop, later BE, later first partial)
- Medium-quality entries: lock in quickly (tighter stop, earlier BE, earlier partials, aggressive trail)
- **This principle likely applies across all assets, not just SOL**

### KEY FINDING: Risk allocation is signal-quality dependent (B14 S3)
- TSI Decay (lowest WR 68%, most trades 130) should get LESS risk: 0.5% not 1.0%
- ExpandingBody (WR 75.3%, 41 trades) deserves same risk as EmaRejection: 2.0%
- POS_CAP=0.5 dominates over 0.7 for ALL bear shorts (unlike bull/sideways where 0.7 helped)

### B15 FINDINGS: New entry concepts discovered
- **RSI Failure Swing = genuine ETH entry concept** -- comp 82.4, S=1.38, 171 trades, WF 3/3 ROBUST (111/124/110%). Fires on RSI structure (lower peaks), different from AccelBreakdown+LowerHigh+MFI. **Volume 1.5x optimal (2.0x KILLED WF).** First entry where 2.0x volume is NOT optimal. ETH exits (trail 1.5/2.0, partials 0.3/1.2/2.0, BE 1.2R) are correct for this signal.
- **MicroBreakdown = viable 4th SOL signal** -- comp 54.8, S=0.84, 41 trades, WF 3/3 ROBUST. EMA(12) micro-structure breakdown + ADX>20 + RSI<45. Different candles from existing 3 signals. Low composite but could add value at 0.5-1.0% risk.
- **Bounce Fade is DEAD** -- RSI "was recently overbought" has zero discriminative power on all assets.
- **BTC new entries are DEAD** -- Bounce Fade killed. BTC short opportunity set is fundamentally limited to PanicCascade.

### B16 FINDINGS: 4-signal portfolios for ETH and SOL
- **ETH 4-signal portfolio = NEW RECORD #6** -- comp 90.1 (+3.7 over SweepRecord). RSI Failure Swing added 81 non-overlapping trades (366 total). PARTIAL1_R 0.2 (from 0.3) improved lock-in. Walk-forward dramatically improved (119/96/93% vs 102/72/71%). Equal risk 0.012 per signal is optimal (quality-stratified risk doesn't help composite due to return cap).
- **SOL 4-signal portfolio = marginal improvement** -- comp 80.4 (+0.8 over TripleRiskSweep). MicroBreakdown added only 8 non-overlapping trades (230 total). Most MicroBreakdown trades overlap with existing 3 signals. Walk-forward improved (142/131/116% vs 128/113/100%). RISK_D and priority order barely matter.
- **Quality-stratified risk is DEAD for ETH** -- equal risk 0.012 beats all variable risk combos. Return cap at 50% in composite formula means extra return doesn't help.
- **POS_CAP=0.7 confirmed DEAD for bear shorts** (comp 88.8 vs 90.1 at 0.5).
- **PARTIAL1_R=0.2 is new ETH optimum** (from 0.3). 0.15 is too aggressive. Locks in early profit without clipping runners.
- **For PRODUCTION amplification**: SIG1_RISK 0.015-0.018 pushes ETH return to 92-101% with WF 128-132% (better WF than equal risk). Trades Sharpe-composite for real return.

### B17 FINDINGS: Partial percentages + dual regime filter = 2 records in 1 batch
- **PARTIAL CLOSE PERCENTAGES were never tested before B17** -- only R-levels were tested. Higher percentages lock in more profit per partial, trading return for Sharpe. Since return (77.66%) is above the 50% composite cap, the return loss has ZERO composite cost. P1_PCT optimal at 0.45 (from 0.30), P2_PCT at 0.60 (from 0.35), P3_PCT at 0.55 (from 0.45). After all 3 partials only ~10% of position remains (vs ~25% before).
- **DUAL REGIME FILTER = bear equivalent of CCI(60) for sideways** -- when ROC(500)>15% AND ROC(50)>3%, block entries entirely. Filters 4 bad trades (366->362) and boosts Sharpe from 1.831 to 1.894. ROC(50) is optimal period (40 too short, 60 too long). Threshold 3.0 is optimal (2.0 blocks too many good trades, 4.0 catches too few). Blocking entirely (DUAL_SCALE=0) is better than any fractional scaling.
- **Quality-stratified exits are DEAD for ETH** -- tested both HIGH/MED assignment directions, both hurt. ETH's 4 signals are too homogeneous.
- **MACD as 5th ETH signal is DEAD** -- even at 0.3% risk with hist<0 + vol 2.5x filters, extra MACD trades are below average portfolio quality (comp 92.5 vs 92.8 without MACD). 4 signals is optimal for ETH.

### B18 FINDINGS
- **SHARPE 2.0 ACHIEVED!** Micro-tuning entry WINDOWS and PERIODS (not thresholds) broke the barrier.
- **Indicator periods are the hidden frontier:** MFI period 17->13, RSI failure swing OLD_WIN_SHIFT 6->7, RECENT_WIN_SIZE 5->4, STRUCT_SHIFT 21->19. All untested before B18.
- **MFI=13 is a rare free lunch:** Simultaneously improved Sharpe AND reduced DD (-6.07->-4.61%). Faster MFI detects distribution earlier.
- **Walk-forward is the best ever:** 107/98/95%. OOS EXCEEDS in-sample on 70/30 split. This is the most robust config.
- **Signal risk rebalancing is marginal:** S1/S4=1.25% vs S2/S3=1.15% gives +0.1 composite. Not worth the complexity. Equal-risk (1.2%) is near-optimal.
- **ATR percentile gate is DEAD:** Both filter and scaling approaches hurt Sharpe. Existing per-signal volume ratio filters already capture volatility quality.
- **Vol-scaled risk is DEAD:** Adding noise based on ATR percentile doesn't predict trade quality beyond what vol ratio already captures.

### B19 FINDINGS
- **RECORD #10: ExitMicroTune** S=2.15, +81.2%, DD=-4.12%, comp 96.1. Exit micro-tuning found 5 improvements.
- **PARTIAL1_PCT is the biggest exit lever:** 0.45->0.60 improved Sharpe by +0.03 and reduced DD by 0.27%. Bear SHORT returns reverse quickly -- take 60% off at 0.2R. The P1_PCT sweet spot is 0.60 (0.65/0.70 reduce return with diminishing Sharpe gains).
- **HOLD_Q=11 (from 10):** One extra bar in quiet regime lets profitable trades run slightly longer. Biggest hold discovery since B3.
- **Trail start tightening:** TRAIL_QS 1.5->1.3 and TRAIL_VS 2.0->1.8 both helped. Tighter trail catches more profit before reversals.
- **VOL_ATR_TARGET 2.5->2.3:** Tighter volatile profit target locks in gains earlier.
- **SIG2 (LowerHighPattern) is DEAD for optimization:** Priority ordering masks SIG2 entirely on ETH. SIG1/SIG3/SIG4 fire first whenever SIG2 would fire. 7 window/threshold changes all identical.
- **Stop multiplier micro-tuning:** SIG3 and SIG4 improved from 1.2x to 1.3x ATR (+0.017 Sharpe, -0.08% DD). SIG1=1.2x and SIG2=1.5x confirmed optimal. MFI distribution and RSI failure swing need slightly wider stops than momentum breakdowns.
- **Exit params that are converged (insensitive to +-20%):** Trail end (QTE/VTE), BE_R, P1R, P2R/P3R, P2_PCT/P3_PCT, DEEP_LOSER_BAR, all loser R thresholds, HOLD_V.

### B20 FINDINGS
- **SOL BCD exit optimization = comp 82.2 (+1.8 from 80.4).** B19 ETH exit discoveries transfer to SOL BCD exits. P1_PCT 0.35->0.70 was biggest lever (+0.051 Sharpe, +1.6 comp). P2_PCT 0.40->0.60 added +0.3. BE_BCD 0.15->0.20 added +0.1. HOLD_Q_BCD 10->11 helped. Trail tightened (QS 1.0, VS 1.1, ATR_TARGET 2.3).
- **Signal A exit tightening DEAD for SOL:** TRAIL_QS 1.8->1.5, TRAIL_VS 2.0->1.8, HOLD_Q 12->13, ATR_TARGET 2.5->2.3 all HURT SOL Signal A (comp 80.4->75.8). B12 high-quality exit params are optimal for SOL EmaRejection.
- **SOL entry micro-tuning DEAD:** Faster TSI (R=20/S=10 vs 25/13), shorter struct shift (8 vs 10), faster EMA(10), wider proximity (0.010) all hurt quality. SOL's higher volatility requires original slower periods to filter noise. Opposite of ETH where B18 faster periods helped.
- **Insensitive SOL BCD params (confirmed):** HOLD_V, P3_PCT, TRAIL_END, DEEP_LOSER_BAR, STOP 1.3 confirmed (1.2 DEAD).
- **P1R_BCD 0.4 DEAD (-1.5 comp).** 0.6 is correct for BCD. Earlier partials on medium-quality signals clip too many winners.
- **BE_BCD 0.25 DEAD (-2.3 comp).** 0.20 is optimal (0.15 was too early, 0.25 too late).

### B21 FINDINGS
- **SOL is FULLY CONVERGED at comp 82.2.** Three independent sweeps (189 total combos) all confirm baseline is optimal.
- **Dual regime filter is NEUTRAL for SOL (S1):** ROC(500)>15% AND ROC(50)>3% blocks 12 trades but gives IDENTICAL composite (82.2). Single-ROC scaling already captures regime benefit. Blocking vs scaling is a Sharpe/return tradeoff (S=1.424 at lower return vs S=1.416 at higher return). Regime filter DISABLED is worse (-2.0 comp), confirming regime filter DOES help SOL, but single-ROC is sufficient.
- **Risk allocation sweep confirms near-optimal (S2):** 81-combo sweep, best comp 82.4 (+0.2 only). RISK_A=2.0% clearly optimal. RISK_B=0.7% slightly better than 0.5% (TSI Decay benefits from more risk). RISK_C=1.5% slightly better than 2.0%. RISK_D insensitive. Sequential iteration from B14 captured 99% of available performance.
- **Signal A entry params are CONVERGED (S3):** 108-combo sweep, baseline is ALREADY the best config. RSI_MAX=45 is the most sensitive parameter (sharp peak at 73.1 avg comp vs 60.1/60.7 for 42/48). EMA=50 optimal in best combo despite EMA=40 having higher avg comp. PROX=0.008 optimal. REJ insensitive (0.980-0.990 all noise). Walk-forward identical to B20 (149/131/116%).
- **No further SOL optimization is possible via parameter tuning.** Only new entry concepts, different timeframes, or fundamentally different approaches could improve SOL bear.

### B22 FINDINGS
- **MACD Histogram Decline = genuine NEW BTC entry concept** -- S=1.04, +41.4%, DD=-4.02%, 106 trades, comp 67.8, WF 3/3 ROBUST (87/108/86%). MACD(12,26,9) hist declining + STRUCT_SHIFT=8 + VOL 2.0x + ADX>20 + RSI<50. Different signal from PanicCascade. **Potential 2nd BTC signal for portfolio diversification.**
- **Cross-asset BTC->alt signals are DEAD.** Loading BTC weakness data to trigger SOL/ETH shorts: SOL negative Sharpe, WF all negative. BTC self-referential only S=0.56.
- **1h timeframe is DEAD for bear shorts.** AccelBreakdown on 1h: all negative Sharpe. EmaRejection on 1h: S=0.25, all WEAK WF. Too much noise.
- **Alt-data (funding rates + OI) is DEAD for bear SHORT entries.** 6 strategy variants (LiquidationCascade, FundingOverextension, OIDeflation, relaxed versions, FundingMomentum z-score), 18 asset tests, best Sharpe 0.109 (SOL). Funding/OI are public, real-time, efficiently-priced. By the time signal fires, market already moved. Same as ML on OHLCV finding.
- **RSI Failure Swing is ETH-specific, NOT portable to SOL.** SOL comp 45.2 (FAIL). Train Sharpe near zero (0.18-0.24), pattern only works in recent SOL data. Suspiciously high WF ratios (300-570%) because train is near zero.
- **ExpandingBody works across all 3 assets** (BTC comp 51.6, ETH comp 66.9, SOL comp 57.8). Best on ETH S=1.12. BTC WF mixed (70/30 WEAK 25%, 60/40+50/50 ROBUST). Could be a new ETH signal at 0.5-1.0% risk.
- **STRUCT_SHIFT=8 is optimal for MACD BTC** (18 too slow, 6 too short). Shorter structural lookback catches more recent breakdowns on BTC.

### B23 FINDINGS
- **BTC 2-signal portfolio DOES NOT beat standalone PanicCascade (comp 74.2).** Tested PanicCascade + MACDDecay at 5 risk allocations. Best: Panic 2% + MACD 0.5% gives S=1.170 (identical Sharpe) but return drops 45.8->39.8. The ~56 net new MACD trades are below average portfolio quality. **BTC bear is single-signal only -- now validated with 4 different second signals (StructuralFade, AccelBreakdown, EmaRejection, MACDDecay).**
- **MACD exit sweep found +1.2 comp (67.8->69.0)** with BE=1.2, P1R=1.2, ATR_T=1.5. MACD benefits from more room to develop. But MACD's fundamental Sharpe ceiling (~1.05) is below PanicCascade (~1.17). Exit optimization alone cannot close the gap.
- **MACD histogram filter on PanicCascade is NEUTRAL.** Removes 8 trades of average quality. Comp 73.4 vs baseline 74.2. When 3 red candles + panic volume occur below SMA200, MACD is almost always negative anyway -- no discriminative power.
- **Risk amplification HURTS BTC bear at all levels.** 2.5% and 3.0% risk both degrade Sharpe faster than they add return. POS_CAP=0.5 confirmed (unlike sideways where 0.7 helped).
- **PanicCascade STOP=1.5 confirmed optimal.** STOP=1.3 tested again on filtered entries -- still worse. Panic entries need wider stops.
- **BTC bear is CONVERGED at comp 74.2.** PanicSweepOpt is the production strategy. No portfolio, filter, or amplification approach improves it.

### B24+ FOCUS
- **ALL 3 PRODUCTION BEAR STRATEGIES ARE CONVERGED:**
  - ETH comp 96.1 (practical ceiling, all components near caps)
  - SOL comp 82.2 (fully converged, 189 sweep combos + B21 confirmation)
  - BTC comp 74.2 (fully converged, portfolio/filter/amplification all tested in B23)
- **ExpandingBody on ETH (S=1.12) could be explored** as a 5th ETH signal at low risk, though B17 proved MACD as 5th ETH signal was dead -- need to test if ExpandingBody adds non-overlapping trades.
- **The RBI-Bear pipeline has reached diminishing returns.** 23 batches, 69 strategies, ~600 iterations. All 3 assets at convergence. Remaining value: ExpandingBody ETH test, or fundamentally new approaches (ML, different data sources, etc.).

### Record code pointer
- `BE19_S1_ExitMicroTune_RECORD_81.2pct.py` (ETH S=2.15, record #10, **PRODUCTION ETH bear**)
- `BE19_PRODUCTION_ETH_S2.16.py` (ETH S=2.16, combined S1+S3 production config)
- `BE18_S1_EntryMicroTune_RECORD_84.1pct.py` (ETH S=2.01, record #9 -- entry micro-tune)
- `BE11_S1_PanicSweepOpt_QUAL_45.8pct.py` (BTC S=1.169, comp 74.2, WF 3/3, **PRODUCTION BTC bear**)
- `BE20_S1_BCDExitTune_QUAL_50.1pct.py` (SOL S=1.416, comp 82.2, 227 trades, **PRODUCTION SOL bear**)
- `BE15_S2_ETHRSIFailureSwing_QUAL_49.9pct.py` (ETH S=1.38, comp 82.4 -- standalone RSI Failure Swing)

---

## Proven Patterns (from prior research)

### SHORT below SMA200 = proven edge (sideways B26)
- BTC: S=0.67, +18.5%, DD=-9.0%, 166 trades, WR=67.5%
- Entry: CCI-based (sideways architecture adapted for shorts)
- Key: ASYMMETRIC parameters required (not copy-paste from longs)

### Groq-4-fast bear portfolio (reference performance, different architecture)
- bear_structural_fade.py -- ETH S=1.46, DD=-1.24% (BEST reference)
  - Entry: Close < SMA200, RSI(17) fade below 50 (was >=50 within 2 bars), Close < 18-bar shifted low, Volume > 2x avg(24)
- bear_bearish_lower_high.py -- ETH S=1.44, DD=-3.40%
  - Entry: Close < SMA200, High < max(highs[-11:-5]), Close < min(lows[-18:-1]), ADX>20, RSI<45, Volume > 2x avg(20)
- bear_accel_breakdown.py -- ETH S=1.35, DD=-4.30%
  - Entry: Close < SMA200, ROC(10) < -2.0, ROC accelerating, Close < 18-bar shifted low, Volume > 2x avg(20)
- bear_ema_rejection.py -- ETH S=1.21, DD=-1.64%
  - Entry: Close < SMA200, Price near EMA50 within 3 bars then rejected below, ADX>18, -DI > +DI, RSI<45
- bear_mfi_distribution.py -- ETH S=1.12, DD=-4.01%
  - Entry: Close < SMA200, MFI(17) < 26, Close < 21-bar shifted low, Volume > 2x avg(23)
- bear_panic_acceleration.py -- BTC S=1.19, DD=-2.60%
  - Entry: Close < SMA230, 3 consecutive red candles, Volume > 2x avg(10), RSI<45, Momentum(8)<0, EMA20<EMA50
- bear_expansion_breakdown.py -- BTC S=0.79, DD=-2.51%
  - Entry: Close < SMA200, ATR > 1.3x ATR_SMA(50), Close < 20-bar shifted low, Momentum > 0.5*ATR, Volume > 2x avg(20)
- bear_worsening_momentum.py -- SOL S=1.13, DD=-4.70%
  - Entry: Close < SMA200, TSI(25,13) < -5 and declining, Close < 10-bar shifted low, Volume > 2x avg(20)
- bear_expanding_body.py -- SOL S=1.065, DD=-2.90%
  - Entry: Close < SMA200, 2 consecutive expanding red bodies, Volume > 2x avg(25)

### Batch 27 proven findings (ENSEMBLE + CONSECUTIVE RED + SWEEP)
- **Ensemble voting with 5/5 UNANIMITY is a powerful bear entry** -- ETH S=1.34, +74.7%, DD=-6.89%, 168 trades, WR=57.1%, comp 78.0. 5 simple signals (RSI<45, MACD<0, Close<EMA20, ADX>20, 5-bar ROC<0) individually weak, but unanimous consensus is strong. KEY: 4/5 threshold is dramatically worse (comp 59.7 vs 78.0). Full consensus filters noise.
- **SWEEP OPTIMIZATION pushed comp to 86.3** (133 configs). Ultra-fast partials (0.2/1.2/2.0R) + BE 1.2R + RSI=42 + ADX=15 + Risk=0.01 + ATR targets 1.0/1.5 = ETH S=1.62, +49.3%, DD=-4.57%, 237 trades, WR=70.0%. WF 3/3 ROBUST (126/105/92%). BTC also qualifies (S=0.87, WF 3/3 ROBUST 102/133/135%). Every year profitable 2021-2025.
- **ATR targets 1.0/1.5 is the killer finding** (+5.9 comp from 1.2/2.0). Tighter targets perfectly complement ultra-fast partials -- lock in bear profits quickly.
- **Ultra-fast partials + BE 1.2R work on ensemble entry** (+3.4 comp from B27 defaults). Proven production exit arch is universal.
- **Three-tier loser HURTS ensemble voting** (comp 79.7 < 81.4). Single loser bar4/-0.5 is better for high-conviction consensus entries.
- **RSI=42 > RSI=45** (+1.5 comp). Tighter RSI filter removes a few bad trades.
- **ADX=15 > ADX=20** (+0.5 comp). More permissive ADX lets in more trades without quality loss.
- **EMA period is DEAD** -- close<EMA is always satisfied when other 4 signals agree below SMA200.
- **Consecutive red candles (4+) predict continuation** -- ETH S=0.83, +43.1%, DD=-8.67%, 129 trades, comp 62.1. Requiring 4 consecutive bearish candles (vs 3) massively improved quality.
- **Both new entries are INDEPENDENT of production portfolio** -- different signals, different trade timing. Portfolio diversification value.

### Asymmetric SHORT parameters (UPDATED B6 -- grid sweep optimized)

| Parameter | Long (sideways record) | SHORT B3 | **SHORT B6 (BEST)** | Why |
|-----------|----------------------|----------|---------------------|-----|
| Max hold (quiet/vol) | 12/13 | 10/9 | **10/9** | Same |
| Trail quiet start/end | 2.5/0.7 | 1.5/0.3 | **1.5/0.3** | Same |
| Trail vol start/end | 2.5/0.7 | 2.0/0.3 | **2.0/0.3** | Same |
| ATR targets (quiet/vol) | 1.5/2.5 | 1.5/2.5 | **1.5/2.5** | Same |
| Loser cut | bar 7, R<-0.9 | THREE-TIER | **THREE-TIER** | Same |
| Partial cascade R | 1.5/2.5/3.5R | 0.5/1.2/2.0R | **0.2/1.2/2.0R** | P1 even earlier (B16+B17) |
| Partial cascade % | 35/40/50% | 30/35/45% | **45/60/55%** | Aggressive lock-in (B17) |
| Stop ATR mult | 1.5x | 1.3x/1.5x | **1.2x (momentum), 1.5x (structural)** | Tighter (sweep) |
| Risk per signal | 0.02 | 0.015 | **0.012** | Lower (sweep) |
| Break-even | 0.8R | 1.2R | **1.2R** | Same |
| Commission | 0.001 | 0.0005 | 0.0005 | Same |

**Three-tier loser cut (B2 innovation):**
- DEEP: bar 3, R < -0.7 (cut deeply underwater trades very early)
- MOD: bar 6, R <= -0.2 (cut moderately losing trades)
- MILD: bar 9, R <= 0.0 (cut flat/break-even trades by bar 9)

### Batch 3 proven findings (COMBINING + OPTIMIZATION)
- **COMBINING B2 innovations + BE delay = record #3** -- comp 76.9->80.2 (+3.3). Same pattern as sideways B12-B16 combining.
- **BE 1.2R is the sweet spot with ultra-fast partials** -- old BE 0.8R counterproductive (tightens stop before 0.5R partial locks in). BE 1.2R matches partial2 trigger. BE 0.5R too early (74.3), BE 1.5-2.0R same as 1.2R (converged).
- **ATR targets 1.5x/2.5x (higher than B2's 1.2/2.0)** -- with ultra-fast partials handling early profit-taking, ATR target can be higher to catch extended moves. 2.0/3.0 too high (76.4).
- **Quiet trail start 1.5x > 1.8x** -- tighter initial trail in quiet periods adds +0.2 comp.
- **Volatile trail MUST stay at 2.0x** -- 1.5x killed comp from 80.2 to 76.1. Volatile periods need wide initial trail.
- **Trail is FULLY OPTIMIZED** -- trail end insensitive (0.1-0.3 all identical), non-linear decay neutral (linear optimal), post-partial tightening HURTS (71.9). No more trail experiments needed.
- **AccelBreakdown is an ETH specialist** -- does NOT beat StructuralFade on BTC (comp 42.4 vs 58.3). BTC needs ROC -6.0 (vs -4.0 for ETH) and no acceleration check, but still only S=0.47.
- **Removing acceleration requirement helps BTC** -- BTC doesn't accelerate smoothly into breakdowns. +2.1 comp on BTC.
- **Volume 2.0x essential even for BTC** -- 1.5x: ETH cratered to comp 50.0. Universal for all bear shorts.

### Batch 2 proven findings (EXIT INNOVATIONS)
- **ULTRA-FAST partials are #1 bear exit innovation** -- 0.5R/1.2R/2.0R (vs B1's 1.2/2.0/3.0R). Bear rallies are violent, take profits fast! WR jumped 58.1%->70.0%, Sharpe 1.18->1.22.
- **THREE-TIER loser cut works** -- bar3 R<-0.7, bar6 R<=-0.2, bar9 R<=0.0. Biggest single improvement: +2.3 composite from record. Over-aggressive (bar 2) hurts -- trades need 3+ bars.
- **Shorter max hold (10/9) helps AccelBreakdown** -- combined with three-tier loser cut. Too short (9/8) hurts.
- **LowerHighPattern is a viable second entry concept** -- ETH S=1.10, comp 73.8. Different signal timing from AccelBreakdown.
- **Stop distance is ENTRY-DEPENDENT** -- AccelBreakdown (momentum) best at 1.3x. LowerHighPattern (structural) best at 1.5x. Structural patterns need more room.
- **ADX threshold for LowerHighPattern: 15 > 20** -- lower highs don't need strong trending to work. ETH comp 58.9->71.6 by relaxing ADX.
- **Volume 2.0x still ESSENTIAL** -- tested on LowerHighPattern too. 1.5x killed Sharpe (42.7 from 71.6). Volume conviction is universal for bear shorts.
- **Wider high window [-14:-5] helps LowerHighPattern** -- catches more significant lower highs than [-11:-5].
- **RSI period (14 vs 17) makes NO difference** for LowerHighPattern -- both give identical results.
- **Dynamic max hold for winners HURTS** bear strategies -- tested and reverted.

### Batch 13 proven findings (MULTI-SIGNAL + EXPANDING BODY + TSI SWEEP)
- **SOL multi-signal portfolio WORKS (comp 70.5->75.2, +4.7)** -- EmaRejection (2.0%) + TSI Decay (1.0%) combined. Same architecture as ETH B4 multi-signal. 167 trades (3.3x standalone 51). Return +48.71% (vs +35.54%). Sharpe slightly lower (1.175 vs 1.192) due to TSI quality gap, but composite higher due to return and trades.
- **Expanding Body is a viable 3rd SOL entry signal** -- Groq concept + Claude exits. SOL S=1.021, +45.09%, DD=-4.79%, 89 trades, WR=75.3%, comp=71.1. Walk-forward 3/3 ROBUST (160%/129%/163%). 89 trades on DIFFERENT candles from EmaRejection and TSI Decay.
- **SOL exit params are ENTRY-AGNOSTIC (UNIVERSAL for SOL shorts!)** -- BE=0.3, STOP=1.3x, P1R=1.0, DEEP_R=-1.0 emerged independently in ExpandingBody (sequential) AND TSI Decay (144-combo grid). This is asset-characteristic, not entry-specific. OVERRIDES B12 finding that exits are entry-specific.
- **Grid sweep improved TSI Decay by +25.9% Sharpe** (0.844->1.063) -- 3 params (BE+STOP+P1R) interact positively. Sequential iteration in B12 couldn't find this because each alone was suboptimal (P1R=1.0 alone was worse, STOP=1.3 alone was worse). Same finding as sideways B28: simultaneous param changes find combos sequential iteration misses.
- **Risk 2.5% works for ExpandingBody** (comp 68.1->70.2, +2.1) -- higher than standard 2.0% but stable. 75% win rate supports higher risk.
- **Stop 1.3x is universally optimal for SOL shorts** -- confirmed across ExpandingBody (baseline 1.5x -> 1.3x = +4.8 comp) and TSI Decay sweep (all top 15 have STOP=1.3). Overrides B12 finding that "SOL needs 1.5x".
- **BE=0.3 is faster than originally thought (B12's BE=0.6)** -- "Protect VERY Early" for SOL. 0.2 is too early (stops out trades prematurely), 0.4 works but 0.3 is globally optimal. SOL bounces require ultra-fast break-even.
- **DEEP_LOSER_R=-1.0 and -1.3 are identical for SOL** -- no trades reach R=-1.0 at bar 2-3 with 1.3x ATR stop. Deep loser cut is effectively disabled. SOL's 1.3x stop is already tight enough to prevent deep losses.
- **TSI Decay RISK_B tradeoff: 0.5%=S1.213, 0.7%=S1.214, 1.0%=S1.175, 1.2%=S1.142** -- smooth curve. Composite peaks at 1.0% (return matters more than Sharpe at this range).
- **Earlier partials work for SOL (1.0/1.5/2.5R vs 1.2/2.0/3.0R)** -- confirmed across both ExpandingBody and TSI Decay. SOL profits must be captured faster. Overrides B12 finding that P1R=1.0 was worse for TSI Decay (it was only worse with BE=0.6 and STOP=1.5).
- **Trail 1.5/1.7 is slightly better than 1.8/2.0 for SOL** -- tighter trail start works with the faster overall exit architecture (0.1 comp difference, within noise but consistent).

### Batch 14 proven findings (QUALITY-STRATIFIED EXITS + RISK SWEEP)
- **Exit architecture is QUALITY-STRATIFIED** -- "universal" exits (BE=0.3, STOP=1.3, P1R=1.0) only work for medium-quality entries. EmaRejection (WR=74.5%) NEEDS B12 params (STOP=1.5, BE=0.6, P1R=1.2). Applying universal params degrades comp from 70.5 to 60.6 (-9.9). This OVERRIDES B13's "entry-agnostic" finding: they're agnostic across MEDIUM-quality entries, not across ALL entries.
- **Quality-stratified exit principle:** High-quality entries (WR>73%): give room (wider stop, later BE, later partials, wider trail). Medium-quality entries (WR 65-73%): lock in quickly (tighter stop, earlier BE, earlier partials, tighter trail).
- **Refined "universal" params for medium-quality SOL signals:** BE=0.15, P1R=0.6, trail 1.1/1.3 (all tighter than B13's BE=0.3, P1R=1.0, trail 1.5/1.7). The B13 discovery was correct direction but not at convergence.
- **3-signal portfolio works (comp 75.2->79.6, +4.4):** EmaRejection + TSI Decay + ExpandingBody. Entry-specific exits + risk allocation = genuine improvement. 222 trades.
- **TSI Decay optimal risk is 0.5% (not 1.0%):** Sweep found lower risk for low-WR, high-trade-count signal reduces noise and improves Sharpe. ExpandingBody deserves 2.0% (high WR).
- **POS_CAP 0.5 dominates for ALL bear shorts:** Unlike bull/sideways (0.7 helps), higher cap hurts short Sharpe. All top 10 sweep combos have CAP=0.5.
- **Sequential optimization vs sweep gap is only +0.7 comp:** S2 (sequential, 15 iters) reached comp 78.9. S3 (sweep, 54 combos) reached 79.6. Confirms sequential iteration finds ~95% of available performance.
- **B/C trail improvement: 1.1/1.3 beats 1.5/1.7:** Tighter trail for medium-quality entries. Each step from 1.5/1.7 -> 1.3/1.5 -> 1.1/1.3 improved comp. 0.9/1.1 was too tight (reversal).
- **A trail confirmed at 1.8/2.0:** EmaRejection is unchanged from B12. Tightening to 1.5/1.7 degraded comp. "High-quality = wide trail" is robust.

### Batch 12 proven findings (SOL EXIT SWEEP + TSI DECAY + CONCEPTS)
- **BE_R=0.6 is DOMINANT for SOL shorts** (OPPOSITE of BTC where 1.0-1.2 wins) -- 192-combo grid sweep: SOL bounces are so violent you must lock break-even EARLY. BE 0.8/1.0/1.2 are all IDENTICAL on SOL (only 0.6 separates). "Protect Early, Profit Late" = SOL short philosophy.
- **P1R=1.2 is DOMINANT for SOL** -- later first partial lets quality winners run. Contrast with ETH P1R=0.3 (ultra-fast). SOL entries have HIGHER win rate but FEWER trades, so each winner matters more.
- **Three-tier loser cut works for TSI Decay** -- bar3 R<-0.7, bar6 R<-0.2, bar8 R<=0. Pushed SOL TSI from S=0.611 to S=0.844 (+38.1%), DD from -9.76% to -5.88%. This is NOT the same three-tier as ETH (different thresholds and timing).
- **ADX>20 filter essential for TSI Decay on SOL** -- without ADX, DD is -9.76% and Sharpe only 0.611. ADX confirms genuine trend, not random TSI decline. Same ADX requirement as EmaRejection (B11).
- **TSI -5 is optimal, -10 is too tight** -- TSI_THRESH=-10 filters OUT good entries (S=0.611→0.335). Groq's original TSI_THRESH=-5 was already correct.
- **Faster TSI (r=20, s=10) helps ETH but hurts SOL** -- ETH S=0.742→0.851 but SOL S=0.737→0.655. TSI parameters are asset-specific.
- **SOL exit sweep validated: STOP=1.5, BE=0.6, ATQ=2.5, P1R=1.2** -- walk-forward 3/3 ROBUST (110%/119%/106%). These are DIFFERENT from BTC and ETH optimal params.
- **Momentum cascade (RSI+MACD+ROC) is DEAD for SOL** -- 3 iterations, best comp 42.7, WF ALL WEAK. Multi-indicator confluence doesn't generalize.
- **BB compression + breakdown is DEAD for SOL** -- 26 trades, S=0.085, train Sharpe negative on ALL splits. The BB squeeze pattern doesn't apply to SOL's price structure.
- **Volume climax distribution has walk-forward but not Sharpe** -- SOL: S=0.455, 94 trades, WF 3/3 ROBUST (highest 181%). The signal is REAL but WEAK. May work as portfolio addition at reduced risk.
- **Relaxed vol climax (body 1.2x, vol 2.0x) is GREAT for ETH** -- S=0.984, +49.35%, 206 trades. But doesn't beat SweepRecord (S=1.60).

### Batch 11 proven findings (PANIC SWEEP + SOL S>1.0 + DAILY BTC)
- **PanicCascade exit params are OPPOSITE of StructuralFade** -- 192-combo sweep found STOP=1.5 (vs 1.3), BE=1.2 (vs 1.0) as dominant. Panic entries during 3-candle selling cascades have higher volatility, need wider stops and later break-even. ATQ insensitive (1.0 and 1.2 identical). P1R sensitivity is low (0.8-1.2 all close).
- **PanicSweepOpt is highest BTC bear composite ever** -- comp 74.2 (vs SweepOptBTC 63.8, +16.3%). S=1.169, +45.81%, DD=-5.08%, 88 trades. Walk-forward 3/3 ROBUST (85%/112%/100%). Different entry concept + entry-specific exit optimization = massive improvement.
- **SOL EmaRejection works above S>1.0** -- B1's S=0.98 jumped to S=1.116 (+13.9%) with regime filter + wider stops/ATR targets. Walk-forward EXCEPTIONAL (test outperforms train on ALL 3 splits: 112%/127%/116%). First SOL bear above S>1.0.
- **ADX 20 is essential for SOL shorts** -- ADX 15 adds junk trades (50->78, DD -3.91 to -10.11). Unlike structural patterns on ETH where ADX 15 helped (B2). SOL needs stricter trend confirmation.
- **SOL needs wider stops (1.5x)** -- stop 1.3x caused more stop-outs on SOL (comp 66.6->66.2). Violent bounces require room. Same finding as BTC PanicCascade (1.5x > 1.3x for volatile entries).
- **BE_R is insensitive for SOL EmaRejection** -- 1.0 and 1.2 produce identical results. The 50 trades don't differentiate. Entry-specific parameter sensitivity.
- **Daily BTC bear is dead** -- S=0.119 across all iterations. Daily ROC momentum is a SOL-specialist pattern. BTC/ETH daily shorts dead across all concepts (B7+B8+B11).
- **Volume essential even on daily** -- removing vol filter crashed SOL daily from S=0.943 to S=0.332. Universal finding (B1, B2, B7, B11).
- **Exit optimization is CONFIRMED entry-specific** -- StructuralFade optimal (1.3/1.0/1.2), PanicCascade optimal (1.5/1.2/1.0). Cannot assume sweep results transfer.

### Batch 9 proven findings (ENTRY GATE ANALYSIS + WALK-FORWARD IMPROVEMENT)
- **STRUCT 17 improves walk-forward dramatically** -- single-parameter change (18->17) improves 70/30 WF from 40% to 78%, 60/40 from 79% to 86%. Near-identical in-sample (S=1.060 vs 1.063). STRUCT 18 was marginally overfit.
- **Volume is the most impactful entry gate** -- VOL 1.7->1.5 adds 21 trades but drops S from 1.063 to 0.958. VOL 1.3 is catastrophic (S=0.652). Quality cliff between 1.5 and 1.3.
- **STRUCT shift is the safest entry gate** -- 17 is free (+3 trades, same S), 15 is mild (-0.1 S, +6 trades), 12+ kills quality.
- **RSI lookback relaxation hurts** -- 3->4 drops S from 1.063 to 0.828. 3->5 drops to 0.728.
- **RSI fade level 50 is optimal** -- 55 reduces trades (stricter "was above" gate), 45 adds junk (130 trades, S=0.482).
- **BTC natural trade count is 63-66 for StructuralFade** -- cannot reach 80+ while maintaining S>1.0. This is a fundamental property of the BTC bear opportunity set.
- **Exit architecture complexity is JUSTIFIED** -- removing partials drops WR from 68.3% to 56.5% and loses 17 trades. Removing time-decay trail loses quality. Removing quiet/vol regime split improves in-sample S (1.123) but degrades walk-forward. Every exit component earns its keep.
- **Multi-signal BTC bear FAILS walk-forward** -- both EmaRejection (WF 33%) and AccelBreakdown (WF 23-43%) as second signals on BTC don't generalize. BTC StructuralFade is a single-signal concept. Contrast with ETH where 3 signals combine well.
- **AccelBreakdown ROC -6.0 is WORSE than -4.0 on BTC in multi-signal** -- tighter filter doesn't help because the signal itself is fundamentally weak on BTC.

### Batch 10 proven findings (GRID SWEEP + NEW ENTRY CONCEPT)
- **BE_R=1.0 is DOMINANT for BTC StructuralFade** -- 192-combo grid sweep: ALL top 10 configs have BE_R=1.0. Avg comp: 0.6→56.7, 0.8→56.7, 1.0→58.2. Solves the P1R/BE conflict: at P1R=0.8, BE 0.8R fires simultaneously (conflict). BE 1.0R sequences cleanly (partial at 0.8R, then BE at 1.0R).
- **3-param synergy pushed BTC from S=1.06 to S=1.153 (+8.8%)** -- BE_R=1.0 + P1R=1.0 + QTS=2.0 together. Sequential iteration missed BE_R=1.0 because it was never varied independently.
- **Walk-forward improved from 2/3 to 3/3 ROBUST** -- 70/30=120%, 60/40=117%, 50/50=88%. Test outperforms train on 2/3 splits. Strategy is genuinely robust.
- **ATQ=1.2 is the optimal ATR target for BTC** -- avg comp: 0.8→57.3, 1.0→58.1, 1.2→59.6, 1.5→52.5. ATQ=1.5 is terrible (profits given back). 1.2 is a sweet spot (not too tight, not too loose).
- **QTS 1.4 is terrible for BTC** -- avg comp 54.9. Trail starts too tight in quiet periods, stops out prematurely. 1.6-2.0 all similar.
- **PanicCascade is a viable BTC bear entry** -- S=0.980, +38.25%, DD=-5.78%, 92 trades, WR=68.5%, comp=65.7, WF 3/3 (72%/104%/91%). Fires on different bars than StructuralFade. 3 consecutive red candles + panic volume + death cross.
- **PanicCascade generates MORE trades than StructuralFade** -- 92 vs 59. Different entry logic captures different bear setups.
- **Exit params do NOT transfer across entry concepts** -- BE_R=1.0 + QTS=2.0 from sweep had ZERO effect on PanicCascade (S=0.976 vs 0.980). Each entry concept has its own exit parameter landscape.
- **PanicCascade needs longer holds than StructuralFade** -- shorter hold (12/10) HURT (S=0.932, WF 2/3). Full 15/13 is needed. Panic entries develop differently.
- **Close < EMA20 is redundant with death cross** -- removing it produced identical results. If EMA20 < EMA50 and Close < SMA200, Close < EMA20 is already guaranteed.

### Batch 8 proven findings (BTC BEAR S>1.0 + ASSET-SPECIFIC EXIT ARCHITECTURE)
- **BTC StructuralFade S=1.063 is the second production bear component** -- 63 trades, WR=68.3%, DD=-2.47%, comp=60.5. Walk-forward 60/40=79% ROBUST. First BTC bear above S>1.0.
- **BTC needs FUNDAMENTALLY DIFFERENT exit architecture than ETH** -- B3-B6 exit innovations that pushed ETH S=1.08->1.60 actually HURT BTC (S=0.87->0.56). Each innovation layer made BTC worse. Root cause: BTC moves slower than ETH, ultra-fast partials take profit too early, three-tier loser cuts exit too aggressively, tight stops cause extra stop-outs.
- **Only regime filter transfers from ETH to BTC** -- ROC(500)>15% risk scaling adds +6.9% Sharpe to BTC (S=0.88->0.93). All other B3-B6 innovations are ETH-specific.
- **BTC optimal exit params** -- Stop 1.3x (not 1.2x), Risk 0.02 (not 0.012), P1R 0.8 (not 0.3), single loser cut bar 6 R<-0.7 (not three-tier), max hold 15/13 (not 10/9), ATR targets 1.2/2.0 (not 1.5/2.5), vol 1.7 (not 2.0), BE 0.8R (not 1.2R).
- **Vol ratio 1.7 is BTC sweet spot** -- 1.5 too loose (S=0.93, 71 trades), 2.0 too strict (S=0.95, 40 trades), 1.7 balances quality vs count (S=1.016, 55 trades).
- **P1R 0.8 is BTC sweet spot** -- 1.0 (S=1.060), 0.8 (S=1.063), 0.5 (S=1.003). 0.3 (ETH optimal) is too aggressive for BTC's slower moves.
- **Returning to B1 simple exits was the breakthrough** -- Reading B1 code showed simple params (stop 1.3x, single loser cut, wider holds) outperform complex B6 params on BTC. BTC jumped S=0.56->0.93 just by reverting exit architecture.
- **Walk-forward catches grid sweep overfit** -- Grid sweep improved BTC in-sample S=1.06->1.20 but walk-forward degraded from 79%->57-67%. Loser bar 7 R<-0.9 fits specific BTC recovery patterns that don't generalize. Sequential iteration (S2) is more robust than sweep (S3) for BTC.

### Batch 7 proven findings (DAILY TIMEFRAME + DUAL PORTFOLIO)
- **Daily AccelBreakdown works on SOL** -- S=0.82, +22.0%, DD=-4.3%, 74 trades, WR=77.0%, comp 55.4. Daily-specific adaptations: remove acceleration check, ROC(3) -2.0, vol 1.3x, ATR targets 2.5/3.5, hold 10/8, trail 1.8/2.5.
- **Daily bear flips best asset** -- On 4h, AccelBreakdown is an ETH specialist. On daily (without acceleration), it becomes a SOL specialist. Different timeframe = different optimal asset.
- **Daily bear needs wider exits than 4h** -- ATR targets 2.5/3.5 (vs 1.5/2.5 4h), trail start 1.8/2.5 (vs 1.5/2.0 4h). Tighter trails killed SOL from comp 55.4 to 43.2. Daily bars = 6x longer hold in real time.
- **SMA200 is ESSENTIAL even on daily** -- SMA100 added junk trades (BTC DD=-12.5%). The regime gate must be long-term.
- **Daily StructuralFade is DEAD** -- ETH negative all 3 iterations. RSI fade pattern needs 4h granularity. Daily smooths patterns too much.
- **Daily MFI Distribution is DEAD** -- BTC/SOL negative, ETH barely zero. MFI is noise on daily for BTC/ETH.
- **Pattern-based daily entries (RSI fade, MFI) are DEAD** -- only simple momentum (ROC) works on daily. Patterns need 4h resolution.
- **MACDDecay benefits hugely from Record #5 exits** -- S=1.29->1.46 (+13.2%) by adopting sweep-optimized params. Exit architecture is UNIVERSAL across entry concepts.
- **Dual-portfolio (same asset) HURTS Sharpe** -- Record + MACDDecay on ETH: combined S=1.37 vs Record S=1.60 (-14.6%). 284 vs 285 trades = 99% overlap. Separate capital on correlated strategies dilutes returns.
- **DD improves with dual portfolio** -- combined DD=-4.1% vs -5.7%. But Sharpe penalty is larger. Multi-signal INTERNAL portfolio (Record's 3 signals) is more capital-efficient than EXTERNAL portfolio (separate strategies).

### Batch 6 proven findings (GRID SWEEP + WALK-FORWARD + QUALITY RISK)
- **Grid sweep found 3-way parameter synergy (RECORD #5)** -- Stop 1.2x + Partial1_R 0.3 + Risk 0.012 = ETH S=1.60, comp 86.4 (+5.0 from record #4). Sequential iteration missed this because each change was tested independently (stop 1.2x was "too tight" in B1, but synergizes with earlier partials and lower risk). 46 combos across 4 parameter pairs.
- **Walk-forward ROBUST on all 3 splits** -- 70/30: test S=1.65 > train S=1.62 (ratio 102%!), 60/40: ratio 72%, 50/50: ratio 71%. Strategy performs BETTER on recent data. NOT overfit.
- **Grid sweep validates sequential iteration** -- ATR targets and trail start are already optimal (barely beat baseline). Only stop and partial had meaningful room. Same finding as sideways B28.
- **Quality-scaled risk is NEUTRAL** -- 4 configs (0.010-0.018, 0.010-0.015, 0.012-0.016, 0.010-0.014) all within 0.7 comp of flat 0.012. Wider range = more return but proportionally more DD. Same finding as sideways B20.
- **Parameter space is EXHAUSTED for 4h** -- walk-forward proves not overfit, grid sweep shows near-optimum. Further 4h iteration has diminishing returns (<0.5 comp possible gains).
- **Stop 1.2x works WITH lower risk + earlier partials** -- in B1, stop 1.2x alone was too tight (extra stop-outs). But combined with risk 0.012 (smaller positions) and P1R 0.3 (earlier profit lock), it ADDS leverage without increasing DD. Context-dependent parameter interaction.

### Batch 5 proven findings (REGIME FILTER + NEW ENTRY)
- **Regime filter is a BREAKTHROUGH** -- ROC(500) risk scaling: scale to 60% risk when 12-week ROC > 15%. ETH S=1.32->1.41 (+6.8%). Improves 2023/2024 (bull years) without hurting 2022.
- **Regime scale is INSENSITIVE** -- 0.4/0.5/0.6/0.7 all give comp 80.9-81.4. The concept works regardless of exact parameter. Pick 0.6 for moderate protection.
- **ROC period 500 is optimal** -- 420 too short (comp 78.1), 600 too long (comp 79.0). ~12 weeks captures medium-term momentum.
- **Threshold 15% is optimal** -- 10-12% too aggressive (blocks too many trades), 20% too permissive (misses bull regimes).
- **FourSignalBear is DEAD** -- VolExpansionBreak adds only 8 trades on ETH in portfolio (zero diversification value). Higher risk on 4th signal makes it worse. Low-quality signal (S=0.95) dilutes portfolio.
- **Regime-adaptive exits CONVERGE to uniform exits** -- 4 iterations proved: any meaningful difference in bull exits hurts ETH comp. Minor differences = identical to S1. B3 exit architecture is GLOBALLY OPTIMAL.
- **ADX trend-following is DEAD for crypto shorts** -- BTC/ETH always negative Sharpe. Mid-trend entries get caught by bounces. DI system doesn't work for volatile crypto.
- **MACDDecayBear is a viable NEW entry concept** -- ETH S=1.29, +64.6%, comp 78.0, 260 trades. MACD histogram declining (momentum deceleration) + structural breakdown (10 bars) + volume 2x. Risk 1.5% > 2% for single signal. Standard MACD (12/26/9) > fast (8/17/6). RSI filter redundant. Struct shift 10 optimal.

### Batch 4 proven findings (MULTI-SIGNAL + NEW CONCEPTS)
- **Multi-signal bear portfolio WORKS** -- comp 79.3 with 266 trades (close to record 80.2 with 212). Multi-signal adds +3.1 comp over tiered risk baseline.
- **EQUAL risk is optimal for bear multi-signal** -- 1.5%/1.5%/1.5% beats 2%/1%/0.5% (comp 76.2 vs 76.0). All 3 bear signals have similar quality. Different from sideways where CCI dominates.
- **MFI thresh 30 > Groq's 26** -- loosening MFI threshold from 26 to 30 was the breakthrough: ETH comp 76.2->79.3. Adds quality trades. MFI 35 too loose (77.4).
- **VolExpansionBreak is a NEW viable entry concept** -- ATR pctile > 0.8 + structural breakdown + RSI<50 + vol 2x. ETH S=0.95, comp 68.4, 132 trades. DIFFERENT candles than AccelBreakdown.
- **ATR pctile threshold 0.8 (top 20%) is the sweet spot** -- 0.7 too loose (S=0.43 ETH), 0.85 too strict (S=0.53 ETH). The vol expansion regime must be significant but not extreme.
- **Bearish candle filter HURTS ETH shorts** -- removing it improved ETH comp 65.7->68.4. RSI<50 subsumes bearish candle quality.
- **StructuralFade with B3 exits on BTC** -- S=0.77, comp 49.7. Qualifies but modest. Max hold 14/12 optimal for structural entries on BTC (longer than 10/9 for momentum).
- **BTC multi-signal bear** -- BTC comp 58.9 in multi-signal (vs 33.8 single AccelBreakdown). HUGE BTC improvement from combining LowerHighPattern + MFI distribution signals.

### Batch 1 proven findings
- **STOP 1.3x > 1.5x for shorts** -- free leverage, same as sideways B20 finding. Proven in S1 (BTC comp 48.4->58.3).
- **Volume filter 2.0x ESSENTIAL for bear strategies** -- without volume, all strategies go negative. 1.5x works for BTC but hurts ETH. 2.0x is the safe default.
- **Volume filter 0 = DISASTER** -- tested on both S1 and S3, all negative without volume. Volume conviction is NON-NEGOTIABLE for shorts.
- **Shorter structural breakdown (8 bars) > longer (18 bars)** -- for AccelBreakdown on ETH. When momentum is already accelerating, shorter lookback catches breakdowns faster.
- **ROC=-4.0 is the sweet spot** -- for AccelBreakdown. -2.0 too loose (too many trades), -6.0 too strict (kills trade count).
- **EMA rejection works on SOL (S=0.98!)** -- unprecedented. SOL shorts were "dead" in CCI-based testing. Different entry concept = different result. ADX>20 + DI- > DI+ are essential.
- **Max hold varies by concept**: S1 (StructuralFade) best at 15/13 for BTC. S2 (EmaRejection) best at 12/11 for SOL. S3 (AccelBreakdown) best at 12/11 for ETH.
- **Each strategy has a different best asset**: S1=BTC, S2=SOL, S3=ETH. Portfolio potential.
- **ETH can produce S>1.0 bear strategies** -- AccelBreakdown ETH S=1.08 in first batch.

### Groq vs Claude RBI Comparison (B11 audit)
- **ETH: S=1.46 -> S=1.60 (+9.6%)** -- Only asset with clear Sharpe improvement. Single StructuralFade entry replaced by 3-signal portfolio (AccelBreakdown+LowerHighPattern+MFI). 285 trades. DD worse (-1.24% -> -5.70%) but walk-forward validated.
- **BTC: S=1.19 -> S=1.169 (~tied)** -- Same PanicAcceleration concept. Sharpe comparison unreliable (different frameworks). Claude advantage: walk-forward 3/3, known 88 trades, 70.5% WR, complete exit architecture.
- **SOL: S=1.13 -> S=1.116 (~tied)** -- Different entry (Groq TSI declining -> Claude EmaRejection). DD improved (-4.70% -> -3.91%). Walk-forward exceptional (test > train all splits).
- **Exit architecture is the real upgrade** -- Groq exits were primitive: flat/adaptive trail, 150-200 bar holds, no partials, no loser cut, no ATR targets, no regime filter. Claude has: three-stage partials, three-tier loser cut, time-decay trail, ATR targets, regime scaling, entry-specific optimization. Groq strategies were never walk-forward validated.
- **SOL is the weakest link** -- S=1.116, comp 66.6, only 50 trades. Most room for improvement. Groq's WorseningMomentum (TSI) was never properly optimized either.

### Universal lessons (from 28 sideways + 21 bull + 3 bear batches)
- Exit architecture matters MORE than entry (80% of all Sharpe improvement came from exits) -- confirmed in bear B2+B3
- Simple entries + optimized exits > complex entries + simple exits
- **Combining separate exit innovations > testing them individually** (sideways B12-B16 went 73.7->78.8; bear B3 went 76.9->80.2)
- **BE threshold must be recalibrated when partial cascade changes** -- ultra-fast partials at 0.5R made old BE 0.8R counterproductive. BE 1.2R synergizes with partial2.
- Log full optimization trace from batch 1 -- the iteration table is invaluable
- Dead-end early warning: Negative Sharpe on ALL 3 assets after 2 iterations = kill the concept
- **Volume as entry gate: ESSENTIAL for shorts** (unlike sideways where it hurts CCI). 2.0x is universal, even for BTC.
- 2% risk per trade is proven optimal for S>1.0 strategies
- **Bear exit asymmetry is EXTREME**: partials at 0.5R (vs 1.5R for bull), loser cut at bar 3 (vs bar 7), hold 10 (vs 12), BE 1.2R (vs 0.8R for longs). Bear bounces are violent -- protect profits aggressively.
- **Bear pipeline tracks AHEAD of sideways/bull at same batch number**: B3 comp 80.2 vs sideways B3 comp ~58. AccelBreakdown is an exceptionally strong base entry.
- **Entry concepts are asset-specific**: AccelBreakdown is ETH-specialist. StructuralFade is BTC-specialist. EmaRejection is SOL-specialist. Don't force one entry across all assets.

---

## Dead Ends (do NOT revisit)

### Proven dead from B27 (Displacement + Ensemble + ConsecutiveRed + ML Veto Gate)
- **Displacement candle pullback** -- ALL negative Sharpe on all assets. Only 28 trades in 5 years. The pullback zone between displacement close and midpoint is too narrow for crypto -- price either continues down without pullback or fully retraces past midpoint. The concept requires a very specific price structure (body>2x ATR, vol>1.5x, then partial pullback) that rarely occurs cleanly. WR=35-46% = no edge.
- **XGBoost ML Veto Gate on EnsembleVoting (ETH)** -- OOS accuracy 51.7% (below 53% threshold, barely above random 50%). Every threshold HURTS: best T=0.40 drops comp from 86.3 to 80.2 (-6.1). ML removes good trades (237->176 at T=0.40, 237->92 at T=0.50). Feature importance is diffuse (top feature logret_5 at 4.6%), predictions cluster around 0.45-0.55 (indecisive). Fine sweep shows 7.5 comp range = cliff, not smooth. Walk-forward XGBoost (expanding window, 2000 min train, 1000 retrain, 32 OHLCV features, 5-bar forward return target) cannot predict direction for crypto 4h. Same finding as sideways B40 (55.6% OOS on SOL). **ML on OHLCV features is DEAD for both sideways AND bear crypto strategies.**

### Proven dead from B26 (Divergence + Z-score)
- **Hidden bearish divergence (price up + RSI down)** -- Best BTC S=0.27, 50 trades. WR=50%. Divergence is a coincidence signal, not causal. Volume filter crushes trades below significance. BTC WF 3/3 ROBUST but Sharpe far below 0.6.
- **Multi-indicator divergence consensus (RSI + OBV + MFI)** -- DEAD at all consensus levels. 2/3 consensus = 128 trades S=0.07 (random). 3/3 consensus = 5 trades (not significant). OBV/MFI are redundant with RSI -- all measure same momentum weakness.
- **Z-score mean reversion (overextended bounce)** -- Best BTC S=0.26, 269 trades. High Z threshold = fewer but not better trades. Volume filter kills performance. Bear bounces that appear "statistically extreme" often continue. Momentum > reversion in crypto.
- **Divergence-based entry concepts for crypto 4h bear shorts** -- ENTIRE FAMILY IS DEAD. Hidden divergence and z-score both max out at ~0.25 Sharpe on BTC. The fundamental problem: price-indicator divergence in crypto is noise, not signal. Crypto doesn't mean-revert during bear bounces the way equities do.

### Proven dead from B25 (Ehlers DSP Family)
- **Fisher Transform peak/rollover** -- ALL negative Sharpe, all 3 assets, 2 iterations. Both threshold=0.8 (peak) and threshold=0.0 (zero-cross) dead. Fisher normalization doesn't predict reversals in crypto.
- **MAMA/FAMA death cross** -- ALL negative Sharpe, 3 iterations. Hilbert Transform adaptive MA crossover is random for crypto bear shorts. Even with all filters disabled (133+ trades), near-zero Sharpe.
- **Cyber Cycle bandpass filter** -- best SOL S=0.46, comp 41.2. Below 0.6 Sharpe threshold. Isolates real cycle turns but WR stuck at ~50%. Adding EMA death cross HURT (comp 38.7). Cycle-based signals fire too frequently without directional edge.
- **Ehlers DSP indicators for crypto 4h bear shorts** -- ENTIRE FAMILY IS DEAD. Fisher, MAMA/FAMA, and Cyber Cycle all fail. DSP concepts designed for smooth equity/forex cycles don't translate to crypto's violent, gap-filled regime shifts. Do NOT test Sinewave, Hilbert, Decycler, Roofing Filter, or other Ehlers indicators for bear shorts.

### Proven dead from sideways B26 (3 strategies, 6 iterations)
- **SHORT above SMA200** -- ALL negative Sharpe on all assets. Uptrend gravity dominates.
- **CCI(60) slow filter on shorts** -- blocks good entries, worse Sharpe
- **Symmetric params (copy from longs)** -- S=0.14, completely dead
- **SOL CCI-based shorts** -- all configs dead (sideways CCI entry doesn't work for SOL shorts)
- **ETH CCI-based shorts** -- dead in sideways pipeline (but Groq ETH shorts with RSI/momentum work!)

### Proven dead from B2
- **Higher R partial thresholds (1.5/2.5/3.5R)** -- marginally worse than 1.2/2.0/3.0, much worse than ultra-fast 0.5/1.2/2.0
- **Over-aggressive loser cut (bar 2 R<-0.5)** -- trades need at least 3 bars to develop
- **Trail end 0.2** -- neutral on ETH, slightly hurts BTC. 0.3 is optimal.
- **Dynamic max hold for winners** -- hurts bear strategies (tried and reverted)
- **Volume 1.5x on LowerHighPattern** -- killed Sharpe from 71.6 to 42.7. Even with structural entry gates, volume 2.0x is essential.
- **Shorter high window [-8:-3]** -- adds low-quality trades, hurts ETH/SOL
- **Shorter low lookback (10 bars)** -- worse quality structural breakdowns

### Proven dead from B3
- **Post-partial trail tightening** -- 0.7x multiplier after partial1 killed comp to 71.9. Cuts winners short.
- **Non-linear trail decay** -- quadratic (79.8) and sqrt (74.2) both worse or neutral vs linear (80.2). Linear is optimal.
- **Trail end values below 0.3** -- 0.1, 0.2, 0.3 all give identical comp 80.2. Trail end is a dead parameter.
- **Quiet trail start 1.2x** -- too tight, comp 78.3. 1.5x is the sweet spot.
- **BE at 0.5R with ultra-fast partials** -- too early, comp 74.3. Tightens stop before 0.5R partial locks profit.
- **ATR targets 2.0/3.0** -- too permissive, comp 76.4. 1.5/2.5 is optimal with ultra-fast partials.
- **AccelBreakdown on BTC** -- S=0.47, comp 42.4. Does not beat StructuralFade (S=0.87). AccelBreakdown is ETH-specific.
- **Volume 1.5x on BTC** -- comp 34.6, ETH cratered to 50.0. Volume 2.0x essential for ALL assets.
- **Looser ROC -3.0 for BTC** -- comp 29.9. More trades but lower quality. Tighter is better for BTC.

### Proven dead from B21
- **Dual regime filter for SOL** -- NEUTRAL (+0.0 comp). Single-ROC scaling already captures all regime-filtering benefit. SOL's 4-signal entry quality filters bull-period noise through per-signal gates.
- **SOL risk allocation rebalancing** -- 81-combo sweep found +0.2 comp maximum. Sequential iteration from B14 is near-optimal.
- **SOL Signal A entry parameter tuning** -- 108-combo sweep confirms baseline is already optimal. RSI_MAX=45, EMA=50, PROX=0.008, REJ=0.985 are converged. No entry parameter changes improve composite.
- **SOL parameter optimization (general)** -- 3 independent sweeps (189 combos) across regime filter, risk allocation, and entry params all confirm SOL at convergence.

### Proven dead from B24
- **Bearish Fair Value Gap (FVG) retest shorts** -- Dead on ALL assets (BTC S=-0.90, ETH S=0.08, SOL S=0.14). The imbalance zone (gap between candle A low and candle C high) doesn't act as reliable resistance on 4h crypto. FVG zones are too narrow, price blows through them. Concept fundamentally flawed for this timeframe.
- **BOS (Break of Structure) Retest** -- BTC only 14 trades in 5 years (below 20-trade threshold). Phenomenal quality when it triggers (S=1.09, WR=93%, DD=-0.94%, WF 3/3 ROBUST) but too rare. Any widening of retest distance kills quality (0.65 ATR: S drops to 0.69, 0.8 ATR: S drops to 0.42). ETH/SOL dead.
- **Liquidity Sweep on ETH** -- Walk-forward WEAK (51-66% ratios across all 3 splits). In-sample S=1.21 but test degrades significantly. Pattern may be regime-dependent. Volume filter adjustment (1.0->1.2) made things worse.

### Proven dead from B23
- **BTC 2-signal portfolio (PanicCascade + MACDDecay)** -- All 5 risk allocations tested. Best (P=2%+M=0.5%) gives identical Sharpe (1.170) but lower return (39.8 vs 45.8). MACD trades dilute portfolio quality. BTC bear is single-signal only (4 different second signals all fail).
- **MACD exit sweep (standalone)** -- 108-combo sweep found +1.2 comp (67.8->69.0) but MACD's Sharpe ceiling (~1.05) is fundamentally below PanicCascade (~1.17). Cannot be BTC production strategy.
- **MACD histogram filter on PanicCascade** -- Removes 8 trades of average quality, comp 73.4 vs 74.2. MACD is almost always negative when PanicCascade fires -- no discriminative power.
- **Risk amplification on BTC bear (2.5-3.0%)** -- Sharpe degrades faster than return grows. All risk levels above 2.0% are worse.
- **STOP=1.3 on PanicCascade (with or without MACD filter)** -- Confirmed DEAD again. STOP=1.5 is optimal for panic entries (need wider stops for volatile entries).

### Proven dead from B22
- **Cross-asset BTC weakness -> alt shorts** -- Loading BTC data as extra columns to trigger SOL/ETH shorts. SOL negative Sharpe, BTC self-referential only S=0.56. Walk-forward all negative. Cross-asset signals don't work for bear shorts.
- **1h timeframe for bear shorts** -- AccelBreakdown on 1h: all negative Sharpe across BTC/ETH/SOL. EmaRejection on 1h: S=0.25, all WEAK walk-forward. Too much noise for bear shorts. 4h remains optimal.
- **RSI Failure Swing on SOL** -- SOL comp 45.2 (FAIL). Train Sharpe near zero (0.18-0.24), pattern only works in recent SOL data (post-2023). Walk-forward suspiciously high ratios (300-570%). RSI Failure Swing is ETH-specific.
- **STRUCT_SHIFT=6 for MACD BTC** -- comp 62.2 vs STRUCT_SHIFT=8 at comp 67.8. Too short lookback loses structural quality.

### Proven dead from B9
- **Multi-signal BTC bear (StructuralFade + EmaRejection)** -- 114 trades but WR=60.5%, S=0.957. Walk-forward 70/30=33% WEAK. EmaRejection adds junk trades on BTC.
- **Multi-signal BTC bear (StructuralFade + AccelBreakdown)** -- 175 trades at ROC -4.0, walk-forward 70/30=23% WEAK. 132 trades at ROC -6.0, walk-forward ALL WEAK (43/56/37%). AccelBreakdown doesn't generalize on BTC even as secondary signal. BTC bear is single-signal only.
- **Removing partials from BTC StructuralFade** -- WR drops 68.3% to 56.5%, trades drop 63 to 46 (!!). Partials enable re-entry by freeing position. Without them, positions stay full and block new entries.
- **Removing time-decay trail** -- fixed trail at 1.5x ATR loses quality trades. Time-decay (1.8->0.3 over hold period) is earning its value.
- **Removing quiet/vol regime split** -- In-sample S improves to 1.123 (looks great!) but walk-forward degrades from 79% to 71%. The regime split adds genuine out-of-sample value. Misleading in-sample improvement.
- **STRUCT 17 + no-vol-split combination** -- Each improvement works alone but they COUNTERACT when combined (S=1.050, WF all weak). STRUCT 17 standalone is the correct production config.
- **VOL 1.5 walk-forward** -- 84 trades, S=0.958 in-sample but WF 70/30=11% WEAK. Added trades don't generalize at all.
- **VOL 1.5 + STRUCT 15 walk-forward** -- 88 trades but WF ALL WEAK (9/24/27%). Worst walk-forward of any combo tested.
- **RSI fade level 45** -- 130 trades, S=0.482. Below-45 RSI entries are low quality (price already in freefall, bounces imminent).
- **RSI lookback 4-5** -- S drops to 0.728-0.828. Wider lookback catches trades where RSI faded 4-5 bars ago, but these are stale signals.

### Proven dead from B13
- **Risk 1.5% on ExpandingBody** -- return dropped 32%->22.6%, comp 60.2->55.1. ExpandingBody has high WR (67-75%), supports higher risk.
- **Volume mult 2.5 on ExpandingBody** -- too strict, trades 70->49, comp 60.2->56.4. 2.0x is the universal floor.
- **BE=0.2 for SOL** -- too aggressive, comp 68.1->63.7. Stops out trades that would recover. 0.3 is the sweet spot.
- **Risk 3.0% on ExpandingBody** -- comp 70.1 (barely below 2.5%'s 70.2). Higher DD (-5.63 vs -4.79) for near-identical composite. 2.5% is the sweet spot for ExpandingBody.
- **Max hold 8/7 + ATR target 2.0 for SOL** -- comp 66.0->65.1. SOL shorts need the full 10/9 hold and 2.5 ATR target. Confirmed standard values are correct.
- **RISK_B=1.2% in multi-signal** -- comp 75.2->75.0 (degradation). Sharpe drops too much (1.175->1.142) for +4.4% return gain. 1.0% TSI risk is optimal.
- **Previous B12 SOL exit params (BE=0.6, STOP=1.5, P1R=1.2)** -- SUPERSEDED by sweep-discovered params (BE=0.3, STOP=1.3, P1R=1.0). The B12 params were a local optimum from sequential iteration, not the global optimum.

### Proven dead from B12
- **Momentum cascade (RSI+MACD+ROC simultaneous flip)** -- SOL comp 42.7 ceiling across 3 iterations, WF ALL WEAK. Multi-indicator agreement doesn't create edge for SOL shorts.
- **BB compression + breakdown on SOL** -- S=0.085, 26 trades, negative train Sharpe on ALL WF splits. BB squeeze pattern doesn't exist in SOL's bear structure.
- **Volume climax with tighter conviction (body 2.0x, vol 3.0x)** -- SOL only 55 trades, WF ALL WEAK (negative test Sharpe). Over-filtering kills the concept.
- **Volume climax with relaxed filters (body 1.2x, vol 2.0x) on SOL** -- S=0.287, DD=-9.24%. Relaxing adds bad trades on SOL. Only works for ETH.
- **TSI_THRESH=-10 for SOLTSIDecay** -- filters out good entries. S=0.611→0.335, DD WORSENED. -5 is correct.
- **Tighter VOL_RATIO 2.5 + STRUCT_SHIFT 8 for TSI Decay** -- over-filtered (88 trades, S=0.583, WF ALL WEAK). Baseline filters are correct.
- **Earlier partials (P1R=1.0, P2R=1.5) for TSI Decay** -- SOL S=0.844→0.800. Locks in profits too early.
- **Tighter trail start (1.5/1.8) for TSI Decay** -- SOL S=0.844→0.695. Captures profits too quickly.
- **RSI<45 on volume climax** -- no effect (S=0.455→0.451). Volume climax entries already have low RSI by definition.

### Proven dead from B14
- **Universal exits on EmaRejection** -- comp drops from 70.5 (B12 optimal) to 60.6 (universal). High-quality entry needs B12 params (STOP=1.5, BE=0.6). Universal params (STOP=1.3, BE=0.3) are only for medium-quality entries.
- **STOP 1.2x for B/C signals** -- comp 76.5->69.2. Too tight for SOL crypto 4h (confirmed earlier finding: 1.2x dead for crypto).
- **B/C trail 0.9/1.1** -- comp 77.6->76.1. Trail below 1.1/1.3 cuts winning trades. 1.1/1.3 is optimal.
- **A trail tightening 1.5/1.7** -- comp 77.6->76.2. EmaRejection needs wide trail (1.8/2.0). Confirmed B12 trail params are optimal for high-quality entries.
- **B/C BE=0.1** -- comp 77.9->77.5. BE below 0.15 is too aggressive. 0.15 is optimal.
- **B/C P1R=0.5** -- comp 78.9->78.9 (flat with 0.6). P1R between 0.5-0.6 is insensitive. Keep 0.6 for cleaner code.
- **B/C hold 9/8** -- comp 78.9->78.8. Flat vs 10/9. 10/9 is confirmed optimal.
- **A hold 10/9** -- comp 78.9->78.1. EmaRejection needs longer hold (12/11). Confirmed B12 hold is optimal.
- **B risk 1.5%** -- comp 76.5->74.5. Higher B (TSI Decay) risk adds too much noise. 0.5% is optimal (sweep confirmed).
- **POS_CAP 0.7 for bear shorts** -- top 10 sweep combos all have CAP=0.5. Unlike bull/sideways, shorts don't benefit from higher position cap. 0.5 is optimal.

### Proven dead from B19
- **SIG2 window/threshold tuning** -- ALL insensitive on ETH. SIG2 (LowerHighPattern) is masked by signal priority (SIG1/SIG3/SIG4 fire first). HIGH_WIN_START 12/14, HIGH_WIN_END 3/5, LOW_WIN_START 14/18/22, RSI_THRESH 45/47/50 all identical or worse.
- **SIG1_STOP_MULT 1.1** -- too tight, S=2.003 (from 2.145). Extra stop-outs on momentum breakdowns.
- **SIG1_STOP_MULT 1.3** -- too wide, S=2.082 (from 2.145). Position sizing smaller for no gain.
- **SIG2_STOP_MULT 1.3** -- worse than 1.5 for structural entries (S=2.071 vs 2.162). Structural patterns need room.
- **SIG3_STOP_MULT 1.4** -- worse than 1.3 (S=2.161 vs 2.162). 1.3 is the sweet spot for MFI distribution.
- **SIG4_STOP_MULT 1.1** -- much worse (S=2.023, WF degraded to 95/89/81%). RSI failure swings need room.
- **SIG4_STOP_MULT 1.4** -- worse Sharpe (2.132), better DD (-3.97) but WF degraded (108/96/87%). 1.3 is optimal.
- **QUIET_TRAIL_END 0.25 or 0.35** -- both identical to 0.3. Trail end is a dead parameter.
- **HOLD_Q 12** -- worse (S=2.065). 11 is uniquely optimal (+1 bar lets winners run but +2 lets losers linger).
- **HOLD_V 10** -- worse (S=2.092). 9 is still optimal for volatile regime.
- **BE_R 1.0** -- worse composite (S=2.047). WF excellent (122/111/100%) but IS Sharpe drops too much.
- **P1R 0.15 or 0.25** -- both worse than 0.2. P1R=0.2 confirmed optimal.
- **P1_PCT 0.65/0.70** -- diminishing returns. 0.60 is the sweet spot (0.65 = S=2.147, 0.70 = S=2.142).
- **P2R 1.0 or 1.4** -- both worse than 1.2. Confirmed optimal.
- **P3R 1.8** -- identical to 2.0. Keep 2.0 for simplicity.
- **DEEP_LOSER_BAR 4** -- identical to 3. Keep 3 for faster loser removal.
- **P2_PCT 0.65** -- identical to 0.60. Keep 0.60.
- **P3_PCT 0.60** -- identical to 0.55. Keep 0.55.
- **VOL_ATR_TARGET 2.1** -- worse (S=2.042). 2.3 is optimal.

### Proven dead from B18
- **ATR percentile entry gate (filter)** -- blocks good trades. 30%=comp 85, 15%=comp 89, 5%=comp 94.7, 2%=identical to no gate. Signal-level volume ratio already captures volatility quality.
- **ATR percentile vol-scaled risk** -- adds noise to position sizing. 0.8-1.2x range comp ~94, 0.9-1.1x comp ~95. Flat 1.2% risk is optimal.
- **Signal risk rebalancing** -- only +0.1 comp at best (S1/S4=1.25% vs S2/S3=1.15%). Equal-risk is near-optimal. All 4 ETH signals contribute similarly.
- **SIG1_ROC_THRESH -3.5 or -4.5** -- -4.0 is optimal. -3.5 adds low-quality trades, -4.5 removes good ones.
- **SIG2_RSI_THRESH 43 or 45** -- not binding at all (identical results to 47). Already filtered by other signal checks.
- **SIG3_MFI_THRESH 28 or 32** -- 30 is optimal. 28 catastrophic (comp 89.4), 32 slightly worse.
- **SIG4_OLD_PEAK 56 or 58** -- 57 is optimal. 56 adds marginal trades, 58 removes too many.
- **SIG4_RSI_ENTRY_MAX 46** -- way too tight (comp 89.0). 48 is optimal.
- **SIG4_BOUNCE_MIN 42** -- worse (comp 92.7). 40 is optimal.
- **SIG1_STRUCT_SHIFT 7 or 9** -- 8 is optimal. Both worse (comp 92.2/93.3 vs 93.3 baseline with OLD_PEAK).
- **SIG2_ADX_THRESH 18** -- worse (comp 92.0). 15 is optimal.
- **SIG4_OLD_WIN_SHIFT 5 or 8** -- 7 is uniquely optimal. Shift of 6/8 both significantly worse. Sweet spot.
- **SIG4_OLD_WIN_SIZE 12** -- worse (comp 93.1). 10 is optimal.
- **SIG3_STRUCT_SHIFT 17 or 20** -- both identical to baseline. 19 is uniquely better (+0.5 comp).
- **SIG3_VOL_LB 20** -- worse (comp 92.0). 23 is optimal.
- **SIG3_MFI_PERIOD 11, 12, 14, 15** -- 13 is uniquely optimal. 12 has higher Sharpe but worse DD. 14 has better DD but lower Sharpe. 13 gets both right.
- **SIG2_RSI_PERIOD 14** -- worse (S=1.953). RSI 17 is optimal for all RSI uses.
- **SIG4_RSI_PERIOD 14** -- much worse (S=1.774). RSI 17 is optimal for failure swing detection.
- **SIG1_ROC_PERIOD 8** -- worse (S=1.938). ROC(10) is optimal for AccelBreakdown.

### Proven dead from B20
- **SOL Signal A exit tightening** -- TRAIL_QS 1.8->1.5, TRAIL_VS 2.0->1.8, HOLD_Q 12->13, ATR_TARGET 2.5->2.3 all HURT SOL Signal A (comp 80.4->75.8). B12 high-quality exit params are specifically tuned and optimal.
- **SOL entry micro-tuning (TSI R=20/S=10, struct shift 8, EMA 10, proximity 0.010)** -- ALL hurt quality. SOL's higher volatility requires slower indicator periods. Opposite of ETH B18 where faster periods helped.
- **STOP_BCD 1.2 on SOL** -- comp dropped 82.2->75.0. SOL needs 1.3x BCD stop (more volatile than ETH).
- **P1R_BCD 0.4 on SOL** -- comp dropped 82.2->80.7. Earlier first partial on BCD clips too many winners.
- **BE_BCD 0.25 on SOL** -- comp dropped 82.2->79.9. Too late for break-even on medium-quality signals.
- **HOLD_V_BCD 10 on SOL** -- identical to 9. HOLD_V is insensitive.
- **P3_PCT 0.60 on SOL** -- identical to 0.50. P3_PCT is insensitive (few trades reach P3R).
- **TRAIL_END_BCD 0.25 on SOL** -- identical to 0.30. Trail end is insensitive.
- **DEEP_LOSER_BAR 3 on SOL** -- identical to 2. Deep loser timing is insensitive on SOL.
- **Combined Signal A + BCD exit changes on SOL** -- comp 77.1 (worse than either alone). Signal A changes dominate negatively.

### Proven dead from B17
- **Quality-stratified exits on ETH** -- Both directions (AccelBreakdown=HIGH and RSI FS=HIGH) degraded composite. ETH's 4 signals are too homogeneous (unlike SOL where EmaRejection differs from TSI Decay). comp 89.6/89.1 vs 90.1.
- **REGIME_SCALE 0.5 or 0.7** -- 0.6 is optimal (comp 89.8/89.9 vs 90.1). With dual regime filter active, still 0.6 is best (comp 92.2 vs 92.8).
- **DEEP_LOSER_BAR 4** -- neutral (comp 89.9). DEEP_LOSER_BAR 3 is optimal.
- **MOD_LOSER_BAR 5 or 7** -- both worse (comp 86.3/88.6 vs 90.1). bar 6 is optimal.
- **PARTIAL2_R 1.0 or 1.5** -- both worse (comp 89.4/89.4 vs 90.1). 1.2 is optimal.
- **MACD Histogram Decline as 5th ETH signal** -- even at 0.3% risk with hist<0 + vol 2.5x, extra trades are below average quality. comp 92.5 vs 92.8 without MACD. 4 signals is optimal for ETH.
- **SHORT_ROC_PERIOD 40, 60, 100** -- ROC(50) is the optimal dual regime period. 40 too noisy, 60 too slow, 100 barely fires.
- **SHORT_BULL_THRESH 2.0** -- blocks too many good trades, comp 90.5. 3.0 is optimal.
- **SHORT_BULL_THRESH 4.0 or 5.0** -- catches too few dual-bull conditions (comp 92.3 vs 92.8). 3.0 is optimal.
- **DUAL_SCALE fractional values (0.05-0.4)** -- all worse than DUAL_SCALE=0 (block entirely). Optimal is binary: either block or full risk.

### Proven dead from B16
- **Quality-stratified risk on ETH 4-signal** -- SIG1_RISK 0.015-0.018 with SIG3_RISK 0.006-0.008 gives higher return (92-101%) but lower composite (89.3-89.7 vs 90.1). Return cap in composite formula means extra return doesn't help.
- **POS_CAP 0.7 on ETH 4-signal** -- comp 88.8 (from 90.1). Confirmed POS_CAP=0.5 dominates for ALL bear shorts.
- **PARTIAL1_R 0.15 on ETH** -- too aggressive, comp 89.7 (from 90.1). Clips runners.
- **PARTIAL2_R 1.0 / PARTIAL3_R 1.5 on ETH** -- tighter cascade clips profits, comp 89.3. 1.2/2.0 is optimal.
- **BE_R 1.0 on ETH** -- comp 88.7 (from 90.1). WF improved (126/102/101%) but return lost. 1.2 is optimal composite balance.
- **OLD_PEAK 50 on RSI Failure Swing** -- adds too many low-quality trades. ETH comp 79.3 (from 89.9). 55 is optimal.
- **No volume on RSI Failure Swing (VOL_MULT=0)** -- disaster. ETH comp 77.0, WF 2/3 WEAK. Volume 1.5x ESSENTIAL.
- **RISK_D tuning on SOL 4-signal** -- 0.010 vs 0.015 vs 0.020 barely matters (comp 80.4/80.2/79.9). Only 8 new trades.
- **Priority order change on SOL 4-signal** -- A->B->D->C vs A->B->C->D identical (comp 80.2 vs 80.4). Signal overlap dominates.

### Proven dead from B15
- **RSI Bounce Fade on all assets** -- "RSI was recently overbought, now declining" has ZERO discriminative power. BTC S=-0.12, ETH S=0.12, SOL S=-0.51. Walk-forward catastrophic (-130% to -395%). Volume filter counterproductive (high volume on bounce = STRONG bounce = bad for shorts).
- **RSI Failure Swing on SOL** -- SOL train Sharpe negative on all walk-forward splits. The signal only works on ETH.
- **Volume 2.0x on RSI Failure Swing** -- dropped ETH comp from 82.4 to 66.1 and killed walk-forward (3/3 WEAK). First entry where 2.0x volume is NOT optimal. RSI structural signals don't need volume conviction.
- **Risk 2.5% on MicroBreakdown** -- comp dropped (54.6->54.2). Higher risk adds DD without proportional return gain.
- **EMA 8 for MicroBreakdown** -- too noisy (93 trades, WR 64.5%, comp 49.8). EMA 12 is optimal (41 trades, WR 70.7%, comp 54.8).
- **EMA 20 for MicroBreakdown** -- too few trades (35), return drops. Starts overlapping with EmaRejection territory (EMA 50).
- **STOP 1.5x for MicroBreakdown** -- comp dropped (54.8->53.1). Medium-quality SOL entries work better with 1.3x stop.
- **OLD_PEAK 53 on RSI Failure Swing** -- more trades (186 vs 171) but lower quality, ETH comp dropped 82.4->77.7.
- **RSI_ENTRY 45 on RSI Failure Swing** -- too tight, ETH comp dropped 82.4->72.5.

### Proven dead from B11
- **ADX 15 on SOL EmaRejection** -- added junk trades (50->78), DD worsened -3.91 to -10.11, S=0.741. ADX 20 essential for SOL.
- **Wider proximity (0.010) on SOL** -- adds low-quality entries. Baseline 0.008 is optimal.
- **P1R 0.5 on SOL EmaRejection** -- too aggressive for SOL's violent bounces. Walk-forward degraded 3/3->2/3.
- **Tighter stop 1.3x on SOL EmaRejection** -- more stop-outs, comp 66.6->66.2. SOL needs 1.5x.
- **Wider rejection (0.990) on SOL** -- adds junk. 0.985 is optimal.
- **Wider vol trail (2.5) on SOL** -- neutral to slightly worse. 2.0 is optimal.
- **Daily BTC bear (ROC momentum)** -- S=0.119 across all 4 iterations. BTC daily shorts dead across ALL concepts (B7 StructuralFade+MFI, B8 AccelBreakdown, B11 ROC).
- **Looser daily entry (ROC -1.5, struct 5, vol 1.0)** -- added junk everywhere (SOL S=0.943->0.650).
- **Tighter daily entry (ROC -3.0, RSI<45, vol 1.5)** -- killed trade count without helping quality (SOL S=0.775).
- **Wider daily exits (stop 2.0, ATQ 3.0/4.0)** -- too permissive, profits given back (SOL S=0.542).
- **Removing daily volume filter** -- DISASTER: SOL S=0.943->0.332. Volume essential even on daily (confirmed B7).

### Proven dead from B10
- **ReliefRallyFade (Stochastic bounce fade)** -- BTC S=-0.693, ETH S=-0.556. Entering SHORT at the top of a relief rally using Stochastic K overbought reversal does NOT work for crypto. Bounces are unpredictable, no reliable "overbought" level for short entries. Killed immediately (no optimization).
- **Shorter holds for PanicCascade (12/10)** -- S=0.932, WF degraded 3/3→2/3. Panic entries need full 15/13 bar hold to develop. Unlike StructuralFade where 15/13 was already the baseline, PanicCascade is MORE hold-sensitive.
- **BE_R=1.0 + QTS=2.0 on PanicCascade** -- Zero effect (S=0.976 vs 0.980). Exit optimization is entry-specific. StructuralFade sweep results do NOT transfer.
- **P1R=0.5 on PanicCascade** -- adds trades (92→101) but lowers Sharpe (0.980→0.954). Earlier partials hurt PanicCascade.
- **Faster loser cut (bar5 R<-0.5) on PanicCascade** -- comp dropped from 65.7 to 62.9. Panic entries recover differently than structural fade.
- **BE_R=0.6 for BTC StructuralFade** -- avg comp 56.7 (same as 0.8). Only BE_R=1.0 separates from the pack (58.2).
- **ATQ=1.5 for BTC StructuralFade** -- avg comp 52.5 (worst). Holds trades too long, profits given back.
- **QTS=1.4 for BTC StructuralFade** -- avg comp 54.9 (worst trail start). Too tight in quiet periods.

### Proven dead from B8
- **Daily ETH AccelBreakdown** -- S=0.51 ceiling across 4 iterations. ETH daily moves too smooth for momentum entries. Tested: acceleration check, RSI<45, ROC(5) -3.0, struct 5 -- all hurt or neutral. Best iter (no accel, no RSI, ROC(5) -2.0, struct 5) still only S=0.51. Daily ETH shorts DEAD across all entry concepts (B7 StructuralFade/MFI + B8 AccelBreakdown).
- **B3-B6 exit architecture on BTC** -- Ultra-fast partials P1R 0.3 (S=0.56), three-tier loser cut (S=0.64), stop 1.2x (S=0.88), risk 0.012 (S=0.56) -- ALL hurt BTC. BTC needs B1-era simple exits. Only regime filter transfers.
- **Grid sweep overfit on BTC** -- 81 combos found loser bar 7 R<-0.9 as dominant parameter (in-sample S=1.15-1.20). But walk-forward degraded to 57-67% (vs sequential S2's 79%). The deep loser threshold fits specific BTC patterns that don't generalize. Sequential iteration is more robust for BTC.
- **Stop 1.2x on BTC** -- S=0.88 (vs 1.016 at 1.3x). Too tight for BTC's larger wicks. BTC needs 1.3x.
- **Stop 1.4x on BTC** -- tested in grid sweep, consistently worse than 1.3x. BTC stop sweet spot is exactly 1.3x.
- **ATR targets 1.5/2.5 on BTC** -- S=0.83 (vs 1.063 at 1.2/2.0). BTC profits are smaller, need lower targets.
- **Max hold 13/11 on BTC** -- S=0.98 (vs 1.063 at 15/13). BTC patterns develop slower than ETH, need longer hold.
- **Vol ratio 2.0 on BTC** -- S=0.95 but only 40 trades (vs 63 at 1.7). Too strict, kills trade count without proportional quality gain.
- **Vol ratio 1.5 on BTC (in grid sweep)** -- in-sample S=1.155 (looks great) but walk-forward 57%. Looser vol = more trades = overfits.
- **P1R 0.5 on BTC** -- S=1.003 (vs 1.063 at 0.8). Too aggressive for BTC's slower moves. BTC profits develop gradually.
- **Loser cut bar 7 R<-0.9 on BTC** -- In-sample dominant parameter but walk-forward WEAK. Bar 6 R<-0.7 is more robust.

### Proven dead from B7
- **Daily StructuralFade (RSI fade on daily)** -- ETH negative in ALL 3 iterations. RSI fade needs 4h resolution. SOL only asset with positive result (comp 42.4 at best, 23 trades).
- **Daily MFI Distribution** -- BTC/SOL negative, ETH S=0.004 (essentially zero). MFI on daily is pure noise.
- **Daily BTC/ETH shorts with ANY pattern** -- only simple momentum (ROC<-2.0 without acceleration) works on daily, and ONLY on SOL.
- **SMA100 daily gate** -- BTC DD=-12.5%, worse than SMA200 on all assets. Adds junk trades.
- **Dual portfolio on same asset (ETH)** -- Record + MACDDecay on ETH: combined S=1.37 vs Record S=1.60. 99% candle overlap. Separate capital on correlated strategies wastes capital.
- **Tighter daily exit params** -- hold 8/6 + trail 1.5/2.0 killed SOL from comp 55.4 to 43.2. Daily needs wider exits than 4h.
- **ATR targets 3.0/4.0 on daily** -- too wide, profits given back. 2.5/3.5 is optimal.

### Proven dead from B5
- **FourSignalBear (4th signal in portfolio)** -- VolExpansionBreak adds only 8 trades on ETH. Zero diversification. Higher risk (1.5%) makes portfolio worse. Low-quality 4th signal dilutes portfolio Sharpe.
- **Regime-adaptive exits** -- 4 iterations: aggressive bull exits hurt comp, moderate diffs converge to S1. B3 exits are globally optimal. S=1.34 at best vs S1's 1.41.
- **ADX trend-following for crypto shorts** -- BTC/ETH always negative Sharpe (3 iterations). Mid-trend DI entries get caught by bounces. Only SOL slightly positive (S=0.60) and only in baseline config.
- **Fast MACD (8/17/6)** -- comp 73.4 (vs 74.4 at standard 12/26/9). Faster signals = noisier, worse quality.
- **RSI filter on MACDDecayBear** -- redundant with MACD histogram + structural breakdown. No improvement.
- **Vol ratio 1.5x on MACDDecayBear** -- comp 45.5, 361 trades. Too many low-quality trades. 2.0x essential (universal finding).
- **Stop 1.5x on MACDDecayBear** -- comp 74.6 vs 78.0 at 1.3x. Wider stop = smaller position = less return.
- **Struct shift 6 for MACD** -- comp 76.1 (vs 78.0 at shift 10). Too recent breakdown, noisy.
- **Struct shift 12 for MACD** -- comp 76.2 (vs 78.0 at shift 10). Too old breakdown.

### Proven dead from B6
- **Quality-scaled risk for bear** -- 4 configs tested (risk range 0.010-0.018 down to 0.010-0.014). All within 0.7 comp of flat 0.012 risk. Wider range = more return but proportionally more DD (Sharpe unchanged). Narrower range = converges to flat. Same as sideways B20. Flat risk 0.012 is optimal.
- **Further 4h parameter tuning** -- Grid sweep + walk-forward prove the strategy is at near-optimum. 46 combos across 4 parameter pairs, only 3 parameters had meaningful room (stop, partial1_R, risk), and their synergy was already found. Diminishing returns territory.

### Proven dead from B4
- **Failed bounce (dead cat bounce) pattern** -- NO statistical edge. 462 trades at negative Sharpe with volume removed. The pattern doesn't predict future downside. KILLED after 4 iterations.
- **Higher AccelBreakdown risk (2%) in multi-signal** -- comp 77.8 vs 79.3. More DD without proportional Sharpe gain. Equal risk is optimal.
- **MFI thresh 35** -- too loose, ETH comp 77.4 (vs 79.3 at 30). Dilutes MFI signal quality.
- **Higher ATR targets 1.8/3.0 for multi-signal** -- comp 77.9 (vs 79.3 at 1.5/2.5). Takes profits too late.
- **BE 1.0R for multi-signal** -- comp 78.4 (vs 79.3 at 1.2R). 1.2R still optimal.
- **Max hold 12/10 for multi-signal** -- comp 78.2 (vs 79.3 at 10/9). 10/9 still optimal.
- **RSI lookback 5 for StructuralFade** -- comp 40.0. Adds junk trades with too-fast RSI.
- **Stop 1.5x for VolExpansionBreak** -- comp 64.9 (vs 68.4 at 1.3x). Even vol-expansion entries need tight stop.
- **VolExpansionBreak on BTC/SOL** -- BTC comp 35.6, SOL negative. ETH-specific concept.

### Structural dead ends
- Crypto is structurally bullish long-term -- shorts only profit in specific windows (bear markets, corrections)
- SOL recovery bounces are extremely violent -- hardest asset to short
- Bear rallies (20% bounces in bear markets) are the #1 killer of short strategies

---

## Asset Characteristics for Shorts

### ETH -- BEST for shorts (Groq evidence)
- Groq StructuralFade: S=1.46, DD=-1.24% (strongest bear strategy found)
- Lower volatility bounces than BTC/SOL
- Most consistent bear patterns
- 2022 bear: -68% (deep, sustained decline)

### BTC -- Second best
- Sideways B26: S=0.67, +18.5% (CCI-based, below SMA200)
- Groq Panic Acceleration: S=1.19, DD=-2.60%
- Moderate bounces, institutional support levels
- 2022 bear: -65%

### SOL -- Hardest to short (but now 3 viable entries!)
- Recovery bounces are extreme (went from $8 to $260)
- 3 Claude entries work: EmaRejection S=1.192, TSI Decay S=1.063, ExpandingBody S=1.021
- **Universal SOL exit params (B13): BE=0.3, STOP=1.3x, P1R=1.0** -- confirmed entry-agnostic
- 2022 bear: -94% (deep but bounces are violent)
- SOL is the active grinding target (3-signal portfolio next)

---

## Buy & Hold Baselines (for context)

| Asset | B&H Return (2021-2026) | B&H Max DD | 2022 Bear | 2025 |
|-------|------------------------|-----------|-----------|------|
| BTC | +135% | -76% | -65% | flat |
| ETH | +169% | -81% | -68% | -34% |
| SOL | +5,422% | -97% | -94% | -34% |

2022 is where SHORT strategies MUST shine. If it doesn't profit in 2022, it's not a real bear strategy.

### B4 Yearly Deep Dive (validated)
- **2022 is the validation year**: All B4 strategies show peak WR and PnL in 2022 across all assets. ETH S3 hit 91.4% WR (32/35 wins). S2 multi-signal: ETH +$220K, BTC +$116K, SOL +$111K.
- **ETH is most consistent for shorts**: S2 ETH profitable EVERY year (including 2023 and 2025). S3 ETH profitable 5/6 years.
- **SOL 2021 is kryptonite**: SOL's 10,000% rally in 2021 destroys shorts. S3 went 0/4, S2 went 11/21 (52.4%).
- **Multi-signal (S2) has best consistency**: WR never drops below 60.9% on any asset/year (except SOL 2021). Best risk-adjusted strategy.
- **VolExpansionBreak (S3) has highest peak WR (91.4%)** but worst tails (0% SOL 2021, 35.3% SOL 2025). Regime-specific.
- **2023 (bull year) is hardest**: WR drops 10-15% across all strategies. S1 BTC 40% WR in 2023. Shorts struggle in bull.
- **2025 is mixed**: ETH S2 +$172K (bear correction profitable). BTC S3 -$68K (range market hurts vol expansion). Year quality depends on entry type.

---

## Qualification Gates (bear-adjusted)

| Metric | Threshold | Notes |
|--------|-----------|-------|
| Return % | > 0% | Any profit from shorts is good |
| Sharpe Ratio | > 0.6 | Shorts are harder, lower bar initially |
| Max Drawdown | > -10% | CFT total DD limit |
| Trade Count | >= 20 | Statistical significance |

Target: S > 1.0 by B5. Groq StructuralFade ETH S=1.46 is the benchmark.

---

## CFT Prop Firm Constraints (reference)

- Phase 1: 8% profit target, Phase 2: 4%
- Daily DD: 5% max (from starting balance at 12:05 AM UTC)
- Total DD: 10% max (fixed, from initial balance)
- Min 5 trading days per phase, no time limit
- Platform: Bybit API
- Daily profit cap: $10,000/day

---

## Batch History

### Bear Batch 1 (2026-03-04)
- S1: StructuralFade - QUAL (BTC +27.6%, S=0.87, comp 58.3) -- RSI fade + structural breakdown
- S2: EmaRejection - QUAL (SOL +31.6%, S=0.98, comp 62.2) -- EMA50 rejection + ADX/DI trending
- S3: AccelBreakdown - QUAL (ETH +72.4%, S=1.08, comp 72.5) -- Accelerating ROC + structural breakdown [RECORD #1]
- Qualifiers: 3/3
- Key findings: ALL 3 strategies qualify! Stop 1.3x>1.5x. Volume 2.0x ESSENTIAL. Each strategy best on different asset (BTC/SOL/ETH). Shorter struct shift (8>18) for momentum entries. SOL shorts work with EMA rejection (S=0.98).

### Bear Batch 2 (2026-03-04) -- EXIT INNOVATIONS
- S1: GranularLoserCut - QUAL (ETH +84.8%, S=1.18, comp 74.8) -- Three-tier loser cut + small partials + short hold
- S2: RefinedPartial - QUAL (ETH +75.4%, S=1.22, comp 76.9) -- ULTRA-FAST partials 0.5/1.2/2.0R + three-tier loser cut [RECORD #2]
- S3: LowerHighPattern - QUAL (ETH +64.0%, S=1.10, comp 73.8) -- NEW entry concept: lower high formation + ADX + structural breakdown
- Qualifiers: 3/3 (6/6 total across both batches!)
- Key findings: Ultra-fast partials (0.5R first take) are #1 bear exit innovation (Sharpe 1.18->1.22). Three-tier loser cut +2.3 comp from record. Stop distance is entry-dependent (1.3x for momentum, 1.5x for structural). LowerHighPattern viable second entry. ADX 15>20 for structural patterns. Volume 2.0x still essential everywhere.

### Bear Batch 3 (2026-03-04) -- COMBINING + OPTIMIZATION
- S1: CombinedExit - QUAL (ETH +85.2%, S=1.35, comp 80.2) -- Combined all B2 innovations + BE 1.2R + ATR 1.5x/2.5x + quiet trail 1.5x [RECORD #3]
- S2: TrailTightening - QUAL (ETH +85.2%, S=1.35, comp 80.2) -- Trail experiments: all neutral or worse. Trail is fully optimized.
- S3: BTCAccelBreakdown - FAIL (BTC S=0.47, comp 42.4) -- AccelBreakdown doesn't work on BTC. StructuralFade (S=0.87) still best BTC bear entry.
- Qualifiers: 2/3 (8/9 total across 3 batches)
- Key findings: BE 1.2R synergizes with ultra-fast partials (+3.3 comp). ATR targets 1.5x/2.5x optimal with partials. Trail fully optimized (end insensitive, linear decay optimal, post-partial tightening hurts). AccelBreakdown is ETH-specific. Volume 2.0x universal. BTC needs different entry concept (StructuralFade).

### Bear Batch 4 (2026-03-04) -- MULTI-SIGNAL + NEW ENTRY CONCEPTS
- S1: StructuralFadeB3 - QUAL (BTC +14.2%, S=0.77, comp 49.7) -- StructuralFade entry + B3 exit architecture. Max hold 14/12 optimal for structural.
- S2: MultiSignalBear - QUAL (ETH +72.8%, S=1.32, comp 79.3) -- AccelBreakdown + LowerHighPattern + MFI Distribution, equal 1.5% risk per signal.
- S3: VolExpansionBreak - QUAL (ETH +44.5%, S=0.95, comp 68.4) -- NEW concept: ATR pctile > 0.8 + structural breakdown + RSI<50. Pivoted from FailedBounce (KILLED, no edge).
- Qualifiers: 3/3 (11/12 total across 4 batches)
- Key findings: Multi-signal bear works (equal risk optimal, MFI 30 breakthrough). VolExpansionBreak is a viable NEW entry concept (different candles than AccelBreakdown). Failed bounce pattern has NO edge (killed after 4 iters). BTC multi-signal at comp 58.9 (huge improvement from 33.8 single entry).

### Bear Batch 5 (2026-03-04) -- REGIME FILTER + NEW ENTRY CONCEPT
- S1: RegimeFilterBear - RECORD #4 (ETH +71.4%, S=1.41, comp 81.4) -- MultiSignalBear + ROC(500) regime risk scaling (scale to 60% in bull momentum). 7 iters, best at baseline/iter4.
- S2: FourSignalBear/RegimeAdaptiveExits - FAIL (ETH comp 81.5/81.3 -- no improvement over S1). Two concepts tested: 4th signal adds 8 trades (dead), adaptive exits converge to uniform (dead).
- S3: MACDDecayBear - QUAL (ETH +64.6%, S=1.29, comp 78.0) -- NEW entry concept: MACD histogram declining + structural breakdown. ADXTrendBear killed first (negative Sharpe BTC/ETH). 9 iters total.
- Qualifiers: 2/3 (13/15 total across 5 batches)
- Key findings: Regime filter is a breakthrough (S=1.32->1.41). Regime scale is insensitive (0.4-0.7 all work). B3 exit architecture is globally optimal (adaptive exits dead). ADX trend-following dead for crypto. MACDDecayBear viable new entry (MACD 12/26/9, struct 10, risk 1.5%, vol 2.0). 4th signal in portfolio dead (not enough new trades).

### Bear Batch 6 (2026-03-04) -- GRID SWEEP + WALK-FORWARD + QUALITY RISK
- S1: WalkForward - VALIDATION (ETH: 70/30=118%, 60/40=76%, 50/50=78% -- all ROBUST. Confirms RECORD #4 is not overfit.)
- S2: GridSweep/SweepRecord - RECORD #5 (ETH +67.5%, S=1.60, comp 86.4) -- Grid sweep found 3-way synergy: stop 1.2x + P1R 0.3 + risk 0.012 (+5.0 comp). Walk-forward validated (70/30=102%, 60/40=72%, 50/50=71%).
- S3: QualityScaledRisk - FAIL (ETH comp 86.3 best -- does NOT beat record #5's 86.4). 4 configs all within 0.7 comp of flat risk. Quality scaling is neutral for bear.
- Qualifiers: 1/3 (14/18 total across 6 batches, record count: 5)
- Key findings: Grid sweep is a breakthrough methodology (same as sideways B28). 3-way parameter synergy missed by sequential iteration. Walk-forward validates strategy is NOT overfit (test > train on 70/30!). Quality-scaled risk is dead (same as sideways B20). Parameter space exhausted for 4h -- further iteration has diminishing returns. Next frontier: daily timeframe or portfolio diversification.

### Bear Batch 7 (2026-03-04) -- DAILY TIMEFRAME + DUAL PORTFOLIO
- S1: DailyAccelBreakdown - QUAL (SOL daily +22.0%, S=0.82, comp 55.4) -- Resample 4h->daily. Remove acceleration, ROC(3) -2.0, vol 1.3x, wider exits ATR 2.5/3.5, hold 10/8, trail 1.8/2.5. 8 iters.
- S2: DailyStructuralFade / DailyMFIDistribution - FAIL -- Two concepts killed. StructuralFade: ETH negative all 3 iters (RSI fade needs 4h). MFI Distribution: BTC/SOL negative, ETH ~0 (MFI is noise on daily). Pattern-based daily entries dead.
- S3: DualPortfolio - FAIL (ETH combined S=1.37 vs Record S=1.60, -14.6%) -- MACDDecay improved to S=1.46 with Record #5 exits, but 99% trade overlap with Record on ETH. Separate capital on correlated strategies wastes returns.
- Qualifiers: 1/3 (15/21 total across 7 batches, record count: 5)
- Key findings: Daily AccelBreakdown works on SOL (asset flip from 4h ETH). Daily needs wider exits (ATR 2.5/3.5), no acceleration, shorter ROC(3). SMA200 essential even on daily. Pattern-based daily entries dead (StructuralFade, MFI). MACDDecay benefits hugely from Record #5 exits (+13.2% Sharpe) but overlaps 99% with Record on same asset. Dual portfolio on same asset HURTS Sharpe.

### Bear Batch 8 (2026-03-05) -- BTC BEAR S>1.0 + ASSET-SPECIFIC EXIT ARCHITECTURE
- S1: DailyETHAccelBreakdown - FAIL (ETH daily S=0.51, comp 42.0) -- AccelBreakdown on daily ETH. 4 iterations. Daily ETH S=0.51 ceiling. Confirmed daily ETH shorts DEAD across all entry concepts (B7+B8).
- S2: BTCStructuralFull - QUAL (BTC +21.5%, S=1.063, DD=-2.47%, 63 trades, WR=68.3%, comp 60.5) -- StructuralFade + B1 simple exits + regime filter. Walk-forward 60/40=79% ROBUST. 12 iterations. KEY DISCOVERY: B3-B6 innovations HURT BTC (S=0.87->0.56). Reverting to B1 exits + regime filter only = S=1.06. First BTC bear above S>1.0.
- S3: BTCGridSweep - FAIL (overfit) -- 81-combo grid sweep: vol x P1R x loser_cut x stop. In-sample S=1.15-1.20 but walk-forward degraded to 57-67% (vs S2's 79%). Loser bar 7 R<-0.9 is dominant but overfit parameter. S2 sequential iteration is production strategy.
- Qualifiers: 1/3 (16/24 total across 8 batches, record count: 5)
- Key findings: BTC needs DIFFERENT exit architecture than ETH (stop 1.3x not 1.2x, risk 0.02 not 0.012, P1R 0.8 not 0.3, single loser cut not three-tier, max hold 15/13 not 10/9, ATR targets 1.2/2.0 not 1.5/2.5). Only regime filter transfers. Grid sweep overfits on BTC (walk-forward catches it). Daily ETH dead. Production bear portfolio: ETH 4h S=1.60 + BTC 4h S=1.06.

### Bear Batch 9 (2026-03-05) -- ENTRY GATE ANALYSIS + WALK-FORWARD IMPROVEMENT
- S1: StructShift17 - QUAL (BTC +22.3%, S=1.060, DD=-2.5%, 66 trades, WR=68.2%, comp 60.8) -- Single change: STRUCT_SHIFT 18->17. Walk-forward improved: 70/30=78% ROBUST, 60/40=86% ROBUST (vs B8's 40%/79%). 19-config entry gate sweep + walk-forward validation. **New PRODUCTION BTC bear strategy.**
- S2: MultiSignalBTC - FAIL (walk-forward weak) -- StructuralFade + AccelBreakdown (iter1) or EmaRejection (iter0). BTC 175 trades at S=0.922 but 70/30 WF=23%. Tightening ROC to -6.0 made WF worse. BTC bear is single-signal only.
- S3: ReducedParam - FAIL (walk-forward weak) -- Simplified exit architecture. Removing partials = WORSE (WR 56.5%, 46 trades). No-vol-regime-split improves in-sample S to 1.123 but WF degrades. Exit complexity is justified.
- Qualifiers: 1/3 (17/27 total across 9 batches, record count: 5)
- Key findings: STRUCT 17 = dramatic walk-forward improvement (70/30: 40%->78%) from single-parameter change. Entry gate analysis: volume is most impactful gate, struct shift safest, RSI lookback/fade hurts. BTC natural trade count is 63-66 (cannot reach 80+ at S>1.0). Exit architecture complexity (partials, time-decay trail, regime split) is JUSTIFIED -- each component earns its keep for out-of-sample generalization. Multi-signal BTC FAILS (both EmaRejection and AccelBreakdown as second signals).

### Bear Batch 10 (2026-03-05) -- GRID SWEEP + NEW ENTRY CONCEPT
- S1: ExitSweep/SweepOptBTC - QUAL (BTC +25.21%, S=1.153, DD=-2.50%, 59 trades, WR=62.7%, comp 63.8) -- 192-combo grid sweep on 4 exit params. Winner: BE_R=1.0, P1R=1.0, QTS=2.0. Walk-forward 3/3 ROBUST (120%/117%/88%). **New PRODUCTION BTC bear strategy** (up from S=1.06).
- S2: ReliefRallyFade - FAIL (BTC S=-0.693, ETH S=-0.556) -- Stochastic bounce fade. Entering on strength doesn't work for crypto shorts. Killed immediately.
- S3: PanicCascade - QUAL (BTC +38.25%, S=0.980, DD=-5.78%, 92 trades, WR=68.5%, comp 65.7) -- 3 consecutive red candles + panic volume + death cross. Walk-forward 3/3 ROBUST (72%/104%/91%). 6 iterations, best at iter2 (RSI 42, vol 2.0, stop 1.3). New viable BTC entry concept on different bars than StructuralFade.
- Qualifiers: 2/3 (19/30 total across 10 batches, record count: 5)
- Key findings: BE_R=1.0 is DOMINANT for BTC (all top 10 sweep configs). 3-param synergy pushed BTC S=1.06→1.153 (+8.8%), WF from 2/3 to 3/3. Exit optimization is entry-specific (sweep results don't transfer to PanicCascade). ReliefRallyFade dead (entering on strength fails for crypto shorts). PanicCascade is viable (92 trades, WF 3/3) but below S>1.0 threshold. ATQ=1.2 is BTC sweet spot. QTS=1.4 is terrible.

### Bear Batch 11 (2026-03-05) -- PANIC SWEEP + SOL S>1.0 + DAILY BTC
- S1: PanicSweepOpt - QUAL (BTC +45.81%, S=1.169, DD=-5.08%, 88 trades, WR=70.5%, comp 74.2) -- 192-combo grid sweep on PanicCascade exits. Winner: STOP=1.5, BE=1.2, ATQ=1.0, P1R=0.8. Walk-forward 3/3 ROBUST (85%/112%/100%). **Highest BTC bear composite ever. New PRODUCTION BTC bear strategy.**
- S2: SOLEmaRevival - QUAL (SOL +31.69%, S=1.116, DD=-3.91%, 50 trades, WR=72.0%, comp 66.6) -- B1 EmaRejection + regime filter + wider stops/targets. Walk-forward 3/3 ROBUST (112%/127%/116%, test > train on ALL splits). **First SOL bear above S>1.0. New PRODUCTION SOL bear strategy.**
- S3: DailyBTCBear - QUAL (SOL daily +30.18%, S=0.943, DD=-4.68%, 46 trades, WR=76.1%, comp 62.1) -- Daily ROC momentum. BTC daily WEAK (S=0.119). SOL is best asset (confirms B7). 4 iters, baseline optimal. Daily BTC/ETH dead.
- Qualifiers: 3/3 (22/33 total across 11 batches, record count: 5)
- Key findings: PanicCascade exit params are OPPOSITE of StructuralFade (STOP 1.5 vs 1.3, BE 1.2 vs 1.0). Exit optimization is entry-specific (confirmed). SOL EmaRejection jumped from S=0.98 to S=1.116 with modern exits. ADX 20 essential for SOL (15 adds junk). Daily BTC dead (S=0.119). Volume essential even on daily (removing it kills performance). All 3 production assets now have S>1.0 strategies. Production portfolio: ETH S=1.60, BTC S=1.169, SOL S=1.116.

### Bear Batch 12 (2026-03-05) -- SOL EXIT SWEEP + TSI DECAY
- S1: SOLExitSweep/SOLSweepOpt - QUAL (SOL +35.54%, S=1.192, DD=-3.91%, 51 trades, WR=74.5%, comp 70.5) -- 192-combo grid sweep on EmaRejection exits. Winner: BE=0.6, P1R=1.2, ATQ=2.5, STOP=1.5. Walk-forward 3/3 ROBUST (110%/119%/106%). **New PRODUCTION SOL bear strategy** (up from S=1.116).
- S2: MomentumCascade (KILLED) / SOLTSIDecay - QUAL (SOL +35.85%, S=0.844, DD=-5.88%, 130 trades, WR=62.3%, comp 60.8) -- MomentumCascade (RSI+MACD+ROC) killed after 3 iters (comp 42.7, WF weak). Pivoted to TSI(25,13) worsening momentum + ADX>20 + three-tier loser cut. 7 iterations, best at iter5. Walk-forward 2/3 ROBUST (147%/91%/58%).
- S3: CompressionBreak (KILLED) / VolClimaxDist - FAIL (SOL S=0.455, comp 40.9) -- BB compression killed (S=0.085, 26 trades, WF broken). Pivoted to volume climax distribution. Walk-forward 3/3 ROBUST (181%/107%/117%) but Sharpe insufficient. 3 iters, no improvement.
- Qualifiers: 2/3 (24/36 total across 12 batches, record count: 5)
- Key findings: SOL exit params are OPPOSITE of BTC (BE 0.6 vs 1.0-1.2, P1R 1.2 vs 0.8-1.0). "Protect Early, Profit Late" philosophy for SOL. Three-tier loser cut boosted TSI Decay +38% Sharpe. TSI Decay is a portfolio diversification candidate (130 trades on DIFFERENT candles than EmaRejection). BB compression dead for SOL. Volume climax has walk-forward but not Sharpe. Momentum cascade (multi-indicator confluence) dead for SOL.

### Bear Batch 13 (2026-03-05) -- MULTI-SIGNAL + EXPANDING BODY + TSI SWEEP
- S1: SOLMultiSignalBear - QUAL (SOL +48.71%, S=1.175, DD=-5.20%, 167 trades, WR=64.7%, comp 75.2) -- EmaRejection (2.0%) + TSI Decay (1.0%) multi-signal portfolio. Walk-forward 2/3 ROBUST. 4 iters, best at iter3. **New PRODUCTION SOL bear strategy** (comp 70.5->75.2).
- S2: SOLExpandingBody - QUAL (SOL +45.09%, S=1.021, DD=-4.79%, 89 trades, WR=75.3%, comp 71.1) -- Groq expanding body concept + Claude exits. Walk-forward 3/3 ROBUST (160%/129%/163%). 12 iters, best at iter12. **3rd viable SOL short entry signal.**
- S3: SOLTSIDecaySweep - QUAL (SOL +49.73%, S=1.063, DD=-6.60%, 147 trades, WR=68.0%, comp 72.9) -- 144-combo grid sweep on TSI Decay exit params. Walk-forward 3/3 ROBUST (216%/126%/83%). **TSI Decay improved from S=0.844 to S=1.063 (+25.9%).**
- Qualifiers: 3/3 (27/39 total across 13 batches, record count: 5)
- Key findings: SOL multi-signal playbook WORKS (+4.7 comp). Expanding Body is 3rd viable SOL entry (89 trades on different candles). **SOL exit params are ENTRY-AGNOSTIC** (BE=0.3, STOP=1.3, P1R=1.0 optimal across both entries). Grid sweep found 3-param interaction that sequential iteration missed (+25.9% Sharpe improvement). Stop 1.3x is universally optimal for SOL (overrides B12's 1.5x finding). SOL now has 3 viable entries: EmaRejection (51), TSI Decay (147), ExpandingBody (89).

### Bear Batch 14 (2026-03-05) -- QUALITY-STRATIFIED EXITS + RISK SWEEP
- S1: SOLEmaUniversal - FAIL (SOL +29.8%, S=1.11, comp 64.7 vs B12's 70.5) -- Universal exits HURT EmaRejection. High-quality entry needs B12 params (wider stops, later BE). 2 iters.
- S2: SOLTripleSignalBear - QUAL (SOL +57.6%, S=1.270, DD=-4.26%, 222 trades, WR=70.3%, comp 78.9) -- 3-signal portfolio with ENTRY-SPECIFIC exits. Walk-forward 3/3 ROBUST (131%/100%/80%). 15 iters, best at iter12.
- S3: SOLTripleRiskSweep - QUAL (SOL +49.6%, S=1.308, DD=-4.07%, 222 trades, WR=70.3%, comp 79.6) -- 54-combo risk sweep found RA=2.0%, RB=0.5%, RC=2.0% optimal. Walk-forward 3/3 ROBUST (128%/113%/100%). **NEW PRODUCTION SOL bear** (comp 75.2->79.6, +4.4).
- Qualifiers: 2/3 (29/42 total across 14 batches, record count: 5)
- Key findings: **Exit architecture is QUALITY-STRATIFIED** (B14 S1 proved "universal" exits are NOT universal). High-quality entries (EmaRejection WR=74.5%) need room (STOP=1.5, BE=0.6, trail 1.8/2.0). Medium-quality entries (TSI Decay WR=68%, ExpandingBody WR=75.3%) need locking (STOP=1.3, BE=0.15, P1R=0.6, trail 1.1/1.3). TSI Decay should get LESS risk (0.5% not 1.0%) -- low WR, many trades, lower risk reduces noise. POS_CAP=0.5 dominates over 0.7 for ALL bear shorts (unlike bull/sideways). Sequential optimization found 95% of sweep performance (+0.7 comp gap). B/C trail 1.1/1.3 is optimal (tighter than B13's 1.5/1.7). B/C BE=0.15 and P1R=0.6 are optimal (earlier than B13's 0.3 and 1.0).

### Bear Batch 15 (2026-03-05) -- NEW ENTRY CONCEPTS: ETH RSI FAILURE SWING + SOL MICRO BREAKDOWN
- S1: BTCBounceFade - FAIL (BTC S=-0.12/-0.08, all assets negative or near-zero) -- RSI "was recently overbought, now declining" pattern. Killed after 2 iters. Bounce fade concept dead on all assets.
- S2: ETHRSIFailureSwing - QUAL (ETH +49.85%, S=1.384, DD=-3.41%, 171 trades, WR=76.6%, comp 82.4) -- RSI failure swing: old peak (>55) within bars[-15:-6], recent peak lower (bars[-5:-1]), RSI rolling over. Walk-forward 3/3 ROBUST (111%/124%/110%). 12 iters, best at iter7. **New ETH entry concept on DIFFERENT candles from SweepRecord.**
- S3: SOLMicroBreakdown - QUAL (SOL +21.45%, S=0.840, DD=-4.68%, 41 trades, WR=70.7%, comp 54.8) -- Micro-structure breakdown: price was above EMA(12) recently, now below + RSI<45 declining + ADX>20 + volume 2.0x. Walk-forward 3/3 ROBUST (273%/761%/684%). 8 iters, best at iter3.
- Qualifiers: 2/3 (31/45 total across 15 batches, record count: 5)
- Key findings: **RSI Failure Swing is a genuine ETH entry (comp 82.4, 171 trades).** First entry where Volume 2.0x HURTS (1.5x optimal -- failure swing signal is about RSI structure, not volume conviction). ETH exits (trail 1.5/2.0, partials 0.3/1.2/2.0, BE 1.2R) are asset-specific and work across entry concepts. **MicroBreakdown is viable 4th SOL signal (comp 54.8, 41 trades on different candles).** EMA 12 is optimal (8 too noisy, 15-20 too few trades). ADX>20 essential (+4.8 comp). Bounce Fade is dead (RSI "was recently overbought" has no discriminative power). BTC new entry concepts remain dead -- PanicCascade is the only working BTC entry.

### Bear Batch 16 (2026-03-05) -- 4-SIGNAL PORTFOLIOS: ETH RECORD #6 + SOL IMPROVED
- S1: ETH4Signal - QUAL **RECORD #6** (ETH +84.0%, S=1.778, DD=-6.15%, 366 trades, WR=75.1%, comp 90.1) -- 4-signal portfolio: SweepRecord's 3 signals + RSI Failure Swing. Added 81 non-overlapping trades. PARTIAL1_R 0.2 from 0.3. Walk-forward 3/3 ROBUST (119/96/93%). 8 iters, best at iter6.
- S2: ETHRiskAlloc - FAIL (best comp 89.7, cannot beat S1's 90.1) -- Quality-stratified risk (1.5/1.2/0.8/1.0%), POS_CAP 0.7, tighter partials. No improvement. Equal risk 0.012 is optimal.
- S3: SOL4Signal - QUAL (SOL +51.54%, S=1.333, DD=-4.07%, 230 trades, WR=70.0%, comp 80.4) -- 4-signal portfolio: TripleRiskSweep's 3 signals + MicroBreakdown at 1.0% risk. Only 8 new trades. Walk-forward 3/3 ROBUST (142/131/116%). 3 iters, baseline was best.
- Qualifiers: 2/3 (33/48 total across 16 batches, record count: 6)
- Key findings: **RSI Failure Swing integration is a RECORD** -- fires on genuinely different candles than AccelBreakdown/LowerHigh/MFI. 81 new trades at identical quality. ETH walk-forward improved dramatically (from 102/72/71% to 119/96/93%). **MicroBreakdown adds marginal value to SOL** -- only 8 non-overlapping trades because most overlap with existing 3 signals. Quality-stratified risk DEAD for ETH (return cap in composite). POS_CAP=0.7 confirmed DEAD for shorts. PARTIAL1_R=0.2 is ETH optimum. SIG1_RISK amplification viable for production (0.015-0.018 trades Sharpe for return+WF).

### Bear Batch 17 (2026-03-05) -- AGGRESSIVE PARTIALS + DUAL REGIME: 2 RECORDS
- S1: AggressivePartialETH - **RECORD #7** (ETH +77.66%, S=1.831, DD=-6.06%, 366 trades, WR=75.1%, comp 91.3) -- Aggressive partial percentages (P1_PCT 0.30->0.45, P2_PCT 0.35->0.60, P3_PCT 0.45->0.55). Trades return for Sharpe (return above 50% cap = free composite gain). 23 iterations. Walk-forward 3/3 ROBUST (112/91/88%).
- S2: DualRegimeETH - **RECORD #8** (ETH +80.85%, S=1.894, DD=-6.07%, 362 trades, WR=75.7%, comp 92.8) -- Dual regime filter: block entries when ROC(500)>15% AND ROC(50)>3%. Filters 4 bad trades. 18 iterations. Walk-forward 3/3 ROBUST (106/88/86%).
- S3: ETH5SignalMACD - QUAL (ETH +79.87%, S=1.877, DD=-5.64%, 367 trades, WR=75.2%, comp 92.5) -- MACD Histogram Decline as 5th signal at 0.3% risk. Does NOT beat 4-signal record. 5 iterations.
- Qualifiers: 3/3 (36/51 total across 17 batches, record count: 8)
- Key findings: **Partial close PERCENTAGES were UNTESTED** -- only R-levels had been tested. Higher P1_PCT (0.45) locks in more profit at 0.2R, trading return for Sharpe. Return above 50% cap = free composite gain. **Dual regime filter blocks bad trades** -- ROC(50)>3% + ROC(500)>15% = double-bullish, block entries entirely. Like CCI(60) for sideways. 4 trades blocked = +0.06 Sharpe. **MACD 5th signal is DEAD** -- even at 0.3% risk, extra trades are below average quality. 4 signals is optimal for ETH. Quality-stratified exits DEAD for ETH (signals too homogeneous). REGIME_SCALE 0.6 confirmed optimal even with dual filter. All loser cut timings, PARTIAL2_R confirmed optimal.

### Bear Batch 18 (2026-03-05) -- ENTRY MICRO-TUNING: SHARPE 2.0! RECORD #9
- S1: EntryMicroTune - **RECORD #9** (ETH +84.14%, S=2.007, DD=-4.61%, 338 trades, WR=76.9%, comp 95.8) -- Micro-tuned entry WINDOWS and PERIODS (not thresholds). OLD_PEAK 55->57, STRUCT_SHIFT 21->19, OLD_WIN_SHIFT 6->7, RECENT_WIN_SIZE 5->4, MFI_PERIOD 17->13. 29 iterations. Walk-forward 3/3 ROBUST (107/98/95%) -- OOS EXCEEDS in-sample!
- S2: SignalRiskRebalance - QUAL (ETH +86.33%, S=2.001, DD=-4.57%, 338 trades, comp 95.9) -- S1/S4=1.25% S2/S3=1.15% marginally beats equal-risk. Not saved as record (+0.1 comp only). 6 iterations.
- S3: VolatilityGate - FAIL (ATR percentile gate hurts at all thresholds, vol-scaled risk hurts) -- 5 iterations, no improvement.
- Qualifiers: 2/3 (38/54 total across 18 batches, record count: 9)
- Key findings: **Indicator PERIODS and WINDOW SHIFTS were the hidden optimization frontier** -- thresholds all confirmed optimal. MFI period 17->13 is a rare free lunch (Sharpe AND DD improve simultaneously). RSI failure swing window geometry (shift 6->7, size 5->4) precisely captures the optimal "old peak" detection range. All entry thresholds confirmed at optima: ROC -4.0, RSI 47, MFI 30, OLD_PEAK 57. **ATR percentile gate DEAD** -- signal-level volume ratio filters already capture volatility quality. **Vol-scaled risk DEAD** -- flat risk is optimal. **Signal risk rebalancing marginal** (+0.1 comp, not worth complexity).

### Bear Batch 19 (2026-03-06) -- EXIT MICRO-TUNING: RECORD #10
- S1: ExitMicroTune - **RECORD #10** (ETH +81.20%, S=2.145, DD=-4.12%, 334 trades, WR=77.2%, comp 96.1) -- Micro-tuned EXIT architecture. TRAIL_QS 1.5->1.3, TRAIL_VS 2.0->1.8, VOL_ATR 2.5->2.3, HOLD_Q 10->11, P1_PCT 0.45->0.60. 20 iterations. Walk-forward 3/3 ROBUST (112/100/91%).
- S2: WindowGeometry - FAIL -- SIG2 (LowerHighPattern) is masked by signal priority. 7 window/threshold changes all identical or worse. SIG2 optimization is completely dead.
- S3: StopMultTune - QUAL (ETH +81.49%, S=2.162, DD=-4.04%, 332 trades, comp 96.1) -- SIG3=1.3 + SIG4=1.3 marginally better than 1.2 (higher Sharpe/lower DD but same composite). 8 iterations.
- Qualifiers: 2/3 (40/57 total across 19 batches, record count: 10)
- Key findings: **PARTIAL1_PCT is the biggest exit lever** (0.45->0.60 = +0.03 Sharpe, -0.27% DD). Bear shorts reverse fast, take more off early. **HOLD_Q=11** gives one extra quiet bar that lets winners run. **Trail start tightening** (QS 1.3, VS 1.8) catches more profit. **SIG2 is completely masked** by signal priority on ETH. **Stop multipliers** at fine granularity: SIG3/SIG4 benefit from 1.3x (wider than momentum SIG1=1.2x). **EXIT CONVERGENCE REACHED**: trail end, BE_R, P1R, P2R/P3R, P2/P3_PCT, loser bars, loser R thresholds, HOLD_V are ALL insensitive to +-20% changes. Strategy is near its practical ceiling.

### Bear Batch 20 (2026-03-06) -- SOL BCD EXIT OPTIMIZATION
- S1: BCDExitTune - QUAL (SOL +50.14%, S=1.416, DD=-3.94%, 227 trades, WR=68.7%, comp 82.2) -- Applied B19 ETH exit discoveries to SOL BCD exits. P1_PCT 0.35->0.70, P2_PCT 0.40->0.60, BE_BCD 0.15->0.20, HOLD_Q 10->11, trail QS 1.0/VS 1.1, ATR_TARGET 2.3. 15 iterations. Walk-forward 3/3 ROBUST (149/131/116%).
- S2: SignalAExitTune - FAIL (SOL comp 75.8 < baseline 80.4) -- Signal A exit tightening consistently hurts SOL. B12 high-quality exit params are optimal for SOL EmaRejection. Combined with S1 BCD = comp 77.1 (still worse).
- S3: EntryMicroTune - FAIL (SOL comp 73.5 < baseline 80.4) -- SOL entry params already well-tuned. Faster TSI/EMA/struct shift all hurt quality. Combined with S1 BCD = comp 72.7 (even worse).
- Qualifiers: 1/3 (41/60 total across 20 batches, record count: 10)
- Key findings: **B19 ETH exit discoveries transfer to SOL BCD exits** (+1.8 comp). P1_PCT 0.70 is SOL optimal (higher than ETH's 0.60 because SOL return is closer to 50% cap). P2_PCT 0.60 adds +0.3. BE_BCD 0.20 optimal (0.15 too early, 0.25 too late). **Signal A exit tightening DEAD for SOL** -- B12 params are quality-specific and optimal. **SOL entry micro-tuning DEAD** -- faster indicator periods add noise on SOL (opposite of ETH where B18 faster periods helped). SOL's higher volatility requires slower periods to filter noise. **SOL BCD insensitive params confirmed**: HOLD_V, P3_PCT, TRAIL_END, DEEP_LOSER_BAR. **STOP_BCD 1.2 DEAD** (-7.2 comp), P1R_BCD 0.4 DEAD (-1.5 comp).

### Bear Batch 21 (2026-03-10) -- SOL CONVERGENCE CONFIRMATION (3 independent sweeps)
- S1: DualRegimeSOL - QUAL (SOL +50.81%, S=1.424, DD=-4.06%, 215 trades, WR=68.4%, comp 82.2) -- Dual regime filter (ROC(500)>15% AND ROC(50)>3% blocks entries). IDENTICAL composite to baseline. 4 iterations, baseline best. Walk-forward 3/3 ROBUST (146/125/111%).
- S2: RiskAllocSweep - QUAL (SOL +52.8%, S=1.427, DD=-4.0%, 227 trades, comp 82.4) -- 81-combo risk allocation sweep. Best: A=2.0%, B=0.7%, C=1.5%, D=1.0%. Only +0.2 comp over baseline. Walk-forward 3/3 ROBUST (149/122/103%).
- S3: SignalAEntryTune - QUAL (SOL +50.1%, S=1.416, DD=-3.9%, 227 trades, comp 82.2) -- 108-combo Signal A entry param sweep. Baseline IS the best config. Walk-forward 3/3 ROBUST (149/131/116%).
- Qualifiers: 3/3 (44/63 total across 21 batches, record count: 10)
- Key findings: **SOL is FULLY CONVERGED at comp 82.2.** Three independent sweeps (189 total combos) across regime filter, risk allocation, and entry params all confirm baseline is optimal or within noise (+0.2 max). Dual regime filter is NEUTRAL (single-ROC scaling sufficient). RISK_B=0.7% marginally better than 0.5%. RSI_MAX=45 is the most sensitive Signal A entry param (sharp peak). REJ is insensitive. **No further SOL parameter optimization is possible.** Only new entry concepts, different timeframes, or fundamentally different approaches could improve SOL bear.

### Bear Batch 22 (2026-03-10) -- NEW ENTRY CONCEPTS + CROSS-ASSET + 1H TIMEFRAME
- S1: MACDDecayBTC - QUAL (BTC +41.4%, S=1.04, DD=-4.02%, 106 trades, WR=52.8%, comp 67.8) -- MACD histogram decline + STRUCT_SHIFT=8 + volume 2.0x + ADX>20 + RSI<50. Pivoted from CrossAssetBTCLeads (KILLED: cross-asset BTC->alt signals dead). Walk-forward 3/3 ROBUST (87/108/86%). **Genuine new BTC entry concept for portfolio diversification with PanicCascade.** 5 iterations, best at iter4.
- S2: RSIFailureSwingSOL - FAIL (SOL S=0.52, comp 45.2) -- RSI Failure Swing ported from ETH (B15 S=1.38). SOL train Sharpe near zero (0.18-0.24), pattern only works in recent data. Walk-forward suspiciously high ratios (300-570%). 2 iterations.
- S3: ExpandingBodyBTC - QUAL (BTC +22.6%, S=0.76, comp 51.6; ETH best S=1.12, comp 66.9) -- ExpandingBody (expanding red bodies + volume) on BTC. Pivoted from HourlyBearETH (KILLED: 1h timeframe dead). Works across all 3 assets. BTC WF mixed (70/30 WEAK 25%, 60/40+50/50 ROBUST). 1 iteration.
- Qualifiers: 2/3 (46/66 total across 22 batches, record count: 10)
- Key findings: **MACD Histogram Decline is a genuine NEW BTC entry (S=1.04, WF 3/3 ROBUST).** Cross-asset BTC->alt signals DEAD. 1h timeframe DEAD for bear shorts (too noisy). RSI Failure Swing is ETH-specific (not portable to SOL). ExpandingBody works cross-asset (ETH best at S=1.12). STRUCT_SHIFT=8 optimal for MACD BTC (shorter catches recent breakdowns).

### Bear Batch 23 (2026-03-10) -- BTC PORTFOLIO + MACD OPTIMIZATION + FILTER
- S1: BTCDualSignal - FAIL (BTC comp 69.9, best at P=2%+M=0.5%) -- PanicCascade + MACDDecay portfolio. 5 risk allocations tested. Identical Sharpe (1.170) but return drops. BTC is single-signal only.
- S2: MACDExitSweep - FAIL (BTC comp 69.0, 108-combo sweep) -- Found BE=1.2/P1R=1.2/ATR_T=1.5 (+1.2 comp). MACD Sharpe ceiling ~1.05 < PanicCascade ~1.17.
- S3: PanicMACDFilter - FAIL (BTC comp 73.4, filter is neutral) -- MACD<0 filter removes 8 average-quality trades. No discriminative power. Risk amplification and tighter stops all worse.
- Qualifiers: 0/3 (46/69 total across 23 batches, record count: 10)
- Key findings: **BTC bear is CONVERGED at comp 74.2.** PanicSweepOpt is the production ceiling. BTC 2-signal portfolio fails (4th different second signal tested). MACD exit sweep +1.2 comp but still 5 points below Panic. MACD filter has no discriminative power on PanicCascade. Risk amplification HURTS BTC at all levels above 2%. **ALL 3 BEAR PRODUCTION STRATEGIES ARE NOW AT CONVERGENCE.**

### Bear Batch 24 (2026-03-10) -- SMC / LIQUIDITY CONCEPTS
- S1: LiquiditySweep - QUAL (ETH +29.0%, S=1.21, DD=-4.04%, 49 trades, WR=67.3%, comp 66.7) -- Liquidity sweep rejection: price sweeps above swing high (grabs buy-side liquidity), closes back below with red candle. No volume filter (sweeps are quick). BTC WF 3/3 ROBUST (200%+, OOS beats IS) but low Sharpe (0.55). **ETH WF ALL WEAK (51-66%)**. 3 iters, best at iter2.
- S2: BearishFVG - FAIL (dead on all assets: BTC S=-0.90, ETH S=0.08, SOL S=0.14) -- FVG imbalance zone retest. Killed immediately. Concept fundamentally flawed for crypto 4h.
- S3: BOSRetest - FAIL (BTC only 14 trades, below 20 threshold) -- Break of Structure + retest at broken level. Phenomenal quality (S=1.09, WR=93%, DD=-0.94%, WF 3/3 ROBUST) but too rare. Any widening kills quality. 3 iters, baseline best.
- Qualifiers: 1/3 (47/72 total across 24 batches, record count: 10)
- Key findings: **SMC concepts are mostly dead for crypto 4h bear shorts.** FVG zones too narrow for crypto volatility. BOS too rare (14 trades in 5 years). Liquidity sweep is the only viable SMC concept, works on ETH (S=1.21, 49 trades) but walk-forward is WEAK -- pattern is regime-dependent. BTC liquidity sweep is robustly walk-forward validated but low Sharpe (0.55). **No volume filter is optimal for sweeps** (unlike indicator-based entries where vol 2.0x is essential). SOL dead across all 3 SMC concepts. SMC/price-action approaches are fundamentally inferior to indicator-based entries for crypto bear shorts.

### Bear Batch 25 (2026-03-10) -- EHLERS DSP FAMILY
- S1: FisherTransform - FAIL (killed iter1, all negative Sharpe) -- Fisher Transform peak rollover. Both threshold 0.8 and 0.0 (zero-cross) dead. 2 iterations.
- S2: MAMAFAMADeath - FAIL (killed iter2, all negative Sharpe) -- MAMA/FAMA death cross (Hilbert Transform). Even with all filters disabled, near-zero edge. Adding EMA death cross killed it. 2 iterations.
- S3: CyberCyclePeak - FAIL (best SOL S=0.46, comp 41.2, below 0.6 threshold) -- Cyber Cycle bandpass filter. Only Ehlers DSP with positive Sharpe on all assets. Alpha=0.15 (12-bar cycles) works better than 0.07 (28-bar). WR stuck at ~50%. EMA death cross hurt. 2 iterations, best at iter1.
- Qualifiers: 0/3 (47/75 total across 25 batches, record count: 10)
- Key findings: **ENTIRE Ehlers DSP family is DEAD for crypto 4h bear shorts.** DSP indicators designed for smooth equity/forex cycles don't translate to crypto's violent regime shifts. Fisher normalization, Hilbert Transform adaptive MA, and bandpass cycle filtering all fail. Cyber Cycle is the only one with positive Sharpe but far below threshold. **Do NOT test remaining Ehlers variants** (Sinewave, Decycler, Roofing Filter, etc.). Next batch should pivot to Divergence + Z-score (Tier 1 from discovery angles backlog).

### Bear Batch 26 (2026-03-10) -- DIVERGENCE + Z-SCORE
- S1: HiddenBearDiv - FAIL (best BTC S=0.27, comp 29.3, 50 trades) -- Hidden bearish divergence (price ROC up + RSI ROC down). WR=50%, marginal edge. BTC WF 3/3 ROBUST but Sharpe far below threshold. Volume filter crushes trades (50->7). 3 iterations, best at iter1.
- S2: MultiDivConsensus - FAIL (killed iter2, no edge) -- Multi-indicator divergence consensus (RSI+OBV+MFI). At 2/3 consensus: 128 trades S=0.07 (random). At 3/3 consensus: 5 trades (not significant). OBV/MFI redundant with RSI. 2 iterations.
- S3: ZScoreReversion - FAIL (best BTC S=0.26, comp 28.5, 269 trades) -- Z-score of N-bar returns > threshold. High trade count but WR=47%, no filtering improves Sharpe. Volume filter kills performance. Bear bounces don't mean-revert. 3 iterations, best at iter1.
- Qualifiers: 0/3 (47/78 total across 26 batches, record count: 10)
- Key findings: **ENTIRE divergence + z-score family is DEAD for crypto 4h bear shorts.** Hidden divergence and z-score both cap at ~0.25 Sharpe on BTC. Price-indicator divergence is noise in crypto. Multi-indicator consensus adds no discriminative power (all indicators measure same underlying). Statistical mean reversion fails because crypto bear bounces are momentum-driven. **2 consecutive 0/3 batches (B25+B26).** Next batch: pivot to displacement candles or ensemble voting (Tier 1/2 from backlog).

### Bear Batch 27 (2026-03-10) -- DISPLACEMENT CANDLES + ENSEMBLE VOTING + CONSECUTIVE RED
- S1: DisplacementPullback - FAIL (all negative Sharpe, killed immediately) -- Bearish displacement candle (body>2x ATR + vol>1.5x) pullback to midpoint. Only 28 trades in 5 years. Pullback zone too narrow for crypto. 0 iterations.
- S2: EnsembleVoting - **QUAL** (ETH S=1.34, +74.7%, DD=-6.89%, 168 trades, WR=57.1%, comp 78.0) -- 5 weak signals voting (RSI<45, MACD<0, Close<EMA20, ADX>20, 5bar ROC<0) with UNANIMITY threshold (5/5). BTC also qualifies (S=0.65). WF ETH 3/3 ROBUST (OOS consistently beats IS!). 6 iterations, best at iter4.
- S3: ConsecutiveRed - **QUAL** (ETH S=0.83, +43.1%, DD=-8.67%, 129 trades, WR=52.7%, comp 62.1) -- 4+ consecutive bearish candles + volume spike = distribution cascade. BTC near-qualification (S=0.48). WF ETH 3/3 ROBUST (OOS 3-4x higher than IS!). 10 iterations, best at iter9.
- Qualifiers: 2/3 (49/81 total across 27 batches, record count: 10)
- Key findings: **BREAKTHROUGH: Ensemble voting with 5/5 unanimity is a powerful new bear entry!** ETH S=1.34 comp=78.0 is strongest new discovery since B24 SMC batch. Key: unanimous consensus among 5 weak signals creates strong signal. 4/5 threshold is dramatically worse (comp 59.7 vs 78.0). Tighter stop 1.3x helps. Displacement candle pullback is DEAD (too rare, narrow zone). Consecutive red candles work with 4+ candles (3 too noisy) but comp=62.1 is moderate. **B27 breaks the 2-batch losing streak (B25+B26 were 0/3).** Both discoveries are INDEPENDENT of production portfolio entries -- potential portfolio diversification value.
