"""
CB53 — Hour-of-Day Entry Filter
Live observation: 00:00 UTC entries = 0W/3L across 3 different strategies
(Trade #1 FundingMomentumLong, #9 FundingMomentumLong, #14 BCDExitTune).
Tiny live sample (3 trades) but the pattern aligns with theory: 00:00 UTC is
funding settlement + lowest liquidity + common fakeout window.

Hypothesis: 00:00 UTC entries across the full 5-year v12 portfolio backtest
(1,008 trades) should show systematically lower expectancy than other hours.

Analysis pipeline:
1. Load portfolio_trades_v12.csv (1,008 trades)
2. Bucket trades by entry_hour_utc (0,4,8,12,16,20 on 4h grid)
3. Report per-hour WR, avg PnL, total PnL, expectancy
4. Simulate filter scenarios: skip hour 0, skip [0,4], skip [20,0,4], half-risk hour 0
5. Compute portfolio-level Sharpe/return delta

This is ANALYSIS-ONLY — outputs data to inform whether to apply a live filter.
No new strategy; no code change to live strategies in this batch.
"""
import pandas as pd
import numpy as np
import os
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
EQUITY_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_equity_v12.csv'


def load_trades():
    df = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    df['entry_hour_utc'] = df['entry_time'].dt.hour
    df['entry_dow'] = df['entry_time'].dt.dayofweek  # 0=Mon, 6=Sun
    df['is_win'] = df['pnl'] > 0
    return df


def hour_breakdown(df, label="ALL"):
    """Per-hour P&L stats."""
    rows = []
    for h in sorted(df['entry_hour_utc'].unique()):
        sub = df[df['entry_hour_utc'] == h]
        n = len(sub)
        if n == 0:
            continue
        wins = sub['is_win'].sum()
        wr = wins / n * 100
        total_pnl = sub['pnl'].sum()
        avg_pnl = sub['pnl'].mean()
        median_pnl = sub['pnl'].median()
        expectancy = avg_pnl / 1_000_000 * 100  # as % of base $1M
        rows.append({
            'hour': h, 'n': n, 'wins': wins, 'wr%': round(wr, 1),
            'total_pnl': round(total_pnl, 0),
            'avg_pnl': round(avg_pnl, 0),
            'median_pnl': round(median_pnl, 0),
            'expectancy_%': round(expectancy, 3),
        })
    return pd.DataFrame(rows)


def strategy_x_hour_breakdown(df):
    """Per-strategy heatmap: did EACH strategy lose at 00:00 UTC across the backtest?"""
    out = []
    for strat in sorted(df['strategy'].unique()):
        sub = df[df['strategy'] == strat]
        for h in sorted(sub['entry_hour_utc'].unique()):
            shh = sub[sub['entry_hour_utc'] == h]
            n = len(shh)
            if n == 0:
                continue
            out.append({
                'strategy': strat, 'hour': h, 'n': n,
                'wr%': round(shh['is_win'].mean() * 100, 1),
                'total_pnl': round(shh['pnl'].sum(), 0),
                'avg_pnl': round(shh['pnl'].mean(), 0),
            })
    return pd.DataFrame(out)


def simulate_filter(df, skip_hours=None, half_risk_hours=None, label=""):
    """Simulate a filter: skip trades at certain hours, or halve their PnL (as a
    stand-in for half-risk since we can't actually rerun the strategy).
    Compute baseline-vs-filtered portfolio metrics."""
    filtered = df.copy()
    original_n = len(filtered)
    removed_n = 0
    halved_n = 0
    if skip_hours:
        mask = filtered['entry_hour_utc'].isin(skip_hours)
        removed_n = mask.sum()
        filtered = filtered[~mask].copy()
    if half_risk_hours:
        mask = filtered['entry_hour_utc'].isin(half_risk_hours)
        halved_n = mask.sum()
        filtered.loc[mask, 'pnl'] = filtered.loc[mask, 'pnl'] / 2
    # Metrics
    total_pnl = filtered['pnl'].sum()
    n = len(filtered)
    wins = (filtered['pnl'] > 0).sum()
    wr = wins / n * 100 if n else 0
    return {
        'label': label,
        'original_trades': original_n,
        'after_filter_trades': n,
        'removed': removed_n,
        'halved': halved_n,
        'total_pnl': round(total_pnl, 0),
        'wr%': round(wr, 1),
        'avg_pnl': round(filtered['pnl'].mean(), 0) if n else 0,
    }


def compute_portfolio_sharpe_from_equity(trades_df):
    """Approximate portfolio Sharpe from trade returns (not ideal; true Sharpe
    requires equity curve). Good enough for baseline-vs-filter comparison."""
    # Normalize pnl as daily return proxy — we don't have bar-level equity post-filter
    # so use the per-trade pnl / capital as return samples
    capital = 1_000_000
    rets = trades_df['pnl'] / capital
    if rets.std() == 0:
        return 0
    # Rough annualization: assume ~1030 trades / 5yr = 206/yr trading days-ish
    return rets.mean() / rets.std() * np.sqrt(206)


