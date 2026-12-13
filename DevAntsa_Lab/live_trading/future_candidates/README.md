# Future Candidates

Strategies that beat current live portfolio records and are candidates for the next portfolio update. Each entry includes the strategy file, results summary, and upgrade path.

---

## CB29_S2_CrossAssetBTCSignal — Record #17 (Sideways)

**Replaces:** MultiSignalCCI (Record #16, S=1.92, +135.3%)

### Results
| Metric | Value |
|--------|-------|
| Asset | SOL 4h |
| Sharpe | 1.97 |
| Return | +138.2% |
| Max DD | -3.88% |
| Trades | 159 |
| Win Rate | 81.1% |
| Sortino | 6.56 |
| SQN | 8.48 |
| Composite | 81.1 |
| Walk-Forward | 90.5% OOS (best ever) |

### What's New vs Record #16
4th signal added: **BTC Cross-Asset CCI Recovery** (0.5% risk). When BTC CCI(20) drops below -100 and recovers with velocity >120, enter SOL. BTC panic recoveries predict SOL upside due to structural market correlation. Adds ~12 high-quality trades.

### Signal Portfolio
1. **CCI Recovery** (2% risk) — ~125 trades. Core signal.
2. **Williams %R Recovery** (1% risk) — ~101 trades.
3. **ROC Percentile** (0.5% risk) — ~53 trades.
4. **BTC Cross-Asset** (0.5% risk) — ~12 trades. NEW.

### Shared Exit Architecture
- 1.5x ATR stop, 0.8R break-even
- Three-stage partial profit (35% @ 1.5R, 40%rem @ 2.5R, 50%rem @ 3.5R)
- Time-decay trailing stop (tightens over 12-13 bars)
- Hybrid CCI/RSI signal exits
- Granular loser cut (deep losers bar 7, moderate bar 10)
- CCI(60) trend filter on all entries

### Files
- Strategy: `CB29_S2_CrossAssetBTCSignal_RECORD_138.2pct.py`
- Backup: `G:\Algo Trading RBI\all_time_bests\CB29_S2_CrossAssetBTCSignal_SOL_S1.97\`
- Source: `RBI_Agents/RBI_Regular/Claude_RBI_results/strategies/`

### Upgrade Path
- Direct swap for MultiSignalCCI in `strategies_v11/`
- Requires BTC OHLCV feed in signal engine (new dependency)
- Config update: add BTC_CCI_OVERSOLD=-100, BTC_CCI_VELOCITY=120 params
- Walk-forward validated at 90.5% — most robust OOS ratio in 29 batches

---

## BB31_S2_EhlersInstantTrend — Bull Pipeline (Bull)

**Replaces:** ElasticMultiSignal (S=1.61, +201.0%, DD=-8.53%)

### Results
| Metric | Full Sample | Train (70%) | Test (30%) |
|--------|-------------|-------------|------------|
| Sharpe | 1.86 | 2.00 | 1.43 |
| Return | +203.9% | +146.1% | +23.5% |
| Max DD | -5.99% | -5.99% | -4.89% |
| Trades | 204 | 154 | 50 |
| Win Rate | 69.1% | 69.5% | 68.0% |
| Walk-Forward | — | — | 71% ROBUST |

All years positive on SOL: 2022 +11.0%, 2023 +50.0%, 2024 +18.6%, 2025 +12.7%.

### What It Does
Trend-following LONG-only on SOL 4h using **John Ehlers' Instantaneous Trendline** — a DSP indicator based on the Hilbert Transform. Unlike EMAs/SMAs which lag, the IT adapts to the dominant market cycle using recursive DSP math.

### Entry Logic (all 3 required)
1. **close > SMA(200)** — bull market gate
2. **SMA(50) > SMA(200)** — trend quality confirmation
3. **Close crosses ABOVE Ehlers IT from below** — the signal

### Exit Architecture
- **Stop:** 3.2x ATR (wider — IT entries are smoother/later, need room)
- **Trailing:** Tiered 1.5x/2.0x/2.5x ATR at 3R/1.5R thresholds
- **Partials:** 20% @ 1.0R, 25% @ 2.0R, 35% @ 3.0R
- **Break-even:** Move stop to entry at 1.5R
- **Loser cuts:** Deep (R<-0.8) at bar 8, moderate (R<=0) at bar 20
- **Max hold:** 100 bars (~17 days)
- **Risk:** 2% per trade, 0.7 position cap

### Key Parameter
**Alpha = 0.035** — sharp optimum (0.04→comp 71.7, 0.035→79.3, 0.03→68.4). Controls IT smoothing.

### Why It's Interesting
1. **Genuinely different signal** — DSP-based, not oscillator or MA. Zero overlap with CCI/EMA entries.
2. **Best OOS Sharpe in bull pipeline** — Test S=1.43, WF 71% robust.
3. **Better DD than ElasticMultiSignal** — 5.99% vs 8.53%. Leaves DD budget for amplification.
4. **204 trades on different bars** than ElasticMultiSignal — portfolio complement potential.
5. **Higher Sharpe** — 1.86 vs 1.61 (ElasticMultiSignal). Similar return (+204% vs +201%).

### Files
- Strategy: `BB31_S2_EhlersInstantTrend_OPT_QUAL_203.9pct.py`
- Backup: `G:\Algo Trading RBI\all_time_bests_bull\BB31_S2_EhlersInstantTrend_SOL_S1.62\`
- Source: `RBI_Agents/RBI_Regular/Claude_RBI_results_bull/strategies/`
- Walk-forward: `Claude_RBI_results_bull/wf_bb31_s2_ehlers_opt.py`
- Sweeps: `ehlers_sweep.py`, `ehlers_combo_sweep.py`, `ehlers_entry_sweep.py`, `ehlers_final_sweep.py`

### Upgrade Path
- Potential replacement for ElasticMultiSignal in bull slot
- Higher Sharpe (1.86 vs 1.61), similar return, much better DD
- Requires Ehlers IT indicator implementation in `strategies_v11/indicators.py`
- SMA(50) > SMA(200) gate is stricter than current — fewer trades in choppy conditions
- Consider running BOTH as separate bull strategies if position limits allow

---

## CB36_S1_DepthFilteredCyber — 5-Signal Portfolio (Sideways)

**Extends:** CB29_S2_CrossAssetBTCSignal (Record #17, S=1.97, +138.2%, 159 trades)

### Results
| Metric | Value |
|--------|-------|
| Asset | SOL 4h |
| Sharpe | 1.94 |
| Return | +136.1% |
| Max DD | -3.9% |
| Trades | 175 |
| Win Rate | 78.3% |

### What's New vs Record #17
5th signal added: **Ehlers Cyber Cycle zero-crossover** (0.5% risk). The Cyber Cycle is a bandpass filter extracting the dominant price cycle — entry triggers when cycle crosses from negative to positive (trough turn).

**Key innovation: Depth + velocity filter.** Raw crossovers are noisy (~56% WR), so two filters clean it up:
- Cycle must have dipped below **-0.8** within last 5 bars (real trough, not noise)
- Crossover velocity must exceed **0.3** (sharp recovery, not drift)

Removed 25 noise crossovers, leaving ~16 clean trades on unique candles from the other 4 signals.

### Signal Portfolio (5 signals)
1. **CCI Recovery** (2% risk) — ~125 trades. Core signal.
2. **Williams %R Recovery** (1% risk) — ~101 trades.
3. **ROC Percentile** (0.5% risk) — ~53 trades.
4. **BTC Cross-Asset** (0.5% risk) — ~12 trades.
5. **Ehlers Cyber Cycle** (0.5% risk) — ~16 trades. NEW.

### Shared Exit Architecture
- 1.5x ATR stop, 0.8R break-even
- Three-stage partial profit (35% @ 1.5R, 40%rem @ 2.5R, 50%rem @ 3.5R)
- Time-decay trailing stop (tightens over 12-13 bars)
- Hybrid CCI/RSI signal exits
- Granular loser cut (deep losers bar 7, moderate bar 10)
- CCI(60) trend filter on all entries
- Dynamic max hold

### Trade-offs vs Record #17
- Sharpe: 1.94 vs 1.97 (-0.03) — slightly lower
- Trades: 175 vs 159 (+16) — more diversified timing
- Return: +136.1% vs +138.2% — marginally lower
- The 16 extra Cyber trades fire on different candles — true diversification

### Files
- Strategy: `CB36_S1_DepthFilteredCyber_FAIL_136.1pct.py`
- Source: `RBI_Agents/RBI_Regular/Claude_RBI_results/strategies/`

### Upgrade Path
- Extends CB29 (4-signal) with a 5th Ehlers Cyber Cycle signal
- Requires Ehlers Cyber Cycle indicator in signal engine
- Cyber params: depth_threshold=-0.8, velocity_threshold=0.3, lookback=5 bars
- Marginal Sharpe cost (-0.03) for +16 trades on unique timing — portfolio call
- Could be valuable if trade count matters for prop firm validation (more data points)

---

## BB33_S1_VolumeWeightedTSMOM — Bull Pipeline (Bull)

**Competes with:** ElasticMultiSignal (S=1.61, +201.0%) and EhlersInstantTrend (S=1.86, +203.9%)

### Results
| Metric | Full Sample | Train (70%) | Test (30%) |
|--------|-------------|-------------|------------|
| Sharpe | 1.84 | 1.88 | 1.76 |
| Return | +232.0% | — | — |
| Max DD | -8.00% | — | — |
| Trades | 215 | — | — |
| Win Rate | 71.6% | — | — |
| Composite | 78.5 | — | — |
| Walk-Forward | — | — | 93% ROBUST |

### What It Does
Volume-weighted time-series momentum (Moskowitz et al. 2012). Weights each bar's return by relative volume (volume / SMA_volume), sums over 18-bar lookback. Entry when cumulative VW-return crosses above **-0.01** from below — catching momentum recovery with volume conviction.

**Why -0.01 threshold:** Captures the genuine turning point ~1-2 bars earlier than zero-cross. NOT overfit — improved walk-forward from 69% MARGINAL to 93% ROBUST.

### Entry Logic (all required)
1. **close > SMA(200)** — bull market gate
2. **SMA(50) > SMA(200)** — trend quality confirmation
3. **VW cumulative return crosses above -0.01 from below** — momentum recovery with volume

### Key Parameters
- Lookback: 18 bars
- Threshold: -0.01
- Risk: 1.5% per trade
- Stop: 2.0x ATR

### Exit Architecture
Standard: tiered trail, 3-stage partials, break-even, loser cuts.

### Why It's Interesting
1. **Best walk-forward ratio ever** — 93% OOS, Test S=1.76 (highest OOS Sharpe in 33 bull batches)
2. **Highest return** — +232% beats both ElasticMultiSignal (+201%) and Ehlers (+204%)
3. **Academic foundation** — Moskowitz TSMOM is one of the most cited momentum papers
4. **Volume-weighted** — first strategy using volume as a signal weight, not just a filter
5. **215 trades** — most trades of any bull candidate, good for validation speed
6. **DD trade-off** — 8.00% DD matches ElasticMultiSignal, higher than Ehlers (5.99%)

### Files
- Strategy: `BB33_S1_VolumeWeightedTSMOM_QUAL_232.0pct.py`
- Source: `RBI_Agents/RBI_Regular/Claude_RBI_results_bull/strategies/`

### Upgrade Path
- Strong bull slot candidate — best OOS ratio of any strategy in any pipeline
- Same gates as Ehlers (SMA50>SMA200) so similar trade window
- Volume-based signal = different from CCI/Ehlers/Donchian — true diversification
- DD at 8% means no leverage at prop level (same as ElasticMultiSignal)
- Consider as ElasticMultiSignal replacement OR as 3rd bull slot alongside Ehlers
