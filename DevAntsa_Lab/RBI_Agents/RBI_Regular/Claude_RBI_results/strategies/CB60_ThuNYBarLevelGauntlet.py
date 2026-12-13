"""
CB60 - Bar-Level Gauntlet Test for CB57 Thu-NY Scaler
======================================================
Validates the CB57 Thu-NY 1.3x risk scaler on the same bar-level v12 portfolio
simulator that produced portfolio_equity_v12.csv (the reference baseline used
throughout the R&D arc).

Treatments tested:
  T1: 1.3x on Thu-NY (16:00 + 20:00 UTC)         [headline candidate]
  T2: 1.5x on Thu-NY (both bars)                 [stretch test]
  T3: 1.3x on 20:00 UTC Thu only                 [76.2% WR slot only]

For each treatment, against shared baseline:
  - Sharpe (annualized 4h returns)
  - Total return %
  - Max drawdown (equity-curve based, NOT trade-cumulative approximation)
  - Worst single day (resampled from 4h equity curve)
  - Worst single week (rolling 7-day)
  - Consecutive losing days (max streak)
  - Total trades, WR, profit factor

Strict v13 gauntlet pass:
  Sharpe non-degraded AND return non-degraded AND DD no worse than baseline+1pp
  AND worst-day >= -5% AND max-DD <= -10%

Caveats acknowledged in output:
  - Backtest does NOT include DD-Mod feedback control (live-only feature).
    Absolute DD will look worse than what live system would produce. The
    treatment delta vs baseline is what the gauntlet measures.
  - Backtest does NOT include graduated close-all (live-only feature).
  - Commission = 0.001 (0.1% round-trip — same as production backtest baseline).

Outputs:
  - CB60_gauntlet_metrics.csv
  - CB60_equity_curve.csv (treatment T1 = 1.3x both Thu-NY bars)
  - CB60_treatment_t1_trades.csv (treatment trade log)
  - CB60_baseline_trades.csv (baseline trade log)
"""
from __future__ import annotations
import os
import sys
import logging
from datetime import datetime, timedelta
from pathlib import Path

# Add DevAntsa-Lab project root so we can import portfolio_backtest_v12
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
from DevAntsa_Lab.live_trading.config import (
    STRATEGY_RISK_OVERRIDES,
    STRATEGY_RISK_SCALE,
)

# Suppress simulator's verbose progress to stderr -- we only want our final report
logging.getLogger().setLevel(logging.WARNING)


GLOBAL_RISK_SCALE_BACKTEST = 0.85  # production value, hard-coded in v12 backtest


# ---------------------------------------------------------------------------
# Treatments
# ---------------------------------------------------------------------------
def thu_ny_mask(now: datetime, hour_filter=(16, 20)) -> bool:
    """True if `now` is Thursday during NY session (default both 4h NY bars)."""
    if now is None:
        return False
    return now.weekday() == 3 and now.hour in hour_filter


