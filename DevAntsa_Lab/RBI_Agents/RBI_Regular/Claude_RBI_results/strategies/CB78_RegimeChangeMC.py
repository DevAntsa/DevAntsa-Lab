"""
CB78 - Regime-Change Monte Carlo for CFT Phase 1
==================================================
Generate synthetic FNG paths and estimate CFT Phase 1 passing probability
conditional on entry FNG state.

Method:
  - Per-FNG-bucket trade rate (trades/day) and P&L distribution from v12 history
  - Synthetic FNG path: AR(1) process mean-reverting to long-run avg (50)
    Calibrated to historical FNG vol (~3 pts/day) and mean-reversion speed
  - Each simulated day:
    * Sample FNG state from AR(1)
    * Sample trade count from Poisson(daily_rate_in_bucket)
    * Sample each trade P&L from bucket's P&L distribution
    * Apply DD-Mod scaler (production formula)
    * Update equity
    * Check pass (>= 1.08 * cap) / kill (<= 0.90 * cap) / day-limit
  - 5,000 simulations per entry-FNG scenario
  - Scenarios: entry FNG = 47 (current), 27 (worst case), 60 (sweet spot), 75 (greed)

Output: pass-rate table for 60/120/180 day windows.
"""
import pandas as pd
import numpy as np
from pathlib import Path

TRADES_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\data\portfolio_trades_v12.csv'
FNG_CSV = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\fng_history.csv'
OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

CAPITAL = 200_000
TARGET = 1.08 * CAPITAL    # +8% Phase 1 target
KILL = 0.90 * CAPITAL       # -10% CFT kill (more conservative than 12% buffer)
ENTRY_FNG_SCENARIOS = [27, 47, 60, 75]   # worst, current, sweet, greed
DAY_HORIZONS = [60, 120, 180]
N_SIMS = 5000

# AR(1) FNG params (calibrated on historical)
FNG_LONG_RUN_MEAN = 50
FNG_DAILY_VOL = 3.0
FNG_MEAN_REVERSION = 0.05  # tendency to revert per day (low = persistent)

# DD-Mod params (production)
DD_MAX = 0.12
DD_POWER = 2.0
DD_FLOOR = 0.10


def fng_bucket(v):
    if v < 25: return 'ExtremeFear'
    if v < 45: return 'Fear'
    if v < 55: return 'Neutral'
    if v < 75: return 'Greed'
    return 'ExtremeGreed'


def build_bucket_distributions(trades: pd.DataFrame, fng_history: pd.DataFrame) -> dict:
    trades['entry_date'] = (trades['entry_time'].dt.tz_localize(None).dt.date
                            if trades['entry_time'].dt.tz is not None
                            else trades['entry_time'].dt.date)
    fng_history['entry_date'] = fng_history['date'].dt.date
    trades = trades.merge(fng_history[['entry_date', 'fng']], on='entry_date', how='left')
    trades = trades.dropna(subset=['fng']).copy()
    trades['bucket'] = trades['fng'].apply(fng_bucket)

    n_unique_days_total = trades['entry_date'].nunique()
    bucket_data = {}
    for b in ['ExtremeFear', 'Fear', 'Neutral', 'Greed', 'ExtremeGreed']:
        sub = trades[trades['bucket'] == b]
        # Daily rate: trades / unique_days_in_bucket
        days_in_bucket = sub['entry_date'].nunique() if len(sub) > 0 else 1
        daily_rate = len(sub) / max(1, days_in_bucket)
        # Pnl distribution (raw, in $)
        pnl_dist = sub['pnl'].values
        bucket_data[b] = {
            'daily_rate': daily_rate,
            'pnl_dist': pnl_dist,
            'n_trades': len(sub),
            'days': days_in_bucket,
        }
    return bucket_data


def dd_mod_scaler(dd_pct: float) -> float:
    if dd_pct <= 0:
        return 1.0
    raw = 1 - (dd_pct / DD_MAX) ** DD_POWER
    return max(DD_FLOOR, raw)


def simulate_path(entry_fng: float, n_days: int, bucket_data: dict, rng: np.random.Generator) -> dict:
    """One path. Returns final state + day-by-day pass/kill timestamps."""
    fng = entry_fng
    equity = CAPITAL
    peak = CAPITAL
    days_to_pass = None
    days_to_kill = None

    for day in range(1, n_days + 1):
        # AR(1) FNG step
        fng = fng + FNG_MEAN_REVERSION * (FNG_LONG_RUN_MEAN - fng) + rng.normal(0, FNG_DAILY_VOL)
        fng = max(0, min(100, fng))
        b = fng_bucket(fng)

        # Sample number of trades today (Poisson)
        rate = bucket_data[b]['daily_rate']
        n_trades_today = rng.poisson(rate)
        if n_trades_today > 0 and len(bucket_data[b]['pnl_dist']) > 0:
            sampled_pnls = rng.choice(bucket_data[b]['pnl_dist'], size=n_trades_today, replace=True)
            for pnl in sampled_pnls:
                # Apply DD-Mod scaler
                dd_pct = max(0, (peak - equity) / CAPITAL)
                scale = dd_mod_scaler(dd_pct)
                scaled_pnl = pnl * scale
                equity += scaled_pnl
                peak = max(peak, equity)

                if equity <= KILL and days_to_kill is None:
                    days_to_kill = day
                    break
                if equity >= TARGET and days_to_pass is None:
                    days_to_pass = day
        if days_to_kill is not None:
            break
        if days_to_pass is not None and equity < TARGET:
            # Above target then dipped below — only count first pass; don't reset
            pass
    return {
        'final_equity': equity,
        'days_to_pass': days_to_pass,
        'days_to_kill': days_to_kill,
    }


