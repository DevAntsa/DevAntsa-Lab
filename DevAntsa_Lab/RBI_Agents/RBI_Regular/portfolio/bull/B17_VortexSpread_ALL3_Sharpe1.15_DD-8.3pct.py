"""
B17 VortexSpread - SWEPT (96 backtests)
Sweep changes: vi_period 14->21, spread_thresh 0.15->0.10
Before: BTC S=1.136 ETH S=0.850 SOL S=0.886 avgS=0.957
After:  BTC S=1.220 ETH S=1.146 SOL S=1.098 avgS=1.155
ALL 3 ASSETS S>1.0 (first strategy to achieve this)
BTC: +65.2% DD=-5.1%, ETH: +49.2% DD=-5.3%, SOL: +53.5% DD=-8.3%
Signal: Vortex indicator spread new high + SMA200 trend + volume 1.5x
"""
import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def vi_plus(high, low, close, period=21):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    vm_plus = (h - l.shift(1)).abs()
    tr_sum = tr.rolling(period).sum()
    vm_sum = vm_plus.rolling(period).sum()
    return vm_sum / tr_sum

def vi_minus(high, low, close, period=21):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    vm_minus = (l - h.shift(1)).abs()
    tr_sum = tr.rolling(period).sum()
    vm_sum = vm_minus.rolling(period).sum()
    return vm_sum / tr_sum

class B17VortexSpread(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.vi_plus = self.I(vi_plus, self.data.High, self.data.Low, self.data.Close, 21)  # SWEEP: 14->21
        self.vi_minus = self.I(vi_minus, self.data.High, self.data.Low, self.data.Close, 21)  # SWEEP: 14->21
        self.spread = self.I(lambda vp, vm: pd.Series(vp) - pd.Series(vm), self.vi_plus, self.vi_minus)
        self.spread_max9_prev = self.I(lambda x: pd.Series(x).rolling(9).max().shift(1), self.spread)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.low14 = self.I(lambda x: pd.Series(x).rolling(14).min().shift(1), self.data.Low)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        self.entry_price = None
        self.bars_held = 0
        self.units = 0

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # Initial entry
        if self.units == 0:
            spread_high = self.spread[-1] > self.spread_max9_prev[-1]
            trend_ok = self.data.Close[-1] > self.sma200[-1]
            volume_ok = self.data.Volume[-1] > 1.5 * self.vol_avg[-1]
            spread_ok = self.spread[-1] > 0.10  # SWEEP: 0.15->0.10
            if spread_ok and spread_high and trend_ok and volume_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 2.5 * atr
                raw_size = 0.005 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units = 1
                    self.entry_price = entry_price
                    self.bars_held = 0

        # Pyramid add
        elif self.units == 1:
            if self.position.pl > 0 and self.spread[-1] > 0:
                entry_price = self.data.Close[-1]
                stop_dist = 2.5 * atr
                raw_size = 0.005 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1

        # Exit logic
        if self.position:
            self.bars_held += 1
            crossover_bear = self.vi_minus[-1] > self.vi_plus[-1] and self.vi_minus[-2] <= self.vi_plus[-2]
            support_break = self.data.Close[-1] < self.low14[-1]
            if crossover_bear or support_break:
                self.position.close()
                self.entry_price = None
                self.units = 0
                self.bars_held = 0
                return
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None
                self.units = 0
                self.bars_held = 0
