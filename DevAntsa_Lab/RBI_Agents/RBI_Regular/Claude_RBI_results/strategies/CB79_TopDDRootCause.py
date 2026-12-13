"""
CB79 - Top 5 Drawdown Root-Cause Analysis
===========================================
Identify the 5 worst drawdowns in the v12 backtest equity curve and dissect:
  - When (date range)
  - Magnitude (% of peak)
  - Which strategies contributed
  - Which assets
  - What regime context (FNG, BTC trend)
  - What exit reasons dominated
  - Were they correlated stop-outs?

Method:
  1. Load equity curve + trade log
  2. Find peak-to-trough drawdown periods using running max
  3. Identify top-5 distinct DD periods (separated by recovery to new peak)
  4. For each, decompose:
     - Trades that closed during the DD window
     - Net P&L contribution per strategy
     - Regime at start of DD (FNG level)
     - Exit-reason distribution

Output: human-readable root-cause summary + structured CSV.
"""
import pandas as pd
import numpy as np
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
EQUITY_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_equity_v12.csv'
FNG_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\fng_history.csv'
BTC_CSV = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data\BTC-USD-4h.csv'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

CAPITAL = 200_000


def find_dd_periods(eq: pd.DataFrame, top_n: int = 5) -> list:
    """Find peak-to-trough drawdown periods, sorted by depth.
    Returns list of dicts with peak_date, trough_date, peak_eq, trough_eq, dd_pct."""
    eq = eq.copy().sort_values('time').reset_index(drop=True)
    eq['peak'] = eq['equity'].cummax()
    eq['dd_pct'] = (eq['equity'] - eq['peak']) / eq['peak'] * 100

    # Find local minima of dd_pct (each DD trough)
    # A trough is where: dd_pct < neighbors, AND dd_pct < some threshold (e.g. -2%)
    # Then for each trough, find the peak it came from (most recent point where dd_pct was 0)
    # And the recovery (next point where dd_pct returns to 0)
    troughs = []
    in_dd = False
    dd_start_idx = None
    dd_min_idx = None
    dd_min_val = 0
    for i, row in eq.iterrows():
        if row['dd_pct'] >= -0.5:
            if in_dd and dd_min_val < -3.0:  # only count DDs >3% deep
                troughs.append({
                    'dd_start_idx': dd_start_idx,
                    'dd_min_idx': dd_min_idx,
                    'dd_recovery_idx': i,
                    'peak_eq': eq.iloc[dd_start_idx]['peak'],
                    'trough_eq': eq.iloc[dd_min_idx]['equity'],
                    'peak_date': eq.iloc[dd_start_idx]['time'],
                    'trough_date': eq.iloc[dd_min_idx]['time'],
                    'recovery_date': row['time'],
                    'dd_pct': dd_min_val,
                    'dd_dollars': eq.iloc[dd_start_idx]['peak'] - eq.iloc[dd_min_idx]['equity'],
                })
            in_dd = False
            dd_min_val = 0
        else:
            if not in_dd:
                in_dd = True
                dd_start_idx = i - 1 if i > 0 else 0
                dd_min_val = row['dd_pct']
                dd_min_idx = i
            elif row['dd_pct'] < dd_min_val:
                dd_min_val = row['dd_pct']
                dd_min_idx = i

    # Sort by depth, take top N
    troughs.sort(key=lambda x: x['dd_pct'])
    return troughs[:top_n]


def decompose_dd(dd_period: dict, trades: pd.DataFrame, fng: pd.DataFrame, btc_daily: pd.DataFrame) -> dict:
    """For a DD period, identify the trades that closed during it and analyze."""
    p_date = dd_period['peak_date']
    t_date = dd_period['trough_date']
    if p_date.tz is None:
        p_date = p_date.tz_localize('UTC')
    if t_date.tz is None:
        t_date = t_date.tz_localize('UTC')

    # Trades that EXITED during DD window contribute most directly
    if trades['exit_time'].dt.tz is None:
        trades_local = trades.copy()
        trades_local['exit_time'] = trades_local['exit_time'].dt.tz_localize('UTC')
    else:
        trades_local = trades
    in_window = trades_local[
        (trades_local['exit_time'] >= p_date) & (trades_local['exit_time'] <= t_date)
    ].copy()

    # Per-strategy P&L during DD
    strat_pnl = in_window.groupby('strategy')['pnl'].agg(['sum', 'count', 'mean']).round(0)
    strat_pnl = strat_pnl.sort_values('sum')   # worst first

    # Per-asset
    asset_pnl = in_window.groupby('asset')['pnl'].sum().round(0)

    # Per-direction
    dir_pnl = in_window.groupby('direction')['pnl'].sum().round(0)

    # Exit reasons
    exit_reasons = in_window['exit_reason'].value_counts()

    # FNG at start of DD
    fng_at_peak = fng[fng['date'].dt.date <= p_date.date()]
    fng_val = float(fng_at_peak.iloc[-1]['fng']) if len(fng_at_peak) else float('nan')

    # BTC trend at start of DD
    btc_at_peak = btc_daily[btc_daily.index <= p_date]
    if len(btc_at_peak) > 0:
        btc_close_at_peak = float(btc_at_peak.iloc[-1]['Close'])
        sma200 = btc_at_peak['Close'].rolling(200).mean().iloc[-1]
        btc_trend = 'bull' if (pd.notna(sma200) and btc_close_at_peak > sma200) else 'bear'
    else:
        btc_trend = 'unknown'
        btc_close_at_peak = float('nan')

    # Largest losing trade
    losers = in_window[in_window['pnl'] < 0]
    biggest_loss = losers.loc[losers['pnl'].idxmin()] if len(losers) > 0 else None

    return {
        'peak_date': p_date,
        'trough_date': t_date,
        'duration_days': (t_date - p_date).days,
        'dd_pct': dd_period['dd_pct'],
        'dd_dollars': dd_period['dd_dollars'],
        'peak_eq': dd_period['peak_eq'],
        'trough_eq': dd_period['trough_eq'],
        'n_trades_in_window': len(in_window),
        'n_losers': (in_window['pnl'] < 0).sum(),
        'win_rate_in_dd': (in_window['pnl'] > 0).mean() * 100 if len(in_window) > 0 else 0,
        'pnl_in_window': in_window['pnl'].sum(),
        'strat_pnl': strat_pnl,
        'asset_pnl': asset_pnl,
        'direction_pnl': dir_pnl,
        'exit_reasons': exit_reasons,
        'fng_at_peak': fng_val,
        'btc_trend_at_peak': btc_trend,
        'btc_price_at_peak': btc_close_at_peak,
        'biggest_loss': biggest_loss.to_dict() if biggest_loss is not None else None,
    }


