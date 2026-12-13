"""
CB71 - Funding-Rate Basis-Trade Overlay
=========================================
Hypothesis: when portfolio is LONG an asset AND funding rate is positive, add
a SHORT futures hedge of equal notional to harvest funding carry. Hedge cancels
price exposure (delta-neutral); only funding rate is collected.

Net P&L per overlay trade:
  net = sum(funding_per_settlement * notional)  -  2 * commission_pct * notional
        ----------- carry collected -----------    ----- hedge round-trip -----

Sign on `funding_per_settlement`: positive means longs PAY shorts. So a SHORT
position COLLECTS funding when funding > 0.

Settlements every 8h on Bybit (00, 08, 16 UTC). For a 24h hold, 3 settlements.

Method:
  - For each v12 LONG trade, look up funding rate at each 8h settlement during
    the holding period.
  - Compute: carry_collected = sum(positive_funding_settlements) * notional
  - Subtract: hedge_round_trip_cost = 2 * 0.0006 * notional (Bybit V5 taker)
  - Net overlay P&L = carry - cost, applied only when funding > THRESHOLD at entry.
  - Sweep entry threshold {0.0% (always), 0.025%, 0.05%, 0.10%}.

Apply codified gauntlet rules (this is an additive overlay, not a scaler):
  - Rule 1 (concentration): does the overlay cell intersect baseline worst-DD?
    The overlay is hedged, so its P&L is NOT correlated with portfolio DD.
    Rule 1 doesn't apply meaningfully — flag and proceed.
  - Rule 2 (year-stability): >=4/6 yrs the overlay net P&L is positive.
  - Rule 3 (Pareto): Sharpe / Return / DD vs baseline (overlay added to existing P&L).

Outputs: CB71_overlay_per_trade.csv, CB71_threshold_sweep.csv, CB71_verdict.csv
"""
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import timedelta

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
ALT_DATA_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

CAPITAL = 200_000
HEDGE_COMMISSION_PCT = 0.0006  # Bybit V5 taker, per side
HEDGE_ROUND_TRIP = 2 * HEDGE_COMMISSION_PCT  # = 0.12% on notional
THRESHOLDS = [0.00000, 0.00025, 0.00050, 0.00100]  # 0%, 2.5bp, 5bp, 10bp per 8h

DD_TOLERANCE_PP = 1.0


def load_funding(asset: str) -> pd.DataFrame:
    """Load Bybit funding history for asset. timestamp in ms."""
    fname = f"{asset}_funding.csv"
    path = Path(ALT_DATA_DIR) / fname
    df = pd.read_csv(path, parse_dates=['datetime'])
    df = df.sort_values('datetime').reset_index(drop=True)
    if df['datetime'].dt.tz is None:
        df['datetime'] = df['datetime'].dt.tz_localize('UTC')
    return df


def funding_during_hold(funding: pd.DataFrame, entry_time, exit_time, threshold: float) -> tuple:
    """Sum funding rates with settlements strictly between entry and exit.
    Only count settlements where funding > threshold (positive carry hedge)."""
    if entry_time.tz is None:
        entry_time = entry_time.tz_localize('UTC')
    if exit_time.tz is None:
        exit_time = exit_time.tz_localize('UTC')
    mask = (funding['datetime'] > entry_time) & (funding['datetime'] <= exit_time)
    in_window = funding.loc[mask]
    qualifying = in_window[in_window['funding_rate'] > threshold]
    return float(qualifying['funding_rate'].sum()), int(len(qualifying)), int(len(in_window))


