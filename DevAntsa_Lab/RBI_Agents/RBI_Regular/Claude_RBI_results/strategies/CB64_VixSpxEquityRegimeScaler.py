"""
CB64 - VIX/SPX Equity-Regime Risk Scaler (Cat I #6)
====================================================
Hypothesis from `btc_stocks_correlation_research.md` (2026-05-03):
  BTC-NDX correlation 0.30 baseline / 0.74+ in stress (2026 data).
  ETFs amplified equity link, didn't decouple. Test 3 sub-signals:
    (a) SPX>50DMA AND VIX<20  -> 1.2x risk    [HIGH] sweet-spot boost
    (b) inverse                -> 0.5x risk   [v13-trap candidate]
    (c) hard kill on VIX d>+25% OR VIX>28     [internally-contradictory; we drop]

Per the user's explicit guidance: SCALER never GATE. Drop sub-signal (c).
Test sub-signal (a) UP-scaler primarily; sub-signal (b) DOWN-scaler secondarily.

Method (codified v13 gauntlet rules baked in):
  - Fetch VIX (^VIX) + SPX (^GSPC) daily history from Yahoo via yfinance.
  - Join to 1,030 v12 trades by entry_date.
  - Build cell: SPX > 50DMA AND VIX < 20 (boost cell).
  - Rule 1 (concentration test): does the boost cell intersect baseline worst-DD bars?
  - Rule 2 (year-stability): is the cell net positive in >=4 of 6 yrs, max-yr <60%?
  - Rule 3 (Pareto-delta): trade-cumulative simulation at 1.2x. Pass if Sharpe up,
    Return up, DD within 1pp.
  - Sub-signal (b): also test 0.5x in adverse cell; same gates.
  - Stack with CB60 Thu-NY 1.3x at end.

Outputs:
  CB64_vix_spx_join.csv          - trades w/ VIX/SPX features
  CB64_cell_breakdown.csv        - per-cell P&L matrix
  CB64_gauntlet_results.csv      - Rule 1/2/3 verdicts per sub-signal
  CB64_stacked_simulation.csv    - CB60+CB64 stack
"""
import sys
from datetime import timedelta
from pathlib import Path
import pandas as pd
import numpy as np

try:
    import yfinance as yf
except ImportError:
    print("ERROR: yfinance not installed. Run: pip install yfinance")
    sys.exit(1)

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
EQUITY_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_equity_v12.csv'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

CAPITAL = 200_000
START_DATE = '2020-12-01'    # well before first v12 trade (2021-02-20)
END_DATE = '2026-03-01'

# Codified gauntlet rule thresholds
CONCENTRATION_BOTTOM_PCT = 0.05
CONCENTRATION_THRESHOLD = 0.20
YEAR_MIN_POSITIVE = 4
YEAR_MAX_SHARE = 0.60
DD_TOLERANCE_PP = 1.0     # 1pp of capital


# ---------------------------------------------------------------------------
# Fetch + cache VIX/SPX
# ---------------------------------------------------------------------------
def fetch_vix_spx() -> pd.DataFrame:
    cache_path = OUT_DIR / 'vix_spx_history.csv'
    if cache_path.exists():
        cached = pd.read_csv(cache_path, parse_dates=['date'])
        if cached['date'].max() >= pd.Timestamp(END_DATE) - pd.Timedelta(days=7):
            print(f"  Loaded cache: {len(cached)} rows ({cached['date'].min().date()} to {cached['date'].max().date()})")
            return cached
    print(f"  Fetching VIX + SPX from Yahoo {START_DATE} -> {END_DATE}...")
    vix = yf.download('^VIX', start=START_DATE, end=END_DATE, progress=False, auto_adjust=False)
    spx = yf.download('^GSPC', start=START_DATE, end=END_DATE, progress=False, auto_adjust=False)
    if vix.empty or spx.empty:
        print("ERROR: Yahoo returned empty data; check network or symbol.")
        sys.exit(1)
    # Flatten multi-index if present
    if isinstance(vix.columns, pd.MultiIndex):
        vix.columns = [c[0] for c in vix.columns]
    if isinstance(spx.columns, pd.MultiIndex):
        spx.columns = [c[0] for c in spx.columns]
    vix = vix[['Close']].rename(columns={'Close': 'vix_close'}).reset_index()
    vix.columns = ['date', 'vix_close']
    spx = spx[['Close']].rename(columns={'Close': 'spx_close'}).reset_index()
    spx.columns = ['date', 'spx_close']
    df = vix.merge(spx, on='date', how='outer').sort_values('date').reset_index(drop=True)
    df['spx_50dma'] = df['spx_close'].rolling(50, min_periods=20).mean()
    df['vix_pct_change_1d'] = df['vix_close'].pct_change()
    df.to_csv(cache_path, index=False)
    print(f"  Saved cache: {len(df)} rows")
    return df


