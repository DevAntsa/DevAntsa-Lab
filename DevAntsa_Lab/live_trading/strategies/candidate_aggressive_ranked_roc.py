"""
CANDIDATE STRATEGY: AggressiveRankedROC (LONG, SOL-1h)
Source: STRONG_T03_AggressiveRankedROC_+27.32pct_S1.57_111tr.py
Status: NOT DEPLOYED - saved for future integration

=== BACKTEST RESULTS (SOL-USD-1h, Jan 2023 - Nov 2025, ~3 years) ===
  Return:   +27.32%  (highest return in STRONG tier)
  Sharpe:   1.57
  Max DD:   -3.49%
  Trades:   111

=== BEAR STRESS TEST (SOL $170 -> $9.82, -94%, 2022) ===
  Return:   -2.46%
  Max DD:   -4.44%
  Trades:   32
  Win Rate: 37.5%
  Verdict:  SMALL LOSS (acceptable)

=== ENTRY CONDITIONS (5 filters - most filters of any candidate) ===
  1. ROC(12) percentile rank over 60 bars > 0.78
  2. RSI(14) percentile rank over 60 bars > 0.72
  3. Close > SMA(200)          (trend gate - key bear filter)
  4. ADX(14) > 28              (trend strength)
  5. Volume > 1.5x avg(20)    (volume confirmation)

=== EXIT CONDITIONS ===
  - Stop loss: 3.5 x ATR(14)
  - Take profit: 5.0 x stop distance (1:5 R:R)
  - Trend reversal exit: Close < SMA200 OR ADX < 20
  - Internal DD halt: 6% peak-to-trough halts trading

=== SELF-GATING ASSESSMENT ===
  SMA200 filter is the primary bear gate. In 2022 bear, still entered 32
  trades during bear market rallies above SMA200. The ADX < 20 exit catches
  trend weakness quickly. Built-in 6% DD halt provides additional safety.
  Best bull return of all STRONG strategies (+27.32%).

=== DEPLOYMENT NOTES ===
  - Needs conversion to live engine StrategyBase format
  - Needs equivalence test before deployment
  - The built-in DD halt (6%) conflicts with our risk_manager - would need
    to remove or align with our system's DD logic
  - SMA200 requires 200 bars warmup (~8 days on 1h)
  - 5 entry conditions = very selective, good for self-gating
  - Trend reversal exit (Close < SMA200) is aggressive - may cut winners
"""

from backtesting import Strategy
import pandas as pd
import numpy as np


def calculate_rsi(close, period=14):
    close = pd.Series(close)
    delta = close.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return rsi


def calculate_atr(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period).mean()
    return atr


def calculate_adx(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    up = high.diff()
    down = -low.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0)
    minus_dm = np.where((down > up) & (down > 0), down, 0)
    plus_dm = pd.Series(plus_dm).ewm(alpha=1/period).mean()
    minus_dm = pd.Series(minus_dm).ewm(alpha=1/period).mean()
    tr_smooth = tr.ewm(alpha=1/period).mean()
    plus_di = 100 * (plus_dm / tr_smooth)
    minus_di = 100 * (minus_dm / tr_smooth)
    dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
    adx = dx.ewm(alpha=1/period).mean()
    return adx


class AggressiveRankedROC(Strategy):
    def init(self):
        self.rsi = self.I(calculate_rsi, self.data.Close)
        self.roc12 = self.I(lambda x: pd.Series(x).pct_change(12), self.data.Close)
        self.roc_pct = self.I(lambda x: pd.Series(x).rolling(60).rank(pct=True), self.roc12)
        self.rsi_pct = self.I(lambda x: pd.Series(x).rolling(60).rank(pct=True), self.rsi)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.adx = self.I(calculate_adx, self.data.High, self.data.Low, self.data.Close)
        self.avg_vol = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.atr = self.I(calculate_atr, self.data.High, self.data.Low, self.data.Close)
        self.peak = 1000000
        self.trading_halted = False
        self.entry_price = None

    def next(self):
        self.peak = max(self.peak, self.equity)
        current_dd = (self.peak - self.equity) / self.peak
        if current_dd > 0.06:
            if not self.trading_halted:
                self.trading_halted = True

        if self.position:
            if self.data.Close[-1] < self.sma200[-1] or self.adx[-1] < 20:
                self.position.close()
        else:
            if not self.trading_halted:
                if (self.roc_pct[-1] > 0.78 and
                    self.rsi_pct[-1] > 0.72 and
                    self.data.Close[-1] > self.sma200[-1] and
                    self.adx[-1] > 28 and
                    self.data.Volume[-1] > 1.5 * self.avg_vol[-1]):
                    entry_price = self.data.Close[-1]
                    atr_val = self.atr[-1]
                    if np.isnan(atr_val) or atr_val <= 0:
                        return
                    stop_distance = 3.5 * atr_val
                    stop_loss_pct = stop_distance / entry_price
                    risk_per_trade = 0.0055
                    size = risk_per_trade / stop_loss_pct
                    size = max(0.01, min(0.5, size))
                    sl_price = entry_price - stop_distance
                    tp_distance = 5.0 * stop_distance
                    tp_price = entry_price + tp_distance
                    self.buy(size=size, sl=sl_price, tp=tp_price)
                    self.entry_price = entry_price
