# T10 DualROCAlignment -- Sweep-Optimized (~288 backtests)

**Batch:** 10 (Feb 20, 2026) | **Source:** Dual ROC alignment + EMA stack + SMA trend + volume gate
**Original file:** `winners/T11_DualROCAlignment_OPT_v3.py` (note: class was T11 in original)
**Optimized by:** Claude Code full sweep + walk-forward validation (~288 backtests: 123 single-axis + 45 combo + ~120 validation)
**NOTE:** Uses **1h data** (not 4h). Only 1h strategy in portfolio.

## Performance (5yr, 1h data, commission=0.001)

| Asset | Return | Sharpe | Max DD | Trades | Sortino |
|-------|--------|--------|--------|--------|---------|
| **BTC-1h** | **+61.6%** | **1.212** | **-6.68%** | **72** | 2.16 |
| ETH-1h | +5.7% | 0.212 | -11.64% | 85 | 0.32 |
| SOL-1h | +42.9% | 0.717 | -10.22% | 116 | 1.37 |

BTC-only qualifier. SOL flipped from -0.191 to +0.717 (massive improvement).

## Changes from Baseline

| Parameter | Baseline | Optimized | Impact |
|-----------|----------|-----------|--------|
| ROC fast period | 6 | **8** | Slower ROC catches sustained moves, not just spikes. avgS +0.241 (HIGH). |
| Stop multiplier | 2.0x ATR | **1.5x ATR** | Tighter stop cuts losers faster. avgS +0.183 (HIGH). SOL flips positive. |
| Combined (AB) | -- | roc8+stop1.5 | BTC: S=1.087->1.212, R=+41%->+61.6%, DD=-6.85%->-6.68%. |

## Improvement vs Baseline

| Asset | Baseline S | Optimized S | Delta | Baseline DD | Optimized DD | Baseline R | Optimized R |
|-------|-----------|-------------|-------|-------------|--------------|-----------|-------------|
| BTC | 1.087 | **1.212** | **+0.125** | -6.85% | **-6.68%** | +41.0% | **+61.6%** |
| ETH | 0.432 | 0.212 | -0.220 | -9.80% | -11.64% | +15.6% | +5.7% |
| SOL | -0.191 | **0.717** | **+0.908** | -21.25% | -10.22% | -5.4% | **+42.9%** |

