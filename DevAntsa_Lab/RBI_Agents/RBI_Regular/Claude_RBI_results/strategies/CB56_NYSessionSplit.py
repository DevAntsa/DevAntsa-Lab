"""
CB56 — NY-Session Split on Wednesday-Best Finding (Cat I #7)
Hypothesis: the existing "Wednesday is best day" alpha is implicitly an
equity-session liquidity edge (NY session 13:30-21:00 UTC = global crypto
volume peak per CFA / CoinDesk). If true, splitting Wednesday entries by
intraday window should concentrate alpha in 13:30-21:00 UTC.

ANALYSIS ONLY. No code change to live strategies. Outputs:
  1. Per-DoW per-session breakdown (3 sessions x 7 days = 21 cells)
  2. Wednesday-only session breakdown (the headline test)
  3. Cross-DoW comparison: is NY session alpha generalized or Wed-specific?
  4. Robustness: per-strategy view at Wed x NY (is one strategy driving it?)
  5. Filter scenarios: what if we ONLY took NY-session entries on every day?
"""
import pandas as pd
import numpy as np
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'

DOW_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

# 4h-aligned bins (data fires at 00,04,08,12,16,20 UTC). NY session spans
# 13:30-21:00 UTC, so the 16:00 and 20:00 bars are NY-active. The 12:00 bar
# is London-active pre-NY. 00/04/08 are Asia.
SESSION_ORDER = ['ASIA', 'EU', 'NY']
HOUR_TO_SESSION = {0: 'ASIA', 4: 'ASIA', 8: 'ASIA', 12: 'EU', 16: 'NY', 20: 'NY'}


def session_label(hour_int):
    return HOUR_TO_SESSION.get(int(hour_int), 'OTHER')


def load():
    df = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    df['hour'] = df['entry_time'].dt.hour
    df['session'] = df['hour'].apply(session_label)
    df['dow_idx'] = df['entry_time'].dt.dayofweek
    df['dow'] = df['dow_idx'].map(lambda i: DOW_NAMES[i])
    df['is_win'] = df['pnl'] > 0
    return df


def agg(sub, label):
    n = len(sub)
    if n == 0:
        return {'label': label, 'n': 0, 'wr': 0, 'total_pnl': 0, 'avg_pnl': 0, 'expectancy_bp': 0}
    return {
        'label': label,
        'n': n,
        'wr': round(sub['is_win'].mean() * 100, 1),
        'total_pnl': round(sub['pnl'].sum(), 0),
        'avg_pnl': round(sub['pnl'].mean(), 0),
        'expectancy_bp': round(sub['pnl'].mean() / 200_000 * 10_000, 1),
    }


