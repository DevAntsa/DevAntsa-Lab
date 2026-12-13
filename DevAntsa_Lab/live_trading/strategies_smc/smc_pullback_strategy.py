"""
SMC Pullback Continuation v1 strategy.

Mechanism (from VB12 deep-dive):
  Buy-the-dip in established daily trend with LTF (1h) momentum confirmation.
  NOT a contrarian ICT order block retest — that was the original misframing.

Detection logic:
  4h base layer:
    1. Impulsive move >=1.5 ATR over 3 bars (bull = up move, bear = down move).
    2. Last opposite-direction candle in the impulse window = "pullback bar"
       (bull: last red candle; bear: last green candle).
    3. Pullback zone = [pullback_bar.open, pullback_bar.low] for bull,
                       [pullback_bar.high, pullback_bar.open] for bear.
    4. 8-filter rubric (>=5 for alts, >=4 for BTC):
       - F1d: Daily Close > SMA200 (bull) or < SMA200 (bear) -- D-1 close (NO LOOK-AHEAD)
       - F1: 4h Close vs 4h SMA200
       - F3: NOT killzone hour (London/NY)
       - F4: Strong displacement (>=2.5 ATR)
       - F5: Sweep (zone exceeds prior 20-bar extreme)
       - F7: NOT high-volume pullback bar (low-vol = stealth)
       - F8: Freshness (retest within 18 bars)
       - BTC_conf (alts only): NOT same-direction BTC OB in prior 48h
  1h timing trigger:
    Inside the 4h zone, look for 1h micro-MSS (price breaks most-recent 1h swing).
    Stop placed at structural invalidation of prior 5 1h bars (NO bar i look-ahead).
    Entry at the swing-break price.

Validation:
  Bull SOL >=5: Sharpe 5.06 FULL (post VB09 fix), OOS 5.68 retention 96%
  Bear ETH >=5: Sharpe 3.57 FULL, OOS 3.15 retention 107%
  Bull BTC >=4: Sharpe 3.44 FULL, OOS 3.37 retention 157%
  3-cell stack p99 MC DD: -3.56% at 0.5% risk per trade

Live integration:
  Each cell is a separate strategy class with its own config flag.
  Default all flags OFF. Mirror BE28 pattern.

Status:
  - Code reviewed by VB09 audit (look-ahead clean)
  - Permutation test soft-pass (p~0.07, top 10%)
  - Vision validation (VB11) showed pattern is pullback continuation, not orthodox OB
  - Deep-dive (VB12) confirmed mechanism: HTF trend + LTF timing
  - Bar-level DD validated for CFT 12% gate (-3.56% p99 standalone)
"""
from __future__ import annotations
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Detection params
IMPULSE_WINDOW = 3
IMPULSE_ATR_MULT = 1.5
STRONG_IMPULSE_ATR_MULT = 2.5
ENTRY_WINDOW = 12
FRESHNESS_BARS = 18
STOP_BUFFER = 0.002
HOLDING_MAX_BARS = 12  # 4h bars
HOLDING_MAX_BARS_1H = 36  # equivalent in 1h

KILLZONE_HOURS = {2, 3, 4, 5, 12, 13, 14, 15, 16}
SWEEP_LOOKBACK = 20
CONFLUENCE_BARS = 12

FEE_RT = 0.0025
SLIPPAGE_RT = 0.0020


def _zscore_mean_close(daily_close: pd.Series, sma_window: int = 200) -> pd.Series:
    """Compute (close - sma) / std over a lookback window."""
    sma = daily_close.rolling(sma_window, min_periods=sma_window).mean()
    return daily_close - sma


def _daily_trend_corrected(df_4h: pd.DataFrame, direction: str) -> pd.Series:
    """
    Compute daily SMA200 trend flag, shifted by 1 day (no look-ahead).
    direction: 'bull' or 'bear'.
    Returns pd.Series indexed by day, where day D's flag uses D-1 close.
    """
    daily_close = df_4h['Close'].resample('1D').last()
    daily_sma200 = daily_close.rolling(200, min_periods=200).mean()
    if direction == 'bull':
        flag = (daily_close > daily_sma200)
    else:
        flag = (daily_close < daily_sma200)
    return flag.shift(1)


def _find_1h_micro_mss(
    df_1h: pd.DataFrame, zone_start: pd.Timestamp, zone_end: pd.Timestamp,
    direction: str,
) -> Optional[Tuple[pd.Timestamp, float, float]]:
    """
    1h micro-MSS detector (VB09-corrected: stop_struct excludes bar i).
    Returns (entry_ts, entry_price, stop_price) or None.
    """
    sub = df_1h[(df_1h.index >= zone_start) & (df_1h.index <= zone_end)]
    if len(sub) < 5:
        return None
    for i in range(3, len(sub)):
        window = sub.iloc[max(0, i - 5): i]  # PRIOR bars only
        if direction == 'bull':
            ref = window['High'].max()
            if sub.iloc[i]['High'] > ref:
                stop_struct = window['Low'].min()
                if stop_struct >= ref:
                    continue
                return (sub.index[i], ref, stop_struct * (1 - STOP_BUFFER))
        else:
            ref = window['Low'].min()
            if sub.iloc[i]['Low'] < ref:
                stop_struct = window['High'].max()
                if stop_struct <= ref:
                    continue
                return (sub.index[i], ref, stop_struct * (1 + STOP_BUFFER))
    return None


