"""
B16 StructuralReclaim - Sweep Optimized
Signal: Price breaks below 30-bar high then reclaims within 3 bars + EMA stack + SMA200
Best Asset: BTC-4h | Sharpe: 1.150 | DD: -3.7% | Return: +30.6% | Trades: 186
Cross-asset: SOL S=0.802 DD=-7.3%, ETH S=0.413 DD=-5.2%

Sweep: 114 backtests (90 single-axis + 24 combo)
Changes from baseline: risk 0.7%->0.5%, hh_ll_period 20->30
Key findings:
  - risk=0.005: ONLY axis qualifying both BTC+SOL (SOL DD -10.0% -> -7.4%)
  - hh_ll_period=30: biggest BTC Sharpe gain (+0.172), wider structural levels
  - breakdown_window=3 is CRITICAL: any change destroys SOL (-0.5 Sharpe)
  - max_hold: ZERO EFFECT (never triggers in practice)
  - adx_exit=18: baseline optimal (all alternatives worse)
"""
import pandas as pd
import numpy as np
from backtesting import Strategy

def ATR(high, low, close, period=14):
    high, low, close = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([high-low, abs(high-close.shift(1)), abs(low-close.shift(1))], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def di_spread(high, low, close, period=14):
    high, low, close = pd.Series(high), pd.Series(low), pd.Series(close)
    dm_plus = high - high.shift(1)
    dm_minus = low.shift(1) - low
    tr_raw = pd.concat([high-low, abs(high-close.shift(1)), abs(low-close.shift(1))], axis=1).max(axis=1)
    tr_smooth = tr_raw.ewm(alpha=1/period, adjust=False).mean()
    plus_dm = pd.Series(np.where((dm_plus > dm_minus) & (dm_plus > 0), dm_plus, 0.0), index=high.index)
    minus_dm = pd.Series(np.where((dm_minus > dm_plus) & (dm_minus > 0), dm_minus, 0.0), index=high.index)
    plus_di = 100 * (plus_dm.ewm(alpha=1/period, adjust=False).mean() / tr_smooth)
    minus_di = 100 * (minus_dm.ewm(alpha=1/period, adjust=False).mean() / tr_smooth)
    return abs(plus_di - minus_di)

def adx_func(high, low, close, period=14):
    high, low, close = pd.Series(high), pd.Series(low), pd.Series(close)
    dm_plus = high - high.shift(1)
    dm_minus = low.shift(1) - low
    tr_raw = pd.concat([high-low, abs(high-close.shift(1)), abs(low-close.shift(1))], axis=1).max(axis=1)
    tr_smooth = tr_raw.ewm(alpha=1/period, adjust=False).mean()
    plus_dm = pd.Series(np.where((dm_plus > dm_minus) & (dm_plus > 0), dm_plus, 0.0), index=high.index)
    minus_dm = pd.Series(np.where((dm_minus > dm_plus) & (dm_minus > 0), dm_minus, 0.0), index=high.index)
    plus_di = 100 * (plus_dm.ewm(alpha=1/period, adjust=False).mean() / tr_smooth)
    minus_di = 100 * (minus_dm.ewm(alpha=1/period, adjust=False).mean() / tr_smooth)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di + 1e-10)
    return dx.ewm(alpha=1/period, adjust=False).mean()