class ThuNYScaledBacktest(PortfolioBacktest):
    """v12 portfolio backtest with a Thu-NY size scaler hook.
    Multiplier and hour set are configurable per instance."""

    def __init__(self, *args, scaler: float = 1.0, hour_set=(16, 20), **kwargs):
        super().__init__(*args, **kwargs)
        self.scaler = float(scaler)
        self.hour_set = tuple(hour_set)
        self._scaled_entries = 0
        self._unscaled_entries = 0

    def _effective_risk_pct(self, signal: Signal) -> float:
        base = super()._effective_risk_pct(signal)
        # Time of evaluation = self.fetcher.current_time
        now = self.fetcher.current_time
        if (now is not None and self.scaler != 1.0
                and now.weekday() == 3 and now.hour in self.hour_set):
            self._scaled_entries += 1
            return base * self.scaler
        self._unscaled_entries += 1
        return base


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def _equity_metrics(eq_df: pd.DataFrame) -> dict:
    """Compute gauntlet metrics from an equity curve DataFrame."""
    eq = eq_df.copy()
    eq['time'] = pd.to_datetime(eq['time'])
    eq = eq.sort_values('time').reset_index(drop=True)
    eq['returns'] = eq['equity'].pct_change()
    eq['peak'] = eq['equity'].cummax()
    eq['dd'] = (eq['equity'] - eq['peak']) / eq['peak']
    max_dd = eq['dd'].min() * 100  # percent

    # Resample to daily for worst-day / consecutive-losing-days
    eq_daily = eq.set_index('time').resample('1D').last().dropna(subset=['equity'])
    eq_daily['daily_ret'] = eq_daily['equity'].pct_change()
    worst_day_pct = eq_daily['daily_ret'].min() * 100

    # Consecutive losing days
    losing = eq_daily['daily_ret'] < 0
    max_streak = 0
    cur = 0
    for v in losing.fillna(False):
        if v:
            cur += 1
            max_streak = max(max_streak, cur)
        else:
            cur = 0

    # Worst rolling 7-day
    eq_daily['ret_7d'] = (eq_daily['equity'] / eq_daily['equity'].shift(7)) - 1
    worst_week_pct = eq_daily['ret_7d'].min() * 100

    # Sharpe annualized from 4h returns (matches simulator)
    bars_per_year = 365 * 6
    mean_ret = eq['returns'].mean()
    std_ret = eq['returns'].std()
    sharpe = (mean_ret / std_ret * np.sqrt(bars_per_year)) if std_ret > 0 else 0.0

    return {
        'sharpe': sharpe,
        'max_drawdown_pct': max_dd,
        'worst_day_pct': worst_day_pct,
        'worst_week_pct': worst_week_pct,
        'max_consec_losing_days': int(max_streak),
    }


def _trade_metrics(trades) -> dict:
    if len(trades) == 0:
        return {'n_trades': 0, 'win_rate': 0, 'profit_factor': 0,
                'total_pnl': 0, 'avg_win': 0, 'avg_loss': 0}
    wins = [t for t in trades if t.pnl_dollars > 0]
    losses = [t for t in trades if t.pnl_dollars <= 0]
    wr = len(wins) / len(trades) * 100
    win_pnl = sum(t.pnl_dollars for t in wins)
    loss_pnl = sum(t.pnl_dollars for t in losses)
    pf = abs(win_pnl / loss_pnl) if loss_pnl != 0 else float('inf')
    return {
        'n_trades': len(trades),
        'win_rate': wr,
        'profit_factor': pf,
        'total_pnl': sum(t.pnl_dollars for t in trades),
        'avg_win': float(np.mean([t.pnl_dollars for t in wins])) if wins else 0.0,
        'avg_loss': float(np.mean([t.pnl_dollars for t in losses])) if losses else 0.0,
    }


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
def run_one(label: str, scaler: float, hour_set, fetcher: CSVDataFetcher,
            save_trades_path: str = None) -> dict:
    print(f"\n=== Running: {label} (scaler={scaler}, hours={hour_set}) ===", flush=True)
    strategies = create_strategies(fetcher)
    bt = ThuNYScaledBacktest(fetcher, strategies, scaler=scaler, hour_set=hour_set)
    metrics = bt.run()

    eq = metrics['equity_curve']
    eq_metrics = _equity_metrics(eq)
    trade_metrics = _trade_metrics(bt.trades)

    out = {
        'label': label,
        'scaler': scaler,
        'hour_set': str(hour_set),
        'final_equity': float(metrics['final_equity']),
        'total_return_pct': float(metrics['total_return_pct']),
        'sharpe': float(eq_metrics['sharpe']),
        'max_drawdown_pct': float(eq_metrics['max_drawdown_pct']),
        'worst_day_pct': float(eq_metrics['worst_day_pct']),
        'worst_week_pct': float(eq_metrics['worst_week_pct']),
        'max_consec_losing_days': int(eq_metrics['max_consec_losing_days']),
        'n_trades': int(trade_metrics['n_trades']),
        'win_rate': float(trade_metrics['win_rate']),
        'profit_factor': float(trade_metrics['profit_factor']),
        'total_pnl': float(trade_metrics['total_pnl']),
        'avg_win': float(trade_metrics['avg_win']),
        'avg_loss': float(trade_metrics['avg_loss']),
        'scaled_entry_evals': bt._scaled_entries,
        'unscaled_entry_evals': bt._unscaled_entries,
    }
    print(f"  final_equity=${out['final_equity']:,.0f}  return={out['total_return_pct']:+.1f}%  "
          f"Sharpe={out['sharpe']:.2f}  DD={out['max_drawdown_pct']:.2f}%  "
          f"trades={out['n_trades']}  WR={out['win_rate']:.1f}%", flush=True)

    if save_trades_path is not None:
        rows = []
        for t in bt.trades:
            rows.append({
                'strategy': t.strategy_name,
                'asset': t.asset,
                'direction': t.direction,
                'entry_time': t.entry_time,
                'exit_time': t.exit_time,
                'pnl': round(t.pnl_dollars, 2),
                'risk_pct': t.risk_pct,
                'bars_held': t.bars_held,
                'exit_reason': t.exit_reason,
            })
        pd.DataFrame(rows).to_csv(save_trades_path, index=False)
        print(f"  trades saved -> {save_trades_path}", flush=True)

    return out, eq


