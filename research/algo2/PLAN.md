# DevAntsa Algo 2.0: plan and findings log

Started 2026-11-24. One file. Findings go in the log at the bottom the day they land.

## Why 2.0
1.0 searched one slice: 4h bars, 3 assets, Bybit, single-leg directional, free candle data.
38+ batches there found nothing new. The account can trade 834 USDT perps and the book trades 3.
2.0 widens the search. Deploy gates stay the same.

## Where 1.0 stands (2026-11-24)
| | |
|---|---|
| Combined drawdown | -8.84% (A1 -8.70%, A2 -9.11%) |
| Kill line | -10% per account, A2 has 0.89pp left |
| Live Sharpe | A1 0.05, A2 -0.44 (217 days, 342 trades) |
| Sizing | GLOBAL_RISK_SCALE 0.40 |
| Strategies | 20 live. Paused: CB_S6 x3, Ehlers, VW-TSMOM |
| Only real earner | PanicSweepOpt, +$3,882 on 12 trades |

## Rules that do not change
- Deploy gates: every year profitable, Sharpe >= 2, Calmar >= 10, per-year Pareto vs the live book.
- Fix the prediction before the test. Build the inverse/off mode into the same file.
- Test new slots inside the integrated book, never by adding trade lists together.
- Numbers come from the harness, not from scaling arithmetic.
- Research is cheap and runs wide. Live changes get a revert file and a tripwire date.
- Nothing traded on gold, FX or equities until CFT says yes in writing.

## Tracks, in order

### T1. Semivariance conditioner (STAGE 1 FAILED 2026-11-24, parked)
Split each 4h bar's variance into up and down parts from 1-minute data. Use the gap as a filter on trend entries the book already takes.
| | |
|---|---|
| Data | 1-min perp klines, free, 2021-01 to 2026-10, downloading |
| Added turnover | zero |
| Target | drawdown |
| Evidence | works on commodity futures, untested on crypto 4h |
| Pass bar | overlay delta gate inside the integrated book |
| Result | trend longs: HIGH minus LOW +0.32 pct/trade, t = 1.65 (needed 2), 4 of 6 years. 3-day window: t = 0.09. FAIL by pre-registered rule |
| Next step | none. Do not tune the window. Files in `batches/T1_semivar/` |

### T2. Breadth and turnover
Same trend logic across 20/40/80 perps at 1-day, 1-week, 2-week, 1-month rebalance.
| | |
|---|---|
| Prediction to fix | net Sharpe rises as rebalance slows |
| Cost to assume | ~25bp round trip on mid-caps, measured not guessed |
| Blocker | need a universe with listing dates and delisted contracts, or survivorship fakes the result |
| History | 2022+ exists for roughly 80-150 pairs |
| Next step | build the point-in-time universe from `tommybook/crypto-momentum` (bucket.py, universe.py, parse.py) with `lostleaf/binance-datatool` as downloader |
| What others found (their claims, not re-run by us) | wide trend book: net Sharpe 1.04, CAGR 20.6%, max DD -30.1%, costs in. 268 perps = only 3.8 independent streams, flat beyond ~32 markets |
| What that means | 834 perps is really a 30-50 name book. Standalone it FAILS our gates (Sharpe 1, DD -30%). Only worth it as a diversifier inside the book, test it that way |
| Cost reality | measured Bybit round trip 17.8bp. Signal needs 16-25x more edge at 4h, 5-6x daily, 1.6-1.8x weekly. Rebalance weekly, not 4h |
| Extra constraint | keep the book funding-neutral. Funding, more than fees, killed every candidate that reached a P&L |

### T3. Gold, FX and equity perps
Trend following on XAUUSDT, EURUSD, SPX and friends. 22 symbols live on the account.
| | |
|---|---|
| Fees | 0% maker / 0.0275% taker vs 10-16bp now |
| Venue history | ~7 months, so research on decades of free underlying data |
| Blocker | CFT permission. Asked 2026-11-24, no reply yet |
| Next step | wait for the reply. Chase after 1 week |

### T4. Options skew from Deribit (new, free)
Build 25-delta skew and term-structure slope from expired option prices.
| | |
|---|---|
| Data | free, hourly, BTC from 2020-10, ETH 2021-06, SOL 2022-05 |
| Effort | high. Compute IV yourself, find instrument names, ~0.75 calls/s |
| Prior test | CB129 used the DVOL index level only. True skew is untested |
| Next step | pilot on BTC 2022 only before the full build |