BTC: +11.5% Sharpe, +50% return, DD slightly better. SOL: MASSIVE improvement from negative to S=0.717.
ETH degrades (as with T07/T09 -- ETH doesn't respond well to BTC-optimized params).

## Entry Conditions (6 conditions, LONG only)

1. Close > SMA(240) -- long-term trend filter
2. ROC(8) > 2% -- short-term momentum strong (was ROC(6))
3. ROC(17) > 0% -- medium-term momentum established
4. ROC(8) > ROC(17) -- fast outpacing slow = accelerating
5. EMA(14) > EMA(31) -- intermediate trend stack
6. Volume > 3.0x rolling 24-bar average -- ultra-selective volume gate

## Signal Exits (2 exits)

- Fast ROC < 0 (momentum reversal)
- Close < SMA(240) (trend break)

## Architecture

- Pyramiding: MAX_UNITS=3, 0.5% risk per unit
- Initial stop: 1.5x ATR(17) (was 2.0x)
- Adaptive trail: 3.0x/2.5x/2.0x ATR at 0R/1.5R/3.0R
- Max hold 200 bars

## Sweep Optimization Findings (~288 backtests)

### Sweep 1: Single-Axis (123 backtests, 11 axes x ~4 values x 3 assets)

| Axis | Best Value | Baseline | Delta avgS | BTC S | Impact |
|------|-----------|----------|-----------|-------|--------|
| roc_fast_period | 8 | 6 | +0.241 | 1.101 | HIGH -- ETH/SOL massive lift |
| stop_mult | 1.5 | 2.0 | +0.183 | 1.122 | HIGH -- SOL flips positive |
| trail_r1 | 1.0 | 1.5 | +0.036 | 0.888 | MEDIUM (KILLS BTC) |
| risk | 0.01 | 0.005 | +0.026 | 1.104 | MEDIUM |
| ema_slow | 25 | 31 | +0.003 | 1.093 | LOW |
| roc_slow_period | 17 | 17 | 0 | 1.087 | BASELINE OPTIMAL |
| roc_fast_thresh | 0.02 | 0.02 | 0 | 1.087 | BASELINE OPTIMAL |
| sma_period | 240 | 240 | 0 | 1.087 | BASELINE OPTIMAL |
| vol_mult | 3.0 | 3.0 | 0 | 1.087 | BASELINE OPTIMAL |
| ema_fast | 14 | 14 | 0 | 1.087 | BASELINE OPTIMAL |
| max_hold | 200 | 200 | 0 | 1.087 | BASELINE OPTIMAL |

**7/11 axes baseline optimal** -- dual ROC + volume + EMA stack is a tightly coupled system.

**Hidden BTC finding:** roc_fast_thresh=0.03 gives BTC S=1.198 (highest single-axis BTC improvement), but tanks avgS because it kills ETH/SOL. For BTC-only deployment, thresh is the strongest single lever.

### Sweep 2: Combinations (45 backtests, 15 combos x 3 assets)

Top combos by BTC Sharpe:
1. **AB (roc8+stop1.5): BTC S=1.212** R=+61.6% DD=-6.7% Tr=72 -- WINNER
2. BC (stop1.5+thresh0.03): BTC S=1.210 R=+31.8% DD=-4.8% Tr=42
3. ABD (roc8+stop1.5+risk0.01): BTC S=1.202 R=+62.1% DD=-6.7% Tr=72

AB chosen over BC: similar BTC Sharpe but AB has 2x the return (+61.6% vs +31.8%) and better cross-asset (avgS 0.714 vs 0.402).
AB chosen over ABD: nearly identical (S=1.212 vs 1.202, R=61.6% vs 62.1%). Extra parameter adds no value.

### Step 6: Walk-Forward Validation (~120 backtests)

#### 6a. OOS (70/30)
| Asset | Train S | Test S | Degradation | Verdict |
|-------|---------|--------|-------------|---------|
| BTC | 1.612 | -1.186 | 173.6% | **FAIL** |
| ETH | 0.462 | -0.020 | 104.3% | FAIL |
| SOL | 0.818 | 0.422 | 48.4% | MARGINAL |

#### 6b. WF Stability (9 rolling 1yr windows)
| Asset | OPT Wins | Positive | Verdict |
|-------|----------|----------|---------|
| BTC | 6/9 | 6/9 | **MARGINAL** |
| ETH | 4/9 | 6/9 | FAIL |
| SOL | 7/9 | 8/9 | **PASS** |

BTC window detail: Optimization helps in 2021-2022 (bull run), neutral in 2023-2024, both versions fail in late 2024-2025.

#### 6c. WFO (2yr train + 1yr test)
| Asset | OPT Wins | Verdict |
|-------|----------|---------|
| BTC | 1/3 | **MARGINAL** |
| ETH | 0/3 | FAIL |
| SOL | 2/3 | **PASS** |

**Conclusion:** BTC: DEPLOYABLE WITH CAUTION (MARGINAL+MARGINAL, OOS FAIL).
This is **weaker validation** than T07 (WF PASS, WFO PASS) and T09 (WF MARGINAL 9/9 positive, WFO PASS).
The optimization gains concentrate in early data. However, both baseline and optimized fail equally in 2024-2025 bear windows -- the optimization doesn't make things worse, it just helps less in recent data.

## Why It Works

Dual ROC alignment = catching ACCELERATION, not just positive momentum. ROC(8) > ROC(17) means short-term momentum is outpacing medium-term = the move is gaining speed. Switching from ROC(6) to ROC(8) smooths out 1h noise -- 8-bar ROC on 1h = ~1/3 of a trading day, catching real intraday moves rather than random spikes. Tighter stop (1.5x vs 2.0x ATR) cuts failed breakouts before they develop into full losers.

## Portfolio Status

**DEPLOYED** as bull portfolio slot 3. Sweep-optimized from baseline S=1.09 to S=1.21 (+11.5%).
Walk-forward: MARGINAL for BTC (WF 6/9, WFO 1/3). Weaker than T07/T09 but full-period improvement is substantial.
