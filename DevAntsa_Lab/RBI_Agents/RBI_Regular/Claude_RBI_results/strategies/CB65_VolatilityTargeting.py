"""
CB65 - Volatility Targeting (Academic Angle #3)
=================================================
Test dynamic position sizing that targets a constant portfolio-level realized
volatility, vs. v12's static risk_pct + DD-Mod approach.

Source thesis: Moreira & Muir (2017), Harvey et al. (2018) - vol targeting lifts
Sharpe by 0.1-0.3 across asset classes by reducing DD contribution from
high-vol regimes without sacrificing low-vol upside.

Method:
  - Compute 30-day annualized realized vol of v12 baseline daily P&L returns.
    Window is STRICTLY-LAGGED [T-30, T-1] — no look-ahead.
  - For each entry on date T, vol_mult_T = clip(target / realized_vol_T-1, MIN, MAX).
  - Apply trade-cumulative scaling: trade_pnl' = trade_pnl * vol_mult_T.
  - Sweep targets {12%, 15%, 18%} x clip-bands {(0.5,1.5), (0.5,2.0), (0.3,2.5)} = 9 combos.
  - Apply codified gauntlet rules.
  - Stack winning combo with CB57 Thu-NY 1.3x.

Outputs:
  CB65_multiplier_dist.csv         - histogram of vol_mult per combo
  CB65_worst_dd_correlation.csv    - vol_mult on top-20 worst-DD entry days
  CB65_gauntlet_metrics.csv        - Sharpe/Return/DD per combo + Pareto verdicts
  CB65_stacked_with_cb57.csv       - winning combo stacked w/ CB57
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
EQUITY_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_equity_v12.csv'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

CAPITAL = 200_000
VOL_WINDOW_DAYS = 30
TRADING_DAYS_PER_YEAR = 365   # crypto: 365 not 252

TARGET_VOLS = [0.12, 0.15, 0.18]
CLIP_BANDS = [(0.5, 1.5), (0.5, 2.0), (0.3, 2.5)]

DD_TOLERANCE_PP = 1.0
YEAR_MIN_POSITIVE = 4
YEAR_MAX_SHARE = 0.60


# ---------------------------------------------------------------------------
# Load + compute realized vol
# ---------------------------------------------------------------------------
def load() -> tuple:
    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    trades['entry_date'] = (trades['entry_time'].dt.tz_localize(None).dt.date
                            if trades['entry_time'].dt.tz is not None
                            else trades['entry_time'].dt.date)
    trades['entry_date_dt'] = pd.to_datetime(trades['entry_date'])
    trades['year'] = trades['entry_time'].dt.year
    trades['is_win'] = trades['pnl'] > 0

    eq = pd.read_csv(EQUITY_CSV, parse_dates=['time'])
    eq['date'] = (eq['time'].dt.tz_localize(None).dt.date
                  if eq['time'].dt.tz is not None
                  else eq['time'].dt.date)
    eq_daily = eq.groupby('date')['equity'].last().reset_index()
    eq_daily['date_dt'] = pd.to_datetime(eq_daily['date'])
    eq_daily['daily_ret'] = eq_daily['equity'].pct_change()

    # Realized vol over [T-VOL_WINDOW, T-1] -- shift(1) ensures strict lag, no look-ahead
    eq_daily['realized_vol'] = (
        eq_daily['daily_ret']
        .rolling(VOL_WINDOW_DAYS, min_periods=VOL_WINDOW_DAYS)
        .std()
        .shift(1)               # uses days t-30..t-1 to predict day t
    ) * np.sqrt(TRADING_DAYS_PER_YEAR)
    return trades, eq_daily


# ---------------------------------------------------------------------------
# Vol-target multipliers per trade
# ---------------------------------------------------------------------------
def compute_vol_mult(trades: pd.DataFrame, eq_daily: pd.DataFrame,
                     target: float, clip: tuple) -> pd.Series:
    """For each trade, look up the strictly-lagged 30d realized vol of the
    portfolio's daily P&L at entry_date and compute vol_mult."""
    lo, hi = clip
    eq_lookup = eq_daily.set_index('date_dt')['realized_vol']
    # Find prior business day's realized_vol; merge_asof backwards w/o exact match
    aligned = pd.merge_asof(
        trades.sort_values('entry_date_dt')[['entry_date_dt']],
        eq_daily[['date_dt', 'realized_vol']].sort_values('date_dt'),
        left_on='entry_date_dt',
        right_on='date_dt',
        direction='backward',
        allow_exact_matches=True,    # OK because realized_vol is already shifted(1)
    )
    realized = aligned['realized_vol'].values
    raw_mult = np.where(realized > 0, target / realized, 1.0)
    # Clip + warmup default to 1.0 where no rolling vol available
    mult = np.where(np.isnan(realized), 1.0, np.clip(raw_mult, lo, hi))
    # Reorder to original trade index
    mult_series = pd.Series(mult, index=aligned.index)
    return mult_series.reindex(trades.sort_values('entry_date_dt').index).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Compute baseline metrics + treatment metrics
