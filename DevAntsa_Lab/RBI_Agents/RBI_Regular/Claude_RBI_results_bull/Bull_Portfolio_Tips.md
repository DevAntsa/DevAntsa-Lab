# Bull Portfolio Deployment Guide

## The Portfolio (3 strategies, 2 assets)

### 1. BB21_S3_ElasticMultiSignalPortfolio -- SOL 4h (BULL flagship)
- **Entry:** 3 independent long signals on SOL 4h candles:
  - ElasticReclaim (1.9% risk): EMA(25) pullback + close reclaim + ATR dip quality
  - Stochastic dip-reclaim (1.3% risk): Stoch K dips below 20, reclaims above 25
  - Keltner breakout (1.2% risk): Close above upper Keltner band
- **Gate:** ALL signals require Close > SMA(200) -- will NOT trade bear markets
- **Exits:** ATR trailing stop (adaptive 2.0-3.0x ATR based on R-multiple), break-even at 1.0R, three-stage partial profit (20%@1.5R, 25%@2.5R, 35%@3.5R), deep loser cut (bar 6, R<-0.8), moderate loser cut (bar 15, R<=0)
- **Stats:** S=1.61, +201.0%, DD=-8.53%, 241 trades, WR=65.1%
- **Sweep result:** Baseline IS the optimal config. DD can be reduced to -5.75% but costs half the return.

### 2. BB08_S3_DonchianCFT -- BTC 4h (BULL diversifier)
- **Entry:** Donchian 20-bar breakout (price makes new 20-bar high) + ATR expansion (fast ATR > slow ATR = volatility increasing)
- **Gate:** Close > SMA(200)
- **Exits:** Same adaptive trailing framework, break-even at 1.0R, deep loser cut bar 4 R<-0.8, moderate loser cut bar 15 R<=0, max hold 150 bars
- **Stats (sweep optimized):** S=1.35, +74.3%, DD=-5.49%, 87 trades, WR=39.1%
- **Sweep change:** Risk 1.1%->1.0%, deep loser bar 6->4 (faster bad trade removal)

### 3. CB24_S2_MultiSignalTieredCCI -- SOL 4h (SIDEWAYS complement)
- **Entry:** CCI recovery (2% risk) + Williams %R oversold bounce (1% risk) + ROC percentile (0.5% risk)
- **Gate:** Close > SMA(200) + ADX < 28 + CCI(60) > -20
- **Stats:** S=1.92, +135.3%, DD=-3.88%, 147 trades, WR=81.6%
- **Role:** Catches mean-reversion moves during consolidation/chop that the bull strategies skip

### Optional 4th: CB28_DailyCCI -- SOL Daily
- **Entry:** CCI(8) recovery on daily timeframe
- **Stats:** S=1.38, +41.3%, DD=-3.7%, 37 trades, WR=89.2%
- **Role:** Different timeframe = different trade days than 4h strategies

---

## How to Run

### Prerequisites
- Python environment: `tflow` conda env
- Data: 4h CSVs in `C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data\`
- Required: BTC-USD-4h.csv, ETH-USD-4h.csv, SOL-USD-4h.csv

### Backtest Execution
```bash
# Run individual strategy backtest
C:/Users/user/miniconda3/Scripts/conda.exe run -n tflow python "<strategy_file>.py"

