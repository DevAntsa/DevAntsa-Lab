"""
CB51_S3 — 1h CCI Mean Reversion (port CB29_S2 architecture to 1h)
Tests whether the proven 4h CCI oversold recovery signal survives on 1h.
1h = 4x more bars than 4h. If signal holds, trade count multiplies 3-4x
producing a different-bars-same-signal diversifier.

Risk: 1h noise could kill the edge (CCI mean reversion often fails <4h).
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'


def calc_adx(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, abs(h-c.shift(1)), abs(l-c.shift(1))], axis=1).max(axis=1)
    plus_dm = ((h - h.shift(1)).clip(lower=0)).where((h - h.shift(1)) > (l.shift(1) - l), 0)
    minus_dm = ((l.shift(1) - l).clip(lower=0)).where((l.shift(1) - l) > (h - h.shift(1)), 0)
    atr = tr.rolling(period).mean()
    plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    return dx.rolling(period).mean()

def calc_atr(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, abs(h-c.shift(1)), abs(l-c.shift(1))], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def calc_cci(high, low, close, period=20):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tp = (h + l + c) / 3
    sma_tp = tp.rolling(period).mean()
    mean_dev = tp.rolling(period).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    return (tp - sma_tp) / (0.015 * mean_dev.clip(lower=0.0001))

def calc_cci_min(high, low, close, period=20, lookback=5):
    return calc_cci(high, low, close, period).rolling(lookback).min()

def calc_cci_shift(high, low, close, period=20, shift=2):
    return calc_cci(high, low, close, period).shift(shift)

def calc_sma(close, period=200):
    return pd.Series(close).rolling(period).mean()


class OneHourCCI(Strategy):
    # CCI entry (same thresholds as CB29_S2 "vol" regime)
    CCI_OVERSOLD = -80
    CCI_RECOVERY = -15
    CCI_VELOCITY = 70
    CCI_VEL_BARS = 2
    CCI_LOOKBACK = 5
    # Exit / risk
    ADX_CEIL = 28
    STOP_MULT = 1.5
    BE_R = 0.8
    TRAIL_START = 2.0
    TRAIL_END = 0.7
    MAX_HOLD = 12     # 12 hours (matches 4h strategy 12-bar hold = 48 hours? scale to 1h = 12h)
    CCI_EXIT = 190
    RSI_EXIT = 68
    RISK_PCT = 0.010  # lower risk since more trades expected

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, 20)
        self.cci_min5 = self.I(calc_cci_min, self.data.High, self.data.Low, self.data.Close, 20, self.CCI_LOOKBACK)
        self.cci_prev = self.I(calc_cci_shift, self.data.High, self.data.Low, self.data.Close, 20, self.CCI_VEL_BARS)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trail_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0

    def next(self):
        if any(v != v for v in [self.sma200[-1], self.adx[-1], self.atr[-1],
                                 self.rsi[-1], self.cci[-1], self.cci_min5[-1], self.cci_prev[-1]]):
            return
        atr = self.atr[-1]
        if atr <= 0:
            return
        price = self.data.Close[-1]

        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
            if r_mult >= self.BE_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            # Time-decay trail
            decay = min(self.bars_held / self.MAX_HOLD, 1.0)
            trail_mult = self.TRAIL_START - (self.TRAIL_START - self.TRAIL_END) * decay
            trail = price - trail_mult * atr
            if trail > self.trail_stop:
                self.trail_stop = trail
            effective_stop = max(self.stop_price, self.trail_stop)

            exit_reason = None
            if price <= effective_stop:
                exit_reason = 'stop'
            elif self.cci[-1] > self.CCI_EXIT:
                exit_reason = 'cci_exit'
            elif self.rsi[-1] > self.RSI_EXIT:
                exit_reason = 'rsi_exit'
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = 'max_hold'
            elif price < self.sma200[-1]:
                exit_reason = 'sma200'

            if exit_reason:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trail_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
            return

        # Entry
        if price <= self.sma200[-1]:
            return
        if self.adx[-1] >= self.ADX_CEIL:
            return
        if not (self.cci_min5[-1] < self.CCI_OVERSOLD and self.cci[-1] > self.CCI_RECOVERY
                and (self.cci[-1] - self.cci_prev[-1]) >= self.CCI_VELOCITY):
            return

        stop_dist = self.STOP_MULT * atr
        if stop_dist <= 0:
            return
        raw_size = self.RISK_PCT / (stop_dist / price)
        size = max(0.01, min(0.5, raw_size))
        if 0 < size < 1:
            self.buy(size=size)
            self.entry_price = price
            self.stop_price = price - stop_dist
            self.trail_stop = price - self.TRAIL_START * atr
            self.bars_held = 0
            self.initial_risk = stop_dist


if __name__ == "__main__":
    print("=" * 70)
    print("  CB51_S3 1h CCI Mean Reversion -- port CB29_S2 to 1h")
    print("=" * 70)

    for asset in ['BTC', 'ETH', 'SOL']:
        try:
            df = pd.read_csv(os.path.join(DATA_DIR, f'{asset}-USD-1h.csv'), parse_dates=['datetime']).rename(
                columns={'datetime': 'Date', 'open': 'Open', 'high': 'High',
                         'low': 'Low', 'close': 'Close', 'volume': 'Volume'}).set_index('Date')
            df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()
            print(f"\n--- {asset} 1h: {len(df)} bars ({df.index.min()} -> {df.index.max()})")
            bt = Backtest(df, OneHourCCI, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run()
            ret = stats['Return [%]']
            sh = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
            print(f"  Ret={ret:+.1f}%  S={sh:.2f}  DD={dd:.1f}%  T={trades}  WR={wr:.1f}%")
        except Exception as e:
            print(f"  ERROR {asset}: {e}")