# ---------------------------------------------------------------------------
def compute_metrics(trades_df: pd.DataFrame) -> dict:
    rets = trades_df['pnl'] / CAPITAL
    sharpe = rets.mean() / rets.std() * np.sqrt(206) if rets.std() > 0 else 0
    sorted_t = trades_df.sort_values('exit_time').reset_index(drop=True)
    eq = sorted_t['pnl'].cumsum()
    dd = (eq.expanding().max() - eq).max()
    pnl = trades_df['pnl'].sum()
    sorted_t['equity'] = CAPITAL + sorted_t['pnl'].cumsum()
    sorted_t['ret'] = sorted_t['equity'].pct_change()

    # Daily-aggregated worst-day / worst-week proxies via exit_date
    sorted_t['exit_date'] = sorted_t['exit_time'].dt.tz_localize(None).dt.date \
        if sorted_t['exit_time'].dt.tz is not None else sorted_t['exit_time'].dt.date
    daily = sorted_t.groupby('exit_date')['pnl'].sum().reset_index()
    daily['equity'] = CAPITAL + daily['pnl'].cumsum()
    daily['daily_ret'] = daily['equity'].pct_change()
    worst_day_pct = daily['daily_ret'].min() * 100 if len(daily) > 1 else 0.0
    daily['ret_7d'] = daily['equity'] / daily['equity'].shift(7) - 1
    worst_week_pct = daily['ret_7d'].min() * 100 if len(daily) > 7 else 0.0

    return {
        'total_pnl': float(pnl),
        'return_pct': float(pnl / CAPITAL * 100),
        'sharpe': float(sharpe),
        'approx_dd_$': float(dd),
        'approx_dd_pct_of_capital': float(dd / CAPITAL * 100),
        'worst_day_pct': float(worst_day_pct),
        'worst_week_pct': float(worst_week_pct),
        'n_trades': int(len(trades_df)),
        'wr': float((trades_df['pnl'] > 0).mean() * 100),
    }


# ---------------------------------------------------------------------------
# Codified gauntlet rules
# ---------------------------------------------------------------------------
def rule1_amplification_test(trades: pd.DataFrame, mults: pd.Series, baseline_pnl: pd.Series) -> dict:
    """For a global scaler, the equivalent of Rule 1 is: does the multiplier
    tend to be HIGH on the worst-DD entry days?

    Compute avg multiplier on the bottom-20 entry days by P&L, vs. avg across all.
    Ratio > 1.1 = scaler amplifies tail risk -> abandon.
    """
    df = trades.copy()
    df['mult'] = mults.values
    daily = df.groupby('entry_date')['pnl'].sum().reset_index()
    daily_mult = df.groupby('entry_date')['mult'].mean().reset_index()
    merged = daily.merge(daily_mult, on='entry_date')
    bottom = merged.nsmallest(20, 'pnl')
    avg_bottom_mult = bottom['mult'].mean()
    avg_all_mult = merged['mult'].mean()
    ratio = avg_bottom_mult / avg_all_mult if avg_all_mult > 0 else float('inf')
    return {
        'rule1_pass': bool(ratio <= 1.10),
        'rule1_avg_bottom_mult': round(avg_bottom_mult, 3),
        'rule1_avg_all_mult': round(avg_all_mult, 3),
        'rule1_amp_ratio': round(ratio, 3),
    }


def rule2_year_stability(trades: pd.DataFrame, mults: pd.Series) -> dict:
    """The 'extra P&L' under vol targeting per year = sum( pnl * (mult - 1) ).
    Year-stability of that extra P&L."""
    df = trades.copy()
    df['extra_pnl'] = df['pnl'] * (mults.values - 1.0)
    yearly = df.groupby('year')['extra_pnl'].sum()
    if len(yearly) == 0:
        return {'rule2_pass': False, 'rule2_yrs_positive': 0,
                'rule2_yrs_total': 0, 'rule2_max_year_share_pct': 0.0,
                'rule2_yearly_breakdown': {}}
    yrs_positive = int((yearly > 0).sum())
    yrs_total = int(len(yearly))
    total = yearly.sum()
    if total != 0:
        max_share = yearly.abs().max() / abs(total)
    else:
        max_share = float('inf')
    return {
        'rule2_pass': bool(yrs_positive >= YEAR_MIN_POSITIVE and max_share <= YEAR_MAX_SHARE),
        'rule2_yrs_positive': yrs_positive,
        'rule2_yrs_total': yrs_total,
        'rule2_max_year_share_pct': round(max_share * 100, 1) if max_share != float('inf') else 999.9,
        'rule2_yearly_breakdown': {int(k): round(float(v), 0) for k, v in yearly.items()},
    }


