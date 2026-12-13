"""
CB74 - ExitMicroTune x BTC-Trend Regime Allocation
====================================================
Hypothesis: ExitMicroTune is FNG-regime-independent (CB58/CB59) but might be
BTC-TREND-regime-DEPENDENT. Test if Sharpe/expectancy differ when BTC > SMA200
(bull regime) vs BTC < SMA200 (bear regime).

If meaningful difference, this is a conditional allocation signal at the
STRATEGY level (not portfolio cell scaler). Doesn't violate cell-size principle
because ExitMicroTune is one of 10 strategies (~22% of trades) and BTC-trend
splits it further.

Method:
  - For each ExitMicroTune trade, look up BTC Close at entry vs BTC SMA200(daily)
  - Bucket: BTC>SMA200 (bull macro) vs BTC<SMA200 (bear macro)
  - Compare per-bucket Sharpe / WR / avg P&L / total
  - Apply gauntlet to a conditional scaler: boost in better bucket OR cut weaker
  - Cell-size check first; year-stability of split.

Risk: this could be CB63 in different costume. Difference: BTC-trend axis hasn't
been tested. If CB63 result holds (universal alpha = correctly allocated),
expect this to also SHELF — but the answer is genuinely new info either way.
"""
import pandas as pd
import numpy as np
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
EQUITY_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_equity_v12.csv'
BTC_CSV = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data\BTC-USD-4h.csv'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

CAPITAL = 200_000
TARGET = 'ExitMicroTune'
DD_TOLERANCE_PP = 1.0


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
    btc = pd.read_csv(BTC_CSV, parse_dates=['datetime'])
    btc = btc.sort_values('datetime').reset_index(drop=True)
    if btc['datetime'].dt.tz is None:
        btc['datetime'] = btc['datetime'].dt.tz_localize('UTC')
    # Daily SMA200
    btc_daily = btc.set_index('datetime').resample('1D').last()
    btc_daily['sma200'] = btc_daily['Close'].rolling(200).mean()
    return trades, eq_daily, btc_daily.reset_index()


def lookup_btc_trend(btc_daily: pd.DataFrame, ts: pd.Timestamp) -> dict:
    """Return BTC close + SMA200 + trend bucket at-or-before ts."""
    if ts.tz is None:
        ts = ts.tz_localize('UTC')
    mask = btc_daily['datetime'] <= ts
    sub = btc_daily.loc[mask]
    if len(sub) == 0:
        return {'btc_close': float('nan'), 'btc_sma200': float('nan'), 'bucket': 'unknown'}
    last = sub.iloc[-1]
    if pd.isna(last['sma200']):
        return {'btc_close': float('nan'), 'btc_sma200': float('nan'), 'bucket': 'unknown'}
    bucket = 'bull' if last['Close'] > last['sma200'] else 'bear'
    return {'btc_close': float(last['Close']), 'btc_sma200': float(last['sma200']), 'bucket': bucket}


