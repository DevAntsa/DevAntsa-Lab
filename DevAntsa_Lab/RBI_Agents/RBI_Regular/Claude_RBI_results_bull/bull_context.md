# Bull Strategy Context - Evolving Knowledge Base

Last updated: 2026-03-13
Batch counter: 34 + ALT1/ALT2 (alternative data batches)

---

## Current Focus

### BULL / LONG-ONLY STRATEGIES on 4h crypto data

**Goal:** Find trend-following and momentum LONG strategies that capture bull market moves.
Unlike the sideways system (CCI mean-reversion), this system looks for trend confirmation and rides momentum.

**Buy & Hold baselines (Jan 2021 - Feb 2026, backtesting.py):**
| Asset | B&H Return | B&H Max DD |
|-------|-----------|------------|
| BTC | +135% | -76% |
| ETH | +169% | -81% |
| SOL | +5,422% | -97% |

**SMA(200) Buy & Hold baselines (long only when price > SMA200):**
| Asset | SMA200 B&H Return |
|-------|-------------------|
| BTC | +442% |
| ETH | +426% |
| SOL | +5,353% |

**BETA TRAP WARNING:** SOL did +5,422% B&H. Any long strategy looks good in 2021/2023 from beta alone. Always check:
1. Yearly P&L breakdown -- does the strategy make money in bear years (2022)?
2. Alpha vs SMA(200) B&H -- if near zero, you're just rediscovering "buy SOL"
3. Does it work on BTC/ETH too, or only SOL?

**=== CFT PROP FIRM MODE (B8+) ===**
**Target:** Pass Crypto Fund Trader 2-phase evaluation
- Phase 1: 8% profit, Phase 2: 4% profit
- Daily DD: 5% max (from starting balance at 12:05 AM UTC)
- Total DD: 10% max (fixed, from initial balance)
- Min 5 trading days per phase, no time limit
- Platform: Bybit API, commission 0.05% (taker)
- Daily profit cap: $10,000/day
- No HFT, no tick scalping, no arb bots

**New parameters (CFT-optimized, from B8):**
- Risk: 1.5-2.0% per trade (was 0.7% -- DD gate relaxed from -8% to -10%)
- Position cap: 0.7
- Stop: 2.5-3.5x ATR (wider = fewer stop-outs = higher WR)
- Trail: adaptive based on R-multiple (Groq proven pattern)
- Commission: 0.0005 (Bybit taker 0.05%)
- SMA(200) gate mandatory
- Optimize for RETURN within DD constraints, not Sharpe

**Proven starting parameters (from B1-B7, conservative era):**
- Risk: 0.5-0.8% per trade at 0.1% commission, -8% DD gate
- Stop: 1.3x ATR (tight), Trail: 1.5->1.0x decay over 20 bars
- Break-even: 0.8R, Max hold: 50/80 bars, Loser cut: R<-0.6 bar 4, R<=0 bar 10

**Next batch focus (B8 -- CFT REBOOT):**
- **New entry concepts from Groq analysis:** EMA slope acceleration (S=1.48 SOL), TRIX zero-line crossover (DD=-1.4%), ADX ignition crossover, dual momentum alignment
- **Wider stops (2.5-4x ATR):** Groq strategies use wider stops with great success. Fewer stop-outs = higher WR.
- **Higher risk (1.5-2%):** CFT allows 10% DD. Our old -8% gate was too conservative.
- **Lower commission (0.05%):** Bybit rates, not the old 0.1%.
- **No max_hold or very long (150-200 bars):** Groq's best strategies have no max_hold.
- **Adaptive trailing:** Tighten trail as R-multiple grows (Groq pattern: 4R->2x ATR, 2R->2.5x, <2R->3x)

---

## Qualification Gates (CFT Mode)

| Metric | Threshold | Notes |
|--------|-----------|-------|
| Return % | > 20% | Need 8% in months, not years |
| Sharpe Ratio | > 0.6 | Relaxed -- return matters more than risk-adjusted |
| Max Drawdown | > -10% | CFT total DD limit |
| Daily DD | > -5% | CFT daily DD limit (check yearly P&L) |
| Trade Count | >= 20 | Same |

---

## Key Lessons from Sideways Pipeline (28 batches)

1. **Exit architecture drives 80% of Sharpe improvement.** Entry gates saturated by B11. Partials, trailing stops, loser cuts, and break-even were the real gains (B12-B17).
2. **Start with ONE entry signal per strategy, optimize exits first.** Don't waste early batches on entry gate stacking.
3. **Asset divergence is normal.** SOL dominated sideways. Bull may be different -- BTC trends cleanly, SOL is volatile.
4. **Dead-end early warning:** Negative Sharpe on ALL 3 assets after 2 iterations = kill it.
5. **Qualification gates are a starting point.** Tighten after B3 once we know what's achievable.
6. **Log full optimization trace from B1.** Invaluable for parameter sensitivity analysis.

---

## Proven Patterns

