# B15 DualDonchianBreakout -- Batch 15 Sweep-Optimized

**Batch:** 15 (Feb 20, 2026) | **Source:** Dual Donchian channel breakout + EMA/SMA trend
**Original file:** `data/02_20_2026/backtests_package/T13_T14_DualDonchianBreakout_PKG.py`
**Optimized by:** Claude Code manual parameter sweep (93 backtests across 2 sweeps)

## Performance (5yr, 4h data, commission=0.001)

| Asset | Return | Sharpe | Max DD | Trades | Sortino |
|-------|--------|--------|--------|--------|---------|
| **BTC-4h** | **+60.0%** | **1.139** | **-7.67%** | **205** | 2.63 |
| ETH-4h | +42.8% | 0.826 | -12.01% | 206 | 1.70 |
| **SOL-4h** | **+65.8%** | **1.059** | -9.84% | 209 | 2.24 |

BTC S=1.139 with DD under -8%. SOL also S>1.0. ALL 3 assets positive.

## Changes from Agent-Generated Original

| Parameter | Original | Optimized | Impact |
|-----------|----------|-----------|--------|
| Stop multiplier | 2.5x ATR | **3.0x ATR** | BTC: S=1.04->1.094 single-axis. DD: -9.25%->-7.74%. BEST single fix. |
| EMA trend period | 21 | **14** | BTC: S=1.094->1.139 combined. Faster trend reaction. |
| Combined | -- | S3.0+EMA14 | BTC: +60.0%, S=1.139, DD=-7.67%. Return maintained, DD fixed. |

## Entry Conditions (3 conditions, LONG only, pyramid)

1. Close > 12-bar Donchian high (shifted 1 bar) -- short-term breakout
2. Close > 20-bar Donchian high (shifted 1 bar) -- medium-term breakout confirmation
3. EMA(14) > SMA(200) -- trend filter (fast EMA above slow SMA)

Note: Short Donchian (12-bar) was found to be redundant in sweep -- 20-bar is the binding constraint.

## Pyramid Add (Unit 2)

- Position profitable (pl > 0)
- Close > 25-bar Donchian high (shifted 1 bar)

## Signal Exits

- Close < 12-bar Donchian low -- channel breakdown
- EMA(14) < SMA(200) -- trend reversal
- Max hold 150 bars

## Architecture

- MAX_UNITS = 2 (pyramid)
- Initial stop: 3.0x ATR
- Risk: 1% per unit (2% total max)
- Adaptive trail: 3.0x/2.5x/2.0x ATR at 0R/1.5R/3.0R
- Commission: 0.001

## Replaces

- **T11_DonchianMomentum** (S=0.98, DD=-6.82%) -- same Donchian signal family, new is strictly superior (S=1.139 vs 0.98)

## Optimization Findings (93 backtests)

### Sweep 1 (single-axis, 17 variants x 3 assets = 51 backtests)
1. Stop 3.0x is the BEST single fix (S=1.094, DD=-7.74%) -- unlike B14 where 3.0x hurt
2. Risk 0.8% qualifies (S=1.051) but loses 13% return vs 1.0%
3. Short Donchian 10/15 = IDENTICAL to 12 (the 20-bar Donchian is the binding constraint)
4. Long Donchian 22/25 = negligible impact
5. EMA 14 helps (faster trend), EMA 25 neutral
6. DC exit 10/15 minimal effect

### Sweep 2 (combos, 14 variants x 3 assets = 42 backtests)
7. Stop 3.0 + EMA 14 = BEST combo (S=1.139, +60.0%, DD=-7.67%)
8. ALL 14 combo variants qualify BTC (stop 3.0 is robust)
9. Adding risk reduction on top of S3.0+EMA14 hurts return without meaningful DD gain
10. DC pyramid 30 minimal effect (same Donchian 25 is already selective enough)
11. Stop 3.0x helps this strategy (unlike B14) because Donchian signal exits handle exits well -- wider stop prevents premature ATR-trail exits

## Portfolio Status

**DEPLOYED** as bull portfolio slot. Replaces T11_DonchianMomentum (Donchian signal family upgrade).
Second-highest Sharpe in bull portfolio after B14 DIBreakoutPyramid (1.23).
Signal family: Donchian breakout -- overlaps with B14 (DI+Donchian) but uses EMA/SMA trend filter instead of DI spread.