# ---------------------------------------------------------------------------
# Join trades with VIX/SPX (using PRIOR-DAY close — no look-ahead)
# ---------------------------------------------------------------------------
def join_trades_vix_spx(trades: pd.DataFrame, vix_spx: pd.DataFrame) -> pd.DataFrame:
    trades['entry_date'] = (trades['entry_time'].dt.tz_localize(None).dt.date
                            if trades['entry_time'].dt.tz is not None
                            else trades['entry_time'].dt.date)
    trades['entry_date_dt'] = pd.to_datetime(trades['entry_date'])

    # For each trade, find the LAST equity-market-close that happened BEFORE the trade entry
    # Equity markets close ~21:00 UTC. Crypto trades at any time.
    # Conservative: use the prior-day's close for any trade (avoids same-day look-ahead).
    vix_spx_sorted = vix_spx.sort_values('date').reset_index(drop=True)
    vix_spx_sorted['date'] = pd.to_datetime(vix_spx_sorted['date'])

    merged = pd.merge_asof(
        trades.sort_values('entry_date_dt'),
        vix_spx_sorted[['date', 'vix_close', 'spx_close', 'spx_50dma', 'vix_pct_change_1d']],
        left_on='entry_date_dt',
        right_on='date',
        direction='backward',
        allow_exact_matches=False,    # Use STRICTLY-prior close — no look-ahead
    )
    return merged.drop(columns=['date'])


# ---------------------------------------------------------------------------
# Codified gauntlet rules
# ---------------------------------------------------------------------------
def rule1_concentration(trades: pd.DataFrame, eq_daily: pd.DataFrame, mask: pd.Series) -> dict:
    n_days = len(eq_daily.dropna(subset=['daily_ret']))
    bottom_n = max(1, int(n_days * CONCENTRATION_BOTTOM_PCT))
    worst_days = eq_daily.dropna(subset=['daily_ret']).nsmallest(bottom_n, 'daily_ret')
    worst_dates = set(worst_days['date'].tolist())
    cell_dates = set(trades.loc[mask, 'entry_date'].tolist())
    overlap = worst_dates & cell_dates
    concentration = len(overlap) / bottom_n if bottom_n > 0 else 0
    return {
        'rule1_pass': bool(concentration <= CONCENTRATION_THRESHOLD),
        'rule1_concentration_pct': round(concentration * 100, 1),
        'rule1_overlap_days': len(overlap),
        'rule1_worst_day_n': bottom_n,
    }


def rule2_year_stability(trades: pd.DataFrame, mask: pd.Series) -> dict:
    cell = trades[mask]
    if len(cell) == 0:
        return {'rule2_pass': False, 'rule2_yrs_positive': 0, 'rule2_yrs_total': 0,
                'rule2_max_year_share_pct': 0.0, 'rule2_yearly_breakdown': {}}
    cell['year'] = cell['entry_time'].dt.year
    yearly = cell.groupby('year')['pnl'].sum()
    yrs_positive = int((yearly > 0).sum())
    yrs_total = int(len(yearly))
    total = yearly.sum()
    if total > 0:
        max_share = yearly.abs().max() / abs(total)
    else:
        max_share = float('inf')
    pass_count = yrs_positive >= YEAR_MIN_POSITIVE
    pass_share = max_share <= YEAR_MAX_SHARE
    return {
        'rule2_pass': bool(pass_count and pass_share),
        'rule2_yrs_positive': yrs_positive,
        'rule2_yrs_total': yrs_total,
        'rule2_max_year_share_pct': round(max_share * 100, 1) if max_share != float('inf') else 999.9,
        'rule2_yearly_breakdown': {int(k): round(v, 0) for k, v in yearly.items()},
    }


