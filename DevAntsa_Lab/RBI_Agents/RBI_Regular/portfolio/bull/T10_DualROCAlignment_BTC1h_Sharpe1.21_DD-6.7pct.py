# T10 DualROCAlignment - Sweep-Optimized (B10 Sweep, ~288 backtests)
# Best BTC combo: AB (roc_fast_period=8, stop_mult=1.5) -> BTC S=1.212, R=+61.6%, DD=-6.7%
# Cross-asset: avgS=0.714, ETH S=0.212, SOL S=0.717
# Changes from baseline: roc_fast_period 6->8, stop_mult 2.0->1.5
# Signal: Dual ROC alignment + EMA stack + SMA(240) + volume 3.0x gate
# Exit: Fast ROC < 0 OR close < SMA(240) OR adaptive trail OR max hold
# Validation: BTC MARGINAL (WF 6/9, WFO 1/3, OOS FAIL -- weaker than T07/T09)
# NOTE: Uses 1h data (not 4h)
import pandas as pd
from backtesting import Strategy

def ATR(high, low, close, period=17):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def EMA(close, period):
    return pd.Series(close).ewm(span=period).mean()

class T10_DualROCAlignment(Strategy):
    MAX_UNITS = 3
    ROC_FAST_PERIOD = 8    # was 6 -> slower ROC catches sustained moves, not just spikes
    STOP_MULT = 1.5        # was 2.0 -> tighter stop cuts losers faster

    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.sma = self.I(lambda x: pd.Series(x).rolling(240).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)
        self.roc_f = self.I(lambda x: pd.Series(x).pct_change(self.ROC_FAST_PERIOD), self.data.Close)
        self.roc_s = self.I(lambda x: pd.Series(x).pct_change(17), self.data.Close)
        self.ema_f = self.I(EMA, self.data.Close, 14)
        self.ema_s = self.I(EMA, self.data.Close, 31)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or pd.isna(atr) or atr <= 0:
            return

        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            trend_ok = self.data.Close[-1] > self.sma[-1]
            momentum = self.roc_f[-1] > 0.02 and self.roc_s[-1] > 0
            alignment = self.roc_f[-1] > self.roc_s[-1]
            volume_ok = self.data.Volume[-1] > 3.0 * self.vol_avg[-1]
            ema_ok = self.ema_f[-1] > self.ema_s[-1]

            if trend_ok and momentum and alignment and volume_ok and ema_ok:
                price = self.data.Close[-1]
                stop_dist = self.STOP_MULT * atr
                raw_size = 0.005 / (stop_dist / price)
                size = max(0.005, min(0.25, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    if self.units == 1:
                        self.entry_price = price
                        self.trailing_stop = price - stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0

        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = self.STOP_MULT * atr / self.entry_price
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
                self._reset()
            elif self.roc_f[-1] < 0 or self.data.Close[-1] < self.sma[-1]:
                self.position.close()
                self._reset()
            elif self.bars_held >= 200:
                self.position.close()
                self._reset()

    def _reset(self):
        self.entry_price = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.units = 0
        self.bars_held = 0
