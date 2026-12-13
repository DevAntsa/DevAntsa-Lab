# T7 step 2: top-N liquidity cut. Pre-registration (2026-11-26, before running)
Change one thing only: each day, a coin is tradeable only if it is in the top N by trailing 30-day median quote volume
(same past-only volume series the engine already uses). Everything else frozen at the author's baseline. End 2026-10-31.
N = 20, 30, 50. No other N will be tried. No parameter is tuned.
Not used: "is listed on Bybit today" as a filter. That would drop coins Bybit delisted and inflate results.
Prediction (from the author's breadth claim): Sharpe at N=30 and N=50 within 0.15 of the full-universe 0.90.
Report: full sample, 2020-2023 vs 2024+, max DD, average positions, yearly returns, monthly corr with the 10-core.
Then combined book: core monthly returns (10-core backtest log) + w x trend, w = 10/20/30% risk share, fixed in advance.
PASS for the sleeve idea: combined max monthly drawdown smaller AND return/drawdown ratio higher than core alone at one of those weights, in BOTH halves.
