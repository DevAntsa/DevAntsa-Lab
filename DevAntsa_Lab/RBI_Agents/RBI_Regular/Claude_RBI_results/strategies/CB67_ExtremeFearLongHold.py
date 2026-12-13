"""
CB67 - Extreme-Fear Long-Hold (Academic Angle #4)
===================================================
HOLD-TIME modulator (not size): when entry FNG < 25, extend max_hold by 50%
on winning trades that exit on time-based reasons.

Source: cb49_academic_optimization.md (Zakamulin 2018 duration-dependent exit
literature). Hypothesis: deep-fear regime recoveries are slower; CCI/funding
strategies exit too early on MAX_HOLD/TIME_EXIT during these regimes.

Method (Phase 1 cheap test):
  1. Identify v12 trades that exited on TIME-BASED reasons (MAX_HOLD, TIME_EXIT,
     and similar). These are the trades where extending hold COULD have helped.
  2. Filter to entry FNG < 25 (extreme fear).
  3. For each such trade, look up the asset's actual OHLCV at exit_time +
     0.5 * bars_held additional bars.
  4. Counterfactual P&L: simulate "what if we held for an extra 50% of bars,
     keeping the trailing stop logic naively as the entry trailing stop?"
     For simplicity, assume trail = breakeven (worst-case for extension; if
     the asset went UP the trailing tracks; if it dipped below entry it stops
     out at entry price flat).
  5. Compute aggregated counterfactual extra P&L vs baseline.

Codified gauntlet rules:
  - Rule 1 (concentration): does the eligible-cell intersect baseline worst-DD bars?
  - Rule 2 (year-stability): >=4/6 yrs the EXTRA P&L is positive AND no single
    yr >60% (codified for cell scalers; CB67 is a cell scaler — eligible cell
    is "FNG<25 AND exit_reason in time-based set").
  - Rule 3 (Pareto-delta): Sharpe / Return / DD vs baseline.

If ineligible cell is < 5% of trades (likely given CB60 finding that ExtremeFear
bucket is 21% of trades and only some exit on time-based reasons), this becomes
a tiny niche. We'll quantify size first then decide.
"""
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import timedelta

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
EQUITY_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_equity_v12.csv'
FNG_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\fng_history.csv'
DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

CAPITAL = 200_000

# Time-based exit reasons (these exit because of time, not price/signal)
TIME_BASED_EXITS = {'MAX_HOLD', 'TIME_EXIT', 'BAR_LIMIT', 'HOLD_LIMIT'}

# Hold extension multiplier
EXTEND_FACTOR = 1.5  # +50% bars

# Gauntlet thresholds
DD_TOLERANCE_PP = 1.0
YEAR_MIN_POSITIVE = 4
YEAR_MAX_SHARE = 0.60
CONCENTRATION_BOTTOM_PCT = 0.05
CONCENTRATION_THRESHOLD = 0.20


def load_ohlcv():
    """Load 4h OHLCV for BTC/ETH/SOL."""
    files = {'BTCUSDT': 'BTC-USD-4h.csv', 'ETHUSDT': 'ETH-USD-4h.csv', 'SOLUSDT': 'SOL-USD-4h.csv'}
    out = {}
    for sym, fname in files.items():
        path = Path(DATA_DIR) / fname
        if not path.exists():
            print(f"  WARNING: missing {path}")
            continue
        df = pd.read_csv(path, parse_dates=['datetime'])
        df = df.sort_values('datetime').reset_index(drop=True)
        if df['datetime'].dt.tz is None:
            df['datetime'] = df['datetime'].dt.tz_localize('UTC')
        out[sym] = df
    return out


def fng_bucket(v):
    if v < 25: return 'ExtremeFear'
    if v < 45: return 'Fear'
    if v < 55: return 'Neutral'
    if v < 75: return 'Greed'
    return 'ExtremeGreed'


