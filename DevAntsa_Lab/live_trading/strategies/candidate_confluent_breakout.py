"""
CANDIDATE STRATEGY: ConfluentBreakout (LONG, SOL-1h)
Source: BRONZE_T11_ConfluentBreakout_+10.92pct_S1.60_43tr.py
Status: NOT DEPLOYED - saved for future integration

=== BACKTEST RESULTS (SOL-USD-1h, Jan 2023 - Nov 2025, ~3 years) ===
  Return:   +10.92%
  Sharpe:   1.60
  Max DD:   -2.65%
  Trades:   43

=== BEAR STRESS TEST (SOL $170 -> $9.82, -94%, 2022) ===
  Return:   -0.16%  (near breakeven)
  Max DD:   -2.34%  (tightest bear DD of all candidates)
  Trades:   18
  Win Rate: 38.9%
  Verdict:  SMALL LOSS - near-perfect bear survival

=== ENTRY CONDITIONS (4 filters - strictest of all candidates) ===
  1. Close > 30-bar high (shifted) x 0.995  (breakout)
  2. Momentum(10) > 6.7%                    (fast momentum)
  3. Momentum(37) > 5.1%                    (slow momentum confirmation)
  4. Volume > 1.82x avg(30)                 (strong volume spike)

=== EXIT CONDITIONS ===
  - Stop loss: 4.1 x ATR(14)
  - Take profit: 4.9 x stop distance (1:4.9 R:R)
  - Max hold: 52 bars

=== SELF-GATING ASSESSMENT ===
  The DUAL momentum filter (fast 10-bar + slow 37-bar > 5.1%) is the key
  differentiator. Requires sustained momentum over 37 bars (~1.5 days on 1h).
  This naturally filters out bear market relief rallies (which are sharp
  but short-lived). Only 18 trades in the entire 2022 bear.
  Lowest trade count = most selective entry conditions.

=== DEPLOYMENT NOTES ===
  - Needs conversion to live engine StrategyBase format
  - Needs equivalence test before deployment
  - Most selective: only 43 bull trades + 18 bear trades
  - Dual momentum is unique among candidates - no other strategy uses this
  - Lower return (+10.92%) but tightest risk profile overall
"""

from backtesting import Strategy
import pandas as pd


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


class ConfluentBreakout(Strategy):
    def init(self):
        self.high30 = self.I(lambda h: pd.Series(h).rolling(30).max(), self.data.High)
        self.mom_fast = self.I(lambda c: pd.Series(c).pct_change(10), self.data.Close)
        self.mom_slow = self.I(lambda c: pd.Series(c).pct_change(37), self.data.Close)
        self.avg_vol = self.I(lambda v: pd.Series(v).rolling(30).mean(), self.data.Volume)
        self.atr = self.I(calculate_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.bars_held = 0

    def next(self):
        if self.position:
            self.bars_held += 1
            if self.bars_held >= 52:
                self.position.close()
                self.bars_held = 0
        else:
            self.bars_held = 0
            if (self.data.Close[-1] > self.high30[-2] * 0.995 and
                self.mom_fast[-1] > 0.067 and
                self.mom_slow[-1] > 0.051 and
                self.data.Volume[-1] > 1.82 * self.avg_vol[-1]):
                atr_val = self.atr[-1]
                if atr_val > 0:
                    stop_dist = 4.1 * atr_val
                    entry_price = self.data.Close[-1]
                    risk_pct = stop_dist / entry_price
                    if risk_pct > 0:
                        size = 0.005 / risk_pct
                        size = max(0.01, min(1.0, size))
                        sl_price = entry_price - stop_dist
                        tp_dist = 4.9 * stop_dist
                        tp_price = entry_price + tp_dist
                        self.buy(size=size, sl=sl_price, tp=tp_price)
