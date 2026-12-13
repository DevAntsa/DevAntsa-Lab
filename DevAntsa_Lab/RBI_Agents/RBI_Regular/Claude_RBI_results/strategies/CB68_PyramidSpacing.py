"""
CB68 - CB49_v14 Pyramid-Spacing Optimization
==============================================
The current CB49_v14 pyramid logic adds units every bar that r_mult > 1.0 (until
MAX_UNITS=3 hit). Effectively "fire all 3 units on consecutive bars once 1R is
crossed." Academic standard (Zakamulin 2018, Giner 2019) calls for proper R-spacing
between pyramid adds: the Nth unit only added when r_mult crosses an N*R threshold.

Test: sweep R_SPACING in {1.0 (current), 1.5, 2.0, 2.5} on BTC/ETH/SOL.
Pareto check vs current 1.0R baseline. Single-strategy, zero cell-decomposition risk.

Method:
  - Subclass RecoveryAmplified with R_SPACING + last_pyramid_r tracking
  - Pyramid trigger becomes: units_filled < MAX_UNITS AND
                              r_mult >= last_pyramid_r + R_SPACING AND
                              macro_gates_ok
  - Run on BTC/ETH/SOL with v14 base config (RISK=0.025, MH=500, MAX_UNITS=3,
    MC_LOW=-0.05, MC_HIGH=0.10, VOL_MIN=1.20, FNG_LOW=40, FNG_HIGH=70,
    STOP_MULT=2.5, TRAIL_MULT=3.5)
  - Apply gauntlet rules (Pareto delta only — Rule 1/2 don't directly apply
    because this is a single-strategy parameter, not a portfolio-level cell scaler).

Outputs:
  CB68_pyramid_spacing_sweep.csv
  CB68_verdict.csv
"""
import sys
import os
sys.path.insert(0, r'C:\Users\user\MoneyGlich\DevAntsa-Lab')
sys.path.insert(0, r'G:\Algo Trading RBI\all_time_bests\CB49_v14_RegimeRiderPyramid_AMPLIFIED')

import pandas as pd
import numpy as np
from pathlib import Path
from backtesting import Backtest, Strategy

# Reuse data builders from CB49_v14
import importlib.util
SRC = r'G:\Algo Trading RBI\all_time_bests\CB49_v14_RegimeRiderPyramid_AMPLIFIED\CB49_v14_RegimeRiderPyramid_QUAL_SOL_122pct.py'
spec = importlib.util.spec_from_file_location("cb49_src", SRC)
cb49 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cb49)

OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

# v14 base config (risk-amplified regime-rider with pyramid-3)
V14_BASE = dict(
    RISK_PCT=0.025, MAX_HOLD=500, COOLDOWN_BARS=0, CONTINUOUS_ENTRY=True,
    MAX_UNITS=3,
    MC_LOW=-0.05, MC_HIGH=0.10, VOL_MIN=1.20, FNG_LOW=40, FNG_HIGH=70,
    STOP_MULT=2.5, TRAIL_MULT=3.5,
    BE_R=0.8, POS_CAP=0.5,
)

R_SPACINGS = [1.0, 1.5, 2.0, 2.5]
DD_TOLERANCE_PP = 1.0   # %


