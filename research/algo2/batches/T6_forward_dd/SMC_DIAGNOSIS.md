# SMC slots: why zero trades in 6 months (2026-11-26). Verdict: off-by-one bug, can never fire

File: `live_trading/strategies_smc/smc_pullback_strategy.py` (server and laptop copies identical, md5 e5c5e5df...).
```
193:  i = len(df_4h) - IMPULSE_WINDOW - 1
244:  retest_idx_candidate = i + IMPULSE_WINDOW + 1      # = len(df_4h), always
245:  if retest_idx_candidate >= len(df_4h):
246:      return None                                     # always taken
```
The retest index always equals the length of the data, so the guard on line 245 is true on every call and `evaluate` returns before scoring.
Confirmed by running the real engine with the rubric threshold set to 0 (accept anything): 3,000 rolling windows each on SOL bull, BTC bull, ETH bear. Guard true 100% of the time, 0 signals.
So the three slots have been inert since 2026-05-07. Rubric thresholds were never the issue.

NOT fixed. The live port does not match whatever research code produced the validation numbers, so the fix is a decision, not a typo:
the validated backtest must be re-run against the corrected live code first (slot rules: inside the integrated book), and adding three new live slots at 0.71pp from the kill line is a risk increase.
