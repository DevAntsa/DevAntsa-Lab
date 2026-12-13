import pandas as pd
from backtesting import Strategy, Backtest
import numpy as np

# ExpandingBodyBear (Batch 12, Sweep-Optimized, 180 backtests)
# SOL-4h: +18.4% S=1.065 DD=-2.9% 51 trades
# ETH-4h: +15.2% S=0.880 DD=-6.4% 69 trades
# BTC-4h: +7.4%  S=0.492 DD=-2.0% 62 trades
# Sweep changes from BEST baseline:
#   trail_mult: 2.0 -> 1.5 (tighter trail locks profits)
#   vol_sma_period: 20 -> 25 (smoother volume baseline)
#   risk_pct: 0.015 -> 0.007 (halved risk = DD compression)
#   atr_period: 14 -> 17 (smoother ATR for SOL)
# Entry: 2 consecutive expanding red bodies + Volume > 2.0x avg(25) + Close < SMA200

def ATR(high, low, close, period=17):
    high, low, close = pd.Series(high), pd.Series(low), pd.Series(close)
    prev_close = close.shift(1)
    tr = pd.concat([high - low, abs(high - prev_close), abs(low - prev_close)], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class ExpandingBodyBear(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(25).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None
        self.initial_stop_dist = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # REVERSAL EXIT: Close if bear thesis breaks
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_stop_dist = None
                self.bars_held = 0
                return

        # ENTRY: expanding red bodies + bear gate + volume
        if not self.position:
            body_n = abs(self.data.Close[-1] - self.data.Open[-1])
            body_n1 = abs(self.data.Close[-2] - self.data.Open[-2])
            body_n2 = abs(self.data.Close[-3] - self.data.Open[-3]) if len(self.data) > 3 else 0

            red_n = self.data.Close[-1] < self.data.Open[-1]
            red_n1 = self.data.Close[-2] < self.data.Open[-2]
            expanding = red_n and red_n1 and body_n > body_n1 > body_n2

            bear_ok = self.data.Close[-1] < self.sma200[-1]
            volume_ok = self.data.Volume[-1] > 2.0 * self.vol_avg[-1]

            if bear_ok and expanding and volume_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 1.5 * atr
                raw_size = 0.007 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.initial_stop_dist = stop_dist
                    self.bars_held = 0

        # TRAIL MANAGEMENT
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            irp = self.initial_stop_dist / self.entry_price if self.initial_stop_dist else 0.001
            r_mult = profit_pct / irp if irp > 0 else 0

            # Break-even at 1R
            if r_mult >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)

            # Trail at 1.5x ATR after breakeven
            if r_mult >= 1.0:
                new_trail = self.lowest_since_entry + 1.5 * self.atr[-1]
                if new_trail < self.trailing_stop:
                    self.trailing_stop = new_trail

            # Exit
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_stop_dist = None
                self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_stop_dist = None
                self.bars_held = 0

if __name__ == "__main__":
    import os
    data = pd.read_csv(r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data\SOL-USD-4h.csv')
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    keep = ['Open', 'High', 'Low', 'Close', 'Volume']
    data = data[[c for c in data.columns if c in keep]]
    bt = Backtest(data, ExpandingBodyBear, cash=1_000_000, commission=0.001)
    stats = bt.run()
    print(stats)
