"""
CB79 - Full-Stack Backtest: v12 + CB57 + CB69

Trade-level approximation (NOT bar-level — see caveats at bottom).
Uses CB60's baseline trade log (1030 trades, 5yr 4h v12 production)
and CB69's simulate_with_scaler engine. Adds CB57's Thu-NY 1.3× hook.

Treatments:
  T0  no_dd_mod          — raw baseline, no DD-Mod, no CB57
  T0_orig original_DDmod — current production state (DD-Mod active)
  T1  CB57_only          — original DD-Mod + 1.3× Thu-NY entries
  T2  CB69_only          — vol-weighted DD-Mod (strength=1.0), no CB57
  T3  CB57+CB69 stacked  — vol-weighted DD-Mod + 1.3× Thu-NY  ← headline

Headline question: empirical retention ratio when stacking CB57 + CB69.
If retention ≥75%, stacking is clean. If <60%, components fight each other.
"""
from __future__ import annotations
import os, sys
from pathlib import Path
import pandas as pd
import numpy as np

DEVANTSA_ROOT = r'C:\Users\user\MoneyGlich\DevAntsa-Lab'
sys.path.insert(0, DEVANTSA_ROOT)

# Reuse CB69's simulator
from DevAntsa_Lab.RBI_Agents.RBI_Regular.Claude_RBI_results.strategies.CB69_VolumeWeightedDDMod import (
    simulate_with_scaler,
    metrics_from_pnls,
    dd_mod_scaler,
    original_dd_mod_scaler,
    no_dd_mod_scaler,
    make_volume_weighted_scaler,
    VOL_WINDOW_DAYS,
    DD_MAX, DD_POWER, DD_FLOOR,
    CAPITAL,
    TRADES_CSV,
)

# ---------------------------------------------------------------------------
# CB57 hook — 1.3× boost for Thu-NY entries
# ---------------------------------------------------------------------------
THU_NY_HOURS = (16, 20)
CB57_SCALER = 1.3


def thu_ny_boost(trade_row) -> float:
    """Returns CB57's entry-time multiplier (1.3 if Thu 16:00 or 20:00 UTC, else 1.0)."""
    entry = pd.to_datetime(trade_row['entry_time'])
    if entry.weekday() == 3 and entry.hour in THU_NY_HOURS:
        return CB57_SCALER
    return 1.0


