# T07 ATRExpansionBreakout - Sweep-Optimized (B10 Sweep, 342 backtests)
# Best BTC combo: BC (atr_slow=40, vol_mult=1.5) -> BTC S=1.222, R=+35.2%, DD=-3.5%
# Cross-asset: avgS=0.916, ETH S=0.964, SOL S=0.561
# Changes from baseline: atr_slow 34->40, vol_mult 1.2->1.5
# Signal: ATR expansion (fast>slow*1.15) + HH breakout + SMA230 trend + volume gate
# Exit: ATR contraction (fast<slow*0.65) OR trend reversal (close<SMA230) OR trail
# Validation: BTC PASS (WF 7/9, WFO 2/3), ETH mixed, SOL fail -> BTC deployment
import pandas as pd
import math
from backtesting import Strategy, Backtest

def ATR(high, low, close, period):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr1 = h - l
    tr2 = abs(h - c.shift(1))
    tr3 = abs(l - c.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T07ATRExpansionBreakout(Strategy):
    MAX_UNITS = 2
    ATR_SLOW = 40       # was 34 -> slower ATR = smoother expansion detection
    VOL_MULT = 1.5      # was 1.2 -> more selective volume gate

    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.atr7 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 9)
        self.atr28 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, self.ATR_SLOW)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(230).mean(), self.data.Close)
        self.hh14 = self.I(lambda x: pd.Series(x).shift(1).rolling(17).max(), self.data.High)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        if self.position and self.entry_price:
            reversal = self.data.Close[-1] < self.sma200[-1]
            contraction = self.atr7[-1] < 0.65 * self.atr28[-1]
            if reversal or contraction:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        if self.position:
            self.bars_held += 1
        else:
            self.bars_held = 0

        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            vol_exp = self.atr7[-1] > 1.15 * self.atr28[-1]
            breakout = self.data.Close[-1] > self.hh14[-1]
            trend_ok = self.data.Close[-1] > self.sma200[-1]
            volume_ok = self.data.Volume[-1] > self.VOL_MULT * self.vol_avg[-1]
            if vol_exp and breakout and trend_ok and volume_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 3.5 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price - stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0

        if self.position and self.entry_price:
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 3.5 * atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            if risk_multiples >= 4.0:
                trail_mult = 2.0
            elif risk_multiples >= 2.0:
                trail_mult = 2.5
            else:
                trail_mult = 3.0

            new_trail = self.highest_since_entry - trail_mult * atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
            elif self.bars_held >= 200:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
