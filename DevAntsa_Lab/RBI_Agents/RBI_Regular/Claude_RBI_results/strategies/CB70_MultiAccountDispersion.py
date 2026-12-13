"""
CB70 - Multi-Account Liquidity Dispersion Check
=================================================
Decision input for multi-account scaling: how much extra slippage do we pay if
4 accounts hit Bybit at the SAME 4h bar boundary vs spread by 1-second jitter?

Method (square-root impact model, Almgren-Chriss):
  Impact_pct = k * sigma * sqrt(Q / V_4h)
  where:
    sigma = per-bar realized vol of asset
    Q = order notional in USD
    V_4h = 4h bar dollar volume on the exchange
    k = empirical constant (typical 0.5-1.0 for liquid futures; we use 0.8)

Scenarios:
  A. SOLO (current single-account): per-trade impact = k * sigma * sqrt(Q / V)
  B. 4x SIMULTANEOUS: aggregate Q = 4Q, total slippage cost = k * sigma * sqrt(4Q / V)
     But this slippage is paid by the LAST account into the book; earlier accounts
     pay progressively less. Average per-account slippage ~ 2/3 of aggregate.
  C. 4x JITTERED (1s spread): each account pays solo-equivalent slippage.

Alpha haircut from running 4 accounts:
  Delta_per_trade = (Scenario B avg per-account slippage) - (Scenario A solo slippage)
  Total alpha haircut = sum across 1030 v12 trades * notional

Decision rule: if total haircut > 5% of baseline return ($87K of $1.74M), recommend
jitter. If < 1%, simultaneous is fine.

Inputs:
  - v12 trade log (1030 trades) for notionals and timing
  - 4h OHLCV with Volume column for V_4h estimates
"""
import pandas as pd
import numpy as np
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

CAPITAL = 200_000
N_ACCOUNTS = 4
IMPACT_K = 0.8  # Almgren-Chriss empirical constant for liquid crypto futures
N_FILLS_PER_TRADE = 2  # entry + exit


def load_ohlcv():
    files = {'BTCUSDT': 'BTC-USD-4h.csv', 'ETHUSDT': 'ETH-USD-4h.csv', 'SOLUSDT': 'SOL-USD-4h.csv'}
    out = {}
    for sym, fname in files.items():
        df = pd.read_csv(Path(DATA_DIR) / fname, parse_dates=['datetime']).rename(columns={
            'datetime': 'date'})
        df = df.sort_values('date').reset_index(drop=True)
        df['Close'] = df['Close'].astype(float)
        df['Volume'] = df['Volume'].astype(float)
        df['dollar_volume_4h'] = df['Close'] * df['Volume']
        df['return'] = df['Close'].pct_change()
        df['vol_30d'] = df['return'].rolling(180).std()  # 30 days = 180 4h bars
        out[sym] = df
    return out


def lookup_at(ohlcv: pd.DataFrame, target_time: pd.Timestamp, col: str) -> float:
    if target_time.tz is not None:
        target_time = target_time.tz_localize(None) if hasattr(target_time, 'tz_localize') else target_time
    target_time_naive = target_time.tz_localize(None) if hasattr(target_time, 'tz') and target_time.tz else target_time
    if ohlcv['date'].dt.tz is not None:
        target_time_naive = pd.Timestamp(target_time).tz_localize('UTC')
    mask = ohlcv['date'] <= target_time_naive
    sub = ohlcv.loc[mask]
    if len(sub) == 0:
        return float('nan')
    return float(sub.iloc[-1][col])


def compute_impact(notional: float, vol_4h_dollars: float,
                  sigma_per_bar: float, k: float = IMPACT_K) -> float:
    """Square-root impact model. Returns slippage as fraction of price."""
    if vol_4h_dollars <= 0 or notional <= 0 or not np.isfinite(sigma_per_bar):
        return 0.0
    return k * sigma_per_bar * np.sqrt(notional / vol_4h_dollars)


