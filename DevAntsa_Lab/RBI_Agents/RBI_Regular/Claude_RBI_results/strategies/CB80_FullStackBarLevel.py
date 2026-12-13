"""
CB80 - Full-Stack v15 Portfolio Bar-Level Confirmation
========================================================
Confirm CB57 + CB69 stacked at bar level on the same v12 simulator that produced
portfolio_equity_v12.csv and powered CB60.

CB69's trade-cumulative result (Sharpe 2.97, Return +626%, DD lift +0.38pp at
strength=1.0) is the lower-bound estimate. CB60 confirmed compounding factor ~3×
for upward scalers; bar-level stacked could be substantially better OR show
trade-sequence interactions that trade-cum missed.

Treatments:
  T0 baseline                — v12 production (current STRATEGY_RISK_SCALE, no DD-Mod
                               in offline sim per CB60 caveat)
  T1 + CB57 only             — Thu-NY 1.3× (reproduces CB60)
  T2 + CB69 only             — volume-weighted DD-Mod replaces baseline (none-active)
                               with full strength=1.0
  T3 + CB57 + CB69 stacked   — HEADLINE deployment candidate

Implementation:
  - Subclass PortfolioBacktest from portfolio_backtest_v12
  - Override _effective_risk_pct to apply CB57 + CB69 multiplicatively
  - CB69 needs:
    * Rolling 30-day P&L volume (sum of |daily P&L| over last 30 days)
    * Long-run avg of daily P&L volume (full history, scaled to 30-day-equivalent)
    * Current equity DD% from peak
    * vol_factor = clip(recent_30d / longrun_30d, 0.5, 2.0)
    * DD_effective = DD * vol_factor
    * scaler = max(0.10, 1 - (DD_effective / 0.12)^2)

Note on commission: simulator uses 0.001 per fill (3.3× Bybit V5 reality).
We keep this for direct comparison to CB60 baseline. Real-world Bybit
deployment is ~5-15% better in absolute return per CB77.

Outputs:
  CB80_gauntlet_table.csv      — 4 treatments × all metrics
  CB80_per_strategy_pnl.csv    — per-strategy contribution per treatment
  CB80_yearly_breakdown.csv    — per-year P&L per treatment
  CB80_equity_curve_t3.csv     — T3 (stacked) equity curve
"""
from __future__ import annotations
import os
import sys
import logging
from datetime import datetime, timezone, timedelta
from collections import deque
from pathlib import Path

DEVANTSA_ROOT = r'C:\Users\user\MoneyGlich\DevAntsa-Lab'
sys.path.insert(0, DEVANTSA_ROOT)

import pandas as pd
import numpy as np

from DevAntsa_Lab.live_trading.portfolio_backtest_v12 import (
    PortfolioBacktest,
    CSVDataFetcher,
    load_data,
    create_strategies,
    STARTING_EQUITY,
)
from DevAntsa_Lab.live_trading.strategies.base import Signal

logging.getLogger().setLevel(logging.WARNING)

OUT_DIR = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

# CB69 vol-weighted DD-Mod params (production target)
DD_MAX = 0.12
DD_POWER = 2.0
DD_FLOOR = 0.10
VOL_WINDOW_DAYS = 30
VOL_FACTOR_BOUND = (0.5, 2.0)


def cb69_dd_mod_scaler(dd_pct: float, vol_factor: float, strength: float = 1.0) -> float:
    """Volume-weighted DD-Mod (CB69 strength=1.0 by default).
    dd_pct: current equity DD as fraction of starting equity (e.g. 0.05 for -5%).
    vol_factor: recent_30d_volume / longrun_30d_volume, clipped.
    strength: 0=original DD-Mod, 1=full vol-weighting."""
    if dd_pct <= 0:
        return 1.0
    adjustment = 1 - strength + strength * vol_factor
    dd_eff = dd_pct * adjustment
    raw = 1 - (dd_eff / DD_MAX) ** DD_POWER
    return max(DD_FLOOR, raw)


