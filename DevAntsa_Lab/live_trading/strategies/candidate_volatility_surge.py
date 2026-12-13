"""
CANDIDATE STRATEGY: VolatilitySurge (LONG, SOL-1h)
Source: BRONZE_T01_VolatilitySurge_+14.81pct_S1.71_71tr.py
Status: NOT DEPLOYED - saved for future integration

=== BACKTEST RESULTS (SOL-USD-1h, Jan 2023 - Nov 2025, ~3 years) ===
  Return:   +14.81%
  Sharpe:   1.71  (highest Sharpe of all candidates)
  Max DD:   -2.60%
  Trades:   71

=== BEAR STRESS TEST (SOL $170 -> $9.82, -94%, 2022) ===
  Return:   +0.70%  *** PROFITABLE IN BEAR ***
  Max DD:   -2.07%
  Trades:   28
  Win Rate: 46.4%
  Verdict:  PROFITABLE IN BEAR - only strategy that made money during -94% crash

=== ENTRY CONDITIONS (3 filters) ===
  1. Close > 25-bar high (shifted) x 0.99  (breakout)
  2. Momentum(10) > 6%                     (momentum confirmation)
  3. Volume > 1.8x avg(25)                 (volume spike)

=== EXIT CONDITIONS ===
  - Stop loss: 4.0 x ATR(14)
  - Take profit: 6.0 x stop distance (1:6 R:R)
  - Max hold: 50 bars

=== SELF-GATING ASSESSMENT ===
  No explicit trend filter (no SMA200 gate). Yet somehow PROFITABLE in the
  bear market. The 6% momentum + 1.8x volume spike conditions are so strict
  they naturally filter out weak bear rallies. Only catches genuine breakouts.
  Tightest max DD of all candidates (-2.07% bear, -2.60% bull).

=== DEPLOYMENT NOTES ===
  - Needs conversion to live engine StrategyBase format
  - Needs equivalence test before deployment
  - BEST overall risk profile: tight DD in both bull AND bear
  - Similar entry logic to current bull_volspike.py but on 1h (not 4h)
  - Could conflict with CascadeHighMomentum on SOL - check one-way mode
"""

from backtesting import Strategy
import pandas as pd


def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = abs(high - prev_close)
    tr3 = abs(low - prev_close)
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(window=period).mean()


class VolatilitySurge(Strategy):
    max_bars = 50
    risk_pct = 0.005
    sl_multiplier = 4.0
    rr_ratio = 6.0  # 1:6 risk reward

    def init(self):
        self.high25 = self.I(lambda h: pd.Series(h).rolling(25).max().shift(1), self.data.High)
        self.momentum = self.I(lambda c: pd.Series(c).pct_change(10), self.data.Close)
        self.avg_vol = self.I(lambda v: pd.Series(v).rolling(25).mean(), self.data.Volume)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.bars_in_trade = 0

    def next(self):
        if self.position:
            self.bars_in_trade += 1
            if self.bars_in_trade >= self.max_bars:
                self.position.close()
                self.bars_in_trade = 0
        else:
            self.bars_in_trade = 0

        if not self.position:
            if (self.data.Close[-1] > self.high25[-1] * 0.99 and
                self.momentum[-1] > 0.06 and
                self.data.Volume[-1] > 1.8 * self.avg_vol[-1]):

                entry_price = self.data.Close[-1]
                atr_val = self.atr[-1]
                if pd.isna(atr_val) or atr_val <= 0:
                    return

                stop_dist = self.sl_multiplier * atr_val
                tp_dist = self.rr_ratio * stop_dist
                sl_price = entry_price - stop_dist
                tp_price = entry_price + tp_dist

                rr = stop_dist / entry_price
                if rr > 0:
                    size = self.risk_pct / rr
                    size = max(0.01, min(0.5, size))
                    if size > 0:
                        self.buy(size=size, sl=sl_price, tp=tp_price)
                        self.bars_in_trade = 1
