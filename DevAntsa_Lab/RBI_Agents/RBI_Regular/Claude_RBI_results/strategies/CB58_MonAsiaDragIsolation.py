"""
CB58 - Monday-ASIA Drag Isolation (Cat I #9)
CB56 surfaced Mon-ASIA as the worst single DoW x session cell in the v12 backtest:
  - 92 trades, -$205K total, 46.7% WR, avg -$2,229.
  - Mon-EU recovers to +$161K on 30 trades (70% WR).
  - Pattern hypothesis: weekend-overhang reversal entries that fail.

This batch DECOMPOSES the drag to determine if it's:
  (a) one strategy bleeding (target that strategy)
  (b) broad pattern across strategies (justify a portfolio-wide scaler)
  (c) calendar artifact (specific year/quarter, not a real edge to filter)

Then prototypes RISK-SCALER (not gate) scenarios on Mon-ASIA:
  - Compute portfolio P&L delta + DD impact at 0.5x / 0.7x / 0x (skip).
  - Per the SCALER-not-GATE rule: avoid full skip; test 0.5x as the headline.

ANALYSIS ONLY. Reference-only output per Phase 1 roadmap.
"""
import pandas as pd
import numpy as np
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'

DOW_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
HOUR_TO_SESSION = {0: 'ASIA', 4: 'ASIA', 8: 'ASIA', 12: 'EU', 16: 'NY', 20: 'NY'}


def load():
    df = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    df['hour'] = df['entry_time'].dt.hour
    df['session'] = df['hour'].apply(lambda h: HOUR_TO_SESSION.get(int(h), 'OTHER'))
    df['dow_idx'] = df['entry_time'].dt.dayofweek
    df['dow'] = df['dow_idx'].map(lambda i: DOW_NAMES[i])
    df['year'] = df['entry_time'].dt.year
    df['quarter'] = df['entry_time'].dt.tz_localize(None).dt.to_period('Q').astype(str) \
        if df['entry_time'].dt.tz is not None else df['entry_time'].dt.to_period('Q').astype(str)
    df['is_win'] = df['pnl'] > 0
    return df