- **Donchian 20-bar breakout + ATR expansion:** Best signal family. All 3 assets S>0.8 at baseline. BTC S=1.15 at optimized params (record #2).
- **Granular loser cut (B2):** Deep losers (R<-0.6) cut at bar 4, moderate losers (R<=0) cut at bar 10. BTC S improved 1.04->1.15 (+10%). The biggest exit improvement found so far.
- **Dynamic max hold (B2):** Winners R>0.3 extended to 80 bars, default 50. Free improvement (doesn't hurt when combined with trail).
- **1.3x ATR stop:** Better than 1.5x (tighter cuts losers faster), better than 1.1x (too tight causes excess stop-outs in crypto).
- **Max hold 50 bars:** Better than 30 for trend-following (30 cuts big winners short).
- **Position cap 0.7 (B3):** FREE improvement over 0.5. BTC S 1.15->1.21 (+5%), Return +58.9%->+68.2% (+16%), DD unchanged. Cap only matters for BTC (tight ATR relative to price). ETH/SOL rarely hit cap at 0.7% risk.
- **Risk scaling:** 1.5%->1.0%->0.8%->0.7% consistently improves Sharpe but reduces return. 0.7% for Donchian, 0.5% for MACD (noisier entries need more cushion).
- **Break-even at 0.8R:** Optimal. 0.5R cuts winners too early (BTC S dropped 0.98->0.81 on S1).
- **ATR expansion filter (fast ATR > slow ATR):** Effectively confirms real breakouts vs noise. Keeps WR reasonable.
- **EMA dip-reclaim (ElasticReclaim family, B9-B13):** Pullback entry -- prev bar low dips below EMA(N), current close reclaims above prev close + EMA. BEST entry signal family. EMA period is ASSET-SPECIFIC: BTC=10/25, SOL=20, ETH=any (ETH always weaker). EMA(20) catches deeper pullbacks = higher quality entries. With SMA50>SMA200 gate: SOL S=1.38, +179.8%, DD=-9.83%, WR=36.6%, 134 trades, comp=65.2 (ALL-TIME RECORD #7).
- **SMA50>SMA200 gate on EMA(20) (B13):** Filters 32 low-quality trades on SOL (166->134). WR jumps 32.5%->36.6% (+4.1pp). Sharpe 1.35->1.41 at same risk. Higher quality entries allow pushing risk to 1.5% (vs 1.3%) within DD budget. BTC not helped (SMA50 gate kills BTC trades too aggressively).
- **EMA(25) for BTC (B13):** Deepest pullback tested. BTC S=1.27, +132.2%, DD=-8.87% at 1.1% risk -- best BTC EMA result ever. SOL S=1.43 (highest raw Sharpe) but DD too high to push risk.
- **Moderate trail tightening (B14):** 3R->1.8x, 1.5R->2.2x, <1.5R->2.8x (vs 4R->2x, 2R->2.5x, <2R->3x). WR=37.0%, more trades (146), +210.5% at 1.7% risk (highest return ever). NOT winner-capping. Gentle tightening that captures more medium winners while still letting big winners run. comp=68.1.
- **MACD(12,26,9) histogram crossover + ADX>25:** Works on BTC only (S=1.16, DD=-6.3%). Dead on ETH/SOL. Different entry timing than Donchian -- potential portfolio complement.
- **Keltner Channel breakout (B4):** EMA(20) + 1.5x ATR upper band crossover. BEST entry for ETH (S=1.16 vs Donchian S=0.81). Only 94 trades but high quality (exp 1.60%). Keltner adapts to volatility -- fits ETH better than fixed Donchian. All years positive on ETH including 2022 (+5.6%).
- **Multi-signal tiered portfolio (B21):** ElasticReclaim(1.9-2.0%) + Stochastic dip-reclaim(1.3%) + Keltner breakout(1.2%). Signals fire on DIFFERENT bars. Tiered risk ensures primary dominates. RECORD #14: SOL S=1.61, +201.0%, DD=-8.53%, comp=74.6. DD improvement from equity curve smoothing. Stoch: %K(14) dips <30, reclaims >40. Keltner: close crosses above EMA(20)+1.5x ATR.
- **Modern exits on BTC Donchian (B23):** Three-stage partials + adaptive trail + patient loser cuts on Donchian breakout. BTC S=1.35, +58.0%, DD=-5.60%, WR=68.5%. DLB=6 optimal (faster than 8). ALL 3 assets qualify from baseline. Best BTC DD ever (-5.60%).
- **ETH Keltner with modern exits (B23):** Keltner breakout + SMA50>SMA200 gate + 0.8% risk + aggressive loser cuts (DLB=6, DLR=-0.6). ETH S=0.95, +24.8%, DD=-6.31%. First ETH strategy with modern exit architecture.
- **BTC ElasticReclaim EMA(25) with modern exits (B23):** Quality-scaled risk + SMA50 gate + three-stage partials. BTC S=1.35, +66.0%, DD=-8.79%. Matches DonchianModern Sharpe but DD is worse (-8.79 vs -5.60). SOL S=1.67 is excellent but SOL already covered.
- **FRAMA(60) adaptive crossover (B25):** Fractal Adaptive MA self-adjusts speed via fractal dimension (Ehlers). SOL S=1.55, +149.4%, DD=-7.75%, 235 trades, WR=66.0%, comp=66.6. Fundamentally different from CCI/EMA/Donchian -- uses fractal dimension to adapt. FC=4/SC=300 (Ehlers defaults). High trade count (235) makes it viable for portfolio diversification. Period 60 (~10 days) is optimal. BTC S=0.95 moderate, ETH S=0.59 weak.
- **TRIX(15) signal crossover (B25):** Triple-smoothed EMA ROC crossover with signal line. SOL S=1.40, +69.7%, DD=-7.8%, 170 trades, WR=66.5%, comp=52.6. No TRIX>0 gate (doubles trades). Deep momentum filter, different timing than FRAMA/CCI. 1.1% risk optimal for DD control.
- **Heikin-Ashi color flip (B25):** Smoothed HA candle red-to-green state transition. SOL S=1.24, +80.6%, DD=-7.3%, 215 trades, WR=61.9%. Smooth=4, ADX>15. True state machine entry (not oscillator). Comp=51.9 -- lower ceiling than FRAMA/CCI but unique signal type.
- **CCI(20) zero-line cross (B29):** CCI crosses above 0 from negative = momentum shift. SOL S=1.46, +201.8%, DD=-9.37%, 206 trades, WR=64.1%, comp=72.1. STRONGEST new entry since ElasticReclaim. Single-signal optimal (multi-signal hurts). SMA50>SMA200 gate critical (+7.1 comp). All years positive on SOL. Different info channel than EMA pullback (statistical mean deviation vs raw price proximity). CCI(20) optimal period for 4h.
- **CCI cross threshold >+12 (B30):** Raising CCI threshold from >0 to >+12 filters 22 weak trades that were mostly losers. SOL S=1.77, +339%, DD=-8.13%, 203 trades, WR=69.0%, comp=77.3 -- **NEW ALL-TIME BULL RECORD**. Combined with tighter stop 2.2x + BE 0.8R. Threshold curve: >0=72.1, >5=73.9, >8=75.7, >10=76.3, **>12=76.6**, >14=75.3, >15=75.2. Peak at +12. The weak-trade filter is ENTRY quality optimization -- CCI barely crossing 0 = ambiguous signal, CCI crossing to +12 = confirmed momentum shift.
- **Ehlers Instantaneous Trendline crossover (B31):** DSP-based leading trendline (Hilbert Transform). Close crosses above IT from below + Close>SMA200 + SMA50>SMA200. SOL S=1.62, +250.9%, DD=-7.83%, 202 trades, WR=67.8%, comp=75.2 -- **NEW ALL-TIME BULL RECORD**. Alpha=0.035 is a sharp optimum. Fundamentally different from oscillators AND moving averages (uses signal processing, not averaging). WF=66% MARGINAL on SOL, WF=145% ROBUST on BTC. Test S=1.16 is best OOS Sharpe in bull pipeline. All years positive on SOL including 2022 (+14.2%). EXIT improvements from CCI pipeline HURT this entry -- IT entries are smoother/later, need standard wide exits (2.5x stop, 1.0R BE, standard trail).
- **Coppock Curve ROC(12,8)+WMA(6) zero-crossing (B32):** Fast Coppock (~2-day momentum flip) crosses above 0 from negative territory. SOL S=1.56, +216.9%, DD=-9.13%, 189 trades, WR=68.3%, comp=73.9 -- 3rd highest ever. SHARP period optimum (ROC 13/9 drops 13.2 comp). Standard 2.5x stop + 2.0% risk is optimal (wider stops and all exit tuning HURT). SMA50>SMA200 gate critical. BTC/ETH weak. Fundamentally different from oscillators -- measures momentum REVERSAL via rate-of-change, not price level.
- **Fisher Transform (Ehlers) crossover (B32):** Normalizes prices to Gaussian, creates sharp turning points. Period 20, stop 3.2x optimal (same as Ehlers IT). SOL S=1.39, +159.1%, DD=-9.30%, 218 trades, comp=64.8. Moderate entry -- lower ceiling than Coppock/CCI/IT but unique statistical normalization signal. BTC/ETH weak.
- **Volume-Weighted TSMOM crossover (B33):** Academic concept (Moskowitz 2012, Baltas & Kosowski 2020). VW_Return = sum(bar_return * relative_volume) over lookback. Cross above -0.01 from below. lb=18, th=-0.01, r1.5%, s2.0x ATR. SOL S=1.84, +232.0%, DD=-8.00%, 215 trades, WR=71.6%, comp=78.5 (0.8 below record). **WF=93% ROBUST** (best WF/comp combination ever). Test S=1.76 is best OOS Sharpe in bull pipeline. Volume-weighting is genuine alpha -- high-volume momentum shifts carry more predictive information. th=-0.01 is NOT overfit (improves WF from 69% to 93%). BTC/ETH weak IS but ETH improves massively OOS. Compound variant (r1.8% s2.5 partials 1/2/3R BE1.5R, comp=78.3) passes WF on ALL 3 assets (SOL 90%, BTC 100%, ETH 551%).
- **Funding rate neg→pos crossover on ETH (ALT1):** ALTERNATIVE DATA entry — Bybit funding rate crosses from negative to positive (shorts capitulating) = sentiment shift. + RSI(14)>50 + Price>EMA(100) + Price>SMA(200). ETH-ONLY: S=1.32, +42.4%, DD=-3.01%, 71 trades, WR=63.4%, WF=86% ROBUST. All years profitable including 2022 bear (+$18K). EMA(100) is optimal (50→100 = S jumps 1.11→1.35). Funding<0 exit IS the risk management (traditional loser cuts/partials are redundant). NO SMA50 gate (kills WF). Simple baseline > all 21+ optimized configs. First ETH strategy with genuine alt-data edge. Fills the empty ETH bull portfolio slot (ETHKeltnerModern S=0.95 was dropped). Data requirement: Bybit funding rate API (8h, forward-filled to 4h).
- **Aggressive loser cut for SOL (B4):** Deep loser R<-0.4 at bar 3 (vs standard R<-0.6 bar 4), mod loser bar 8. First SOL qualification (S=0.92, DD=-7.8%). SOL needs 0.5% risk for DD control.
- **Break of Structure entry (B5):** SMC pullback + breakout above swing high. FIRST strategy to qualify on ALL 3 assets from baseline (BTC S=1.02, ETH S=1.08, SOL S=0.85). Record-low DD (ETH -4.1%). Structural stop at pullback low = higher quality entries but wider stops. Tighter stop cap (1.3x) pushes BTC to S=1.16 but kills SOL.
- **EMA(300) + ATR percentile regime filter (B5):** Multi-TF vol regime filter on Donchian. Dual trend gate (SMA200+EMA300) + ATR pctile>40th. **BEST SOL SHARPE EVER (S=1.11, +49.5%, DD=-6.7%)**. Also BTC S=1.11. ETH dead (S=0.70). Aggressive loser cut HURTS on this strategy (opposite of plain Donchian).

---

## Failed Patterns

- **EMA crossover on ETH:** Negative Sharpe across all iterations. ETH does not respond to EMA20/50 crossover.
- **Pullback buy (V-shaped EMA dip recovery):** Low Sharpe (~0.47 best) across all assets. Produces low DD (-5.7% BTC) but not enough return/Sharpe to qualify. May have value as portfolio complement if Sharpe can be improved.
- **1.1x ATR stop:** Too tight for crypto 4h -- causes excessive stop-outs and INCREASES DD.
- **Break-even at 0.5R:** Cuts winners too early. Sharpe drops significantly.
- **Donchian period 30 (B1, B7):** Too slow -- loses edge vs 20-bar period. Weekly Donchian (30-bar) has higher WR (42.7% SOL) but lower Sharpe and fewer trades.
- **Pullback proximity filter (distance to EMA in ATR):** Hard to calibrate -- too tight = signal starvation, too wide = noise.
- **Three-stage partial cascade (B16-B18):** Partials WORK for trend-following when: small portions (20/25/35), early R thresholds (1.5/2.5/3.5R), STANDARD trail (not tighter), higher risk (~1.9-2.0%). Best config: 20%@1.5R, 25%@2.5R, 35%@3.5R + standard trail (4R->2x, 2R->2.5x, <2R->3x) at 1.9% risk = S=1.52, +211.2%, DD=-9.66%, comp=73.0 (RECORD #12). Standard trail + partials > tighter trail + partials because partials already handle risk reduction, wider trail lets remaining position run further. WR=65.0% (partial closes almost always profitable). Portion floor ~15% (below = too small to matter). REVERSES B2 finding (which used large portions on Donchian with no trail innovation).
- **MACD on ETH/SOL:** Consistently negative Sharpe across all iterations. MACD histogram only works on BTC.
- **Mod loser bar 8 (vs 10):** Too aggressive -- marginally worse Sharpe. Bar 10 is the sweet spot for moderate losers.
- **Trail start 1.3x (vs 1.5x):** Too tight for trend-following -- reduces return without improving Sharpe.
- **RSI>55 filter on Donchian:** Neutral -- no WR improvement, marginal Sharpe impact. RSI>50 helps ETH slightly but adds complexity for minimal gain.
- **ADX as primary entry (B3):** Too noisy -- generates 183-250 trades (vs Donchian's 120). WR=33-34% is lowest. ADX works as FILTER but not as primary signal.
- **Risk 1.0% + cap 0.7:** DD blows to -10.5% on BTC. Need risk 0.7% to keep DD under -8% with cap 0.7.
- **RSI overbought exit (B4):** KILLS trend-following. RSI>75 tight trail cuts big winners. BTC S=1.21->0.63, Return +68%->+21%. Same lesson as partials. ALL winner-capping exits are DEAD for trend-following.
- **Donchian period 15 (B4):** Too many noisy signals for SOL. Donchian 20 still optimal even for fast-moving SOL.
- **Liquidity sweep entry (B5):** SMC stop-hunt reversal (sweep below swing low + reclaim). Dead on BTC (S=0.19). Low trade count, too noisy. Not enough structural confirmation.
- **Tighter stop 2.0x on ElasticReclaim (B10):** WORSE than 2.5x -- more stop-outs = more whipsaw DD. 2.5x is optimal for pullback entries.
- **RSI confirmation on pullback (B10):** Removes 75% of trades, WR unchanged (32.6% vs 31.8%). RSI doesn't predict pullback quality. DEAD.
- **ATR percentile floor 50 (B5):** Too aggressive -- removes too many trades (96 vs 102 BTC), Sharpe drops. Floor 40 is optimal.
- **Aggressive loser cut on VolRegimeDonchian (B5):** HURTS (S drops from 1.11 to 1.07). ATR pctile filter already removes the trades that aggressive loser cut would catch. Double-filtering losers = cutting recoveries.
- **1.2x ATR stop on VolRegimeDonchian (B5):** SOL S=1.16 (best ever) but BTC DD=-8.2% fails. Too tight for BTC's wider pullbacks even with vol filter.
- **FRAMA period 40 (B25):** Too responsive, generates false signals. Period 60 optimal (comp 66.6 vs 58.2). Period 80 improves Sharpe but DD too high.
- **TRIX(12) with TRIX>0 gate (B25):** Too restrictive, only 86 trades. TRIX(15) without TRIX>0 gate doubles trades (170) and improves Sharpe (0.88->1.40).
- **Tighter trail on FRAMA (B25):** Trail 2.5/2.0/1.5 (vs standard 3.0/2.5/2.0) HURTS FRAMA -- cuts trend-following winners too early. Comp 66.6->61.2.
- **HA smooth=3 + ADX=25 (B25):** Too fast + too strict = fewer, worse signals. SOL S=0.90 vs smooth=4/ADX=15 S=1.24.
- **Time-decay trail for trend-following (B26):** Trail mult decaying by 0.01/bar KILLS trend strategies. Comp 66.6->59.8. Winners need WIDE trail throughout duration, not tightening over time. Time-decay may work for mean-reversion (short holds) but is DEAD for trend-following.
- **TTM Squeeze / BB-KC squeeze breakout (B31):** Concept works (high WR 70.6%) but too few trades (~100) for 4h crypto. BB_MULT/KC_MULT changes degrade quality. Squeeze events are rare on 4h. May work on lower timeframes.
- **Pure fixed ATR profit targets (B31):** comp=58.1 (MUCH worse than trailing stops). "Take profits early" loses the tail of big trend winners. Hybrid (fixed first target + trail for rest) recovers to comp=68.3 but still worse than pure cascade trail (75.2).
- **Tighter exits on Ehlers IT entries (B31):** Stop 2.2x + BE 0.8R + bar7 loser cut HURTS Ehlers (comp 75.2->73.1). IT entries are smoother/later than CCI -- they need WIDER stops, not tighter. Exit architecture is ENTRY-DEPENDENT, not universal.
- **SMA50 gate removal on Ehlers (B31):** Marginally worse (comp 75.2->74.8). SMA50 gate adds a small quality filter even with Ehlers IT as primary signal.
- **Granular loser cuts on FRAMA(60) (B26):** DLB=7/MLB=18 from sideways made FRAMA(60) WORSE (comp 66.6->65.0). Trend entries need more patience -- early loser cuts remove valid pullback entries that would recover. Sidebar: marginally helps FRAMA(80) where signals are already more filtered.
- **Multi-signal portfolio for bull (B26):** FRAMA+TRIX+HA multi-signal DEAD. Trend trades last 30-200 bars so new signals fire while positions are open -> margin issues, quality dilution, higher DD. Portfolio approach is regime-specific (works for sideways 2-10 bar trades, fails for bull).
- **Earlier partial profits on FRAMA (B26):** 25%@1.2R/30%@2.0R/35%@3.0R reduces return vs standard 20%@1.5R/25%@2.5R/35%@3.5R. Winners run longer with delayed partials -> higher composite.
- **Stochastic %K filter on EMA dip-reclaim (B13):** Removes 32% of trades (166->112 SOL), WR only improves 32.5%->35.7%. Sharpe drops 1.32->0.98. The EMA dip-reclaim IS the quality filter -- Stochastic adds redundant confirmation.
- **Aggressive loser cuts on SMA50-gated strategies (B14):** R<-0.6 bar 6, R<=0 bar 15 HURTS WR (36.6%->32.7%). SMA50 gate already filters bad entries, so aggressive loser cuts remove trades that would recover. Same pattern as B5 VolRegimeDonchian. Patient loser cuts (R<-0.8 bar8, R<=0 bar20) remain optimal.
- **EMA(30) on SOL (B15):** Diminishing returns. S=1.46 baseline vs EMA(25) S=1.48. EMA(25) is OPTIMAL for SOL -- deeper than 25 loses signal quality.
- **BE 0.8R (B15):** Slightly worse than 1.0R (S=1.41 vs 1.45). Earlier BE stops remove trades that would run further. 1.0R remains optimal.
- **Sideways loser cuts on bull trend-following (B16):** Mod loser bar 10 (vs 20) HURTS -- cuts flat trades that recover in next trend leg. WR drops 36.4%->28.5%. Bull trends need PATIENCE on flat trades. Bar 20 is optimal for trend-following, bar 10 for mean-reversion.
- **Position cap as DD lever for SOL (B16):** Cap 0.6 vs 0.7 DOES NOT AFFECT SOL at 1.6% risk -- positions never hit cap. Cap only matters for BTC. Risk % is the real DD lever for SOL.
- **Profit ratchet (B6):** Tighten trail to 0.5x ATR at 2R profit. ANOTHER winner-capping mechanism. BTC S=1.21->0.71, SOL S=1.11->0.80. ANY trail tightening on winners = DEAD.
- **Signal-based loser exit EMA50/EMA20 (B6):** Close below EMA while losing = exit. REDUNDANT with existing loser cuts. Converges to record at conservative params (doesn't fire). Harms at aggressive params (cuts recoveries). **Exit architecture for bull trend-following is NEAR OPTIMAL.**
- **ATR percentile regime adaptation (B21):** High vol = wider trail + lower risk, low vol = tighter trail + higher risk. DEAD -- the ATR-based stop already implicitly adapts. Explicit regime multipliers (risk 0.85x/1.15x, trail 1.15x/0.90x) reduce Sharpe. comp=69.6 vs 73.6 record.
- **RSI 35-65 zone gate on ElasticReclaim (B21):** Removes only 2 overextended losers on SOL (234->232 trades). Marginal +0.1 comp standalone. NO EFFECT in multi-signal context (removed trades picked up by secondary signals). Not worth the complexity.
- **SMA200 slope filter for chop detection (B22):** SMA200 declining = block entries. Fixes 2026 (+0.3%) but kills early-trend entries in 2022/2023. Costs 2-6 comp points. Risk scaling (0.5x-0.85x) preserves entries but dilutes returns. EMA50 slope DESTROYS everything. SMA200 is too slow for entry filtering.
- **Structural HH / BOS gate (B22):** Price > 20-bar swing high from N bars ago. Kills HALF the trades (241->121). Pullback entries are naturally BELOW recent swing highs -- structural HH conflicts with the pullback entry concept. WR=72-74% (best ever) but return halves.
- **ADX floor + DI directional gate (B22):** ADX>20 + DI+>DI- kills too many trades (241->155). SOL comp=55.8, 2026 not fixed. ADX doesn't help because pullback entries occur when ADX is temporarily low (momentum pause).
- **EMA(10) with modern exits on BTC (B23):** EMA(10) worked in B11 with old exits but catastrophic with modern partials. BTC S=0.80, DD=-11.80%. Too many false pullbacks on fast EMA when partials amplify position sizing. EMA(25) is optimal for BTC with modern exits.
- **Lower risk (1.0%) on BTC ElasticReclaim (B23):** Reducing risk from 1.1% to 1.0% kills BTC Sharpe (1.35->0.86). BTC needs 1.1% minimum for sufficient position sizing with modern exits.
- **Keltner mult 2.0 for ETH (B23):** Wider Keltner band removes too many good breakouts. ETH trades drop 140->104, S drops 0.90->0.71. Keltner 1.5x remains optimal.
- **Removing SMA50 gate from BTC ElasticReclaim (B23):** Helps DD (-8.79->-5.93) but S drops 1.35->1.16. SMA50 gate filters important bad entries on BTC pullback strategies.
- **Adaptive exit in weak environments (B22):** Faster loser cuts (bar 4-6, R<-0.4 to -0.6) when SMA200 declining at entry. Best return ever (+210%) from freed capital, but 2026 NOT FIXED because the 2 bad trades hit the ATR stop at bar 2-3 before any loser cut triggers. The problem is stop-loss timing, not hold duration.
- **EMA(20) with modern exits (B27):** More signals but lower quality than EMA(25). SOL comp=65.4 vs record 74.6 (-9.2). Lower risk (1.6%) helps DD but kills return. EMA(25) is definitively optimal for modern exit architecture.
- **Dual EMA(15/25) filter (B27):** Requiring dip below BOTH EMAs is a no-op -- pullbacks to EMA(25) almost always also penetrate EMA(15). When relaxed, converges to single-EMA baseline. EMAs too close (15 vs 25) to provide independent information.
- **EMA slope acceleration gate (B27):** 2nd derivative of EMA(25) > 0 as entry filter. COMPLETELY NEUTRAL. 1-bar accel removed only 7/241 trades (replaced by secondaries). 3-bar smoothed accel HARMFUL (comp -3). Acceleration cannot predict pullback quality -- dip depth already captures this.
- **Supertrend flip as primary entry (B28):** Entries fundamentally late -- indicator confirms trend AFTER optimal pullback window. SOL comp=60.5 (-14.1 below record). 223 trades but low quality. Not worth optimizing.
- **Supertrend as trailing stop (B28):** Creates premature exits (302 vs 241 trades). WR=73.8% (highest ever) but winners truncated. ATR time-decay trail remains superior for trend-following. comp=64.7.
- **Supertrend binary filter (B28):** Blocking entries when Supertrend bearish then raising risk to fill DD budget converges to same comp as 0.75x risk tier approach (~74.4). Neither beats record.
- **CCI -100 recovery for bull (B29):** Deep oversold (CCI < -100) in a bull trend = genuine reversal, not pullback. DD=-22.6% SOL, -27.3% ETH. DEAD.
- **Multi-signal on CCI zero-cross (B29):** Adding Stoch+Keltner secondaries to CCI zero-cross HURTS (72.1->69.5). CCI already fires 206 times, enough trades. Secondaries add noise not diversification.
- **CCI(14) for bull 4h (B29):** Too noisy -- comp drops 72.1->60.3 vs CCI(20). CCI(20) = 5-day cycle is optimal for 4h momentum.
- **Time-decay trail on CCI bull entries (B30):** 2% decay/bar KILLS CCI bull trades. comp drops 72.2->62.1. CCI momentum trades need consistent wide trail -- different from mean-reversion where time-decay works.
- **Quality-scaled risk by CCI depth (B30):** CCI depth before crossing 0 doesn't predict trade quality. Variable 1.6-2.2% risk converges to same comp as flat 2.0% (72.1 both ways). Quality signal is too noisy.
- **CCI(60) slow filter on CCI zero-cross (B30):** Removes too many good bull trades (206->159 at floor -20, 180 at -50). Different from sideways where CCI(60)>-20 helped. Bull CCI entries don't benefit from slow CCI filtering.
- **Wider partial cascade on CCI (B30):** Stage1 at 2.0-2.5R (vs 1.5R) HURTS CCI. comp drops 77.3->76.6. CCI entries have shorter optimal hold duration than EMA pullback -- take profits earlier.
- **Aroon Oscillator as trend entry (B32):** Time-since-extreme measurement. Period 20 optimal on SOL (comp=59.8, S=1.23). Period 30 is weak (comp=39.0). BTC NEGATIVE Sharpe (-0.08). Time-based info channel has lower predictive power than momentum/price indicators. Not competitive with CCI/Ehlers/Coppock.
- **Coppock Curve with long periods (B32):** Original monthly-equivalent periods ROC(84,66)+WMA(60) = 24 trades on SOL (signal starvation). Even ROC(28,21)+WMA(14) only gives 112 trades at S=0.61. Must use fast periods (ROC 12/8 + WMA 6) for 4h crypto.
- **Exit tuning on Coppock (B32):** ALL trail, partial, BE, and hold changes are NEGATIVE for Coppock zero-crossing. Stop/risk grid: wider stops all reduce comp (2.5x=73.9 > 3.0x=71.3 > 3.2x=68.6 > 3.5x=66.9 at 2.0% risk). Default exit framework is optimal for this entry type.
- **Fisher Transform short periods (B32):** Period 6/8 are worse than 10/12/14/20. Period 20 is optimal (S=1.46 at 1.3% risk). Longer normalization window creates better signals on 4h crypto.
- **Coppock Curve WF failure (B32):** comp=73.9 IS but WF=56% WEAK. ROC(12,8)+WMA(6) is a sharp single-point period optimum -- ROC(13,9) drops 13.2 comp. Sharp parameter sensitivity = overfit risk confirmed by WF. The 2-day momentum flip signal partially captures SOL-specific regime in training period (2021-2024 massive bull) that doesn't fully generalize.
- **Fisher Transform WF failure (B32):** WF=41-48% is the worst of all 3 BB32 entries. Statistical normalization signal degrades most OOS. Fisher crossovers are noisy on 4h crypto -- too many false signals in choppy OOS periods.
- **Rolling Hurst Exponent as regime gate (B33):** H>0.55 = trending regime gate on Ehlers IT. HURTS at EVERY threshold (0.40-0.60). Best H>0.50 = comp=77.2 vs baseline 79.3 (-2.1). Rolling Hurst on 100-bar 4h window is too noisy -- H fluctuates around 0.5 during valid trend entries. Same pattern as every other gate on Ehlers IT. DEAD.
- **Permutation Entropy as quality gate (B33):** PE<0.85 on CCI zero-cross. PE is a NO-OP on 4h crypto -- values always <0.90 at CCI entry times. PE<0.90/0.92/0.95/1.0 all give IDENTICAL results. Crypto 4h data is inherently low-entropy (structured) by PE's measure. Below 0.90 gate kills trades aggressively. Window/order parameters irrelevant. DEAD.
- **Aroon Oscillator WF failure (B32):** WF=57% despite exit optimization (wider trail + DLB7 improved IS comp 59.8->68.0). Time-since-extreme entry is regime-dependent -- works when SOL trends cleanly (training) but degrades in choppy/ranging OOS periods.
- **New asset expansion for bull (B34):** AVAX, LINK, DOT, DOGE tested with all 3 production strategies (ElasticMultiSignal, DonchianModern, VW-TSMOM). ALL dead -- SOL dominates 2-3x on Sharpe. DOGE best new asset (DonchianModern S=0.91) but DD=-10.1% fails CFT gate. LINK/DOT negative Sharpe. New assets lack SOL's 4h trend structure. DEAD.
- **ML veto gate on bull entries (B34):** XGBoost walk-forward (27 OHLCV features, expanding window) as veto on ElasticMultiSignal SOL + DonchianModern BTC. OOS accuracy ~51% = random. SOL: marginal +2.4 comp at th=0.40 (14 trades filtered, likely luck). BTC: ML HURTS at every threshold (-3.8 to -16.0 comp). CLIFF at th=0.50->0.52 on both assets (trades cluster at prob ~0.50). Same pattern as sideways B40. OHLCV features lack predictive power for trade-level filtering on 4h crypto. DEAD.
- **Extreme negative funding squeeze (ALT1 S1):** Funding < -0.03% + OI rising + SMA200. Signal starvation (5-33 trades). Extreme negative funding is inherently rare on 4h. Relaxing threshold loses the squeeze signal. DEAD.
- **OI breakout confirmation (ALT1 S2):** Donchian breakout + OI rising 7% + funding positive. Triple filter = massive signal starvation (4-14 trades). OI+funding add no alpha over plain Donchian breakout. DEAD.
- **SMA50>SMA200 gate on FundingMomentumLong (ALT2):** KILLS strategy. WF drops 86%→51%, trades 71→47. Funding crossovers are independent of SMA50/200 relationship — the gate over-filters valid OOS entries. Opposite of OHLCV bull strategies where SMA50 gate helps.
- **Partials/loser cuts on FundingMomentumLong (ALT2):** Partials add +0.3 comp (not worth complexity). Loser cuts HURT. The funding<0 exit IS the natural risk management — OHLCV-based exit rules are redundant.
- **OI confluence on FundingMomentumLong (ALT2):** Signal starvation — requiring OI rising at funding crossover drops trades to 1-18. DEAD.
- **Funding depth filter (ALT2):** Requiring funding > 0.005% (not just > 0) drops trades to <16. DEAD.
- **FundingMomentumLong on SOL/BTC (ALT1):** SOL S=0.34, BTC S=0.14. The funding-to-price link is ETH-specific. DEAD on non-ETH assets.
- **Volatility-regime adaptive trail (ALT3):** Adapt trail width to ATR percentile (wider in high vol, tighter in low vol). 8 configs × 3 strategies. Baseline wins on SOL (ElasticMulti -0.8, Ehlers -4.8). BTC marginal +1.9 (noise). ATR-based stop already implicitly adapts. DEAD.
- **Cross-sectional momentum gate (ALT4):** Rank BTC/ETH/SOL by 7-28d momentum, gate entries on rank. Kills 30-60% of trades indiscriminately. SOL -7.1 comp, BTC -1.7 comp. Ranking doesn't predict per-asset trade quality. DEAD.
- **Ensemble multi-lookback Donchian (ALT6):** Donchian(10/15/20/30) consensus voting. At constant risk, 3/4 majority comp = IDENTICAL to baseline single Donchian(20). WR improves +3% but Sharpe unchanged. Signals 95%+ correlated. Unanimous (4/4) crashes OOS. DEAD.
- **Directional Change (DC) framework (ALT5):** Event-driven entries: bullish DC when price rises >= threshold% from running low. SOL best IS comp=70.3 (near record) but WF=43% CATASTROPHICALLY WEAK. All configs crash OOS (Train S=1.65 → Test S=0.71). DC on 4h bars converges to regular momentum breakout — no structural advantage over existing indicators. DC exit also dead (1014 trades, 41.7% WR). DEAD.

---

## Current Best Strategy

**BB31_S2_EhlersInstantTrend (OPTIMIZED)** on SOL-4h: S=1.86, +203.9%, DD=-5.99%, 204 trades, WR=69.1%, composite 79.3
- Ehlers Instantaneous Trendline (DSP/Hilbert Transform) crossover. Alpha=0.035 (sharp optimum).
- Close crosses above IT from below + Close>SMA200 + SMA50>SMA200
- Optimized exits: 3.2x ATR stop, 1.5R BE, tighter trail (1.5/2.0/2.5), earlier partials (1.0/2.0/3.0R), hold 100
- WF: SOL 71% ROBUST (Test S=1.43), BTC 176% ROBUST -- FIRST ROBUST walk-forward at this composite level
- Key: Wider stop + tighter trail = more room for entry + capture profits before giveback
- Runner-up: BB30_S3_CCIZeroCrossHighThresh SOL S=1.77, +339%, DD=-8.13%, comp=77.3
- 3rd place: BB32_S2_CoppockCurveBull SOL S=1.56, +216.9%, DD=-9.13%, comp=73.9

---

## Batch History

### Bull Batch 1 (2026-03-04)
- S1: EmaCrossMomentum - FAILED (+40.6% BTC, S=0.98, DD=-9.1%)
- S2: DonchianBreakout - QUALIFIED on ETH (+48.7%, S=0.87, DD=-7.0%)
- S3: PullbackBuy - FAILED (+16.7% BTC, S=0.47, DD=-5.7%)
- Qualifiers: 1/3
- Key findings:
  1. Donchian breakout is the strongest signal family -- all 3 assets positive Sharpe from baseline
  2. EMA crossover works on BTC only (S=0.98), dead on ETH (negative Sharpe)
  3. Pullback gives low DD but low Sharpe -- defensive but not enough alpha
  4. DD is the hardest qualification gate -- risk 0.8-1.0% needed to approach -8%
  5. 1.3x ATR stop is the sweet spot (better than both 1.5x and 1.1x)
  6. SMA200 B&H benchmarks: BTC +442%, ETH +426%, SOL +5,353% -- massive beta, all strategies have deeply negative alpha vs benchmark
  7. BTC is the cleanest trending asset, ETH responds to breakouts, SOL has most DD

### Bull Batch 2 (2026-03-04)
- S1: DonchianPartial - FAILED (+29.3% ETH, S=0.70, DD=-6.1%) -- partials HURT trend-following
- S2: DonchianLoserCut - QUALIFIED on BTC (+58.9%, S=1.15, DD=-7.5%) -- NEW RECORD #2
- S3: MACDTrendRider - QUALIFIED on BTC only (+46.1%, S=1.16, DD=-6.3%)
- Qualifiers: 2/3
- Key findings:
  1. **CRITICAL: Partials HURT trend-following** -- opposite of sideways. S=0.87->0.70 on ETH. Let winners run.
  2. Granular loser cut = biggest exit improvement (+10% Sharpe). Deep losers R<-0.6 cut at bar 4 is optimal.
  3. Dynamic max hold (80 for winners) is free improvement
  4. MACD works on BTC only (S=1.16). Dead on ETH/SOL. ADX>25 is critical filter.
  5. Risk 0.7% for Donchian, 0.5% for MACD -- noisier entries need more DD cushion
  6. BTC is the best asset for BOTH signal families. ETH second for Donchian only.
  7. Mod loser bar 10 optimal (bar 8 too aggressive), trail 1.5x optimal (1.3x too tight)

### Bull Batch 3 (2026-03-04)
- S1: DonchianRSIConfirm - QUALIFIED on BTC (+69.3%, S=1.22, DD=-7.5%) -- RSI>50 marginal, cap 0.7 is the real gain
- S2: DonchianAmplified - QUALIFIED on BTC (+68.2%, S=1.21, DD=-7.4%) -- NEW RECORD #3, cap 0.7 pure improvement
- S3: ADXTrendStrength - FAILED (+53.6% BTC, S=1.18, DD=-8.6%) -- ADX too noisy as primary entry
- Qualifiers: 2/3
- Key findings:
  1. **Cap 0.5->0.7 is FREE improvement** -- +16% return, +5% Sharpe, same DD on BTC
  2. Cap only matters for BTC (tight ATR relative to price). ETH/SOL unchanged.
  3. RSI>50 filter is marginal (+0.3 composite). RSI>55 is neutral. Entry gates are near saturation.
  4. ADX as primary entry is dead -- too noisy, too many trades (183-250), DD fails
  5. Donchian breakout entry is clearly the best signal family for bull trend-following
  6. Risk 1.0% + cap 0.7 = DD -10.5% (too much). Risk 0.7% + cap 0.7 = DD -7.4% (optimal)

### Bull Batch 4 (2026-03-04)
- S1: SOLTunedDonchian - QUALIFIED on SOL (+29.8%, S=0.92, DD=-7.8%) -- first SOL qualification!
- S2: MomentumExitDonchian - FAILED (+21.0% BTC, S=0.63) -- RSI overbought exit KILLS trend-following
- S3: KeltnerBreakout - QUALIFIED on ETH (+68.4%, S=1.16, DD=-7.7%) -- best ETH result ever
- Qualifiers: 2/3
- Key findings:
  1. **Keltner Channel is the BEST entry for ETH** (S=1.16 vs Donchian S=0.81). Keltner adapts to volatility.
  2. **SOL qualifies with aggressive loser cut** (R<-0.4 bar 3) + 0.5% risk. First SOL qualification.
  3. **ALL winner-capping exits are DEAD** -- RSI overbought exit, partials, any mechanism that limits upside.
  4. Asset-specific optimal entries: BTC=Donchian, ETH=Keltner, SOL=Donchian(aggressive loser cut)
  5. Keltner 1.5x >> 2.0x. ETH all years positive. Only 94 trades but highest expectancy (1.60%).

### Bull Batch 5 (2026-03-04)
- S1: LiquiditySweepBuy - FAILED (BTC S=0.19, SOL S=0.76) -- SMC sweep entry too noisy
- S2: BreakOfStructure - QUALIFIED on ALL 3 ASSETS (BTC S=1.02 DD=-5.3%, ETH S=1.08 DD=-4.1%, SOL S=0.85 DD=-7.1%)
- S3: VolRegimeDonchian - QUALIFIED on BTC (S=1.11) + SOL (S=1.11, +49.5%, DD=-6.7%) -- **BEST SOL SHARPE EVER**
- Qualifiers: 2/3
- Key findings:
  1. **BOS qualifies ALL 3 assets** -- first ever. Pullback requirement filters false breakouts. Record-low DD (ETH -4.1%).
  2. **EMA(300)+ATR percentile regime filter = SOL S=1.11** -- best SOL result by far (was S=0.92). Multi-TF vol regime filtering removes chop.
  3. **Liquidity sweep is dead** -- SMC stop-hunt reversal doesn't work on 4h crypto. Too noisy for trend-following.
  4. **Aggressive loser cut is STRATEGY-SPECIFIC** -- helps plain Donchian SOL but HURTS VolRegimeDonchian (ATR pctile filter already does the same job).
  5. **BOS stop cap tradeoff:** 1.3x ATR cap pushes BTC to S=1.16 (near record) but SOL DD fails. Structural stops need more room on volatile assets.
  6. **ATR percentile floor 40 is optimal** -- 50 removes too many trades.

### Bull Batch 6 (2026-03-04)
- S1: DonchianProfitRatchet - FAILED (BTC S=0.71) -- ratchet = winner-capping, DEAD
- S2: VolRegimeRatchet - FAILED (SOL S=0.80) -- same ratchet problem
- S3: DonchianTrendExit - FAILED (converges to record, signal exit redundant with loser cuts)
- Qualifiers: 0/3
- Key findings:
  1. **Profit ratchet is DEAD** -- any mechanism that tightens trail on winners kills trend-following (same as partials, RSI exit)
  2. **Signal-based loser exits are REDUNDANT** -- existing time-based loser cuts (deep bar 4, mod bar 10) already catch the same trades
  3. **EXIT ARCHITECTURE IS NEAR OPTIMAL** for bull trend-following. Unlike sideways (where exits drove 80% improvement), bull exits are already converged. Entry and risk management are the remaining levers.

### Bull Batch 7 (2026-03-04)
- S1: DonchianVolRegime - FAILED (duplicate of B5_S3, identical logic)
- S2: RegimeRisk - QUALIFIED (BTC S=1.15, +60.5%, DD=-7.1%; SOL S=1.11, DD=-6.9%)
- S3: WeeklyDonchian - FAILED (BTC S=0.98, SOL S=1.09, not competitive)
- Qualifiers: 1/3
- Key findings:
  1. **Regime-adaptive risk WORKS** -- variable risk (0.55%/0.8%) based on ATR pctile gives BTC S=1.15 (vs flat 0.65% S=1.11). Better risk-adjusted performance.
  2. **Weekly Donchian (30-bar) is worse** -- fewer signals, lower return than 20-bar. SOL WR=42.7% (highest ever) but not enough to compensate. 20-bar is optimal.
  3. **DonchianVolRegime is the same as B5_S3** -- confirms EMA300+ATR pctile is the vol regime filter, not a new concept.
  4. **Risk innovation DOES work** (unlike exit innovation). Regime risk, quality-scaled risk are valid levers.

### Bull Batch 8 -- CFT REBOOT (2026-03-04)
- S1: SlopeAcceleration - QUALIFIED (SOL S=0.98 +54.5% DD=-7.1%, new entry concept)
- S2: TRIXMomentum - QUALIFIED (BTC S=1.12 +85.0% DD=-8.9%, 113 trades)
- S3: DonchianCFT - QUALIFIED **NEW RECORD #4** (BTC S=1.30 +81.1% DD=-6.2%, ALL 3 assets qualify)
- Qualifiers: 3/3 (FIRST BATCH WITH 100% QUALIFICATION!)
- Key findings:
  1. **CFT reboot = massive improvement.** Commission 0.1%->0.05% + wider stops 1.3x->2.5x + risk 0.7%->1.1% + adaptive trail = BTC S=1.30 (+7% Sharpe), Return +81% (+19%), DD -6.2% (better!)
  2. **Wider stops (2.5x ATR) are BETTER than tight stops (1.3x)** for CFT mode. Fewer stop-outs = higher WR (39% vs 37%), more room for trades to develop.
  3. **Adaptive trailing (Groq pattern) works.** 4R->2x, 2R->2.5x, <2R->3x ATR. Tightens on winners, wide for developing trades.
  4. **EMA slope acceleration (S1) is a new viable entry** -- different timing than Donchian. WR=41-46% is highest. Good portfolio complement.
  5. **TRIX (S2) works when relaxed** -- exact zero-line crossover too rare (17 trades). TRIX>0+rising gives 113 trades and S=1.12 BTC.
  6. **Patient loser cuts (R<-0.8 bar6, R<=0 bar15) work with wider stops** -- wider stops need more patience before cutting.
  7. **ALL assets positive all years (nearly)** -- only BTC 2022 at -2.6%. CFT challenge feasible.

### Bull Batch 9 (2026-03-04)
- S1: DonchianRiskPush - QUALIFIED (BTC S=1.31 +81.4% DD=-6.1%, marginal over B8 record)
- S2: DonchianVolumeWR - QUALIFIED (SOL +92.0% S=1.19 DD=-8.65%, 137 trades)
- S3: ElasticReclaim - QUALIFIED **NEW RECORD #5** (SOL +114.5% S=1.24 DD=-9.59% comp=53.1)
- Qualifiers: 3/3
- Key findings:
  1. **ElasticReclaim = NEW RECORD** -- EMA(15) dip-reclaim gives 176 trades SOL (2x Donchian). Highest return ever (+114.5%).
  2. **Pullback entry = different timing than breakout** -- portfolio diversification potential with Donchian.
  3. **Volume filter (VolumeWR) adds trades but NOT WR** -- 137 trades at 31% WR vs Donchian 97 at 34%. Noisier entries.
  4. **BTC DD is inherently worse for pullback entries** -- ElasticReclaim BTC DD=-12.7% never qualifies. BTC trends don't pull back to EMA cleanly.
  5. **WR did NOT improve** despite being a goal. 31-34% for pullback entries. Higher WR may need fundamentally different approach (e.g., confirm-then-enter rather than dip-buy).

### Bull Batch 10 (2026-03-04)
- S1: ElasticRiskPush - FAILED (SOL DD never <-10% with 2.0x stop, convergent at 2.5x)
- S2: ConfirmedPullback - FAILED (RSI filter killed 75% of trades, WR unchanged)
- S3: DualEntryPortfolio - QUALIFIED (BTC S=1.17 DD=-9.6%, SOL S=1.22 DD=-9.1%, 170-183 trades at 0.9% risk)
- Qualifiers: 1/3 (below record)
- Key findings:
  1. **2.0x ATR stop is WORSE than 2.5x for ElasticReclaim** -- tighter stop = more whipsaw DD. 2.5x is optimal.
  2. **RSI confirmation on pullback is DEAD** -- removes 75% of trades without improving WR. The dip-reclaim IS the confirmation.
  3. **Dual entry (Donchian+Elastic) confirms portfolio potential** -- 170-183 trades on different bars. But combining at reduced risk just averages returns down.
  4. **ElasticReclaim return-DD tradeoff is LOCKED** at DD=-9.59%/+114.5%. Can't push higher without exceeding -10%.
  5. **WR still ~31-33%** across all approaches. Need a fundamentally different concept for higher WR.

### Bull Batch 11 (2026-03-04)
- S1: ElasticEMA10 - QUALIFIED (BTC S=1.17 +116.7% DD=-9.89% comp=52.3 -- BEST BTC EVER, near record)
- S2: StochasticReclaim - QUALIFIED (SOL S=1.25 +96.8% DD=-9.76% comp=50.8, WR=35.0%)
- S3: MACDHistogramCFT - FAILED (BTC S=0.75 +34.4%, MACD dead for CFT mode)
- Qualifiers: 2/3
- Key findings:
  1. **EMA(10) is BETTER for BTC than EMA(15)** -- S=1.17 vs 1.08, +116.7% vs +103.9%, BTC qualifies! EMA(15) still best for SOL. Asset-specific EMA period.
  2. **Stochastic dip-reclaim: WR=35.0%** (vs 31.8% ElasticReclaim) -- first meaningful WR improvement. Stoch 30/40 > 20/30. Fewer trades (117 vs 176) = lower return.
  3. **MACD is DEAD for CFT mode** -- wider stops hurt lagging entries. MACD is a tight-stop entry type.
  4. **SMA50>SMA200 gate** adds value for Stochastic (filters chop above SMA200).

### Bull Batch 12 (2026-03-04)
- S1: ElasticBTCTuned - QUALIFIED (SOL S=1.24 +100.5% DD=-9.02% comp=49.9, EMA(10)+SMA50 gate)
- S2: ElasticSMA50Gate - QUALIFIED (SOL S=1.30 +111.2% DD=-9.28% comp=53.7, EMA(15)+SMA50 gate)
- S3: ElasticEMA20 - QUALIFIED **NEW RECORD #6** (SOL S=1.32 +157.4% DD=-9.66% comp=60.7)
- Qualifiers: 3/3
- Key findings:
  1. **EMA(20) is OPTIMAL for SOL** -- deeper pullbacks = higher quality entries. S=1.35 at 1.1% risk (DD=-8.24%), S=1.32 at 1.3% risk (+157.4%, comp=60.7). Best composite ever by +7.6.
  2. **EMA period is ASSET-SPECIFIC**: BTC=10 (fast trends), SOL=20 (deeper pullbacks). EMA(15) was a compromise that was suboptimal for both.
  3. **SMA50>SMA200 gate helps** -- filters 24 bad trades on SOL (176->142), WR 31.8%->34.5%, but also removes good trades reducing return. Net positive for Sharpe.
  4. **Risk 1.3% is optimal for EMA(20)** -- 1.4% DD=-10.36% (over), 1.35% DD=-10.01% (just over), 1.3% DD=-9.66% (safe). Deeper pullbacks allow higher risk because entries are higher quality.
  5. **Return-DD frontier pushed out** -- EMA(20) at 1.1% risk: DD=-8.24% with S=1.35 (best Sharpe). At 1.3% risk: +157.4% (best return/composite). The deeper pullback unlocked both.

### Bull Batch 13 (2026-03-04)
- S1: ElasticEMA20Gate - QUALIFIED **NEW RECORD #7** (SOL S=1.38 +179.8% DD=-9.83% WR=36.6% comp=65.2)
- S2: ElasticEMA25 - QUALIFIED (SOL S=1.43 +137.4% DD=-9.63% comp=59.2, BTC S=1.27 +132.2% DD=-8.87%)
- S3: StochElasticCombo - FAILED (Stochastic filter killed 32% of trades, Sharpe SOL 1.32->0.98)
- Qualifiers: 2/3
- Key findings:
  1. **SMA50>SMA200 gate on EMA(20) = RECORD #7.** WR 32.5%->36.6% (+4.1pp), Sharpe 1.35->1.41 at same risk. Filters 32 low-quality trades. Higher quality entries allow 1.5% risk.
  2. **EMA(25) has highest raw Sharpe (1.43 SOL)** but inherently higher DD. Can't push risk as high. At same risk, EMA(25) S=1.43 > EMA(20) S=1.35, but EMA(20)+SMA50Gate at higher risk wins on composite.
  3. **Stochastic filter on EMA(20) is DEAD** -- removes too many good trades (166->112). WR only +3.2pp. Double-filtering is redundant.
  4. **EMA(25) is best for BTC** -- S=1.27, +132.2%, DD=-8.87% at 1.1% risk. BEST BTC EMA result.

### Bull Batch 14 (2026-03-04)
- S1: ElasticEMA25Gate - QUALIFIED **NEW RECORD #8** (SOL S=1.45 +199.2% DD=-9.10% WR=36.9% comp=69.3)
- S2: ElasticTighterTrail - QUALIFIED (SOL S=1.36 +210.5% DD=-9.30% WR=37.0% comp=68.1 -- highest return ever)
- S3: ElasticLoserTuned - FAILED (aggressive loser cuts hurt WR 36.6%->32.7%)
- Qualifiers: 2/3
- Key findings:
  1. **EMA(25)+SMA50 gate = RECORD #8.** S=1.48 baseline (highest raw Sharpe ever), DD=-7.94% baseline (lowest DD ever). At 1.5% risk: +199.2%, comp=69.3 (+4.1 over B13 record).
  2. **Tighter trail WORKS when moderate.** 3R->1.8x, 1.5R->2.2x, <1.5R->2.8x. WR=37.0%, more trades (146 vs 134). +210.5% at 1.7% risk = highest SOL return ever. comp=68.1 (near record).
  3. **Aggressive loser cuts DEAD on SMA50-gated strategies.** Same as B5 VolRegimeDonchian. Good entry filter already removes the bad trades -- cutting survivors hurts recoveries.
  4. **EMA period trend continues**: 15->20->25 each improves SOL Sharpe (1.24->1.35->1.48 at baseline). May be approaching limit -- EMA(30) next?

### Bull Batch 15 (2026-03-04)
- S1: ElasticEMA30Gate - QUALIFIED (SOL S=1.44 +231.2% DD=-9.64% comp=69.0, EMA(30) shows diminishing returns)
- S2: ElasticEMA25TightTrail - QUALIFIED **MARGINAL RECORD #9** (SOL S=1.44 +211.4% DD=-8.67% comp=69.4)
- S3: ElasticEMA25BEtune - QUALIFIED (SOL S=1.41 +190.2% DD=-9.10% comp=67.3, BE 0.8R slightly worse than 1.0R)
- Qualifiers: 3/3
- Key findings:
  1. **EMA(30) = DIMINISHING RETURNS.** Baseline S=1.46 vs EMA(25) S=1.48. EMA(25) is OPTIMAL for SOL.
  2. **Tighter trail + EMA(25)+SMA50 = marginal record.** comp=69.4 (+0.1). System CONVERGING at comp~69.
  3. **BE 0.8R slightly worse than 1.0R** -- earlier BE cuts some trades that would run further.
  4. **CONVERGENCE SIGNAL:** B14 and B15 strategies all land at comp 67-69.4. Marginal improvements only. Entry+exit architecture near optimal for ElasticReclaim family on SOL 4h.

### Bull Batch 16 (2026-03-04)
- S1: ElasticPartialCascade - QUALIFIED **NEW RECORD #10** (SOL +197.9%, S=1.43, DD=-9.44%, WR=63.1%, comp=71.3)
- S2: ElasticLowCapDD - QUALIFIED (SOL +211.4% at 1.6%/0.6cap = ties record, cap doesn't bind on SOL)
- S3: ElasticSidewaysLoser - FAILED (sideways loser cuts HURT bull, WR drops 36.4%->28.5%)
- Qualifiers: 2/3
- Key findings:
  1. **THREE-STAGE PARTIAL CASCADE = RECORD #10.** Partials DO work for trend-following when: smaller portions (25/30/40), tighter trail, higher risk (2.0%). REVERSES B2 finding.
  2. **Partials allow higher risk (2.0% vs 1.6%)** because early profit-taking reduces max exposure. This is the "free lunch" -- more risk at reduced effective exposure.
  3. **WR jumps 36.4%->63.1%** because partial closes at 1.5R/2.5R are almost always profitable. 241 trades vs 140.
  4. **Low cap/risk gives S=1.49** (highest raw Sharpe ever!) but low return. No free lunch from cap tuning.
  5. **Sideways loser cuts HURT** -- mod loser bar 10 cuts flat trades that recover in bull trends. Bar 20 is optimal for trend-following.

### Bull Batch 17 (2026-03-04)
- S1: ElasticLaterPartials - QUALIFIED (SOL +203.8%, S=1.39, DD=-10.20% over limit, comp=70.3)
- S2: ElasticSmallerPortions - QUALIFIED **NEW RECORD #11** (SOL +211.8%, S=1.44, DD=-9.65%, comp=71.6)
- S3: ElasticTwoStagePartial - QUALIFIED (SOL +192.5%, S=1.39, comp=69.2)
- Qualifiers: 3/3
- Key findings:
  1. **Smaller partial portions (20/25/35) = RECORD #11.** Keep ~39% running after all stages (vs ~32% with 25/30/40). Higher return AND Sharpe.
  2. **Later partial R thresholds (2.0/3.0/4.0R) are WORSE** -- fewer trades reach higher thresholds, WR drops 63%->59%, Sharpe drops 1.43->1.39.
  3. **Two-stage partial is WORSE** -- three stages provide better granularity for risk reduction (comp 69.2 vs 71.6).
  4. **Partial cascade architecture: 3 stages, early R thresholds (1.5/2.5/3.5R), small portions (~20-25%) = optimal pattern.**

### Bull Batch 18 (2026-03-04)
- S1: ElasticStandardTrailPartial - QUALIFIED **NEW RECORD #12** (SOL +211.2%, S=1.52, DD=-9.66%, WR=65.0%, comp=73.0)
- S2: ElasticTinyPortions - QUALIFIED (SOL +227.3%, S=1.45, comp=71.6 -- portions 15/20/30 = same as 20/25/35)
- S3: ElasticRiskPushPartial - FAILED (SOL +302.8%, DD=-11.93% over limit)
- Qualifiers: 2/3
- Key findings:
  1. **Standard trail + partials = RECORD #12!** S=1.52 (highest ever, +0.08 over tighter trail). Tighter trail is REDUNDANT with partials.
  2. **Tiny portions (15/20/30) = FLOOR.** Same comp as 20/25/35. Below ~15% stage1, partial is too small to matter.
  3. **2.5% risk with partials = DD -11.93%.** Partials reduce but don't eliminate DD at high risk. Max safe risk is ~2.0%.
  4. **3 RECORDS IN 3 BATCHES (B16-B18)** from exit innovation, exactly mirroring sideways pipeline's B12-B16 breakthrough.

### Bull Batch 19 (2026-03-04)
- S1: ElasticTighterStopPartial - FAILED (SOL +221.7%, S=1.34, DD=-13.34% -- 2.0x stop still too tight)
- S2: ElasticSMA100Gate - FAILED (SOL +154.9%, S=1.33, comp=63.1 -- SMA100 gate too restrictive)
- S3: ElasticQualityRisk - QUALIFIED **NEW RECORD #13** (SOL +201.5%, S=1.57, DD=-9.44%, comp=73.6)
- Qualifiers: 1/3
- Key findings:
  1. **Quality-scaled risk = RECORD #13.** Shallow pullbacks (<0.5 ATR dip) get 1.3% risk (vs 1.9% base). S=1.57 (highest ever).
  2. **2.0x ATR stop with partials still DEAD** -- DD=-13.34%, confirms B10. 2.5x is optimal for pullback entries.
  3. **SMA100 triple gate DEAD** -- removes 25 good trades early in trends. SMA50>SMA200 is sufficient.
  4. **Quality-scaled risk improvement is MARGINAL** (+0.6 comp). The entry quality spectrum is narrow for ElasticReclaim.

### Bull Batch 20 (2026-03-04)
- S1: ElasticSlowEMASlope - FAILED (SOL +122.1%, S=1.33, comp=58.8 -- EMA(100) slope kills early trend entries)
- S2: ElasticWeeklyMomentum - FAILED (SOL +140.6%, S=1.38, comp=61.9 -- SMA(300) removes good trades)
- S3: ElasticDonchianCombo - QUALIFIED (SOL +199.2%, S=1.53, comp=73.0 -- near record but Donchian dilutes)
- Qualifiers: 1/3
- Key findings:
  1. **Multi-TF filters DEAD for bull pullback entries.** EMA(100) slope removes 36 trades, SMA(300) removes 22. Both kill early trend entries where slow indicators haven't caught up. SMA(200)+SMA(50) is the correct timescale for pullback entries.
  2. **Dual entry combo adds 10 trades but DILUTES quality.** Donchian breakouts are lower quality than ElasticReclaim on SOL. comp=73.0 < 73.6 record. For diversification, run strategies SEPARATELY.
  3. **CONVERGENCE SIGNAL:** B19-B20 both failed to meaningfully improve on record #13. Entry+exit+risk architecture NEAR OPTIMAL for ElasticReclaim on SOL 4h.

### Bull Batch 21 (2026-03-04)
- S1: ElasticATRRegime - FAILED (SOL +169.4%, S=1.48, comp=69.6 -- ATR regime adaptation doesn't help)
- S2: ElasticRSIMomentumGate - QUALIFIED (SOL +196.7%, S=1.57, comp=73.7 -- RSI 35-65 gate marginal)
- S3: ElasticMultiSignalPortfolio - ALL-TIME RECORD #14 (SOL +201.0%, S=1.61, DD=-8.53%, comp=74.6)
- Qualifiers: 2/3
- Key findings:
  1. **Multi-signal tiered portfolio WORKS.** Unlike B20 dual-entry (which diluted), tiered risk (primary 1.9-2.0% > secondary 1.3% > tertiary 1.2%) ensures quality signal dominates while adding ~7 diversified trades at lower risk.
  2. **DD improved to -8.53% (best ever with partials).** Multi-signal adds trades on different bars, smoothing equity curve.
  3. **RSI gate has NO EFFECT in multi-signal context.** Trades removed by RSI gate get picked up by Stoch/Keltner instead.
  4. **ATR regime adaptation DEAD.** The ATR-based stop already implicitly adapts to volatility. Explicit regime multipliers reduce Sharpe.

### Bull Batch 22 (2026-03-04)
- S1: MultiSignalSMASlope - FAILED (SOL +185.6%, S=1.59, comp=72.2 -- slope filter fixes 2026 but costs -2.4 comp)
- S2: MultiSignalStructuralHH - FAILED (SOL +99.9%, S=1.50, comp=58.7 -- BOS gate kills half trades)
- S3: MultiSignalAdaptiveExit - FAILED (SOL +210.1%, S=1.52, comp=72.0 -- best return ever but adaptive exit doesn't fix 2026)
- Qualifiers: 0/3
- Key findings:
  1. **2026 -0.7% is UNFIXABLE without comp damage.** 2 trades hit ATR stop on false SMA200 reclaim. Every chop filter costs 2-16 comp points.
  2. **SMA200 slope (lb=10) is the only filter that fixes 2026** but kills early trend entries (-6 comp). Risk scaling variants preserve entries but dilute returns.
  3. **Structural HH (BOS) conflicts with pullback entries.** Elastic reclaim enters AT pullbacks which are below recent swing highs. WR jumps to 72-74% but return halves.
  4. **Adaptive exit gave best return ever (+210.1%)** -- faster weak-env loser cuts free capital for winners. But 2026 not fixed because trades hit ATR stop before loser cut triggers.
  5. **CONCLUSION: Record #14 is correctly designed for bull markets.** Let sideways system handle choppy periods. -0.7% on 2 trades in a 4-month bear is noise, not a design flaw.

### Bull Batch 23 (2026-03-05) -- PORTFOLIO DIVERSIFICATION
- S1: BTCElasticModern - QUALIFIED (BTC S=1.35, +66.0%, DD=-8.79%, comp=52.3)
- S2: BTCDonchianModern - QUALIFIED (BTC S=1.35, +58.0%, DD=-5.60%, comp=47.5, ALL 3 assets qualify)
- S3: ETHKeltnerModern - QUALIFIED (ETH S=0.95, +24.8%, DD=-6.31%, comp=41.8)
- Qualifiers: 3/3
- Key findings:
  1. **Modern exits improve BTC Donchian to S=1.35** (vs B8 S=1.30). DLB=6 faster loser cut is optimal. Best BTC DD ever (-5.60%).
  2. **BTCDonchianModern qualifies ALL 3 assets** -- BTC S=1.35, ETH S=1.01, SOL S=1.22. Best BTC diversification candidate.
  3. **ETH Keltner is viable with aggressive loser cuts** (DLB=6, DLR=-0.6) + SMA50 gate + 0.8% risk. ETH S=0.95 is first ETH modern-exit qualification.
  4. **BTC ElasticReclaim matches Donchian on Sharpe (1.35=1.35)** but DD is worse (-8.79 vs -5.60). Donchian is better for BTC portfolio slot.
  5. **EMA(10) is DEAD with modern exits for BTC** -- catastrophic DD (-11.80%). Modern partials amplify position sizing which EMA(10)'s false pullbacks exploit negatively.
  6. **Portfolio now has 3 qualified components**: SOL Bull (S=1.61), BTC Donchian (S=1.35), ETH Keltner (S=0.95).

### Bull Batch 24 (2026-03-05) -- MAXIMUM RETURN (DD RELAXED)
- S1: MaxReturnMultiSignal - QUALIFIED (SOL +632.7%, S=1.35, DD=-17.7%)
- S2: GreedyElasticRunner - QUALIFIED (SOL +872.8%, S=1.19, DD=-24.2%) -- HIGHEST RETURN EVER
- S3: AllInDonchianElastic - QUALIFIED (SOL +442.4%, S=1.10, DD=-27.9%)
- Qualifiers: 3/3
- Key findings:
  1. **GreedyElasticRunner at 4.0% risk = +872.8% SOL** -- highest return ever. Widest trail (5R->2.5x, 2.5R->3x, <2.5R->3.5x) + delayed partials (2.0/3.5/5.0R) + no SMA50 gate. At 5.0% risk: +1,079.6% (10.8x return).
  2. **Return scales near-linearly with risk** for ElasticReclaim: 3% -> +614%, 3.5% -> +743%, 4% -> +873%, 4.5% -> +991%, 5% -> +1080%. Sharpe degrades gently (1.32 -> 1.10).
  3. **Multi-signal at 4.0% gives +633%** vs pure elastic at 4.0% +873%. Multi-signal adds signals but doesn't let individual winners run as long. For max return, single-signal with widest trail wins.
  4. **Dual entry (Donchian+Elastic) worst of 3** at +442%. Donchian entries dilute quality. More trades (291) but lower quality.
  5. **All strategies deeply negative alpha vs SMA200 B&H** -- this is pure leveraged beta capture, not alpha. The edge is position sizing, exit management, and risk control -- not signal prediction.
  6. **CFT-constrained sweep (348 combos):** Best return within DD>-10%: MultiSignal ER=2.0%/SR=2.0%/KR=1.5% wide trail = +256.1%, S=1.57, DD=-9.34%. BUT walk-forward = 65% MARGINAL (below 70% threshold). DD=-9.34% consumes 93.4% of DD budget = no margin for simultaneous drawdowns. REJECTED for production.
  7. **EXPERT PORTFOLIO DECISION:** Drop BB08_S3 DonchianCFT (replaced by BB23_S2 with modern exits). Final clean 3-component bull portfolio:
     - BB21_S3 ElasticMultiSignal (SOL 4h, S=1.61, DD=-8.53%, WF 85%)
     - BB23_S2 BTCDonchianModern (BTC 4h, S=1.35, DD=-5.60%, WF 103%)
     - BB23_S3 ETHKeltnerModern (ETH 4h, S=0.95, DD=-6.31%, WF 168%)
     All WF validated above 70%. Combined worst-case DD ~-20.4% but uncorrelated assets/signals = unlikely simultaneous.

### Bull Batch 25 (2026-03-05) -- NOVEL ACADEMIC ENTRIES
- S1: TRIXSignalCross - QUALIFIED (SOL S=1.40, +69.7%, DD=-7.8%, 170 trades, comp=52.6)
- S2: FRAMAAdaptiveTrend - QUALIFIED (SOL S=1.55, +149.4%, DD=-7.75%, 235 trades, comp=66.6)
- S3: HeikinAshiFlip - QUALIFIED (SOL S=1.24, +80.6%, DD=-7.3%, 215 trades, comp=51.9)
- Qualifiers: 3/3
- Key findings:
  1. **FRAMA is strongest novel entry** at S=1.55 on SOL -- fractal adaptive MA self-adjusts speed via fractal dimension. 235 trades (high frequency). Period 60 optimal. Best new entry signal since ElasticReclaim.
  2. **TRIX(15) signal crossover works** at S=1.40 on SOL. Removing TRIX>0 gate doubled trades and improved Sharpe (0.88->1.40). Deep triple-EMA smoothing filters noise well.
  3. **Heikin-Ashi color flip is a genuine STATE MACHINE entry** -- different info channel than oscillators/MAs. Smooth=4 + ADX>15. S=1.24 ceiling is lower than FRAMA/CCI but unique signal type.
  4. **All 3 concepts produce ~150-235 trades on SOL** -- high-frequency signals. All deeply beta-dominant (negative alpha vs SMA200 B&H). The edge is in exit management, not entry prediction.
  5. **FRAMA at comp=66.6 is competitive but below record** (BB21_S3 ElasticMultiSignal comp=74.6). Could serve as portfolio diversification signal.
  6. **BTC and ETH weak for all 3 novel entries** -- only TRIX on BTC approaches qualifying (S=0.81). These entries may be SOL-specific due to SOL's stronger trend characteristics.

### Bull Batch 26 (2026-03-05) -- FRAMA EXIT & PORTFOLIO OPTIMIZATION
- S1: FRAMAGranularExit - FAILED (SOL S=1.51, +141.7%, comp=65.0 -- below B25 baseline 66.6)
- S2: FRAMAPeriod80Tuned - QUALIFIED (SOL S=1.69, +140.0%, DD=-7.82%, comp=66.7)
- S3: FRAMATRIXPortfolio - FAILED (SOL S=1.23, +81.7%, DD=-9.28%, comp=51.2)
- Qualifiers: 1/3
- Key findings:
  1. **TIME-DECAY TRAIL KILLS TREND-FOLLOWING.** Trail tightening over time cuts big winners. Comp dropped 66.6->59.8 with decay. Sideways exit innovations do NOT transfer to bull.
  2. **FRAMA(80) gives best Sharpe (S=1.70 baseline, S=1.69 qualifying)** but requires risk 1.4% (vs 1.5% for p60) to keep DD under -8%. Period 80 is a Sharpe-DD tradeoff.
  3. **Granular loser cuts NEUTRAL-to-NEGATIVE for FRAMA trend entries.** DLB=7/MLB=18 marginally helps on p80 but hurts on p60. Trend entries need MORE patience, not less.
  4. **0.8R BE marginally better than 1.0R for FRAMA** (opposite of original expectation).
  5. **Multi-signal portfolio DEAD for bull trend-following.** Trades last 30-200 bars so signals overlap with existing positions. Causes margin issues, dilutes quality. Portfolio approach is REGIME-SPECIFIC -- works for sideways (2-10 bar trades), fails for bull (30-200 bar trades).
  6. **FRAMA optimization plateau reached.** B25 baseline comp=66.6, best B26 config comp=66.7. All exit/period/risk innovations produce marginal gains (<1 composite point). Entry signal is essentially optimized.

### Bull Batch 27 (2026-03-05) -- ELASTIC ENTRY OPTIMIZATIONS
- S1: ElasticEMA20Modern - FAILED (SOL S=1.42, +157.7%, comp=65.4 -- EMA(20) worse than EMA(25))
- S2: DualEMAElastic - FAILED (SOL S=1.57, +201.5%, comp=73.6 -- converges to single-EMA baseline)
- S3: EMAAccelerationElastic - FAILED (SOL S=1.61, +201.0%, comp=74.6 -- ties record, accel gate is dead)
- Qualifiers: 0/3 (S3 matches record exactly but doesn't beat it)
- Key findings:
  1. **EMA(25) is DEFINITIVELY optimal for modern exits.** EMA(20) gives more signals but lower quality = -9.2 comp. B12 found EMA(20) best with old exits, but modern partials amplify lower-quality signals' losses.
  2. **Dual EMA(15/25) is a no-op.** EMAs too close together -- dip below slow(25) almost always also dips below fast(15). No independent information.
  3. **EMA acceleration (2nd derivative) is COMPLETELY NEUTRAL.** Only removes 7/241 elastic trades, which secondaries replace. Cannot predict pullback quality.
  4. **ALL entry optimizations for ElasticReclaim converge to BB21 record.** EMA period, EMA count, EMA derivatives -- none improve on the current architecture. Entry signal is fully saturated.
  5. **Record comp=74.6 appears to be a HARD CEILING** for the ElasticReclaim+Stoch+Keltner architecture on SOL-4h. 27 batches, 82 strategies, ~570 iterations have not broken past it.

### Bull Batch 28 (2026-03-06) -- SUPERTREND EXPLORATION
- S1: SupertrendEntry - FAILED (SOL S=1.38, +126.5%, comp=60.5 -- entries fundamentally late)
- S2: SupertrendConfirmedElastic - FAILED (SOL S=1.58, +206.0%, comp=74.4 -- 0.2 below record)
- S3: SupertrendTrailExit - FAILED (SOL S=1.36, +154.1%, comp=64.7 -- premature exits)
- Qualifiers: 0/3
- Key findings:
  1. **Supertrend flip as primary entry is DEAD.** Entries are fundamentally late -- indicator confirms trend AFTER optimal pullback window. comp=60.5, -14.1 below record.
  2. **Supertrend as trailing stop is DEAD.** Creates premature exits (302 vs 241 trades). Higher WR (73.8%) doesn't compensate for truncated winners. ATR time-decay trail remains superior.
  3. **Supertrend RISK TIER is the valuable innovation.** 0.75x risk when ST bearish preserves all 241 trades while reducing DD. Best DD ever: -6.91% (at 1.9% risk, S=1.63). Best Sharpe ever at baseline risk.
  4. **Amplified ST risk tier reaches comp=74.4** (2.3% risk + 0.75x tier). Just 0.2 below record. More capital-efficient for prop firm (better DD buffer).
  5. **Binary ST filter converges to record via risk amplification.** Blocking bearish trades entirely then raising risk = same effect as 0.75x tier + slightly higher risk. Both approaches land at ~74.4 comp.
  6. **28 batches, 85 strategies, ~580 iterations. Record comp=74.6 still stands.** Architecture appears fully optimized.

### Bull Batch 29 (2026-03-10) -- CCI BULL ENTRIES
- S1: CCIRecoveryBull - FAILED (SOL S=0.75, +54.9%, comp=34.7 -- CCI -100 recovery too late)
- S2: CCIZeroCross - QUALIFIED (SOL S=1.46, +201.8%, DD=-9.37%, comp=72.1 -- STRONG! 2.5 below record)
- S3: CCITrendAccel - QUALIFIED (SOL S=1.38, +161.7%, DD=-9.53%, comp=65.6)
- Qualifiers: 2/3
- Key findings:
  1. **CCI zero-line cross is the STRONGEST new entry signal since ElasticReclaim.** comp=72.1 is only 2.5 below record (74.6). 206 trades on SOL, all years positive including 2022 (+11.4%). Different info channel than EMA pullback.
  2. **CCI(20) is optimal for bull 4h.** CCI(14) is too noisy (comp 60.3 vs 72.1). CCI(20) = 5-day cycle, matches 4h crypto momentum.
  3. **Multi-signal HURTS CCI zero-cross.** Unlike ElasticReclaim (which benefited from Stoch+Keltner), CCI already fires 206 times -- secondaries add noise not diversification. comp 72.1->69.5 with multi-signal.
  4. **SMA50>SMA200 gate is critical for CCI entries.** +7.1 comp improvement (58.2 vs 51.1). Filters chop trades in early trend.
  5. **CCI -100 recovery is DEAD for bull.** Deep oversold in bull = genuine reversal, not pullback. DD=-22.6%.
  6. **CCI +100 breakout works but is late.** comp=65.6 is decent, WR=66.7% is highest of all CCI variants, but entry timing is suboptimal.
  7. **CCI zero-cross could serve as portfolio diversification signal.** 206 trades on different bars than ElasticReclaim's 241. Would need WF validation.

### Bull Batch 30 (2026-03-10) -- CCI ZERO-CROSS OPTIMIZATION
- S1: CCIZeroCrossExitTune - QUALIFIED (SOL S=1.48, +249.4%, comp=72.2 -- tighter exits marginal)
- S2: CCIZeroCrossQualRisk - QUALIFIED (SOL S=1.47, +261.0%, comp=72.1 -- quality-scaled risk converges to flat)
- S3: CCIZeroCrossHighThresh - QUALIFIED (SOL S=1.77, +339.4%, DD=-8.13%, comp=77.3 -- **NEW ALL-TIME BULL RECORD**)
- Qualifiers: 3/3
- Key findings:
  1. **CCI cross threshold +12 is the HIDDEN EDGE.** Raising from >0 to >+12 filters 22 weak trades (206->184), WR 64.1%->69.0%, Sharpe 1.46->1.77. comp jumps 72.1->76.6 (+4.5) from this single change. Peak at +12; +10=76.3, +15=75.2, +8=75.7.
  2. **Tighter stop 2.2x + faster BE 0.8R synergize with high threshold.** Combined with +12 threshold pushes comp 76.6->77.3 (+0.7). Stop gives bigger positions, BE protects them.
  3. **Time-decay trail KILLS CCI bull entries.** comp drops 72.2->62.1 with 2% decay/bar. Bull momentum trades need consistent wide trail.
  4. **Quality-scaled risk by CCI depth is a NO-OP.** Converges to flat 2% risk (comp 72.1 both ways). CCI depth before crossing 0 doesn't predict trade quality.
  5. **CCI(60) slow filter DEAD for bull CCI zero-cross.** Removes too many good trades (206->159). Different from sideways where CCI(60) helped.
  6. **Stage1_R at 2.0-2.5R HURTS CCI.** First partial at 1.5R is optimal -- CCI entries have shorter median hold than EMA pullback.
  7. **Return above 200% cap in composite formula.** Risk amplification gives +402% at 2.2% risk but composite drops due to formula cap. Stay at 2.0% for comp optimization.

### Bull Batch 31 (2026-03-10) -- GENUINELY NOVEL ENTRIES + EXITS
- S1: VolatilitySqueeze - QUALIFIED (SOL S=1.13, +82.0%, comp=51.2 -- high WR 70.6% but too few trades)
- S2: EhlersInstantTrend - QUALIFIED (SOL S=1.62, +250.9%, DD=-7.83%, comp=75.2 -- **NEW ALL-TIME BULL RECORD**)
- S3: FixedTargetExit - FAILED (SOL S=1.30, +224.7%, DD=-11.0%, comp=68.3 -- DD exceeds -8% gate)
- Qualifiers: 2/3
- Key findings:
  1. **Ehlers Instantaneous Trendline is a NEW entry family.** DSP-based (Hilbert Transform), fundamentally different from oscillators (CCI, RSI) and moving averages. Alpha=0.035 is a sharp optimum (0.04=71.7, 0.035=75.2, 0.03=68.4). comp=75.2 is new all-time bull record.
  2. **Ehlers IT alpha sweep shows a LEADING indicator.** Unlike EMA/SMA which lag, the IT leads price. Lower alpha = smoother = more lagging paradoxically. 0.035 balances responsiveness and smoothness.
  3. **Exit improvements from BB30 HURT Ehlers entries.** Tighter stop 2.2x + faster BE/loser cuts degraded comp 75.2->73.1. IT entries are smoother/later than CCI -- they need wider stops, not tighter.
  4. **TTM Squeeze (BB-KC) is a viable concept but too few trades.** High WR (70.6%) but only 102 trades. BB_MULT and KC_MULT changes degrade quality without adding trades.
  5. **Fixed ATR profit targets are WORSE than trailing stops.** Pure fixed targets: comp=58.1. Hybrid (fixed first target + trail rest): comp=68.3. You need trailing stops for the remaining position.
  6. **Walk-forward: SOL WF=66% MARGINAL** (Test S=1.16, best OOS Sharpe in bull pipeline). BTC WF=145% ROBUST. Ehlers is NOT overfit like CCI threshold optimization (BB30 WF=52%).
  7. **Ehlers on BTC shows promise.** BTC test S=0.71 (higher than train S=0.49). Different entry timing than CCI. Potential portfolio diversification.

### Bull Batch 32 (2026-03-10) -- NOVEL INDICATOR FAMILIES (ALL WF WEAK)
- S1: FisherTransformCross - QUALIFIED but WF WEAK (SOL S=1.39, +159.1%, comp=64.8, WF=41-48%)
- S2: CoppockCurveBull - QUALIFIED but WF WEAK (SOL S=1.56, +216.9%, comp=73.9, WF=56%)
- S3: AroonOscBreakout - QUALIFIED but WF WEAK (SOL S=1.23, +137.4%, comp=59.8->68.0 optimized, WF=57%)
- Qualifiers: 3/3 IS, 0/3 WF
- Key findings:
  1. **Coppock ROC(12,8)+WMA(6) = comp 73.9 IS but WF=56% WEAK.** Sharp period optimum (ROC 13/9 drops 13.2 comp) is a red flag for overfit. Test S=0.98 is positive but insufficient ratio.
  2. **All 3 novel indicators fail WF (<70%).** Fisher WF=41-48% (worst), Aroon WF=57%, Coppock WF=56%. None deployable.
  3. **DD optimization was thorough:** Coppock swept risk/stop/trail/partials/BE/losercuts (60+ configs). Best strict-DD: r1.7% comp=70.3 DD=-7.82%. Aroon improved +8.2 comp via wider trail 2.5/3/3.5 + DLB7.
  4. **Fisher Transform (Ehlers family) is weakest OOS.** Same 3.2x stop as Ehlers IT but signal quality degrades more in test period. Period 20 optimal.
  5. **Aroon wider trail 2.5/3/3.5 was a significant DD-sweep discovery** (+8.2 comp), but doesn't survive WF.
  6. **All 3 are SOL-only.** BTC/ETH S<0.6. BTC shows ROBUST WF on all 3 (test >= train) but from too low a base to be useful.
  7. **Lesson: High in-sample comp with sharp parameter sensitivity (Coppock ROC 12/8) is a warning sign for WF failure.** Ehlers IT alpha=0.035 was also a sharp optimum but passed WF because the underlying DSP signal is more robust than double-smoothed ROC.

### Bull Batch 33 (2026-03-10) -- ACADEMIC CONCEPTS (VW-TSMOM, HURST, PERMUTATION ENTROPY)
- S1: VolumeWeightedTSMOM - QUALIFIED, **WF=93% ROBUST** (SOL S=1.84, +232.0%, DD=-8.00%, comp=78.5)
- S2: HurstRegimeEhlers - FAILED (Hurst gate hurts Ehlers at every threshold, best comp=77.2 vs baseline 79.3)
- S3: PermutationEntropyCCI - FAILED (PE is NO-OP on 4h crypto; values always <0.90 at entry)
- Qualifiers: 1/3 IS, 1/3 WF
- Key findings:
  1. **VW-TSMOM is a genuinely novel alpha source.** Volume-weighted momentum (academic concept) works on SOL 4h. comp=78.5 is 0.8 below record but WF=93% is BEST EVER (vs Ehlers 71%). Test S=1.76 is best OOS Sharpe in bull pipeline.
  2. **th=-0.01 is the critical discovery.** Crosses from VW_TSMOM < -0.01 to >= -0.01 (momentum recovering from slightly negative) is NOT overfit -- improves WF from 69% MARGINAL to 93% ROBUST. Captures genuine turning points better than exact zero.
  3. **lb=18 (3.75 days on 4h) is optimal lookback.** Gentle sensitivity (lb 14-20 all comp>71). Different from CCI(20)/Ehlers alpha=0.035 sharp optima.
  4. **Academic regime gates DEAD on 4h crypto:** Rolling Hurst too noisy at 100-bar window. Permutation Entropy discriminates nothing (crypto 4h is always low-entropy). Both are NO-OPs or harmful as additional entry gates.
  5. **Compound config (r1.8% s2.5 partials+BE1.5, comp=78.3) passes WF on ALL 3 assets** -- first strategy with universal WF robustness at this comp level.

### Bull Batch 34 (2026-03-11) -- NEW ASSETS + ML VETO GATE
- S1: NewAssetExpansion - FAILED (AVAX/LINK/DOT/DOGE all S<0.91, SOL dominates 2-3x)
- S2: MLVetoGate - FAILED (XGBoost OOS accuracy ~51% = random, BTC HURT at every threshold)
- Qualifiers: 0/2
- Key findings:
  1. **SOL is definitively the only viable bull asset on 4h.** DOGE is best new asset (DonchianModern S=0.91) but DD=-10.1% fails gate. AVAX S=0.54 at best. LINK/DOT dead everywhere. 4 new assets tested across 3 strategies = 12 tests, all fail.
  2. **ML veto gate is DEAD for bull 4h strategies.** XGBoost OOS accuracy 51.2% SOL / 51.4% BTC = essentially random. 27 OHLCV features have zero predictive power for trade-level filtering at this timeframe.
  3. **ML predictions cluster near 0.50** (random) creating CLIFF at th=0.52 where 48+ trades get mass-filtered. Same pattern as sideways B40. Not threshold-dependent -- the model has no discriminative power.
  4. **SOL th=0.40 gives +2.4 comp** from filtering only 14 trades -- almost certainly in-sample luck, not systematic edge. Would not survive walk-forward.
  5. **BTC ML is anti-correlated with Donchian quality.** ML hurts at EVERY threshold (-3.8 to -16.0 comp). The features that predict "up" are different from the structural breakout patterns that Donchian exploits.
  6. **34 batches, 87 strategies, ~590 iterations.** Record comp=79.3 (Ehlers IT) still stands. Bull pipeline architecture appears fully optimized across entries, exits, assets, and ML augmentation.

### Bull Batch ALT1 (2026-03-13) -- ALTERNATIVE DATA: BYBIT FUNDING RATE + OI
- S1: FundingSqueezeLong - FAILED (signal starvation, 5-33 trades — extreme funding < -0.03% too rare)
- S2: OIBreakoutConfirmation - FAILED (signal starvation, 4-14 trades — triple filter too restrictive)
- S3: FundingMomentumLong - **QUALIFIED on ETH** (S=1.32, +42.4%, DD=-3.01%, 71 trades, WR=63.4%, WF=86% ROBUST)
- Qualifiers: 1/3
- Key findings:
  1. **Funding rate crossover (neg→pos) is a genuine alt-data edge on ETH.** S=1.32, DD=-3.01% (best DD in bull pipeline), WF=86% ROBUST. Shorts capitulating = structural sentiment shift.
  2. **ETH-specific signal.** SOL S=0.34, BTC S=0.14. The funding-to-price link is unique to ETH — possibly because ETH has the most active derivatives market relative to spot.
  3. **EMA(100) is the key parameter discovery.** Sweep from EMA(50) to EMA(100) = S jumps 1.11→1.35 (+22%). Catches established uptrends where funding crossovers have predictive power.
  4. **S1/S2 alt-data strategies DEAD from signal starvation.** Extreme funding thresholds and OI filters create too few trades on 4h. The edge is in the SIMPLE funding sign change, not extreme levels.
  5. **First strategy using non-OHLCV data.** Bybit funding rate (8h) forward-filled to 4h grid. Data collection via V5 API. 5+ years of history available.
  6. **Fills the empty ETH bull portfolio slot.** ETHKeltnerModern (S=0.95) was dropped in portfolio construction. FundingMomentumLong (S=1.32) on ETH is a stronger replacement with orthogonal data source.

### Bull Batch ALT2 (2026-03-13) -- FUNDING MOMENTUM OPTIMIZATION
- 21+ configs tested: partials, loser cuts, risk amplification, SMA50 gate, OI confluence, funding depth, trail variants, BE sweep
- **Simple baseline confirmed as optimal** — all innovations are NO-OPs or harmful
- Qualifiers: N/A (optimization sweep, not new strategies)
- Key findings:
  1. **SMA50>SMA200 gate KILLS this strategy.** WF drops 86%→51% (WEAK), trades 71→47. OPPOSITE of OHLCV bull strategies where SMA50 gate helps. Funding crossovers are independent of MA relationships.
  2. **Funding<0 exit IS the loser cut.** Traditional loser cuts and partials don't improve. The alt-data exit is the natural risk management mechanism.
  3. **ALL 21 configs pass WF at 78-111% ROBUST** (without SMA50 gate). The funding crossover signal is genuinely robust across parameter choices.
  4. **OI confluence = signal starvation.** Requiring OI rising at funding crossover drops trades to 1-18. DEAD.
  5. **Stop 2.0x has highest WF (111%)** but DD worse (-4.67% vs -3.01%). Stop 2.5x is the balanced choice.
  6. **Simple > Complex is the clear lesson.** Unlike OHLCV strategies where exit architecture drives 80% of improvement, alt-data strategies have built-in risk management (the data source itself signals when to exit).

### Bull Batch ALT3 (2026-03-13) -- VOLATILITY-REGIME ADAPTIVE TRAIL (ACADEMIC)
- S1: ElasticMultiSignal + vol-regime trail - FAILED (baseline wins, comp=74.6 vs best 73.8)
- S2: DonchianModern + vol-regime trail - MARGINAL (+1.9 comp, noise-level)
- S3: Ehlers IT + vol-regime trail - FAILED (baseline wins, comp=79.3 vs best 74.5)
- Qualifiers: 0/3
- Key findings:
  1. ATR-based stop already implicitly adapts to volatility — explicit regime scaling is redundant.
  2. 8 configs tested (mild/moderate/aggressive/wide/narrow/asymmetric). None beat baseline on SOL.
  3. BTC narrow-bands (80/20, 1.25/0.80) = marginal +1.9 comp, both WF ROBUST. Not worth deploying.
  4. Confirms B21 finding: ATR percentile regime adaptation is dead for trail width on 4h crypto.

### Bull Batch ALT4 (2026-03-13) -- CROSS-SECTIONAL MOMENTUM GATE (ACADEMIC)
- S1: ElasticMultiSignal + momentum gate - FAILED (comp 74.6→67.5, -7.1)
- S2: DonchianModern + momentum gate - FAILED (comp 51.2→49.5, -1.7)
- Qualifiers: 0/2
- Key findings:
  1. Ranking BTC/ETH/SOL by 7-28d momentum doesn't predict per-asset trade quality.
  2. Gate kills 30-60% of trades indiscriminately — removed trades aren't systematically losers.
  3. 14d lookback is best but still doesn't beat baseline. 7d too noisy, 21-28d too slow.
  4. Cross-sectional momentum may work for pure rotation strategies but FAILS as entry quality gate on per-asset strategies.

### Bull Batch ALT6 (2026-03-13) -- ENSEMBLE MULTI-LOOKBACK DONCHIAN (ACADEMIC)
- S1: 3/4 majority Donchian BTC - FAILED (comp identical to baseline at constant risk)
- S2: 2/4 any-2 Donchian BTC - FAILED (worse than baseline)
- S3: 3/4 majority Donchian SOL - FAILED (comp from risk amplification, not quality)
- Qualifiers: 0/3
- Key findings:
  1. Multi-lookback Donchian(10/15/20/30) signals are 95%+ correlated — breaking 20-bar high almost always means 10/15-bar high already broken.
  2. 3/4 majority at 1.1% risk = IDENTICAL comp to single Donchian(20). Quality filter is a no-op.
  3. Comp gains (51→56 on BTC) come entirely from risk amplification (2% vs 1.1%), not ensemble quality.
  4. Unanimous (4/4) overfits — crashes OOS on BTC (Train S=1.335, Test S=0.887).
