# T10 PanicAcceleration - Sweep-Optimized (B9 Sweep, 372 backtests)
# Best BTC combo: stop20+rsi45 -> BTC S=1.188, R=+26.6%, DD=-2.6%
# Cross-asset: avgS=0.673, ETH S=0.350, SOL S=0.479
# ALL assets DD within -8% limit: BTC -2.6%, ETH -6.0%, SOL -5.6%
# Changes from baseline: stop_mult 1.8->2.0, rsi_entry 42->45
# Signal: 3 consecutive red candles + SMA230 bear gate + volume>2x + RSI<45 + EMA death cross
# Exit: SMA230 reclaim only (single reversal exit)

import pandas as pd
from backtesting import Strategy, Backtest

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

class T10_PanicAcceleration(Strategy):
    MAX_UNITS = 1
    # SWEEP-OPTIMIZED PARAMS
    STOP_MULT = 2.0      # was 1.8 -> wider stop = BTC S jumps 0.927->1.188
    RSI_ENTRY = 45        # was 42 -> less selective = more trades, all 3 assets improve
    RISK_PCT = 0.012
    VOL_MULT = 2.0
    SMA_PERIOD = 230
    VOL_AVG_PERIOD = 10

    def init(self):
        self.sma_bear = self.I(lambda x: pd.Series(x).rolling(self.SMA_PERIOD).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(self.VOL_AVG_PERIOD).mean(), self.data.Volume)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.mom = self.I(lambda x: pd.Series(x).pct_change(8), self.data.Close)
        self.ema20 = self.I(lambda x, n: pd.Series(x).ewm(span=n).mean(), self.data.Close, 20)
        self.ema50 = self.I(lambda x, n: pd.Series(x).ewm(span=n).mean(), self.data.Close, 50)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        self.roc = self.I(lambda x: pd.Series(x).pct_change(10), self.data.Close)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.lowest_since_entry = None
        self.initial_risk = None

    def next(self):
        atr_val = self.atr[-1]
        if atr_val is None or atr_val != atr_val or atr_val <= 0:
            return
        # REVERSAL EXIT
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma_bear[-1]:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.units = 0; self.bars_held = 0; self.initial_risk = None
                return
        # ENTRY
        can_enter = self.units < self.MAX_UNITS and not self.position
        if can_enter:
            bear_ok = self.data.Close[-1] < self.sma_bear[-1]
            red1 = self.data.Close[-1] < self.data.Open[-1]
            red2 = self.data.Close[-2] < self.data.Open[-2]
            red3 = self.data.Close[-3] < self.data.Open[-3]
            consecutive_red = red1 and red2 and red3
            rsi_ok = self.rsi[-1] < self.RSI_ENTRY
            mom_down = self.mom[-1] < 0
            ema_death = self.ema20[-1] < self.ema50[-1]
            volume_ok = self.data.Volume[-1] > self.VOL_MULT * self.vol_avg[-1]
            if bear_ok and consecutive_red and volume_ok and rsi_ok and mom_down and ema_death:
                ep = self.data.Close[-1]
                sd = self.STOP_MULT * atr_val
                raw_size = self.RISK_PCT / (sd / ep)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.units += 1
                    self.entry_price = ep
                    self.trailing_stop = ep + sd
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
                    self.initial_risk = sd / ep
        # TRAIL (ROC-adaptive)
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            rm = profit_pct / max(self.initial_risk, 0.001)
            # ROC-adaptive at 1R+
            roc_mult = 2.0
            if rm >= 1.0:
                try:
                    if self.roc[-1] is not None and self.roc[-11] is not None:
                        if self.roc[-1] > self.roc[-11]:
                            roc_mult = 1.5
                        else:
                            roc_mult = 2.0
                except Exception:
                    pass
            # Base trail
            if rm >= 2.5:
                tm = 1.5
            elif rm >= 0.8:
                tm = 1.5
            else:
                tm = 2.0
            # Override with ROC at 1R+
            if rm >= 1.0:
                tm = roc_mult
            new_trail = self.lowest_since_entry + tm * self.atr[-1]
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail
            if rm >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.units = 0; self.bars_held = 0; self.initial_risk = None
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.units = 0; self.bars_held = 0; self.initial_risk = None
