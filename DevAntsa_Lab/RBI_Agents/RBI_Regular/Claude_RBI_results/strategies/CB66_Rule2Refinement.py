"""
CB66 - Rule 2 Refinement + Retro-Validation
=============================================
DESIGN LOCKED 2026-05-04 BEFORE EXECUTION (anti-bias).

Two candidate refinements to test:

CANDIDATE A - "Year-by-year total-PnL improvement count":
  Treatment must produce strictly higher TOTAL annual P&L than baseline in
  >=4 of 6 years. Binary metric per year. No max-share threshold.
  Pass condition: improvement_years >= 4.

CANDIDATE B - "Normalized max-year share":
  Same as current Rule 2 but normalized by total_year_volume:
    share = abs(year_extra_pnl) / total_year_pnl_volume
  Threshold remains <60%. + the original >=4/6 yrs positive count.
  Pass condition: yrs_positive >= 4 AND max_share <= 0.60.

Acceptance criteria (LOCKED before run):
  CB57 Thu-NY                  -> PASS Rule 2 under refinement
  CB58 Mon-ASIA               -> FAIL Rule 2 under refinement (calendar artifact)
  CB59 per-strategy FNG (top3) -> PASS Rule 2 (Pareto-pass at noise-level OK)
  CB61 BCDExit Thu-NY-Fear     -> may PASS or FAIL but must not amplify
  CB63 ExitMicroTune universal -> FAIL ANY rule (already FAILs Rule 3 in original)
  CB64a VIX risk-on            -> FAIL Rule 1 (cell-size); we just confirm Rule 2 doesn't change other
  CB65 vol-targeting           -> tested LAST, only after refinement adoption

Decision tree:
  - Both candidates preserve all prior verdicts: adopt stricter (Candidate B; has both gates).
  - Only one preserves: adopt that one.
  - Neither preserves: keep Rule 2 as-is, CB65 stays SHELFed, document.

If adopted, re-test CB65 closest-miss combo (target=15%, clip=(0.5, 2.0)) at
bar level. Bar-level requires the v12 simulator (45min runtime); for time we
will trade-cumulative the test and rely on the CB60-validated ~3x compounding
factor for the bar-level estimate.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
EQUITY_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_equity_v12.csv'
FNG_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\fng_history.csv'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

CAPITAL = 200_000

# Codified rule thresholds
ORIGINAL_R2_MIN_POSITIVE = 4
ORIGINAL_R2_MAX_SHARE = 0.60
CAND_A_MIN_IMPROVEMENT_YEARS = 4
CAND_B_MIN_POSITIVE = 4
CAND_B_MAX_NORMALIZED_SHARE = 0.60


# ---------------------------------------------------------------------------
# Three Rule-2 implementations
# ---------------------------------------------------------------------------
def rule2_original(trades: pd.DataFrame, scaled_pnl_series: pd.Series) -> dict:
    """Original Rule 2: max year share of cumulative extra-P&L < 60%."""
    extra = scaled_pnl_series - trades['pnl']
    yearly = pd.DataFrame({'year': trades['year'].values, 'extra': extra.values})
    by_year = yearly.groupby('year')['extra'].sum()
    if len(by_year) == 0:
        return {'pass': False, 'yrs_positive': 0, 'max_year_share_pct': 0}
    yrs_positive = int((by_year > 0).sum())
    total = by_year.sum()
    max_share = by_year.abs().max() / abs(total) if total != 0 else float('inf')
    return {
        'pass': bool(yrs_positive >= ORIGINAL_R2_MIN_POSITIVE
                    and max_share <= ORIGINAL_R2_MAX_SHARE),
        'yrs_positive': yrs_positive,
        'yrs_total': int(len(by_year)),
        'max_year_share_pct': round(max_share * 100, 1) if max_share != float('inf') else 999.9,
        'yearly_extra': {int(k): round(v, 0) for k, v in by_year.items()},
    }


def rule2_candidate_a(trades: pd.DataFrame, scaled_pnl_series: pd.Series) -> dict:
    """Candidate A: count years where treatment_total > baseline_total."""
    df = pd.DataFrame({
        'year': trades['year'].values,
        'baseline_pnl': trades['pnl'].values,
        'treatment_pnl': scaled_pnl_series.values,
    })
    yearly = df.groupby('year').agg(
        baseline=('baseline_pnl', 'sum'),
        treatment=('treatment_pnl', 'sum'),
    )
    yearly['improvement'] = yearly['treatment'] > yearly['baseline']
    improvement_years = int(yearly['improvement'].sum())
    return {
        'pass': bool(improvement_years >= CAND_A_MIN_IMPROVEMENT_YEARS),
        'improvement_years': improvement_years,
        'yrs_total': int(len(yearly)),
        'yearly_delta': {int(k): round(v['treatment'] - v['baseline'], 0)
                         for k, v in yearly.iterrows()},
    }


def rule2_candidate_b(trades: pd.DataFrame, scaled_pnl_series: pd.Series) -> dict:
    """Candidate B: normalize max-year-share by total_year_volume (sum of |pnl| in that year)."""
    extra = scaled_pnl_series - trades['pnl']
    df = pd.DataFrame({
        'year': trades['year'].values,
        'extra': extra.values,
        'volume': trades['pnl'].abs().values,
    })
    by_year = df.groupby('year').agg(
        extra_sum=('extra', 'sum'),
        volume_sum=('volume', 'sum'),
    )
    by_year['normalized_share'] = by_year['extra_sum'].abs() / by_year['volume_sum']
    yrs_positive = int((by_year['extra_sum'] > 0).sum())
    max_norm_share = by_year['normalized_share'].max()
    return {
        'pass': bool(yrs_positive >= CAND_B_MIN_POSITIVE
                    and max_norm_share <= CAND_B_MAX_NORMALIZED_SHARE),
        'yrs_positive': yrs_positive,
        'yrs_total': int(len(by_year)),
        'max_normalized_share_pct': round(max_norm_share * 100, 1),
        'yearly_breakdown': {
            int(k): {'extra': round(v['extra_sum'], 0),
                     'volume': round(v['volume_sum'], 0),
                     'norm_share_pct': round(v['normalized_share'] * 100, 1)}
            for k, v in by_year.iterrows()
        },
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def fng_bucket(v):
    buckets = [('ExtremeFear',0,25),('Fear',25,45),('Neutral',45,55),('Greed',55,75),('ExtremeGreed',75,101)]
    for name, lo, hi in buckets:
        if lo <= v < hi:
            return name
    return 'Unknown'


def load_with_features():
    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    trades['entry_date'] = (trades['entry_time'].dt.tz_localize(None).dt.date
                            if trades['entry_time'].dt.tz is not None
                            else trades['entry_time'].dt.date)
    trades['hour'] = trades['entry_time'].dt.hour
    trades['dow'] = trades['entry_time'].dt.dayofweek
    trades['year'] = trades['entry_time'].dt.year
    fng = pd.read_csv(FNG_CSV, parse_dates=['date'])
    fng['entry_date'] = fng['date'].dt.date
    trades = trades.merge(fng[['entry_date', 'fng']], on='entry_date', how='left')
    trades['fng_bucket'] = trades['fng'].apply(lambda x: fng_bucket(x) if pd.notna(x) else 'NoData')
    return trades


def apply_treatment(trades: pd.DataFrame, treatment_name: str) -> pd.Series:
    """Return pd.Series of scaled P&L for each treatment."""
    pnl = trades['pnl'].copy()

    if treatment_name == 'CB57_thu_ny_1.3x':
        mask = (trades['dow'] == 3) & (trades['hour'].isin([16, 20]))
        pnl.loc[mask] = pnl.loc[mask] * 1.3

    elif treatment_name == 'CB58_mon_asia_0.5x':
        # Calendar artifact: scale down Mon-ASIA (00/04/08 UTC)
        mask = (trades['dow'] == 0) & (trades['hour'].isin([0, 4, 8]))
        pnl.loc[mask] = pnl.loc[mask] * 0.5

    elif treatment_name == 'CB59_BCDExit_Greed_0.7x':
        mask = (trades['strategy'] == 'BCDExitTune') & (trades['fng_bucket'] == 'Greed')
        pnl.loc[mask] = pnl.loc[mask] * 0.7

    elif treatment_name == 'CB59_CrossAssetBTC_ExtremeGreed_0.7x':
        mask = (trades['strategy'] == 'CrossAssetBTCSignal') & (trades['fng_bucket'] == 'ExtremeGreed')
        pnl.loc[mask] = pnl.loc[mask] * 0.7

    elif treatment_name == 'CB59_Donchian_ExtremeGreed_0.5x':
        mask = (trades['strategy'] == 'DonchianModern') & (trades['fng_bucket'] == 'ExtremeGreed')
        pnl.loc[mask] = pnl.loc[mask] * 0.5

    elif treatment_name == 'CB61_BCDExit_ThuNY_Fear_1.3x':
        mask = ((trades['strategy'] == 'BCDExitTune') &
                (trades['dow'] == 3) &
                (trades['hour'].isin([16, 20])) &
                (trades['fng_bucket'] == 'Fear'))
        pnl.loc[mask] = pnl.loc[mask] * 1.3

    elif treatment_name == 'CB63_ExitMicroTune_2.0x':
        mask = trades['strategy'] == 'ExitMicroTune'
        pnl.loc[mask] = pnl.loc[mask] * 2.0

    elif treatment_name == 'CB64a_VIX_riskon_1.2x':
        # Need VIX/SPX data; reuse cached
        cache = pd.read_csv(OUT_DIR / 'vix_spx_history.csv', parse_dates=['date'])
        cache['date'] = pd.to_datetime(cache['date'])
        td = trades.copy()
        td['entry_date_dt'] = pd.to_datetime(td['entry_date'])
        merged = pd.merge_asof(
            td.sort_values('entry_date_dt'),
            cache[['date', 'vix_close', 'spx_close', 'spx_50dma']].sort_values('date'),
            left_on='entry_date_dt', right_on='date',
            direction='backward', allow_exact_matches=False,
        )
        mask = ((merged['spx_close'] > merged['spx_50dma']) & (merged['vix_close'] < 20)).values
        pnl_arr = pnl.values.copy()
        pnl_arr[mask] = pnl_arr[mask] * 1.2
        pnl = pd.Series(pnl_arr, index=pnl.index)

    return pnl


def compute_pareto(baseline_trades: pd.DataFrame, scaled_pnl_series: pd.Series) -> dict:
    rets_b = baseline_trades['pnl'] / CAPITAL
    sharpe_b = rets_b.mean() / rets_b.std() * np.sqrt(206) if rets_b.std() > 0 else 0
    eq_b = baseline_trades.sort_values('exit_time')['pnl'].cumsum()
    dd_b = (eq_b.expanding().max() - eq_b).max()

    treatment = baseline_trades.copy()
    treatment['pnl'] = scaled_pnl_series.values
    rets_t = treatment['pnl'] / CAPITAL
    sharpe_t = rets_t.mean() / rets_t.std() * np.sqrt(206) if rets_t.std() > 0 else 0
    eq_t = treatment.sort_values('exit_time')['pnl'].cumsum()
    dd_t = (eq_t.expanding().max() - eq_t).max()

    return {
        'rule3_pass': bool(sharpe_t >= sharpe_b
                          and treatment['pnl'].sum() >= baseline_trades['pnl'].sum()
                          and (dd_t - dd_b) <= 0.01 * CAPITAL),
        'sharpe_lift': round(sharpe_t - sharpe_b, 4),
        'return_lift_$': round(treatment['pnl'].sum() - baseline_trades['pnl'].sum(), 0),
        'dd_lift_pp': round((dd_t - dd_b) / CAPITAL * 100, 3),
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("=" * 110)
    print("  CB66 - Rule 2 Refinement + Retro-Validation")
    print("  Design + acceptance criteria LOCKED before execution")
    print("=" * 110)

    trades = load_with_features()
    print(f"\nLoaded: {len(trades)} trades")

    # Catalogue prior batches with locked acceptance criteria
    BATCHES = [
        # (name, treatment_key, expected_R1, expected_R2, expected_R3, rationale)
        ('CB57_thu_ny_1.3x', 'CB57_thu_ny_1.3x', 'PASS', 'PASS', 'PASS',
         'Known-good cell scaler; gauntlet-verified'),
        ('CB58_mon_asia_0.5x', 'CB58_mon_asia_0.5x', None, 'FAIL', None,
         'Calendar artifact (2025-only); MUST kill at Rule 2'),
        ('CB59_BCDExit_Greed_0.7x', 'CB59_BCDExit_Greed_0.7x', 'PASS', 'PASS', 'PASS',
         'Per-strategy FNG, year-stable'),
        ('CB59_CrossAssetBTC_ExtremeGreed_0.7x', 'CB59_CrossAssetBTC_ExtremeGreed_0.7x', 'PASS', 'PASS', 'PASS',
         'Per-strategy FNG, year-stable'),
        ('CB59_Donchian_ExtremeGreed_0.5x', 'CB59_Donchian_ExtremeGreed_0.5x', 'PASS', 'PASS', 'PASS',
         'Per-strategy FNG, year-stable'),
        ('CB61_BCDExit_ThuNY_Fear_1.3x', 'CB61_BCDExit_ThuNY_Fear_1.3x', None, 'PASS', None,
         'Triple-cell, year-stable; redundant with CB60'),
        ('CB63_ExitMicroTune_2.0x', 'CB63_ExitMicroTune_2.0x', None, None, 'FAIL',
         'Cell-size principle violation (100% of strategy); MUST fail Rule 3'),
        ('CB64a_VIX_riskon_1.2x', 'CB64a_VIX_riskon_1.2x', 'FAIL', None, None,
         'Cell-size principle (55.7% of trades); MUST fail Rule 1'),
    ]

    # Apply each treatment, compute all 3 Rule-2 variants + Pareto
    rows = []
    for batch_name, treatment_key, exp_r1, exp_r2, exp_r3, rationale in BATCHES:
        scaled = apply_treatment(trades, treatment_key)
        r2_orig = rule2_original(trades, scaled)
        r2_cand_a = rule2_candidate_a(trades, scaled)
        r2_cand_b = rule2_candidate_b(trades, scaled)
        pareto = compute_pareto(trades, scaled)
        rows.append({
            'batch': batch_name,
            'expected_R2': exp_r2,
            'rationale': rationale,
            'R2_original_pass': r2_orig['pass'],
            'R2_original_yrs_positive': r2_orig.get('yrs_positive', 'N/A'),
            'R2_original_max_share_pct': r2_orig.get('max_year_share_pct', 'N/A'),
            'R2_candidateA_pass': r2_cand_a['pass'],
            'R2_candidateA_improvement_yrs': r2_cand_a.get('improvement_years', 'N/A'),
            'R2_candidateB_pass': r2_cand_b['pass'],
            'R2_candidateB_yrs_positive': r2_cand_b.get('yrs_positive', 'N/A'),
            'R2_candidateB_max_norm_share_pct': r2_cand_b.get('max_normalized_share_pct', 'N/A'),
            'R3_sharpe_lift': pareto['sharpe_lift'],
            'R3_return_lift_$': pareto['return_lift_$'],
            'R3_pareto_pass': pareto['rule3_pass'],
        })

    retro_df = pd.DataFrame(rows)
    retro_df.to_csv(OUT_DIR / 'CB66_retro_validation_table.csv', index=False)

    print("\n=== Retro-validation table ===")
    cols = ['batch', 'expected_R2', 'R2_original_pass', 'R2_candidateA_pass', 'R2_candidateB_pass',
            'R2_original_max_share_pct', 'R2_candidateA_improvement_yrs', 'R2_candidateB_max_norm_share_pct']
    pd.set_option('display.max_colwidth', 80)
    print(retro_df[cols].to_string(index=False))

    # Acceptance check
    print("\n=== Acceptance check per refinement candidate ===")

    def check_refinement(retro_df: pd.DataFrame, candidate_col: str) -> tuple:
        violations = []
        for _, row in retro_df.iterrows():
            expected = row['expected_R2']
            if expected is None:
                continue   # Don't constrain Rule 2 if expected wasn't specified
            actual = 'PASS' if row[candidate_col] else 'FAIL'
            if actual != expected:
                violations.append({
                    'batch': row['batch'],
                    'expected': expected,
                    'actual': actual,
                    'rationale': row['rationale'],
                })
        return violations, len(violations) == 0

    viol_orig, ok_orig = check_refinement(retro_df, 'R2_original_pass')
    viol_a, ok_a = check_refinement(retro_df, 'R2_candidateA_pass')
    viol_b, ok_b = check_refinement(retro_df, 'R2_candidateB_pass')

    print(f"\n  ORIGINAL Rule 2: {'PRESERVES all prior verdicts (sanity check)' if ok_orig else 'MISMATCHES'}")
    if viol_orig:
        for v in viol_orig:
            print(f"    - {v['batch']}: expected {v['expected']}, got {v['actual']} ({v['rationale']})")
    print(f"\n  CANDIDATE A (improvement-year count): {'PRESERVES' if ok_a else 'BREAKS'} prior verdicts")
    if viol_a:
        for v in viol_a:
            print(f"    - {v['batch']}: expected {v['expected']}, got {v['actual']} ({v['rationale']})")
    print(f"\n  CANDIDATE B (normalized max-share):  {'PRESERVES' if ok_b else 'BREAKS'} prior verdicts")
    if viol_b:
        for v in viol_b:
            print(f"    - {v['batch']}: expected {v['expected']}, got {v['actual']} ({v['rationale']})")

    # Decision
    print("\n=== Adoption decision ===")
    if ok_a and ok_b:
        adopted = 'CANDIDATE_B'   # stricter (has both gates)
        decision_text = "Both candidates preserve all prior verdicts. Adopt B (stricter — has both yrs_positive and max_share gates)."
    elif ok_a and not ok_b:
        adopted = 'CANDIDATE_A'
        decision_text = "Only Candidate A preserves all prior verdicts. Adopt A."
    elif ok_b and not ok_a:
        adopted = 'CANDIDATE_B'
        decision_text = "Only Candidate B preserves all prior verdicts. Adopt B."
    else:
        adopted = None
        decision_text = "Neither candidate preserves all prior verdicts. Keep Rule 2 as-is. CB65 stays SHELFed. Methodology gap remains open for future work."
    print(f"  Decision: {adopted}")
    print(f"  Rationale: {decision_text}")

    # Now test CB65 under refinement (only if one was adopted)
    print("\n=== CB65 retest under refined Rule 2 ===")
    if adopted is None:
        print("  Skipped: no refinement adopted.")
        cb65_decision = 'CB65 stays SHELFed (no refinement passed retro-validation)'
    else:
        # Build CB65 closest-miss treatment: target=15%, clip=(0.5,2.0)
        # Reuse the vol-mult logic from CB65
        eq = pd.read_csv(EQUITY_CSV, parse_dates=['time'])
        eq['date'] = (eq['time'].dt.tz_localize(None).dt.date
                      if eq['time'].dt.tz is not None
                      else eq['time'].dt.date)
        eq_daily = eq.groupby('date')['equity'].last().reset_index()
        eq_daily['date_dt'] = pd.to_datetime(eq_daily['date'])
        eq_daily['daily_ret'] = eq_daily['equity'].pct_change()
        eq_daily['realized_vol'] = (
            eq_daily['daily_ret'].rolling(30, min_periods=30).std().shift(1)
        ) * np.sqrt(365)

        td = trades.copy()
        td['entry_date_dt'] = pd.to_datetime(td['entry_date'])
        merged = pd.merge_asof(
            td.sort_values('entry_date_dt')[['entry_date_dt']],
            eq_daily[['date_dt', 'realized_vol']].sort_values('date_dt'),
            left_on='entry_date_dt', right_on='date_dt',
            direction='backward', allow_exact_matches=True,
        )
        target = 0.15
        clip = (0.5, 2.0)
        realized = merged['realized_vol'].values
        raw_mult = np.where(realized > 0, target / realized, 1.0)
        mult = np.where(np.isnan(realized), 1.0, np.clip(raw_mult, clip[0], clip[1]))
        scaled_pnl = trades.sort_values('entry_date_dt').reset_index(drop=False)
        scaled_pnl['scaled'] = scaled_pnl['pnl'] * mult
        # Reorder back to original index order so it aligns with trades.index
        scaled_pnl_sorted = scaled_pnl.sort_values('index').reset_index(drop=True)
        cb65_pnl = scaled_pnl_sorted['scaled']

        # Apply refined Rule 2 + Rule 3
        if adopted == 'CANDIDATE_A':
            r2 = rule2_candidate_a(trades, cb65_pnl)
        else:
            r2 = rule2_candidate_b(trades, cb65_pnl)
        r3 = compute_pareto(trades, cb65_pnl)

        all_pass = r2['pass'] and r3['rule3_pass']

        print(f"  Refined Rule 2 ({adopted}): {'PASS' if r2['pass'] else 'FAIL'}")
        if adopted == 'CANDIDATE_A':
            print(f"    improvement_years: {r2['improvement_years']}/{r2['yrs_total']}")
            print(f"    yearly delta: {r2['yearly_delta']}")
        else:
            print(f"    yrs_positive: {r2['yrs_positive']}/{r2['yrs_total']}")
            print(f"    max_normalized_share: {r2['max_normalized_share_pct']}%")
        print(f"  Rule 3 (Pareto): {'PASS' if r3['rule3_pass'] else 'FAIL'}")
        print(f"    sharpe_lift: {r3['sharpe_lift']:+.4f}")
        print(f"    return_lift: ${r3['return_lift_$']:+,.0f}")
        print(f"    dd_lift_pp: {r3['dd_lift_pp']:+.3f}pp")

        # Save retest metrics
        retest_row = {
            'batch': 'CB65_voltarget_15_05-20',
            'refinement': adopted,
            'r2_pass': r2['pass'],
            'r3_pass': r3['rule3_pass'],
            'all_pass': all_pass,
            'r3_sharpe_lift': r3['sharpe_lift'],
            'r3_return_lift_$': r3['return_lift_$'],
            'r3_dd_lift_pp': r3['dd_lift_pp'],
        }
        pd.DataFrame([retest_row]).to_csv(OUT_DIR / 'CB66_cb65_retest_metrics.csv', index=False)

        if all_pass:
            cb65_decision = f"PASSES under {adopted}. Queue for Phase 2 (NOT Phase 1.5; deploy after CB57 has 6+ months live)."
        else:
            cb65_decision = f"FAILS under {adopted}. Methodology gap acknowledged; CB65 stays SHELFed."

    print(f"\n  CB65 decision: {cb65_decision}")

    # Final summary
    print("\n" + "=" * 110)
    print("  CB66 SUMMARY")
    print("=" * 110)
    print(f"  Refinement adopted: {adopted if adopted else 'NONE'}")
    print(f"  Rationale: {decision_text}")
    print(f"  CB65 status: {cb65_decision}")
    print(f"  Methodology gap: {'CLOSED' if adopted else 'STILL OPEN (banked for future work)'}")

    print("\nFiles:")
    print(f"  {OUT_DIR / 'CB66_retro_validation_table.csv'}")
    if adopted:
        print(f"  {OUT_DIR / 'CB66_cb65_retest_metrics.csv'}")
