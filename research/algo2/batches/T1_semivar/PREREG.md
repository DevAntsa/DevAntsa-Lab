# T1 stage 1: semivariance alignment as an entry filter. Pre-registration
Written 2026-11-24 BEFORE any outcome was computed. Features existed, no trade outcome had been joined to them.

## Data
- Trades: `portfolio_trades_v12_h085off.csv` (10-core, full history 2021-02 to 2026-08, scale 0.85, DD-Mod off, 1,158 trades).
- Features: `rbi_data/semivar_4h/*` built from Binance perp 1-minute closes. rsj = (RS+ - RS-)/RV per 4h bar.

## Definitions (fixed)
- RSJ6 = mean of rsj over the 6 bars (24h) with bar open time <= entry_time - 4h. Those bars are fully closed before entry under either timestamp convention, so no look-ahead.
- Alignment A = RSJ6 for LONG entries, -RSJ6 for SHORT entries.
- Past-only threshold: q33 and q67 of the asset's own 4h A-series (long-signed for longs, short-signed for shorts) over the trailing 365 days ending at the feature bar.
- LOW = A below trailing q33. HIGH = A above trailing q67.

## Hypothesis (from Liu, Lu, Li, Wang 2023, commodity futures)
A trend whose variance is carried by the opposite side is in its reversal phase. So LOW-alignment entries should do worse than HIGH-alignment entries.

## Primary test
Set: the 3 bull trend slots (DonchianModern, EhlersInstantTrend, VolumeWeightedTSMOM), n about 342.
Metric: mean pnl_pct per trade, HIGH minus LOW.
PASS needs all of:
1. HIGH minus LOW > 0 overall, with a t-stat >= 2.
2. Sign positive in at least 4 of 6 calendar years (2021-2026).
3. Veto-LOW improves both total pnl_pct and additive max drawdown vs baseline.
4. Inverse mode (veto-HIGH) is worse than baseline. If both vetoes "help", it is just fewer trades, not signal.

## Secondary (reported, cannot rescue a primary fail)
- Same test on all 10 slots, and on bear slots alone.
- Robustness: RSJ18 (3 days) in place of RSJ6.

## Expected failure modes, stated up front
- Effect exists on commodities only. Crypto 4h trends are shorter and noisier.
- Any DD gain is just trade-count reduction (caught by test 4).
- n = 342 split in thirds leaves about 114 per bucket. A t of 2 needs a large effect.

## What a pass buys
Only a ticket to the integrated run. This stage adds trade P&L together, which the slot rules say is not deploy evidence.
