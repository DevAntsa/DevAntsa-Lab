"""
Portfolio Academic Optimization Sweep
=====================================
Tests 3 techniques from academic papers against baseline v12 portfolio:

  1. DD-Modulated Feedback Control (Hsieh & Barmish 2017)
     - Smooth risk scaling: RISK = max(0.1, 1 - (DD/d_max)^power)
     - Replaces hard DD kills with continuous derisking

  2. Sharpe-Proportional Risk Budgeting (Roncalli 2014)
     - Risk budget b_i = strategy_sharpe_i / sum(all_sharpe)
     - Formalizes DailyCCI 2x: highest Sharpe = highest budget

  3. Half-Kelly Leverage Analysis (Markov 2025)
     - Tests 0.5x, 0.6x, 0.7x Kelly fractions
     - Current 0.85 global = ~0.34x Kelly on S=2.23

Runs each as a modification to the v12 backtest and compares Sharpe, return, DD.

Usage:
    cd C:\\Users\\user\\MoneyGlich\\DevAntsa-Lab
    conda run -n tflow python DevAntsa_Lab/live_trading/portfolio_academic_sweep.py
"""

from __future__ import annotations
import os
import sys
import copy
import logging
import numpy as np
import pandas as pd
from datetime import timedelta

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

handler = logging.StreamHandler(stream=sys.stderr)
handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[handler])
logger = logging.getLogger(__name__)

# Import v12 backtest components
from DevAntsa_Lab.live_trading.portfolio_backtest_v12 import (
    PortfolioBacktest, CSVDataFetcher, load_data,
    STARTING_EQUITY, COMMISSION_PCT, GLOBAL_RISK_SCALE,
    STRATEGY_RISK_SCALE, SHARPE_WEIGHTED_ALLOC,
)
from DevAntsa_Lab.live_trading.strategies_v11 import (
    DonchianModern, EhlersInstantTrend, VolumeWeightedTSMOM,
    FundingMomentumLong,
    CrossAssetBTCSignal, DailyCCI, EMABounce,
    ExitMicroTune, BCDExitTune, PanicSweepOpt,
)
from DevAntsa_Lab.live_trading.strategies.base import Signal
from DevAntsa_Lab.live_trading.config import STRATEGY_RISK_OVERRIDES

# ---------------------------------------------------------------------------
# Per-strategy Sharpe from v12 backtest (for risk budgeting)
# ---------------------------------------------------------------------------
STRATEGY_SHARPE = {
    "DailyCCI":            2.50,   # 100% WR, best risk-adjusted
    "ExitMicroTune":       2.16,   # Best bear
    "CrossAssetBTCSignal": 1.97,   # Best sideways
    "EhlersInstantTrend":  1.86,
    "VolumeWeightedTSMOM": 1.84,
    "BCDExitTune":         1.42,
    "DonchianModern":      1.35,
    "FundingMomentumLong": 1.32,
    "PanicSweepOpt":       1.17,
    "EMABounce":           0.95,
}


def build_strategies(fetcher=None):
    """Build fresh strategy instances with data_fetcher wired."""
    cross_asset = CrossAssetBTCSignal()
    funding_strat = FundingMomentumLong()
    if fetcher is not None:
        cross_asset.set_data_fetcher(fetcher)
        funding_strat.set_data_fetcher(fetcher)
    return [
        DonchianModern(), EhlersInstantTrend(), VolumeWeightedTSMOM(),
        funding_strat,
        cross_asset, DailyCCI(), EMABounce(),
        ExitMicroTune(), BCDExitTune(), PanicSweepOpt(),
    ]


# ---------------------------------------------------------------------------
# Technique 1: DD-Modulated Feedback Control
# ---------------------------------------------------------------------------
class DDModulatedBacktest(PortfolioBacktest):
    """Smooth DD feedback replaces hard kill switches.

    risk_scale = max(floor, 1 - (current_dd / dd_max)^power)

    At DD=0%: full risk (1.0x)
    At DD=-5%: ~75% risk (power=2, dd_max=0.10)
    At DD=-8%: ~36% risk
    At DD=-9.5%: ~10% risk
    """

    def __init__(self, fetcher, strategies, dd_max=0.10, power=2.0, floor=0.10):
        super().__init__(fetcher, strategies)
        self.dd_max = dd_max
        self.dd_power = power
        self.dd_floor = floor
        self._dd_modulation_events = 0

    def _dd_risk_scale(self) -> float:
        """Compute current DD-modulated risk multiplier."""
        if self.peak_equity <= 0:
            return 1.0
        current_dd = (self.equity - self.peak_equity) / self.peak_equity  # negative
        dd_depth = abs(current_dd)
        if dd_depth <= 0:
            return 1.0
        scale = max(self.dd_floor, 1.0 - (dd_depth / self.dd_max) ** self.dd_power)
        if scale < 0.95:
            self._dd_modulation_events += 1
        return scale

    def _effective_risk_pct(self, signal: Signal) -> float:
        """Override: apply DD modulation on top of base risk."""
        base = super()._effective_risk_pct(signal)
        return base * self._dd_risk_scale()


