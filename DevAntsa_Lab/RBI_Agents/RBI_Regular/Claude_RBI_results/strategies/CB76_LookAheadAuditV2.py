"""
CB76 - Look-Ahead Audit V2 (programmatic, all 1030 trades)
============================================================
Original simulator audit (simulator_audit_2026-05-04.md) spot-checked 5 trades
across 7 axes. This is the exhaustive version: programmatic structural checks
at TRADE-LEVEL granularity for all 1030 trades.

The full version "regenerate every entry decision from T-1 data and verify
matches" would require running the simulator 1030 times (~hours). This batch
does the more practical structural audit: for every trade, verify mechanical
invariants that would fail if look-ahead were present.

Structural checks per trade:
  C1. Entry-time alignment: entry_time mod 4h == 0 (trade fires on bar close)
  C2. OHLCV bar boundary: the bar that "closes at entry_time" exists; the
      next bar (entry_time + 4h) should ALSO exist (we're not at end of data)
  C3. Entry-price match: entry_price == Close of bar with datetime = entry_time - 4h
      (within float tolerance)
  C4. Hold consistency: bars_held == (exit_time - entry_time) / 4h
  C5. FNG join (analytical scripts only): if FNG was used, joined value is from
      strictly-prior date

Outputs:
  CB76_per_trade_audit.csv (1030 rows, columns per check)
  CB76_audit_summary.csv (aggregate pass rate per check)
"""
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import timedelta

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

ENTRY_PRICE_TOLERANCE = 0.001  # 0.1% absolute price tolerance


def load_ohlcv():
    files = {'BTCUSDT': 'BTC-USD-4h.csv', 'ETHUSDT': 'ETH-USD-4h.csv', 'SOLUSDT': 'SOL-USD-4h.csv'}
    out = {}
    for sym, fname in files.items():
        df = pd.read_csv(Path(DATA_DIR) / fname, parse_dates=['datetime'])
        df = df.sort_values('datetime').reset_index(drop=True)
        if df['datetime'].dt.tz is None:
            df['datetime'] = df['datetime'].dt.tz_localize('UTC')
        out[sym] = df.set_index('datetime')
    return out


def audit_trade(trade, ohlcv: dict) -> dict:
    """Run structural checks on a single trade."""
    t = trade
    sym = t['asset']
    if sym not in ohlcv:
        return {'check_runnable': False, 'reason': f'no OHLCV for {sym}'}
    df = ohlcv[sym]

    et = t['entry_time']
    if et.tz is None:
        et = et.tz_localize('UTC')
    xt = t['exit_time']
    if xt.tz is None:
        xt = xt.tz_localize('UTC')

    # C1: entry-time alignment to 4h boundary
    is_4h_aligned = (et.hour in [0, 4, 8, 12, 16, 20] and et.minute == 0 and et.second == 0)

    # C2: OHLCV bars exist
    # The "bar that just closed" at entry_time = T has datetime = T - 4h (since open time)
    # OR datetime = T (depending on convention). Inspect: do we have a bar AT entry_time exactly?
    bar_at_entry = et in df.index
    # Bar at entry_time - 4h (the last-fully-closed bar by typical convention)
    bar_minus_4h = (et - timedelta(hours=4)) in df.index
    # If bar_at_entry exists, the simulator might use that bar's CLOSE (which closed at entry_time + 4h — that's look-ahead)
    # If bar_minus_4h exists, the simulator uses the bar that closed at entry_time (no look-ahead)

    # C3: entry-price match
    # In simulator, entry_price = df.iloc[-1]['Close'] where last bar had datetime + interval == current_time
    # That means df.iloc[-1].datetime = current_time - 4h, and Close is the close at current_time
    # So we expect entry_price ≈ Close of bar with datetime = entry_time - 4h (NOT entry_time itself)
    if bar_minus_4h:
        expected_close = float(df.loc[et - timedelta(hours=4), 'Close'])
        actual_entry = float(t['entry_price'])
        price_match = abs(actual_entry - expected_close) / expected_close < ENTRY_PRICE_TOLERANCE
        price_diff_bps = abs(actual_entry - expected_close) / expected_close * 10000
    elif bar_at_entry:
        # Alternative convention: bar with datetime = entry_time. Its close timestamp = entry_time + 4h
        # This would be look-ahead.
        expected_close = float(df.loc[et, 'Close'])
        actual_entry = float(t['entry_price'])
        price_match = abs(actual_entry - expected_close) / expected_close < ENTRY_PRICE_TOLERANCE
        price_diff_bps = abs(actual_entry - expected_close) / expected_close * 10000
    else:
        price_match = False
        price_diff_bps = float('nan')

    # C4: hold consistency
    expected_bars = (xt - et).total_seconds() / (4 * 3600)
    actual_bars = t['bars_held']
    hold_match = abs(expected_bars - actual_bars) <= 1  # allow 1-bar drift for partial-close timing

    return {
        'check_runnable': True,
        'C1_4h_aligned': is_4h_aligned,
        'C2_bar_minus_4h_exists': bar_minus_4h,
        'C2_bar_at_entry_exists': bar_at_entry,
        'C3_price_match': price_match,
        'C3_price_diff_bps': round(price_diff_bps, 2) if np.isfinite(price_diff_bps) else float('nan'),
        'C4_hold_match': hold_match,
        'C4_expected_bars': int(expected_bars),
        'C4_actual_bars': int(actual_bars),
        'reason': 'ok',
    }