if __name__ == "__main__":
    print("=" * 100)
    print("  CB71 - Funding-Rate Basis-Trade Overlay")
    print(f"  Hedge cost: {HEDGE_ROUND_TRIP*100:.2f}% notional round-trip (Bybit V5 taker)")
    print(f"  Settlements: every 8h (00/08/16 UTC)")
    print("=" * 100)

    print("\n=== Step 1: Load trades + funding history ===")
    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    funding = {}
    for asset in ['BTCUSDT', 'ETHUSDT', 'SOLUSDT']:
        funding[asset] = load_funding(asset)
        print(f"  {asset}: {len(funding[asset])} settlements "
              f"({funding[asset]['datetime'].min().date()} to {funding[asset]['datetime'].max().date()})")

    # Long-only: SHORT hedges work for LONG primary positions
    longs = trades[trades['direction'] == 'LONG'].copy()
    print(f"\n  LONG trades: {len(longs)} of {len(trades)} total")

    # Estimate notional per trade
    notionals = []
    for _, t in longs.iterrows():
        ret_pct = (t['exit_price'] - t['entry_price']) / t['entry_price']
        notionals.append(abs(t['pnl'] / ret_pct) if abs(ret_pct) > 1e-9 else float('nan'))
    longs['notional'] = notionals
    longs = longs.dropna(subset=['notional']).copy()
    print(f"  Valid notionals: {len(longs)} trades")

    # === Step 2: Threshold sweep ===
    print("\n=== Step 2: Threshold sweep ===")
    sweep_rows = []
    for thr in THRESHOLDS:
        thr_label = f"{thr*100:.4f}%"
        per_trade_rows = []
        for _, t in longs.iterrows():
            if t['asset'] not in funding:
                continue
            funding_sum, n_qualifying, n_in_window = funding_during_hold(
                funding[t['asset']], t['entry_time'], t['exit_time'], thr)
            carry = funding_sum * t['notional']
            cost = HEDGE_ROUND_TRIP * t['notional']
            # Only apply overlay if at least 1 qualifying settlement (else no hedge to take)
            if n_qualifying == 0:
                net = 0.0
                applied = False
            else:
                net = carry - cost
                applied = True
            per_trade_rows.append({
                'strategy': t['strategy'], 'asset': t['asset'],
                'entry_time': t['entry_time'], 'exit_time': t['exit_time'],
                'notional': t['notional'], 'pnl_orig': t['pnl'],
                'funding_sum': funding_sum,
                'n_qualifying_settlements': n_qualifying,
                'n_settlements_in_window': n_in_window,
                'carry_$': round(carry, 2),
                'cost_$': round(cost, 2),
                'net_overlay_$': round(net, 2),
                'overlay_applied': applied,
            })

        per_trade_df = pd.DataFrame(per_trade_rows)
        applied = per_trade_df[per_trade_df['overlay_applied']]
        n_applied = len(applied)
        total_net = applied['net_overlay_$'].sum()
        total_carry = applied['carry_$'].sum()
        total_cost = applied['cost_$'].sum()
        avg_net_per_trade = total_net / n_applied if n_applied > 0 else 0
        wr = (applied['net_overlay_$'] > 0).mean() * 100 if n_applied > 0 else 0

        sweep_rows.append({
            'threshold': thr_label,
            'threshold_pct': thr * 100,
            'n_overlays_applied': n_applied,
            'pct_of_long_trades': round(n_applied / len(longs) * 100, 1),
            'total_carry_$': round(total_carry, 0),
            'total_cost_$': round(total_cost, 0),
            'total_net_$': round(total_net, 0),
            'avg_net_per_trade_$': round(avg_net_per_trade, 2),
            'overlay_wr_%': round(wr, 1),
        })

        # Save the largest threshold's per-trade for later analysis
        if thr == THRESHOLDS[2]:  # save the 5bp threshold detail
            per_trade_df.to_csv(OUT_DIR / 'CB71_overlay_per_trade.csv', index=False)

    sweep_df = pd.DataFrame(sweep_rows)
    sweep_df.to_csv(OUT_DIR / 'CB71_threshold_sweep.csv', index=False)
    print(sweep_df.to_string(index=False))

    # === Step 3: Apply codified gauntlet for the best threshold ===
    print("\n=== Step 3: Gauntlet for best threshold ===")
    best_idx = sweep_df['total_net_$'].idxmax()
    best = sweep_df.iloc[best_idx]
    best_thr = best['threshold_pct'] / 100
    print(f"  Best threshold: {best['threshold']} (net ${best['total_net_$']:,.0f})")

    # Apply overlay at best threshold to compute aggregate metrics
    per_trade_rows = []
    for _, t in longs.iterrows():
        if t['asset'] not in funding:
            continue
        funding_sum, n_q, _ = funding_during_hold(funding[t['asset']],
                                                  t['entry_time'], t['exit_time'], best_thr)
        carry = funding_sum * t['notional']
        cost = HEDGE_ROUND_TRIP * t['notional']
        net = (carry - cost) if n_q > 0 else 0.0
        per_trade_rows.append({
            'entry_time': t['entry_time'], 'exit_time': t['exit_time'],
            'pnl_orig': t['pnl'], 'net_overlay': net,
            'pnl_with_overlay': t['pnl'] + net, 'year': t['entry_time'].year,
        })
    overlay_df = pd.DataFrame(per_trade_rows)

    # Year-stability of net overlay
    yearly = overlay_df.groupby('year')['net_overlay'].sum()
    yrs_positive = int((yearly > 0).sum())
    yrs_total = int(len(yearly))
    total_overlay = yearly.sum()
    max_share = (yearly.abs().max() / abs(total_overlay) * 100) if total_overlay != 0 else 999.9
    print(f"\n  Rule 2 (year-stability of overlay net):")
    print(f"    Years positive: {yrs_positive}/{yrs_total}")
    print(f"    Max year share: {max_share:.1f}%")
    print(f"    Yearly: {yearly.round(0).to_dict()}")
    rule2_pass = bool(yrs_positive >= 4 and max_share <= 60.0)
    print(f"    Rule 2: {'PASS' if rule2_pass else 'FAIL'}")

    # Rule 3: Pareto vs baseline
    # Apply overlay to all trades' P&L (overlay adds to existing P&L)
    full = trades.copy()
    full['overlay_net'] = 0.0
    full = full.merge(overlay_df[['entry_time', 'exit_time', 'net_overlay']],
                      on=['entry_time', 'exit_time'], how='left')
    full['net_overlay'] = full['net_overlay'].fillna(0)
    full['pnl_t'] = full['pnl'] + full['net_overlay']

    rets_b = full['pnl'] / CAPITAL
    rets_t = full['pnl_t'] / CAPITAL
    sharpe_b = rets_b.mean() / rets_b.std() * np.sqrt(206) if rets_b.std() > 0 else 0
    sharpe_t = rets_t.mean() / rets_t.std() * np.sqrt(206) if rets_t.std() > 0 else 0
    eq_b = full.sort_values('exit_time')['pnl'].cumsum()
    eq_t = full.sort_values('exit_time')['pnl_t'].cumsum()
    dd_b = (eq_b.expanding().max() - eq_b).max()
    dd_t = (eq_t.expanding().max() - eq_t).max()

    sharpe_lift = sharpe_t - sharpe_b
    return_lift = full['pnl_t'].sum() - full['pnl'].sum()
    return_lift_pct = return_lift / full['pnl'].sum() * 100
    dd_lift = (dd_t - dd_b) / CAPITAL * 100
    rule3_pass = bool(sharpe_lift >= 0 and return_lift >= 0 and dd_lift <= DD_TOLERANCE_PP)

    print(f"\n  Rule 3 (Pareto):")
    print(f"    Sharpe lift:   {sharpe_lift:+.4f}")
    print(f"    Return lift:   ${return_lift:+,.0f} ({return_lift_pct:+.2f}%)")
    print(f"    DD lift:       {dd_lift:+.3f}pp")
    print(f"    Rule 3: {'PASS' if rule3_pass else 'FAIL'}")

    all_pass = rule2_pass and rule3_pass

    # === Verdict ===
    print("\n" + "=" * 100)
    print("  CB71 VERDICT")
    print("=" * 100)
    if all_pass:
        if abs(return_lift_pct) >= 1.0:
            verdict = 'SHIP_PHASE2'
            print(f"  Rules 2+3 PASS at threshold {best['threshold']}.")
            print(f"  Net overlay return lift: ${return_lift:,.0f} ({return_lift_pct:+.2f}%)")
            print(f"  -> Phase 2 deploy candidate. Operationally non-trivial: needs sub-account hedge "
                  f"venue + margin mgmt.")
        else:
            verdict = 'NOISE_LEVEL'
            print(f"  Rules pass but lift {return_lift_pct:+.2f}% is noise. SHELF.")
    else:
        verdict = 'SHELF'
        print(f"  Rules FAIL. Funding overlay does not survive gauntlet.")

    pd.DataFrame([{
        'verdict': verdict,
        'best_threshold_pct': best['threshold_pct'],
        'overlays_applied': int(best['n_overlays_applied']),
        'total_net_$': round(return_lift, 0),
        'return_lift_pct': round(return_lift_pct, 3),
        'sharpe_lift': round(sharpe_lift, 4),
        'dd_lift_pp': round(dd_lift, 3),
        'rule2_pass': rule2_pass,
        'rule3_pass': rule3_pass,
    }]).to_csv(OUT_DIR / 'CB71_verdict.csv', index=False)

    print("\n  CAVEAT: this assumes hedge fills are zero-slippage and margin is always available.")
    print("  Real implementation needs:")
    print("    - Cross-margin sub-account or separate hedge account")
    print("    - Hedge entry/exit timing tied to PRIMARY position lifecycle")
    print("    - Capital reserved for hedge collateral (~10-20% of notional)")

    print("\nFiles:")
    print(f"  {OUT_DIR / 'CB71_threshold_sweep.csv'}")
    print(f"  {OUT_DIR / 'CB71_overlay_per_trade.csv'}")
    print(f"  {OUT_DIR / 'CB71_verdict.csv'}")
