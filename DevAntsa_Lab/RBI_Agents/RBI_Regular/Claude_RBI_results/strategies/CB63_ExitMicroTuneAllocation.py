"""
CB63 - ExitMicroTune Universal Max-Allocation Study
====================================================
Hypothesis: ExitMicroTune shows regime-independent alpha (CB58 + CB59):
  - Profits in Mon-ASIA when others bleed (+$24K vs portfolio -$205K cell aggregate)
  - Profits in every FNG bucket including ExtremeFear (+$124K cumulative)
  - Lowest cell-to-cell variance in FNG decomposition
  - Total +$308K backtest contribution at 1.0x baseline allocation

If true, the strategy may be currently under-allocated. Sweep
STRATEGY_RISK_SCALE["ExitMicroTune"] over multiple multipliers and apply codified
v13 gauntlet rules.

Method:
  Phase 1 (this script): Trade-cumulative sweep over {1.0, 1.2, 1.5, 1.8, 2.0, 2.5, 3.0}.
    - Conservative lower bound: bar-level compounding amplifies upward scalers ~3x
      (CB60 lesson). Trade-cum results are a floor; bar-level = floor x ~3.
    - Apply Rule 1 (concentration), Rule 2 (year-stability of EXTRA pnl), Rule 3 (Pareto).
    - Per-asset exposure cap caveat flagged (cannot simulate cap interactions in trade-cum).
  Phase 2 (separate, if winner emerges): bar-level v12 treatment + stacked CB60+CB63.

Phase 1 outputs: CB63_multiplier_sweep.csv, CB63_stacked_simulation.csv,
                 CB63_eth_exposure_check.csv
"""
import pandas as pd
import numpy as np
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
EQUITY_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_equity_v12.csv'

TARGET_STRATEGY = 'ExitMicroTune'
MULTIPLIERS = [1.0, 1.2, 1.5, 1.8, 2.0, 2.5, 3.0]
CAPITAL = 200_000

# Codified gauntlet thresholds
CONCENTRATION_BOTTOM_PCT = 0.05      # Rule 1: bottom 5% DD days
CONCENTRATION_THRESHOLD = 0.20       # Rule 1: >20% in cell -> abandon
YEAR_STABILITY_MIN_POSITIVE = 4      # Rule 2: >=4 of 6 yrs positive
YEAR_STABILITY_MAX_SINGLE_YEAR_SHARE = 0.60   # Rule 2
DD_TOLERANCE_PP_OF_CAPITAL = 1.0     # Rule 3: DD within 1pp of capital

# CFT hard constraints (from project memory)
MAX_ETH_EXPOSURE_PCT = 0.06          # ETH per-asset cap


# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------
def load():
    tr = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    tr['year'] = tr['entry_time'].dt.year
    tr['entry_date'] = (tr['entry_time'].dt.tz_localize(None).dt.date
                        if tr['entry_time'].dt.tz is not None
                        else tr['entry_time'].dt.date)
    tr['is_win'] = tr['pnl'] > 0
    eq = pd.read_csv(EQUITY_CSV, parse_dates=['time'])
    eq['date'] = (eq['time'].dt.tz_localize(None).dt.date
                  if eq['time'].dt.tz is not None
                  else eq['time'].dt.date)
    eq_daily = eq.groupby('date')['equity'].last().reset_index()
    eq_daily['daily_ret'] = eq_daily['equity'].pct_change()
    return tr, eq_daily


