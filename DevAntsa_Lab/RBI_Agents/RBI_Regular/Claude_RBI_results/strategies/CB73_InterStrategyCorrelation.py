"""
CB73 - Inter-Strategy Correlation Gate (Cat I #4)
===================================================
When 3+ strategies signal entry in the same direction at the same bar:
  Hypothesis A: high conviction -> boost size
  Hypothesis B: crowding -> block / down-scale
  Null: simultaneous fires are uncorrelated with future P&L

Method:
  - Find all entry-bars where 3+ trades fired same-direction same-time.
  - Compute the "co-fire" cell's WR, avg P&L, total P&L.
  - Compare to baseline (singleton entries).
  - Apply codified gauntlet at +1.3x boost AND 0.7x cut to find directional answer.

Cell-size check first: how many co-fire entries exist? If <2% of trades, the cell
is too small for meaningful test. If >25%, cell-size principle violation.
"""
import pandas as pd
import numpy as np
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
EQUITY_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_equity_v12.csv'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

CAPITAL = 200_000
DD_TOLERANCE_PP = 1.0
N_COFIRE_THRESHOLD = 3   # 3+ same-direction same-bar = co-fire event


def load():
    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    trades['year'] = trades['entry_time'].dt.year
    trades['is_win'] = trades['pnl'] > 0
    eq = pd.read_csv(EQUITY_CSV, parse_dates=['time'])
    eq['date'] = (eq['time'].dt.tz_localize(None).dt.date
                  if eq['time'].dt.tz is not None
                  else eq['time'].dt.date)
    eq_daily = eq.groupby('date')['equity'].last().reset_index()
    eq_daily['daily_ret'] = eq_daily['equity'].pct_change()
    return trades, eq_daily


def find_cofire_trades(trades: pd.DataFrame, n_threshold: int) -> pd.DataFrame:
    """For each entry_time + direction combo, count how many strategies fired.
    A trade is part of a 'co-fire' if its (entry_time, direction) has >= n_threshold
    distinct strategies."""
    grouped = trades.groupby(['entry_time', 'direction']).agg(
        n_strategies=('strategy', 'nunique')
    ).reset_index()
    cofire_keys = grouped[grouped['n_strategies'] >= n_threshold][['entry_time', 'direction']]
    cofire_keys['is_cofire'] = True
    merged = trades.merge(cofire_keys, on=['entry_time', 'direction'], how='left')
    merged['is_cofire'] = merged['is_cofire'].fillna(False)
    return merged


def rule1_concentration(eligible_dates: set, eq_daily: pd.DataFrame) -> dict:
    n_days = len(eq_daily.dropna(subset=['daily_ret']))
    bottom_n = max(1, int(n_days * 0.05))
    worst = eq_daily.dropna(subset=['daily_ret']).nsmallest(bottom_n, 'daily_ret')
    worst_dates = set(worst['date'].tolist())
    overlap = worst_dates & eligible_dates
    conc = len(overlap) / bottom_n if bottom_n > 0 else 0
    return {'pass': bool(conc <= 0.20), 'conc_pct': round(conc * 100, 1)}


def rule2_year_stability(extra_pnl_by_year: pd.Series) -> dict:
    if len(extra_pnl_by_year) == 0:
        return {'pass': False, 'yrs_pos': 0, 'max_share_pct': 0.0}
    yrs_pos = int((extra_pnl_by_year > 0).sum())
    total = extra_pnl_by_year.sum()
    max_share = extra_pnl_by_year.abs().max() / abs(total) if total != 0 else float('inf')
    return {
        'pass': bool(yrs_pos >= 4 and max_share <= 0.60),
        'yrs_pos': yrs_pos,
        'yrs_total': int(len(extra_pnl_by_year)),
        'max_share_pct': round(max_share * 100, 1) if max_share != float('inf') else 999.9,
        'breakdown': {int(k): round(v, 0) for k, v in extra_pnl_by_year.items()},
    }


def rule3_pareto(baseline: pd.DataFrame, scaled_pnl: pd.Series) -> dict:
    rets_b = baseline['pnl'] / CAPITAL
    rets_t = scaled_pnl / CAPITAL
    sharpe_b = rets_b.mean() / rets_b.std() * np.sqrt(206) if rets_b.std() > 0 else 0
    sharpe_t = rets_t.mean() / rets_t.std() * np.sqrt(206) if rets_t.std() > 0 else 0
    eq_b = baseline.sort_values('exit_time')['pnl'].cumsum()
    treatment = baseline.copy(); treatment['pnl'] = scaled_pnl.values
    eq_t = treatment.sort_values('exit_time')['pnl'].cumsum()
    dd_b = (eq_b.expanding().max() - eq_b).max()
    dd_t = (eq_t.expanding().max() - eq_t).max()
    return {
        'pass': bool(sharpe_t >= sharpe_b and scaled_pnl.sum() >= baseline['pnl'].sum()
                    and (dd_t - dd_b) <= DD_TOLERANCE_PP / 100 * CAPITAL),
        'sharpe_lift': round(sharpe_t - sharpe_b, 4),
        'return_lift_$': round(scaled_pnl.sum() - baseline['pnl'].sum(), 0),
        'return_lift_pct': round((scaled_pnl.sum() - baseline['pnl'].sum()) / baseline['pnl'].sum() * 100, 3),
        'dd_lift_pp': round((dd_t - dd_b) / CAPITAL * 100, 3),
    }


