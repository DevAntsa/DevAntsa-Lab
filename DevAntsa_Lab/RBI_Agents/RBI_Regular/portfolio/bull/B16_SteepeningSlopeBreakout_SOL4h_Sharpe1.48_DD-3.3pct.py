"""
B16 SteepeningSlopeBreakout - Sweep Optimized
Signal: EMA(21) slope steepening > 2x avg + volume > 2.0x + SMA200 trend
Best Asset: SOL-4h | Sharpe: 1.478 | DD: -3.3% | Return: +34.8% | Trades: 170
Cross-asset: BTC S=0.839 DD=-6.5%, ETH S=0.333 DD=-7.4%

Sweep: 87 backtests (60 single-axis + 27 combo)
Changes from baseline: slope_period 5->3, volume_mult 1.3->2.0, risk 0.7%->0.5%
Key findings:
  - slope_period=3: biggest Sharpe gain (+0.163), 3-bar EMA diff = ~12h momentum
  - volume_mult=2.0: ultra-selective, cuts DD from -9.2% to -5.3% alone
  - risk=0.5%: further DD protection without hurting Sharpe
  - SYNERGY: slope3+vol2.0+risk0.005 outperforms any 2-way combo
"""
import pandas as pd
from backtesting import Strategy

def ATR(high, low, close, period=14):
    high, low, close = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([high-low, abs(high-close.shift(1)), abs(low-close.shift(1))], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class B16_SteepeningSlopeBreakout(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.ema = self.I(lambda x: pd.Series(x).ewm(span=21).mean(), self.data.Close)
        # SWEEP: slope_period 5 -> 3 (3-bar EMA diff = ~12h momentum on 4h data)
        self.slope = self.I(lambda e: pd.Series(e).diff(3), self.ema)
        self.avg_slope = self.I(lambda s: pd.Series(s).rolling(20).mean(), self.slope)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda v: pd.Series(v).rolling(20).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr_val = self.atr[-1]
        if atr_val is None or atr_val != atr_val or atr_val <= 0:
            return

        can_add = self.units < self.MAX_UNITS
        if self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_add = False

        if can_add:
            if self.units == 0:
                entry_signal = (self.slope[-1] > 2.0 * self.avg_slope[-1] and
                                self.data.Close[-1] > self.ema[-1] and
                                self.data.Close[-1] > self.sma200[-1] and
                                # SWEEP: volume_mult 1.3 -> 2.0 (ultra-selective)
                                self.data.Volume[-1] > 2.0 * self.vol_avg[-1])
            else:
                entry_signal = self.slope[-1] > 1.5 * self.avg_slope[-1]

            if entry_signal:
                ep = self.data.Close[-1]
                sd = 2.5 * atr_val
                # SWEEP: risk 0.7% -> 0.5%
                raw_size = 0.005 / (sd / ep)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    if self.units == 1:
                        self.entry_price = ep
                        self.trailing_stop = ep - sd
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0

        # Signal exits
        if self.position and self.entry_price:
            sig_exit = (self.slope[-1] < self.avg_slope[-1] or
                        self.data.Close[-1] < self.ema[-1])
            if sig_exit:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        # Trailing stop
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 2.5 * atr_val / self.entry_price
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
                self.units = 0
                self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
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
        bt = Backtest(data, B16_SteepeningSlopeBreakout, cash=1_000_000, commission=0.001)
        stats = bt.run()
        print(f"{csv_file}: Return={float(stats['Return [%]']):.1f}% Sharpe={float(stats['Sharpe Ratio']):.3f} DD={float(stats['Max. Drawdown [%]']):.1f}% Trades={int(stats['# Trades'])}")
