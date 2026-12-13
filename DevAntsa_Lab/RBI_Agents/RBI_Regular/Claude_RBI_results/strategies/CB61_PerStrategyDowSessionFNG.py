"""
CB61 - Per-Strategy DoW x Session x FNG Triple Decomposition (Phase 2 R&D)
============================================================================
Built on the codified v13 gauntlet rules (feedback_v13_gauntlet_rule.md, 2026-05-04):

  Rule 1 - Edge concentration test (PRE-FLIGHT):
    Worst-DD bars must NOT concentrate inside the proposed boost cell.
    If >20% of bottom-5% daily returns sit in the cell -> abandon.

  Rule 2 - Year-stability gate:
    Cell must be net positive in >=4 of 6 years AND no single year >60% of total.

  Rule 3 - Pareto-delta only:
    Treatment vs CB60 stacked baseline on trade-cumulative simulator.
    Sharpe >= base, Return >= base, DD within 1pp of base. NO absolute CFT thresholds.

Target strategies: PanicSweepOpt, BCDExitTune, ExitMicroTune (top 3 from CB57 Thu-NY decomp).

Method:
  1. Load v12 trades + FNG history + portfolio equity curve.
  2. For each target strategy, build all (DoW, session, FNG-bucket) cells.
  3. Apply Rule 1 (edge concentration test) using portfolio equity-curve worst-DD bars.
  4. Apply Rule 2 (year stability).
  5. Apply Rule 3 (per-strategy 1.3x scaler simulation, trade-cumulative).
  6. Stack survivors and combine with CB60 portfolio-wide Thu-NY 1.3x.
  7. Report combined delta vs CB60-only.

Outputs: CB61_strategy_cell_matrix.csv, CB61_survivors.csv, CB61_stacked_simulation.csv
"""
import pandas as pd
import numpy as np
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
EQUITY_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_equity_v12.csv'
FNG_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\fng_history.csv'

TARGET_STRATEGIES = ['PanicSweepOpt', 'BCDExitTune', 'ExitMicroTune']

DOW_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
HOUR_TO_SESSION = {0: 'ASIA', 4: 'ASIA', 8: 'ASIA', 12: 'EU', 16: 'NY', 20: 'NY'}
FNG_BUCKETS = [
    ('ExtremeFear', 0, 25),
    ('Fear',        25, 45),
    ('Neutral',     45, 55),
    ('Greed',       55, 75),
    ('ExtremeGreed',75, 101),
]

CONCENTRATION_BOTTOM_PCT = 0.05    # Rule 1: bottom 5% DD days
CONCENTRATION_THRESHOLD = 0.20      # Rule 1: >20% in cell -> abandon
YEAR_STABILITY_MIN_POSITIVE = 4     # Rule 2: >=4 of 6 yrs positive
YEAR_STABILITY_MAX_SINGLE_YEAR_SHARE = 0.60  # Rule 2
SCALER_MULT = 1.3                   # Rule 3: per-strategy 1.3x scaler
DD_TOLERANCE_PP = 1.0               # Rule 3: DD within 1pp


# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------
def fng_bucket(v):
    for name, lo, hi in FNG_BUCKETS:
        if lo <= v < hi:
            return name
    return 'Unknown'


def load():
    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    trades['entry_date'] = (trades['entry_time'].dt.tz_localize(None).dt.date
                            if trades['entry_time'].dt.tz is not None
                            else trades['entry_time'].dt.date)
    trades['hour'] = trades['entry_time'].dt.hour
    trades['session'] = trades['hour'].apply(lambda h: HOUR_TO_SESSION.get(int(h), 'OTHER'))
    trades['dow_idx'] = trades['entry_time'].dt.dayofweek
    trades['dow'] = trades['dow_idx'].map(lambda i: DOW_NAMES[i])
    trades['year'] = trades['entry_time'].dt.year
    trades['is_win'] = trades['pnl'] > 0

    fng = pd.read_csv(FNG_CSV, parse_dates=['date'])
    fng['entry_date'] = fng['date'].dt.date
    fng = fng[['entry_date', 'fng']]
    trades = trades.merge(fng, on='entry_date', how='left')
    trades['fng_bucket'] = trades['fng'].apply(lambda x: fng_bucket(x) if pd.notna(x) else 'NoData')
    trades = trades[trades['fng_bucket'] != 'NoData'].copy()

    eq = pd.read_csv(EQUITY_CSV, parse_dates=['time'])
    eq['date'] = (eq['time'].dt.tz_localize(None).dt.date
                  if eq['time'].dt.tz is not None
                  else eq['time'].dt.date)
    eq_daily = eq.groupby('date')['equity'].last().reset_index()
    eq_daily['daily_ret'] = eq_daily['equity'].pct_change()

    return trades, eq_daily


