"""
CB51_S2 — Weekly Donchian Trend
Untouched timeframe. Resample 4h to weekly, enter on new N-week high + ADX floor.
Expected: low trade count (15-30 over 5yr) but long holds. Sharpe target 0.8+.
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'


def calc_atr(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, (h-c.shift(1)).abs(), (l-c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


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


def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()


def calc_prev_high(high, period):
    return pd.Series(high).shift(1).rolling(period).max()


def load_weekly(asset_key):
    """Resample 4h OHLCV to weekly."""
    df = pd.read_csv(os.path.join(DATA_DIR, f'{asset_key}-USD-4h.csv'), parse_dates=['datetime']).rename(
        columns={'datetime': 'Date', 'open': 'Open', 'high': 'High',
                 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}).set_index('Date')
    df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()
    weekly = df.resample('W-MON').agg({
        'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last', 'Volume': 'sum'
    }).dropna()
    return weekly


class WeeklyDonchian(Strategy):
    DONCHIAN_PERIOD = 10   # 10-week lookback
    SMA_TREND = 20         # 20-week SMA
    ATR_PERIOD = 10        # 10-week ATR
    ADX_PERIOD = 10        # 10-week ADX
    ADX_FLOOR = 25
    STOP_MULT = 2.0
    TRAIL_MULT = 2.5
    RISK_PCT = 0.020
    POS_CAP = 0.5
    MAX_HOLD = 30          # 30 weeks = ~7 months
    BE_R = 1.0

    def init(self):
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, self.ADX_PERIOD)
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.prev_high = self.I(calc_prev_high, self.data.High, self.DONCHIAN_PERIOD)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.highest = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0

    def next(self):
        atr = self.atr[-1]
        if atr != atr or atr <= 0 or self.adx[-1] != self.adx[-1] or self.sma_trend[-1] != self.sma_trend[-1] or self.prev_high[-1] != self.prev_high[-1]:
            return
        price = self.data.Close[-1]
        high = self.data.High[-1]

        if self.position:
            self.bars_held += 1
            if price > self.highest:
                self.highest = price
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
            if r_mult >= self.BE_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            trail = self.highest - self.TRAIL_MULT * atr
            if trail > self.stop_price:
                self.stop_price = trail
            # Exit conditions
            if (self.bars_held >= self.MAX_HOLD
                    or self.data.Low[-1] <= self.stop_price
                    or price < self.sma_trend[-1]):
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.highest = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
            return

        # Entry gates
        if price <= self.sma_trend[-1]:
            return
        if self.adx[-1] < self.ADX_FLOOR:
            return
        if high <= self.prev_high[-1]:
            return

        stop_dist = self.STOP_MULT * atr
        if stop_dist <= 0:
            return
        raw_size = self.RISK_PCT / (stop_dist / price)
        size = max(0.01, min(self.POS_CAP, raw_size))
        if 0 < size < 1:
            self.buy(size=size)
            self.entry_price = price
            self.stop_price = price - stop_dist
            self.highest = price
            self.bars_held = 0
            self.initial_risk = stop_dist


if __name__ == "__main__":
    print("=" * 70)
    print("  CB51_S2 Weekly Donchian Trend -- BTC/ETH/SOL")
    print("=" * 70)

    for asset in ['BTC', 'ETH', 'SOL']:
        df = load_weekly(asset)
        print(f"\n--- {asset} weekly: {len(df)} bars, {df.index.min()} -> {df.index.max()}")
        bt = Backtest(df, WeeklyDonchian, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()
        ret = stats['Return [%]']
        sh = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
        bh = stats.get('Buy & Hold Return [%]', 0)
        print(f"  Ret={ret:+.1f}%  S={sh:.2f}  DD={dd:.1f}%  T={trades}  WR={wr:.1f}%  B&H={bh:+.1f}%")