### T5. Size-bucketed trade flow
Large prints vs small prints from the Bybit trade tape. VPIN as a size scaler.
| | |
|---|---|
| Data | free tick tape, BTC 2020-03, ETH 2020-10, SOL 2021-06. ~100 GB for all |
| Caveat | VPIN predicts volatility, not direction. Scaler only |
| Next step | SOL 2022 only as a pilot |

### T7. Replicate and adapt other people's systems (started 2026-11-24)
Take public systems with honest numbers, reproduce them on our data, then cut them to fit our account.
First target: `OctopusTakopi/crypto-trend-following` (MIT licence), cloned to `algo2/external/`.

What it is: daily trend following across every liquid Binance perp. Three moving-average speeds (16/48, 32/96, 64/192 days), position sized by volatility, whole book scaled to a volatility target, trades only when far from target.

Numbers from the author's published daily returns file (we recomputed them from the file, we have NOT re-run the code):
| year | return | max DD |
|---|---|---|
| 2020 | +24.2% | -9.7% |
| 2021 | +51.3% | -15.3% |
| 2022 | -3.4% | -13.4% |
| 2023 | -14.1% | -24.7% |
| 2024 | +39.2% | -12.3% |
| 2025 | +34.3% | -13.0% |
| 2026 to Jul 22 | +17.2% | -13.1% |
| all | Sharpe 1.07, vol 20.5% | -30.1% |

| | |
|---|---|
| Our live window, Apr 6 to Jul 22 2026 | their book +11.6%, ours about -7% |
| Gates | FAILS standalone: two losing years, Sharpe 1.07 |
| Why it still matters | it made money in the exact months our book lost. Candidate diversifier |
| Fit problem | holds 175-237 positions. Author's own test says flat beyond ~32 markets, so a 30-50 name cut is the version for us |
| Steps | 1) re-run their code on fresh data and match Sharpe 1.07. 2) cut to 30-50 Bybit-listed names. 3) correlate daily returns with our core backtest. 4) test inside the integrated book |
| Step 1 DONE 2026-11-24 | reproduces: Sharpe 0.97 vs 1.07 published, DD -30.1% both, daily corr 0.992. Extended to Oct 31: Sharpe 0.90, unseen 101 days -0.9% |
| Step 3 DONE 2026-11-24 | monthly corr with 10-core backtest -0.05. In core's 10 worst months trend averaged +1.4% |
| Honest size of it | live window Apr 6 to Oct 31: +5.7% with -14.8% DD, not the +11.6% seen to Jul 22 |
| Step 2 DONE 2026-11-26: FAIL | top 20/30/50 by volume: Sharpe 0.25 / 0.24 / 0.42, DD -44% (full book 0.92). Edge is in mid and small caps, it cannot be shrunk |
| Combined book: FAIL | 20% sleeve: 2024-26 DD -12.4 to -8.7 (better), 2021-23 DD -5.3 to -6.4 (worse). Needed both halves |
| Status | PARKED. Real and uncorrelated, but only as its own 150-name book, not as a slot. Files `batches/T7_trend_rep/` |
| Tuning rule | tune on 2020-2023 only, keep 2024+ untouched as the check. Tuning on all years = fitting noise |

### T6. 1.0 housekeeping (live-layer audits)
- SMC slots: DIAGNOSED 2026-11-26. Off-by-one in `smc_pullback_strategy.py` line 244-245, `evaluate` always returns None. 0 signals in 9,000 test windows even at threshold 0. Not fixed: needs re-validation against corrected code first. See `batches/T6_forward_dd/SMC_DIAGNOSIS.md`.
- Forward drawdown MEASURED 2026-11-26 from A2 -9.29%: P(kill in 3 mo) 0.22 = 4%, 0.30 = 11%, 0.40 = 19% (all history); 31% / 41% / 58% in a 2026-like stretch. Model runs ~25% mild vs harness. See `batches/T6_forward_dd/RESULT.md`.
- One-way veto: costs the core ~$828K over the backtest. Scope hedge mode with CFT rules in hand.
- Tripwire reviews: Ehlers + VW-TSMOM pause on 2026-12-24.