# ---------------------------------------------------------------------------
# Rule 1 - Edge concentration test
# ---------------------------------------------------------------------------
def edge_concentration_test(trades_strat: pd.DataFrame, cell: dict, eq_daily: pd.DataFrame) -> dict:
    """For a given (strategy, dow, session, fng_bucket) cell, check whether the
    portfolio's worst daily-return days are concentrated inside the cell.

    Concentration here = fraction of worst-bottom-5% DD days that have ANY trade
    on the strategy entering on that day's matching cell.

    Returns dict with 'pass' bool + diagnostics.
    """
    n_days = len(eq_daily.dropna(subset=['daily_ret']))
    bottom_n = max(1, int(n_days * CONCENTRATION_BOTTOM_PCT))
    worst_days = eq_daily.dropna(subset=['daily_ret']).nsmallest(bottom_n, 'daily_ret')
    worst_dates = set(worst_days['date'].tolist())

    cell_trades = trades_strat[
        (trades_strat['dow'] == cell['dow']) &
        (trades_strat['session'] == cell['session']) &
        (trades_strat['fng_bucket'] == cell['fng_bucket'])
    ]
    cell_dates = set(cell_trades['entry_date'].tolist())
    overlap = worst_dates & cell_dates
    n_overlap = len(overlap)
    concentration = n_overlap / bottom_n if bottom_n > 0 else 0

    return {
        'rule1_pass': concentration <= CONCENTRATION_THRESHOLD,
        'rule1_concentration_pct': round(concentration * 100, 1),
        'rule1_overlap_days': n_overlap,
        'rule1_total_worst_days': bottom_n,
    }


# ---------------------------------------------------------------------------
# Rule 2 - Year stability
# ---------------------------------------------------------------------------
def year_stability_test(cell_trades: pd.DataFrame) -> dict:
    yearly = cell_trades.groupby('year')['pnl'].sum()
    if len(yearly) == 0:
        return {'rule2_pass': False, 'rule2_yrs_positive': 0, 'rule2_yrs_total': 0,
                'rule2_max_year_share': 0.0}
    yrs_positive = int((yearly > 0).sum())
    yrs_total = int(len(yearly))
    total = yearly.sum()
    if total > 0:
        max_share = yearly.abs().max() / abs(total)
    else:
        max_share = float('inf')
    pass_year_count = yrs_positive >= YEAR_STABILITY_MIN_POSITIVE
    pass_year_share = max_share <= YEAR_STABILITY_MAX_SINGLE_YEAR_SHARE
    return {
        'rule2_pass': bool(pass_year_count and pass_year_share),
        'rule2_yrs_positive': yrs_positive,
        'rule2_yrs_total': yrs_total,
        'rule2_max_year_share': round(max_share * 100, 1) if max_share != float('inf') else 999.9,
    }


