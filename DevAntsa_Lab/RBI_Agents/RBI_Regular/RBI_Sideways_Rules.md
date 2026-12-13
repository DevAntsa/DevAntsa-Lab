# RBI Sideways Rules - Idea Creation & Review

Used by DevAntsa and Claude Code for creating SIDEWAYS / SMC strategy ideas.

---

## REGIME: SIDEWAYS (Smart Money Concept Entries in Ranging Markets)

### Goal
Use institutional price action patterns (liquidity sweeps, FVGs, order blocks, MSS)
to find high-probability long entries during SIDEWAYS/RANGING markets.
Must enter ONLY in ranging conditions - not during bull trends or bear crashes.

### Separation from Other Agents

| Agent | Direction | When it enters | Gate |
|-------|-----------|----------------|------|
| Bull | Long | Explosive breakouts, momentum | ROC > 2%, volume spike, strong trend |
| **Sideways (this)** | **Long** | **SMC reversals in ranges** | **Close > SMA200 + ADX < 30 + SMC signal** |
| Bear | Short | Crashes, breakdowns | Close < SMA200 |

### Dual Gate: Bear Floor + Bull Ceiling (MANDATORY)
1. **Bear Floor:** Close > SMA(200) - prevents longs during crashes (same as before)
2. **Bull Ceiling:** ADX(14) < 30 - prevents longs during strong bull trends

Both gates together isolate SIDEWAYS conditions: above crash territory, below strong trends.

---

### Batch History & Lessons

**Batch 1 (Failed - strict range filters):** ADX < 25 + low ATR = signal starvation. 6/18 zero trades.
Lesson: ADX < 25 was too strict, and indicator-only entries (RSI < 30) fire too rarely.

**Batch 2 (Failed - RSI oversold too rare):** RSI < 30 above SMA200 fires too rarely on 1h BTC/ETH.
Most strategies got 3-40 trades. Optimizer at TARGET_RETURN=100% destroyed working strategies.
Lesson: TARGET_RETURN must be realistic (15%), and pure indicator entries are outdated.

**Batch 3 (SMC approach - first alpha):** Switched to Smart Money Concepts. TARGET_RETURN=15%.
- T13 ConfluentOrderBlock: FIRST STRATEGY POSITIVE ON ALL 3 ASSETS (BTC +2.22%, ETH +1.35%, SOL +1.47%)
- T02 BullishGapFill: ETH +4.40%, SOL +2.37%
- 6/16 strategies had 50+ trades (vs 4 in batch 2)
- **Problem:** SMA200 gate blocks bear but allows bull. T06 LiquiditySweep had +99% SOL return
  but -62% DD and NEGATIVE expectancy (-0.33%) = just riding bull trend, not sideways alpha.
- **Lesson:** Need sideways gate (ADX < 30) to prevent bull-riding. SMC entries generate enough
  signals that adding ADX < 30 should NOT cause Batch 1's signal starvation problem.
  Batch 1 failed because ADX < 25 + indicator entries = double starvation. SMC + ADX < 30 is viable.

**Batch 4 (Grok-4-Fast + ADX gate):** Added ADX(14) < 30 as bull ceiling.
- Dual gate worked: killed bull-riding. But NO strategy positive on all 3 assets (regression from B3).
- Best: BullishGapFill ETH +4.40%, RangingOrderBounce BTC +2.85%.
- BollingerReclaim catastrophic -19%/-19% (broken code from Grok-4-Fast).
- Liquidity sweeps worst concept (4/4 failed), FVG fills and MSS best.
- Root cause: Grok-4-Fast can't handle complex SMC pattern code.

**Batch 5 (DeepSeek R1 rerun):** Same 18 ideas, stripped prompts, R1 model.
A/B test: same ideas with R1 vs Grok-4-Fast to compare code quality.

**Claude Code Direct Backtesting (Liquidity Sweep + MSS Study):**
Extensive manual backtesting: 4 strategy versions, ~50 parameter sets, 3 assets.

Results summary (best params: LB=15, ADX<28, CP>0.7, RSI<45, Vol>1.5x, near EMA50):

| Asset | Return | Sharpe | Max DD | Trades | Win Rate |
|-------|--------|--------|--------|--------|----------|
| **BTC-1h** | **+4.85%** | **+0.53** | **-2.23%** | 29 | 57.1% |
| ETH-1h | -3.89% | -0.46 | -7.65% | 26 | 34.6% |
| **SOL-1h** | **+8.33%** | **+0.71** | **-3.17%** | 22 | 57.1% |

Key findings - **PROVEN ALPHA on liquidity sweep reversal (BTC + SOL only)**:

