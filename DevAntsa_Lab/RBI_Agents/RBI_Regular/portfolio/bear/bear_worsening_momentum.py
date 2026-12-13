"""
T01 WorseningMomentum - SWEPT (SOL-4h Bear Short)
Batch 14, Sweep v2 ALL_BEST config
SOL +51.2%, S=1.13, DD=-4.7%, 80 trades

Signal: TSI(25,13) declining below -5 + close < 10-bar low + vol > 2.0x + below SMA200
Exit: break-even at 1R, trail 2.5x ATR after 1R, reversal exit at SMA200 reclaim
"""
import pandas as pd
from backtesting import Strategy, Backtest

def ATR(high, low, close, period=14):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr1 = h - l
    tr2 = (h - c.shift(1)).abs()
    tr3 = (l - c.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(window=period).mean()

def TSI(close, r=25, s=13):
    c = pd.Series(close)
    pc = c.diff()
    hpc = pc.ewm(span=r).mean()
    pcd = hpc.ewm(span=s).mean()
    apc = pc.abs().ewm(span=r).mean()
    hapc = apc.ewm(span=s).mean()
    tsi = 100 * (pcd / hapc)
    return tsi

class WorseningMomentum(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.tsi = self.I(TSI, self.data.Close)
        self.prev_low = self.I(lambda x: pd.Series(x).shift(1).rolling(10).min(), self.data.Low)
        self.vol_avg20 = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close)
        self.entry_price = None
        self.stop_price = None
        self.lowest_since_entry = None
        self.initial_dist = 0.0
        self.units = 0
        self.breakeven_reached = False

    def next(self):
        if self.atr[-1] is None or pd.isna(self.atr[-1]) or self.atr[-1] <= 0:
            return

        if self.units == 1 and self.entry_price is not None:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self._reset()
                return

        if self.units == 0:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            tsi_bear = self.tsi[-1] < -5 and self.tsi[-1] < self.tsi[-3]
            price_weak = self.data.Close[-1] < self.prev_low[-1]
            volume_ok = self.data.Volume[-1] > 2.0 * self.vol_avg20[-1]
            if bear_ok and tsi_bear and price_weak and volume_ok:
                entry_price = self.data.Close[-1]
                atr_val = self.atr[-1]
                stop_dist = 2.0 * atr_val
                stop_dist_pct = stop_dist / entry_price
                raw_size = 0.007 / stop_dist_pct
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.stop_price = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.initial_dist = stop_dist
                    self.units = 1
                    self.breakeven_reached = False

        if self.units == 1 and self.entry_price is not None:
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            if self.data.High[-1] >= self.stop_price:
                self.position.close()
                self._reset()
                return

            profit_dist = self.entry_price - self.data.Close[-1]
            if profit_dist >= self.initial_dist:
                if not self.breakeven_reached:
                    self.breakeven_reached = True
                    self.stop_price = self.entry_price
                trail_dist = 2.5 * self.atr[-1]
                new_trail = self.lowest_since_entry + trail_dist
                if new_trail < self.stop_price:
                    self.stop_price = new_trail

    def _reset(self):
        self.entry_price = None
        self.stop_price = None
        self.lowest_since_entry = None
        self.initial_dist = 0.0
        self.units = 0
        self.breakeven_reached = False
