# AcceleratingBreakdown - Sweep-Optimized (Feb 19, 2026)
# Batch 8 winner + manual sweep: 309 backtests
# Baseline: BTC S=1.059, avgS=0.670, avgR=27.6%, avgDD=-6.7%
# Optimized: stop 1.0->1.2 (+0.204 avgS), accel_lb 6->10 (+0.090 avgS)
# Result: avgS=1.011, avgR=45.7%, avgDD=-5.3%
#   BTC: +37.4%, S=0.957, DD=-5.5%
#   ETH: +69.5%, S=1.354, DD=-4.3%
#   SOL: +30.1%, S=0.722, DD=-6.1%
# Entry: SMA200 bear gate + ROC(10)<-2 + accelerating (ROC[-1]<ROC[-10]) + close<18-bar low + vol>2.0x
# Exit: SMA200 reversal, break-even at 1R, ROC-adaptive trail, 100-bar max hold

import pandas as pd
from backtesting import Strategy, Backtest

def ROC(close, period=10):
    close_pd = pd.Series(close)
    return (close_pd - close_pd.shift(period)) / close_pd.shift(period) * 100

def ATR(high, low, close, period=14):
    high_pd = pd.Series(high)
    low_pd = pd.Series(low)
    close_pd = pd.Series(close)
    tr1 = high_pd - low_pd
    tr2 = abs(high_pd - close_pd.shift(1))
    tr3 = abs(low_pd - close_pd.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class AcceleratingBreakdownStrategy(Strategy):
    # SWEEP-OPTIMIZED PARAMETERS
    STOP_MULT = 1.2        # was 1.0 -- sweep: avgS +0.204
    RISK_PCT = 0.01        # 1% risk per trade
    ROC_THRESH = -2.0      # ROC must be < -2%
    ACCEL_LB = 10          # was 6 -- sweep: avgS +0.090
    VOL_MULT = 2.0         # volume > 2.0x avg
    MAX_HOLD = 100         # max bars in trade
    TRAIL_BASE = 2.0       # default trail multiplier
    TRAIL_TIGHT = 1.5      # tight trail when ROC recovering

    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.roc = self.I(ROC, self.data.Close, 10)
        self.low18 = self.I(lambda x: pd.Series(x).shift(1).rolling(18).min(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None
        self.initial_risk_dist = None

    def next(self):
        if self.atr[-1] is None or pd.isna(self.atr[-1]) or self.atr[-1] <= 0:
            return

        # REVERSAL EXIT: Close if bear thesis breaks
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_risk_dist = None
                self.bars_held = 0
                return

        # Update bars held and lowest
        if self.position:
            self.bars_held += 1
            if self.lowest_since_entry is None or self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Calculate profit R
            profit_dist = self.entry_price - self.data.Close[-1]
            if self.initial_risk_dist and self.initial_risk_dist > 0:
                profit_r = profit_dist / self.initial_risk_dist
            else:
                profit_r = 0

            # Break-even at 1R
            if profit_r >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)

            # Trailing stop only activates at 1R+
            if profit_r >= 1.0:
                # ROC-adaptive: tighten trail if momentum recovering
                try:
                    roc_now = self.roc[-1]
                    roc_prev = self.roc[-self.ACCEL_LB]
                    if roc_now > roc_prev:
                        trail_mult = self.TRAIL_TIGHT
                    else:
                        trail_mult = self.TRAIL_BASE
                except Exception:
                    trail_mult = self.TRAIL_BASE
                new_trail = self.lowest_since_entry + trail_mult * self.atr[-1]
                if new_trail < self.trailing_stop:
                    self.trailing_stop = new_trail

            # Exit on trail hit
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_risk_dist = None
                self.bars_held = 0
                return

            # Max hold exit
            if self.bars_held >= self.MAX_HOLD:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_risk_dist = None
                self.bars_held = 0
                return
        else:
            self.bars_held = 0

        # Entry logic
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            roc_neg = self.roc[-1] < self.ROC_THRESH
            try:
                accel = self.roc[-1] < self.roc[-self.ACCEL_LB]
            except Exception:
                accel = False
            struct_break = self.data.Close[-1] < self.low18[-1]
            vol_ok = self.data.Volume[-1] > self.VOL_MULT * self.vol_avg[-1]

            if bear_ok and roc_neg and accel and struct_break and vol_ok:
                entry_price = self.data.Close[-1]
                atr = self.atr[-1]
                stop_dist = self.STOP_MULT * atr
                raw_size = self.RISK_PCT / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.initial_risk_dist = stop_dist
                    self.bars_held = 0