def original_dd_mod_scaler(dd_pct: float) -> float:
    """Reference: original DD-Mod formula, vol-blind."""
    if dd_pct <= 0:
        return 1.0
    raw = 1 - (dd_pct / DD_MAX) ** DD_POWER
    return max(DD_FLOOR, raw)


# ---------------------------------------------------------------------------
# CB80 backtest subclass
# ---------------------------------------------------------------------------
class FullStackBacktest(PortfolioBacktest):
    """Adds CB57 (Thu-NY 1.3×) and CB69 (vol-weighted DD-Mod) hooks."""

    def __init__(self, *args, cb57_enabled: bool = False, cb69_enabled: bool = False,
                 cb57_mult: float = 1.3, cb57_hours=(16, 20),
                 cb69_strength: float = 1.0, **kwargs):
        super().__init__(*args, **kwargs)
        self.cb57_enabled = cb57_enabled
        self.cb69_enabled = cb69_enabled
        self.cb57_mult = cb57_mult
        self.cb57_hours = tuple(cb57_hours)
        self.cb69_strength = cb69_strength
        self._cb57_fires = 0

        # CB69 state: track per-day P&L for rolling vol calc
        self._daily_pnl: dict = {}      # date -> sum of pnl that closed on that date
        self._rolling_window = deque()   # list of (date, daily_pnl_abs) sliding 30-day
        self._rolling_window_sum = 0.0
        self._longrun_window_sum = 0.0
        self._longrun_n_days = 0

    def _update_volume_tracking(self, exit_time: datetime, pnl: float):
        """Maintain rolling 30-day and long-run volume of |daily P&L|.
        Called from _handle_exit (which we override below)."""
        if exit_time is None:
            return
        day = exit_time.date() if hasattr(exit_time, 'date') else exit_time
        self._daily_pnl[day] = self._daily_pnl.get(day, 0.0) + pnl

    def _compute_vol_factor(self, now: datetime) -> float:
        if not self.cb69_enabled:
            return 1.0
        # Build rolling 30-day sum of |daily P&L| up to (but not including) now
        today = now.date() if hasattr(now, 'date') else now
        cutoff = today - timedelta(days=VOL_WINDOW_DAYS)
        recent_sum = 0.0
        for d, p in self._daily_pnl.items():
            if cutoff <= d < today:
                recent_sum += abs(p)
        # Long-run avg per day (full history before today), scaled to 30-day
        prior_days = [d for d in self._daily_pnl.keys() if d < today]
        if prior_days:
            longrun_per_day = sum(abs(self._daily_pnl[d]) for d in prior_days) / max(1, (today - min(prior_days)).days)
            longrun_30d = longrun_per_day * VOL_WINDOW_DAYS
        else:
            longrun_30d = 0
        if longrun_30d <= 0:
            return 1.0
        raw = recent_sum / longrun_30d
        lo, hi = VOL_FACTOR_BOUND
        return max(lo, min(hi, raw))

    def _current_dd_pct(self) -> float:
        if self.peak_equity <= 0:
            return 0.0
        return max(0.0, (self.peak_equity - self.equity) / STARTING_EQUITY)

    def _effective_risk_pct(self, signal: Signal) -> float:
        base = super()._effective_risk_pct(signal)
        # CB69: apply vol-weighted DD-Mod scaler
        if self.cb69_enabled:
            now = self.fetcher.current_time
            dd_pct = self._current_dd_pct()
            vol_factor = self._compute_vol_factor(now) if now else 1.0
            scaler = cb69_dd_mod_scaler(dd_pct, vol_factor, self.cb69_strength)
            base = base * scaler
        # CB57: Thu-NY entry-time scaler
        if self.cb57_enabled:
            now = self.fetcher.current_time
            if now is not None and now.weekday() == 3 and now.hour in self.cb57_hours:
                base = base * self.cb57_mult
                self._cb57_fires += 1
        return base

    def _handle_exit(self, now, df, pos, exit_sig):
        """Override to track per-day P&L for CB69 vol calc."""
        # Capture the trade BEFORE super() removes it from active_trades
        super()._handle_exit(now, df, pos, exit_sig)
        # If trade was finalized (full close), record its P&L
        if self.trades and not exit_sig.metadata.get('partial', False):
            t = self.trades[-1]
            if t.exit_time is not None:
                self._update_volume_tracking(t.exit_time, t.pnl_dollars)


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def _equity_metrics(eq_df: pd.DataFrame) -> dict:
    eq = eq_df.copy()
    eq['time'] = pd.to_datetime(eq['time'])
    eq = eq.sort_values('time').reset_index(drop=True)
    eq['returns'] = eq['equity'].pct_change()
    eq['peak'] = eq['equity'].cummax()
    eq['dd'] = (eq['equity'] - eq['peak']) / eq['peak']
    max_dd = eq['dd'].min() * 100
    eq_daily = eq.set_index('time').resample('1D').last().dropna(subset=['equity'])
    eq_daily['daily_ret'] = eq_daily['equity'].pct_change()
    worst_day = eq_daily['daily_ret'].min() * 100
    losing = eq_daily['daily_ret'] < 0
    max_streak = 0; cur = 0
    for v in losing.fillna(False):
        if v:
            cur += 1; max_streak = max(max_streak, cur)
        else:
            cur = 0
    eq_daily['ret_7d'] = (eq_daily['equity'] / eq_daily['equity'].shift(7)) - 1
    worst_week = eq_daily['ret_7d'].min() * 100
    bars_per_year = 365 * 6
    mr = eq['returns'].mean(); sr = eq['returns'].std()
    sharpe = (mr / sr * np.sqrt(bars_per_year)) if sr > 0 else 0
    return {
        'sharpe': float(sharpe),
        'max_dd_pct': float(max_dd),
        'worst_day_pct': float(worst_day),
        'worst_week_pct': float(worst_week),
        'max_consec_losing_days': int(max_streak),
    }