class B16_StructuralReclaim(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close)
        # SWEEP: hh_ll_period 20 -> 30 (wider structural levels, BTC S +0.172)
        self.hh = self.I(lambda x: pd.Series(x).rolling(30).max(), self.data.High)
        self.ll = self.I(lambda x: pd.Series(x).rolling(30).min(), self.data.Low)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema14 = self.I(lambda x: pd.Series(x).ewm(span=14).mean(), self.data.Close)
        self.ema34 = self.I(lambda x: pd.Series(x).ewm(span=34).mean(), self.data.Close)
        self.di_sp = self.I(di_spread, self.data.High, self.data.Low, self.data.Close, period=14)
        self.adx_ind = self.I(adx_func, self.data.High, self.data.Low, self.data.Close, period=14)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        self.breakdown_level = None
        self.bars_since_bd = 0
        self.reclaimed_level = None
        self.consec_above = 0

    def next(self):
        if len(self.data) < 200:
            return
        atr_val = self.atr[-1]
        if atr_val is None or pd.isna(atr_val) or atr_val <= 0:
            return

        cc = self.data.Close[-1]
        ch = self.data.High[-1]
        cl = self.data.Low[-1]

        # Breakdown tracking (CRITICAL: window=3 must not change)
        if self.breakdown_level is not None:
            self.bars_since_bd += 1
            if self.bars_since_bd > 3:
                self.breakdown_level = None
                self.bars_since_bd = 0
        else:
            if len(self.data) > 30 and not pd.isna(self.hh[-2]):
                if cc < self.hh[-2]:
                    self.breakdown_level = self.hh[-2]
                    self.bars_since_bd = 0

        # Signal exits
        if self.position and self.entry_price is not None:
            sig_exit = False
            if cc < self.ll[-1]:
                sig_exit = True
            if self.reclaimed_level is not None and cc < self.reclaimed_level:
                sig_exit = True
            if (not pd.isna(self.ema14[-2]) and not pd.isna(self.ema34[-2]) and
                not pd.isna(self.ema14[-1]) and not pd.isna(self.ema34[-1])):
                if self.ema14[-2] >= self.ema34[-2] and self.ema14[-1] < self.ema34[-1]:
                    sig_exit = True
            if not pd.isna(self.di_sp[-1]) and self.di_sp[-1] < 5:
                sig_exit = True
            if not pd.isna(self.adx_ind[-1]) and self.adx_ind[-1] < 18:
                sig_exit = True
            if sig_exit:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.reclaimed_level = None
                self.consec_above = 0
                self.bars_held = 0
                self.breakdown_level = None
                return

        if self.position:
            self.bars_held += 1
        else:
            self.bars_held = 0

        # Unit 1: Reclaim entry
        if (self.units == 0 and self.breakdown_level is not None and
            self.bars_since_bd <= 3 and cc > self.breakdown_level):
            trend_ok = cc > self.sma200[-1]
            ema_ok = self.ema14[-1] > self.ema34[-1]
            if trend_ok and ema_ok and not pd.isna(self.sma200[-1]) and not pd.isna(self.ema14[-1]) and not pd.isna(self.ema34[-1]):
                # SWEEP: risk 0.7% -> 0.5%
                sd = 2.0 * atr_val
                raw_size = 0.005 / (sd / cc)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.units = 1
                    self.entry_price = cc
                    self.trailing_stop = cc - sd
                    self.highest_since_entry = ch
                    self.bars_held = 0
                    self.reclaimed_level = self.breakdown_level
                    self.consec_above = 1
                    self.breakdown_level = None
                    self.bars_since_bd = 0

        # Pyramid: Unit 2
        if self.units == 1 and self.position and self.position.is_long and self.position.pl > 0:
            if cc > self.reclaimed_level:
                self.consec_above += 1
            else:
                self.consec_above = 0
            if self.consec_above >= 3 and self.units < self.MAX_UNITS:
                sd = 2.0 * atr_val
                raw_size = 0.005 / (sd / cc)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1

        # Trailing stop
        if self.position and self.entry_price is not None:
            if ch > self.highest_since_entry:
                self.highest_since_entry = ch

            profit_pct = (cc - self.entry_price) / self.entry_price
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

            if cl <= self.trailing_stop:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.reclaimed_level = None
                self.consec_above = 0
                self.bars_held = 0
                self.breakdown_level = None
                return
            elif self.bars_held >= 100:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.reclaimed_level = None
                self.consec_above = 0
                self.bars_held = 0
                self.breakdown_level = None
                return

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
        bt = Backtest(data, B16_StructuralReclaim, cash=1_000_000, commission=0.001)
        stats = bt.run()
        print(f"{csv_file}: Return={float(stats['Return [%]']):.1f}% Sharpe={float(stats['Sharpe Ratio']):.3f} DD={float(stats['Max. Drawdown [%]']):.1f}% Trades={int(stats['# Trades'])}")