def rule3_pareto(baseline_metrics: dict, treatment_metrics: dict) -> dict:
    sharpe_ok = treatment_metrics['sharpe'] >= baseline_metrics['sharpe']
    return_ok = treatment_metrics['return_pct'] >= baseline_metrics['return_pct']
    dd_lift = treatment_metrics['approx_dd_pct_of_capital'] - baseline_metrics['approx_dd_pct_of_capital']
    dd_ok = dd_lift <= DD_TOLERANCE_PP
    return {
        'rule3_pass': bool(sharpe_ok and return_ok and dd_ok),
        'rule3_sharpe_lift': round(treatment_metrics['sharpe'] - baseline_metrics['sharpe'], 4),
        'rule3_return_lift_pp': round(treatment_metrics['return_pct'] - baseline_metrics['return_pct'], 2),
        'rule3_dd_lift_pp': round(dd_lift, 3),
    }


# ---------------------------------------------------------------------------
# Bias-direction ratio (extra check per spec)
# ---------------------------------------------------------------------------
def bias_direction_ratio(trades: pd.DataFrame, mults: pd.Series) -> float:
    df = trades.copy()
    df['mult'] = mults.values
    df['rank'] = df['pnl'].rank(pct=True)
    top10 = df[df['rank'] >= 0.90]
    bot10 = df[df['rank'] <= 0.10]
    if len(bot10) == 0 or bot10['mult'].mean() == 0:
        return float('inf')
    return float(top10['mult'].mean() / bot10['mult'].mean())


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("=" * 100)
    print("  CB65 - Volatility Targeting (Academic Angle #3)")
    print(f"  Targets {TARGET_VOLS} x Clips {CLIP_BANDS} = 9 combos")
    print(f"  Window: 30d realized vol of portfolio daily P&L, strictly-lagged [T-30, T-1]")
    print("=" * 100)

    print("\n=== Step 1: Load + compute baseline realized vol ===")
    trades, eq_daily = load()
    n_trades = len(trades)
    pct_with_vol = (eq_daily['realized_vol'].notna().sum() / len(eq_daily)) * 100
    print(f"  {n_trades} trades, {len(eq_daily)} equity days")
    print(f"  Daily realized vol available: {eq_daily['realized_vol'].notna().sum()}/{len(eq_daily)} days "
          f"({pct_with_vol:.1f}%)")
    print(f"  Realized vol distribution (annualized):")
    rv = eq_daily['realized_vol'].dropna()
    print(f"    p10={rv.quantile(0.10):.3f}, p25={rv.quantile(0.25):.3f}, "
          f"median={rv.median():.3f}, p75={rv.quantile(0.75):.3f}, p90={rv.quantile(0.90):.3f}")
    print(f"    min={rv.min():.3f}, max={rv.max():.3f}")

    baseline_metrics = compute_metrics(trades)
    print(f"\n  Baseline: Sharpe={baseline_metrics['sharpe']:.4f}, "
          f"Return={baseline_metrics['return_pct']:.1f}%, "
          f"DD={baseline_metrics['approx_dd_pct_of_capital']:.2f}%")

    # Sanity check: ensure baseline reproduces the v12 reference (~Sharpe 2.39)
    if abs(baseline_metrics['sharpe'] - 2.4) > 0.1:
        print(f"  WARNING: baseline Sharpe {baseline_metrics['sharpe']:.3f} deviates from v12 reference 2.39-2.40")

    # === Step 2: Sweep all combos ===
    print("\n=== Step 2: Sweep target x clip combos ===")
    sweep_rows = []
    mult_dist_rows = []
    worst_dd_rows = []
    for target in TARGET_VOLS:
        for clip in CLIP_BANDS:
            label = f"target_{int(target*100)}pct_clip_{clip[0]}-{clip[1]}"
            mults = compute_vol_mult(trades, eq_daily, target, clip)
            scaled_pnl = trades['pnl'] * mults.values
            scaled_trades = trades.copy()
            scaled_trades['pnl'] = scaled_pnl
            metrics_t = compute_metrics(scaled_trades)

            r1 = rule1_amplification_test(trades, mults, scaled_pnl)
            r2 = rule2_year_stability(trades, mults)
            r3 = rule3_pareto(baseline_metrics, metrics_t)
            bias = bias_direction_ratio(trades, mults)

            all_pass = bool(r1['rule1_pass'] and r2['rule2_pass'] and r3['rule3_pass'])
            sweep_rows.append({
                'combo': label,
                'target': target,
                'clip_lo': clip[0],
                'clip_hi': clip[1],
                'sharpe': round(metrics_t['sharpe'], 4),
                'return_pct': round(metrics_t['return_pct'], 1),
                'dd_pct': round(metrics_t['approx_dd_pct_of_capital'], 2),
                'worst_day_pct': round(metrics_t['worst_day_pct'], 3),
                'worst_week_pct': round(metrics_t['worst_week_pct'], 3),
                'mult_mean': round(float(mults.mean()), 3),
                'mult_p50': round(float(mults.median()), 3),
                'mult_p10': round(float(mults.quantile(0.10)), 3),
                'mult_p90': round(float(mults.quantile(0.90)), 3),
                'bias_top10_over_bot10': round(bias, 3),
                **r1, **{k: v for k, v in r2.items() if k != 'rule2_yearly_breakdown'},
                **r3,
                'ALL_3_RULES_PASS': all_pass,
            })

            # Multiplier histogram (10 bins)
            hist, edges = np.histogram(mults.values, bins=10)
            for i in range(len(hist)):
                mult_dist_rows.append({
                    'combo': label,
                    'bin_low': round(float(edges[i]), 3),
                    'bin_high': round(float(edges[i+1]), 3),
                    'count': int(hist[i]),
                })

            # Worst-DD-bar mult check
            df_with_mult = trades.copy()
            df_with_mult['mult'] = mults.values
            daily = df_with_mult.groupby('entry_date').agg(
                pnl=('pnl', 'sum'), mult=('mult', 'mean')
            ).reset_index().nsmallest(20, 'pnl')
            for _, row in daily.iterrows():
                worst_dd_rows.append({
                    'combo': label,
                    'entry_date': row['entry_date'],
                    'daily_pnl': round(float(row['pnl']), 0),
                    'avg_mult': round(float(row['mult']), 3),
                })

    sweep_df = pd.DataFrame(sweep_rows)
    sweep_df.to_csv(OUT_DIR / 'CB65_gauntlet_metrics.csv', index=False)
    pd.DataFrame(mult_dist_rows).to_csv(OUT_DIR / 'CB65_multiplier_dist.csv', index=False)
    pd.DataFrame(worst_dd_rows).to_csv(OUT_DIR / 'CB65_worst_dd_correlation.csv', index=False)

    # Print summary
    print("\n=== Per-combo results ===")
    cols = ['combo', 'sharpe', 'return_pct', 'dd_pct', 'worst_day_pct',
            'mult_mean', 'mult_p10', 'mult_p90', 'bias_top10_over_bot10',
            'rule1_pass', 'rule2_pass', 'rule3_pass', 'ALL_3_RULES_PASS']
    print(sweep_df[cols].to_string(index=False))

    print("\n=== Rule 1 (amplification) detail ===")
    rule1_cols = ['combo', 'rule1_avg_bottom_mult', 'rule1_avg_all_mult',
                  'rule1_amp_ratio', 'rule1_pass']
    print(sweep_df[rule1_cols].to_string(index=False))

    print("\n=== Rule 2 (year stability) detail ===")
    rule2_cols = ['combo', 'rule2_yrs_positive', 'rule2_max_year_share_pct', 'rule2_pass']
    print(sweep_df[rule2_cols].to_string(index=False))

    print("\n=== Rule 3 (Pareto delta) detail ===")
    rule3_cols = ['combo', 'rule3_sharpe_lift', 'rule3_return_lift_pp',
                  'rule3_dd_lift_pp', 'rule3_pass']
    print(sweep_df[rule3_cols].to_string(index=False))

    # === Step 3: Stack winning combo with CB57 ===
    passing = sweep_df[sweep_df['ALL_3_RULES_PASS']]
    print("\n=== Step 3: Stacking winning combo with CB57 Thu-NY 1.3x ===")
    if len(passing) == 0:
        print("\n  No combo passed all 3 rules. Skipping stack analysis.")
        winning = None
    else:
        # Pick highest-Sharpe passing combo
        winning = passing.sort_values('sharpe', ascending=False).iloc[0]
        print(f"\n  Winning combo: {winning['combo']}")
        target = winning['target']
        clip = (winning['clip_lo'], winning['clip_hi'])
        mults_w = compute_vol_mult(trades, eq_daily, target, clip)

        stacked_rows = []
        # Baseline
        stacked_rows.append({'scenario': 'baseline_v12', **compute_metrics(trades)})
        # CB65 only
        scaled_pnl = trades['pnl'] * mults_w.values
        cb65 = trades.copy(); cb65['pnl'] = scaled_pnl
        m = compute_metrics(cb65)
        stacked_rows.append({'scenario': f'CB65_only_{winning["combo"]}', **m})
        # CB57 only
        df_57 = trades.copy()
        df_57['hour'] = df_57['entry_time'].dt.hour
        df_57['dow'] = df_57['entry_time'].dt.dayofweek
        cb57_mask = (df_57['dow'] == 3) & (df_57['hour'].isin([16, 20]))
        df_57.loc[cb57_mask, 'pnl'] = df_57.loc[cb57_mask, 'pnl'] * 1.3
        m = compute_metrics(df_57)
        stacked_rows.append({'scenario': 'CB57_only_thu_ny_1.3x', **m})
        # Stacked
        df_st = trades.copy()
        df_st['hour'] = df_st['entry_time'].dt.hour
        df_st['dow'] = df_st['entry_time'].dt.dayofweek
        df_st['cb65_factor'] = mults_w.values
        df_st['cb57_factor'] = 1.0
        df_st.loc[(df_st['dow'] == 3) & (df_st['hour'].isin([16, 20])), 'cb57_factor'] = 1.3
        df_st['pnl'] = df_st['pnl'] * df_st['cb65_factor'] * df_st['cb57_factor']
        m = compute_metrics(df_st)
        stacked_rows.append({'scenario': f'STACKED_CB57_x_CB65_{winning["combo"]}', **m})

        stacked_df = pd.DataFrame(stacked_rows)
        stacked_df.to_csv(OUT_DIR / 'CB65_stacked_with_cb57.csv', index=False)
        print(stacked_df[['scenario', 'sharpe', 'return_pct', 'approx_dd_pct_of_capital',
                         'worst_day_pct', 'n_trades']].to_string(index=False))

    # === Verdict ===
    print("\n" + "=" * 100)
    print("  CB65 VERDICT")
    print("=" * 100)
    if len(passing) == 0:
        # Show closest miss
        sweep_df['fail_count'] = (
            (~sweep_df['rule1_pass']).astype(int) +
            (~sweep_df['rule2_pass']).astype(int) +
            (~sweep_df['rule3_pass']).astype(int)
        )
        closest = sweep_df.sort_values(['fail_count', 'sharpe'], ascending=[True, False]).iloc[0]
        print(f"  No combo passed all 3 rules. Closest miss: {closest['combo']}")
        print(f"    fails: {' & '.join([k.replace('_pass','') for k in ['rule1', 'rule2', 'rule3'] if not closest[k+'_pass']])}")
        print(f"    Sharpe lift: {closest['rule3_sharpe_lift']:+.4f}")
        print(f"    Return lift: {closest['rule3_return_lift_pp']:+.2f}pp")
        print(f"    DD lift: {closest['rule3_dd_lift_pp']:+.3f}pp")
        print(f"  -> SHELF the whole batch.")
    else:
        print(f"  {len(passing)} of 9 combos passed all 3 rules.")
        print(f"  Best by Sharpe: {winning['combo']}")
        print(f"    Sharpe lift: +{winning['rule3_sharpe_lift']:.4f}")
        print(f"    Return lift: +{winning['rule3_return_lift_pp']:.2f}pp")
        print(f"    DD lift: {winning['rule3_dd_lift_pp']:+.3f}pp")
        print(f"    Bias top10/bot10 mult: {winning['bias_top10_over_bot10']:.3f} (close to 1.0 = unbiased)")
        if winning['rule3_sharpe_lift'] >= 0.05:
            print(f"  -> SHIP candidate for Phase 2 (post-CB57+6mo).")
        else:
            print(f"  -> NEEDS_REFINEMENT: passes gauntlet but lift is small.")

    print("\nFiles:")
    for f in ['CB65_gauntlet_metrics.csv', 'CB65_multiplier_dist.csv',
              'CB65_worst_dd_correlation.csv', 'CB65_stacked_with_cb57.csv']:
        print(f"  {OUT_DIR / f}")
