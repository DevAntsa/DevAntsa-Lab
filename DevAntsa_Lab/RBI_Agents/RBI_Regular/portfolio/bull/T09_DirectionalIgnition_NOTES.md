# T09 DirectionalIgnition -- Sweep-Optimized (294 backtests)

**Batch:** 10 (Feb 20, 2026) | **Source:** ADX cross + DI + EMA with signal exits
**Original file:** `winners/T08_T09_DirectionalIgnition_OPT_v3_18.0pct.py`
**Optimized by:** Claude Code full sweep + walk-forward validation (294 backtests: 126 single-axis + 48 combo + ~120 validation)

## Performance (5yr, 4h data, commission=0.001)

| Asset | Return | Sharpe | Max DD | Trades | Sortino |
|-------|--------|--------|--------|--------|---------|
| **BTC-4h** | **+17.0%** | **1.232** | **-2.73%** | **36** | 3.13 |
| ETH-4h | +4.0% | 0.310 | -4.39% | 27 | 0.53 |
| SOL-4h | +4.5% | 0.370 | -3.49% | 35 | 0.64 |

BTC-only qualifier. Tightest DD in entire portfolio (-2.73%). ALL 3 assets positive.

## Changes from Baseline

| Parameter | Baseline | Optimized | Impact |
|-----------|----------|-----------|--------|
| ADX cross threshold | 22 | **25** | Wait for stronger trend ignition. BTC S=1.091->1.208. Trades 44->36. |
| EMA span | 25 | **21** | Faster EMA exit cuts losers quicker. ETH S improves. |
| Combined (AD) | -- | adx25+ema21 | BTC S=1.232, R=+17.0%, DD=-2.7%. |

## Improvement vs Baseline

| Asset | Baseline S | Optimized S | Delta | Baseline DD | Optimized DD |
|-------|-----------|-------------|-------|-------------|--------------|
| BTC | 1.091 | **1.232** | **+0.141** | -2.36% | -2.73% |
| ETH | 0.499 | 0.310 | -0.189 | -2.63% | -4.39% |
| SOL | -0.023 | 0.370 | +0.393 | -6.47% | -3.49% |

BTC: +13% Sharpe. SOL flips from negative to positive (+0.39 Sharpe). ETH degrades (as expected from multi-exit system).

## Entry Conditions (5 conditions, LONG only)

1. ADX(17) crosses above 25 -- trend ignition (was 22, now more selective)
2. +DI(17) > -DI(17) -- bullish directional bias
3. Close > EMA(21) -- intermediate trend (was 25, now faster)
4. Close > SMA(200) -- long-term trend filter
5. Volume > 1.1x rolling 20-bar average -- minimal volume gate

## Signal Exits (4 exits)

- ADX drops below 25 (cross down)
- +DI crosses below -DI
- Close < EMA(21)
- Close < SMA(200)

## Architecture

- Single unit (no pyramid), 1% risk per unit
- Initial stop: 2.8x ATR(17)
- Adaptive trail: 3.0x/2.5x/2.0x ATR at 0R/1.5R/3.0R
- Max hold 180 bars

## Sweep Findings (294 backtests)

### Sweep 1: Single-Axis (126 backtests, 11 axes)

| Axis | Best Value | Baseline | Delta avgS | Impact |
|------|-----------|----------|-----------|--------|
| adx_thresh | 25 | 22 | +0.088 | HIGH -- BTC S=1.208 |
| stop_mult | 2.5 | 2.8 | +0.047 | MEDIUM |
| ema_span | 21 | 25 | +0.038 | MEDIUM |
| risk | 0.007 | 0.01 | +0.030 | MEDIUM |
| sma_period | 180 | 200 | +0.030 | MEDIUM |
| dmi_period | 14 | 17 | +0.028 | MEDIUM (but kills BTC) |
| vol_mult | 1.1 | 1.1 | 0 | BASELINE OPTIMAL |
| vol_avg_period | 20 | 20 | 0 | BASELINE OPTIMAL |
| trail_r2 | 3.0 | 3.0 | 0 | BASELINE OPTIMAL |
| max_hold | 180 | 180 | 0 | BASELINE OPTIMAL |
| trail_r1 | 1.5 | 1.5 | 0 | BASELINE OPTIMAL |

**5/11 axes baseline optimal** -- multi-exit system resists optimization (as predicted).

### Sweep 2: Combinations (48 backtests, 16 combos)

Top combos by BTC Sharpe:
1. ABD (adx25+risk0.007+ema21): BTC S=1.235 -- marginal gain over AD, costs 37% return
2. **AD (adx25+ema21): BTC S=1.232** -- WINNER (best return/Sharpe balance)
3. AB (adx25+risk0.007): BTC S=1.215
4. A alone (adx25): BTC S=1.208

ALL 16 combos qualify BTC. AD chosen over ABD because return +17% >> +10.8%.

### Step 6: Walk-Forward Validation (~120 backtests)

#### 6a. OOS (70/30)
| Asset | Train S | Test S | Degradation | Verdict |
|-------|---------|--------|-------------|---------|
| BTC | 1.422 | 0.723 | 49.2% | MARGINAL |
| ETH | 0.102 | 0.745 | -629% | STRONG PASS |
| SOL | 0.738 | -0.469 | 163% | FAIL |

#### 6b. WF Stability (9 rolling 1yr windows)
| Asset | OPT Wins | Positive | Verdict |
|-------|----------|----------|---------|
| BTC | 6/9 | **9/9** | MARGINAL (1 win short of PASS) |
| ETH | 3/9 | 5/9 | FAIL |
| SOL | 6/9 | 7/9 | MARGINAL |

#### 6c. WFO (2yr train + 1yr test)
| Asset | OPT Wins | Verdict |
|-------|----------|---------|
| BTC | 2/3 | **PASS** |
| ETH | 1/3 | FAIL |
| SOL | 2/3 | PASS |

**BTC: Deployable (MARGINAL+PASS).** 9/9 positive windows = optimization never makes BTC negative.

## Why It Works

ADX CROSS above 25 (not 22) = catching STRONGER trend ignition only. Reduces trades from 44 to 36 but each trade has higher conviction. Faster EMA(21) exit cuts losers before they develop. Signal exits (4 of them) are the true Sharpe driver -- trail stop is just a safety net.

## Portfolio Status

**DEPLOYED** as bull portfolio slot 2. Sweep-optimized from baseline S=1.09 to S=1.23 (+13%).
Walk-forward: 9/9 BTC windows positive, WFO 2/3 passes.
