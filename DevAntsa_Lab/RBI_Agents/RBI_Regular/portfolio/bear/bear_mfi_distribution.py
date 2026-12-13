import pandas as pd
from backtesting import Strategy, Backtest

# MFI Distribution Short (Sweep-Optimized, 297 backtests)
# ETH-4h: +40.4% S=1.12 DD=-4.01% 49 trades
# BTC-4h: +11.8% S=0.51 DD=-5.19% 42 trades
# SOL-4h: +19.0% S=0.61 DD=-4.66% 40 trades
# Sweep changes from OPT_v4 baseline:
#   mfi_thresh: 22 -> 26 (more entries, +0.137 avgS)
#   trail_m0: 1.8 -> 2.2 (wider initial trail, SOL +9%)
#   trail_m1: 1.4 -> 2.0 (wider mid trail, ETH +14%)
# Entry: MFI(17) < 26 oversold + Close < 21-bar low + Volume > 2.0x avg(23) + Close < SMA200

def MFI(high, low, close, volume, period=14):
    high, low, close, volume = pd.Series(high), pd.Series(low), pd.Series(close), pd.Series(volume)
    tp = (high + low + close) / 3
    mf = tp * volume
    pos_mf = mf.where(tp > tp.shift(1), 0).rolling(period).sum()
    neg_mf = mf.where(tp < tp.shift(1), 0).rolling(period).sum()
    mfi = 100 - (100 / (1 + pos_mf / neg_mf.replace(0, 1)))
    return mfi

def ATR(high, low, close, period=14):
    high, low, close = pd.Series(high), pd.Series(low), pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class MFIDistribution(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.mfi = self.I(MFI, self.data.High, self.data.Low, self.data.Close, self.data.Volume, 17)
        self.low_n = self.I(lambda x: pd.Series(x).rolling(21).min().shift(1), self.data.Low)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(23).mean(), self.data.Volume)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 16)
        self.entry_price = None
        self.initial_risk_pct = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None
        self.at_breakeven = False

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # REVERSAL EXIT: Close if bear thesis breaks
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self.entry_price = None
                self.initial_risk_pct = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                self.at_breakeven = False
                return

        # ENTRY (4 conditions, single unit, NO pyramid)
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            mfi_oversold = self.mfi[-1] < 26
            breakdown = self.data.Close[-1] < self.low_n[-1]
            volume_spike = self.data.Volume[-1] > 2.0 * self.vol_avg[-1]

            if bear_ok and mfi_oversold and breakdown and volume_spike:
                entry_price = self.data.Close[-1]
                stop_dist = 1.4 * atr
                raw_size = 0.015 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.initial_risk_pct = stop_dist / entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
                    self.at_breakeven = False

        # TRAIL MANAGEMENT
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            irp = self.initial_risk_pct if self.initial_risk_pct and self.initial_risk_pct > 0 else 0.001
            risk_multiples = profit_pct / irp

            # Break-even at 1R
            if not self.at_breakeven and risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)
                self.at_breakeven = True

            # Adaptive trail (sweep-optimized: 2.2x/2.0x/1.0x)
            if risk_multiples < 0.8:
                trail_mult = 2.2
            elif risk_multiples < 2.5:
                trail_mult = 2.0
            else:
                trail_mult = 1.0

            new_trail = self.lowest_since_entry + trail_mult * self.atr[-1]
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail

            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None
                self.initial_risk_pct = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                self.at_breakeven = False
            elif self.bars_held >= 120:
                self.position.close()
                self.entry_price = None
                self.initial_risk_pct = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                self.at_breakeven = False

if __name__ == "__main__":
    import os
    data = pd.read_csv(r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data\ETH-USD-4h.csv')
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    keep = ['Open', 'High', 'Low', 'Close', 'Volume']
    data = data[[c for c in data.columns if c in keep]]
    bt = Backtest(data, MFIDistribution, cash=1_000_000, commission=0.001)
    stats = bt.run()
    print(stats)
