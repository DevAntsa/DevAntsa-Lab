"""
Monte Carlo Simulator -- v12+SMC stack DD analysis (Phase 2 MC Gate)
====================================================================
Bootstrap MC. Year-aligned resampling preserves regime correlation.
Tests 0.30/0.40/0.50% per-SMC-cell sizing levels for Phase 2 enable.

Inputs:
  data/portfolio_trades_v12.csv  (1008 trades, baseline 2021-2025)
  ../RBI_Agents/RBI_Visual_ICT/smc_trades_{sol_bull,eth_bear,btc_bull}.csv

Outputs:
  - data/v15_smc_mc_results.csv (sizing-level p50/p95/p99/worst)
  - Console: per-sizing pass/fail vs CFT 12% gate, concurrency, recommendation

Caveats banked into output:
  - v12 trade log used as CONSERVATIVE proxy for v15+v12 baseline
    (v15 backtest historical DD -11.00% < v12 -11.78%, so v15 is more diverse)
  - Trade-level (Issue #5: intra-trade DD invisible)
  - Year-aligned bootstrap preserves regime correlation but not exact strategy concurrency
"""
import os
import numpy as np
import pandas as pd

# Configuration
N_PATHS = 1000
N_YEARS_PER_PATH = 5
np.random.seed(42)

# CFT gate
CFT_GATE_DD_PCT = -12.0
PASS_THRESHOLD = -11.5  # 0.5% safety margin below 12% cap

# SMC sizing levels to test (per cell)
SMC_SIZING_LEVELS = [0.0030, 0.0040, 0.0050]

# File paths
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
V12_TRADES = os.path.join(SCRIPT_DIR, "data", "portfolio_trades_v12.csv")
SMC_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "RBI_Agents", "RBI_Visual_ICT"))
SMC_FILES = {
    "BullSOL": os.path.join(SMC_DIR, "smc_trades_sol_bull.csv"),
    "BearETH": os.path.join(SMC_DIR, "smc_trades_eth_bear.csv"),
    "BullBTC": os.path.join(SMC_DIR, "smc_trades_btc_bull.csv"),
}


def load_v12():
    df = pd.read_csv(V12_TRADES)
    df["entry_time"] = pd.to_datetime(df["entry_time"], utc=True)
    df["exit_time"] = pd.to_datetime(df["exit_time"], utc=True)
    df["year"] = df["entry_time"].dt.year
    return df


def load_smc():
    cells = {}
    for name, fpath in SMC_FILES.items():
        df = pd.read_csv(fpath)
        df["entry_ts"] = pd.to_datetime(df["entry_ts"], utc=True)
        df["exit_ts"] = pd.to_datetime(df["exit_ts"], utc=True)
        df["year"] = df["entry_ts"].dt.year
        cells[name] = df
    return cells


def max_drawdown_pct(equity):
    peak = np.maximum.accumulate(equity)
    dd = (equity - peak) / peak
    return float(dd.min())


def build_year_combined(year, v12_by_year, smc_cells_by_year, smc_sizing_pct):
    """Combine v12 + SMC trades for one year into chronological pnl_pct sequence."""
    parts = []
    if year in v12_by_year:
        v12_df = v12_by_year[year]
        parts.append(pd.DataFrame({
            "ts": v12_df["entry_time"].values,
            "pnl_pct": v12_df["pnl_pct"].values,
        }))
    for cell_name, cell_yr in smc_cells_by_year.items():
        if year in cell_yr:
            cell_df = cell_yr[year]
            # net_r is R-multiple. pnl as % equity = net_r * sizing_pct * 100
            # smc_sizing_pct is fractional (0.0030 -> 0.30%)
            smc_pnl_pct = cell_df["net_r"].values * smc_sizing_pct * 100
            parts.append(pd.DataFrame({
                "ts": cell_df["entry_ts"].values,
                "pnl_pct": smc_pnl_pct,
            }))
    if not parts:
        return np.array([])
    combined = pd.concat(parts, ignore_index=True).sort_values("ts")
    return combined["pnl_pct"].values


