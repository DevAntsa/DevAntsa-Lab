"""
B17 SlopeDivergence - SWEPT (159 backtests)
Sweep changes: slope_period 3->5, stop_mult 2.0->2.5
Before: BTC S=0.835 ETH S=0.289 SOL S=1.271 avgS=0.798
After:  BTC S=1.017 ETH S=0.757 SOL S=1.192 avgS=0.989
BTC: +22.5% DD=-3.6%, ETH: +14.8% DD=-6.3%, SOL: +23.2% DD=-4.7%
Signal: Dual EMA slope divergence (fast slope > 2x slow slope) + SMA200 + volume 2.0x
"""
import pandas as pd
from backtesting import Strategy, Backtest

class B17SlopeDivergence(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.ema8 = self.I(lambda x: pd.Series(x).ewm(span=8).mean(), self.data.Close)
        self.ema34 = self.I(lambda x: pd.Series(x).ewm(span=34).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # Slope calculations (5-bar change: [-1] - [-6])  # SWEEP: 3->5
        if len(self.ema8) < 6 or len(self.ema34) < 6:
            return
        slope_fast = self.ema8[-1] - self.ema8[-6]  # SWEEP: slope_period 3->5
        slope_slow = self.ema34[-1] - self.ema34[-6]  # SWEEP: slope_period 3->5

        # Core divergence condition
        divergence_ok = slope_fast > 0 and slope_slow > 0 and slope_fast >= 2 * slope_slow

        # PYRAMID ENTRY
        can_enter = self.units < self.MAX_UNITS
        entry_signal = False
        if can_enter:
            trend_ok = self.data.Close[-1] > self.sma200[-1]
            volume_ok = self.data.Volume[-1] > 2.0 * self.vol_avg[-1]
            entry_signal = divergence_ok and trend_ok and volume_ok
            if can_enter and self.units > 0:
                if not self.position or self.position.pl <= 0:
                    can_enter = False
                else:
                    if not entry_signal:
                        can_enter = False
            if can_enter and entry_signal:
                entry_price = self.data.Close[-1]
                stop_dist = 2.5 * atr  # SWEEP: 2.0->2.5
                raw_size = 0.005 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price - stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0

        # SIGNAL EXITS
        if self.position and self.entry_price:
            close_below_ema34 = self.data.Close[-1] < self.ema34[-1]
            slope_fast_neg = slope_fast < 0
            if slope_fast_neg or close_below_ema34:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        # TRAILING STOP MANAGEMENT
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 2.5 * atr / self.entry_price  # SWEEP: 2.0->2.5
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            if risk_multiples >= 3.0:
                trail_mult = 2.0
            elif risk_multiples >= 1.5:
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
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