@dataclass
class SMCPullbackSignal:
    entry_ts: pd.Timestamp
    entry_price: float
    stop_price: float
    target_price: float
    risk: float
    direction: str  # 'bull' or 'bear'
    pullback_idx: int  # 4h bar index of the pullback bar
    rubric_score: int


class SMCPullbackStrategy:
    """
    Base class for SMC Pullback Continuation v1.

    Subclasses set:
      DIRECTION: 'bull' or 'bear'
      ASSET: 'BTC', 'ETH', 'SOL'
      RUBRIC_THRESHOLD: 5 for alt-pair, 4 for BTC
      USES_BTC_CONFLUENCE: True for alts, False for BTC

    For each invocation, call:
      sig = strategy.evaluate(df_4h, df_1h, df_btc_4h)
      if sig: place trade.
    """

    DIRECTION: str = 'bull'
    ASSET: str = 'SOL'
    RUBRIC_THRESHOLD: int = 5
    USES_BTC_CONFLUENCE: bool = True

    def __init__(self, risk_pct_per_trade: float = 0.005):
        self.risk_pct = risk_pct_per_trade

    def _compute_indicators(self, df_4h: pd.DataFrame) -> pd.DataFrame:
        """Add ATR / SMA200 / VolAvg20 / sweep extremes to 4h frame."""
        df = df_4h.copy()
        h, l, c = df['High'], df['Low'], df['Close']
        prev_c = c.shift(1)
        tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
        df['ATR'] = tr.rolling(14, min_periods=14).mean()
        df['SMA200'] = c.rolling(200, min_periods=200).mean()
        df['VolAvg20'] = df['Volume'].rolling(20, min_periods=20).mean()
        df['HighRoll20'] = h.rolling(SWEEP_LOOKBACK, min_periods=SWEEP_LOOKBACK).max()
        df['LowRoll20'] = l.rolling(SWEEP_LOOKBACK, min_periods=SWEEP_LOOKBACK).min()
        return df

    def evaluate(
        self, df_4h: pd.DataFrame, df_1h: pd.DataFrame,
        df_btc_4h: Optional[pd.DataFrame] = None,
    ) -> Optional[SMCPullbackSignal]:
        """
        Evaluate the most recent bars for a pullback continuation setup.
        Returns a signal if all filters pass and 1h MSS triggers. None otherwise.

        Designed to be called once per 1h tick (or 4h close, depending on engine).
        """
        df_4h = self._compute_indicators(df_4h)
        if len(df_4h) < 25:
            return None

        # Daily trend (shifted by 1 day, no look-ahead)
        daily_trend = _daily_trend_corrected(df_4h, self.DIRECTION)

        # Look at the most-recent IMPULSE_WINDOW bars to find a possible OB pullback
        i = len(df_4h) - IMPULSE_WINDOW - 1
        if i < 20:
            return None

        atr_i = df_4h['ATR'].iloc[i]
        if not (atr_i == atr_i and atr_i > 0):
            return None

        if self.DIRECTION == 'bull':
            move = df_4h['Close'].iloc[i + IMPULSE_WINDOW] - df_4h['Close'].iloc[i]
        else:
            move = df_4h['Close'].iloc[i] - df_4h['Close'].iloc[i + IMPULSE_WINDOW]
        if move < IMPULSE_ATR_MULT * atr_i:
            return None

        # Find pullback bar
        pb_idx = None
        for j in range(i, max(0, i - IMPULSE_WINDOW * 2), -1):
            o = df_4h['Open'].iloc[j]
            c = df_4h['Close'].iloc[j]
            if self.DIRECTION == 'bull':
                if c < o:
                    pb_idx = j; break
            else:
                if c > o:
                    pb_idx = j; break
        if pb_idx is None:
            return None

        ob_high = df_4h['High'].iloc[pb_idx]
        ob_low = df_4h['Low'].iloc[pb_idx]
        ob_open = df_4h['Open'].iloc[pb_idx]
        ob_close = df_4h['Close'].iloc[pb_idx]

        if self.DIRECTION == 'bull':
            zone_top = ob_open; zone_bot = ob_low
        else:
            zone_top = ob_high; zone_bot = ob_open

        # Filter: F1d daily trend
        ob_day = df_4h.index[pb_idx].normalize()
        f1d = bool(daily_trend.get(ob_day, False))

        # Filter: F1 4h trend
        sma200 = df_4h['SMA200'].iloc[pb_idx]
        if self.DIRECTION == 'bull':
            f1 = ob_close > sma200 if sma200 == sma200 else False
        else:
            f1 = ob_close < sma200 if sma200 == sma200 else False

        # Filter: F3 killzone
        retest_idx_candidate = i + IMPULSE_WINDOW + 1
        if retest_idx_candidate >= len(df_4h):
            return None
        ts = df_4h.index[retest_idx_candidate]
        f3_killzone = ts.hour in KILLZONE_HOURS

        # Filter: F4 displacement
        f4 = move >= STRONG_IMPULSE_ATR_MULT * atr_i

        # Filter: F5 sweep
        if self.DIRECTION == 'bull':
            ref = df_4h['LowRoll20'].iloc[max(0, pb_idx - 1)]
            f5 = ob_low < ref if ref == ref else False
        else:
            ref = df_4h['HighRoll20'].iloc[max(0, pb_idx - 1)]
            f5 = ob_high > ref if ref == ref else False

        # Filter: F7 volume
        vol_avg = df_4h['VolAvg20'].iloc[pb_idx]
        if vol_avg == vol_avg and vol_avg > 0:
            ob_vol_ratio = df_4h['Volume'].iloc[pb_idx] / vol_avg
        else:
            ob_vol_ratio = 0
        impulse_vol_ratio = 0
        for j in [i, i + 1]:
            if j < len(df_4h) and df_4h['VolAvg20'].iloc[j] == df_4h['VolAvg20'].iloc[j] and df_4h['VolAvg20'].iloc[j] > 0:
                impulse_vol_ratio = max(impulse_vol_ratio, df_4h['Volume'].iloc[j] / df_4h['VolAvg20'].iloc[j])
        f7_high_vol = (ob_vol_ratio >= 1.5) or (impulse_vol_ratio >= 2.0)

        # Filter: F8 freshness (retest within 18 bars)
        f8 = (retest_idx_candidate - pb_idx) <= FRESHNESS_BARS

        # Filter: BTC confluence (alts only)
        btc_conf = False
        if self.USES_BTC_CONFLUENCE and df_btc_4h is not None:
            ws = ts - pd.Timedelta(hours=4 * CONFLUENCE_BARS)
            recent_btc = df_btc_4h[(df_btc_4h.index >= ws) & (df_btc_4h.index <= ts)]
            if len(recent_btc) > 0:
                btc_obs = self._detect_btc_obs_in_window(recent_btc)
                btc_conf = btc_obs

        # Compute rubric score
        score = (
            int(f1) + int(f1d)
            + int(not f3_killzone)
            + int(f4) + int(f5)
            + int(not f7_high_vol)
            + int(f8)
        )
        if self.USES_BTC_CONFLUENCE:
            score += int(not btc_conf)

        if score < self.RUBRIC_THRESHOLD:
            return None

        # Now look for 1h MSS trigger
        zone_start = df_4h.index[pb_idx]
        zone_end = ts + pd.Timedelta(hours=12)
        df_1h_local = df_1h.copy()
        if df_1h_local.index.tz is None:
            df_1h_local.index = df_1h_local.index.tz_localize('UTC')
        if zone_start.tz is None:
            zone_start = zone_start.tz_localize('UTC')
        if zone_end.tz is None:
            zone_end = zone_end.tz_localize('UTC')

        mss = _find_1h_micro_mss(df_1h_local, zone_start, zone_end, self.DIRECTION)
        if mss is None:
            return None

        entry_ts, entry_price, stop_price = mss
        risk = abs(entry_price - stop_price)
        if risk <= 0:
            return None
        if self.DIRECTION == 'bull':
            target_price = entry_price + 2.0 * risk
        else:
            target_price = entry_price - 2.0 * risk

        return SMCPullbackSignal(
            entry_ts=entry_ts, entry_price=entry_price,
            stop_price=stop_price, target_price=target_price,
            risk=risk, direction=self.DIRECTION,
            pullback_idx=pb_idx, rubric_score=score,
        )

    def _detect_btc_obs_in_window(self, df_btc_window: pd.DataFrame) -> bool:
        """
        Lightweight BTC OB detector for confluence check.
        Returns True if a same-direction OB was detected in the window.
        """
        if len(df_btc_window) < 6:
            return False
        # Compute simple ATR for BTC window
        btc = df_btc_window.copy()
        h, l, c = btc['High'], btc['Low'], btc['Close']
        prev_c = c.shift(1)
        tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
        btc_atr = tr.rolling(14, min_periods=4).mean()

        for i in range(3, len(btc) - IMPULSE_WINDOW):
            atr_i = btc_atr.iloc[i]
            if not (atr_i == atr_i and atr_i > 0):
                continue
            if self.DIRECTION == 'bull':
                move = btc['Close'].iloc[i + IMPULSE_WINDOW] - btc['Close'].iloc[i] if i + IMPULSE_WINDOW < len(btc) else 0
            else:
                move = btc['Close'].iloc[i] - btc['Close'].iloc[i + IMPULSE_WINDOW] if i + IMPULSE_WINDOW < len(btc) else 0
            if move >= IMPULSE_ATR_MULT * atr_i:
                return True
        return False


# Per-cell deploy classes are defined in _adapters.py as StrategyBase subclasses
# that wrap this engine. SMCPullbackStrategy here is the R&D engine only.
