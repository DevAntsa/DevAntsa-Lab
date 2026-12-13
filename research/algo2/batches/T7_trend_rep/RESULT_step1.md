# T7 steps 1 and 3: public trend book re-run on our data (2026-11-24)

Code: `external/crypto-trend-following` (MIT), run unmodified through `scripts/run_trend.py`.
Data: our own mirror of the Binance archive, 916 perps incl. delisted, hourly, 2020-01 to 2026-10.

## Step 1: does it reproduce? YES
| | published file | our re-run, same dates |
|---|---|---|
| Sharpe (net) | 1.07 | 0.97 |
| total return | +242% | +201% |
| max DD | -30.1% | -30.1% |
| daily return correlation | | 0.992 |
2020-2023 match to the decimal. 2024 (+36.4 vs +39.2) and 2025 (+26.9 vs +34.3) come in lower, most likely our universe has 916 symbols vs their 788.

## Extended to 2026-10-31 (101 days the author never saw)
| | |
|---|---|
| Full-sample Sharpe | 0.90 |
| Unseen Jul 23 to Oct 31 | -0.9%, max DD -9.8% |
| Our live window Apr 6 to Oct 31 | +5.7%, max DD -14.8% (Jun -10.3%, Aug -8.7%) |
| 2026 to Oct 31 | +10.5% |
| Avg positions / gross | 154 names, 0.45x |

## Step 3: how it moves against our 10-core backtest (monthly, 66 months)
| | |
|---|---|
| Monthly correlation | -0.05 |
| Core losing months | 13. Trend positive in 8, average +1.2% |
| Core's 10 worst months | core -4.1% avg, trend +1.4% avg, positive 6 of 10 |
| By year corr | 2021 +0.57, 2022 -0.43, 2023 -0.05, 2024 +0.29, 2025 -0.03, 2026 -0.41 |

## Reading
Real, reproducible, uncorrelated with the core. Also weak alone: Sharpe 0.9, two losing years, -30% DD. The "+11.6% while we lost" headline shrinks to +5.7% with a -14.8% DD once the window runs to October. Worth the next step as a small diversifier sleeve, not as a core.

## Next
Step 2: cut to 30-50 liquid names that Bybit lists. Then a combined-book test at a small risk share.
Tune only on 2020-2023.