if __name__ == "__main__":
    print("=" * 100)
    print("  CB70 - Multi-Account Liquidity Dispersion Check")
    print(f"  N_ACCOUNTS={N_ACCOUNTS} (estimating cost of {N_ACCOUNTS}x simultaneous fills)")
    print(f"  Impact model: Almgren-Chriss square-root, k={IMPACT_K}")
    print("=" * 100)

    print("\n=== Step 1: Load trade log + OHLCV ===")
    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    print(f"  {len(trades)} trades loaded")
    ohlcv = load_ohlcv()
    print(f"  OHLCV loaded: {list(ohlcv.keys())}")

    # Estimate notional per trade (we don't have it in the CSV)
    # Use: notional = pnl / pnl_pct; if pnl_pct unknown, derive from entry/exit prices
    # Most v12 trades hit ~0.5-2% risk on $200K equity, so notional ~$25K-$100K typical
    # Better estimate: use risk_pct * equity_at_trade / stop_dist_pct
    # Without stop_dist, infer notional from (exit_price - entry_price) and pnl
    notionals = []
    for _, t in trades.iterrows():
        if t['direction'] == 'LONG':
            ret_pct = (t['exit_price'] - t['entry_price']) / t['entry_price']
        else:
            ret_pct = (t['entry_price'] - t['exit_price']) / t['entry_price']
        if abs(ret_pct) > 1e-9:
            notional = abs(t['pnl'] / ret_pct)
        else:
            notional = float('nan')
        notionals.append(notional)
    trades['notional'] = notionals
    valid = trades.dropna(subset=['notional'])
    print(f"\n  Notional distribution (USD):")
    print(f"    p10 ${valid['notional'].quantile(0.1):>12,.0f}")
    print(f"    p25 ${valid['notional'].quantile(0.25):>12,.0f}")
    print(f"    p50 ${valid['notional'].quantile(0.50):>12,.0f}")
    print(f"    p75 ${valid['notional'].quantile(0.75):>12,.0f}")
    print(f"    p90 ${valid['notional'].quantile(0.90):>12,.0f}")
    print(f"    max ${valid['notional'].max():>12,.0f}")

    # === Step 2: Per-trade slippage ===
    print("\n=== Step 2: Per-trade slippage estimation ===")
    rows = []
    for _, t in valid.iterrows():
        sym = t['asset']
        if sym not in ohlcv:
            continue
        oh = ohlcv[sym]
        v_entry = lookup_at(oh, t['entry_time'], 'dollar_volume_4h')
        sig_entry = lookup_at(oh, t['entry_time'], 'vol_30d')
        v_exit = lookup_at(oh, t['exit_time'], 'dollar_volume_4h')
        sig_exit = lookup_at(oh, t['exit_time'], 'vol_30d')
        # Solo per-fill slippage
        slip_solo_entry = compute_impact(t['notional'], v_entry, sig_entry)
        slip_solo_exit = compute_impact(t['notional'], v_exit, sig_exit)
        # 4x aggregate per-fill slippage (each account pays the AGGREGATE impact / N_ACCOUNTS on average)
        # If all 4 hit at once, last account pays full agg impact ≈ k*sig*sqrt(4Q/V)
        # First pays 0; spread over 4 -> avg per account is ~half of sqrt(4)*solo = sqrt(2)*solo
        # Use middle estimate: avg multiplier = sqrt(N)/2 + 0.5 = (sqrt(4)+1)/2 = 1.5x
        # Conservative: use full sqrt(N) = 2x for last-in-line
        avg_mult_4x = (np.sqrt(N_ACCOUNTS) + 1) / 2  # = 1.5x
        slip_4x_entry = slip_solo_entry * avg_mult_4x
        slip_4x_exit = slip_solo_exit * avg_mult_4x
        # Total per trade (entry + exit slippage on notional)
        cost_solo = (slip_solo_entry + slip_solo_exit) * t['notional']
        cost_4x = (slip_4x_entry + slip_4x_exit) * t['notional']
        rows.append({
            'strategy': t['strategy'], 'asset': sym, 'notional': t['notional'],
            'pnl': t['pnl'],
            'slip_solo_entry_bps': slip_solo_entry * 10000,
            'slip_4x_entry_bps': slip_4x_entry * 10000,
            'cost_solo_$': cost_solo,
            'cost_4x_$': cost_4x,
            'extra_4x_$': cost_4x - cost_solo,
            'extra_4x_pct_of_pnl': (cost_4x - cost_solo) / abs(t['pnl']) * 100 if t['pnl'] != 0 else 0,
        })
    impact_df = pd.DataFrame(rows)
    impact_df.to_csv(OUT_DIR / 'CB70_per_trade_impact.csv', index=False)

    print(f"\n  Per-asset slippage summary (basis points per fill):")
    asset_summary = impact_df.groupby('asset').agg(
        n=('strategy', 'count'),
        avg_slip_solo_bps=('slip_solo_entry_bps', 'mean'),
        avg_slip_4x_bps=('slip_4x_entry_bps', 'mean'),
        total_cost_solo=('cost_solo_$', 'sum'),
        total_cost_4x=('cost_4x_$', 'sum'),
        total_extra=('extra_4x_$', 'sum'),
    ).round(2)
    print(asset_summary.to_string())

    total_solo = impact_df['cost_solo_$'].sum()
    total_4x = impact_df['cost_4x_$'].sum()
    extra = total_4x - total_solo
    baseline_pnl = trades['pnl'].sum()
    haircut_pct = extra / baseline_pnl * 100

    print(f"\n=== Aggregate slippage cost (1030 trades, 5 yrs) ===")
    print(f"  Solo (1 account):             ${total_solo:>12,.0f}  ({total_solo/CAPITAL*100:.2f}% of equity)")
    print(f"  4x simultaneous fills:        ${total_4x:>12,.0f}  ({total_4x/CAPITAL*100:.2f}% of equity)")
    print(f"  Extra cost from simultaneous: ${extra:>12,.0f}  ({extra/CAPITAL*100:.2f}% of equity)")
    print(f"  Baseline v12 P&L:             ${baseline_pnl:>12,.0f}")
    print(f"  Alpha haircut from 4x simultaneous: {haircut_pct:.2f}% of total P&L")

    # === Decision ===
    print("\n" + "=" * 100)
    print("  CB70 VERDICT")
    print("=" * 100)
    if haircut_pct > 5.0:
        verdict = 'JITTER_REQUIRED'
        print(f"  Alpha haircut {haircut_pct:.2f}% > 5% threshold.")
        print(f"  -> Implement 1-second jitter on multi-account deploys.")
        print(f"  -> Per Account #2 funding: jitter logic must be in place before scaling.")
    elif haircut_pct > 1.0:
        verdict = 'JITTER_RECOMMENDED'
        print(f"  Alpha haircut {haircut_pct:.2f}% in 1-5% range.")
        print(f"  -> Jitter is recommended but not critical. Implement if simple.")
    else:
        verdict = 'SIMULTANEOUS_OK'
        print(f"  Alpha haircut {haircut_pct:.2f}% < 1% — negligible.")
        print(f"  -> Simultaneous fills are fine. No jitter needed.")

    pd.DataFrame([{
        'verdict': verdict,
        'baseline_pnl_$': round(baseline_pnl, 0),
        'extra_cost_4x_$': round(extra, 0),
        'haircut_pct': round(haircut_pct, 2),
        'haircut_pct_per_account': round(haircut_pct / N_ACCOUNTS, 2),
        'n_accounts': N_ACCOUNTS,
        'impact_k': IMPACT_K,
    }]).to_csv(OUT_DIR / 'CB70_verdict.csv', index=False)

    # Per-asset breakdown for SOL/BTC/ETH (different liquidity profiles)
    print("\n=== Per-asset alpha haircut ===")
    for asset in ['BTCUSDT', 'ETHUSDT', 'SOLUSDT']:
        sub = impact_df[impact_df['asset'] == asset]
        if len(sub) == 0:
            continue
        s_solo = sub['cost_solo_$'].sum()
        s_4x = sub['cost_4x_$'].sum()
        s_extra = s_4x - s_solo
        s_pnl = trades[trades['asset'] == asset]['pnl'].sum()
        s_haircut = s_extra / s_pnl * 100 if s_pnl != 0 else 0
        print(f"  {asset}: extra ${s_extra:>10,.0f} on ${s_pnl:>11,.0f} P&L = {s_haircut:.2f}% haircut "
              f"({len(sub)} trades)")

    print("\n  CAVEAT: square-root impact model is theoretical. Real-world impact depends on:")
    print("    - Bybit V5 orderbook depth at the moment (varies 5-20x intraday)")
    print("    - Whether account fills are perp-margined or USDT-collateralized")
    print("    - CFT's prop-firm execution venue may differ from retail Bybit")
    print("  This is a DECISION INPUT, not a precise estimate. Re-test post-Account-#2 first month.")

    print("\nFiles:")
    print(f"  {OUT_DIR / 'CB70_per_trade_impact.csv'}")
    print(f"  {OUT_DIR / 'CB70_verdict.csv'}")
