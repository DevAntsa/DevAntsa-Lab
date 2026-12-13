"""
CB57 - Thursday NY-session Isolation (Cat I #8)
CB56 surfaced Thu-NY as the highest-quality DoW x session cell in the entire
v12 backtest matrix:
  - 80 trades, 72.5% WR, avg $4,528, total $362K (86% of Thu PnL on 50% Thu trades).
  - Highest WR + highest avg-PnL cell of all 21 (DoW x session) cells.

This batch DECOMPOSES that finding to determine if it's:
  (a) one strategy carrying the cell (concentration risk -> reject as edge)
  (b) broad across strategies (genuine session-of-day alpha)
  (c) timestamp artifact (e.g., specific calendar window)

If genuine: prototype risk-scaler scenarios:
  - Boost Thu-NY entries 1.3x / 1.5x / 2.0x (size, not rules)
  - Compute portfolio P&L delta + DD impact

ANALYSIS ONLY. No code change to live strategies. Reference output only.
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
    df['quarter'] = df['entry_time'].dt.to_period('Q').astype(str)
    df['is_win'] = df['pnl'] > 0
    return df


if __name__ == "__main__":
    df = load()
    print("=" * 90)
    print("  CB57  Thursday-NY Isolation (Cat I #8)")
    print(f"  Data: v12 portfolio backtest, {len(df)} trades")
    print(f"  Range: {df['entry_time'].min()}  to  {df['entry_time'].max()}")
    print("=" * 90)

    thu_ny = df[(df['dow'] == 'Thu') & (df['session'] == 'NY')]
    print(f"\nThu-NY pool: {len(thu_ny)} trades, total ${thu_ny['pnl'].sum():,.0f}, "
          f"WR {thu_ny['is_win'].mean()*100:.1f}%, avg ${thu_ny['pnl'].mean():,.0f}")

    # 1. Per-strategy decomposition
    print("\n=== 1. Thu-NY by strategy (concentration check) ===")
    strat_decomp = thu_ny.groupby('strategy').agg(
        n=('pnl', 'count'),
        total_pnl=('pnl', 'sum'),
        avg_pnl=('pnl', 'mean'),
        wr=('is_win', lambda x: x.mean() * 100),
        median_pnl=('pnl', 'median'),
    ).round(1).sort_values('total_pnl', ascending=False)
    strat_decomp['pnl_share_%'] = (strat_decomp['total_pnl'] / thu_ny['pnl'].sum() * 100).round(1)
    print(strat_decomp.to_string())

    # Top-1 / top-2 share
    s = strat_decomp['total_pnl']
    top1_share = s.iloc[0] / s.sum() * 100 if len(s) > 0 else 0
    top2_share = s.iloc[:2].sum() / s.sum() * 100 if len(s) >= 2 else 0
    print(f"\nTop-1 strategy carries {top1_share:.1f}% of Thu-NY PnL")
    print(f"Top-2 strategies carry {top2_share:.1f}% of Thu-NY PnL")

    # Compare strategy WR Thu-NY vs strategy WR overall
    print("\n=== 1b. Thu-NY strategy WR vs that strategy's overall WR (signal vs noise) ===")
    rows = []
    for strat in strat_decomp.index:
        all_strat = df[df['strategy'] == strat]
        thu_ny_strat = thu_ny[thu_ny['strategy'] == strat]
        rows.append({
            'strategy': strat,
            'all_n': len(all_strat),
            'all_wr': round(all_strat['is_win'].mean() * 100, 1),
            'all_avg': round(all_strat['pnl'].mean(), 0),
            'thu_ny_n': len(thu_ny_strat),
            'thu_ny_wr': round(thu_ny_strat['is_win'].mean() * 100, 1),
            'thu_ny_avg': round(thu_ny_strat['pnl'].mean(), 0),
            'wr_lift': round(thu_ny_strat['is_win'].mean() * 100 - all_strat['is_win'].mean() * 100, 1),
            'avg_lift_x': round(thu_ny_strat['pnl'].mean() / all_strat['pnl'].mean(), 2)
                          if all_strat['pnl'].mean() != 0 else float('nan'),
        })
    print(pd.DataFrame(rows).to_string(index=False))

    # 2. Per-asset breakdown
    print("\n=== 2. Thu-NY by asset ===")
    asset_decomp = thu_ny.groupby('asset').agg(
        n=('pnl', 'count'),
        total_pnl=('pnl', 'sum'),
        avg_pnl=('pnl', 'mean'),
        wr=('is_win', lambda x: x.mean() * 100),
    ).round(1).sort_values('total_pnl', ascending=False)
    print(asset_decomp.to_string())

    # 3. Per-year stability (is the edge persistent or one-quarter fluke?)
    print("\n=== 3. Thu-NY by year (stability check) ===")
    year_decomp = thu_ny.groupby('year').agg(
        n=('pnl', 'count'),
        total_pnl=('pnl', 'sum'),
        avg_pnl=('pnl', 'mean'),
        wr=('is_win', lambda x: round(x.mean() * 100, 1)),
    ).round(0)
    print(year_decomp.to_string())

    # 4. Per-quarter (finer stability)
    print("\n=== 4. Thu-NY by quarter ===")
    qtr_decomp = thu_ny.groupby('quarter').agg(
        n=('pnl', 'count'),
        total_pnl=('pnl', 'sum'),
        wr=('is_win', lambda x: round(x.mean() * 100, 1)),
    ).round(0)
    qtr_decomp['cum_pnl'] = qtr_decomp['total_pnl'].cumsum()
    print(qtr_decomp.to_string())

    # 5. Thu-NY 16:00 vs 20:00 split (within-session)
    print("\n=== 5. Thu-NY hour split (16:00 = NY morning, 20:00 = NY close) ===")
    rows = []
    for h in [16, 20]:
        sub = thu_ny[thu_ny['hour'] == h]
        rows.append({
            'hour_utc': h,
            'n': len(sub),
            'total_pnl': round(sub['pnl'].sum(), 0),
            'avg_pnl': round(sub['pnl'].mean(), 0) if len(sub) else 0,
            'wr': round(sub['is_win'].mean() * 100, 1) if len(sub) else 0,
        })
    print(pd.DataFrame(rows).to_string(index=False))

    # 6. Risk-scaler scenarios on Thu-NY
    print("\n=== 6. Risk-scaler simulations: BOOST Thu-NY entries (size only) ===")
    capital = 1_000_000
    baseline_pnl = df['pnl'].sum()
    rets = df['pnl'] / capital
    if rets.std() > 0:
        baseline_sharpe = rets.mean() / rets.std() * np.sqrt(206)
    else:
        baseline_sharpe = 0
    baseline_dd = (df['pnl'].cumsum().expanding().max() - df['pnl'].cumsum()).max()
    baseline_wr = (df['pnl'] > 0).mean() * 100

    print(f"  baseline: total ${baseline_pnl:,.0f}, sharpe ~{baseline_sharpe:.2f}, "
          f"approx-DD ${baseline_dd:,.0f}, WR {baseline_wr:.1f}%")

    rows = []
    rows.append({
        'scenario': 'baseline',
        'thu_ny_mult': 1.0,
        'total_pnl': round(baseline_pnl, 0),
        'pnl_lift': 0,
        'pnl_lift_%': 0.0,
        'approx_sharpe': round(baseline_sharpe, 3),
        'approx_dd': round(baseline_dd, 0),
    })

    for mult in [1.3, 1.5, 2.0, 2.5]:
        adj = df.copy()
        mask = (adj['dow'] == 'Thu') & (adj['session'] == 'NY')
        adj.loc[mask, 'pnl'] = adj.loc[mask, 'pnl'] * mult
        adj_pnl = adj['pnl'].sum()
        rets2 = adj['pnl'] / capital
        sharpe2 = rets2.mean() / rets2.std() * np.sqrt(206) if rets2.std() > 0 else 0
        # Approximate DD: scan running max - equity (treating trades as sequential bars)
        adj_sorted = adj.sort_values('exit_time').reset_index(drop=True)
        eq = adj_sorted['pnl'].cumsum()
        dd = (eq.expanding().max() - eq).max()
        rows.append({
            'scenario': f'Thu-NY x {mult}',
            'thu_ny_mult': mult,
            'total_pnl': round(adj_pnl, 0),
            'pnl_lift': round(adj_pnl - baseline_pnl, 0),
            'pnl_lift_%': round((adj_pnl - baseline_pnl) / baseline_pnl * 100, 1),
            'approx_sharpe': round(sharpe2, 3),
            'approx_dd': round(dd, 0),
        })
    print(pd.DataFrame(rows).to_string(index=False))

    # 7. The asymmetry test: is the edge in WR (more wins) or avg-win (bigger wins)?
    print("\n=== 7. Edge attribution: WR lift vs avg-win-size lift ===")
    overall_wr = (df['pnl'] > 0).mean() * 100
    overall_avg = df['pnl'].mean()
    overall_avg_win = df.loc[df['pnl'] > 0, 'pnl'].mean()
    overall_avg_loss = df.loc[df['pnl'] <= 0, 'pnl'].mean()

    thu_ny_wr = (thu_ny['pnl'] > 0).mean() * 100
    thu_ny_avg = thu_ny['pnl'].mean()
    thu_ny_avg_win = thu_ny.loc[thu_ny['pnl'] > 0, 'pnl'].mean()
    thu_ny_avg_loss = thu_ny.loc[thu_ny['pnl'] <= 0, 'pnl'].mean()

    print(f"             {'Overall':>14} | {'Thu-NY':>14} | {'Lift':>10}")
    print(f"  WR:        {overall_wr:>13.1f}% | {thu_ny_wr:>13.1f}% | {thu_ny_wr - overall_wr:>+9.1f}pp")
    print(f"  avg PnL:   ${overall_avg:>12,.0f} | ${thu_ny_avg:>12,.0f} | ${thu_ny_avg - overall_avg:>+9,.0f}")
    print(f"  avg WIN:   ${overall_avg_win:>12,.0f} | ${thu_ny_avg_win:>12,.0f} | ${thu_ny_avg_win - overall_avg_win:>+9,.0f}")
    print(f"  avg LOSS:  ${overall_avg_loss:>12,.0f} | ${thu_ny_avg_loss:>12,.0f} | ${thu_ny_avg_loss - overall_avg_loss:>+9,.0f}")

    # 8. Save outputs
    out_dir = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')
    strat_decomp.to_csv(out_dir / 'CB57_thu_ny_strategy.csv')
    year_decomp.to_csv(out_dir / 'CB57_thu_ny_year.csv')
    qtr_decomp.to_csv(out_dir / 'CB57_thu_ny_quarter.csv')
    print(f"\nDecompositions written to {out_dir}\\CB57_*.csv")

    # 9. Verdict
    print("\n" + "=" * 90)
    print("  VERDICT")
    print("=" * 90)
    yrs_positive = (year_decomp['total_pnl'] > 0).sum()
    yrs_total = len(year_decomp)
    qtrs_positive = (qtr_decomp['total_pnl'] > 0).sum()
    qtrs_total = len(qtr_decomp)
    print(f"  Top-1 strategy share:     {top1_share:.1f}% (concentration risk if >50%)")
    print(f"  Years positive:           {yrs_positive}/{yrs_total}")
    print(f"  Quarters positive:        {qtrs_positive}/{qtrs_total}")
    print(f"  Strategies w/ Thu-NY win-rate ABOVE their baseline:")
    lifts = [(r['strategy'], r['wr_lift']) for r in rows[:0]]  # placeholder
    # Recompute properly
    lifts = []
    for strat in strat_decomp.index:
        all_strat = df[df['strategy'] == strat]
        thu_ny_strat = thu_ny[thu_ny['strategy'] == strat]
        if len(thu_ny_strat) >= 3:
            lift = thu_ny_strat['is_win'].mean() * 100 - all_strat['is_win'].mean() * 100
            lifts.append((strat, lift, len(thu_ny_strat)))
    lifts.sort(key=lambda x: -x[1])
    for strat, lift, n in lifts:
        marker = "+" if lift > 5 else ("-" if lift < -5 else "=")
        print(f"    {marker} {strat:<25} WR_lift {lift:+5.1f}pp on {n} trades")

    if top1_share > 60:
        print("\n  -> CONCENTRATION RISK: edge driven by single strategy. Test that strategy's "
              "Thu-NY robustness specifically, not a portfolio-wide booster.")
    elif yrs_positive >= yrs_total - 1 and qtrs_positive / qtrs_total > 0.6:
        print("\n  -> STABLE CROSS-STRATEGY EDGE. Risk-scaler candidate; needs gauntlet test post-funded.")
    else:
        print("\n  -> NOT STABLE ENOUGH for portfolio-wide booster. Could be calendar artifact "
              "(specific year/quarter). Reference-only.")
