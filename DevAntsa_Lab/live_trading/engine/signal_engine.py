"""
Signal Engine -- Portfolio v12 (10 strategies, 3 regimes)
=========================================================
Iterates all active strategies x assets and collects entry/exit signals.
Supports eligible_strategies filter for timeframe gating.

Portfolio v12:
    4 Bull LONG + 3 Sideways LONG + 3 Bear SHORT = 10 strategies
"""

from __future__ import annotations
from typing import List, Optional, Set
import logging
import time as _time
import pandas as pd

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal
# v12 strategies (3 regimes)
from DevAntsa_Lab.live_trading.strategies_v11 import (
    # Bull (4)
    DonchianModern,
    EhlersInstantTrend,
    VolumeWeightedTSMOM,
    FundingMomentumLong,
    # Sideways (3)
    CrossAssetBTCSignal,
    DailyCCI,
    EMABounce,
    # Bear (3)
    ExitMicroTune,
    BCDExitTune,
    PanicSweepOpt,
)
from DevAntsa_Lab.live_trading.config import (
    STRATEGY_ASSETS,
    CB49_V14_ENABLED,
    CB_S6_ENABLED,
    CB_S5_ENS_ENABLED,
    CB_S7_V2_ENABLED,
    CB97_V2_ENABLED,
    SMC_PULLBACK_V1_ENABLED,
    SMC_BULL_SOL_ENABLED,
    SMC_BEAR_ETH_ENABLED,
    SMC_BULL_BTC_ENABLED,
)

logger = logging.getLogger(__name__)