def _trade_metrics(trades) -> dict:
    if len(trades) == 0:
        return {}
    wins = [t for t in trades if t.pnl_dollars > 0]
    losses = [t for t in trades if t.pnl_dollars <= 0]
    wr = len(wins) / len(trades) * 100
    win_p = sum(t.pnl_dollars for t in wins)
    loss_p = sum(t.pnl_dollars for t in losses)
    return {
        'n_trades': len(trades),
        'win_rate': float(wr),
        'profit_factor': abs(win_p / loss_p) if loss_p != 0 else float('inf'),
        'total_pnl': float(sum(t.pnl_dollars for t in trades)),
        'avg_win': float(np.mean([t.pnl_dollars for t in wins])) if wins else 0.0,
        'avg_loss': float(np.mean([t.pnl_dollars for t in losses])) if losses else 0.0,
    }


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
def run_one(label: str, fetcher: CSVDataFetcher, *, cb57: bool, cb69: bool) -> dict:
    print(f"\n=== Running: {label} (CB57={cb57}, CB69={cb69}) ===", flush=True)
    strategies = create_strategies(fetcher)
    bt = FullStackBacktest(fetcher, strategies, cb57_enabled=cb57, cb69_enabled=cb69)
    metrics = bt.run()
    eq = metrics['equity_curve']
    eq_m = _equity_metrics(eq)
    tr_m = _trade_metrics(bt.trades)

    # Per-strategy + yearly breakdown
    per_strat = {}
    yearly = {}
    for t in bt.trades:
        per_strat.setdefault(t.strategy_name, []).append(t.pnl_dollars)
        yr = t.exit_time.year if t.exit_time else (t.entry_time.year if t.entry_time else None)
        if yr is not None:
            yearly[yr] = yearly.get(yr, 0) + t.pnl_dollars

    out = {
        'label': label,
        'final_equity': float(metrics['final_equity']),
        'total_return_pct': float(metrics['total_return_pct']),
        'cb57_fires': bt._cb57_fires,
        **eq_m, **tr_m,
        'per_strategy': {s: float(sum(v)) for s, v in per_strat.items()},
        'per_strategy_n': {s: int(len(v)) for s, v in per_strat.items()},
        'yearly': {int(k): float(v) for k, v in yearly.items()},
    }
    print(f"  final=${out['final_equity']:,.0f}  ret={out['total_return_pct']:+.1f}%  "
          f"sharpe={out['sharpe']:.2f}  dd={out['max_dd_pct']:.2f}%  trades={out['n_trades']}  "
          f"wr={out['win_rate']:.1f}%", flush=True)
    return out, eq