if __name__ == "__main__":
    print("=" * 100)
    print(f"  CB74 - {TARGET} x BTC-Trend Regime Allocation")
    print("=" * 100)

    trades, eq_daily, btc_daily = load()
    print(f"\n  Total trades: {len(trades)}")
    target_trades = trades[trades['strategy'] == TARGET].copy()
    print(f"  {TARGET}: {len(target_trades)} trades")

    # Bucket each trade by BTC trend at entry
    buckets = []
    for _, t in target_trades.iterrows():
        b = lookup_btc_trend(btc_daily, t['entry_time'])
        buckets.append(b['bucket'])
    target_trades['btc_bucket'] = buckets
    target_trades = target_trades[target_trades['btc_bucket'] != 'unknown']
    print(f"  Valid buckets: {len(target_trades)}")

    # Per-bucket stats
    print(f"\n=== {TARGET} per-bucket P&L profile ===")
    for b in ['bull', 'bear']:
        sub = target_trades[target_trades['btc_bucket'] == b]
        if len(sub) == 0:
            continue
        rets = sub['pnl'] / CAPITAL
        sh = rets.mean() / rets.std() * np.sqrt(206) if rets.std() > 0 else 0
        print(f"  BTC {b.upper():<5}: n={len(sub):>3d}  total ${sub['pnl'].sum():>10,.0f}  "
              f"avg ${sub['pnl'].mean():>7,.0f}  WR {sub['is_win'].mean()*100:.1f}%  "
              f"Sharpe(within-bucket) {sh:.2f}")

    bull_pnl = target_trades[target_trades['btc_bucket'] == 'bull']['pnl'].sum()
    bear_pnl = target_trades[target_trades['btc_bucket'] == 'bear']['pnl'].sum()
    bull_n = (target_trades['btc_bucket'] == 'bull').sum()
    bear_n = (target_trades['btc_bucket'] == 'bear').sum()
    bull_avg = bull_pnl / bull_n if bull_n else 0
    bear_avg = bear_pnl / bear_n if bear_n else 0

    print(f"\n  BULL bucket: {bull_n} trades ({bull_n/len(target_trades)*100:.1f}% of EMT trades)")
    print(f"  BEAR bucket: {bear_n} trades ({bear_n/len(target_trades)*100:.1f}%)")
    print(f"  Avg P&L diff: bear ${bear_avg:,.0f} vs bull ${bull_avg:,.0f} "
          f"(bear {(bear_avg/bull_avg - 1)*100:+.1f}% vs bull)")

    # Cell-size check
    bull_pct_total = bull_n / len(trades) * 100
    bear_pct_total = bear_n / len(trades) * 100
    print(f"\n  As % of full portfolio: bull cell {bull_pct_total:.1f}%, bear cell {bear_pct_total:.1f}%")
    if max(bull_pct_total, bear_pct_total) > 25:
        print(f"  WARNING: cell exceeds 25% threshold; may behave like global scale change.")

    # Determine direction of effect
    if bear_avg > bull_avg * 1.20:
        effect = 'BEAR_BETTER'
        boost_bucket = 'bear'
        cut_bucket = 'bull'
    elif bull_avg > bear_avg * 1.20:
        effect = 'BULL_BETTER'
        boost_bucket = 'bull'
        cut_bucket = 'bear'
    else:
        effect = 'NEUTRAL'
        boost_bucket = None
        cut_bucket = None

    print(f"\n=== Effect direction: {effect} ===")

    if effect == 'NEUTRAL':
        print(f"  Bear/bull avg P&L within 20%. No meaningful BTC-trend dependence.")
        verdict = 'SHELF_NO_EFFECT'
        pd.DataFrame([{'verdict': verdict, 'effect': effect, 'bull_avg': bull_avg, 'bear_avg': bear_avg}]).to_csv(
            OUT_DIR / 'CB74_verdict.csv', index=False)
        print(f"\n  -> SHELF. ExitMicroTune is BTC-trend-INDEPENDENT (matches CB63 universal-alpha finding).")
        import sys
        sys.exit(0)

    # === Apply gauntlet to boost on stronger bucket ===
    print(f"\n=== Gauntlet: boost {boost_bucket.upper()}-bucket trades 1.3x ===")
    bucket_mask = (trades['strategy'] == TARGET)
    # Need to also mask by bucket — re-bucket the full trades df
    full_buckets = []
    for _, t in trades.iterrows():
        if t['strategy'] != TARGET:
            full_buckets.append('na')
        else:
            b = lookup_btc_trend(btc_daily, t['entry_time'])
            full_buckets.append(b['bucket'])
    trades['btc_bucket'] = full_buckets

    rows = []
    for mult, label in [(1.3, f'BOOST_{boost_bucket}_1.3x'),
                         (0.7, f'CUT_{cut_bucket}_0.7x'),
                         (1.5, f'BOOST_{boost_bucket}_1.5x')]:
        scaled = trades['pnl'].copy()
        if 'BOOST' in label:
            mask = (trades['strategy'] == TARGET) & (trades['btc_bucket'] == boost_bucket)
        else:
            mask = (trades['strategy'] == TARGET) & (trades['btc_bucket'] == cut_bucket)
        scaled.loc[mask] = trades.loc[mask, 'pnl'] * mult
        # Pareto check
        rets_b = trades['pnl'] / CAPITAL
        rets_t = scaled / CAPITAL
        sh_b = rets_b.mean() / rets_b.std() * np.sqrt(206) if rets_b.std() > 0 else 0
        sh_t = rets_t.mean() / rets_t.std() * np.sqrt(206) if rets_t.std() > 0 else 0
        eq_b = trades.sort_values('exit_time')['pnl'].cumsum()
        treatment_pnl = scaled.values
        treatment_df = trades.copy(); treatment_df['pnl'] = treatment_pnl
        eq_t = treatment_df.sort_values('exit_time')['pnl'].cumsum()
        dd_b = (eq_b.expanding().max() - eq_b).max()
        dd_t = (eq_t.expanding().max() - eq_t).max()
        # Year stability of extra
        extra = scaled - trades['pnl']
        extra_by_year = extra.groupby(trades['year']).sum()
        yrs_pos = (extra_by_year > 0).sum()
        max_share = extra_by_year.abs().max() / abs(extra_by_year.sum()) if extra_by_year.sum() != 0 else float('inf')
        # Concentration on worst-DD bars
        worst_n = max(1, int(len(eq_daily.dropna(subset=['daily_ret'])) * 0.05))
        worst_dates = set(eq_daily.dropna(subset=['daily_ret']).nsmallest(worst_n, 'daily_ret')['date'].tolist())
        cell_dates = set(trades.loc[mask, 'entry_time'].dt.tz_localize(None).dt.date.tolist()
                         if trades.loc[mask, 'entry_time'].dt.tz is not None
                         else trades.loc[mask, 'entry_time'].dt.date.tolist())
        conc = len(worst_dates & cell_dates) / worst_n if worst_n > 0 else 0

        sharpe_lift = sh_t - sh_b
        return_lift_pct = (scaled.sum() - trades['pnl'].sum()) / trades['pnl'].sum() * 100
        dd_lift_pp = (dd_t - dd_b) / CAPITAL * 100

        r1_pass = bool(conc <= 0.20)
        r2_pass = bool(yrs_pos >= 4 and (max_share <= 0.60 if max_share != float('inf') else False))
        r3_pass = bool(sharpe_lift >= 0 and (scaled.sum() >= trades['pnl'].sum())
                      and dd_lift_pp <= DD_TOLERANCE_PP)

        rows.append({
            'treatment': label,
            'n_in_cell': int(mask.sum()),
            'r1_conc_pct': round(conc * 100, 1),
            'r1_pass': r1_pass,
            'r2_yrs_pos': int(yrs_pos),
            'r2_max_share_pct': round(max_share * 100, 1) if max_share != float('inf') else 999.9,
            'r2_pass': r2_pass,
            'r3_sharpe_lift': round(sharpe_lift, 4),
            'r3_return_lift_pct': round(return_lift_pct, 3),
            'r3_dd_lift_pp': round(dd_lift_pp, 3),
            'r3_pass': r3_pass,
            'all_3_pass': bool(r1_pass and r2_pass and r3_pass),
        })

    res = pd.DataFrame(rows)
    res.to_csv(OUT_DIR / 'CB74_gauntlet.csv', index=False)
    print(res.to_string(index=False))

    # === Verdict ===
    print("\n" + "=" * 100)
    print("  CB74 VERDICT")
    print("=" * 100)
    passing = res[res['all_3_pass']]
    if len(passing) > 0:
        winner = passing.sort_values('r3_sharpe_lift', ascending=False).iloc[0]
        if abs(winner['r3_return_lift_pct']) >= 0.5:
            verdict = 'SHIP_PHASE2'
            print(f"  {winner['treatment']}: PASSES gauntlet, return lift {winner['r3_return_lift_pct']:+.2f}%")
        else:
            verdict = 'NOISE'
            print(f"  {winner['treatment']}: PASSES but noise-level. SHELF.")
    else:
        verdict = 'SHELF'
        print(f"  No treatment passes gauntlet. ExitMicroTune is BTC-trend-aware enough already.")

    pd.DataFrame([{'verdict': verdict, 'effect': effect,
                  'bull_avg': round(bull_avg, 0), 'bear_avg': round(bear_avg, 0)}]).to_csv(
        OUT_DIR / 'CB74_verdict.csv', index=False)

    print("\nFiles:")
    print(f"  {OUT_DIR / 'CB74_gauntlet.csv'}")
    print(f"  {OUT_DIR / 'CB74_verdict.csv'}")
