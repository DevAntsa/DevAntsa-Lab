# T1 stage 1 result (2026-11-24). Verdict: FAIL, by the pre-registered rule

Primary: 3 bull trend slots, RSJ6, n=329 (59 LOW / 97 MID / 173 HIGH).

| test | needed | got | pass |
|---|---|---|---|
| 1. HIGH minus LOW, t-stat | > 0 and t >= 2 | +0.321 pct/trade, t = 1.65 | NO |
| 2. years positive | >= 4 of 6 | 4 of 6 (2021 and 2025 negative) | yes |
| 3. veto LOW vs baseline | better total and DD | total +63.0 vs +62.4, DD -7.7 vs -11.1 | yes |
| 4. inverse (veto HIGH) worse | worse than baseline | total +8.8, DD -17.0 | yes |

Robustness RSJ18: HIGH minus LOW +0.016, t = 0.09, positive 1 of 6 years. The effect disappears with a 3-day window.
Secondary all 10 slots: t = 0.69, 3 of 6 years. Bear slots: t = 0.40, 3 of 6 years.

Reading: there is a lean in the predicted direction on trend longs (LOW bucket earns -0.01 per trade vs +0.31 for HIGH, and the veto cuts additive DD by 3.4 points while keeping return). But it rests on 59 LOW trades, misses t >= 2, and dies when the window changes from 24h to 72h. That is the profile of noise or a weak effect, not a filter to ship. No integrated run. Not tuned further: picking the window that works would be fitting.

Kept: `rbi_data/semivar_4h/*` (also has taker-buy share per 4h bar, reusable for T5).