# ---------------------------------------------------------------------------
# Technique 2: Sharpe-Proportional Risk Budgeting
# ---------------------------------------------------------------------------
class SharpeRiskBudgetBacktest(PortfolioBacktest):
    """Allocate risk proportional to each strategy's standalone Sharpe.

    b_i = sharpe_i / sum(sharpe_j)
    scale_i = b_i * N  (so average scale = 1.0, preserving total risk budget)
    """

    def __init__(self, fetcher, strategies, sharpe_map=None):
        super().__init__(fetcher, strategies)
        sharpe_map = sharpe_map or STRATEGY_SHARPE
        total_sharpe = sum(sharpe_map.values())
        n = len(sharpe_map)
        # Scale factors: normalize so mean = 1.0
        self.sharpe_scales = {
            name: (s / total_sharpe) * n
            for name, s in sharpe_map.items()
        }

    def _effective_risk_pct(self, signal: Signal) -> float:
        """Override: scale risk by Sharpe budget instead of flat."""
        base_risk = signal.metadata.get(
            "risk_pct",
            STRATEGY_RISK_OVERRIDES.get(signal.strategy_name, 0.005)
        )
        # Apply Sharpe budget scale (replaces STRATEGY_RISK_SCALE)
        sharpe_scale = self.sharpe_scales.get(signal.strategy_name, 1.0)
        # Keep DailyCCI 2x and CrossAsset 0.65x from config as floors/caps
        config_scale = STRATEGY_RISK_SCALE.get(signal.strategy_name, 1.0)
        # Use the larger of Sharpe-budget or config scale (DailyCCI 2x should stay)
        effective_scale = max(sharpe_scale, config_scale)
        return base_risk * effective_scale * GLOBAL_RISK_SCALE


# ---------------------------------------------------------------------------
# Technique 3: DD-Modulated + Sharpe Budget Combined
# ---------------------------------------------------------------------------
class CombinedAcademicBacktest(PortfolioBacktest):
    """Combines DD feedback control + Sharpe risk budgeting."""

    def __init__(self, fetcher, strategies, dd_max=0.10, power=2.0, floor=0.10,
                 sharpe_map=None):
        super().__init__(fetcher, strategies)
        self.dd_max = dd_max
        self.dd_power = power
        self.dd_floor = floor
        self._dd_modulation_events = 0

        sharpe_map = sharpe_map or STRATEGY_SHARPE
        total_sharpe = sum(sharpe_map.values())
        n = len(sharpe_map)
        self.sharpe_scales = {
            name: (s / total_sharpe) * n
            for name, s in sharpe_map.items()
        }

    def _dd_risk_scale(self) -> float:
        if self.peak_equity <= 0:
            return 1.0
        current_dd = (self.equity - self.peak_equity) / self.peak_equity
        dd_depth = abs(current_dd)
        if dd_depth <= 0:
            return 1.0
        scale = max(self.dd_floor, 1.0 - (dd_depth / self.dd_max) ** self.dd_power)
        if scale < 0.95:
            self._dd_modulation_events += 1
        return scale

    def _effective_risk_pct(self, signal: Signal) -> float:
        base_risk = signal.metadata.get(
            "risk_pct",
            STRATEGY_RISK_OVERRIDES.get(signal.strategy_name, 0.005)
        )
        sharpe_scale = self.sharpe_scales.get(signal.strategy_name, 1.0)
        config_scale = STRATEGY_RISK_SCALE.get(signal.strategy_name, 1.0)
        effective_scale = max(sharpe_scale, config_scale)
        base = base_risk * effective_scale * GLOBAL_RISK_SCALE
        return base * self._dd_risk_scale()


# ---------------------------------------------------------------------------
# Half-Kelly Leverage Test
# ---------------------------------------------------------------------------
class KellyLeverageBacktest(PortfolioBacktest):
    """Test different Kelly fractions by scaling GLOBAL_RISK_SCALE."""

    def __init__(self, fetcher, strategies, kelly_scale=1.0):
        super().__init__(fetcher, strategies)
        self.kelly_global = kelly_scale

    def _effective_risk_pct(self, signal: Signal) -> float:
        base = super()._effective_risk_pct(signal)
        # Override the global scale ratio: kelly_global / baseline
        return base * (self.kelly_global / GLOBAL_RISK_SCALE)


# ---------------------------------------------------------------------------
# Run Sweep
# ---------------------------------------------------------------------------
def format_result(name: str, r: dict) -> str:
    return (
        f"  {name:42s} | S={r['sharpe']:5.2f} | "
        f"Ret={r['total_return_pct']:+8.1f}% | "
        f"DD={r['max_drawdown_pct']:6.2f}% | "
        f"Trades={r['n_trades']:4d} | "
        f"WR={r['win_rate']:5.1f}% | "
        f"PF={r['profit_factor']:5.2f}"
    )


