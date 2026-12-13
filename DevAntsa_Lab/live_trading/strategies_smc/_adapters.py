"""
StrategyBase adapters for SMC Pullback Continuation v1.

The R&D engine in smc_pullback_strategy.py implements the detection
algorithm with its own ad-hoc API (evaluate(df_4h, df_1h, df_btc_4h)).
These adapters wrap the engine in the StrategyBase interface that
main_loop.signal_engine expects.

Each adapter:
  - inherits StrategyBase (so signal_engine can pick it up)
  - normalizes DataFrame index (Bybit RangeIndex -> DatetimeIndex,
    same fix used for v15 strategies)
  - fetches 1h bars on-demand (for the MSS trigger)
  - fetches BTC 4h bars on-demand for alts (confluence filter)
  - translates SMCPullbackSignal -> Signal
  - handles STOP / TARGET (2R) / MAX_HOLD exits
  - moves stop to BE at +1R
  - 24h cooldown after exit (matches CB-S6 pattern)

Public deploy targets:
  BullSOLPullbackV1 -- regime="bull",     direction="LONG",  asset=SOL
  BearETHPullbackV1 -- regime="bear",     direction="SHORT", asset=ETH
  BullBTCPullbackV1 -- regime="bull",     direction="LONG",  asset=BTC

All gated by per-cell config flags (default OFF).
"""
from __future__ import annotations
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from DevAntsa_Lab.live_trading.strategies.base import StrategyBase, Signal, ExitSignal, calculate_atr
from DevAntsa_Lab.live_trading.strategies_v15._helpers import ensure_datetime_index, fetch_ohlcv_with_dt_index
from DevAntsa_Lab.live_trading.strategies_smc.smc_pullback_strategy import SMCPullbackStrategy

logger = logging.getLogger(__name__)


