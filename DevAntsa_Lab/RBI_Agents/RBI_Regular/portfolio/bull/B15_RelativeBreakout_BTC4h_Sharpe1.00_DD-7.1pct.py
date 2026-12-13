import pandas as pd
from backtesting import Strategy, Backtest

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr = pd.concat([high - low, abs(high - close.shift(1)), abs(low - close.shift(1))], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class B15_RelativeBreakout(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.sma50 = self.I(lambda x: pd.Series(x).rolling(50).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close)
        self.rs = self.I(lambda c, s: pd.Series(c) / pd.Series(s), self.data.Close, self.sma50)
        self.rs_entry_high = self.I(lambda x: pd.Series(x).rolling(10).max(), self.rs)
        self.rs_exit_low = self.I(lambda x: pd.Series(x).rolling(8).min(), self.rs)
        self.rs_pyr_high = self.I(lambda x: pd.Series(x).rolling(20).max(), self.rs)
        self.close_50_high = self.I(lambda x: pd.Series(x).rolling(50).max(), self.data.Close)
        self.units = 0
        self.bars_held = 0

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        if self.position:
            self.bars_held += 1
        else:
            self.bars_held = 0

        if self.position:
            signal_exit = (self.rs[-1] < self.rs_exit_low[-2]) or (self.data.Close[-1] < self.sma50[-1])
            if signal_exit or self.bars_held >= 150:
                self.position.close()
                self.units = 0
                self.bars_held = 0
                return

        entry_signal = (self.data.Close[-1] > self.sma200[-1]) and \
                       (self.rs[-1] > self.rs_entry_high[-2]) and \
                       (self.data.Close[-1] > self.close_50_high[-2])

        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter and entry_signal:
            entry_price = self.data.Close[-1]
            stop_dist = 2.5 * atr
            raw_size = 0.007 / (stop_dist / entry_price)
            size = max(0.01, min(0.5, raw_size))
            if size > 0 and size < 1:
                self.buy(size=size)
                self.units += 1
                if self.units == 1:
                    self.bars_held = 0

        if self.position and self.units < self.MAX_UNITS and self.position.pl > 0:
            rs_pyramid = self.rs[-1] > self.rs_pyr_high[-2]
            if rs_pyramid:
                entry_price = self.data.Close[-1]
                stop_dist = 2.5 * atr
                raw_size = 0.007 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