## Parked, with the reason
| idea | why parked |
|---|---|
| Hyperliquid wallet-level positioning | data starts 2023, no bear year. Revisit ~2028 |
| Liquidation tape strategy | own tape eligible ~May 2027 |
| Daily liquidation history (Coinalyze free) | daily only, scaler use. Check start date before any spend |

## Killed with numbers (do not re-run)
| idea | number that killed it |
|---|---|
| Quarter-hour order imbalance | 0.5bp edge vs 10-16bp cost |
| Cross-venue funding carry | 0.002% per 8h on BTC |
| Perp vs quarterly basis | 4.6%/yr, cannot reach a 10% target, reads as arbitrage to CFT |
| Deribit dealer gamma | 50-100 event days a year, paid data |
| DEX leads CEX | Hyperliquid lags Binance by ~0.8s, flow runs CEX to DEX |
| DVOL variance premium | replicated as null outside our own test |
| Funding settlement pressure | null, it is a round-hour clock effect |
| Token unlock shorts | no clean historical unlock calendar |
| Deribit options, perp-DEX arb | CFT bans options and arbitrage |
| Cross-sectional momentum, 30d decile long/short | net Sharpe 0.67, max DD -54%, 96.5% of return from 20 of 2,360 days (public repo, costs in) |
| Per-coin trend on all liquid coins, no portfolio risk target | net Sharpe -0.03 over 64 pre-registered trials |
| 24h rollout anomaly | +3.66bp gross per trade, -6.3bp after a 10bp taker fee |
| Post-cascade buying (public test) | +15.5bp per trade, 8.9bp slippage at $100K, ceiling ~3.4%/yr unlevered |
| 22 stat-arb ideas on Bybit/OKX (dtc-stat-arb) | all null after measured costs |

## Findings log
- 2026-11-24. Account lists 942 linear instruments, 834 undated USDT perps, 22 TradFi perps. Verified by API.
- 2026-11-24. Live FNG split: Ehlers 33% wins, VW-TSMOM 23% wins vs 54% in backtest. Both paused.
- 2026-11-24. First live crash (BTC -26%): book flat over 2.5 months, BCD lost $74 through it, PanicSweep +$715.
- 2026-11-24. Deribit serves expired option prices free back to 2020. IV skew is no longer data-blocked.
- 2026-11-24. Still unanswered from the data hunt: Solana on-chain, perp-DEX data, GBTC/CME basis.
- 2026-11-24. GitHub scan (12 repos): nothing public clears our gates. Best honest result is wide trend at net Sharpe 1.04 / -30% DD. Numbers are authors' claims, none re-run by us.
- 2026-11-24. No public repo tests realized semivariance or VPIN on crypto perps properly. T1 is open ground.
- 2026-11-24. No survivorship-free Bybit universe exists publicly. Everyone builds from the Binance archive (788-922 perps incl. delisted).
- 2026-11-24. Repos to use: OctopusTakopi/crypto-trend-following (filter, buffering rule, breadth result), tommybook/crypto-momentum (universe code), ssanin82/dtc-stat-arb (cost docs), lostleaf/binance-datatool (downloader).
- 2026-11-24. Public trend book (crypto-trend-following) made +11.6% in Apr 6 to Jul 22 2026 while our book lost about 7%. Fails gates alone (2022 -3.4%, 2023 -14.1%). Opened T7 to replicate and test as a diversifier.
- 2026-11-24. T1 semivariance filter FAILED stage 1: t = 1.65 on 59 low-alignment trend trades, gone at a 3-day window (t = 0.09). Veto cut additive DD -11.1 to -7.7 but the evidence is too thin. Parked, not tuned.
- 2026-11-24. T7: public trend book REPRODUCED on our data (Sharpe 0.97 vs 1.07, corr 0.992). Extended to Oct 31 2026: Sharpe 0.90. Monthly corr with our core -0.05. Weak alone, uncorrelated, candidate small sleeve.
- 2026-11-26. T7 FAILED step 2: trend book cut to top 20-50 coins drops to Sharpe 0.24-0.42. Sleeve helps 2024-26 only. Parked as a slot idea.
- 2026-11-26. SMC slots are dead by an off-by-one bug (retest index always equals data length). Inert since May 7. Not a threshold problem.
- 2026-11-26. Forward DD from -9.29%: 0.40 has about 4x the 3-month kill odds of 0.22 (19% vs 4%), 58% vs 31% in a 2026-like regime.