def main():
    # Suppress noisy FundingMomentumLong logs
    logging.getLogger("DevAntsa_Lab.live_trading.strategies_v11").setLevel(logging.WARNING)

    logger.info("Loading data...")
    fetcher = load_data()

    results = {}

    # ── 0. BASELINE (v12 production) ─────────────────────────────────
    logger.info("=" * 70)
    logger.info("RUN 0: BASELINE v12 (DailyCCI 2x, GLOBAL=0.85)")
    bt = PortfolioBacktest(fetcher, build_strategies(fetcher))
    results["BASELINE v12"] = bt.run()
    logger.info(format_result("BASELINE v12", results["BASELINE v12"]))

    # ── 1. DD-MODULATED FEEDBACK CONTROL (best config) ───────────────
    logger.info("=" * 70)
    logger.info("RUN 1: DD-Mod power=2 dmax=10%%")
    bt = DDModulatedBacktest(fetcher, build_strategies(fetcher), dd_max=0.10, power=2.0, floor=0.10)
    results["DD-Mod p2 d10%"] = bt.run()
    results["DD-Mod p2 d10%"]["dd_mod_events"] = bt._dd_modulation_events
    logger.info(format_result("DD-Mod p2 d10%", results["DD-Mod p2 d10%"]))

    # ── 2. SHARPE-PROPORTIONAL RISK BUDGETING ────────────────────────
    logger.info("=" * 70)
    logger.info("RUN 2: Sharpe Risk Budget")
    bt = SharpeRiskBudgetBacktest(fetcher, build_strategies(fetcher))
    results["Sharpe Risk Budget"] = bt.run()
    logger.info(format_result("Sharpe Risk Budget", results["Sharpe Risk Budget"]))

    # ── 3. COMBINED (DD-Mod + Sharpe Budget) ─────────────────────────
    logger.info("=" * 70)
    logger.info("RUN 3: Combined DD-Mod + Sharpe Budget")
    bt = CombinedAcademicBacktest(fetcher, build_strategies(fetcher), dd_max=0.10, power=2.0)
    results["Combined DD+Sharpe"] = bt.run()
    results["Combined DD+Sharpe"]["dd_mod_events"] = bt._dd_modulation_events
    logger.info(format_result("Combined DD+Sharpe", results["Combined DD+Sharpe"]))

    # ── 4. KELLY: GLOBAL=1.00 (half-Kelly test) ─────────────────────
    logger.info("=" * 70)
    logger.info("RUN 4: Kelly GLOBAL=1.00")
    bt = KellyLeverageBacktest(fetcher, build_strategies(fetcher), kelly_scale=1.00)
    results["Kelly GLOBAL=1.00"] = bt.run()
    logger.info(format_result("Kelly GLOBAL=1.00", results["Kelly GLOBAL=1.00"]))

    # ── SUMMARY TABLE ────────────────────────────────────────────────
    print("\n" + "=" * 110)
    print("ACADEMIC OPTIMIZATION SWEEP — RESULTS")
    print("=" * 110)
    print(f"  {'Configuration':42s} | {'Sharpe':>5s} | {'Return':>9s} | {'Max DD':>7s} | {'Trades':>6s} | {'WR':>5s} | {'PF':>5s}")
    print("-" * 110)
    for name, r in results.items():
        print(format_result(name, r))
        if "dd_mod_events" in r:
            print(f"  {'':42s}   (DD modulation events: {r['dd_mod_events']})")
    print("=" * 110)

    # Kelly analysis
    base_sharpe = results["BASELINE v12"]["sharpe"]
    print(f"\n  Portfolio Sharpe: {base_sharpe:.2f}")
    print(f"  Implied full Kelly leverage: ~{base_sharpe**2 / 2:.2f}x")
    print(f"  Half-Kelly: ~{base_sharpe**2 / 4:.2f}x")
    print(f"  Current GLOBAL_RISK_SCALE: {GLOBAL_RISK_SCALE} (~{GLOBAL_RISK_SCALE / (base_sharpe**2 / 2):.1%} of full Kelly)")

    # Yearly P&L comparison for top configs
    print("\n--- Yearly P&L (Baseline vs Best) ---")
    baseline_yearly = results["BASELINE v12"].get("yearly_pnl", {})
    for year in sorted(baseline_yearly.keys()):
        line = f"  {year}: Baseline ${baseline_yearly[year]:+,.0f}"
        for name in ["Combined DD+Sharpe", "Full Academic Stack"]:
            if name in results:
                yr = results[name].get("yearly_pnl", {})
                if year in yr:
                    line += f" | {name} ${yr[year]:+,.0f}"
        print(line)


if __name__ == "__main__":
    main()