def gauntlet_verdict(baseline: dict, treatment: dict) -> dict:
    sharpe_lift = treatment['sharpe'] - baseline['sharpe']
    return_lift = treatment['total_return_pct'] - baseline['total_return_pct']
    dd_lift = treatment['max_dd_pct'] - baseline['max_dd_pct']
    sharpe_ok = sharpe_lift >= -0.001
    return_ok = return_lift >= -0.5
    dd_ok = dd_lift >= -1.0
    return {
        'sharpe_lift': sharpe_lift,
        'return_lift_pp': return_lift,
        'dd_lift_pp': dd_lift,
        'pareto_pass': bool(sharpe_ok and return_ok and dd_ok),
    }


def main():
    print("=" * 90)
    print("  CB80 - Full-Stack v15 Portfolio Bar-Level Confirmation")
    print("  Treatments: T0 baseline / T1 +CB57 / T2 +CB69 / T3 stacked")
    print("=" * 90)
    print("Loading historical data (shared across all 4 runs)...", flush=True)
    fetcher = load_data()

    results = {}
    eq_curves = {}

    for label, cb57, cb69 in [
        ('T0_baseline', False, False),
        ('T1_cb57_only', True, False),
        ('T2_cb69_only', False, True),
        ('T3_stacked', True, True),
    ]:
        out, eq = run_one(label, fetcher, cb57=cb57, cb69=cb69)
        results[label] = out
        eq_curves[label] = eq

    # Gauntlet table
    baseline = results['T0_baseline']
    table_rows = []
    for label in ['T0_baseline', 'T1_cb57_only', 'T2_cb69_only', 'T3_stacked']:
        r = results[label]
        if label == 'T0_baseline':
            v = {'sharpe_lift': 0, 'return_lift_pp': 0, 'dd_lift_pp': 0, 'pareto_pass': True}
        else:
            v = gauntlet_verdict(baseline, r)
        table_rows.append({
            'treatment': label,
            'sharpe': round(r['sharpe'], 3),
            'return_pct': round(r['total_return_pct'], 1),
            'max_dd_pct': round(r['max_dd_pct'], 2),
            'worst_day_pct': round(r['worst_day_pct'], 2),
            'worst_week_pct': round(r['worst_week_pct'], 2),
            'max_consec_losing_days': r['max_consec_losing_days'],
            'n_trades': r['n_trades'],
            'win_rate': round(r['win_rate'], 1),
            'profit_factor': round(r['profit_factor'], 2),
            'final_equity': round(r['final_equity'], 0),
            'cb57_fires': r['cb57_fires'],
            'sharpe_lift': round(v['sharpe_lift'], 3),
            'return_lift_pp': round(v['return_lift_pp'], 1),
            'dd_lift_pp': round(v['dd_lift_pp'], 2),
            'pareto_pass': v['pareto_pass'],
        })

    table_df = pd.DataFrame(table_rows)
    table_df.to_csv(OUT_DIR / 'CB80_gauntlet_table.csv', index=False)

    # Per-strategy table
    all_strategies = sorted(set().union(*[r['per_strategy'].keys() for r in results.values()]))
    ps_rows = []
    for strat in all_strategies:
        row = {'strategy': strat}
        for label in ['T0_baseline', 'T1_cb57_only', 'T2_cb69_only', 'T3_stacked']:
            row[f'{label}_pnl'] = round(results[label]['per_strategy'].get(strat, 0), 0)
            row[f'{label}_n'] = results[label]['per_strategy_n'].get(strat, 0)
        ps_rows.append(row)
    pd.DataFrame(ps_rows).to_csv(OUT_DIR / 'CB80_per_strategy_pnl.csv', index=False)

    # Yearly breakdown
    all_years = sorted(set().union(*[r['yearly'].keys() for r in results.values()]))
    yr_rows = []
    for yr in all_years:
        row = {'year': yr}
        for label in ['T0_baseline', 'T1_cb57_only', 'T2_cb69_only', 'T3_stacked']:
            row[f'{label}_pnl'] = round(results[label]['yearly'].get(yr, 0), 0)
        yr_rows.append(row)
    pd.DataFrame(yr_rows).to_csv(OUT_DIR / 'CB80_yearly_breakdown.csv', index=False)

    # Save T3 equity curve
    eq_curves['T3_stacked'][['time', 'equity', 'positions']].to_csv(
        OUT_DIR / 'CB80_equity_curve_t3.csv', index=False)

    # Print
    print("\n" + "=" * 90)
    print("  CB80 GAUNTLET TABLE")
    print("=" * 90)
    print(table_df.to_string(index=False))

    print("\n" + "=" * 90)
    print("  CB80 PER-STRATEGY P&L")
    print("=" * 90)
    print(pd.DataFrame(ps_rows).to_string(index=False))

    print("\n" + "=" * 90)
    print("  CB80 YEARLY BREAKDOWN")
    print("=" * 90)
    print(pd.DataFrame(yr_rows).to_string(index=False))

    # Verdict
    t3 = results['T3_stacked']
    t3_v = gauntlet_verdict(baseline, t3)
    print("\n" + "=" * 90)
    print("  CB80 VERDICT (T3 stacked vs T0 baseline)")
    print("=" * 90)
    print(f"  Sharpe lift: {t3_v['sharpe_lift']:+.3f}")
    print(f"  Return lift: {t3_v['return_lift_pp']:+.1f}pp")
    print(f"  DD lift:     {t3_v['dd_lift_pp']:+.2f}pp")
    print(f"  Pareto pass: {t3_v['pareto_pass']}")

    # Compare T3 to CB69 trade-cum baseline (Sharpe 2.97 / Return +626% / DD +0.38pp)
    print(f"\n  vs CB69 trade-cum (strength=1.0): Sharpe 2.97 / Return +626%")
    print(f"  CB80 T3 bar-level:                Sharpe {t3['sharpe']:.2f} / Return +{t3['total_return_pct']:.1f}%")
    if t3['sharpe'] >= 2.5 and t3['total_return_pct'] >= 600 and t3_v['dd_lift_pp'] <= 1.0:
        verdict = 'SHIP_PHASE2'
        print(f"\n  -> SHIP_PHASE2. Bar-level confirms or beats CB69 trade-cum estimate.")
    elif t3['sharpe'] >= 2.3 and t3['total_return_pct'] >= 500:
        verdict = 'NEEDS_REFINEMENT'
        print(f"\n  -> NEEDS_REFINEMENT. Bar-level shows attenuation vs trade-cum.")
    else:
        verdict = 'SHELF'
        print(f"\n  -> SHELF. Bar-level fails to materialize the trade-cum lift.")

    pd.DataFrame([{
        'verdict': verdict,
        't3_sharpe': round(t3['sharpe'], 3),
        't3_return_pct': round(t3['total_return_pct'], 1),
        't3_max_dd': round(t3['max_dd_pct'], 2),
        't3_sharpe_lift': round(t3_v['sharpe_lift'], 3),
        't3_return_lift_pp': round(t3_v['return_lift_pp'], 1),
        't3_dd_lift_pp': round(t3_v['dd_lift_pp'], 2),
        't3_pareto_pass': t3_v['pareto_pass'],
    }]).to_csv(OUT_DIR / 'CB80_verdict.csv', index=False)


if __name__ == "__main__":
    main()