def load():
    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    trades['entry_date'] = (trades['entry_time'].dt.tz_localize(None).dt.date
                            if trades['entry_time'].dt.tz is not None
                            else trades['entry_time'].dt.date)
    trades['year'] = trades['entry_time'].dt.year
    trades['is_win'] = trades['pnl'] > 0
    fng = pd.read_csv(FNG_CSV, parse_dates=['date'])
    fng['entry_date'] = fng['date'].dt.date
    trades = trades.merge(fng[['entry_date', 'fng']], on='entry_date', how='left')
    trades['fng_bucket'] = trades['fng'].apply(lambda x: fng_bucket(x) if pd.notna(x) else 'NoData')

    eq = pd.read_csv(EQUITY_CSV, parse_dates=['time'])
    eq['date'] = (eq['time'].dt.tz_localize(None).dt.date
                  if eq['time'].dt.tz is not None
                  else eq['time'].dt.date)
    eq_daily = eq.groupby('date')['equity'].last().reset_index()
    eq_daily['daily_ret'] = eq_daily['equity'].pct_change()
    return trades, eq_daily


def lookup_price_at(ohlcv: pd.DataFrame, target_time: pd.Timestamp) -> float:
    """Find the OHLCV bar closing nearest at-or-after target_time. Return Close."""
    if target_time.tz is None:
        target_time = target_time.tz_localize('UTC')
    mask = ohlcv['datetime'] >= target_time
    sub = ohlcv.loc[mask]
    if len(sub) == 0:
        return float('nan')
    return float(sub.iloc[0]['Close'])


def compute_counterfactual_pnl(trade, ohlcv: pd.DataFrame) -> tuple:
    """For a trade that originally exited at exit_time after bars_held bars,
    estimate counterfactual P&L if held for bars_held * 1.5 bars.

    Use the simple model: keep the position open from exit_time forward by
    extra_bars = ceil(bars_held * 0.5). Final exit price = the close at
    exit_time + extra_bars * 4h. P&L based on entry direction.

    Assumes trailing stop / breakeven did NOT prematurely exit during the
    extension window — this is a generous estimate; real backtest would need
    bar-level rerun. Honest caveat in the report.
    """
    extra_bars = max(1, int(round(trade['bars_held'] * 0.5)))
    extension_td = timedelta(hours=4 * extra_bars)
    target = trade['exit_time'] + extension_td
    new_close = lookup_price_at(ohlcv, target)
    if not np.isfinite(new_close):
        return float('nan'), float('nan')
    if trade['direction'] == 'LONG':
        new_pnl_pct = (new_close - trade['entry_price']) / trade['entry_price']
    else:
        new_pnl_pct = (trade['entry_price'] - new_close) / trade['entry_price']
    # Original notional inferred from pnl/(exit_price-entry_price)*entry_price
    # If exit_price == entry_price (rare), notional unknown. Approximate via pnl / pnl_pct in original.
    # We don't have notional in CSV — use pnl / original_pnl_pct as scale anchor.
    if trade['direction'] == 'LONG':
        orig_pct = (trade['exit_price'] - trade['entry_price']) / trade['entry_price']
    else:
        orig_pct = (trade['entry_price'] - trade['exit_price']) / trade['entry_price']
    if orig_pct == 0:
        # Trade was BE -- notional unknown; assume same scale as average trade
        return float('nan'), float('nan')
    # Counterfactual P&L scales linearly with new_pnl_pct vs orig_pct
    new_pnl = trade['pnl'] * (new_pnl_pct / orig_pct)
    return float(new_pnl), float(new_close)


def rule1_concentration(eligible_dates: set, eq_daily: pd.DataFrame) -> dict:
    n_days = len(eq_daily.dropna(subset=['daily_ret']))
    bottom_n = max(1, int(n_days * CONCENTRATION_BOTTOM_PCT))
    worst_days = eq_daily.dropna(subset=['daily_ret']).nsmallest(bottom_n, 'daily_ret')
    worst_dates = set(worst_days['date'].tolist())
    overlap = worst_dates & eligible_dates
    concentration = len(overlap) / bottom_n if bottom_n > 0 else 0
    return {
        'rule1_pass': bool(concentration <= CONCENTRATION_THRESHOLD),
        'rule1_concentration_pct': round(concentration * 100, 1),
        'rule1_overlap_days': len(overlap),
        'rule1_worst_day_n': bottom_n,
    }


