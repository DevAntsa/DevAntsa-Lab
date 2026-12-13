"""
CANDIDATE STRATEGY: PercentileMomentum (LONG, SOL-1h)
Source: STRONG_T10_PercentileMomentum_+21.11pct_S1.38_112tr.py
Status: NOT DEPLOYED - saved for future integration

=== BACKTEST RESULTS (SOL-USD-1h, Jan 2023 - Nov 2025, ~3 years) ===
  Return:   +21.11%
  Sharpe:   1.38
  Max DD:   -3.12%
  Trades:   112

=== BEAR STRESS TEST (SOL $170 -> $9.82, -94%, 2022) ===
  Return:   -1.05%
  Max DD:   -3.63%
  Trades:   33
  Win Rate: 48.5%
  Verdict:  SMALL LOSS (acceptable) - survived 94% crash with minimal damage

=== ENTRY CONDITIONS (4 filters) ===
  1. ROC(12) percentile rank over 100 bars > 0.82
  2. Close > SMA(100) + 5%  (trend filter)
  3. EMA(20) > EMA(50)       (trend confirmation)
  4. Volume > 1.5x avg(20)   (volume confirmation)

=== EXIT CONDITIONS ===
  - Stop loss: 4.0 x ATR(14)
  - Take profit: 6.0 x stop distance (1:6 R:R)
  - Max hold: 55 bars

=== SELF-GATING ASSESSMENT ===
  The SMA(100)+5% and EMA crossover filters provide decent trend gating.
  In 2022 bear: still fired 33 trades (NOT fully self-gated) but position
  sizing + stops kept losses to -1.05%. Best risk-adjusted candidate.

=== DEPLOYMENT NOTES ===
  - Needs conversion to live engine StrategyBase format
  - Needs equivalence test before deployment
  - Consider as REPLACEMENT for current sideways strategies
  - 1h timeframe = different from current 4h/15m strategies
  - All LONG only - no SHORT capability
"""

# Original backtest strategy code (backtesting.py format)
# Convert to DevAntsa StrategyBase format before deployment

from backtesting import Strategy
import pandas as pd
import numpy as np


def roc_percentile(close, period=12, window=100):
    close = pd.Series(close)
    roc = close.pct_change(period)
    roc_pct = roc.rolling(window=window).rank(pct=True)
    return roc_pct


def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = np.abs(high - prev_close)
    tr3 = np.abs(low - prev_close)
    tr = np.maximum(tr1, np.maximum(tr2, tr3))
    atr = tr.rolling(window=period).mean()
    return atr


class PercentileMomentum(Strategy):
    roc_period = 12
    rank_window = 100
    sma_period = 100
    ema_short = 20
    ema_long = 50
    vol_period = 20
    atr_period = 14
    momentum_threshold = 0.82
    trend_threshold = 0.05
    volume_multiplier = 1.5
    stop_atr_mult = 4.0
    tp_risk_mult = 6.0
    max_hold_bars = 55
    risk_pct = 0.006

    def init(self):
        self.roc_pct = self.I(roc_percentile, self.data.Close, self.roc_period, self.rank_window)
        self.sma100 = self.I(lambda x: pd.Series(x).rolling(self.sma_period).mean(), self.data.Close)
        self.ema20 = self.I(lambda x: pd.Series(x).ewm(span=self.ema_short).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=self.ema_long).mean(), self.data.Close)
        self.avg_vol = self.I(lambda v: pd.Series(v).rolling(self.vol_period).mean(), self.data.Volume)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, self.atr_period)

        self.entry_bar = None
        self.stop_price = None
        self.tp_price = None

    def next(self):
        current_bar = len(self.data) - 1

        # Check max hold
        if self.position:
            bars_held = current_bar - self.entry_bar + 1
            if bars_held >= self.max_hold_bars:
                self.position.close()
                self.entry_bar = None
                self.stop_price = None
                self.tp_price = None
                return

        # Entry logic
        if not self.position:
            roc_ok = self.roc_pct[-1] > self.momentum_threshold
            trend_ok = (self.data.Close[-1] - self.sma100[-1]) / self.sma100[-1] > self.trend_threshold
            ema_ok = self.ema20[-1] > self.ema50[-1]
            vol_ok = self.data.Volume[-1] > self.volume_multiplier * self.avg_vol[-1]

            if roc_ok and trend_ok and ema_ok and vol_ok:
                entry_price = self.data.Close[-1]
                atr_val = self.atr[-1]
                stop_dist = self.stop_atr_mult * atr_val
                self.stop_price = entry_price - stop_dist
                tp_dist = self.tp_risk_mult * stop_dist
                self.tp_price = entry_price + tp_dist

                size = self.risk_pct * entry_price / stop_dist
                size = max(0.01, min(0.5, size))

                if size > 0:
                    self.buy(size=size, sl=self.stop_price, tp=self.tp_price)
                    self.entry_bar = current_bar