if __name__ == "__main__":
    df = load()
    print("=" * 90)
    print("  CB58  Monday-ASIA Drag Isolation (Cat I #9)")
    print(f"  Data: v12 portfolio backtest, {len(df)} trades")
    print(f"  Range: {df['entry_time'].min()}  to  {df['entry_time'].max()}")
    print("=" * 90)

    mon_asia = df[(df['dow'] == 'Mon') & (df['session'] == 'ASIA')]
    print(f"\nMon-ASIA pool: {len(mon_asia)} trades, total ${mon_asia['pnl'].sum():,.0f}, "
          f"WR {mon_asia['is_win'].mean()*100:.1f}%, avg ${mon_asia['pnl'].mean():,.0f}")

    # 1. Per-strategy decomposition
    print("\n=== 1. Mon-ASIA by strategy (concentration check) ===")
    strat_decomp = mon_asia.groupby('strategy').agg(
        n=('pnl', 'count'),
        total_pnl=('pnl', 'sum'),
        avg_pnl=('pnl', 'mean'),
        wr=('is_win', lambda x: x.mean() * 100),
        median_pnl=('pnl', 'median'),
    ).round(1).sort_values('total_pnl')  # ascending - worst first
    strat_decomp['pnl_share_%'] = (strat_decomp['total_pnl'] / mon_asia['pnl'].sum() * 100).round(1)
    print(strat_decomp.to_string())

    losers = strat_decomp[strat_decomp['total_pnl'] < 0]
    winners = strat_decomp[strat_decomp['total_pnl'] > 0]
    print(f"\nLosing strategies on Mon-ASIA: {len(losers)} (total ${losers['total_pnl'].sum():,.0f})")
    print(f"Winning strategies on Mon-ASIA: {len(winners)} (total ${winners['total_pnl'].sum():,.0f})")
    if len(strat_decomp) > 0 and strat_decomp['total_pnl'].sum() < 0:
        worst1_share = strat_decomp.iloc[0]['total_pnl'] / strat_decomp['total_pnl'].sum() * 100
        worst2_share = strat_decomp.iloc[:2]['total_pnl'].sum() / strat_decomp['total_pnl'].sum() * 100
        print(f"Worst-1 strategy carries {worst1_share:.1f}% of Mon-ASIA loss")
        print(f"Worst-2 strategies carry {worst2_share:.1f}% of Mon-ASIA loss")

    # 1b. Strategy WR drag vs that strategy's overall WR
    print("\n=== 1b. Mon-ASIA WR vs strategy's overall WR (drag attribution) ===")
    rows = []
    for strat in strat_decomp.index:
        all_strat = df[df['strategy'] == strat]
        ma_strat = mon_asia[mon_asia['strategy'] == strat]
        rows.append({
            'strategy': strat,
            'all_n': len(all_strat),
            'all_wr': round(all_strat['is_win'].mean() * 100, 1),
            'all_avg': round(all_strat['pnl'].mean(), 0),
            'mon_asia_n': len(ma_strat),
            'mon_asia_wr': round(ma_strat['is_win'].mean() * 100, 1) if len(ma_strat) else 0,
            'mon_asia_avg': round(ma_strat['pnl'].mean(), 0) if len(ma_strat) else 0,
            'wr_drag': round(ma_strat['is_win'].mean() * 100 - all_strat['is_win'].mean() * 100, 1)
                       if len(ma_strat) else 0,
            'avg_lift_x': round(ma_strat['pnl'].mean() / all_strat['pnl'].mean(), 2)
                          if all_strat['pnl'].mean() != 0 and len(ma_strat) else float('nan'),
        })
    print(pd.DataFrame(rows).to_string(index=False))

    # 2. Per-asset
    print("\n=== 2. Mon-ASIA by asset ===")
    asset_decomp = mon_asia.groupby('asset').agg(
        n=('pnl', 'count'),
        total_pnl=('pnl', 'sum'),
        avg_pnl=('pnl', 'mean'),
        wr=('is_win', lambda x: x.mean() * 100),
    ).round(1).sort_values('total_pnl')
    print(asset_decomp.to_string())

    # 3. Per-year stability
    print("\n=== 3. Mon-ASIA by year (stability check) ===")
    year_decomp = mon_asia.groupby('year').agg(
        n=('pnl', 'count'),
        total_pnl=('pnl', 'sum'),
        avg_pnl=('pnl', 'mean'),
        wr=('is_win', lambda x: round(x.mean() * 100, 1)),
    ).round(0)
    print(year_decomp.to_string())

    # 4. Per-quarter
    print("\n=== 4. Mon-ASIA by quarter ===")
    qtr_decomp = mon_asia.groupby('quarter').agg(
        n=('pnl', 'count'),
        total_pnl=('pnl', 'sum'),
        wr=('is_win', lambda x: round(x.mean() * 100, 1)),
    ).round(0)
    qtr_decomp['cum_pnl'] = qtr_decomp['total_pnl'].cumsum()
    print(qtr_decomp.to_string())

    # 5. Mon-ASIA hour split (00 vs 04 vs 08 UTC)
    print("\n=== 5. Mon-ASIA hour split (00 / 04 / 08 UTC) ===")
    rows = []
    for h in [0, 4, 8]:
        sub = mon_asia[mon_asia['hour'] == h]
        rows.append({
            'hour_utc': h,
            'n': len(sub),
            'total_pnl': round(sub['pnl'].sum(), 0),
            'avg_pnl': round(sub['pnl'].mean(), 0) if len(sub) else 0,
            'wr': round(sub['is_win'].mean() * 100, 1) if len(sub) else 0,
        })
    print(pd.DataFrame(rows).to_string(index=False))

    # 6. Risk-scaler simulations: REDUCE Mon-ASIA size (and full-skip benchmark)
    print("\n=== 6. Risk-scaler simulations: REDUCE Mon-ASIA entry size ===")
    capital = 1_000_000
    baseline_pnl = df['pnl'].sum()
    rets = df['pnl'] / capital
    baseline_sharpe = rets.mean() / rets.std() * np.sqrt(206) if rets.std() > 0 else 0
    df_sorted = df.sort_values('exit_time').reset_index(drop=True)
    eq = df_sorted['pnl'].cumsum()
    baseline_dd = (eq.expanding().max() - eq).max()
    baseline_wr = (df['pnl'] > 0).mean() * 100

    print(f"  baseline: total ${baseline_pnl:,.0f}, sharpe ~{baseline_sharpe:.2f}, "
          f"approx-DD ${baseline_dd:,.0f}, WR {baseline_wr:.1f}%")

    rows = []
    rows.append({
        'scenario': 'baseline',
        'mon_asia_mult': 1.0,
        'total_pnl': round(baseline_pnl, 0),
        'pnl_lift': 0,
        'pnl_lift_%': 0.0,
        'approx_sharpe': round(baseline_sharpe, 3),
        'approx_dd': round(baseline_dd, 0),
        'dd_change_%': 0.0,
    })

    for mult in [0.7, 0.5, 0.3, 0.0]:
        adj = df.copy()
        mask = (adj['dow'] == 'Mon') & (adj['session'] == 'ASIA')
        if mult == 0.0:
            # Skip entirely
            adj = adj[~mask].copy()
        else:
            adj.loc[mask, 'pnl'] = adj.loc[mask, 'pnl'] * mult
        adj_pnl = adj['pnl'].sum()
        rets2 = adj['pnl'] / capital
        sharpe2 = rets2.mean() / rets2.std() * np.sqrt(206) if rets2.std() > 0 else 0
        adj_sorted = adj.sort_values('exit_time').reset_index(drop=True)
        eq2 = adj_sorted['pnl'].cumsum()
        dd2 = (eq2.expanding().max() - eq2).max()
        rows.append({
            'scenario': f'Mon-ASIA x {mult}',
            'mon_asia_mult': mult,
            'total_pnl': round(adj_pnl, 0),
            'pnl_lift': round(adj_pnl - baseline_pnl, 0),
            'pnl_lift_%': round((adj_pnl - baseline_pnl) / baseline_pnl * 100, 1),
            'approx_sharpe': round(sharpe2, 3),
            'approx_dd': round(dd2, 0),
            'dd_change_%': round((dd2 - baseline_dd) / baseline_dd * 100, 1),
        })
    print(pd.DataFrame(rows).to_string(index=False))

    # 7. Edge attribution
    print("\n=== 7. Edge attribution: WR drag vs avg-LOSS size ===")
    overall_wr = (df['pnl'] > 0).mean() * 100
    overall_avg = df['pnl'].mean()
    overall_avg_win = df.loc[df['pnl'] > 0, 'pnl'].mean()
    overall_avg_loss = df.loc[df['pnl'] <= 0, 'pnl'].mean()

    ma_wr = (mon_asia['pnl'] > 0).mean() * 100
    ma_avg = mon_asia['pnl'].mean()
    ma_avg_win = mon_asia.loc[mon_asia['pnl'] > 0, 'pnl'].mean()
    ma_avg_loss = mon_asia.loc[mon_asia['pnl'] <= 0, 'pnl'].mean()

    print(f"             {'Overall':>14} | {'Mon-ASIA':>14} | {'Drag':>10}")
    print(f"  WR:        {overall_wr:>13.1f}% | {ma_wr:>13.1f}% | {ma_wr - overall_wr:>+9.1f}pp")
    print(f"  avg PnL:   ${overall_avg:>12,.0f} | ${ma_avg:>12,.0f} | ${ma_avg - overall_avg:>+9,.0f}")
    print(f"  avg WIN:   ${overall_avg_win:>12,.0f} | ${ma_avg_win:>12,.0f} | ${ma_avg_win - overall_avg_win:>+9,.0f}")
    print(f"  avg LOSS:  ${overall_avg_loss:>12,.0f} | ${ma_avg_loss:>12,.0f} | ${ma_avg_loss - overall_avg_loss:>+9,.0f}")

    # 8. Cross-check: how does Mon-ASIA compare on "is the loser tail fatter"?
    print("\n=== 8. Loss tail comparison (is the drag fat-tail or just lower WR?) ===")
    pct = [50, 75, 90, 95, 99]
    overall_q = np.percentile(df['pnl'], pct)
    ma_q = np.percentile(mon_asia['pnl'], pct)
    for p, oq, mq in zip(pct, overall_q, ma_q):
        print(f"  p{p:>2}: overall ${oq:>12,.0f}    Mon-ASIA ${mq:>12,.0f}")
    print(f"  worst trade overall: ${df['pnl'].min():,.0f} ({df.loc[df['pnl'].idxmin(), 'strategy']})")
    print(f"  worst Mon-ASIA:      ${mon_asia['pnl'].min():,.0f} "
          f"({mon_asia.loc[mon_asia['pnl'].idxmin(), 'strategy']})")

    # 9. Save outputs
    out_dir = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')
    strat_decomp.to_csv(out_dir / 'CB58_mon_asia_strategy.csv')
    year_decomp.to_csv(out_dir / 'CB58_mon_asia_year.csv')
    qtr_decomp.to_csv(out_dir / 'CB58_mon_asia_quarter.csv')
    print(f"\nDecompositions written to {out_dir}\\CB58_*.csv")

    # 10. Verdict
    print("\n" + "=" * 90)
    print("  VERDICT")
    print("=" * 90)
    yrs_negative = (year_decomp['total_pnl'] < 0).sum()
    yrs_total = len(year_decomp)
    qtrs_negative = (qtr_decomp['total_pnl'] < 0).sum()
    qtrs_total = len(qtr_decomp)
    print(f"  Years negative:           {yrs_negative}/{yrs_total}")
    print(f"  Quarters negative:        {qtrs_negative}/{qtrs_total}")

    drags = []
    for strat in strat_decomp.index:
        all_strat = df[df['strategy'] == strat]
        ma_strat = mon_asia[mon_asia['strategy'] == strat]
        if len(ma_strat) >= 3:
            d = ma_strat['is_win'].mean() * 100 - all_strat['is_win'].mean() * 100
            drags.append((strat, d, len(ma_strat), ma_strat['pnl'].sum()))
    drags.sort(key=lambda x: x[1])
    print(f"  Strategies with WR DRAG on Mon-ASIA (>= 3 trades):")
    for strat, d, n, p in drags:
        marker = "-" if d < -5 else ("+" if d > 5 else "=")
        print(f"    {marker} {strat:<25} WR_drag {d:+5.1f}pp on {n} trades, total ${p:,.0f}")

    if yrs_negative >= yrs_total - 1 and qtrs_negative / qtrs_total > 0.5:
        print("\n  -> STABLE CROSS-YEAR DRAG. 0.5x or 0.7x scaler candidate, gauntlet test next.")
    elif yrs_negative >= yrs_total / 2:
        print("\n  -> MODERATE STABILITY. Some years pull positive; scaler needs walk-forward.")
    else:
        print("\n  -> NOT STABLE. Drag may be a calendar artifact (specific year).")