# ---------------------------------------------------------------------------
# Rule 3 - Pareto-delta (trade-cumulative simulation)
# Single-cell scaler test against CB60 baseline
# ---------------------------------------------------------------------------
def pareto_test(all_trades: pd.DataFrame, strat: str, cell: dict, capital: float = 200_000) -> dict:
    """Apply 1.3x scaler to (strategy, cell) trades. Compute Sharpe / Return / DD vs baseline."""
    rets_b = all_trades['pnl'] / capital
    sharpe_b = rets_b.mean() / rets_b.std() * np.sqrt(206) if rets_b.std() > 0 else 0
    eq_b = all_trades.sort_values('exit_time')['pnl'].cumsum()
    dd_b = (eq_b.expanding().max() - eq_b).max()
    pnl_b = all_trades['pnl'].sum()

    adj = all_trades.copy()
    mask = (
        (adj['strategy'] == strat) &
        (adj['dow'] == cell['dow']) &
        (adj['session'] == cell['session']) &
        (adj['fng_bucket'] == cell['fng_bucket'])
    )
    n_scaled = int(mask.sum())
    adj.loc[mask, 'pnl'] = adj.loc[mask, 'pnl'] * SCALER_MULT
    rets_t = adj['pnl'] / capital
    sharpe_t = rets_t.mean() / rets_t.std() * np.sqrt(206) if rets_t.std() > 0 else 0
    eq_t = adj.sort_values('exit_time')['pnl'].cumsum()
    dd_t = (eq_t.expanding().max() - eq_t).max()
    pnl_t = adj['pnl'].sum()

    sharpe_lift = sharpe_t - sharpe_b
    return_lift_pct = (pnl_t - pnl_b) / pnl_b * 100 if pnl_b != 0 else 0
    dd_lift = dd_t - dd_b
    dd_pp_change = (dd_t - dd_b) / capital * 100  # in pp of capital

    sharpe_ok = sharpe_t >= sharpe_b
    return_ok = pnl_t >= pnl_b
    dd_ok = dd_t <= (dd_b + DD_TOLERANCE_PP / 100 * capital)

    return {
        'rule3_pass': bool(sharpe_ok and return_ok and dd_ok),
        'rule3_n_scaled_trades': n_scaled,
        'rule3_sharpe_lift': round(sharpe_lift, 4),
        'rule3_return_lift_%': round(return_lift_pct, 3),
        'rule3_dd_lift_pp': round(dd_pp_change, 3),
    }