def rule3_pareto(trades: pd.DataFrame, mask: pd.Series, multiplier: float) -> dict:
    rets_b = trades['pnl'] / CAPITAL
    sharpe_b = rets_b.mean() / rets_b.std() * np.sqrt(206) if rets_b.std() > 0 else 0
    eq_b = trades.sort_values('exit_time')['pnl'].cumsum()
    dd_b = (eq_b.expanding().max() - eq_b).max()
    pnl_b = trades['pnl'].sum()

    adj = trades.copy()
    adj.loc[mask, 'pnl'] = adj.loc[mask, 'pnl'] * multiplier
    rets_t = adj['pnl'] / CAPITAL
    sharpe_t = rets_t.mean() / rets_t.std() * np.sqrt(206) if rets_t.std() > 0 else 0
    eq_t = adj.sort_values('exit_time')['pnl'].cumsum()
    dd_t = (eq_t.expanding().max() - eq_t).max()
    pnl_t = adj['pnl'].sum()

    sharpe_lift = sharpe_t - sharpe_b
    return_lift_pct = (pnl_t - pnl_b) / pnl_b * 100 if pnl_b != 0 else 0
    dd_lift_pp = (dd_t - dd_b) / CAPITAL * 100

    sharpe_ok = sharpe_t >= sharpe_b
    return_ok = pnl_t >= pnl_b
    dd_ok = (dd_t - dd_b) <= (DD_TOLERANCE_PP / 100 * CAPITAL)

    return {
        'rule3_pass': bool(sharpe_ok and return_ok and dd_ok),
        'rule3_n_scaled_trades': int(mask.sum()),
        'rule3_sharpe_lift': round(sharpe_lift, 4),
        'rule3_return_lift_%': round(return_lift_pct, 3),
        'rule3_dd_lift_pp_of_capital': round(dd_lift_pp, 3),
    }