if __name__ == "__main__":
    print("=" * 100)
    print("  CB79 - Top-5 Drawdown Root-Cause Analysis")
    print("=" * 100)

    eq = pd.read_csv(EQUITY_CSV, parse_dates=['time'])
    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    fng = pd.read_csv(FNG_CSV, parse_dates=['date'])
    btc = pd.read_csv(BTC_CSV, parse_dates=['datetime'])
    btc = btc.sort_values('datetime').reset_index(drop=True)
    if btc['datetime'].dt.tz is None:
        btc['datetime'] = btc['datetime'].dt.tz_localize('UTC')
    btc_daily = btc.set_index('datetime').resample('1D').last()

    print(f"\n  Equity points: {len(eq)}")
    print(f"  Trades: {len(trades)}")

    dds = find_dd_periods(eq, top_n=5)
    print(f"\n  Top-5 DD periods identified:")
    for i, d in enumerate(dds, 1):
        print(f"    #{i}: {d['peak_date']} -> {d['trough_date']}  "
              f"DD {d['dd_pct']:.2f}%  ${d['dd_dollars']:,.0f}")

    print("\n" + "=" * 100)
    print("  Per-DD Decomposition")
    print("=" * 100)

    summary_rows = []
    for i, d in enumerate(dds, 1):
        analysis = decompose_dd(d, trades, fng, btc_daily)
        print(f"\n--- DD #{i}: {analysis['dd_pct']:.2f}% (${analysis['dd_dollars']:,.0f}) ---")
        print(f"  Peak:    {analysis['peak_date'].strftime('%Y-%m-%d %H:%M')} "
              f"@ ${analysis['peak_eq']:,.0f}")
        print(f"  Trough:  {analysis['trough_date'].strftime('%Y-%m-%d %H:%M')} "
              f"@ ${analysis['trough_eq']:,.0f}")
        print(f"  Duration: {analysis['duration_days']} days")
        print(f"  Regime at peak: FNG={analysis['fng_at_peak']:.0f}, BTC {analysis['btc_trend_at_peak']} "
              f"(${analysis['btc_price_at_peak']:,.0f})")
        print(f"  Trades during DD: {analysis['n_trades_in_window']} "
              f"(losers {analysis['n_losers']}, WR {analysis['win_rate_in_dd']:.1f}%)")
        print(f"  Net P&L during DD: ${analysis['pnl_in_window']:,.0f}")
        print(f"\n  Per-strategy P&L (worst first):")
        for strat, row in analysis['strat_pnl'].iterrows():
            print(f"    {strat:<22s}  n={int(row['count']):>3d}  total ${row['sum']:>10,.0f}  "
                  f"avg ${row['mean']:>8,.0f}")
        print(f"\n  Per-asset:")
        for a, p in analysis['asset_pnl'].items():
            print(f"    {a}: ${p:,.0f}")
        print(f"  Per-direction:")
        for di, p in analysis['direction_pnl'].items():
            print(f"    {di}: ${p:,.0f}")
        print(f"\n  Top exit reasons:")
        for r, c in analysis['exit_reasons'].head(5).items():
            print(f"    {r}: {c}")
        if analysis['biggest_loss']:
            bl = analysis['biggest_loss']
            print(f"\n  Biggest single losing trade in DD:")
            print(f"    {bl['strategy']} {bl['asset']} {bl['direction']}  "
                  f"${bl['pnl']:,.0f}  exit: {bl['exit_reason']}")
            print(f"    Entry {bl['entry_time']} -> Exit {bl['exit_time']}")

        summary_rows.append({
            'rank': i,
            'peak_date': analysis['peak_date'].date(),
            'trough_date': analysis['trough_date'].date(),
            'dd_pct': round(analysis['dd_pct'], 2),
            'dd_dollars': round(analysis['dd_dollars'], 0),
            'duration_days': analysis['duration_days'],
            'fng_at_peak': round(analysis['fng_at_peak'], 0),
            'btc_trend_at_peak': analysis['btc_trend_at_peak'],
            'n_trades': analysis['n_trades_in_window'],
            'win_rate_pct': round(analysis['win_rate_in_dd'], 1),
            'pnl_in_window': round(analysis['pnl_in_window'], 0),
            'worst_strategy': analysis['strat_pnl'].index[0] if len(analysis['strat_pnl']) > 0 else 'none',
            'worst_strategy_pnl': round(analysis['strat_pnl'].iloc[0]['sum'], 0) if len(analysis['strat_pnl']) > 0 else 0,
        })

    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(OUT_DIR / 'CB79_dd_root_cause.csv', index=False)
    print("\n\nSummary saved to CB79_dd_root_cause.csv")