# ---------------------------------------------------------------------------
# Stacking simulation
# ---------------------------------------------------------------------------
def simulate_stacked(trades: pd.DataFrame, survivors: list, capital: float = 200_000) -> dict:
    """Apply CB60 portfolio Thu-NY 1.3x + all survivor per-strategy cell scalers
    on top, multiplicatively where they overlap.

    Returns metrics for: baseline, CB60-only, CB61-only (per-strat cells), Stacked (CB60+CB61).
    """
    # Baseline
    rets = trades['pnl'] / capital
    sharpe_baseline = rets.mean() / rets.std() * np.sqrt(206) if rets.std() > 0 else 0
    eq_baseline = trades.sort_values('exit_time')['pnl'].cumsum()
    dd_baseline = (eq_baseline.expanding().max() - eq_baseline).max()
    pnl_baseline = trades['pnl'].sum()

    def make_metrics(label, df_adj):
        rets_t = df_adj['pnl'] / capital
        sharpe_t = rets_t.mean() / rets_t.std() * np.sqrt(206) if rets_t.std() > 0 else 0
        eq_t = df_adj.sort_values('exit_time')['pnl'].cumsum()
        dd_t = (eq_t.expanding().max() - eq_t).max()
        return {
            'scenario': label,
            'total_pnl': round(df_adj['pnl'].sum(), 0),
            'pnl_lift_$': round(df_adj['pnl'].sum() - pnl_baseline, 0),
            'pnl_lift_%': round((df_adj['pnl'].sum() - pnl_baseline) / pnl_baseline * 100, 2),
            'sharpe': round(sharpe_t, 4),
            'sharpe_delta': round(sharpe_t - sharpe_baseline, 4),
            'approx_dd': round(dd_t, 0),
            'dd_lift_pp_of_capital': round((dd_t - dd_baseline) / capital * 100, 3),
        }

    rows = [make_metrics('baseline_v12', trades)]

    # CB60 only: Thu-NY (Thursday + NY-session) -> 1.3x portfolio-wide
    cb60 = trades.copy()
    cb60_mask = (cb60['dow'] == 'Thu') & (cb60['session'] == 'NY')
    cb60.loc[cb60_mask, 'pnl'] = cb60.loc[cb60_mask, 'pnl'] * SCALER_MULT
    rows.append(make_metrics('CB60_only_thu_ny_1.3x', cb60))

    # CB61 only: per-strategy survivor cells, 1.3x on each
    cb61 = trades.copy()
    for s in survivors:
        m = (
            (cb61['strategy'] == s['strategy']) &
            (cb61['dow'] == s['dow']) &
            (cb61['session'] == s['session']) &
            (cb61['fng_bucket'] == s['fng_bucket'])
        )
        cb61.loc[m, 'pnl'] = cb61.loc[m, 'pnl'] * SCALER_MULT
    rows.append(make_metrics(f'CB61_only_{len(survivors)}_cells_1.3x', cb61))

    # STACKED: CB60 + CB61 multiplicatively
    stacked = trades.copy()
    stacked['cb60_factor'] = 1.0
    stacked['cb61_factor'] = 1.0
    stacked.loc[(stacked['dow'] == 'Thu') & (stacked['session'] == 'NY'), 'cb60_factor'] = SCALER_MULT
    for s in survivors:
        m = (
            (stacked['strategy'] == s['strategy']) &
            (stacked['dow'] == s['dow']) &
            (stacked['session'] == s['session']) &
            (stacked['fng_bucket'] == s['fng_bucket'])
        )
        stacked.loc[m, 'cb61_factor'] = stacked.loc[m, 'cb61_factor'] * SCALER_MULT
    stacked['pnl_orig'] = stacked['pnl']
    stacked['pnl'] = stacked['pnl_orig'] * stacked['cb60_factor'] * stacked['cb61_factor']
    rows.append(make_metrics(f'STACKED_CB60_x_CB61_{len(survivors)}', stacked))

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("=" * 100)
    print("  CB61 - Per-Strategy DoW x Session x FNG Triple Decomposition")
    print(f"  Targets: {TARGET_STRATEGIES}")
    print(f"  Gauntlet: Rule 1 (concentration<={CONCENTRATION_THRESHOLD*100:.0f}%) "
          f"-> Rule 2 (>={YEAR_STABILITY_MIN_POSITIVE}/6 yrs+, max-yr<{YEAR_STABILITY_MAX_SINGLE_YEAR_SHARE*100:.0f}%) "
          f"-> Rule 3 (Pareto delta, 1pp DD)")
    print("=" * 100)

    trades, eq_daily = load()
    print(f"\nLoaded: {len(trades)} trades, {len(eq_daily)} equity-curve days")

    # Build cell matrix per target strategy
    matrix_rows = []
    for strat in TARGET_STRATEGIES:
        ts = trades[trades['strategy'] == strat]
        if len(ts) == 0:
            continue
        for dow in DOW_NAMES:
            for sess in ['ASIA', 'EU', 'NY']:
                for bucket_name, _, _ in FNG_BUCKETS:
                    cell_trades = ts[
                        (ts['dow'] == dow) &
                        (ts['session'] == sess) &
                        (ts['fng_bucket'] == bucket_name)
                    ]
                    if len(cell_trades) < 5:  # min sample
                        continue
                    matrix_rows.append({
                        'strategy': strat,
                        'dow': dow,
                        'session': sess,
                        'fng_bucket': bucket_name,
                        'n': len(cell_trades),
                        'total_pnl': round(cell_trades['pnl'].sum(), 0),
                        'avg_pnl': round(cell_trades['pnl'].mean(), 0),
                        'wr': round(cell_trades['is_win'].mean() * 100, 1),
                    })
    matrix_df = pd.DataFrame(matrix_rows)
    out_dir = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')
    matrix_df.to_csv(out_dir / 'CB61_strategy_cell_matrix.csv', index=False)
    print(f"\n=== 1. Strategy x cell matrix ({len(matrix_df)} cells with n>=5) ===")
    # Top 20 by total PnL per strategy
    for strat in TARGET_STRATEGIES:
        sub = matrix_df[matrix_df['strategy'] == strat].sort_values('total_pnl', ascending=False).head(10)
        print(f"\n  {strat} top 10 cells by total PnL:")
        print(sub.to_string(index=False))

    # Filter: positive-PnL cells only (we're looking for BOOST candidates)
    boost_candidates = matrix_df[matrix_df['total_pnl'] > 0].copy()
    print(f"\n=== 2. Positive-PnL boost candidates: {len(boost_candidates)} cells ===")

    # Apply gauntlet rules
    print("\n=== 3. Applying gauntlet rules in order ===")
    survivors = []
    rejected = []
    for _, row in boost_candidates.iterrows():
        cell = {
            'dow': row['dow'],
            'session': row['session'],
            'fng_bucket': row['fng_bucket'],
        }
        strat = row['strategy']
        ts = trades[trades['strategy'] == strat]

        # Rule 1
        r1 = edge_concentration_test(ts, cell, eq_daily)
        if not r1['rule1_pass']:
            rejected.append({**row.to_dict(), **r1, 'rejected_at': 'Rule1_concentration'})
            continue

        # Rule 2
        cell_trades = ts[
            (ts['dow'] == cell['dow']) &
            (ts['session'] == cell['session']) &
            (ts['fng_bucket'] == cell['fng_bucket'])
        ]
        r2 = year_stability_test(cell_trades)
        if not r2['rule2_pass']:
            rejected.append({**row.to_dict(), **r1, **r2, 'rejected_at': 'Rule2_year_stability'})
            continue

        # Rule 3
        r3 = pareto_test(trades, strat, cell)
        if not r3['rule3_pass']:
            rejected.append({**row.to_dict(), **r1, **r2, **r3, 'rejected_at': 'Rule3_pareto'})
            continue

        survivors.append({**row.to_dict(), **r1, **r2, **r3})

    survivors_df = pd.DataFrame(survivors)
    rejected_df = pd.DataFrame(rejected)
    survivors_df.to_csv(out_dir / 'CB61_survivors.csv', index=False)
    rejected_df.to_csv(out_dir / 'CB61_rejected.csv', index=False)

    print(f"\n  Survivors: {len(survivors_df)} of {len(boost_candidates)} boost candidates")
    print(f"  Rejected:  {len(rejected_df)}")
    if len(rejected_df) > 0:
        rej_breakdown = rejected_df['rejected_at'].value_counts()
        print("  Breakdown:")
        for stage, cnt in rej_breakdown.items():
            print(f"    {stage}: {cnt}")

    if len(survivors_df) > 0:
        print(f"\n=== 4. Survivors detail ===")
        survivor_cols = ['strategy', 'dow', 'session', 'fng_bucket', 'n', 'total_pnl', 'avg_pnl', 'wr',
                         'rule1_concentration_pct', 'rule2_yrs_positive', 'rule2_max_year_share',
                         'rule3_sharpe_lift', 'rule3_return_lift_%', 'rule3_dd_lift_pp']
        print(survivors_df[survivor_cols].to_string(index=False))

    # Stacking simulation
    print(f"\n=== 5. Stacking simulation: CB60 + CB61 survivors ===")
    survivors_list = survivors_df.to_dict('records') if len(survivors_df) > 0 else []
    stacked_df = simulate_stacked(trades, survivors_list)
    stacked_df.to_csv(out_dir / 'CB61_stacked_simulation.csv', index=False)
    print(stacked_df.to_string(index=False))

    # Verdict
    print(f"\n" + "=" * 100)
    print("  CB61 VERDICT")
    print("=" * 100)
    if len(survivors_df) == 0:
        print("  No cells survived all 3 gauntlet rules.")
        print("  -> CB61 surfaces NO additional per-strategy scalers beyond CB60's portfolio-wide Thu-NY.")
        print("  -> Recommendation: SHELF this batch. Move to CB62/CB63.")
    else:
        cb60_only = stacked_df[stacked_df['scenario'].str.startswith('CB60_only')].iloc[0]
        stacked = stacked_df[stacked_df['scenario'].str.startswith('STACKED')].iloc[0]
        incremental_return = stacked['pnl_lift_%'] - cb60_only['pnl_lift_%']
        incremental_sharpe = stacked['sharpe_delta'] - cb60_only['sharpe_delta']
        incremental_dd = stacked['dd_lift_pp_of_capital'] - cb60_only['dd_lift_pp_of_capital']
        print(f"  {len(survivors_df)} cell(s) survived all 3 gauntlet rules.")
        print(f"  Incremental over CB60-only:")
        print(f"    Return:  {incremental_return:+.2f}pp ({stacked['pnl_lift_%']:+.2f}pp stacked vs {cb60_only['pnl_lift_%']:+.2f}pp CB60-only)")
        print(f"    Sharpe:  {incremental_sharpe:+.4f}")
        print(f"    DD:      {incremental_dd:+.3f}pp of capital")
        if incremental_return > 2 and incremental_dd < 1.0:
            print("  -> DEPLOY-WORTHY. Stack on top of CB60 in Phase 1.5 OR Phase 2.")
        elif incremental_return > 0.5:
            print("  -> MARGINAL. Consider Phase 2 stacking. Phase 1.5 too risky for this magnitude.")
        else:
            print("  -> NOISE-LEVEL. Shelf.")
    print(f"\nFiles written:")
    print(f"  {out_dir / 'CB61_strategy_cell_matrix.csv'}")
    print(f"  {out_dir / 'CB61_survivors.csv'}")
    print(f"  {out_dir / 'CB61_rejected.csv'}")
    print(f"  {out_dir / 'CB61_stacked_simulation.csv'}")