def run_mc(v12_by_year, smc_cells_by_year, available_years, smc_sizing_pct, n_paths):
    """Bootstrap MC: pick N_YEARS_PER_PATH years (with replacement), stitch chronologically."""
    mc_dds = np.zeros(n_paths)
    mc_returns = np.zeros(n_paths)
    for p in range(n_paths):
        chosen = np.random.choice(available_years, size=N_YEARS_PER_PATH, replace=True)
        all_pnl = []
        for yr in chosen:
            yr_trades = build_year_combined(yr, v12_by_year, smc_cells_by_year, smc_sizing_pct)
            if len(yr_trades) > 0:
                all_pnl.append(yr_trades)
        all_pnl = np.concatenate(all_pnl) if all_pnl else np.array([])
        if len(all_pnl) == 0:
            mc_dds[p] = 0.0
            mc_returns[p] = 0.0
            continue
        equity = np.empty(len(all_pnl) + 1)
        equity[0] = 1.0
        for i, p_pct in enumerate(all_pnl):
            equity[i + 1] = equity[i] * (1 + p_pct / 100)
        mc_dds[p] = max_drawdown_pct(equity) * 100
        mc_returns[p] = (equity[-1] - 1) * 100
    return mc_dds, mc_returns


def concurrency_analysis(v12, smc):
    """Walk chronological events; count simultaneous open positions across all strategies."""
    events = []
    for _, row in v12.iterrows():
        events.append((row["entry_time"], "enter", row["strategy"]))
        events.append((row["exit_time"], "exit", row["strategy"]))
    for cell_name, cell_df in smc.items():
        for _, row in cell_df.iterrows():
            events.append((row["entry_ts"], "enter", cell_name))
            events.append((row["exit_ts"], "exit", cell_name))
    events_df = pd.DataFrame(events, columns=["ts", "type", "strategy"]).sort_values("ts")
    open_count = 0
    counts_at_entry = []
    for _, e in events_df.iterrows():
        if e["type"] == "enter":
            open_count += 1
            counts_at_entry.append(open_count)
        else:
            open_count = max(0, open_count - 1)
    return np.array(counts_at_entry)