def rule2_year_stability(extra_pnl_by_year: pd.Series) -> dict:
    if len(extra_pnl_by_year) == 0:
        return {'rule2_pass': False, 'yrs_positive': 0, 'yrs_total': 0, 'max_share_pct': 0}
    yrs_positive = int((extra_pnl_by_year > 0).sum())
    yrs_total = int(len(extra_pnl_by_year))
    total = extra_pnl_by_year.sum()
    if total != 0:
        max_share = extra_pnl_by_year.abs().max() / abs(total)
    else:
        max_share = float('inf')
    return {
        'rule2_pass': bool(yrs_positive >= YEAR_MIN_POSITIVE and max_share <= YEAR_MAX_SHARE),
        'yrs_positive': yrs_positive,
        'yrs_total': yrs_total,
        'max_share_pct': round(max_share * 100, 1) if max_share != float('inf') else 999.9,
        'breakdown': {int(k): round(v, 0) for k, v in extra_pnl_by_year.items()},
    }


def rule3_pareto(baseline: pd.DataFrame, scaled: pd.DataFrame) -> dict:
    rets_b = baseline['pnl'] / CAPITAL
    sharpe_b = rets_b.mean() / rets_b.std() * np.sqrt(206) if rets_b.std() > 0 else 0
    eq_b = baseline.sort_values('exit_time')['pnl'].cumsum()
    dd_b = (eq_b.expanding().max() - eq_b).max()
    pnl_b = baseline['pnl'].sum()

    rets_t = scaled['pnl'] / CAPITAL
    sharpe_t = rets_t.mean() / rets_t.std() * np.sqrt(206) if rets_t.std() > 0 else 0
    eq_t = scaled.sort_values('exit_time')['pnl'].cumsum()
    dd_t = (eq_t.expanding().max() - eq_t).max()
    pnl_t = scaled['pnl'].sum()

    sharpe_ok = sharpe_t >= sharpe_b
    return_ok = pnl_t >= pnl_b
    dd_ok = (dd_t - dd_b) <= (DD_TOLERANCE_PP / 100 * CAPITAL)

    return {
        'rule3_pass': bool(sharpe_ok and return_ok and dd_ok),
        'sharpe_lift': round(sharpe_t - sharpe_b, 4),
        'return_lift_$': round(pnl_t - pnl_b, 0),
        'return_lift_%': round((pnl_t - pnl_b) / pnl_b * 100, 3) if pnl_b != 0 else 0,
        'dd_lift_pp': round((dd_t - dd_b) / CAPITAL * 100, 3),
    }