def gauntlet_verdict(baseline: dict, treatment: dict) -> str:
    """Apply strict v13 gauntlet criteria."""
    sharpe_ok = treatment['sharpe'] >= baseline['sharpe']
    return_ok = treatment['total_return_pct'] >= baseline['total_return_pct']
    dd_tolerance = 1.0  # pp
    dd_ok = treatment['max_drawdown_pct'] >= (baseline['max_drawdown_pct'] - dd_tolerance)
    cft_day_ok = treatment['worst_day_pct'] >= -5.0
    cft_dd_ok = treatment['max_drawdown_pct'] >= -10.0

    pass_all = sharpe_ok and return_ok and dd_ok and cft_day_ok and cft_dd_ok
    if pass_all:
        return 'PASS'
    if sharpe_ok and return_ok and dd_ok and cft_day_ok and treatment['max_drawdown_pct'] >= -12.0:
        return 'MARGINAL'
    return 'FAIL'


def main():
    print("=" * 90)
    print("  CB60 - Bar-Level Gauntlet Test for CB57 Thu-NY Scaler")
    print("=" * 90)
    print("Loading historical data...", flush=True)
    fetcher = load_data()

    out_dir = Path(r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results')

    results = []
    eq_curves = {}

    # Baseline
    baseline, eq_b = run_one('baseline_v12', scaler=1.0, hour_set=(16, 20), fetcher=fetcher,
                             save_trades_path=str(out_dir / 'CB60_baseline_trades.csv'))
    results.append(baseline)
    eq_curves['baseline_v12'] = eq_b

    # T1: 1.3x on both Thu-NY bars (16:00 + 20:00 UTC) -- HEADLINE
    t1, eq_t1 = run_one('T1_thu_ny_1.3x_both_bars', scaler=1.3, hour_set=(16, 20), fetcher=fetcher,
                        save_trades_path=str(out_dir / 'CB60_treatment_t1_trades.csv'))
    results.append(t1)
    eq_curves['T1_thu_ny_1.3x_both_bars'] = eq_t1

    # T2: 1.5x stretch test
    t2, eq_t2 = run_one('T2_thu_ny_1.5x_both_bars', scaler=1.5, hour_set=(16, 20), fetcher=fetcher)
    results.append(t2)

    # T3: 1.3x on 20:00 UTC Thu only (the 76.2% WR slot from CB57)
    t3, eq_t3 = run_one('T3_thu_2000utc_only_1.3x', scaler=1.3, hour_set=(20,), fetcher=fetcher)
    results.append(t3)

    # Verdicts
    for t in results[1:]:
        t['gauntlet'] = gauntlet_verdict(baseline, t)

    # Save metrics CSV
    metrics_df = pd.DataFrame(results)
    metrics_df.to_csv(out_dir / 'CB60_gauntlet_metrics.csv', index=False)

    # Save T1 equity curve (the headline candidate)
    eq_t1[['time', 'equity', 'positions']].to_csv(out_dir / 'CB60_equity_curve.csv', index=False)

    # ----- Headline gauntlet table -----
    print("\n" + "=" * 90)
    print("  GAUNTLET TABLE (vs baseline_v12)")
    print("=" * 90)
    headers = ['Metric', 'Baseline'] + [t['label'] for t in results[1:]]
    rows = [
        ('Sharpe', f"{baseline['sharpe']:.3f}",
            *[f"{t['sharpe']:.3f} ({t['sharpe']-baseline['sharpe']:+.3f})" for t in results[1:]]),
        ('Total return %', f"{baseline['total_return_pct']:+.1f}",
            *[f"{t['total_return_pct']:+.1f} ({t['total_return_pct']-baseline['total_return_pct']:+.1f}pp)"
              for t in results[1:]]),
        ('Max drawdown %', f"{baseline['max_drawdown_pct']:+.2f}",
            *[f"{t['max_drawdown_pct']:+.2f} ({t['max_drawdown_pct']-baseline['max_drawdown_pct']:+.2f}pp)"
              for t in results[1:]]),
        ('Worst single day %', f"{baseline['worst_day_pct']:+.2f}",
            *[f"{t['worst_day_pct']:+.2f} ({t['worst_day_pct']-baseline['worst_day_pct']:+.2f}pp)"
              for t in results[1:]]),
        ('Worst single week %', f"{baseline['worst_week_pct']:+.2f}",
            *[f"{t['worst_week_pct']:+.2f}" for t in results[1:]]),
        ('Max consec losing days', f"{baseline['max_consec_losing_days']}",
            *[f"{t['max_consec_losing_days']}" for t in results[1:]]),
        ('Total trades', f"{baseline['n_trades']}",
            *[f"{t['n_trades']} ({t['n_trades']-baseline['n_trades']:+d})" for t in results[1:]]),
        ('Win rate %', f"{baseline['win_rate']:.1f}",
            *[f"{t['win_rate']:.1f}" for t in results[1:]]),
        ('Profit factor', f"{baseline['profit_factor']:.2f}",
            *[f"{t['profit_factor']:.2f}" for t in results[1:]]),
        ('Final equity', f"${baseline['final_equity']:,.0f}",
            *[f"${t['final_equity']:,.0f}" for t in results[1:]]),
    ]
    col_w = [max(len(str(r[i])) for r in [headers] + rows) + 2 for i in range(len(headers))]
    print(' | '.join(h.ljust(col_w[i]) for i, h in enumerate(headers)))
    print('-' * (sum(col_w) + 3 * (len(headers) - 1)))
    for r in rows:
        print(' | '.join(str(r[i]).ljust(col_w[i]) for i in range(len(headers))))

    # Verdict line
    print("\n  VERDICT:")
    for t in results[1:]:
        print(f"    {t['label']:<32s} -> {t['gauntlet']}")

    print("\n  CFT thresholds:")
    print("    worst_day >= -5%  AND  max_dd >= -10%  required for live deploy")
    print("    NOTE: backtest does NOT include DD-Mod or graduated close-all")
    print("          (live-only). Absolute DD will look worse than production.")
    print("          Treatment vs baseline DELTA is the gauntlet measure.")
    print("=" * 90)


if __name__ == "__main__":
    main()
