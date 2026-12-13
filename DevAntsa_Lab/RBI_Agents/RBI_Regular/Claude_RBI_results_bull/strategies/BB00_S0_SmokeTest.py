"""
RBI Bull Smoke Test -- Simple SMA Crossover
Verifies the execution pipeline works: data loading, backtesting.py, multi-asset.
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy


def calc_sma(data, period):
    s = pd.Series(data)
    return s.rolling(period).mean()


def calc_atr(high, low, close, period=14):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


class SmaCrossoverSmokeTest(Strategy):
    SMA_FAST = 50
    SMA_SLOW = 200
    RISK_PCT = 0.02
    ATR_STOP_MULT = 1.5

    def init(self):
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.sma_slow = self.I(calc_sma, self.data.Close, self.SMA_SLOW)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = 0
        self.trailing_stop = 0
        self.bars_held = 0

    def next(self):
        atr = self.atr[-1]
        if atr != atr or atr <= 0:
            return

        price = self.data.Close[-1]

        if self.position:
            self.bars_held += 1
            # Update trailing stop
            new_trail = price - 2.0 * atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail
            # Exit conditions
            if price < self.trailing_stop:
                self.position.close()
                self.entry_price = 0
                self.trailing_stop = 0
                self.bars_held = 0
            elif self.bars_held > 30:
                self.position.close()
                self.entry_price = 0
                self.trailing_stop = 0
                self.bars_held = 0
        else:
            # Entry: fast SMA crosses above slow SMA, price above SMA200
            if (self.sma_fast[-2] < self.sma_slow[-2] and
                    self.sma_fast[-1] > self.sma_slow[-1] and
                    price > self.sma_slow[-1]):
                stop_dist = self.ATR_STOP_MULT * atr
                if stop_dist <= 0:
                    return
                raw_size = self.RISK_PCT / (stop_dist / price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.entry_price = price
                    self.trailing_stop = price - stop_dist
                    self.bars_held = 0


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"Found {len(files_4h)} 4h data files: {files_4h}")
    print("=" * 70)

    for fname in sorted(files_4h):
        fpath = os.path.join(DATA_DIR, fname)
        df = pd.read_csv(fpath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        asset = fname.replace('.csv', '')
        print(f"\n--- {asset} ---")
        print(f"  Date range: {df.index[0]} to {df.index[-1]}")
        print(f"  Bars: {len(df)}")

        bt = Backtest(df, SmaCrossoverSmokeTest, cash=1_000_000, commission=0.001, exclusive_orders=False)
        stats = bt.run()

        print(f"  Return: {stats['Return [%]']:.2f}%")
        print(f"  Sharpe: {stats['Sharpe Ratio']:.4f}" if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else "  Sharpe: NaN")
        print(f"  Max DD: {stats['Max. Drawdown [%]']:.2f}%")
        print(f"  Trades: {stats['# Trades']}")
        wr = stats['Win Rate [%]']
        print(f"  Win Rate: {wr:.1f}%" if wr == wr else "  Win Rate: NaN")

    print("\n" + "=" * 70)
    print("SMOKE TEST COMPLETE -- Pipeline works!")