class _SMCPullbackBase(StrategyBase):
    """
    Shared adapter logic. Subclasses set per-cell config (asset/direction/threshold/risk).
    """

    # StrategyBase contract
    timeframe = "240"           # 4h base timeframe; 1h fetched internally
    min_bars = 250              # need ~210 4h bars for SMA200 + buffer
    has_trailing_stop = True
    has_target_exit = True      # we DO check 2R target in check_exit

    # Stop params (engine sets actual stop; these are placeholders for StrategyBase)
    stop_atr_mult = 2.0
    trail_atr_mult = 0.0        # we don't ATR-trail; we BE-trail at +1R

    # Per-cell config (subclasses override)
    DIRECTION_RAW: str = "bull"   # 'bull' | 'bear' (engine vocabulary)
    ASSET_BASE: str = "SOL"       # 'BTC' | 'ETH' | 'SOL'
    USES_BTC_CONFLUENCE: bool = True
    RUBRIC_THRESHOLD: int = 5
    RISK_PCT: float = 0.0035

    # Behavioral params
    MAX_HOLD_4H: int = 9          # 36 1h bars / 4 = 9 4h bars
    COOLDOWN_4H: int = 6          # 24h cooldown per asset
    BE_R: float = 1.0             # move stop to BE at +1R

    def __init__(self) -> None:
        super().__init__()
        self._data_fetcher = None
        self._cooldown_until: Dict[str, datetime] = {}

        # Instantiate the underlying engine and override its class-level config
        # via instance attrs (so multiple cells can coexist without touching
        # SMCPullbackStrategy's class state).
        self._engine = SMCPullbackStrategy(risk_pct_per_trade=self.RISK_PCT)
        self._engine.DIRECTION = self.DIRECTION_RAW
        self._engine.ASSET = self.ASSET_BASE
        self._engine.RUBRIC_THRESHOLD = self.RUBRIC_THRESHOLD
        self._engine.USES_BTC_CONFLUENCE = self.USES_BTC_CONFLUENCE

    def set_data_fetcher(self, data_fetcher) -> None:
        self._data_fetcher = data_fetcher

    # -- Indicators -----------------------------------------------------------
    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize index to tz-aware DatetimeIndex and add ATR for trail/exit.
        The engine computes its own internal indicators on top.
        """
        if not isinstance(df.index, pd.DatetimeIndex):
            converted = ensure_datetime_index(df, source_name=f"{self.name}-{self.assets[0]}")
            df.index = converted.index
            if "Timestamp" in df.columns:
                df.drop(columns=["Timestamp"], inplace=True)
        elif df.index.tz is None:
            df.index = df.index.tz_localize("UTC")

        self.compute_common_indicators(df)
        if "ATR" not in df.columns:
            df["ATR"] = calculate_atr(df, 14)
        return df

    # -- Entry ----------------------------------------------------------------
    def check_entry(self, df: pd.DataFrame) -> Optional[Signal]:
        if self._data_fetcher is None:
            logger.warning("%s: no data_fetcher set; cannot fetch 1h/BTC", self.name)
            return None
        if len(df) < self.min_bars - 5:
            return None

        asset = self.assets[0]
        now = self._get_now_from_df(df)
        if self._is_in_cooldown(asset, now):
            return None

        # Fetch 1h bars for MSS trigger (limit=200 → ~8 days of 1h bars, plenty
        # to cover the 12h zone-end window).
        df_1h = fetch_ohlcv_with_dt_index(self._data_fetcher, asset, "60", limit=200)
        if df_1h is None or len(df_1h) < 30:
            logger.debug("%s: 1h fetch insufficient for MSS check", self.name)
            return None

        # Fetch BTC 4h for confluence (alts only)
        df_btc_4h = None
        if self.USES_BTC_CONFLUENCE:
            df_btc_4h = fetch_ohlcv_with_dt_index(self._data_fetcher, "BTCUSDT", "240", limit=300)
            if df_btc_4h is None or len(df_btc_4h) < 50:
                logger.debug("%s: BTC 4h fetch insufficient for confluence — skipping", self.name)
                return None

        try:
            sig = self._engine.evaluate(df, df_1h, df_btc_4h)
        except Exception as exc:
            logger.warning("%s engine.evaluate raised: %s — emitting no signal", self.name, exc)
            return None

        if sig is None:
            return None

        # Translate SMCPullbackSignal -> Signal
        sig_direction = "LONG" if sig.direction == "bull" else "SHORT"
        if sig_direction != self.direction:
            logger.warning(
                "%s: engine returned %s but cell direction is %s — dropping",
                self.name, sig_direction, self.direction,
            )
            return None

        stop_dist = abs(sig.entry_price - sig.stop_price)
        if stop_dist <= 0:
            return None

        return Signal(
            strategy_name=self.name,
            regime=self.regime,
            direction=self.direction,
            asset="",  # signal_engine fills this
            entry_price=float(sig.entry_price),
            stop_price=float(sig.stop_price),
            stop_distance_pct=stop_dist / float(sig.entry_price),
            metadata={
                "risk_pct": self.RISK_PCT,
                "initial_stop_dist": stop_dist,
                "target_price": float(sig.target_price),
                "rubric_score": int(sig.rubric_score),
                "entry_ts": str(sig.entry_ts),
                "tracked_extreme": float(sig.entry_price),
            },
        )

    # -- Exit -----------------------------------------------------------------
    def check_exit(self, df: pd.DataFrame, position) -> Optional[ExitSignal]:
        last = df.iloc[-1]
        high = float(last["High"])
        low = float(last["Low"])
        target = position.metadata.get("target_price")

        if position.direction == "LONG":
            if low <= position.current_stop:
                return ExitSignal(self.name, position.asset, "STOP")
            if target is not None and high >= float(target):
                return ExitSignal(self.name, position.asset, "TARGET")
        else:  # SHORT
            if high >= position.current_stop:
                return ExitSignal(self.name, position.asset, "STOP")
            if target is not None and low <= float(target):
                return ExitSignal(self.name, position.asset, "TARGET")

        if position.bars_held >= self.MAX_HOLD_4H:
            return ExitSignal(self.name, position.asset, "MAX_HOLD")

        return None

    # -- Trail (BE move at +1R, no ATR trail) ---------------------------------
    def calculate_trail(self, df: pd.DataFrame, position) -> Optional[float]:
        last = df.iloc[-1]
        price = float(last["Close"])
        initial_risk = position.metadata.get("initial_stop_dist", 0.0)
        if initial_risk <= 0:
            return None

        if position.direction == "LONG":
            r_mult = (price - position.entry_price) / initial_risk
            if r_mult >= self.BE_R and position.current_stop < position.entry_price:
                return float(position.entry_price)
        else:  # SHORT
            r_mult = (position.entry_price - price) / initial_risk
            if r_mult >= self.BE_R and position.current_stop > position.entry_price:
                return float(position.entry_price)
        return None

    # -- Lifecycle ------------------------------------------------------------
    def on_position_closed(self, asset: str, exit_time) -> None:
        if exit_time is None:
            exit_time = datetime.now(timezone.utc)
        elif isinstance(exit_time, pd.Timestamp):
            exit_time = exit_time.to_pydatetime()
        if exit_time.tzinfo is None:
            exit_time = exit_time.replace(tzinfo=timezone.utc)
        cooldown_hours = self.COOLDOWN_4H * 4
        self._cooldown_until[asset] = exit_time + timedelta(hours=cooldown_hours)

    def _is_in_cooldown(self, asset: str, now: datetime) -> bool:
        deadline = self._cooldown_until.get(asset)
        return deadline is not None and now < deadline

    @staticmethod
    def _get_now_from_df(df: pd.DataFrame) -> datetime:
        ts = df.index[-1]
        if isinstance(ts, pd.Timestamp):
            if ts.tzinfo is None:
                ts = ts.tz_localize("UTC")
            return ts.to_pydatetime()
        return datetime.now(timezone.utc)


# -------------------------------------------------------------------------
# Public deploy targets — one StrategyBase subclass per cell.
# Risk-pct is read from config at __init__ time so phase ramps update via
# config edit + restart, not code change.
# -------------------------------------------------------------------------

class BullSOLPullbackV1(_SMCPullbackBase):
    name = "BullSOLPullbackV1"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["SOLUSDT"]

    DIRECTION_RAW = "bull"
    ASSET_BASE = "SOL"
    USES_BTC_CONFLUENCE = True

    def __init__(self) -> None:
        # Read config at instantiation time (allows phase-ramp via config edit)
        from DevAntsa_Lab.live_trading.config import (
            SMC_BULL_SOL_RISK_PCT, SMC_BULL_SOL_RUBRIC_THRESHOLD,
        )
        self.RISK_PCT = SMC_BULL_SOL_RISK_PCT
        self.RUBRIC_THRESHOLD = SMC_BULL_SOL_RUBRIC_THRESHOLD
        super().__init__()


class BearETHPullbackV1(_SMCPullbackBase):
    name = "BearETHPullbackV1"
    regime = "bear"
    direction = "SHORT"
    assets: List[str] = ["ETHUSDT"]

    DIRECTION_RAW = "bear"
    ASSET_BASE = "ETH"
    USES_BTC_CONFLUENCE = False  # bear cell uses 7-component (no BTC_conf)

    def __init__(self) -> None:
        from DevAntsa_Lab.live_trading.config import (
            SMC_BEAR_ETH_RISK_PCT, SMC_BEAR_ETH_RUBRIC_THRESHOLD,
        )
        self.RISK_PCT = SMC_BEAR_ETH_RISK_PCT
        self.RUBRIC_THRESHOLD = SMC_BEAR_ETH_RUBRIC_THRESHOLD
        super().__init__()


class BullBTCPullbackV1(_SMCPullbackBase):
    name = "BullBTCPullbackV1"
    regime = "bull"
    direction = "LONG"
    assets: List[str] = ["BTCUSDT"]

    DIRECTION_RAW = "bull"
    ASSET_BASE = "BTC"
    USES_BTC_CONFLUENCE = False  # BTC vs itself = N/A

    def __init__(self) -> None:
        from DevAntsa_Lab.live_trading.config import (
            SMC_BULL_BTC_RISK_PCT, SMC_BULL_BTC_RUBRIC_THRESHOLD,
        )
        self.RISK_PCT = SMC_BULL_BTC_RISK_PCT
        self.RUBRIC_THRESHOLD = SMC_BULL_BTC_RUBRIC_THRESHOLD
        super().__init__()
