"""
B16 VolumePrecursor - Sweep Optimized
Signal: OBV 12-bar max + price near 30-bar high + SMA50/200 trend
Best Asset: BTC-4h | Sharpe: 1.029 | DD: -6.6% | Return: +35.4% | Trades: 337
Cross-asset: SOL S=1.040 DD=-7.0%, ETH S=0.665 DD=-8.1%

Sweep: 102 backtests (75 single-axis + 27 combo)
Changes from baseline: risk 0.7%->0.4%, obv_lookback 15->12, high_low_lookback 25->30
Key findings:
  - risk=0.004: only axis fixing BTC DD (-14.4% -> -8.7%)
  - obv_lookback=12: biggest Sharpe gain (+0.164 SOL), more recent OBV peak detection
  - high_low_lookback=30: wider price structure pushes BTC S over 1.0
  - obv_min_lookback + max_hold: ZERO EFFECT (dead axes, never trigger)
"""
import pandas as pd
from backtesting import Strategy

def calculate_obv(close, volume):
    close, volume = pd.Series(close), pd.Series(volume)
    obv = pd.Series(index=close.index, dtype=float)
    if len(close) > 0:
        obv.iloc[0] = 0.0
    for i in range(1, len(close)):
        if close.iloc[i] > close.iloc[i-1]:
            obv.iloc[i] = obv.iloc[i-1] + volume.iloc[i]
        elif close.iloc[i] < close.iloc[i-1]:
            obv.iloc[i] = obv.iloc[i-1] - volume.iloc[i]
        else:
            obv.iloc[i] = obv.iloc[i-1]
    return obv

class B16_VolumePrecursor(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.sma50 = self.I(lambda x: pd.Series(x).rolling(50).mean(), self.data.Close)
        self.obv = self.I(calculate_obv, self.data.Close, self.data.Volume)
        # SWEEP: obv_lookback 15 -> 12 (more recent peak, +0.164 SOL Sharpe)
        self.obv_max = self.I(lambda x: pd.Series(x).rolling(12).max(), self.obv)
        self.obv_min = self.I(lambda x: pd.Series(x).rolling(15).min(), self.obv)
        # SWEEP: high_low_lookback 25 -> 30 (wider structure, BTC S 0.976->1.029)
        self.high_r = self.I(lambda x: pd.Series(x).rolling(30).max(), self.data.High)
        self.low_r = self.I(lambda x: pd.Series(x).rolling(30).min(), self.data.Low)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        self.entry_high = None

    def next(self):
        atr_val = self.atr[-1]
        if pd.isna(atr_val) or atr_val != atr_val or atr_val <= 0:
            return

        # Signal exits
        if self.position and self.entry_price:
            sig_exit = False
            if not pd.isna(self.obv_min[-1]) and self.obv[-1] < self.obv_min[-1]:
                sig_exit = True
            if not pd.isna(self.low_r[-1]) and self.data.Close[-1] < self.low_r[-1]:
                sig_exit = True
            if not pd.isna(self.sma50[-1]) and self.data.Close[-1] < self.sma50[-1]:
                sig_exit = True
            if sig_exit:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.entry_high = None
                self.units = 0
                self.bars_held = 0
                return

        # Entry
        ep = self.data.Close[-1]
        # SWEEP: stop_mult stays 2.0x (baseline optimal)
        sd = 2.0 * atr_val
        # SWEEP: risk 0.7% -> 0.4% (fixes DD from -14.4% to -6.6%)
        raw_size = 0.004 / (sd / ep)
        size = max(0.01, min(0.5, raw_size))
        if 0 < size < 1:
            if self.units == 0:
                obv_hi = not pd.isna(self.obv_max[-1]) and self.obv[-1] >= self.obv_max[-1]
                near_hi = not pd.isna(self.high_r[-1]) and self.high_r[-1] * 0.98 <= ep <= self.high_r[-1]
                trend_ok = not pd.isna(self.sma50[-1]) and not pd.isna(self.sma200[-1]) and ep > self.sma50[-1] and ep > self.sma200[-1]
                if obv_hi and near_hi and trend_ok:
                    self.buy(size=size)
                    self.units += 1
                    self.entry_price = ep
                    self.trailing_stop = ep - sd
                    self.highest_since_entry = self.data.High[-1]
                    self.entry_high = self.high_r[-1]
                    self.bars_held = 0
            elif self.units == 1 and self.units < self.MAX_UNITS:
                if self.position.pl > 0 and ep > self.entry_high:
                    self.buy(size=size)
                    self.units += 1

        # Trailing stop
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 2.0 * atr_val / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            if risk_multiples >= 3.0:
                trail_mult = 2.0
            elif risk_multiples >= 1.5:
                trail_mult = 2.5
            else:
                trail_mult = 3.0

            new_trail = self.highest_since_entry - trail_mult * atr_val
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.entry_high = None
                self.units = 0
                self.bars_held = 0
            elif self.bars_held >= 120:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.entry_high = None
                self.units = 0
                self.bars_held = 0

if __name__ == "__main__":
    import os
    from backtesting import Backtest

    data_dir = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    csv_files = [f for f in os.listdir(data_dir) if f.endswith('.csv') and '4h' in f]

    for csv_file in csv_files:
        data = pd.read_csv(os.path.join(data_dir, csv_file))
        data['datetime'] = pd.to_datetime(data['datetime'])
        data = data.set_index('datetime')
        data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']
        bt = Backtest(data, B16_VolumePrecursor, cash=1_000_000, commission=0.001)
        stats = bt.run()
        print(f"{csv_file}: Return={float(stats['Return [%]']):.1f}% Sharpe={float(stats['Sharpe Ratio']):.3f} DD={float(stats['Max. Drawdown [%]']):.1f}% Trades={int(stats['# Trades'])}")
