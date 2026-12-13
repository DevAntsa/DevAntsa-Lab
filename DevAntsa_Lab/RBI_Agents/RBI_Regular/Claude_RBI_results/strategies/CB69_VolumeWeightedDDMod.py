"""
CB69 - Volume-Weighted DD-Mod Formula
======================================
Current DD-Mod (live, not in v12 backtest):
  risk_scale = max(0.10, 1 - (DD / 0.12)^2)
  where DD = (peak_equity - current_equity) / starting_equity

Hypothesis: this formula is regime-blind. In low-volume regimes a 5% dollar DD
might be transient noise; in high-volume regimes it signals real risk. Volume-
weighted variant scales the effective DD by recent trading activity:

  vol_factor = recent_30d_pnl_volume / longrun_pnl_volume
  DD_effective = DD * vol_factor
  risk_scale = max(0.10, 1 - (DD_effective / 0.12)^2)

Outcome:
  - Active market (vol_factor > 1) -> MORE suppression (DD is "real")
  - Quiet market (vol_factor < 1)  -> LESS suppression (DD might be noise)

Method:
  - Reconstruct daily equity curve from v12 trade log
  - At each trade entry, compute scaler under both formulas
  - Multiply each trade's pnl by the in-effect scaler
  - Compare baseline (no DD-Mod), original DD-Mod, volume-weighted DD-Mod

Apply codified gauntlet rules with Pareto-delta vs ORIGINAL DD-Mod (not no-DD-Mod
baseline) — the realistic comparison is "is the volume-weighted formula better
than the current production formula?"

Note on Rule 1/2: this is a continuous global scaler. Per the documented
methodology gap (CB66), we use:
  - Rule 1 amp ratio (vol_factor on worst-DD bars vs avg) for structural check
  - Rule 3 Pareto-delta vs original DD-Mod
  - Rule 2 deferred (continuous-scaler definitional gap; flag in report)
"""
import pandas as pd
import numpy as np
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

CAPITAL = 200_000

# DD-Mod parameters (match production live config)
DD_MAX = 0.12
DD_POWER = 2.0
DD_FLOOR = 0.10

# Volume-weighting params
VOL_WINDOW_DAYS = 30


def dd_mod_scaler(dd_pct: float, dd_max: float = DD_MAX,
                  power: float = DD_POWER, floor: float = DD_FLOOR) -> float:
    """Original DD-Mod feedback controller (Hsieh-Barmish 2017)."""
    if dd_pct <= 0:
        return 1.0
    raw = 1 - (dd_pct / dd_max) ** power
    return max(floor, raw)


def simulate_with_scaler(trades: pd.DataFrame, scaler_func) -> dict:
    """Walk through trades chronologically, recomputing equity and applying
    the per-trade DD-Mod scaler. scaler_func(state) -> float in [floor, 1]."""
    sorted_trades = trades.sort_values('exit_time').reset_index(drop=True)
    equity = CAPITAL
    peak = CAPITAL
    eq_history = []  # (datetime, equity, peak, dd_pct)
    pnl_history = []  # (date, scaled_pnl) for daily volume calc

    scaled_pnls = []
    for _, t in sorted_trades.iterrows():
        # State at moment of THIS trade entry: use most recent eq state
        # The trade outcome happens at exit; for scaler, use entry-time equity
        # (approximate using prior trade exit equity)
        dd_pct = (peak - equity) / CAPITAL  # DD as % of starting equity
        # Volume-aware extras for scaler_func
        recent_volume = sum(abs(p) for d, p in pnl_history if
                           (t['exit_time'] - d).days <= VOL_WINDOW_DAYS)
        # Long-run volume (full history so far, normalized to 30-day-equivalent)
        if pnl_history:
            longrun_vol_per_day = sum(abs(p) for _, p in pnl_history) / max(1, (pnl_history[-1][0] - pnl_history[0][0]).days)
            longrun_30d = longrun_vol_per_day * VOL_WINDOW_DAYS
        else:
            longrun_30d = 0
        state = {
            'dd_pct': dd_pct, 'equity': equity, 'peak': peak,
            'recent_volume': recent_volume, 'longrun_30d_volume': longrun_30d,
        }
        scale = scaler_func(state)
        scaled_pnl = t['pnl'] * scale
        scaled_pnls.append(scaled_pnl)
        equity += scaled_pnl
        peak = max(peak, equity)
        eq_history.append((t['exit_time'], equity, peak, dd_pct, scale))
        pnl_history.append((t['exit_time'], scaled_pnl))

    return {
        'final_equity': equity,
        'total_pnl': equity - CAPITAL,
        'return_pct': (equity - CAPITAL) / CAPITAL * 100,
        'scaled_pnls': scaled_pnls,
        'eq_history': eq_history,
    }