if __name__ == "__main__":
    print("=" * 100)
    print("  CB67 - Extreme-Fear Long-Hold (Academic Angle #4)")
    print(f"  Hypothesis: extend max_hold by {EXTEND_FACTOR}x for trades entering FNG<25")
    print("=" * 100)

    print("\n=== Step 1: Load + identify eligible cell ===")
    trades, eq_daily = load()
    n_total = len(trades)
    print(f"  Total trades: {n_total}")

    # Inspect exit_reasons
    print("\n  Exit-reason distribution:")
    print(trades['exit_reason'].value_counts().to_string())

    # Identify time-based exits
    time_exits = trades['exit_reason'].str.upper().isin(TIME_BASED_EXITS)
    print(f"\n  Time-based exits (MAX_HOLD/TIME_EXIT/etc): {time_exits.sum()} ({time_exits.mean()*100:.1f}% of trades)")

    # ExtremeFear entries
    ef_entries = trades['fng_bucket'] == 'ExtremeFear'
    print(f"  ExtremeFear (FNG<25) entries: {ef_entries.sum()} ({ef_entries.mean()*100:.1f}% of trades)")

    # Eligible cell: time-exit AND ExtremeFear
    eligible_mask = time_exits & ef_entries
    n_eligible = int(eligible_mask.sum())
    print(f"\n  Eligible cell (time-exit AND ExtremeFear): {n_eligible} trades "
          f"({n_eligible/n_total*100:.1f}% of trades)")
    print(f"  Cell-size principle: {'PASS' if n_eligible/n_total < 0.15 else 'BORDERLINE' if n_eligible/n_total < 0.25 else 'FAIL'} "
          f"(target <15%)")

    if n_eligible < 10:
        print(f"\n  ABORT: cell too small (n={n_eligible}). Cannot meaningfully test hold-time modulation.")
        print("  Consider broader cell (e.g., FNG<35 instead of <25) OR shelf.")
        # Still produce verdict file
        verdict = {
            'verdict': 'SHELF',
            'reason': f'Eligible cell too small (n={n_eligible}) for meaningful analysis',
            'eligible_n': n_eligible,
            'eligible_pct': round(n_eligible/n_total*100, 2),
        }
        pd.DataFrame([verdict]).to_csv(OUT_DIR / 'CB67_verdict.csv', index=False)
        print(f"\n  -> SHELF. Saved verdict to CB67_verdict.csv")
        import sys
        sys.exit(0)

    # === Step 2: Counterfactual extension ===
    print("\n=== Step 2: Counterfactual extension simulation ===")
    print(f"  Loading 4h OHLCV...")
    ohlcv = load_ohlcv()
    print(f"  Loaded: {list(ohlcv.keys())}")

    eligible_trades = trades[eligible_mask].copy().reset_index(drop=True)
    print(f"\n  Eligible trades by strategy:")
    print(eligible_trades['strategy'].value_counts().to_string())
    print(f"\n  Eligible trades by year:")
    print(eligible_trades.groupby(eligible_trades['year']).size().to_string())

    # Compute counterfactual P&L
    print(f"\n  Computing counterfactual P&L for {n_eligible} trades...")
    cf_pnls = []
    cf_prices = []
    for _, t in eligible_trades.iterrows():
        if t['asset'] not in ohlcv:
            cf_pnls.append(np.nan)
            cf_prices.append(np.nan)
            continue
        cf_pnl, cf_price = compute_counterfactual_pnl(t, ohlcv[t['asset']])
        cf_pnls.append(cf_pnl)
        cf_prices.append(cf_price)
    eligible_trades['cf_pnl'] = cf_pnls
    eligible_trades['cf_close'] = cf_prices
    eligible_trades['extra_pnl'] = eligible_trades['cf_pnl'] - eligible_trades['pnl']

    valid = eligible_trades.dropna(subset=['cf_pnl'])
    print(f"  Successfully computed counterfactual for {len(valid)}/{n_eligible} trades")

    if len(valid) == 0:
        print(f"\n  No valid counterfactuals — likely OHLCV data missing or insufficient lookahead room.")
        verdict = {
            'verdict': 'SHELF',
            'reason': 'No valid counterfactual P&L computations',
        }
        pd.DataFrame([verdict]).to_csv(OUT_DIR / 'CB67_verdict.csv', index=False)
        import sys
        sys.exit(0)

    print(f"\n  Counterfactual P&L summary:")
    print(f"    Original eligible-cell total P&L:   ${valid['pnl'].sum():>10,.0f}")
    print(f"    Extended eligible-cell total P&L:   ${valid['cf_pnl'].sum():>10,.0f}")
    print(f"    Extra P&L from extension:           ${valid['extra_pnl'].sum():>+10,.0f}")
    print(f"    Avg extra per trade:                ${valid['extra_pnl'].mean():>+10,.0f}")
    print(f"    Trades improved by extension:       {(valid['extra_pnl']>0).sum()}/{len(valid)} ({(valid['extra_pnl']>0).mean()*100:.0f}%)")
    print(f"    Trades hurt by extension:           {(valid['extra_pnl']<0).sum()}/{len(valid)} ({(valid['extra_pnl']<0).mean()*100:.0f}%)")

    # Per-strategy
    print("\n  Per-strategy extra-pnl breakdown:")
    strat_brk = valid.groupby('strategy').agg(
        n=('extra_pnl', 'count'),
        original_pnl=('pnl', 'sum'),
        extended_pnl=('cf_pnl', 'sum'),
        extra_pnl=('extra_pnl', 'sum'),
        avg_extra=('extra_pnl', 'mean'),
    ).round(0)
    print(strat_brk.to_string())

    # === Step 3: Apply gauntlet rules ===
    print("\n=== Step 3: Apply codified gauntlet rules ===")

    # Build full treatment trades dataframe
    treatment = trades.copy()
    extra_by_idx = pd.Series(0.0, index=trades.index)
    for orig_idx_in_eligible, t in valid.iterrows():
        # Find the original trades-row matching by entry_time + strategy + asset
        match = trades[(trades['entry_time'] == t['entry_time']) &
                       (trades['strategy'] == t['strategy']) &
                       (trades['asset'] == t['asset'])]
        if len(match) >= 1:
            extra_by_idx.loc[match.index[0]] = t['extra_pnl']
    treatment['pnl'] = treatment['pnl'] + extra_by_idx

    # Rule 1
    eligible_dates = set(valid['entry_time'].dt.tz_localize(None).dt.date.tolist()
                         if valid['entry_time'].dt.tz is not None
                         else valid['entry_time'].dt.date.tolist())
    r1 = rule1_concentration(eligible_dates, eq_daily)
    print(f"\n  Rule 1 (concentration of eligible cell on worst-DD bars):")
    print(f"    Concentration: {r1['rule1_concentration_pct']}% (threshold: {CONCENTRATION_THRESHOLD*100:.0f}%)")
    print(f"    Overlap: {r1['rule1_overlap_days']}/{r1['rule1_worst_day_n']} worst-DD days")
    print(f"    Verdict: {'PASS' if r1['rule1_pass'] else 'FAIL'}")

    # Rule 2
    extra_by_year = valid.groupby('year')['extra_pnl'].sum()
    r2 = rule2_year_stability(extra_by_year)
    print(f"\n  Rule 2 (year-stability of extra P&L):")
    print(f"    Years positive: {r2['yrs_positive']}/{r2['yrs_total']}")
    print(f"    Max year share: {r2['max_share_pct']}%")
    print(f"    Yearly breakdown: {r2['breakdown']}")
    print(f"    Verdict: {'PASS' if r2['rule2_pass'] else 'FAIL'}")

    # Rule 3
    r3 = rule3_pareto(trades, treatment)
    print(f"\n  Rule 3 (Pareto-delta vs baseline):")
    print(f"    Sharpe lift:   {r3['sharpe_lift']:+.4f}")
    print(f"    Return lift:   ${r3['return_lift_$']:+,.0f} ({r3['return_lift_%']:+.3f}%)")
    print(f"    DD lift:       {r3['dd_lift_pp']:+.3f}pp of capital")
    print(f"    Verdict: {'PASS' if r3['rule3_pass'] else 'FAIL'}")

    all_pass = r1['rule1_pass'] and r2['rule2_pass'] and r3['rule3_pass']

    # === Verdict ===
    print("\n" + "=" * 100)
    print("  CB67 VERDICT")
    print("=" * 100)
    if all_pass:
        print(f"  ALL 3 RULES PASS. Hold-time extension is a real edge.")
        print(f"  Magnitude: +${r3['return_lift_$']:,.0f} return ({r3['return_lift_%']:+.2f}%), "
              f"Sharpe {r3['sharpe_lift']:+.4f}.")
        if abs(r3['return_lift_%']) >= 0.5:
            print(f"  -> Phase 2 deploy candidate (after CB57 has 6+ months live).")
            verdict = 'SHIP_PHASE2'
        else:
            print(f"  -> NOISE-LEVEL incremental. Phase 2 only if other batches stack with it.")
            verdict = 'MARGINAL'
    else:
        failing = []
        if not r1['rule1_pass']: failing.append('Rule 1')
        if not r2['rule2_pass']: failing.append('Rule 2')
        if not r3['rule3_pass']: failing.append('Rule 3')
        print(f"  FAIL on {' + '.join(failing)}.")
        print(f"  -> SHELF.")
        verdict = 'SHELF'

    # Save outputs
    valid.to_csv(OUT_DIR / 'CB67_eligible_trades.csv', index=False)
    pd.DataFrame([{
        'verdict': verdict,
        'eligible_n': n_eligible,
        'eligible_pct': round(n_eligible/n_total*100, 2),
        'rule1_pass': r1['rule1_pass'],
        'rule1_concentration_pct': r1['rule1_concentration_pct'],
        'rule2_pass': r2['rule2_pass'],
        'rule2_yrs_positive': r2['yrs_positive'],
        'rule2_max_share_pct': r2['max_share_pct'],
        'rule3_pass': r3['rule3_pass'],
        'rule3_sharpe_lift': r3['sharpe_lift'],
        'rule3_return_lift_$': r3['return_lift_$'],
        'rule3_return_lift_pct': r3['return_lift_%'],
        'rule3_dd_lift_pp': r3['dd_lift_pp'],
    }]).to_csv(OUT_DIR / 'CB67_verdict.csv', index=False)
    print(f"\nFiles:")
    print(f"  {OUT_DIR / 'CB67_eligible_trades.csv'}")
    print(f"  {OUT_DIR / 'CB67_verdict.csv'}")

    print(f"\n  CAVEAT: counterfactual model is naive — assumes trailing stop / breakeven didn't")
    print(f"  exit during the extension window. Real bar-level rerun would be more accurate.")
    print(f"  This estimate is generous (overstates extension benefit).")
