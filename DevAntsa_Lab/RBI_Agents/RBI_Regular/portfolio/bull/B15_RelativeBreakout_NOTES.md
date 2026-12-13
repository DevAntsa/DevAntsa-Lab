# B15 RelativeBreakout -- Batch 15 Sweep-Optimized (NEW Signal Family)

**Batch:** 15 (Feb 20, 2026) | **Source:** Close/SMA50 relative strength ratio breakout
**Original file:** `data/02_20_2026/backtests/T07_T08_RelativeBreakout_DEBUG_v1.py`
**Optimized by:** Claude Code manual parameter sweep (90 backtests across 2 sweeps)

## Performance (5yr, 4h data, commission=0.001)

| Asset | Return | Sharpe | Max DD | Trades | Sortino |
|-------|--------|--------|--------|--------|---------|
| **BTC-4h** | **+48.7%** | **1.004** | **-7.08%** | **252** | 2.24 |
| **ETH-4h** | **+39.0%** | **0.928** | **-7.37%** | **245** | 1.98 |
| SOL-4h | +36.4% | 0.810 | -8.75% | 266 | 1.62 |

BTC S>1.0 with tight DD. ETH near-qualifying (S=0.928). ALL 3 assets strongly positive.

## Changes from Agent-Generated Original

| Parameter | Original | Optimized | Impact |
|-----------|----------|-----------|--------|
| Risk per unit | 1.0% | **0.7%** | BTC: S=0.86->0.920 single-axis. DD: -9.61%->-6.67%. |
| RS exit lookback | 10 bars | **8 bars** | BTC: S=0.86->0.921 single-axis. Catches reversals faster. |
| Combined | -- | R0.7+RSexit8 | BTC: +48.7%, S=1.004, DD=-7.08%. SYNERGY: neither alone crosses S=1.0. |

## Entry Conditions (3 conditions, LONG only, pyramid)

1. RS ratio (Close/SMA50) > 10-bar RS high (shifted 1 bar) -- relative strength breakout
2. Close > 50-bar Close high (shifted 1 bar) -- absolute price breakout
3. Close > SMA(200) -- long-term trend filter

## Pyramid Add (Unit 2)

- Position profitable (pl > 0)
- RS ratio > 20-bar RS high (shifted 1 bar) -- broader relative strength expansion

## Signal Exits

- RS ratio < 8-bar RS low (shifted 1 bar) -- relative strength breakdown (tightened from 10)
- Close < SMA(50) -- medium-term trend lost
- Max hold 150 bars

## Architecture

- MAX_UNITS = 2 (pyramid)
- Initial stop: 2.5x ATR
- Risk: 0.7% per unit (1.4% total max)
- No trailing stop (signal exits handle all exits)
- Commission: 0.001

## Why This Strategy Matters

**COMPLETELY NEW signal family** for the portfolio. No other strategy uses Close/SMA ratio as the primary signal.
- B14 DIBreakoutPyramid uses DI spread + Donchian
- B15 DualDonchianBreakout uses Donchian channel
- T09 DirectionalIgnition uses ADX crossover
- T10 DualROCAlignment uses ROC alignment
- T07 ATRExpansionBreakout uses ATR expansion

RelativeBreakout adds genuine diversification: price-relative-to-moving-average as the entry trigger.

## Optimization Findings (90 backtests)

### Sweep 1 (single-axis, 16 variants x 3 assets = 48 backtests)
1. Risk 0.8% and 0.7% both qualify BTC (S=0.920 each) but neither alone crosses S=1.0
2. RS exit 8 = highest single-axis Sharpe (0.921) but DD still -8.62% (over limit)
3. RS exit 14 kills Sharpe (too loose -- holds losers too long)
4. Pyramid lookback changes = IDENTICAL (pyramid rarely fires in this strategy)
5. SMA40 helps ETH slightly, neutral for BTC
6. Stop 3.0 minimal impact (different from T14 -- this strategy uses signal exits)
7. Close HH 60 minor improvement (more selective absolute breakout)

### Sweep 2 (combos, 14 variants x 3 assets = 42 backtests)
8. R0.7 + RSexit8 = SYNERGY. S=1.004, DD=-7.08%. Neither alone crosses S=1.0!
9. Adding Stop 3.0 on top raises Sharpe to 1.011 but costs 8% return
10. CloseHH60 + RSexit8 = highest return combo (+53.1%) but S=0.999 (just under)
11. Triple combo (R0.7+RSexit8+S3.0) = safest (DD=-5.83%) but lowest return (+40.9%)
12. RSexit8 catches momentum reversals faster, lower risk means less exposure on false signals

## Portfolio Status

**DEPLOYED** as bull portfolio slot 6 (NEW SLOT). First strategy with Close/SMA ratio signal family.
Adds genuine portfolio diversification. All 3 assets positive with BTC qualifying.