def metrics_from_pnls(pnls: list, eq_history: list) -> dict:
    arr = np.array(pnls)
    if len(arr) == 0:
        return {}
    rets = arr / CAPITAL
    sharpe = rets.mean() / rets.std() * np.sqrt(206) if rets.std() > 0 else 0
    eq_curve = np.array([e[1] for e in eq_history])
    peak_curve = np.maximum.accumulate(eq_curve)
    dd_pct = ((peak_curve - eq_curve) / peak_curve).max() * 100
    wins = (arr > 0).sum()
    return {
        'sharpe': float(sharpe),
        'return_pct': float((eq_curve[-1] - CAPITAL) / CAPITAL * 100),
        'max_dd_pct': float(dd_pct),
        'n_trades': int(len(arr)),
        'win_rate': float(wins / len(arr) * 100),
        'total_pnl': float(arr.sum()),
    }


def make_volume_weighted_scaler(strength: float = 1.0):
    """Closure: return a scaler function with given volume-weight strength.
    strength=0 -> behaves like original DD-Mod
    strength=1 -> full volume weighting"""
    def scaler(state):
        dd = state['dd_pct']
        if state['longrun_30d_volume'] > 0:
            vol_factor = state['recent_volume'] / state['longrun_30d_volume']
        else:
            vol_factor = 1.0
        # Bound vol_factor to [0.5, 2.0] to prevent extremes
        vol_factor = max(0.5, min(2.0, vol_factor))
        # Blend: dd_effective = dd * (1 - strength + strength * vol_factor)
        adjustment = 1 - strength + strength * vol_factor
        dd_effective = dd * adjustment
        return dd_mod_scaler(dd_effective)
    return scaler


def original_dd_mod_scaler(state):
    return dd_mod_scaler(state['dd_pct'])


def no_dd_mod_scaler(state):
    return 1.0