if __name__ == "__main__":
    df = load()
    print("=" * 90)
    print("  CB56  NY-Session Split on Wednesday Alpha (Cat I #7)")
    print(f"  Data: v12 portfolio backtest, {len(df)} trades")
    print(f"  Range: {df['entry_time'].min()}  to  {df['entry_time'].max()}")
    print(f"  Sessions: ASIA (00/04/08), EU (12), NY (16/20) UTC. 4h-aligned bars.")
    print("=" * 90)

    def reorder(m):
        cols = [c for c in SESSION_ORDER if c in m.columns]
        return m.reindex(DOW_NAMES)[cols]

    # 1. DoW x Session matrix
    print("\n=== 1. Day-of-week x Session matrix (total PnL, $) ===")
    matrix_pnl = reorder(df.groupby(['dow', 'session'])['pnl'].sum().unstack(fill_value=0))
    print(matrix_pnl.round(0).to_string())

    print("\n=== 1b. Day-of-week x Session matrix (trade count) ===")
    matrix_n = reorder(df.groupby(['dow', 'session']).size().unstack(fill_value=0))
    print(matrix_n.to_string())

    print("\n=== 1c. Day-of-week x Session matrix (win rate %) ===")
    matrix_wr = reorder(df.groupby(['dow', 'session'])['is_win'].mean().unstack(fill_value=0) * 100)
    print(matrix_wr.round(1).to_string())

    # 2. Wednesday-only headline test
    print("\n\n=== 2. WEDNESDAY-ONLY session split (headline test) ===")
    wed = df[df['dow'] == 'Wed']
    print(f"Total Wed trades: {len(wed)}, total PnL: ${wed['pnl'].sum():,.0f}, WR: {wed['is_win'].mean()*100:.1f}%")
    rows = []
    for sess in SESSION_ORDER:
        rows.append(agg(wed[wed['session'] == sess], f"Wed_{sess}"))
    print(pd.DataFrame(rows).to_string(index=False))

    wed_ny = wed[wed['session'] == 'NY']
    wed_other = wed[wed['session'] != 'NY']
    print(f"\nWed NY:    n={len(wed_ny):3d}, total ${wed_ny['pnl'].sum():>12,.0f}, "
          f"avg ${wed_ny['pnl'].mean() if len(wed_ny) else 0:>8,.0f}, "
          f"WR {wed_ny['is_win'].mean()*100 if len(wed_ny) else 0:.1f}%")
    print(f"Wed other: n={len(wed_other):3d}, total ${wed_other['pnl'].sum():>12,.0f}, "
          f"avg ${wed_other['pnl'].mean() if len(wed_other) else 0:>8,.0f}, "
          f"WR {wed_other['is_win'].mean()*100 if len(wed_other) else 0:.1f}%")

    # 3. Is NY alpha Wed-specific or general?
    print("\n\n=== 3. Cross-day NY-vs-other comparison (is NY alpha general or Wed-only?) ===")
    rows = []
    for d in DOW_NAMES:
        sub = df[df['dow'] == d]
        ny = sub[sub['session'] == 'NY']
        oth = sub[sub['session'] != 'NY']
        rows.append({
            'dow': d,
            'all_n': len(sub),
            'all_pnl': round(sub['pnl'].sum(), 0),
            'ny_n': len(ny),
            'ny_pnl': round(ny['pnl'].sum(), 0),
            'ny_avg': round(ny['pnl'].mean() if len(ny) else 0, 0),
            'ny_wr': round(ny['is_win'].mean() * 100 if len(ny) else 0, 1),
            'other_n': len(oth),
            'other_pnl': round(oth['pnl'].sum(), 0),
            'other_avg': round(oth['pnl'].mean() if len(oth) else 0, 0),
        })
    print(pd.DataFrame(rows).to_string(index=False))

    # 4. Wed x NY per-strategy (one strategy driving it?)
    print("\n\n=== 4. Wed-NY per-strategy decomposition (is one strategy carrying it?) ===")
    wed_ny_strat = wed_ny.groupby('strategy').agg(
        n=('pnl', 'count'),
        total_pnl=('pnl', 'sum'),
        avg_pnl=('pnl', 'mean'),
        wr=('is_win', lambda x: x.mean() * 100),
    ).round(1).sort_values('total_pnl', ascending=False)
    print(wed_ny_strat.to_string())

    # 5. Generalize: what if we kept ONLY NY entries on every day?
    print("\n\n=== 5. Filter scenarios: keep only NY entries (ALL DAYS) ===")
    baseline_pnl = df['pnl'].sum()
    baseline_n = len(df)
    scenarios = []
    for sess_keep in [['NY'], ['EU', 'NY'], ['ASIA'], ['EU'], ['ASIA', 'EU']]:
        f = df[df['session'].isin(sess_keep)]
        scenarios.append({
            'keep_sessions': '+'.join(sess_keep),
            'n': len(f),
            'pnl_remaining': round(f['pnl'].sum(), 0),
            'pnl_dropped': round(baseline_pnl - f['pnl'].sum(), 0),
            'wr%': round(f['is_win'].mean() * 100, 1),
            'avg_pnl': round(f['pnl'].mean(), 0),
            'pnl_per_trade': round(f['pnl'].sum() / len(f), 0),
        })
    scenarios.insert(0, {
        'keep_sessions': 'ALL (baseline)',
        'n': baseline_n,
        'pnl_remaining': round(baseline_pnl, 0),
        'pnl_dropped': 0,
        'wr%': round(df['is_win'].mean() * 100, 1),
        'avg_pnl': round(df['pnl'].mean(), 0),
        'pnl_per_trade': round(baseline_pnl / baseline_n, 0),
    })
    print(pd.DataFrame(scenarios).to_string(index=False))

    # 6. Holiday robustness check (limited - we can spot-check known US holiday dates)
    print("\n\n=== 6. US bank holiday spot-check (Wed-NY trades on known holiday dates) ===")
    us_wed_holidays = pd.to_datetime([
        '2022-06-22',  # not a holiday but Juneteenth nearby - sanity
        '2024-06-19',  # Juneteenth
        '2024-12-25',  # Christmas
        '2024-01-01',  # New Year
        '2025-01-01',  # New Year
        '2025-12-25',  # Christmas
        '2026-01-01',  # New Year
    ])
    df['date'] = df['entry_time'].dt.date
    holiday_dates = pd.DatetimeIndex(us_wed_holidays).date
    holiday_trades = df[df['date'].isin(holiday_dates)]
    print(f"Trades on US-holiday dates: n={len(holiday_trades)}, "
          f"total PnL ${holiday_trades['pnl'].sum():,.0f}")
    if len(holiday_trades) > 0:
        print(holiday_trades[['strategy', 'asset', 'entry_time', 'session', 'pnl']].to_string(index=False))

    # 7. Save outputs
    out_dir = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')
    matrix_pnl.to_csv(out_dir / 'CB56_dow_session_pnl.csv')
    matrix_n.to_csv(out_dir / 'CB56_dow_session_n.csv')
    matrix_wr.to_csv(out_dir / 'CB56_dow_session_wr.csv')
    print(f"\nMatrices written to {out_dir}\\CB56_*.csv")

    # 8. Verdict line
    print("\n" + "=" * 90)
    print("  VERDICT")
    print("=" * 90)
    wed_ny_pnl = wed_ny['pnl'].sum()
    wed_other_pnl = wed_other['pnl'].sum()
    wed_total = wed['pnl'].sum()
    if wed_total > 0:
        ny_share = wed_ny_pnl / wed_total * 100
        n_share = len(wed_ny) / len(wed) * 100
        print(f"  Wed-NY captures {ny_share:.1f}% of Wed PnL on {n_share:.1f}% of Wed trades.")
        if ny_share > 60 and n_share < 50:
            print("  -> NY-session concentration CONFIRMED. Equity-liquidity hypothesis supported.")
        elif ny_share > n_share + 15:
            print("  -> Mild concentration. Worth deeper look but not slam-dunk.")
        else:
            print("  -> NO concentration. Wed alpha is NOT NY-session driven. Hypothesis REJECTED.")
