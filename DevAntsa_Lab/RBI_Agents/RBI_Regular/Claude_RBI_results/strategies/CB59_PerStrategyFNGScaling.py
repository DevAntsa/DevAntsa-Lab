"""
CB59 - Per-Strategy FNG Sensitivity Analysis (Phase 2 R&D angle)
CB58 sub-finding: PanicSweepOpt + Ehlers + CrossAssetBTC suffered in 2025 (FNG-low
period), while ExitMicroTune was net-positive. This suggests per-strategy FNG
sensitivity is real — and a smarter scaler than portfolio-wide FNG (Cat C #5).

Goal: build per-strategy FNG response curves and compute optimal per-strategy
scaler matrix. Phase 1 = reference-only output, no live deploy.

Method:
  1. Join 1,008 v12 trades with daily FNG history (2018-present).
  2. Bucket by FNG: ExtremeFear<25, Fear 25-45, Neutral 45-55, Greed 55-75, ExtremeGreed>75.
  3. Per-strategy x FNG-bucket P&L matrix.
  4. Per-strategy "FNG-sensitivity score" = relative WR/avg-PnL across buckets.
  5. Recommend per-strategy scaler (only for strategies with stable cross-year drag).
  6. Simulate combined per-strategy scalers vs portfolio-wide FNG scaler (Cat C #5).
"""
import pandas as pd
import numpy as np
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
FNG_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\fng_history.csv'

FNG_BUCKETS = [
    ('ExtremeFear', 0, 25),
    ('Fear',        25, 45),
    ('Neutral',     45, 55),
    ('Greed',       55, 75),
    ('ExtremeGreed',75, 101),
]


def fng_bucket(v):
    for name, lo, hi in FNG_BUCKETS:
        if lo <= v < hi:
            return name
    return 'Unknown'


def load():
    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    trades['entry_date'] = trades['entry_time'].dt.tz_localize(None).dt.date \
        if trades['entry_time'].dt.tz is not None else trades['entry_time'].dt.date
    fng = pd.read_csv(FNG_CSV, parse_dates=['date'])
    fng['entry_date'] = fng['date'].dt.date
    fng = fng[['entry_date', 'fng']]
    df = trades.merge(fng, on='entry_date', how='left')
    df['year'] = df['entry_time'].dt.year
    df['fng_bucket'] = df['fng'].apply(lambda x: fng_bucket(x) if pd.notna(x) else 'NoData')
    df['is_win'] = df['pnl'] > 0
    return df