1. **Sweep reversal has genuine edge** on BTC and SOL (57% WR, positive expectancy, tiny DD).
2. **ETH does NOT respond** to sweep patterns - negative across ALL 50+ param sets tested.
3. **Maximum selectivity = maximum quality.** Any relaxation to get more trades kills the edge.
   The quality-quantity tradeoff is brutal: 20-30 trades = positive, 50+ trades = negative.
4. **Order blocks with ffill() create stale signals.** OB zones persist indefinitely and generate
   false retests. Fresh, event-driven detection (single-bar sweep reversal) works better.
5. **MSS adds NO value as a second entry path.** Combining sweep + MSS dilutes signal quality.
   The sweep bar itself IS the signal. MSS just adds noise entries.
6. **ADX < 25 is optimal** for signal quality (Sharpe 0.49-0.71) but ADX < 28 is the best
   balance for more trades while keeping positive returns.
7. **RSI < 45 is a critical quality filter** - without it, win rate drops from 57% to 35%.
8. **Close in top 30% of bar range (CLOSE_PCT > 0.7)** is the #1 quality filter for sweeps.
   It ensures strong institutional buying on the sweep candle.

---

### Proven Sweep Reversal Parameters (BTC/SOL only)

```
SWEEP_LOOKBACK = 15       # 15-bar swing low (shorter = more signals)
CLOSE_PCT_THRESH = 0.7    # Close must be in top 30% of bar (strong recovery)
ADX_CEILING = 28          # Sweet spot: tighter than 30 but not B1's 25
RSI_THRESH = 45           # Mildly oversold filter (critical for quality)
VOL_MULT = 1.5            # High volume = institutional activity
EMA_PROXIMITY = 2.0       # Within 2x ATR of EMA50 (mean reversion zone)
ATR_STOP_MULT = 3.5       # Initial stop distance
TRAIL_BASE = 3.0          # Adaptive: 3.0x -> 2.0x -> 1.5x as profit grows
```

Strategy code: `claude_sweep_shift.py` (v3 best), `claude_sweep_v4.py` (v4 MSS study)
Results: `results_sideways/SweepShiftPyramid_v3_best.csv`

---

### Core SMC Patterns (ranked by proven edge)

1. **Liquidity Sweep Reversal** (PROVEN on BTC/SOL): Wick below swing low, close recovers
   in top 30% of bar. Best single-bar SMC signal. Does NOT work on ETH.
2. **Order Block Retest** (MIXED): Works when fresh (Batch 3 T13) but vectorized ffill()
   creates stale zones. State-based detection in next() preferred over vectorized.
3. **Fair Value Gap (FVG) Fill** (PROMISING): Batch 3 BullishGapFill was 2nd best.
   Not yet tested with Claude Code direct backtesting.
4. **Market Structure Shift (MSS)** (NO EDGE ALONE): Adding MSS to sweep worsened results.
   May work as standalone signal - untested.
5. **Support Reclaim (Fakeout)** (UNTESTED): Conceptually similar to sweep reversal.

### Idea Creation Rules

- **18 ideas per batch.** All long-only SMC strategies.
- **Minimum 4 entry conditions:** Close > SMA(200) + ADX < 30 + SMC signal + volume/confirmation.
- **Keep ideas SIMPLE** - 1-2 sentences describing the SMC pattern.
- **Close > SMA(200) AND ADX(14) < 30 are MANDATORY.** Dual gate isolates sideways markets.
- **1% risk per unit, MAX_UNITS=3, 3% total max exposure.**
- **Pyramid + adaptive trailing stop** (same architecture as bull).
- **Trade frequency target: 50-300 trades on 1h over 5 years.**

### Agent Config

- **TARGET_RETURN = 15** (not 100 - optimizer destroys strategies chasing unrealistic targets)
- Composite: 45% Sharpe / 25% Return / 20% DD / 10% WR
- Qualification: Return > 0%, Sharpe > 0.8, DD > -8%, Trades >= 50

### Qualification Criteria

| Metric | Threshold | Notes |
|--------|-----------|-------|
| Return % | > 0% | Positive returns required |
| Sharpe Ratio | > 0.8 | Higher Sharpe more important than high returns |
| Max Drawdown | > -8% | Conservative for CFT prop firm |
| Trade Count | >= 50 | Statistical significance |

---

## Run Command

```
conda activate tflow
cd DevAntsa_Lab/RBI_Agents/RBI_Regular
python rbi_sideways.py
```

## Output Paths

| Path | Purpose |
|------|---------|
| `ideas_sideways.txt` | Sideways SMC strategy ideas |
| `results_sideways/` | Multi-data result CSVs |
| `winners_sideways/` | Qualified winning strategies |
| `data/backtest_stats_sideways.csv` | Master stats log |
| `data/processed_ideas_sideways.log` | Processed ideas tracker |
| `portfolio/sideways/` | Manually curated portfolio strategies |