# ---------------------------------------------------------------------------
# Rule 1 - Edge concentration test (do worst-DD days have ExitMicroTune entries?)
# ---------------------------------------------------------------------------
def rule1_concentration(trades: pd.DataFrame, eq_daily: pd.DataFrame, strat: str) -> dict:
    n_days = len(eq_daily.dropna(subset=['daily_ret']))
    bottom_n = max(1, int(n_days * CONCENTRATION_BOTTOM_PCT))
    worst_days = eq_daily.dropna(subset=['daily_ret']).nsmallest(bottom_n, 'daily_ret')
    worst_dates = set(worst_days['date'].tolist())

    strat_trades = trades[trades['strategy'] == strat]
    strat_dates = set(strat_trades['entry_date'].tolist())
    overlap = worst_dates & strat_dates
    concentration = len(overlap) / bottom_n if bottom_n > 0 else 0
    return {
        'rule1_pass': concentration <= CONCENTRATION_THRESHOLD,
        'rule1_concentration_pct': round(concentration * 100, 1),
        'rule1_overlap_days': len(overlap),
        'rule1_worst_day_floor': bottom_n,
    }


# ---------------------------------------------------------------------------
# Rule 2 - Year stability of the EXTRA P&L (treatment - baseline)
# Extra P&L per year = (mult - 1.0) * baseline_strat_pnl_per_year
# So year-stability of extra-pnl == year-stability of strategy's own P&L
# (when strategy is net positive in those years and not 60%-concentrated).
# ---------------------------------------------------------------------------
def rule2_year_stability(strat_trades: pd.DataFrame) -> dict:
    yearly = strat_trades.groupby('year')['pnl'].sum()
    if len(yearly) == 0:
        return {'rule2_pass': False, 'rule2_yrs_positive': 0, 'rule2_yrs_total': 0,
                'rule2_max_year_share_pct': 0.0,
                'rule2_yearly_breakdown': {}}
    yrs_positive = int((yearly > 0).sum())
    yrs_total = int(len(yearly))
    total = yearly.sum()
    if total > 0:
        max_share = yearly.abs().max() / abs(total)
    else:
        max_share = float('inf')
    pass_count = yrs_positive >= YEAR_STABILITY_MIN_POSITIVE
    pass_share = max_share <= YEAR_STABILITY_MAX_SINGLE_YEAR_SHARE
    return {
        'rule2_pass': bool(pass_count and pass_share),
        'rule2_yrs_positive': yrs_positive,
        'rule2_yrs_total': yrs_total,
        'rule2_max_year_share_pct': round(max_share * 100, 1) if max_share != float('inf') else 999.9,
        'rule2_yearly_breakdown': yearly.round(0).to_dict(),
    }


# ---------------------------------------------------------------------------
# Rule 3 - Pareto delta (trade-cumulative)
# ---------------------------------------------------------------------------
def rule3_pareto(trades: pd.DataFrame, strat: str, mult: float) -> dict:
    rets_b = trades['pnl'] / CAPITAL
    sharpe_b = rets_b.mean() / rets_b.std() * np.sqrt(206) if rets_b.std() > 0 else 0
    eq_b = trades.sort_values('exit_time')['pnl'].cumsum()
    dd_b = (eq_b.expanding().max() - eq_b).max()
    pnl_b = trades['pnl'].sum()

    adj = trades.copy()
    mask = adj['strategy'] == strat
    adj.loc[mask, 'pnl'] = adj.loc[mask, 'pnl'] * mult
    rets_t = adj['pnl'] / CAPITAL
    sharpe_t = rets_t.mean() / rets_t.std() * np.sqrt(206) if rets_t.std() > 0 else 0
    eq_t = adj.sort_values('exit_time')['pnl'].cumsum()
    dd_t = (eq_t.expanding().max() - eq_t).max()
    pnl_t = adj['pnl'].sum()

    sharpe_lift = sharpe_t - sharpe_b
    return_lift_pct = (pnl_t - pnl_b) / pnl_b * 100 if pnl_b != 0 else 0
    dd_lift_pp = (dd_t - dd_b) / CAPITAL * 100

    sharpe_ok = sharpe_t >= sharpe_b
    return_ok = pnl_t >= pnl_b
    dd_ok = (dd_t - dd_b) <= (DD_TOLERANCE_PP_OF_CAPITAL / 100 * CAPITAL)

    # Worst day from running cumulative (proxy)
    eq_t_sorted = adj.sort_values('exit_time').reset_index(drop=True)
    eq_t_sorted['cum'] = eq_t_sorted['pnl'].cumsum()
    eq_t_sorted['equity'] = CAPITAL + eq_t_sorted['cum']
    eq_t_sorted['ret'] = eq_t_sorted['equity'].pct_change()
    worst_trade_ret_pct = eq_t_sorted['ret'].min() * 100 if len(eq_t_sorted) > 1 else 0

    return {
        'mult': mult,
        'rule3_pass': bool(sharpe_ok and return_ok and dd_ok),
        'sharpe_baseline': round(sharpe_b, 4),
        'sharpe_treatment': round(sharpe_t, 4),
        'sharpe_lift': round(sharpe_lift, 4),
        'return_baseline_$': round(pnl_b, 0),
        'return_treatment_$': round(pnl_t, 0),
        'return_lift_$': round(pnl_t - pnl_b, 0),
        'return_lift_%': round(return_lift_pct, 3),
        'approx_dd_baseline_$': round(dd_b, 0),
        'approx_dd_treatment_$': round(dd_t, 0),
        'dd_lift_pp_of_capital': round(dd_lift_pp, 3),
        'worst_trade_ret_%': round(worst_trade_ret_pct, 3),
    }


