"""
Stage 0 Equivalence Test Runner -- Portfolio v10
=================================================
Loads historical CSVs (5yr full data), creates all 15 v10 strategy instances,
and runs the HistoricalTestLoop to produce a TestReport.

Portfolio v10 strategies:
    Bull LONG:  SteepeningSlopeBreakout (SOL-4h), DualROCAlignment (BTC-1h),
                DirectionalIgnition (BTC-4h), ATRExpansionBreakout (BTC-4h),
                DIBreakoutPyramid (BTC-4h), TripleMomentum (SOL-4h)
    Bear SHORT: StructuralFade (ETH-4h), BearishLowerHigh (ETH-4h),
                AccelBreakdown (ETH-4h), EMARejectionADX (ETH-4h),
                MFIDistribution (ETH-4h), PanicAcceleration (BTC-4h),
                ExpansionBreakdown (BTC-4h), WorseningMomentum (SOL-4h),
                ExpandingBodyBear (SOL-4h)

Usage:
    cd C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents
    python -m DevAntsa_Lab.live_trading.tests.run_equivalence
"""

from __future__ import annotations
import logging
import os
import sys

from DevAntsa_Lab.live_trading.tests.test_equivalence import (
    CSVDataFetcher,
    HistoricalTestLoop,
)
# Bull (6)
from DevAntsa_Lab.live_trading.strategies.bull_steepening_slope import SteepeningSlopeBreakout
from DevAntsa_Lab.live_trading.strategies.bull_dual_roc import DualROCAlignment
from DevAntsa_Lab.live_trading.strategies.bull_directional_ignition import DirectionalIgnition
from DevAntsa_Lab.live_trading.strategies.bull_atr_expansion import ATRExpansionBreakout
from DevAntsa_Lab.live_trading.strategies.bull_di_breakout import DIBreakoutPyramid
from DevAntsa_Lab.live_trading.strategies.bull_triple_momentum import TripleMomentum
# Bear (9)
from DevAntsa_Lab.live_trading.strategies.bear_structural_fade import StructuralFade
from DevAntsa_Lab.live_trading.strategies.bear_bearish_lower_high import BearishLowerHigh
from DevAntsa_Lab.live_trading.strategies.bear_accel_breakdown import AccelBreakdown
from DevAntsa_Lab.live_trading.strategies.bear_ema_rejection import EMARejectionADX
from DevAntsa_Lab.live_trading.strategies.bear_mfi_distribution import MFIDistribution
from DevAntsa_Lab.live_trading.strategies.bear_panic_acceleration import PanicAcceleration
from DevAntsa_Lab.live_trading.strategies.bear_expansion_breakdown import ExpansionBreakdown
from DevAntsa_Lab.live_trading.strategies.bear_worsening_momentum import WorseningMomentum
from DevAntsa_Lab.live_trading.strategies.bear_expanding_body import ExpandingBodyBear
from DevAntsa_Lab.live_trading.engine.position_manager import PositionManager
from DevAntsa_Lab.live_trading.engine.conflict_resolver import ConflictResolver


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger("run_equivalence")

    # -- Locate CSV data files ------------------------------------------------
    # 5yr full data: 2021-01-01 to 2026-02-17, BTC/ETH/SOL in 1h and 4h
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.abspath(os.path.join(base_dir, "..", "..", ".."))
    data_root = os.path.join(
        project_root, "DevAntsa_Lab", "RBI_Agents", "RBI_FullData", "rbi_full_data"
    )

    # CSV mapping: (symbol_used_by_strategy, interval_str) -> csv_path
    # v10 uses BTC/ETH/SOL in both 1h and 4h
    csv_paths = {
        # 1h data (DualROCAlignment only)
        ("BTCUSDT", "60"):  os.path.join(data_root, "BTC-USD-1h.csv"),
        ("ETHUSDT", "60"):  os.path.join(data_root, "ETH-USD-1h.csv"),
        ("SOLUSDT", "60"):  os.path.join(data_root, "SOL-USD-1h.csv"),
        # 4h data (14 out of 15 strategies)
        ("BTCUSDT", "240"): os.path.join(data_root, "BTC-USD-4h.csv"),
        ("SOLUSDT", "240"): os.path.join(data_root, "SOL-USD-4h.csv"),
        ("ETHUSDT", "240"): os.path.join(data_root, "ETH-USD-4h.csv"),
    }

    # -- Validate all CSVs exist ----------------------------------------------
    missing = []
    for key, path in csv_paths.items():
        if not os.path.exists(path):
            missing.append(f"  {key}: {path}")
    if missing:
        logger.error("Missing CSV files:\n%s", "\n".join(missing))
        sys.exit(1)

    logger.info("All CSV files found. Loading...")

    # =========================================================================
    # SINGLE RUN: All 15 v10 strategies (no CSV key conflicts)
    # =========================================================================
    logger.info("=" * 70)
    logger.info("Portfolio v10 Equivalence Test: 6 Bull + 9 Bear (15 strategies)")
    logger.info("=" * 70)

    fetcher = CSVDataFetcher(csv_paths)
    strategies = [
        # Bull LONG (6)
        SteepeningSlopeBreakout(),   # SOL-4h  (5yr: +34.8%, S=1.48)
        DualROCAlignment(),          # BTC-1h  (5yr: +61.6%, S=1.21)
        DirectionalIgnition(),       # BTC-4h  (5yr: +17.0%, S=1.23)
        ATRExpansionBreakout(),      # BTC-4h  (5yr: +35.2%, S=1.22)
        DIBreakoutPyramid(),         # BTC-4h  (5yr: +82.1%, S=1.23)
        TripleMomentum(),            # SOL-4h  (5yr: +7.8%,  S=1.14)
        # Bear SHORT (9)
        StructuralFade(),            # ETH-4h  (5yr: +18.7%, S=1.46)
        BearishLowerHigh(),          # ETH-4h  (5yr: +56.7%, S=1.44)
        AccelBreakdown(),            # ETH-4h  (5yr: +69.5%, S=1.35)
        EMARejectionADX(),           # ETH-4h  (5yr: +13.6%, S=1.21)
        MFIDistribution(),           # ETH-4h  (5yr: +40.4%, S=1.12)
        PanicAcceleration(),         # BTC-4h  (5yr: +26.6%, S=1.19)
        ExpansionBreakdown(),        # BTC-4h  (5yr: +15.4%, S=0.79)
        WorseningMomentum(),         # SOL-4h  (5yr: +51.2%, S=1.13)
        ExpandingBodyBear(),         # SOL-4h  (5yr: +18.4%, S=1.065)
    ]

    pm = PositionManager()
    cr = ConflictResolver()
    loop = HistoricalTestLoop(fetcher, strategies, pm, cr)

    # Tick at 1h (smallest timeframe in portfolio).
    # 4h strategies are gated by HistoricalTestLoop._get_eligible() and only
    # fire when epoch % 14400 == 0.
    report = loop.run(tick_interval_hours=1)
    print(report.summary())

    # =========================================================================
    # Verdict
    # =========================================================================
    total_violations = len(report.violations)
    total_trades = len(report.trades)
    print("\n" + "=" * 70)
    print("PORTFOLIO v10 EQUIVALENCE TEST RESULTS")
    print("=" * 70)
    print(f"Strategies tested: {len(strategies)}")
    print(f"Total trades: {total_trades}")
    print(f"Total violations: {total_violations}")
    print(f"OVERALL: {'PASS' if total_violations == 0 else 'FAIL'}")
    print("=" * 70)


if __name__ == "__main__":
    main()
