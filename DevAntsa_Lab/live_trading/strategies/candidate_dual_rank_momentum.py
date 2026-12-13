"""
CANDIDATE STRATEGY: DualRankMomentum (LONG, SOL-1h)
Source: STRONG_T11_DualRankMomentum_+18.69pct_S1.06_69tr.py
Status: NOT DEPLOYED - saved for future integration

=== BACKTEST RESULTS (SOL-USD-1h, Jan 2023 - Nov 2025, ~3 years) ===
  Return:   +18.69%
  Sharpe:   1.06
  Max DD:   -6.05%
  Trades:   69

=== BEAR STRESS TEST (SOL $170 -> $9.82, -94%, 2022) ===
  Return:   -0.98%
  Max DD:   -5.87%
  Trades:   22
  Win Rate: 18.2%
  Verdict:  SMALL LOSS (acceptable)

=== ENTRY CONDITIONS (4 filters) ===
  1. ROC(14) percentile rank over 70 bars > 0.72
  2. MACD(12,26) percentile rank over 70 bars > 0.68
  3. Close > SMA(200)          (trend gate)
  4. Volume > 1.4x avg(70)    (volume confirmation)

=== EXIT CONDITIONS ===
  - Stop loss: 3.5 x ATR(14)
  - Take profit: 4.5 x stop distance (1:4.5 R:R)
  - No max hold (SL/TP only)

=== SELF-GATING ASSESSMENT ===
  SMA200 provides the primary bear filter. MACD percentile rank adds a unique
  dimension - MACD must be in its top 32% of recent history. In bear: only 22
  trades and -0.98% loss. The 70-bar ranking windows are longer than other
  candidates (100 bars for PercentileMomentum, 60 for AggressiveRankedROC).
  Only candidate using MACD as a ranked signal.

=== DEPLOYMENT NOTES ===
  - Needs conversion to live engine StrategyBase format
  - Needs equivalence test before deployment
  - No max_hold - exits only via SL/TP. Consider adding one.
  - MACD indicator not currently in base.py - would need to add
  - 70-bar volume average = unique lookback period
  - Bear win rate only 18.2% but losses are tiny per trade
"""

from backtesting import Strategy
import pandas as pd
import numpy as np


def macd(close, fast=12, slow=26):
    close = pd.Series(close)
    ema_fast = close.ewm(span=fast).mean()
    ema_slow = close.ewm(span=slow).mean()
    return ema_fast - ema_slow


def calculate_atr(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()


class DualRankMomentum(Strategy):
    def init(self):
        self.roc = self.I(lambda x: pd.Series(x).pct_change(14), self.data.Close)
        self.roc_pct = self.I(lambda r: pd.Series(r).rolling(70).rank(pct=True), self.roc)
        self.macd_line = self.I(macd, self.data.Close)
        self.macd_pct = self.I(lambda m: pd.Series(m).rolling(70).rank(pct=True), self.macd_line)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.avg_vol = self.I(lambda v: pd.Series(v).rolling(70).mean(), self.data.Volume)
        self.atr = self.I(calculate_atr, self.data.High, self.data.Low, self.data.Close, 14)

    def next(self):
        if not self.position:
            if (self.roc_pct[-1] > 0.72 and
                self.macd_pct[-1] > 0.68 and
                self.data.Close[-1] > self.sma200[-1] and
                self.data.Volume[-1] > 1.4 * self.avg_vol[-1]):
                entry_approx = self.data.Close[-1]
                atr_val = self.atr[-1]
                if np.isnan(atr_val) or atr_val <= 0:
                    return
                stop_dist = 3.5 * atr_val
                sl_price = entry_approx - stop_dist
                tp_dist = 4.5 * stop_dist
                tp_price = entry_approx + tp_dist
                stop_pct = stop_dist / entry_approx
                if stop_pct <= 0 or stop_pct >= 1:
                    return
                size_frac = 0.005 / stop_pct
                size_frac = max(0.01, min(0.5, size_frac))
                if size_frac > 0 and size_frac < 1:
                    self.buy(size=size_frac, sl=sl_price, tp=tp_price)