if __name__ == "__main__":
    df = load()
    print("=" * 100)
    print("  CB59  Per-Strategy FNG Sensitivity Analysis (Phase 2 R&D)")
    print(f"  Data: v12 portfolio backtest, {len(df)} trades")
    nodata = (df['fng_bucket'] == 'NoData').sum()
    print(f"  FNG join: {len(df) - nodata}/{len(df)} matched ({nodata} no-data)")
    print("=" * 100)

    df = df[df['fng_bucket'] != 'NoData'].copy()

    # 1. Portfolio-wide FNG bucket distribution (sanity)
    print("\n=== 1. Portfolio-wide PnL by FNG bucket (sanity / Cat C #5 baseline) ===")
    bucket_order = [b[0] for b in FNG_BUCKETS]
    overall = df.groupby('fng_bucket').agg(
        n=('pnl', 'count'),
        total_pnl=('pnl', 'sum'),
        avg_pnl=('pnl', 'mean'),
        wr=('is_win', lambda x: x.mean() * 100),
    ).round(0).reindex(bucket_order)
    print(overall.to_string())

    # 2. Per-strategy x FNG-bucket matrix (avg PnL)
    print("\n=== 2. Per-strategy x FNG-bucket: avg PnL ($) ===")
    matrix_avg = df.groupby(['strategy', 'fng_bucket'])['pnl'].mean().unstack(fill_value=0)
    matrix_avg = matrix_avg.reindex(columns=[c for c in bucket_order if c in matrix_avg.columns])
    print(matrix_avg.round(0).to_string())

    print("\n=== 2b. Per-strategy x FNG-bucket: trade count ===")
    matrix_n = df.groupby(['strategy', 'fng_bucket']).size().unstack(fill_value=0)
    matrix_n = matrix_n.reindex(columns=[c for c in bucket_order if c in matrix_n.columns])
    print(matrix_n.to_string())

    print("\n=== 2c. Per-strategy x FNG-bucket: total PnL ($) ===")
    matrix_total = df.groupby(['strategy', 'fng_bucket'])['pnl'].sum().unstack(fill_value=0)
    matrix_total = matrix_total.reindex(columns=[c for c in bucket_order if c in matrix_total.columns])
    print(matrix_total.round(0).to_string())

    print("\n=== 2d. Per-strategy x FNG-bucket: WR (%) ===")
    matrix_wr = (df.groupby(['strategy', 'fng_bucket'])['is_win'].mean().unstack(fill_value=0) * 100)
    matrix_wr = matrix_wr.reindex(columns=[c for c in bucket_order if c in matrix_wr.columns])
    print(matrix_wr.round(1).to_string())

    # 3. Per-strategy FNG sensitivity score: how much does avg PnL spread across buckets?
    print("\n=== 3. Per-strategy FNG sensitivity score ===")
    print("    spread = max-bucket avg PnL - min-bucket avg PnL")
    print("    (only buckets with >=5 trades; high spread = sensitive)")
    rows = []
    for strat in df['strategy'].unique():
        sub = df[df['strategy'] == strat]
        bucket_stats = sub.groupby('fng_bucket').agg(
            n=('pnl', 'count'),
            avg=('pnl', 'mean'),
            total=('pnl', 'sum'),
            wr=('is_win', lambda x: x.mean() * 100),
        )
        valid = bucket_stats[bucket_stats['n'] >= 5]
        if len(valid) < 2:
            continue
        spread_avg = valid['avg'].max() - valid['avg'].min()
        worst_bucket = valid['avg'].idxmin()
        best_bucket = valid['avg'].idxmax()
        # Ratio of best/worst (capped)
        ratio = (valid.loc[best_bucket, 'avg'] /
                 valid.loc[worst_bucket, 'avg']) if valid.loc[worst_bucket, 'avg'] != 0 else float('nan')
        rows.append({
            'strategy': strat,
            'all_n': len(sub),
            'spread_avg_pnl': round(spread_avg, 0),
            'worst_bucket': worst_bucket,
            'worst_avg': round(valid.loc[worst_bucket, 'avg'], 0),
            'worst_wr': round(valid.loc[worst_bucket, 'wr'], 1),
            'worst_n': int(valid.loc[worst_bucket, 'n']),
            'best_bucket': best_bucket,
            'best_avg': round(valid.loc[best_bucket, 'avg'], 0),
            'best_wr': round(valid.loc[best_bucket, 'wr'], 1),
            'best_n': int(valid.loc[best_bucket, 'n']),
        })
    sens = pd.DataFrame(rows).sort_values('spread_avg_pnl', ascending=False)
    print(sens.to_string(index=False))

    # 4. Year-stability check on the per-strategy FNG drag
    # For each (strategy, worst_bucket): is the negative pattern consistent across years?
    print("\n=== 4. Year-stability check: is per-strategy worst bucket bad in MULTIPLE years? ===")
    for _, row in sens.iterrows():
        strat = row['strategy']
        wb = row['worst_bucket']
        sub = df[(df['strategy'] == strat) & (df['fng_bucket'] == wb)]
        if len(sub) < 5:
            continue
        yearly = sub.groupby('year').agg(
            n=('pnl', 'count'),
            total=('pnl', 'sum'),
            wr=('is_win', lambda x: x.mean() * 100),
        ).round(0)
        if len(yearly) == 0:
            continue
        yrs_pos = (yearly['total'] > 0).sum()
        yrs_neg = (yearly['total'] < 0).sum()
        print(f"\n  {strat} @ {wb}: {len(sub)} trades, total ${sub['pnl'].sum():,.0f}, "
              f"yrs+/yrs-: {yrs_pos}/{yrs_neg}")
        print(yearly.to_string())

    # 5. Per-strategy scaler proposal
    print("\n\n=== 5. Per-strategy scaler proposal (cuts only for STABLE drags) ===")
    print("    Rule: only propose scaler if worst bucket is negative in >=50% of years")
    print("    AND has enough trades (>=8) AND avg PnL is meaningfully negative.")
    proposals = []
    for _, row in sens.iterrows():
        strat = row['strategy']
        wb = row['worst_bucket']
        if row['worst_avg'] >= 0:
            continue
        if row['worst_n'] < 8:
            proposals.append({'strategy': strat, 'bucket': wb, 'action': 'INSUFFICIENT_DATA',
                              'why': f'only {row["worst_n"]} trades'})
            continue
        sub = df[(df['strategy'] == strat) & (df['fng_bucket'] == wb)]
        yearly = sub.groupby('year')['pnl'].sum()
        yrs_neg = (yearly < 0).sum()
        yrs_total = len(yearly)
        if yrs_neg / yrs_total >= 0.5:
            # Recommend scaler; bigger drag -> more aggressive
            avg_pnl = row['worst_avg']
            if avg_pnl < -3000:
                action, mult = 'SCALE_0.3', 0.3
            elif avg_pnl < -1500:
                action, mult = 'SCALE_0.5', 0.5
            else:
                action, mult = 'SCALE_0.7', 0.7
            proposals.append({
                'strategy': strat, 'bucket': wb, 'action': action,
                'why': f'avg ${avg_pnl:.0f} on {row["worst_n"]} trades, '
                       f'{yrs_neg}/{yrs_total} yrs negative',
                'mult': mult,
            })
        else:
            proposals.append({
                'strategy': strat, 'bucket': wb, 'action': 'CALENDAR_ARTIFACT',
                'why': f'only {yrs_neg}/{yrs_total} yrs negative — REJECT (CB58 lesson)',
            })
    prop_df = pd.DataFrame(proposals)
    print(prop_df.to_string(index=False))

    # 6. Combined per-strategy scaler simulation
    print("\n\n=== 6. Combined per-strategy scaler simulation ===")
    deploy = [p for p in proposals if str(p.get('action','')).startswith('SCALE_')]
    print(f"\n{len(deploy)} per-strategy scalers selected:")
    for p in deploy:
        print(f"  - {p['strategy']} @ {p['bucket']}: {p['action']} ({p['why']})")

    capital = 1_000_000
    df_baseline = df.copy()
    baseline_pnl = df_baseline['pnl'].sum()
    rets_b = df_baseline['pnl'] / capital
    baseline_sharpe = rets_b.mean() / rets_b.std() * np.sqrt(206) if rets_b.std() > 0 else 0
    eq_b = df_baseline.sort_values('exit_time')['pnl'].cumsum()
    baseline_dd = (eq_b.expanding().max() - eq_b).max()

    # Apply per-strategy scalers
    df_scaled = df.copy()
    for p in deploy:
        mask = (df_scaled['strategy'] == p['strategy']) & (df_scaled['fng_bucket'] == p['bucket'])
        df_scaled.loc[mask, 'pnl'] = df_scaled.loc[mask, 'pnl'] * p['mult']

    scaled_pnl = df_scaled['pnl'].sum()
    rets_s = df_scaled['pnl'] / capital
    scaled_sharpe = rets_s.mean() / rets_s.std() * np.sqrt(206) if rets_s.std() > 0 else 0
    eq_s = df_scaled.sort_values('exit_time')['pnl'].cumsum()
    scaled_dd = (eq_s.expanding().max() - eq_s).max()

    # Apply portfolio-wide FNG scaler (Cat C #5: 0.5x at ExtremeFear)
    df_catC5 = df.copy()
    mask = df_catC5['fng_bucket'] == 'ExtremeFear'
    df_catC5.loc[mask, 'pnl'] = df_catC5.loc[mask, 'pnl'] * 0.5
    catC5_pnl = df_catC5['pnl'].sum()
    rets_c = df_catC5['pnl'] / capital
    catC5_sharpe = rets_c.mean() / rets_c.std() * np.sqrt(206) if rets_c.std() > 0 else 0
    eq_c = df_catC5.sort_values('exit_time')['pnl'].cumsum()
    catC5_dd = (eq_c.expanding().max() - eq_c).max()

    rows = [
        {'scenario': 'baseline (v12)',
         'total_pnl': round(baseline_pnl, 0),
         'pnl_lift': 0,
         'pnl_lift_%': 0.0,
         'approx_sharpe': round(baseline_sharpe, 3),
         'approx_dd': round(baseline_dd, 0),
         'dd_change_%': 0.0,
        },
        {'scenario': 'Cat C #5 (portfolio FNG ExtremeFear x0.5)',
         'total_pnl': round(catC5_pnl, 0),
         'pnl_lift': round(catC5_pnl - baseline_pnl, 0),
         'pnl_lift_%': round((catC5_pnl - baseline_pnl) / baseline_pnl * 100, 1),
         'approx_sharpe': round(catC5_sharpe, 3),
         'approx_dd': round(catC5_dd, 0),
         'dd_change_%': round((catC5_dd - baseline_dd) / baseline_dd * 100, 1),
        },
        {'scenario': f'CB59 per-strategy ({len(deploy)} scalers)',
         'total_pnl': round(scaled_pnl, 0),
         'pnl_lift': round(scaled_pnl - baseline_pnl, 0),
         'pnl_lift_%': round((scaled_pnl - baseline_pnl) / baseline_pnl * 100, 1),
         'approx_sharpe': round(scaled_sharpe, 3),
         'approx_dd': round(scaled_dd, 0),
         'dd_change_%': round((scaled_dd - baseline_dd) / baseline_dd * 100, 1),
        },
    ]
    print(pd.DataFrame(rows).to_string(index=False))

    # 7. Save outputs
    out_dir = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')
    matrix_avg.to_csv(out_dir / 'CB59_strategy_x_fng_avg.csv')
    matrix_total.to_csv(out_dir / 'CB59_strategy_x_fng_total.csv')
    matrix_n.to_csv(out_dir / 'CB59_strategy_x_fng_n.csv')
    matrix_wr.to_csv(out_dir / 'CB59_strategy_x_fng_wr.csv')
    sens.to_csv(out_dir / 'CB59_sensitivity.csv', index=False)
    prop_df.to_csv(out_dir / 'CB59_proposals.csv', index=False)
    print(f"\nMatrices + proposals written to {out_dir}\\CB59_*.csv")

    # 8. Verdict
    print("\n" + "=" * 100)
    print("  VERDICT")
    print("=" * 100)
    print(f"  Baseline:                 ${baseline_pnl:>12,.0f}  Sharpe ~{baseline_sharpe:.2f}  DD ${baseline_dd:>10,.0f}")
    print(f"  Cat C #5 portfolio scaler: ${catC5_pnl:>12,.0f}  Sharpe ~{catC5_sharpe:.2f}  DD ${catC5_dd:>10,.0f}")
    print(f"  CB59 per-strategy scaler:  ${scaled_pnl:>12,.0f}  Sharpe ~{scaled_sharpe:.2f}  DD ${scaled_dd:>10,.0f}")
    diff_sharpe = scaled_sharpe - baseline_sharpe
    diff_dd_pct = (scaled_dd - baseline_dd) / baseline_dd * 100
    diff_pnl_pct = (scaled_pnl - baseline_pnl) / baseline_pnl * 100
    print(f"\n  vs baseline:   Sharpe {diff_sharpe:+.3f}, DD {diff_dd_pct:+.1f}%, return {diff_pnl_pct:+.1f}%")
    if diff_sharpe > 0 and diff_dd_pct <= 0 and diff_pnl_pct >= -1:
        print("  -> PARETO IMPROVEMENT (gauntlet-plausible). Promote to Phase 2 queue.")
    elif diff_sharpe > 0 and diff_dd_pct <= 5:
        print("  -> NEAR-PARETO. Worth bar-level gauntlet test.")
    else:
        print("  -> NOT a Pareto improvement. Likely curve-fit. Reference-only.")