if __name__ == "__main__":
    df = load_trades()
    print("=" * 72)
    print("  CB53 — Hour-of-Day Entry Filter Analysis")
    print(f"  Data: v12 portfolio backtest, {len(df)} trades")
    print(f"  Range: {df['entry_time'].min()} → {df['entry_time'].max()}")
    print("=" * 72)

    # --- 1. Per-hour P&L breakdown (all strategies aggregated) ---
    print("\n=== Aggregate per-entry-hour (UTC) across all 10 strategies ===")
    hb = hour_breakdown(df)
    hb['capital_efficiency'] = hb['total_pnl'] / hb['n']
    print(hb.to_string(index=False))

    total_portfolio_pnl = df['pnl'].sum()
    worst_hour = hb.loc[hb['total_pnl'].idxmin()]
    best_hour = hb.loc[hb['total_pnl'].idxmax()]
    print(f"\nTotal portfolio PnL (baseline): ${total_portfolio_pnl:,.0f} on {len(df)} trades")
    print(f"Worst hour: {int(worst_hour['hour']):02d}:00 UTC — {int(worst_hour['n'])} trades, "
          f"WR {worst_hour['wr%']}%, total PnL ${worst_hour['total_pnl']:,.0f}")
    print(f"Best hour:  {int(best_hour['hour']):02d}:00 UTC — {int(best_hour['n'])} trades, "
          f"WR {best_hour['wr%']}%, total PnL ${best_hour['total_pnl']:,.0f}")

    # --- 2. Strategy × Hour breakdown (is 00:00 bad for ALL or just some?) ---
    print("\n=== Per-strategy × hour breakdown (00:00 UTC only, across all strategies) ===")
    sxh = strategy_x_hour_breakdown(df)
    zero_hour = sxh[sxh['hour'] == 0].sort_values('total_pnl')
    print(zero_hour.to_string(index=False))
    print(f"\nAt 00:00 UTC only: "
          f"total PnL ${zero_hour['total_pnl'].sum():,.0f}, "
          f"total trades {zero_hour['n'].sum()}, "
          f"avg WR {zero_hour['wr%'].mean():.1f}%")

    print("\n=== Per-strategy × hour breakdown (04:00 UTC, adjacent low-liq bar) ===")
    four_hour = sxh[sxh['hour'] == 4].sort_values('total_pnl')
    print(four_hour.to_string(index=False))

    # --- 3. Filter scenarios ---
    print("\n\n=== FILTER SIMULATIONS (P&L impact of skipping or half-risk at worst hours) ===")
    scenarios = [
        simulate_filter(df, skip_hours=[], label="baseline"),
        simulate_filter(df, skip_hours=[0], label="skip 00:00 UTC only"),
        simulate_filter(df, skip_hours=[0, 4], label="skip 00:00 + 04:00 UTC"),
        simulate_filter(df, skip_hours=[20, 0, 4], label="skip 20:00 + 00:00 + 04:00 (full low-liq window)"),
        simulate_filter(df, half_risk_hours=[0], label="half-risk 00:00 UTC"),
        simulate_filter(df, half_risk_hours=[0, 4], label="half-risk 00:00 + 04:00"),
    ]
    header = f"{'Scenario':<52} {'Trades':<8} {'Removed':<8} {'Halved':<7} {'Total PnL':<14} {'WR%':<6} {'vs baseline':<14}"
    print(header)
    baseline_pnl = scenarios[0]['total_pnl']
    for s in scenarios:
        delta = s['total_pnl'] - baseline_pnl
        delta_pct = delta / baseline_pnl * 100 if baseline_pnl else 0
        print(f"{s['label']:<52} {s['after_filter_trades']:<8} {s['removed']:<8} {s['halved']:<7} "
              f"${s['total_pnl']:>11,.0f}   {s['wr%']:<6} {delta:>+11,.0f} ({delta_pct:+.1f}%)")

    # --- 3b. Targeted per-strategy 00:00 UTC filter ---
    print("\n\n=== TARGETED FILTER (skip 00:00 UTC only for strategies where it's net-negative) ===")
    zero_by_strat = df[df['entry_hour_utc'] == 0].groupby('strategy')['pnl'].sum()
    negative_at_zero = zero_by_strat[zero_by_strat < 0].index.tolist()
    print(f"  Strategies with NEGATIVE 00:00 UTC PnL (candidates for filter): {negative_at_zero}")
    print(f"  Strategies with POSITIVE 00:00 UTC PnL (keep firing): {zero_by_strat[zero_by_strat >= 0].index.tolist()}")
    mask = (df['entry_hour_utc'] == 0) & (df['strategy'].isin(negative_at_zero))
    targeted_df = df[~mask].copy()
    saved = df.loc[mask, 'pnl'].sum()
    print(f"  Filter removes {mask.sum()} trades, saves ${-saved:,.0f} in losses")
    new_pnl = targeted_df['pnl'].sum()
    new_wr = (targeted_df['pnl'] > 0).mean() * 100
    print(f"  Filtered portfolio: {len(targeted_df)} trades, total PnL ${new_pnl:,.0f}, WR {new_wr:.1f}%")
    delta = new_pnl - total_portfolio_pnl
    print(f"  vs baseline: {delta:+,.0f} ({delta/total_portfolio_pnl*100:+.1f}%)")

    # --- 4. DoW + Hour interaction (is 00:00 UTC specifically WEEKEND bad?) ---
    print("\n\n=== Day-of-week × hour breakdown at 00:00 UTC ===")
    zero_by_dow = df[df['entry_hour_utc'] == 0].copy()
    dow_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    zero_by_dow['dow'] = zero_by_dow['entry_dow'].map(lambda i: dow_names[i])
    summary = zero_by_dow.groupby('dow').agg(
        n=('pnl', 'count'),
        total_pnl=('pnl', 'sum'),
        wr=('is_win', lambda x: round(x.mean() * 100, 1)),
        avg_pnl=('pnl', 'mean'),
    ).reindex(dow_names).dropna()
    print(summary.to_string())

    # --- 5. Write results for logging ---
    out_path = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\CB53_hour_analysis.csv')
    hb.to_csv(out_path, index=False)
    print(f"\nHour breakdown saved to {out_path}")