# Strategy files location
C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies\
```

### Key Parameters (DO NOT CHANGE)
- Commission: 0.0005 (0.05% Bybit taker)
- Cash: $1,000,000
- exclusive_orders=False (required for partial closes)
- SMA(200) gate: NEVER remove this -- it keeps you out of bear markets

---

## When Each Strategy Fires

| Market Condition | BB21 (SOL Bull) | BB08 (BTC Bull) | CB24 (SOL Sideways) |
|-----------------|-----------------|-----------------|---------------------|
| Strong uptrend (above SMA200, expanding vol) | ACTIVE - all 3 signals | ACTIVE - breakouts | Partially active (ADX<28 filter removes strongest trends) |
| Mild uptrend / consolidation above SMA200 | ElasticReclaim + Stoch active | Quiet (needs breakout) | MOST ACTIVE - CCI/WR/ROC recovery trades |
| Below SMA200 (bear) | OFF (SMA200 gate) | OFF (SMA200 gate) | OFF (SMA200 gate) |
| Chop around SMA200 | Occasional false entries (~2/year, -0.7% cost) | Occasional false entries | CCI(60) filter reduces false entries |

### The 2026 Reality
SOL has been below SMA200 since Oct 2025. The bull strategies correctly produce near-zero trades. The -0.7% in 2026 is from 2 false rally entries in January -- this is the minimum cost of staying responsive when the market turns.

---

## Portfolio Risk Budget

| Strategy | Asset | Risk/Trade | Typical Position | Max DD (backtest) |
|----------|-------|-----------|-----------------|-------------------|
| BB21 ElasticReclaim | SOL | 1.9% | 5-8% equity | -8.53% |
| BB21 Stoch | SOL | 1.3% | 3-5% equity | (included above) |
| BB21 Keltner | SOL | 1.2% | 3-5% equity | (included above) |
| BB08 Donchian | BTC | 1.0% | 2-4% equity | -5.49% |
| CB24 CCI/WR/ROC | SOL | 2%/1%/0.5% | 5-8% / 2-4% / 1-2% | -3.88% |

**Worst-case overlap:** BB21 and CB24 can both be in SOL simultaneously. Combined SOL exposure could reach 15-20% of equity in extreme scenarios. BB08 on BTC is fully independent.

**Portfolio max DD estimate:** Individual DDs are unlikely to perfectly correlate. Realistic combined DD: -10% to -12% in worst case.

---

## Optimization History & Lessons

### What Works (proven across 28 batches, 984 sweep combos)
1. **CCI recovery** is the dominant entry signal for SOL 4h (S=1.83 standalone)
2. **Multi-signal tiered portfolio** adds trades at proportional risk without diluting quality
3. **Three-stage partial profit** (20%/25%/35% at 1.5R/2.5R/3.5R) lets winners run
4. **Adaptive trailing** (tighter trail at higher R) locks in profits
5. **Deep loser cut** (bar 4-6, R<-0.8) removes dead weight early
6. **SMA(200) gate** is non-negotiable -- keeps you out of -94% SOL drawdowns
7. **CCI(60) trend filter** (floor -20) removes 3 bad trades per cycle on sideways strategies
8. **Donchian breakout + ATR expansion** works well for BTC (different character than SOL)

### What's Dead (don't waste time retesting)
- Volume-based entries, Keltner entries (standalone), divergence, TSI, Stochastic (standalone)
- ADX ceiling for bull strategies, mean-reversion in bull mode
- SMA200 slope filtering (costs 6+ comp points to fix 0.7% DD)
- Structural HH/BOS gates (halves trades)
- Aggressive DD throttle, momentum fade exits
- Short strategies above SMA200 (all assets dead)
- Short strategies for SOL/ETH (dead everywhere)

### Asset Personality
- **SOL:** Best for oscillator-based entries (CCI, WR). Volatile, mean-reverts within trends. 65% WR achievable.
- **BTC:** Best for breakout/trend-following. Lower WR (39%) but bigger moves. Needs different parameter set.
- **ETH:** Consistently underperforms both. Not worth deploying unless a specific ETH edge is found.

---

## File Locations

| Item | Path |
|------|------|
| BB21_S3 (SOL Bull) | `Claude_RBI_results_bull/strategies/BB21_S3_ElasticMultiSignalPortfolio_RECORD_201.0pct.py` |
| BB08_S3 (BTC Bull) | `Claude_RBI_results_bull/strategies/BB08_S3_DonchianCFT_QUAL_81.1pct.py` |
| CB24_S2 (SOL Sideways) | `Claude_RBI_results/strategies/CB24_S2_MultiSignalTieredCCI_RECORD_135.3pct.py` |
| CB28 Daily CCI | `Claude_RBI_results/strategies/CB28_SWEEP_4_DailyCCI.py` |
| Bull context | `Claude_RBI_results_bull/bull_context.md` |
| Sideways context | `Claude_RBI_results/sideways_context.md` |
| All-time bests (bull) | `G:\Algo Trading RBI\all_time_bests_bull\` |
| All-time bests (sideways) | `G:\Algo Trading RBI\all_time_bests\` |
| Data | `moon-dev-ai-agents/DevAntsa_Lab/RBI_Agents/RBI_FullData/rbi_full_data/` |
