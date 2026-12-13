"""
B17 AcceleratingSlope -- Sweep-optimized for SOL-4h deployment
Signal: Linear regression slope acceleration + SMA200 trend + volume
Sweep: slope_avg_period 20->30, vol_mult 2.0->1.8 (108 backtests)
SOL: S=1.43, R=+14.4%, DD=-2.0% | BTC: S=0.66 | ETH: S=0.87 | avgS=0.99
"""
import numpy as np
import pandas as pd
from backtesting import Strategy, Backtest

def linreg_slope(close, period=14):
    close = pd.Series(close)
    slopes = []
    n = period
    for i in range(len(close)):
        if i < n - 1:
            slopes.append(np.nan)
        else:
            x = np.arange(n)
            y = close.iloc[i - n + 1 : i + 1].values
            sum_x = np.sum(x)
            sum_y = np.sum(y)
            sum_xy = np.sum(x * y)
            sum_x2 = np.sum(x**2)
            denom = n * sum_x2 - sum_x**2
            if denom == 0:
                slope = 0.0
            else:
                slope = (n * sum_xy - sum_x * sum_y) / denom
            slopes.append(slope)
    return pd.Series(slopes, index=close.index)

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class B17_AcceleratingSlope(Strategy):
    MAX_UNITS = 2
    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close)
        self.slope = self.I(linreg_slope, self.data.Close, 14)
        # SWEEP: slope_avg_period 20 -> 30 (+0.199 avgS delta)
        self.slope_avg = self.I(lambda x: pd.Series(x).rolling(30).mean(), self.slope)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or np.isnan(atr) or atr <= 0:
            return

        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            risk_per_unit = 0.003
            stop_dist = 2.0 * atr
            slope_mult = 2.0 if self.units == 0 else 1.5
            trend_ok = self.data.Close[-1] > self.sma200[-1]
            slope_ok = self.slope[-1] > slope_mult * self.slope_avg[-1] and self.slope[-1] > 0
            # SWEEP: vol_mult 2.0 -> 1.8 (+0.176 avgS delta)
            volume_ok = self.data.Volume[-1] > 1.8 * self.vol_avg[-1]
            entry_signal = trend_ok and slope_ok and volume_ok
            if entry_signal:
                entry_price = self.data.Close[-1]
                raw_size = risk_per_unit / (stop_dist / entry_price)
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
            signal_exit = self.slope[-1] < self.slope_avg[-1] or self.slope[-1] < 0
            if signal_exit:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 2.0 * atr / self.entry_price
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
