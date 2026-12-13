# T17 BearishLowerHigh - Sweep-Optimized (B9 Sweep, 372 backtests)
# Best ETH combo: adx20+stop12 -> ETH S=1.444, R=+56.7%, DD=-3.4%
# Cross-asset: avgS=0.709, BTC S=0.273, SOL S=0.409
# Changes from baseline: adx_thresh 18->20, stop_mult 1.8->1.2
# Signal: Lower high + breakdown below 18-bar low + ADX>20 + RSI<45 + volume>2x
# Multi-exit: SMA200 reclaim OR close>EMA50*1.005 OR ADX<18 OR RSI>52

import pandas as pd
from backtesting import Strategy, Backtest

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def ADX_DI(high, low, close, period=14):
    high, low, close = pd.Series(high), pd.Series(low), pd.Series(close)
    plus_dm = high.diff(); minus_dm = -low.diff()
    plus_dm[plus_dm < 0] = 0; minus_dm[minus_dm < 0] = 0
    plus_dm[plus_dm < minus_dm] = 0; minus_dm[minus_dm < plus_dm] = 0
    tr = pd.concat([high-low, abs(high-close.shift(1)), abs(low-close.shift(1))], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    plus_di = 100 * plus_dm.rolling(period).mean() / atr
    minus_di = 100 * minus_dm.rolling(period).mean() / atr
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    adx = dx.rolling(period).mean()
    return adx, plus_di, minus_di

class T17_BearishLowerHigh(Strategy):
    MAX_UNITS = 1
    # SWEEP-OPTIMIZED PARAMS
    STOP_MULT = 1.2      # was 1.8 -> tighter stop helps ETH
    ADX_THRESH = 20       # was 18 -> more selective = higher ETH Sharpe (1.343->1.444)
    RISK_PCT = 0.01
    RSI_ENTRY = 45
    VOL_MULT = 2.0
    RSI_EXIT = 52
    ADX_EXIT = 18
    EMA_EXIT_MULT = 1.005

    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.adx, self.plus_di, self.minus_di = self.I(ADX_DI, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.lowest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return
        # MULTI-EXIT (check FIRST)
        if self.position and self.entry_price:
            cp = self.data.Close[-1]
            if cp >= self.sma200[-1] or cp > self.ema50[-1] * self.EMA_EXIT_MULT or self.adx[-1] < self.ADX_EXIT or self.rsi[-1] > self.RSI_EXIT:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.units = 0; self.bars_held = 0
                return
        # ENTRY
        can_enter = self.units < self.MAX_UNITS and not self.position
        if can_enter:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            lower_high = self.data.High[-1] < max(self.data.High[-11:-5])
            breakdown_ok = self.data.Close[-1] < min(self.data.Low[-18:-1])
            adx_strong = self.adx[-1] > self.ADX_THRESH
            rsi_oversold = self.rsi[-1] < self.RSI_ENTRY
            volume_ok = self.data.Volume[-1] > self.VOL_MULT * self.vol_avg[-1]
            if bear_ok and lower_high and breakdown_ok and adx_strong and rsi_oversold and volume_ok:
                ep = self.data.Close[-1]
                sd = self.STOP_MULT * atr
                raw_size = self.RISK_PCT / (sd / ep)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.units += 1
                    self.entry_price = ep
                    self.trailing_stop = ep + sd
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
        # TRAIL
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            ir = self.STOP_MULT * atr / self.entry_price
            rm = profit_pct / max(ir, 0.001)
            if rm >= 2.5:
                tm = 1.5
            elif rm >= 0.8:
                tm = 1.5
            else:
                tm = 2.0
            new_trail = self.lowest_since_entry + tm * self.atr[-1]
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail
            if rm >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.units = 0; self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.units = 0; self.bars_held = 0