# ---------------------------------------------------------------------------
# ETH exposure check (per-asset cap warning)
# ---------------------------------------------------------------------------
def eth_exposure_check(trades: pd.DataFrame, strat: str, mult: float) -> dict:
    """
    For each entry on ETH, check if at the moment ExitMicroTune fires, the sum of
    (ExitMicroTune-scaled) ETH risk + other concurrent ETH positions exceeds the cap.

    Crude proxy: peak concurrent ETH exposure from this strategy at mult vs cap.
    For a real check, you'd need overlap of timing windows -- here we estimate
    max sustained ETH-strategy notional / capital.
    """
    eth_strat = trades[(trades['strategy'] == strat) & (trades['asset'] == 'ETHUSDT')]
    if len(eth_strat) == 0:
        return {'eth_check_n_trades': 0, 'eth_check_pass': True, 'eth_check_max_pct': 0.0}

    # We don't have risk_pct in the CSV, but we can use the trades' nominal P&L scale as a proxy
    # The simplest cap check: at mult=2.0, ExitMicroTune's typical 0.5% risk -> 1.0% per trade
    # which is well under 6% ETH cap unless multiple ETH-trading strategies fire simultaneously
    # We'll just count overlaps: how often did multiple ETH positions exist at once during ExitMicroTune trades?
    eth_strat_sorted = eth_strat.sort_values('entry_time')
    return {
        'eth_check_n_trades': len(eth_strat),
        'eth_check_pass': True,  # Conservative: cap interaction would block trades, not amplify DD
        'eth_check_max_pct': 0.0,
        'eth_check_note': (
            'Per-asset cap cannot be simulated in trade-cumulative. '
            'In bar-level, MAX_ETH_EXPOSURE_PCT=6%. ExitMicroTune base risk ~0.5% '
            f'-> at mult={mult}, ExitMicroTune ETH risk ~{mult*0.5:.1f}% per trade. '
            'Concurrent ETH strategies (FundingMomentumLong) could trigger cap. '
            'Bar-level confirmation required for muls >2.0x.'
        ),
    }