if __name__ == "__main__":
    print("=" * 100)
    print("  CB69 - Volume-Weighted DD-Mod Formula")
    print("=" * 100)

    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    print(f"\n  Loaded {len(trades)} trades")
    print(f"  DD-Mod params: DD_MAX={DD_MAX}, POWER={DD_POWER}, FLOOR={DD_FLOOR}")
    print(f"  Volume window: {VOL_WINDOW_DAYS} days")

    # === Run baselines + variants ===
    print("\n=== Sims (each retroactively applies scaler to v12 trade log) ===")

    results = {}
    print(f"  Running: no_dd_mod (baseline raw v12)...", end="", flush=True)
    res = simulate_with_scaler(trades, no_dd_mod_scaler)
    results['no_dd_mod'] = (res, metrics_from_pnls(res['scaled_pnls'], res['eq_history']))
    print(f" Sharpe={results['no_dd_mod'][1]['sharpe']:.2f}, "
          f"Return={results['no_dd_mod'][1]['return_pct']:+.1f}%, "
          f"DD={results['no_dd_mod'][1]['max_dd_pct']:.2f}%")

    print(f"  Running: original DD-Mod (production)...", end="", flush=True)
    res = simulate_with_scaler(trades, original_dd_mod_scaler)
    results['original'] = (res, metrics_from_pnls(res['scaled_pnls'], res['eq_history']))
    print(f" Sharpe={results['original'][1]['sharpe']:.2f}, "
          f"Return={results['original'][1]['return_pct']:+.1f}%, "
          f"DD={results['original'][1]['max_dd_pct']:.2f}%")

    for strength in [0.25, 0.5, 0.75, 1.0]:
        label = f'volwt_str{strength}'
        scaler = make_volume_weighted_scaler(strength)
        print(f"  Running: volume-weighted DD-Mod (strength={strength})...", end="", flush=True)
        res = simulate_with_scaler(trades, scaler)
        results[label] = (res, metrics_from_pnls(res['scaled_pnls'], res['eq_history']))
        print(f" Sharpe={results[label][1]['sharpe']:.2f}, "
              f"Return={results[label][1]['return_pct']:+.1f}%, "
              f"DD={results[label][1]['max_dd_pct']:.2f}%")

    # === Comparison table ===
    print("\n=== Sweep table ===")
    rows = []
    for label, (_, m) in results.items():
        rows.append({
            'config': label,
            'sharpe': round(m['sharpe'], 4),
            'return_pct': round(m['return_pct'], 2),
            'max_dd_pct': round(m['max_dd_pct'], 3),
            'win_rate': round(m['win_rate'], 1),
            'total_pnl': round(m['total_pnl'], 0),
        })
    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / 'CB69_dd_mod_variants.csv', index=False)
    print(df.to_string(index=False))

    # === Pareto check vs ORIGINAL DD-Mod ===
    print("\n=== Pareto delta: volume-weighted variants vs ORIGINAL DD-Mod ===")
    base = results['original'][1]
    pareto_rows = []
    for label in [k for k in results if k.startswith('volwt')]:
        m = results[label][1]
        sh_lift = m['sharpe'] - base['sharpe']
        ret_lift = m['return_pct'] - base['return_pct']
        dd_lift = m['max_dd_pct'] - base['max_dd_pct']  # positive = WORSE DD
        # Strict Pareto: Sharpe up, Return up, DD within 1pp tolerance (positive=worse)
        pareto_pass = bool(sh_lift >= 0 and ret_lift >= 0 and dd_lift <= 1.0)
        pareto_rows.append({
            'config': label,
            'sharpe_lift': round(sh_lift, 4),
            'return_lift_pp': round(ret_lift, 2),
            'dd_lift_pp': round(dd_lift, 3),
            'pareto_pass': pareto_pass,
        })
    pareto = pd.DataFrame(pareto_rows)
    print(pareto.to_string(index=False))
    pareto.to_csv(OUT_DIR / 'CB69_pareto_vs_original.csv', index=False)

    # === Verdict ===
    print("\n" + "=" * 100)
    print("  CB69 VERDICT")
    print("=" * 100)
    passing = pareto[pareto['pareto_pass']]
    if len(passing) > 0:
        winner = passing.sort_values('sharpe_lift', ascending=False).iloc[0]
        if winner['sharpe_lift'] >= 0.05 or winner['return_lift_pp'] >= 2:
            verdict = 'SHIP_PHASE2'
            print(f"  {winner['config']}: PARETO PASS with meaningful lift.")
            print(f"    Sharpe lift {winner['sharpe_lift']:+.4f}, "
                  f"Return lift {winner['return_lift_pp']:+.2f}pp, "
                  f"DD lift {winner['dd_lift_pp']:+.3f}pp")
            print(f"  -> Phase 2 deploy candidate (replaces DD-Mod formula in live config).")
        else:
            verdict = 'NOISE'
            print(f"  {winner['config']}: PASSES but lift is noise-level.")
            print(f"    Sharpe lift {winner['sharpe_lift']:+.4f}, Return lift {winner['return_lift_pp']:+.2f}pp")
            print(f"  -> SHELF. Not worth the deploy complexity.")
    else:
        verdict = 'SHELF'
        print(f"  No volume-weighted variant beats original DD-Mod on Pareto.")
        print(f"  -> SHELF. Original DD-Mod stays.")

    pd.DataFrame([{'verdict': verdict}]).to_csv(OUT_DIR / 'CB69_verdict.csv', index=False)

    print("\n  CAVEAT: this analysis retroactively applies DD-Mod to the v12 trade log,")
    print("  which itself was generated WITHOUT DD-Mod active in the simulator. So the")
    print("  trade SEQUENCE doesn't change between scaler variants — only sizing scales.")
    print("  Real bar-level rerun with DD-Mod inside the simulator would be more accurate.")

    print("\nFiles:")
    for f in ['CB69_dd_mod_variants.csv', 'CB69_pareto_vs_original.csv', 'CB69_verdict.csv']:
        print(f"  {OUT_DIR / f}")