if __name__ == "__main__":
    print("=" * 100)
    print(f"  CB73 - Inter-Strategy Correlation Gate (>= {N_COFIRE_THRESHOLD} same-dir same-bar)")
    print("=" * 100)

    trades, eq_daily = load()
    print(f"\n  {len(trades)} trades loaded")

    # Identify co-fire trades
    enriched = find_cofire_trades(trades, N_COFIRE_THRESHOLD)
    cofire = enriched[enriched['is_cofire']]
    singleton = enriched[~enriched['is_cofire']]

    n_total = len(enriched)
    n_cofire = len(cofire)
    pct = n_cofire / n_total * 100
    print(f"\n  Co-fire trades (>={N_COFIRE_THRESHOLD} same-dir same-bar): {n_cofire} "
          f"({pct:.1f}% of trades)")
    print(f"  Singleton trades: {len(singleton)} ({(1-pct/100)*100:.1f}%)")

    # Cell-size principle check
    if pct < 2.0:
        print(f"\n  Cell too small ({pct:.1f}% < 2% threshold). Cannot test meaningfully.")
        verdict = 'SHELF_TOO_SMALL'
        pd.DataFrame([{'verdict': verdict, 'cofire_n': n_cofire, 'cofire_pct': round(pct, 2)}]).to_csv(
            OUT_DIR / 'CB73_verdict.csv', index=False)
        import sys
        sys.exit(0)
    elif pct > 25.0:
        print(f"\n  Cell too large ({pct:.1f}% > 25%). Behaves like global scale change.")

    # Compare cell vs singleton P&L profile
    print(f"\n=== Cell vs singleton P&L profile ===")
    print(f"  Co-fire:    n={n_cofire:>4d}  total ${cofire['pnl'].sum():>12,.0f}  "
          f"avg ${cofire['pnl'].mean():>8,.0f}  WR {cofire['is_win'].mean()*100:.1f}%")
    print(f"  Singleton:  n={len(singleton):>4d}  total ${singleton['pnl'].sum():>12,.0f}  "
          f"avg ${singleton['pnl'].mean():>8,.0f}  WR {singleton['is_win'].mean()*100:.1f}%")

    # Per-direction breakdown
    print(f"\n=== Co-fire by direction ===")
    for d in ['LONG', 'SHORT']:
        sub = cofire[cofire['direction'] == d]
        if len(sub) > 0:
            print(f"  {d}: n={len(sub):>4d} total ${sub['pnl'].sum():>10,.0f} "
                  f"avg ${sub['pnl'].mean():>8,.0f} WR {sub['is_win'].mean()*100:.1f}%")

    # === Apply gauntlet to BOTH boost (1.3x) and cut (0.7x) ===
    eligible_mask = enriched['is_cofire']
    eligible_dates = set(cofire['entry_time'].dt.tz_localize(None).dt.date.tolist()
                         if cofire['entry_time'].dt.tz is not None
                         else cofire['entry_time'].dt.date.tolist())

    print(f"\n=== Gauntlet results ===")
    rows = []
    for mult, label in [(1.3, 'BOOST_1.3x'), (1.0, 'NEUTRAL'), (0.7, 'CUT_0.7x'), (0.0, 'BLOCK')]:
        scaled = enriched['pnl'].copy()
        scaled.loc[eligible_mask] = enriched.loc[eligible_mask, 'pnl'] * mult
        extra_by_year = (enriched.loc[eligible_mask, 'pnl'] * (mult - 1)).groupby(
            enriched.loc[eligible_mask, 'year']).sum()

        r1 = rule1_concentration(eligible_dates, eq_daily)
        r2 = rule2_year_stability(extra_by_year)
        r3 = rule3_pareto(enriched, scaled)
        all_pass = bool(r1['pass'] and r2['pass'] and r3['pass'])
        rows.append({
            'treatment': label,
            'mult': mult,
            'r1_pass': r1['pass'],
            'r1_conc_pct': r1['conc_pct'],
            'r2_pass': r2['pass'],
            'r2_yrs_pos': r2['yrs_pos'],
            'r2_max_share_pct': r2['max_share_pct'],
            'r3_pass': r3['pass'],
            'r3_sharpe_lift': r3['sharpe_lift'],
            'r3_return_lift_$': r3['return_lift_$'],
            'r3_return_lift_pct': r3['return_lift_pct'],
            'r3_dd_lift_pp': r3['dd_lift_pp'],
            'all_3_pass': all_pass,
        })

    res_df = pd.DataFrame(rows)
    print(res_df.to_string(index=False))
    res_df.to_csv(OUT_DIR / 'CB73_gauntlet.csv', index=False)

    # === Verdict ===
    print("\n" + "=" * 100)
    print("  CB73 VERDICT")
    print("=" * 100)
    passing = res_df[res_df['all_3_pass']]
    if len(passing) == 0:
        verdict = 'SHELF'
        print(f"  No treatment passes all 3 rules. SHELF — co-fires are not exploitable.")
    else:
        winner = passing.sort_values('r3_sharpe_lift', ascending=False).iloc[0]
        if abs(winner['r3_return_lift_pct']) >= 0.5:
            verdict = 'SHIP_PHASE2'
            print(f"  {winner['treatment']}: passes gauntlet with material lift.")
            print(f"    Sharpe lift {winner['r3_sharpe_lift']:+.4f}, "
                  f"Return lift {winner['r3_return_lift_pct']:+.2f}%, "
                  f"DD {winner['r3_dd_lift_pp']:+.3f}pp")
        else:
            verdict = 'NOISE'
            print(f"  {winner['treatment']}: passes but lift is noise-level. SHELF.")

    pd.DataFrame([{'verdict': verdict, 'cofire_n': n_cofire, 'cofire_pct': round(pct, 2)}]).to_csv(
        OUT_DIR / 'CB73_verdict.csv', index=False)

    print("\nFiles:")
    print(f"  {OUT_DIR / 'CB73_gauntlet.csv'}")
    print(f"  {OUT_DIR / 'CB73_verdict.csv'}")