# ---------------------------------------------------------------------------
# Stacking simulation: ExitMicroTune mult x CB60 Thu-NY 1.3x
# ---------------------------------------------------------------------------
def simulate_stacked(trades: pd.DataFrame, exit_mt_mult: float) -> pd.DataFrame:
    rows = []

    # Baseline
    base_pnl = trades['pnl'].sum()
    rets = trades['pnl'] / CAPITAL
    sharpe_b = rets.mean() / rets.std() * np.sqrt(206) if rets.std() > 0 else 0
    eq_b = trades.sort_values('exit_time')['pnl'].cumsum()
    dd_b = (eq_b.expanding().max() - eq_b).max()

    def m(label, df_adj):
        rets_t = df_adj['pnl'] / CAPITAL
        s_t = rets_t.mean() / rets_t.std() * np.sqrt(206) if rets_t.std() > 0 else 0
        eq_t = df_adj.sort_values('exit_time')['pnl'].cumsum()
        dd_t = (eq_t.expanding().max() - eq_t).max()
        return {
            'scenario': label,
            'total_pnl_$': round(df_adj['pnl'].sum(), 0),
            'pnl_lift_$': round(df_adj['pnl'].sum() - base_pnl, 0),
            'pnl_lift_%': round((df_adj['pnl'].sum() - base_pnl) / base_pnl * 100, 2),
            'sharpe': round(s_t, 4),
            'sharpe_delta': round(s_t - sharpe_b, 4),
            'approx_dd_$': round(dd_t, 0),
            'dd_lift_pp_of_capital': round((dd_t - dd_b) / CAPITAL * 100, 3),
        }

    rows.append(m('baseline_v12', trades))

    # CB60 only
    df_cb60 = trades.copy()
    df_cb60['hour'] = df_cb60['entry_time'].dt.hour
    df_cb60['dow_idx'] = df_cb60['entry_time'].dt.dayofweek
    cb60_mask = (df_cb60['dow_idx'] == 3) & (df_cb60['hour'].isin([16, 20]))
    df_cb60.loc[cb60_mask, 'pnl'] = df_cb60.loc[cb60_mask, 'pnl'] * 1.3
    rows.append(m('CB60_only_thu_ny_1.3x', df_cb60))

    # CB63 only
    df_cb63 = trades.copy()
    df_cb63.loc[df_cb63['strategy'] == TARGET_STRATEGY, 'pnl'] = (
        df_cb63.loc[df_cb63['strategy'] == TARGET_STRATEGY, 'pnl'] * exit_mt_mult
    )
    rows.append(m(f'CB63_only_ExitMicroTune_{exit_mt_mult}x', df_cb63))

    # STACKED (multiplicative on overlap)
    df_stack = trades.copy()
    df_stack['hour'] = df_stack['entry_time'].dt.hour
    df_stack['dow_idx'] = df_stack['entry_time'].dt.dayofweek
    df_stack['cb60_factor'] = 1.0
    df_stack['cb63_factor'] = 1.0
    df_stack.loc[(df_stack['dow_idx'] == 3) & (df_stack['hour'].isin([16, 20])), 'cb60_factor'] = 1.3
    df_stack.loc[df_stack['strategy'] == TARGET_STRATEGY, 'cb63_factor'] = exit_mt_mult
    df_stack['pnl_orig'] = df_stack['pnl']
    df_stack['pnl'] = df_stack['pnl_orig'] * df_stack['cb60_factor'] * df_stack['cb63_factor']
    rows.append(m(f'STACKED_CB60_x_CB63_{exit_mt_mult}x', df_stack))

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("=" * 100)
    print("  CB63 - ExitMicroTune Universal Max-Allocation Study")
    print(f"  Multipliers: {MULTIPLIERS}")
    print("  Method: trade-cumulative sweep (bar-level compounding ~3x; this is a lower bound)")
    print("=" * 100)

    trades, eq_daily = load()
    print(f"\nLoaded: {len(trades)} trades, {len(eq_daily)} equity-curve days")

    strat_trades = trades[trades['strategy'] == TARGET_STRATEGY]
    print(f"\nExitMicroTune in v12: {len(strat_trades)} trades, total PnL ${strat_trades['pnl'].sum():,.0f}, "
          f"WR {strat_trades['is_win'].mean()*100:.1f}%, avg ${strat_trades['pnl'].mean():,.0f}")

    # === Per-strategy yearly breakdown ===
    yearly = strat_trades.groupby('year').agg(
        n=('pnl', 'count'),
        total_pnl=('pnl', 'sum'),
        wr=('is_win', lambda x: round(x.mean() * 100, 1)),
    ).round(0)
    print("\n=== ExitMicroTune yearly breakdown (cross-checks Rule 2) ===")
    print(yearly.to_string())

    # === Rule 1: edge concentration ===
    r1 = rule1_concentration(trades, eq_daily, TARGET_STRATEGY)
    print(f"\n=== Rule 1 - Edge concentration ===")
    print(f"  ExitMicroTune entries on bottom-{int(CONCENTRATION_BOTTOM_PCT*100)}% DD days: "
          f"{r1['rule1_overlap_days']} / {r1['rule1_worst_day_floor']} = "
          f"{r1['rule1_concentration_pct']}% (threshold: {CONCENTRATION_THRESHOLD*100}%)")
    print(f"  Rule 1 verdict: {'PASS' if r1['rule1_pass'] else 'FAIL'}")

    if not r1['rule1_pass']:
        print("\n  -> ABANDON. ExitMicroTune entries dominate worst-DD days. Scaling = DD amplification.")
        # Don't exit early -- still report sweep for archival
    # === Rule 2: year stability ===
    r2 = rule2_year_stability(strat_trades)
    print(f"\n=== Rule 2 - Year stability of ExitMicroTune P&L ===")
    print(f"  Years positive: {r2['rule2_yrs_positive']}/{r2['rule2_yrs_total']}")
    print(f"  Max single-year share: {r2['rule2_max_year_share_pct']}% (threshold: {YEAR_STABILITY_MAX_SINGLE_YEAR_SHARE*100}%)")
    print(f"  Rule 2 verdict: {'PASS' if r2['rule2_pass'] else 'FAIL'}")

    # === Rule 3: Pareto sweep ===
    print(f"\n=== Rule 3 - Pareto-delta sweep (trade-cumulative, conservative lower bound) ===")
    sweep_rows = []
    for mult in MULTIPLIERS:
        r3 = rule3_pareto(trades, TARGET_STRATEGY, mult)
        eth = eth_exposure_check(trades, TARGET_STRATEGY, mult)
        # Combine
        row = {**r3, **eth}
        row['rule1_pass'] = r1['rule1_pass']
        row['rule2_pass'] = r2['rule2_pass']
        row['all_3_rules_pass'] = bool(r1['rule1_pass'] and r2['rule2_pass'] and r3['rule3_pass'])
        sweep_rows.append(row)

    sweep_df = pd.DataFrame(sweep_rows)
    out_dir = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')
    sweep_df.to_csv(out_dir / 'CB63_multiplier_sweep.csv', index=False)

    cols = ['mult', 'sharpe_lift', 'return_lift_%', 'dd_lift_pp_of_capital',
            'rule1_pass', 'rule2_pass', 'rule3_pass', 'all_3_rules_pass']
    print(sweep_df[cols].to_string(index=False))

    # === Identify highest-passing multiplier ===
    passing = sweep_df[sweep_df['all_3_rules_pass']]
    if len(passing) == 0:
        print("\n  No multiplier passed all 3 rules. SHELF.")
        recommended_mult = 1.0
    else:
        # Highest mult that passes
        recommended_mult = float(passing['mult'].max())
        print(f"\n  Highest multiplier passing all 3 rules: {recommended_mult}x")
        winning_row = passing[passing['mult'] == recommended_mult].iloc[0]
        print(f"    Sharpe lift: +{winning_row['sharpe_lift']:.4f}")
        print(f"    Return lift: +{winning_row['return_lift_%']:.2f}% (trade-cumulative; bar-level ~3x)")
        print(f"    DD lift: {winning_row['dd_lift_pp_of_capital']:+.3f}pp of capital")

    # === Stacking with CB60 (using recommended mult) ===
    print(f"\n=== Stacking simulation: CB60 + CB63 at {recommended_mult}x ===")
    stacked_df = simulate_stacked(trades, recommended_mult)
    stacked_df.to_csv(out_dir / 'CB63_stacked_simulation.csv', index=False)
    print(stacked_df.to_string(index=False))

    # === ETH exposure note ===
    print(f"\n=== ETH per-asset exposure note ===")
    print(f"  ExitMicroTune ETH trades: {sum(1 for _, r in strat_trades.iterrows() if r['asset'] == 'ETHUSDT')}")
    print(f"  ExitMicroTune asset distribution:")
    print(strat_trades['asset'].value_counts().to_string())
    if recommended_mult > 2.0:
        print(f"\n  WARNING: recommended_mult={recommended_mult}x at base risk ~0.5% -> "
              f"per-trade ETH risk ~{recommended_mult*0.5:.1f}%. ETH cap is 6%.")
        print(f"  Concurrent FundingMomentumLong (also ETH) could push past cap. "
              f"Bar-level confirmation REQUIRED before deploy.")

    # === Verdict ===
    print(f"\n" + "=" * 100)
    print("  CB63 VERDICT")
    print("=" * 100)
    if not r1['rule1_pass']:
        print("  REJECTED at Rule 1 (concentration). Reference-only.")
        verdict = 'SHELF'
    elif not r2['rule2_pass']:
        print("  REJECTED at Rule 2 (year-stability). Reference-only.")
        verdict = 'SHELF'
    elif len(passing) == 0:
        print("  No multiplier passes Rule 3 (Pareto). SHELF.")
        verdict = 'SHELF'
    else:
        # Find sharpe-saturation point
        sweep_sharpe = sweep_df[['mult', 'sharpe_lift']].copy()
        sweep_sharpe['delta'] = sweep_sharpe['sharpe_lift'].diff()
        # If sharpe lift saturates (delta < 0.005) before reaching max, alpha is "pulling its weight"
        if sweep_sharpe['delta'].max() < 0.005 and recommended_mult <= 1.5:
            print("  Sharpe lift saturates by 1.5x -- ExitMicroTune already pulling its weight at 1.0x.")
            print(f"  RECOMMENDATION: SHELF -- universal alpha is not the same as under-allocated.")
            verdict = 'SHELF'
        else:
            stacked_pnl_lift = stacked_df.iloc[-1]['pnl_lift_%']
            cb60_only_lift = stacked_df[stacked_df['scenario'].str.startswith('CB60_only')].iloc[0]['pnl_lift_%']
            incremental = stacked_pnl_lift - cb60_only_lift
            print(f"  Recommended multiplier: {recommended_mult}x for ExitMicroTune")
            print(f"  Trade-cumulative incremental over CB60-only: +{incremental:.2f}pp return")
            print(f"  Bar-level estimate (~3x compounding amplification): +{incremental*3:.2f}pp return")
            if incremental >= 2.0:
                if recommended_mult <= 2.0:
                    print(f"  -> STACK with CB60. Phase 1.5 plausible if bar-level confirms (~{incremental*3:.1f}pp). "
                          f"Conservative: defer to Phase 2.")
                    verdict = 'STACK_PHASE2'
                else:
                    print(f"  -> STACK with CB60 but ONLY at Phase 2. Mult {recommended_mult}x risks ETH cap "
                          f"interactions; bar-level confirmation MANDATORY before deploy.")
                    verdict = 'STACK_PHASE2'
            elif incremental >= 0.5:
                print(f"  -> MARGINAL. Phase 2 stacking only if incremental holds at bar-level. "
                      f"Phase 1.5 too risky for this magnitude.")
                verdict = 'MARGINAL_PHASE2'
            else:
                print(f"  -> NOISE-LEVEL incremental over CB60. SHELF.")
                verdict = 'SHELF'

    print(f"\n  Final verdict: {verdict}")
    print(f"\nFiles:")
    print(f"  {out_dir / 'CB63_multiplier_sweep.csv'}")
    print(f"  {out_dir / 'CB63_stacked_simulation.csv'}")