class RecoverySpacedPyramid(Strategy):
    # Sizing / risk -- defaults match v14 base
    RISK_PCT = 0.025
    MAX_UNITS = 3
    POS_CAP = 0.5
    STOP_MULT = 2.5
    TRAIL_MULT = 3.5
    R_SPACING = 1.0   # academic standard for true R-spacing

    # Hold / re-entry
    MAX_HOLD = 500
    BE_R = 0.8
    COOLDOWN_BARS = 0
    CONTINUOUS_ENTRY = True

    # Macro gates
    MC_LOW = -0.05
    MC_HIGH = 0.10
    VOL_MIN = 1.20
    FNG_LOW = 40
    FNG_HIGH = 70

    def init(self):
        self.atr = self.I(cb49.calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(cb49.calc_sma, self.data.Close, 200)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.highest = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.cooldown = 0
        self.units_filled = 0
        self.last_pyramid_r = 0.0   # NEW: track R-multiple at last pyramid add

    def _macro_gates_ok(self):
        d = self.data.MC_DIST[-1]
        v = self.data.BTC_VOL_RATIO[-1]
        f = self.data.FNG[-1]
        if d != d or v != v or f != f:
            return False
        return self.MC_LOW <= d <= self.MC_HIGH and v >= self.VOL_MIN and self.FNG_LOW <= f <= self.FNG_HIGH

    def _should_enter(self):
        if not self.CONTINUOUS_ENTRY and self.bars_held > 0:
            return False
        return self._macro_gates_ok()

    def next(self):
        if self.cooldown > 0:
            self.cooldown -= 1
        price = self.data.Close[-1]
        atr = self.atr[-1]
        if atr != atr or atr <= 0:
            return

        if self.position:
            self.bars_held += 1
            if price > self.highest:
                self.highest = price
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
            if r_mult >= self.BE_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            trail = self.highest - self.TRAIL_MULT * atr
            if trail > self.stop_price:
                self.stop_price = trail

            # === PYRAMID with proper R-SPACING ===
            # Add unit only if r_mult crossed the next R-spacing threshold
            if (self.units_filled < self.MAX_UNITS and
                    r_mult >= self.last_pyramid_r + self.R_SPACING and
                    self._macro_gates_ok()):
                stop_dist = self.STOP_MULT * atr
                raw_size = self.RISK_PCT / (stop_dist / price)
                size = max(0.01, min(self.POS_CAP * 0.5, raw_size * 0.5))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.units_filled += 1
                    self.last_pyramid_r = r_mult   # update last pyramid R-multiple

            # Regime-exit
            d = self.data.MC_DIST[-1]
            regime_exit = (d == d and d < self.MC_LOW - 0.03)

            if self.bars_held >= self.MAX_HOLD or self.data.Low[-1] <= self.stop_price or regime_exit:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.highest = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.cooldown = self.COOLDOWN_BARS
                self.units_filled = 0
                self.last_pyramid_r = 0.0
            return

        if self.cooldown > 0:
            return
        if price <= self.sma200[-1]:
            return
        if not self._should_enter():
            return

        stop_dist = self.STOP_MULT * atr
        if stop_dist <= 0:
            return
        raw_size = self.RISK_PCT / (stop_dist / price)
        size = max(0.01, min(self.POS_CAP, raw_size))
        if 0 < size < 1:
            self.buy(size=size)
            self.entry_price = price
            self.stop_price = price - stop_dist
            self.highest = price
            self.bars_held = 0
            self.initial_risk = stop_dist
            self.units_filled = 1
            self.last_pyramid_r = 0.0   # initial entry; first pyramid fires at >= R_SPACING


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("=" * 90)
    print("  CB68 - CB49_v14 Pyramid-Spacing Optimization")
    print(f"  Sweeping R_SPACING in {R_SPACINGS}")
    print("  Base config: v14 (RISK=2.5%, MAX_HOLD=500, MAX_UNITS=3, "
          "STOP=2.5x ATR, TRAIL=3.5x ATR)")
    print("=" * 90)

    print("\n  Building macro + asset dataframes...")
    macro = cb49.build_macro_df()
    data = {a: cb49.build_asset_df(a, macro) for a in ['BTC', 'ETH', 'SOL']}
    for a, d in data.items():
        print(f"    {a}: {len(d)} bars ({d.index[0].date()} to {d.index[-1].date()})")

    print("\n=== Running 4 R_SPACING configs x 3 assets = 12 backtests ===\n")
    rows = []
    for r_spacing in R_SPACINGS:
        # Apply v14 base config + R_SPACING
        for k, v in V14_BASE.items():
            setattr(RecoverySpacedPyramid, k, v)
        RecoverySpacedPyramid.R_SPACING = r_spacing
        for asset in ['BTC', 'ETH', 'SOL']:
            bt = Backtest(data[asset], RecoverySpacedPyramid,
                         cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run()
            ret = float(stats['Return [%]'])
            sh = float(stats['Sharpe Ratio']) if pd.notna(stats['Sharpe Ratio']) else 0
            dd = float(stats['Max. Drawdown [%]'])
            n_trades = int(stats['# Trades'])
            wr = float(stats['Win Rate [%]']) if pd.notna(stats['Win Rate [%]']) else 0
            avg_trade = float(stats['Avg. Trade [%]']) if pd.notna(stats['Avg. Trade [%]']) else 0
            row = {'r_spacing': r_spacing, 'asset': asset,
                   'return_pct': round(ret, 2), 'sharpe': round(sh, 3),
                   'max_dd_pct': round(dd, 2), 'n_trades': n_trades,
                   'win_rate_pct': round(wr, 1), 'avg_trade_pct': round(avg_trade, 3)}
            rows.append(row)
            print(f"  R_SPACING={r_spacing:.1f}  {asset}: "
                  f"Ret={ret:+7.1f}%  S={sh:5.2f}  DD={dd:6.1f}%  T={n_trades:3d}  WR={wr:5.1f}%")

    sweep = pd.DataFrame(rows)
    sweep.to_csv(OUT_DIR / 'CB68_pyramid_spacing_sweep.csv', index=False)

    # === Pareto check: 1.0R baseline vs each alternative ===
    print("\n=== Pareto comparison (vs R_SPACING=1.0 baseline) ===")
    pareto_rows = []
    baseline = sweep[sweep['r_spacing'] == 1.0]
    for r_s in [1.5, 2.0, 2.5]:
        treatment = sweep[sweep['r_spacing'] == r_s]
        for asset in ['BTC', 'ETH', 'SOL']:
            b = baseline[baseline['asset'] == asset].iloc[0]
            t = treatment[treatment['asset'] == asset].iloc[0]
            sharpe_lift = t['sharpe'] - b['sharpe']
            return_lift_pp = t['return_pct'] - b['return_pct']
            dd_lift_pp = t['max_dd_pct'] - b['max_dd_pct']  # less negative = better
            pareto_pass = bool(sharpe_lift >= 0 and return_lift_pp >= 0
                              and dd_lift_pp >= -DD_TOLERANCE_PP)
            pareto_rows.append({
                'r_spacing': r_s, 'asset': asset,
                'sharpe_lift': round(sharpe_lift, 3),
                'return_lift_pp': round(return_lift_pp, 1),
                'dd_lift_pp': round(dd_lift_pp, 2),
                'pareto_pass': pareto_pass,
                'n_trades_t': int(t['n_trades']),
                'n_trades_b': int(b['n_trades']),
            })
    pareto = pd.DataFrame(pareto_rows)
    print(pareto.to_string(index=False))

    # Aggregate per spacing: how many assets pass Pareto?
    print("\n=== Per-spacing summary ===")
    summary_rows = []
    for r_s in [1.5, 2.0, 2.5]:
        sub = pareto[pareto['r_spacing'] == r_s]
        assets_pass = int(sub['pareto_pass'].sum())
        avg_sharpe_lift = float(sub['sharpe_lift'].mean())
        avg_return_lift = float(sub['return_lift_pp'].mean())
        avg_dd_lift = float(sub['dd_lift_pp'].mean())
        summary_rows.append({
            'r_spacing': r_s,
            'assets_pareto_pass': f"{assets_pass}/3",
            'avg_sharpe_lift': round(avg_sharpe_lift, 3),
            'avg_return_lift_pp': round(avg_return_lift, 1),
            'avg_dd_lift_pp': round(avg_dd_lift, 2),
        })
    summary = pd.DataFrame(summary_rows)
    print(summary.to_string(index=False))

    # === Verdict ===
    print("\n" + "=" * 90)
    print("  CB68 VERDICT")
    print("=" * 90)

    # Pick best by avg sharpe lift (with all assets passing, ideally)
    full_pass = summary[summary['assets_pareto_pass'] == '3/3']
    if len(full_pass) > 0:
        winner = full_pass.sort_values('avg_sharpe_lift', ascending=False).iloc[0]
        verdict = 'SHIP'
        print(f"  R_SPACING={winner['r_spacing']}: PARETO PASS on all 3 assets")
        print(f"    Avg Sharpe lift:  {winner['avg_sharpe_lift']:+.3f}")
        print(f"    Avg return lift:  {winner['avg_return_lift_pp']:+.1f}pp")
        print(f"    Avg DD lift:      {winner['avg_dd_lift_pp']:+.2f}pp")
        print(f"  -> Lock R_SPACING={winner['r_spacing']} into CB49_v14 production config.")
        recommended_r = winner['r_spacing']
    else:
        # Best partial pass
        partial = summary[summary['assets_pareto_pass'].str.startswith('2')]
        if len(partial) > 0:
            best = partial.sort_values('avg_sharpe_lift', ascending=False).iloc[0]
            verdict = 'PARTIAL'
            print(f"  R_SPACING={best['r_spacing']}: passes on 2 of 3 assets, best partial.")
            print(f"    Avg Sharpe lift:  {best['avg_sharpe_lift']:+.3f}")
            print(f"  -> Per-asset spacing override, OR keep current 1.0R for safety.")
            recommended_r = best['r_spacing']
        else:
            verdict = 'KEEP_CURRENT'
            print(f"  No alternative spacing passes Pareto on >=2 assets.")
            print(f"  -> Keep current R_SPACING=1.0 (effectively 'fire on consecutive bars').")
            recommended_r = 1.0

    # Save verdict
    pd.DataFrame([{
        'verdict': verdict,
        'recommended_r_spacing': recommended_r,
        'baseline_avg_sharpe': round(baseline['sharpe'].mean(), 3),
        'baseline_avg_return': round(baseline['return_pct'].mean(), 1),
        'baseline_avg_dd': round(baseline['max_dd_pct'].mean(), 2),
    }]).to_csv(OUT_DIR / 'CB68_verdict.csv', index=False)

    print("\nFiles:")
    print(f"  {OUT_DIR / 'CB68_pyramid_spacing_sweep.csv'}")
    print(f"  {OUT_DIR / 'CB68_verdict.csv'}")