class SignalEngine:
    """
    Iterates all active strategies x assets and collects entry signals.
    """

    def __init__(self, data_fetcher) -> None:
        """
        Args:
            data_fetcher: Object with .get_ohlcv(symbol, interval, limit) -> pd.DataFrame
        """
        self.data_fetcher = data_fetcher

        # CrossAssetBTCSignal needs data_fetcher to fetch BTC OHLCV
        cross_asset = CrossAssetBTCSignal()
        cross_asset.set_data_fetcher(data_fetcher)

        # FundingMomentumLong needs data_fetcher to fetch Bybit funding rates
        funding_strat = FundingMomentumLong()
        funding_strat.set_data_fetcher(data_fetcher)

        self.strategies: List[StrategyBase] = [
            # Bull LONG (4)
            DonchianModern(),         # BTC-4h (WF 103%, S=1.35, +58.0%)
            # PAUSED 2026-11-24: EhlersInstantTrend(),     # SOL-4h (WF 71%, S=1.86, +203.9%)
            # PAUSED 2026-11-24: VolumeWeightedTSMOM(),    # SOL-4h (WF 93%, S=1.84, +232.0%)
            funding_strat,            # ETH-4h (WF 86%, S=1.32, +42.4%) -- ALT DATA
            # Sideways LONG (3)
            cross_asset,              # SOL-4h (WF 90.5%, S=1.97, +138.2%) -- NEW v12
            DailyCCI(),               # SOL-D  (S=1.38, +41.3%)
            EMABounce(),              # ETH-4h (WF 168%, S=0.95, +24.8%)
            # Bear SHORT (3)
            ExitMicroTune(),          # ETH-4h (S=1.22, +75.4%)
            BCDExitTune(),            # SOL-4h (quality-stratified exits)
            PanicSweepOpt(),          # BTC-4h (S=1.17, +45.8%)
        ]

        # ------------------------------------------------------------------
        # v15 strategy registration — gated by per-slot config flags.
        # When all v15 flags are False, this block is a no-op and v12
        # production behavior is bit-for-bit unchanged.
        # ------------------------------------------------------------------
        if CB_S5_ENS_ENABLED:
            from DevAntsa_Lab.live_trading.strategies_v15.cb_s5_ens_onchain import (
                CB_S5_ENS_BTC, CB_S5_ENS_ETH, CB_S5_ENS_SOL,
            )
            for cls in (CB_S5_ENS_BTC, CB_S5_ENS_ETH, CB_S5_ENS_SOL):
                inst = cls()
                inst.set_data_fetcher(data_fetcher)  # for BTC daily history
                self.strategies.append(inst)
            logger.info(
                "v15: CB-S5-ENS On-Chain Ensemble registered (BTC/ETH/SOL)"
            )

        if CB_S6_ENABLED:
            from DevAntsa_Lab.live_trading.strategies_v15.cb_s6_vol_spike import (
                CB_S6_BTC, CB_S6_ETH, CB_S6_SOL,
            )
            for cls in (CB_S6_BTC, CB_S6_ETH, CB_S6_SOL):
                inst = cls()
                inst.set_data_fetcher(data_fetcher)  # for BTC 4h history
                self.strategies.append(inst)
            logger.info(
                "v15: CB-S6 Vol-Spike Absorption registered (BTC/ETH/SOL)"
            )

        if CB49_V14_ENABLED:
            from DevAntsa_Lab.live_trading.strategies_v15.cb49_v14_recovery import (
                CB49_v14_BTC, CB49_v14_ETH, CB49_v14_SOL,
            )
            for cls in (CB49_v14_BTC, CB49_v14_ETH, CB49_v14_SOL):
                inst = cls()
                inst.set_data_fetcher(data_fetcher)
                self.strategies.append(inst)
            logger.info(
                "v15: CB49_v14 RegimeRiderPyramid registered (BTC/ETH/SOL, 2-unit pyramid, 50%% sizing)"
            )

        if CB_S7_V2_ENABLED:
            from DevAntsa_Lab.live_trading.strategies_v15.cb_s7_v2_funding import (
                CB_S7_v2_BTC, CB_S7_v2_ETH,
            )
            for cls in (CB_S7_v2_BTC, CB_S7_v2_ETH):
                inst = cls()
                inst.set_data_fetcher(data_fetcher)
                self.strategies.append(inst)
            logger.info(
                "v15: CB-S7-v2 Funding Persistence registered (BTC/ETH)"
            )

        if CB97_V2_ENABLED:
            from DevAntsa_Lab.live_trading.strategies_v15.cb97_v2_cascade import (
                CB97_v2_SOL,
            )
            inst = CB97_v2_SOL()
            inst.set_data_fetcher(data_fetcher)
            self.strategies.append(inst)
            logger.info(
                "v15: CB97-v2 Cross-Asset Cascade registered (ETH→SOL pair only)"
            )

        # ------------------------------------------------------------------
        # SMC Pullback Continuation v1 — three cells gated individually.
        # Master flag SMC_PULLBACK_V1_ENABLED must also be True for ANY
        # cell to register (belt-and-suspenders kill switch).
        # ------------------------------------------------------------------
        if SMC_PULLBACK_V1_ENABLED:
            from DevAntsa_Lab.live_trading.strategies_smc import (
                BullSOLPullbackV1, BearETHPullbackV1, BullBTCPullbackV1,
            )
            registered = []
            if SMC_BULL_SOL_ENABLED:
                inst = BullSOLPullbackV1()
                inst.set_data_fetcher(data_fetcher)
                self.strategies.append(inst)
                registered.append("BullSOLPullbackV1")
            if SMC_BEAR_ETH_ENABLED:
                inst = BearETHPullbackV1()
                inst.set_data_fetcher(data_fetcher)
                self.strategies.append(inst)
                registered.append("BearETHPullbackV1")
            if SMC_BULL_BTC_ENABLED:
                inst = BullBTCPullbackV1()
                inst.set_data_fetcher(data_fetcher)
                self.strategies.append(inst)
                registered.append("BullBTCPullbackV1")
            if registered:
                logger.info(
                    "SMC Pullback v1 registered: %s",
                    ", ".join(registered),
                )

    def collect_signals(
        self,
        eligible_strategies: Optional[Set[str]] = None,
    ) -> List[Signal]:
        """
        Scan strategies x assets for entry signals.
        Only evaluates strategies in eligible_strategies (if provided).
        Returns list of Signal objects (unresolved -- may contain conflicts).
        """
        pending: List[Signal] = []

        for strategy in self.strategies:
            if eligible_strategies is not None and strategy.name not in eligible_strategies:
                continue

            for asset in strategy.assets:
                try:
                    df = self.data_fetcher.get_ohlcv(asset, strategy.timeframe, limit=strategy.min_bars)
                    _time.sleep(0.15)  # Bybit rate limit: space out kline requests
                except Exception as exc:
                    logger.warning("Data fetch failed for %s %s (%s) — skipping", strategy.name, asset, exc)
                    continue
                if df is None or len(df) == 0:
                    continue

                strategy.compute_indicators(df)
                signal = strategy.check_entry(df)
                if signal is not None:
                    signal.asset = asset
                    pending.append(signal)

        return pending

    def collect_pyramid_signals(
        self,
        open_positions: list,
        eligible_strategies: Optional[Set[str]] = None,
    ) -> List[Signal]:
        """
        Iterate open positions whose strategies are eligible, call
        strategy.check_pyramid_add(df, position). Returns Signals tagged with
        metadata["pyramid_add"]=True; main_loop routes them to
        _execute_pyramid_add for additive entry.

        Default StrategyBase.check_pyramid_add returns None — only strategies
        that explicitly implement pyramiding (e.g. CB49_v14) emit signals here.
        """
        pyramid_signals: List[Signal] = []
        for position in open_positions:
            if eligible_strategies is not None and position.strategy_name not in eligible_strategies:
                continue
            strategy = self._get_strategy(position.strategy_name)
            if strategy is None:
                continue
            try:
                df = self.data_fetcher.get_ohlcv(position.asset, strategy.timeframe, limit=strategy.min_bars)
                _time.sleep(0.15)
            except Exception as exc:
                logger.warning("Data fetch failed for pyramid check %s %s (%s) — skipping",
                               position.strategy_name, position.asset, exc)
                continue
            if df is None or len(df) == 0:
                continue
            strategy.compute_indicators(df)
            sig = strategy.check_pyramid_add(df, position)
            if sig is not None:
                sig.asset = position.asset
                pyramid_signals.append(sig)
        return pyramid_signals

    def check_exits(
        self,
        open_positions: list,
        eligible_strategies: Optional[Set[str]] = None,
    ) -> List[ExitSignal]:
        """
        For each open position (whose strategy is eligible), check exit conditions.
        Also updates trailing stops in-place on positions.
        """
        exit_signals: List[ExitSignal] = []

        for position in open_positions:
            if eligible_strategies is not None and position.strategy_name not in eligible_strategies:
                continue

            strategy = self._get_strategy(position.strategy_name)
            if strategy is None:
                continue

            try:
                df = self.data_fetcher.get_ohlcv(position.asset, strategy.timeframe, limit=strategy.min_bars)
                _time.sleep(0.15)  # Bybit rate limit
            except Exception as exc:
                logger.warning("Data fetch failed for exit check %s %s (%s) — skipping", position.strategy_name, position.asset, exc)
                continue
            if df is None or len(df) == 0:
                continue

            strategy.compute_indicators(df)

            # Trailing stop update (before exit check)
            if strategy.has_trailing_stop:
                new_stop = strategy.calculate_trail(df, position)
                if new_stop is not None:
                    position.current_stop = new_stop

            # Exit check
            exit_sig = strategy.check_exit(df, position)
            if exit_sig is not None:
                exit_signals.append(exit_sig)

        return exit_signals

    def _get_strategy(self, name: str) -> Optional[StrategyBase]:
        for s in self.strategies:
            if s.name == name:
                return s
        return None