if __name__ == "__main__":
    print("=" * 100)
    print("  CB78 - Regime-Change Monte Carlo for CFT Phase 1")
    print(f"  Target: +8% (${TARGET:,.0f}), Kill: -10% (${KILL:,.0f})")
    print(f"  AR(1) FNG: long-run mean {FNG_LONG_RUN_MEAN}, daily vol {FNG_DAILY_VOL}, "
          f"mean-reversion {FNG_MEAN_REVERSION}/day")
    print(f"  N sims per scenario: {N_SIMS}, Horizons: {DAY_HORIZONS} days")
    print("=" * 100)

    print("\n=== Step 1: Build bucket distributions from v12 history ===")
    trades = pd.read_csv(TRADES_CSV, parse_dates=['entry_time', 'exit_time'])
    fng = pd.read_csv(FNG_CSV, parse_dates=['date'])
    bucket_data = build_bucket_distributions(trades, fng)
    for b, d in bucket_data.items():
        avg_pnl = d['pnl_dist'].mean() if len(d['pnl_dist']) > 0 else 0
        print(f"  {b:<14}: rate {d['daily_rate']:.3f} trades/day, n={d['n_trades']:>4d}, "
              f"avg pnl ${avg_pnl:>8,.0f}, days {d['days']:>4d}")

    rng = np.random.default_rng(42)

    print(f"\n=== Step 2: Run {N_SIMS} sims for each entry-FNG x horizon ===")
    all_results = {}
    for entry_fng in ENTRY_FNG_SCENARIOS:
        results_per_horizon = {h: [] for h in DAY_HORIZONS}
        max_horizon = max(DAY_HORIZONS)
        for sim_i in range(N_SIMS):
            r = simulate_path(entry_fng, max_horizon, bucket_data, rng)
            for h in DAY_HORIZONS:
                # At day h, what state was the path in?
                if r['days_to_kill'] is not None and r['days_to_kill'] <= h:
                    results_per_horizon[h].append('KILL')
                elif r['days_to_pass'] is not None and r['days_to_pass'] <= h:
                    results_per_horizon[h].append('PASS')
                else:
                    results_per_horizon[h].append('TIMEOUT')
        all_results[entry_fng] = results_per_horizon
        print(f"  entry FNG {entry_fng}: done")

    # === Summary table ===
    print(f"\n=== Pass-rate summary ===")
    rows = []
    for entry_fng in ENTRY_FNG_SCENARIOS:
        for h in DAY_HORIZONS:
            outcomes = all_results[entry_fng][h]
            pass_pct = outcomes.count('PASS') / N_SIMS * 100
            kill_pct = outcomes.count('KILL') / N_SIMS * 100
            timeout_pct = outcomes.count('TIMEOUT') / N_SIMS * 100
            rows.append({
                'entry_fng': entry_fng,
                'horizon_days': h,
                'pass_pct': round(pass_pct, 1),
                'kill_pct': round(kill_pct, 1),
                'timeout_pct': round(timeout_pct, 1),
            })
    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / 'CB78_passrate_table.csv', index=False)

    # Pretty pivot
    pivot_pass = df.pivot(index='entry_fng', columns='horizon_days', values='pass_pct')
    pivot_kill = df.pivot(index='entry_fng', columns='horizon_days', values='kill_pct')
    print("\n  PASS rate (%):")
    print(pivot_pass.to_string())
    print("\n  KILL rate (%):")
    print(pivot_kill.to_string())

    # === Decision input ===
    print(f"\n" + "=" * 100)
    print("  CB78 DECISION INPUT — Wait or fight?")
    print("=" * 100)
    cur = pivot_pass.loc[47]
    worst = pivot_pass.loc[27]
    sweet = pivot_pass.loc[60]
    print(f"\n  At entry FNG=47 (current 2026-05-03 state):")
    for h in DAY_HORIZONS:
        print(f"    {h}d pass rate: {cur[h]:>5.1f}%   kill rate: {pivot_kill.loc[47, h]:>5.1f}%")
    print(f"\n  At entry FNG=27 (worst-case re-entry to FNG-low):")
    for h in DAY_HORIZONS:
        print(f"    {h}d pass rate: {worst[h]:>5.1f}%   kill rate: {pivot_kill.loc[27, h]:>5.1f}%")
    print(f"\n  At entry FNG=60 (sweet-spot regime):")
    for h in DAY_HORIZONS:
        print(f"    {h}d pass rate: {sweet[h]:>5.1f}%   kill rate: {pivot_kill.loc[60, h]:>5.1f}%")

    delta_47_to_60 = sweet[120] - cur[120]
    print(f"\n  Δ pass rate at 120d horizon: FNG 47 -> 60 = {delta_47_to_60:+.1f}pp")
    if delta_47_to_60 >= 10:
        print(f"  -> WAIT: significant edge at FNG 60 vs 47. Worth waiting for regime shift.")
    elif delta_47_to_60 >= 3:
        print(f"  -> MILD WAIT signal. Modest edge at FNG 60.")
    else:
        print(f"  -> FIGHT: minimal regime-conditional difference. Current state is fine to keep grinding.")

    print("\nFiles:")
    print(f"  {OUT_DIR / 'CB78_passrate_table.csv'}")