def main():
    print("=" * 78)
    print("  v15+SMC Phase 2 MC Gate -- Bootstrap Simulator (year-aligned)")
    print("=" * 78)

    v12 = load_v12()
    smc = load_smc()

    print(f"\nLoaded {len(v12)} v12 trades, years {v12['year'].min()}-{v12['year'].max()}")
    for name, df in smc.items():
        print(f"  SMC {name:7s}: {len(df):3d} trades, years {df['year'].min()}-{df['year'].max()}, "
              f"avg net_R {df['net_r'].mean():+.3f}, hit rate "
              f"{(df['outcome']=='target').sum()/len(df)*100:.1f}%")

    # Historical v12 sequential DD (sanity baseline)
    pnl_pct = v12["pnl_pct"].values
    eq = np.empty(len(pnl_pct) + 1)
    eq[0] = 1.0
    for i, p in enumerate(pnl_pct):
        eq[i + 1] = eq[i] * (1 + p / 100)
    hist_dd = max_drawdown_pct(eq) * 100
    print(f"\nHistorical sequential v12 DD (compounded): {hist_dd:.2f}%")

    # Group by year
    v12_by_year = dict(tuple(v12.groupby("year")))
    smc_cells_by_year = {name: dict(tuple(df.groupby("year"))) for name, df in smc.items()}
    available_years = sorted(v12["year"].unique())
    print(f"Available bootstrap years: {available_years}")

    # Per-sizing MC
    print(f"\n--- Running MC: {N_PATHS} paths x {N_YEARS_PER_PATH}yr per path ---\n")
    print(f"  CFT gate: <= {PASS_THRESHOLD}% (0.5% margin below 12% cap)\n")

    results = {}
    for sizing in SMC_SIZING_LEVELS:
        sizing_pct = sizing * 100
        mc_dds, mc_returns = run_mc(v12_by_year, smc_cells_by_year, available_years, sizing, N_PATHS)
        p50 = float(np.percentile(mc_dds, 50))
        p95 = float(np.percentile(mc_dds, 5))
        p99 = float(np.percentile(mc_dds, 1))
        worst = float(mc_dds.min())
        ret_med = float(np.percentile(mc_returns, 50))
        ret_p95 = float(np.percentile(mc_returns, 95))
        prob_breach_12 = (mc_dds < -12).mean() * 100
        prob_breach_115 = (mc_dds < -11.5).mean() * 100

        results[sizing] = {
            "p50_dd": p50, "p95_dd": p95, "p99_dd": p99, "worst_dd": worst,
            "ret_med": ret_med, "ret_p95": ret_p95,
            "prob_breach_12": prob_breach_12, "prob_breach_115": prob_breach_115,
            "pass": p99 >= PASS_THRESHOLD,
        }
        verdict = "PASS" if p99 >= PASS_THRESHOLD else "FAIL"
        print(f"SMC sizing {sizing_pct:.2f}% per cell:")
        print(f"  DD distribution:  p50={p50:6.2f}%  p95={p95:6.2f}%  p99={p99:6.2f}%  worst={worst:6.2f}%")
        print(f"  Return 5yr:       p50={ret_med:+7.1f}%  p95={ret_p95:+7.1f}%")
        print(f"  P(DD<-12%): {prob_breach_12:5.1f}%   P(DD<-11.5%): {prob_breach_115:5.1f}%")
        print(f"  Verdict: {verdict}")
        print()

    # Concurrency analysis
    print(f"--- Concurrency analysis (real chronological events, v12 + SMC) ---")
    counts = concurrency_analysis(v12, smc)
    print(f"  Max simultaneous open positions: {int(counts.max())}")
    print(f"  Distribution: median={int(np.percentile(counts, 50))}  "
          f"p95={int(np.percentile(counts, 95))}  p99={int(np.percentile(counts, 99))}")
    print(f"  Frequency: >=3 positions {(counts >= 3).mean()*100:5.1f}% of entries  "
          f">=5 positions {(counts >= 5).mean()*100:5.1f}%  "
          f">=8 positions {(counts >= 8).mean()*100:5.1f}%")

    # Per-strategy contribution (historical aggregate)
    print(f"\n--- Per-strategy total P&L contribution (% equity, historical aggregate) ---")
    by_strat_v12 = v12.groupby("strategy")["pnl_pct"].agg(["count", "sum", "min", "mean"]).sort_values("sum")
    print(by_strat_v12.round(3).to_string())
    print(f"\nSMC cells at each sizing level (net_r * sizing):")
    for sizing in SMC_SIZING_LEVELS:
        print(f"\n  At {sizing*100:.2f}% sizing:")
        for name, df in smc.items():
            smc_pct = df["net_r"].values * sizing * 100
            print(f"    {name:8s}: total={smc_pct.sum():+7.2f}%  n={len(df):3d}  "
                  f"worst={smc_pct.min():+5.2f}%  mean={smc_pct.mean():+.3f}%")

    # Sizing recommendation
    print(f"\n--- Phase 2 Sizing Recommendation ---")
    passes = [s for s, r in results.items() if r["pass"]]
    if 0.0050 in passes:
        rec = "0.50% per cell -- ship Phase 2 at full target sizing"
    elif 0.0040 in passes:
        rec = "0.40% per cell (0.50% failed gate) -- ship Phase 2 reduced; revisit at 90d clean"
    elif 0.0030 in passes:
        rec = "0.30% per cell (0.40%/0.50% failed) -- conservative Phase 2 entry"
    else:
        rec = "Bull SOL only stays solo (all 3-cell sizings failed gate)"
    print(f"  Recommended: {rec}")

    # Save results
    out_path = os.path.join(SCRIPT_DIR, "data", "v15_smc_mc_results.csv")
    results_df = pd.DataFrame([
        {
            "smc_sizing_pct": s * 100,
            "p50_dd": results[s]["p50_dd"],
            "p95_dd": results[s]["p95_dd"],
            "p99_dd": results[s]["p99_dd"],
            "worst_dd": results[s]["worst_dd"],
            "ret_med": results[s]["ret_med"],
            "ret_p95": results[s]["ret_p95"],
            "prob_breach_12": results[s]["prob_breach_12"],
            "prob_breach_115": results[s]["prob_breach_115"],
            "pass": results[s]["pass"],
        }
        for s in SMC_SIZING_LEVELS
    ])
    results_df.to_csv(out_path, index=False)
    print(f"\nResults saved: {out_path}")
    print("=" * 78)


if __name__ == "__main__":
    main()
