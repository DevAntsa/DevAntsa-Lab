import pandas as pd
from backtesting import Strategy, Backtest

class B15_DualDonchianBreakout(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)

        def donchian_high(n):
            return lambda x: pd.Series(x).rolling(n).max().shift(1)

        self.dc_high12 = self.I(donchian_high(12), self.data.High)
        self.dc_high20 = self.I(donchian_high(20), self.data.High)
        self.dc_high25 = self.I(donchian_high(25), self.data.High)

        def donchian_low(n):
            return lambda x: pd.Series(x).rolling(n).min().shift(1)

        self.dc_low12 = self.I(donchian_low(12), self.data.Low)

        self.ema14 = self.I(lambda x: pd.Series(x).ewm(span=14).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)

        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        if not self.position:
            self.bars_held = 0
            self.units = 0

        atr = self.atr[-1]
        if pd.isna(atr) or atr <= 0:
            return

        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            base_trend = self.ema14[-1] > self.sma200[-1]
            if pd.isna(base_trend) or not base_trend:
                entry_signal = False
            else:
                if self.units == 0:
                    breakout = (self.data.Close[-1] > self.dc_high12[-1] and
                                self.data.Close[-1] > self.dc_high20[-1])
                else:
                    breakout = self.data.Close[-1] > self.dc_high25[-1]
                entry_signal = breakout

            if entry_signal:
                entry_price = self.data.Close[-1]
                stop_dist = 3.0 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price - stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0

        if self.position and self.entry_price:
            self.bars_held += 1

            signal_exit = False
            if not pd.isna(self.dc_low12[-1]) and not pd.isna(self.ema14[-1]) and not pd.isna(self.sma200[-1]):
                signal_exit = (self.data.Close[-1] < self.dc_low12[-1] or
                               self.ema14[-1] < self.sma200[-1])

            if signal_exit:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 3.0 * atr / self.entry_price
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
                return

            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