# ---------------------------------------------------------------------------
# Stacked simulator — combines CB57 (entry-time scalar on raw pnl)
# with CB69-class DD-Mod scalers (per-trade equity-walk scaler)
# ---------------------------------------------------------------------------
def simulate_stacked(trades: pd.DataFrame, ddmod_scaler_func, apply_cb57: bool):
    """Walk through trades, applying CB57 boost AND DD-Mod scaler per trade."""
    # First apply CB57 boost to raw pnls (if enabled)
    work_trades = trades.copy().sort_values('exit_time').reset_index(drop=True)
    if apply_cb57:
        work_trades['pnl'] = work_trades.apply(
            lambda row: row['pnl'] * thu_ny_boost(row), axis=1
        )

    # Then run through CB69's DD-Mod walk
    return simulate_with_scaler(work_trades, ddmod_scaler_func)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    out_dir = Path(__file__).resolve().parents[1]  # Claude_RBI_results/

    print("=" * 100)
    print("  CB79 — Full-Stack v12 + CB57 + CB69 (trade-level approximation)")
    print("=" * 100)

    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    print(f"\n  Loaded {len(trades)} trades from {TRADES_CSV}")
    print(f"  Date range: {trades['entry_time'].min().date()} → {trades['entry_time'].max().date()}")
    n_thu_ny = sum(1 for _, r in trades.iterrows() if thu_ny_boost(r) > 1.0)
    print(f"  Thu-NY entries (will be 1.3×): {n_thu_ny} ({n_thu_ny/len(trades)*100:.1f}% of total)")

    print(f"\n  Running 5 treatments:\n")

    treatments = []

    # T0 — raw baseline, no DD-Mod, no CB57
    print(f"  T0  no_dd_mod        ...", end="", flush=True)
    res = simulate_stacked(trades, no_dd_mod_scaler, apply_cb57=False)
    m = metrics_from_pnls(res['scaled_pnls'], res['eq_history'])
    treatments.append(('T0_no_ddmod', m, res))
    print(f"  Sharpe={m['sharpe']:.3f}  Return={m['return_pct']:+.1f}%  DD={m['max_dd_pct']:.2f}%")

    # T0_orig — current production (DD-Mod active, no CB57)
    print(f"  T0  original_DDmod   ...", end="", flush=True)
    res = simulate_stacked(trades, original_dd_mod_scaler, apply_cb57=False)
    m = metrics_from_pnls(res['scaled_pnls'], res['eq_history'])
    treatments.append(('T0_original_ddmod', m, res))
    print(f"  Sharpe={m['sharpe']:.3f}  Return={m['return_pct']:+.1f}%  DD={m['max_dd_pct']:.2f}%")

    # T1 — CB57 only (original DD-Mod + 1.3× Thu-NY)
    print(f"  T1  CB57_only        ...", end="", flush=True)
    res = simulate_stacked(trades, original_dd_mod_scaler, apply_cb57=True)
    m = metrics_from_pnls(res['scaled_pnls'], res['eq_history'])
    treatments.append(('T1_cb57_only', m, res))
    print(f"  Sharpe={m['sharpe']:.3f}  Return={m['return_pct']:+.1f}%  DD={m['max_dd_pct']:.2f}%")

    # T2 — CB69 only (vol-weighted DD-Mod, no CB57)
    print(f"  T2  CB69_only        ...", end="", flush=True)
    volwt = make_volume_weighted_scaler(strength=1.0)
    res = simulate_stacked(trades, volwt, apply_cb57=False)
    m = metrics_from_pnls(res['scaled_pnls'], res['eq_history'])
    treatments.append(('T2_cb69_only', m, res))
    print(f"  Sharpe={m['sharpe']:.3f}  Return={m['return_pct']:+.1f}%  DD={m['max_dd_pct']:.2f}%")

    # T3 — STACKED (vol-weighted DD-Mod + 1.3× Thu-NY)
    print(f"  T3  CB57+CB69 STACK  ...", end="", flush=True)
    volwt = make_volume_weighted_scaler(strength=1.0)
    res = simulate_stacked(trades, volwt, apply_cb57=True)
    m = metrics_from_pnls(res['scaled_pnls'], res['eq_history'])
    treatments.append(('T3_cb57_cb69_stacked', m, res))
    t3_eq_history = res['eq_history']  # save for equity-curve export
    print(f"  Sharpe={m['sharpe']:.3f}  Return={m['return_pct']:+.1f}%  DD={m['max_dd_pct']:.2f}%")

    # ---------------------------------------------------------------------
    # Build summary table
    # ---------------------------------------------------------------------
    print(f"\n=== Headline gauntlet table ===\n")
    rows = []
    baseline = treatments[1][1]  # use T0_original_ddmod as production baseline
    for label, m, _ in treatments:
        sharpe_d = m['sharpe'] - baseline['sharpe']
        ret_d = m['return_pct'] - baseline['return_pct']
        dd_d = m['max_dd_pct'] - baseline['max_dd_pct']
        rows.append({
            'treatment': label,
            'sharpe': round(m['sharpe'], 4),
            'return_pct': round(m['return_pct'], 2),
            'max_dd_pct': round(m['max_dd_pct'], 3),
            'win_rate': round(m['win_rate'], 1),
            'final_equity': round(CAPITAL + m['total_pnl'], 0),
            'sharpe_delta': round(sharpe_d, 4),
            'return_delta': round(ret_d, 2),
            'dd_delta': round(dd_d, 3),
        })

    summary = pd.DataFrame(rows)
    print(summary.to_string(index=False))
    summary.to_csv(out_dir / "CB79_gauntlet_table.csv", index=False)

    # ---------------------------------------------------------------------
    # Interaction retention analysis
    # ---------------------------------------------------------------------
    print(f"\n=== Interaction retention analysis (the headline question) ===\n")
    t0 = treatments[1][1]   # T0_original_ddmod (production baseline)
    t1 = treatments[2][1]   # CB57 only
    t2 = treatments[3][1]   # CB69 only
    t3 = treatments[4][1]   # CB57+CB69 stacked

    sharpe_predicted = (t1['sharpe'] - t0['sharpe']) + (t2['sharpe'] - t0['sharpe'])
    sharpe_actual = t3['sharpe'] - t0['sharpe']
    ret_predicted = (t1['return_pct'] - t0['return_pct']) + (t2['return_pct'] - t0['return_pct'])
    ret_actual = t3['return_pct'] - t0['return_pct']
    dd_predicted = (t1['max_dd_pct'] - t0['max_dd_pct']) + (t2['max_dd_pct'] - t0['max_dd_pct'])
    dd_actual = t3['max_dd_pct'] - t0['max_dd_pct']

    def safe_div(a, b):
        return a / b if b != 0 else float('nan')

    interaction = pd.DataFrame([
        {
            'metric': 'sharpe',
            'cb57_delta': round(t1['sharpe'] - t0['sharpe'], 4),
            'cb69_delta': round(t2['sharpe'] - t0['sharpe'], 4),
            'predicted_additive': round(sharpe_predicted, 4),
            'actual_stacked': round(sharpe_actual, 4),
            'retention_pct': round(safe_div(sharpe_actual, sharpe_predicted) * 100, 1),
        },
        {
            'metric': 'return_pct',
            'cb57_delta': round(t1['return_pct'] - t0['return_pct'], 2),
            'cb69_delta': round(t2['return_pct'] - t0['return_pct'], 2),
            'predicted_additive': round(ret_predicted, 2),
            'actual_stacked': round(ret_actual, 2),
            'retention_pct': round(safe_div(ret_actual, ret_predicted) * 100, 1),
        },
        {
            'metric': 'max_dd_pct',
            'cb57_delta': round(t1['max_dd_pct'] - t0['max_dd_pct'], 3),
            'cb69_delta': round(t2['max_dd_pct'] - t0['max_dd_pct'], 3),
            'predicted_additive': round(dd_predicted, 3),
            'actual_stacked': round(dd_actual, 3),
            'retention_pct': round(safe_div(dd_actual, dd_predicted) * 100, 1),
        },
    ])
    print(interaction.to_string(index=False))
    interaction.to_csv(out_dir / "CB79_interaction_analysis.csv", index=False)

    # ---------------------------------------------------------------------
    # Yearly P&L breakdown for T3
    # ---------------------------------------------------------------------
    eq_df = pd.DataFrame(t3_eq_history, columns=['exit_time', 'equity', 'peak', 'dd_pct', 'scale'])
    eq_df['year'] = pd.to_datetime(eq_df['exit_time']).dt.year
    yearly_t3 = eq_df.groupby('year')['equity'].agg(['first', 'last']).reset_index()
    yearly_t3['return_pct'] = (yearly_t3['last'] / yearly_t3['first'] - 1) * 100
    print(f"\n=== T3 stacked — yearly returns ===\n")
    print(yearly_t3[['year', 'return_pct']].to_string(index=False))
    yearly_t3.to_csv(out_dir / "CB79_yearly_breakdown.csv", index=False)

    # T3 equity curve
    eq_df.to_csv(out_dir / "CB79_equity_curve_t3.csv", index=False)

    # ---------------------------------------------------------------------
    # Verdict
    # ---------------------------------------------------------------------
    print(f"\n=== Verdict ===\n")
    base_sharpe = t0['sharpe']
    base_ret = t0['return_pct']
    base_dd = t0['max_dd_pct']

    def gauntlet(name, m):
        rule3_pass = (
            m['sharpe'] >= base_sharpe
            and m['return_pct'] >= base_ret
            and (m['max_dd_pct'] - base_dd) <= 1.0  # within 1pp tolerance
        )
        return "PASS" if rule3_pass else "FAIL"

    print(f"  vs T0_original_ddmod baseline (Sharpe {base_sharpe:.3f}, Ret {base_ret:.1f}%, DD {base_dd:.2f}%):\n")
    for label, m, _ in treatments[2:]:
        verdict = gauntlet(label, m)
        emoji = "✅" if verdict == "PASS" else "❌"
        print(f"  {emoji}  {label:<28}  Rule 3: {verdict}  (S {m['sharpe']:.3f}, "
              f"R {m['return_pct']:+.1f}%, DD {m['max_dd_pct']:.2f}%)")

    print(f"\n=== Headline ===")
    final_t3_eq = CAPITAL + treatments[4][1]['total_pnl']
    print(f"  Production baseline (T0):  Sharpe {t0['sharpe']:.3f}  Return {t0['return_pct']:+.1f}%  "
          f"DD {t0['max_dd_pct']:.2f}%  Final ${CAPITAL + t0['total_pnl']:,.0f}")
    print(f"  Full stack (T3):           Sharpe {t3['sharpe']:.3f}  Return {t3['return_pct']:+.1f}%  "
          f"DD {t3['max_dd_pct']:.2f}%  Final ${final_t3_eq:,.0f}")
    print(f"  Δ Sharpe:                  {t3['sharpe'] - t0['sharpe']:+.3f}")
    print(f"  Δ Return:                  {t3['return_pct'] - t0['return_pct']:+.1f}pp")
    print(f"  Δ DD:                      {t3['max_dd_pct'] - t0['max_dd_pct']:+.2f}pp")
    print(f"  Δ Final equity:            ${final_t3_eq - (CAPITAL + t0['total_pnl']):+,.0f}")
    print(f"  Stacked retention vs predicted (Sharpe / Return / DD):")
    print(f"    {round(safe_div(sharpe_actual, sharpe_predicted) * 100, 1):.1f}% / "
          f"{round(safe_div(ret_actual, ret_predicted) * 100, 1):.1f}% / "
          f"{round(safe_div(dd_actual, dd_predicted) * 100, 1):.1f}%")

    print(f"\n=== Caveats ===")
    print(f"  - Trade-level approximation. Bar-level (compounding into intra-trade equity)")
    print(f"    typically lifts UP-scaler returns ~3× per CB60 evidence; CB69's effect is")
    print(f"    largely captured here since it operates per-trade. CB57's effect is likely")
    print(f"    UNDER-estimated by 2-3× compared to a true bar-level run.")
    print(f"  - This baseline includes original DD-Mod (production state). Headline equity")
    print(f"    will look smaller than the no-DD-Mod simulator output that earlier batches")
    print(f"    used as their reference baseline.")
    print(f"  - Files written: CB79_gauntlet_table.csv, CB79_interaction_analysis.csv,")
    print(f"    CB79_yearly_breakdown.csv, CB79_equity_curve_t3.csv")


if __name__ == "__main__":
    main()