# ---------------------------------------------------------------------------
# Stacking simulation
# ---------------------------------------------------------------------------
def simulate_stacked(trades: pd.DataFrame, cb64_mask_a, cb64_mask_b) -> pd.DataFrame:
    rets = trades['pnl'] / CAPITAL
    sharpe_b = rets.mean() / rets.std() * np.sqrt(206) if rets.std() > 0 else 0
    eq_b = trades.sort_values('exit_time')['pnl'].cumsum()
    dd_b = (eq_b.expanding().max() - eq_b).max()
    pnl_b = trades['pnl'].sum()

    def m(label, df_adj):
        rets_t = df_adj['pnl'] / CAPITAL
        s_t = rets_t.mean() / rets_t.std() * np.sqrt(206) if rets_t.std() > 0 else 0
        eq_t = df_adj.sort_values('exit_time')['pnl'].cumsum()
        dd_t = (eq_t.expanding().max() - eq_t).max()
        return {
            'scenario': label,
            'total_pnl': round(df_adj['pnl'].sum(), 0),
            'pnl_lift_$': round(df_adj['pnl'].sum() - pnl_b, 0),
            'pnl_lift_%': round((df_adj['pnl'].sum() - pnl_b) / pnl_b * 100, 2),
            'sharpe': round(s_t, 4),
            'sharpe_delta': round(s_t - sharpe_b, 4),
            'approx_dd': round(dd_t, 0),
            'dd_lift_pp_of_capital': round((dd_t - dd_b) / CAPITAL * 100, 3),
        }

    rows = [m('baseline_v12', trades)]

    # CB60 only
    df_cb60 = trades.copy()
    df_cb60['hour'] = df_cb60['entry_time'].dt.hour
    df_cb60['dow_idx'] = df_cb60['entry_time'].dt.dayofweek
    cb60_mask = (df_cb60['dow_idx'] == 3) & (df_cb60['hour'].isin([16, 20]))
    df_cb60.loc[cb60_mask, 'pnl'] = df_cb60.loc[cb60_mask, 'pnl'] * 1.3
    rows.append(m('CB60_only_thu_ny_1.3x', df_cb60))

    # CB64-a only
    df_a = trades.copy()
    df_a.loc[cb64_mask_a, 'pnl'] = df_a.loc[cb64_mask_a, 'pnl'] * 1.2
    rows.append(m('CB64a_only_riskon_1.2x', df_a))

    # CB64-b only
    df_b = trades.copy()
    df_b.loc[cb64_mask_b, 'pnl'] = df_b.loc[cb64_mask_b, 'pnl'] * 0.5
    rows.append(m('CB64b_only_riskoff_0.5x', df_b))

    # STACKED CB60 x CB64-a (multiplicative on overlap)
    df_stk = trades.copy()
    df_stk['hour'] = df_stk['entry_time'].dt.hour
    df_stk['dow_idx'] = df_stk['entry_time'].dt.dayofweek
    df_stk['f_cb60'] = 1.0
    df_stk['f_cb64a'] = 1.0
    df_stk.loc[(df_stk['dow_idx'] == 3) & (df_stk['hour'].isin([16, 20])), 'f_cb60'] = 1.3
    df_stk.loc[cb64_mask_a, 'f_cb64a'] = 1.2
    df_stk['pnl'] = df_stk['pnl'] * df_stk['f_cb60'] * df_stk['f_cb64a']
    rows.append(m('STACKED_CB60_x_CB64a', df_stk))

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("=" * 100)
    print("  CB64 - VIX/SPX Equity-Regime Risk Scaler (Cat I #6)")
    print(f"  Codified rules: Rule 1 concentration<={CONCENTRATION_THRESHOLD*100:.0f}%, "
          f"Rule 2 >={YEAR_MIN_POSITIVE}/6 yrs+ max-yr<{YEAR_MAX_SHARE*100:.0f}%, "
          f"Rule 3 Pareto delta {DD_TOLERANCE_PP}pp DD")
    print("=" * 100)

    print("\n=== Step 1: Load v12 trades + equity curve ===")
    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    eq = pd.read_csv(EQUITY_CSV, parse_dates=['time'])
    eq['date'] = (eq['time'].dt.tz_localize(None).dt.date
                  if eq['time'].dt.tz is not None
                  else eq['time'].dt.date)
    eq_daily = eq.groupby('date')['equity'].last().reset_index()
    eq_daily['daily_ret'] = eq_daily['equity'].pct_change()
    print(f"  {len(trades)} trades, {len(eq_daily)} equity-curve days")

    print("\n=== Step 2: Fetch VIX + SPX ===")
    vix_spx = fetch_vix_spx()

    print("\n=== Step 3: Join trades with PRIOR-DAY VIX/SPX (no look-ahead) ===")
    joined = join_trades_vix_spx(trades, vix_spx)
    n_with_data = joined[['vix_close', 'spx_close', 'spx_50dma']].dropna().shape[0]
    print(f"  Trades with VIX/SPX context: {n_with_data}/{len(joined)}")
    print(f"  VIX range across trades: {joined['vix_close'].min():.1f} - {joined['vix_close'].max():.1f}")
    print(f"  SPX-vs-50DMA: above={((joined['spx_close']>joined['spx_50dma']).sum())}, "
          f"below={((joined['spx_close']<=joined['spx_50dma']).sum())}")
    print(f"  VIX < 20: {(joined['vix_close']<20).sum()} trades")
    joined.to_csv(OUT_DIR / 'CB64_vix_spx_join.csv', index=False)

    print("\n=== Step 4: Build cells ===")
    # Sub-signal (a): SPX > 50DMA AND VIX < 20  --> RISK-ON boost cell
    mask_a = (joined['spx_close'] > joined['spx_50dma']) & (joined['vix_close'] < 20)
    # Sub-signal (b): SPX <= 50DMA OR VIX >= 20 --> RISK-OFF down cell
    mask_b = ~mask_a & joined[['spx_close', 'spx_50dma', 'vix_close']].notna().all(axis=1)

    cell_rows = []
    for label, mask in [('CB64a_riskon (SPX>50DMA & VIX<20)', mask_a),
                         ('CB64b_riskoff (else)', mask_b)]:
        sub = joined[mask]
        cell_rows.append({
            'cell': label,
            'n': len(sub),
            'pct_of_trades': round(len(sub) / len(joined) * 100, 1),
            'total_pnl': round(sub['pnl'].sum(), 0),
            'avg_pnl': round(sub['pnl'].mean(), 0) if len(sub) else 0,
            'wr': round((sub['pnl'] > 0).mean() * 100, 1) if len(sub) else 0,
        })
    cells_df = pd.DataFrame(cell_rows)
    cells_df.to_csv(OUT_DIR / 'CB64_cell_breakdown.csv', index=False)
    print(cells_df.to_string(index=False))

    print("\n=== Step 5: Apply codified gauntlet rules ===")
    results = []
    for sig_label, mask, mult in [('CB64a_riskon_1.2x', mask_a, 1.2),
                                   ('CB64b_riskoff_0.5x', mask_b, 0.5)]:
        joined_for_r1 = joined.copy()
        joined_for_r1['entry_date'] = (joined_for_r1['entry_time'].dt.tz_localize(None).dt.date
                                        if joined_for_r1['entry_time'].dt.tz is not None
                                        else joined_for_r1['entry_time'].dt.date)
        r1 = rule1_concentration(joined_for_r1, eq_daily, mask)
        r2 = rule2_year_stability(joined, mask)
        r3 = rule3_pareto(joined, mask, mult)
        all_pass = bool(r1['rule1_pass'] and r2['rule2_pass'] and r3['rule3_pass'])
        results.append({
            'sub_signal': sig_label,
            'multiplier': mult,
            'n_in_cell': int(mask.sum()),
            **r1, **{k: v for k, v in r2.items() if k != 'rule2_yearly_breakdown'},
            **r3,
            'ALL_3_RULES_PASS': all_pass,
        })

    results_df = pd.DataFrame(results)
    results_df.to_csv(OUT_DIR / 'CB64_gauntlet_results.csv', index=False)
    print("\nVerdict per sub-signal:")
    cols = ['sub_signal', 'n_in_cell', 'rule1_pass', 'rule1_concentration_pct',
            'rule2_pass', 'rule2_yrs_positive', 'rule2_max_year_share_pct',
            'rule3_pass', 'rule3_sharpe_lift', 'rule3_return_lift_%',
            'rule3_dd_lift_pp_of_capital', 'ALL_3_RULES_PASS']
    print(results_df[cols].to_string(index=False))

    # Year breakdowns for context
    for sig_label, mask in [('CB64a_riskon', mask_a), ('CB64b_riskoff', mask_b)]:
        r2 = rule2_year_stability(joined, mask)
        if r2.get('rule2_yearly_breakdown'):
            yb = r2['rule2_yearly_breakdown']
            yb_str = ", ".join([f"{y}:${v:,.0f}" for y, v in sorted(yb.items())])
            print(f"\n{sig_label} year breakdown: {yb_str}")

    print("\n=== Step 6: Stacking simulation (CB60 + CB64) ===")
    stacked = simulate_stacked(joined, mask_a, mask_b)
    stacked.to_csv(OUT_DIR / 'CB64_stacked_simulation.csv', index=False)
    print(stacked.to_string(index=False))

    print(f"\n" + "=" * 100)
    print("  CB64 VERDICT")
    print("=" * 100)
    a_pass = bool(results_df[results_df['sub_signal'] == 'CB64a_riskon_1.2x'].iloc[0]['ALL_3_RULES_PASS'])
    b_pass = bool(results_df[results_df['sub_signal'] == 'CB64b_riskoff_0.5x'].iloc[0]['ALL_3_RULES_PASS'])
    if a_pass and not b_pass:
        cb60_only = stacked[stacked['scenario'] == 'CB60_only_thu_ny_1.3x'].iloc[0]
        st = stacked[stacked['scenario'] == 'STACKED_CB60_x_CB64a'].iloc[0]
        incremental = st['pnl_lift_%'] - cb60_only['pnl_lift_%']
        print(f"  CB64a (risk-on 1.2x): PASS all 3 rules.")
        print(f"  CB64b (risk-off 0.5x): {'PASS' if b_pass else 'FAIL'}")
        print(f"  Stacked CB60 + CB64a incremental over CB60-only: +{incremental:.2f}pp")
        print(f"  Bar-level estimate (~3x compounding): +{incremental*3:.2f}pp return")
        if incremental >= 2.0:
            print("  -> STACK with CB60 in Phase 2 (post-funded). Bar-level confirmation required.")
        elif incremental >= 0.5:
            print("  -> MARGINAL. Phase 2 stacking only if bar-level holds.")
        else:
            print("  -> NOISE-LEVEL incremental. SHELF.")
    elif a_pass and b_pass:
        print("  Both sub-signals pass. Combined deployment candidate.")
    elif b_pass and not a_pass:
        print("  CB64b passes but CB64a fails. Asymmetric pattern -- investigate.")
    else:
        print("  Neither sub-signal passes. SHELF.")

    print("\nFiles:")
    for f in ['CB64_vix_spx_join.csv', 'CB64_cell_breakdown.csv',
              'CB64_gauntlet_results.csv', 'CB64_stacked_simulation.csv']:
        print(f"  {OUT_DIR / f}")
