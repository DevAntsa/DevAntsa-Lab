# B14 DIBreakoutPyramid -- Batch 14 Sweep-Optimized

**Batch:** 14 (Feb 20, 2026) | **Source:** DI spread + Donchian breakout + pyramid
**Original file:** `data/02_19_2026/backtests_package/T01_T04_DIBreakoutPyramid_PKG.py`
**Optimized by:** Claude Code manual parameter sweep (57 backtests across 2 sweeps)

## Performance (5yr, 4h data, commission=0.001)

| Asset | Return | Sharpe | Max DD | Trades | Sortino |
|-------|--------|--------|--------|--------|---------|
| **BTC-4h** | **+82.1%** | **1.23** | **-6.66%** | **156** | 3.04 |
| **ETH-4h** | **+68.9%** | **1.19** | **-6.68%** | **149** | 2.62 |
| SOL-4h | +42.4% | 0.75 | -9.76% | 178 | 1.51 |

BTC and ETH both S>1.0 with DD under -7%. ALL 3 assets positive.

## Changes from Agent-Generated Original

| Parameter | Original | Optimized | Impact |
|-----------|----------|-----------|--------|
| Risk per unit | 1.0% | **0.7%** | BTC DD: -10.0% -> -7.84% single-axis. Sharpe 1.05 -> 1.14. |
| DI spread entry | 12 | **18** | BTC DD: -10.0% -> -8.94%. Return +92% -> +97%. Fewer but BETTER trades. |
| Combined | -- | R0.7+DI18 | BTC: +82.1%, S=1.23, DD=-6.66%. Synergy: DD drops further than either alone. |

## Entry Conditions (3 conditions, LONG only, pyramid)

1. DI spread (+DI minus -DI) > 18 points (strong directional conviction)
2. Close > 20-bar Donchian high (shifted 1 bar)
3. Close > SMA(200) (bull regime gate)

## Pyramid Add (Unit 2)

- Position profitable (pl > 0)
- DI spread > 20 points (direction widening)

## Signal Exits

- DI spread < 5 (direction dying)
- Close < 20-bar Donchian low
- ADX < 18 (trend dying)
- Max hold 150 bars

## Architecture

- MAX_UNITS = 2 (pyramid)
- Initial stop: 2.5x ATR
- Risk: 0.7% per unit (1.4% total max)
- Commission: 0.001

## Replaces

- **T04_DirectionalBreakout** (S=1.20, DD=-6.1%) -- same signal family (Donchian+DI), new is superior
- **T16_TightenedDonchian** (S=1.19, DD=-5.1%) -- subset of DirectionalBreakout, redundant

## Optimization Findings (57 backtests)

### Sweep 1 (single-axis, 15 variants x 3 assets = 45 backtests)
1. Risk 0.7% is the only single change that qualifies BTC (DD -10.0% -> -7.84%)
2. DI entry 18 INCREASES return (+92% -> +97%) AND Sharpe (1.05 -> 1.13) -- selectivity pays
3. Stop 3.0x helps DD but costs return (smaller positions)
4. Donchian 22/25 does NOT help (unlike T16 where D20>D18)
5. Tighter DI exit (8/10) KILLS return -- holding through DI contractions is necessary
6. Max hold 120 had zero effect (no trades held that long)

### Sweep 2 (combos, 14 variants x 3 assets = 42 backtests -- 12 new)
7. Risk + DI entry combine synergistically: DD drops MORE than sum of individual effects
8. Stop 3.0x adds ~0.03 Sharpe on top of R0.7+DI18 but costs 10% return
9. DI add 25 (stricter pyramid) reduces trades but similar performance
10. DI entry 18 strictly dominates 12 and 15 across all risk levels

## Portfolio Status

**DEPLOYED** as bull portfolio slot. Replaces T04_DirectionalBreakout + T16_TightenedDonchian.
Highest Sharpe in bull portfolio (1.23). Second-highest return after original DirectionalBreakout raw (92.4% pre-optimization).