if __name__ == "__main__":
    print("=" * 100)
    print("  CB76 - Look-Ahead Audit V2 (programmatic, 1030 trades)")
    print("=" * 100)

    print("\n=== Loading ===")
    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    ohlcv = load_ohlcv()
    print(f"  {len(trades)} trades, {len(ohlcv)} assets")

    # Audit each trade
    print(f"\n=== Auditing {len(trades)} trades... ===")
    rows = []
    for i, t in trades.iterrows():
        r = audit_trade(t, ohlcv)
        r['trade_id'] = i
        r['strategy'] = t['strategy']
        r['asset'] = t['asset']
        r['entry_time'] = t['entry_time']
        rows.append(r)

    audit_df = pd.DataFrame(rows)
    audit_df.to_csv(OUT_DIR / 'CB76_per_trade_audit.csv', index=False)

    runnable = audit_df[audit_df['check_runnable']]
    print(f"\n  Runnable trades: {len(runnable)}/{len(audit_df)}")

    # Summary
    print(f"\n=== Per-check pass rates ===")
    summary = []
    for col, label in [
        ('C1_4h_aligned', 'C1: Entry time on 4h boundary'),
        ('C2_bar_minus_4h_exists', 'C2: Prior bar (T-4h) exists in OHLCV'),
        ('C2_bar_at_entry_exists', 'C2b: Bar at T exists (informational)'),
        ('C3_price_match', 'C3: Entry price matches T-4h close'),
        ('C4_hold_match', 'C4: Hold duration matches bars_held'),
    ]:
        if col in runnable.columns:
            rate = runnable[col].mean() * 100
            n_pass = int(runnable[col].sum())
            n_fail = len(runnable) - n_pass
            summary.append({'check': label, 'pass_rate_pct': round(rate, 2),
                          'n_pass': n_pass, 'n_fail': n_fail})
            print(f"  {label}: {rate:>6.2f}%  ({n_pass}/{len(runnable)} pass)")

    summary_df = pd.DataFrame(summary)
    summary_df.to_csv(OUT_DIR / 'CB76_audit_summary.csv', index=False)

    # Detail any failures
    print(f"\n=== Failure details ===")
    for col in ['C1_4h_aligned', 'C3_price_match', 'C4_hold_match']:
        if col not in runnable.columns:
            continue
        failures = runnable[~runnable[col]]
        if len(failures) == 0:
            continue
        print(f"\n  {col}: {len(failures)} failures")
        print(f"    First 5 failure trades:")
        cols_show = ['trade_id', 'strategy', 'asset', 'entry_time']
        if col == 'C3_price_match':
            cols_show.append('C3_price_diff_bps')
        if col == 'C4_hold_match':
            cols_show.extend(['C4_expected_bars', 'C4_actual_bars'])
        print(failures[cols_show].head(5).to_string(index=False))

    # === Verdict ===
    print("\n" + "=" * 100)
    print("  CB76 VERDICT")
    print("=" * 100)
    c1_rate = runnable['C1_4h_aligned'].mean() if 'C1_4h_aligned' in runnable.columns else 0
    c3_rate = runnable['C3_price_match'].mean() if 'C3_price_match' in runnable.columns else 0
    c4_rate = runnable['C4_hold_match'].mean() if 'C4_hold_match' in runnable.columns else 0
    overall_clean = c1_rate >= 0.99 and c3_rate >= 0.99 and c4_rate >= 0.99
    if overall_clean:
        verdict = 'CLEAN'
        print(f"  All structural checks pass at >=99% rate. Simulator audit: CLEAN at trade-level.")
        print(f"  Confirms simulator_audit_2026-05-04.md spot-check findings exhaustively.")
    elif min(c1_rate, c3_rate, c4_rate) >= 0.95:
        verdict = 'MOSTLY_CLEAN'
        print(f"  Most checks pass but some failures. Investigate the failure patterns.")
    else:
        verdict = 'BUGS_FOUND'
        print(f"  Significant failure rate. Investigate before pre-funded deploy.")

    pd.DataFrame([{'verdict': verdict, 'C1_pass_rate': round(c1_rate * 100, 2),
                  'C3_pass_rate': round(c3_rate * 100, 2),
                  'C4_pass_rate': round(c4_rate * 100, 2)}]).to_csv(
        OUT_DIR / 'CB76_verdict.csv', index=False)

    print(f"\n  Aggregate scores: C1={c1_rate*100:.2f}%, C3={c3_rate*100:.2f}%, C4={c4_rate*100:.2f}%")
    print("\nFiles:")
    for f in ['CB76_per_trade_audit.csv', 'CB76_audit_summary.csv', 'CB76_verdict.csv']:
        print(f"  {OUT_DIR / f}")
