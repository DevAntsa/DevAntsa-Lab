# CB66 — Rule 2 Refinement Decision (2026-05-04)

## Outcome: NO refinement adopted

Neither Candidate A (improvement-year count) nor Candidate B (normalized max-year-share) preserves the locked acceptance criteria. CB65 stays SHELFed.

## Why both candidates failed retro-validation

The locked acceptance criteria expected CB59's three per-strategy FNG down-scalers to PASS Rule 2:
- BCDExit @ Greed 0.7×
- CrossAssetBTCSignal @ ExtremeGreed 0.7×
- DonchianModern @ ExtremeGreed 0.5×

All three FAIL Rule 2 under the original codified rule, Candidate A, AND Candidate B.

**The cause: CB59 used its own internal year-stability rule** ("worst bucket negative in ≥50% of years AND ≥8 trades"), which is structurally different from the codified Rule 2 ("≥4 of 6 yrs positive extra-pnl AND no single year >60% of cumulative"). I didn't catch this when locking the acceptance criteria.

## What this means for CB59's per-strategy FNG result

CB59's "Pareto improvement, +1.2%" verdict is invalid under the codified Rule 2. The 3 per-strategy FNG scalers should be reclassified as **SHELF retroactively**, not "Phase 2 low-priority queue position #7."

Concretely:
- The 3 cells DO produce a Pareto improvement at +1.2% return / +0.05 Sharpe / DD-flat (Rule 3 PASSES).
- Rule 1 (concentration) PASSES.
- **Rule 2 FAILS** under the codified rule. Year-by-year extra-pnl is concentrated.

This was a methodology mismatch in the original CB59 batch. The codified rule was already in place; CB59's script implemented a different rule and didn't flag the deviation.

## What this means for CB65

CB65 vol-targeting still SHELFed. Methodology gap remains open.

## Real methodology gap (bigger than CB65)

The codified Rule 2 doesn't accommodate **down-scalers on losing cells**. Their alpha claim is structurally different from up-scalers on winning cells:

- **Up-scalers (CB57 Thu-NY 1.3×):** "this cell wins consistently across years; boosting captures more of the existing edge." Yearly extra-pnl is consistently positive when cell is consistently winning. Codified Rule 2 fits this case.
- **Down-scalers (CB59 BCDExit Greed 0.7×):** "this cell loses money in most years; cutting preserves capital." Yearly extra-pnl varies (positive in losing years, negative in winning years). Codified Rule 2 doesn't fit.
- **Continuous scalers (CB65 vol-targeting):** "scale by realized vol; structurally avoids worst days." Yearly extra-pnl varies by regime mix. Codified Rule 2 doesn't fit.

A complete methodology would have separate Rule 2 implementations per scaler type:
- Up-scaler Rule 2: ≥4/6 yrs positive extra-pnl AND no single year >60% of cumulative (current codification).
- Down-scaler Rule 2: ≥4/6 yrs the cell was net negative AND ≥8 trades AND avg-pnl meaningfully negative (CB59's de-facto rule, never codified).
- Continuous scaler Rule 2: ≥4/6 yrs treatment_total > baseline_total (Candidate A) OR Rule 1 amp ratio cleanly < 1.0 (structural-only check).

## Recommendation (NOT adopting unilaterally — flagging for user decision)

Three options:

**(1) Codify the three Rule 2 variants** with a "scaler-type tag" per proposal. Most rigorous but adds methodology complexity.

**(2) Keep Rule 2 as-is and reclassify CB59 SHELF.** Maintains a single rule. Costs the 3 per-strategy FNG cells (small magnitude anyway, +1.2%).

**(3) Build a fresh "structural-only" gauntlet** for cases where Rule 2 doesn't fit. Use Rule 1 (amplification structural check) + Rule 3 (Pareto delta) + a custom robustness test per proposal type. CB65 vol-targeting would be the test case.

## CB58/CB61/CB63/CB64 verdicts unchanged

The retro-validation confirmed CB58 (calendar artifact) is correctly killed by Rule 2 under all three formulations. CB61 (redundant cell), CB63 (cell-size), and CB64 (cell-size) were never failing on Rule 2; their failures came from other rules and remain intact.

## Decision

**Refinement adopted:** NONE.
**CB65 status:** SHELFed.
**Methodology gap:** STILL OPEN and now better-characterized (down-scalers vs continuous scalers vs up-scalers each need different Rule 2 formulations).
**Action item:** revisit CB59's three per-strategy FNG scalers — they don't actually pass the codified rules. Either re-codify Rule 2 with scaler-type variants, or reclassify CB59 as SHELF.
