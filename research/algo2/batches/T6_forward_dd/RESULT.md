# T6: forward drawdown from today's level, 0.22 vs 0.30 vs 0.40 (2026-11-26)
Start: A2 at -9.29% (equity $90,692), kill at -10%, 0.71pp left. A1 -8.90%.
Model: `forward_dd.py`. Core trade log minus the two paused slots, resized by nominal scale x DD-Mod, 20,000 bootstrapped paths.

| scenario | scale | P(kill) 3 mo | P(kill) 6 mo | median DD at 6 mo |
|---|---|---|---|---|
| all history | 0.22 | 4.4% | 6.0% | -6.88% |
| all history | 0.30 | 10.8% | 12.8% | -5.88% |
| all history | 0.40 | 18.9% | 21.9% | -4.82% |
| all history, losses x1.4 | 0.22 | 22.1% | 31.0% | -8.62% |
| all history, losses x1.4 | 0.40 | 38.2% | 49.2% | -9.72% |
| 2026 months only | 0.22 | 31.3% | 43.8% | -9.45% |
| 2026 months only | 0.30 | 40.6% | 52.4% | -10.00% |
| 2026 months only | 0.40 | 57.7% | 69.2% | -10.04% |

Check against the CB145 harness (2026 from zero, worst vs start): model -3.3 / -4.4 / -5.7 vs harness -4.3 / -5.7 / -7.2.
The model is about 25% too mild, so real kill odds are higher than the table, at every scale.
Not modelled: v15 slots still live (S5_ENS, CB97, CB49, S7) and the one-way veto. The "losses x1.4" rows stand in for that.

Reading: 0.40 roughly quadruples the 3-month kill odds in normal conditions (19% vs 4%) and nearly doubles them in a 2026-like stretch (58% vs 31%). What it buys is about 2 points of extra recovery at the median by month 6, in the all-history case only.
