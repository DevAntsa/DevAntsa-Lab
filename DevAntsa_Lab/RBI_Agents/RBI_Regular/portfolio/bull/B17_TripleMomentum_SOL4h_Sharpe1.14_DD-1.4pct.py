"""
B17 TripleMomentum -- Sweep-optimized for SOL-4h deployment (6th strategy)
Signal: TRIX(12) zero-line crossover + SMA200 + SMA50 + volume
Sweep: vol_mult 2.5->1.5, low_lookback 15->10 (198 backtests: 117 param + 81 structural)
SOL: S=1.14, R=+7.8%, DD=-1.4%, T=49 | BTC: S=0.90 | ETH: S=0.35 | avgS=0.80
Correlation with SteepeningSlopeBreakout: r=0.455 (genuinely different signal family)
"""
import pandas as pd
from backtesting import Strategy, Backtest

def TRIX(close, period=12):
    close = pd.Series(close)
    ema1 = close.ewm(span=period).mean()
    ema2 = ema1.ewm(span=period).mean()
    ema3 = ema2.ewm(span=period).mean()
    trix = 100 * (ema3 - ema3.shift(1)) / ema3.shift(1)
    return trix

class B17_TripleMomentum(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.trix = self.I(TRIX, self.data.Close, 12)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.sma50 = self.I(lambda x: pd.Series(x).rolling(50).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        # SWEEP: low_lookback 15 -> 10 (+0.035 avgS)
        self.lowest_n = self.I(lambda x: pd.Series(x).rolling(10).min().shift(1), self.data.Low)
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

        crossover = self.trix[-1] > 0 and self.trix[-2] <= 0
        rising = self.trix[-1] > self.trix[-2]
        trend_ok = self.data.Close[-1] > self.sma200[-1]
        # SWEEP: vol_mult 2.5 -> 1.5 (+0.169 avgS)
        volume_ok = self.data.Volume[-1] > 1.5 * self.vol_avg[-1]
        close_above_sma50 = self.data.Close[-1] > self.sma50[-1]

        if self.units < self.MAX_UNITS:
            can_enter = False
            if self.units == 0:
                if crossover and rising and trend_ok and volume_ok and close_above_sma50:
                    can_enter = True
            elif self.units == 1:
                trix_stronger = self.trix[-1] > self.trix[-3] if len(self.trix) >= 3 else rising
                if self.position.pl > 0 and self.trix[-1] > 0 and rising and trix_stronger:
                    can_enter = True

            if can_enter:
                entry_price = self.data.Close[-1]
                stop_dist = 3.0 * atr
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

        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            trix_cross_down = self.trix[-1] < 0 and self.trix[-2] >= 0
            support_break = self.data.Close[-1] < self.lowest_n[-1]
            ma_break = self.data.Close[-1] < self.sma50[-1]
            if trix_cross_down or support_break or ma_break:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 3.0 * atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            if risk_multiples >= 2.0:
                trail_mult = 2.0
            elif risk_multiples >= 1.0:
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
            elif self.bars_held >= 120:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
