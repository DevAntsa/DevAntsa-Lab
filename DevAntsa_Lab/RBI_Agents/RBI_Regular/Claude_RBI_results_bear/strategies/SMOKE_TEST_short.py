"""
SMOKE TEST: Minimal SHORT strategy to verify execution pipeline.
- SMA crossover SHORT: sell when fast SMA crosses below slow SMA, close < SMA200
- Tests that self.sell() opens shorts correctly
- Tests trailing stop mechanics for shorts (moves DOWN)
- Tests position.is_short, position.close()
- Tests multi-asset execution
NOT a real strategy -- just pipeline validation.
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import warnings
warnings.filterwarnings('ignore')


# ── Helper functions (OUTSIDE class) ──────────────────────────────────

def calc_sma(data, period):
    """Simple Moving Average"""
    s = pd.Series(data)
    return s.rolling(period, min_periods=period).mean()

def calc_atr(high, low, close, period=14):
    """Average True Range"""
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    return tr.rolling(period, min_periods=period).mean()


# ── Strategy ──────────────────────────────────────────────────────────

class SmokeTestShort(Strategy):
    # Parameters
    FAST_SMA = 20
    SLOW_SMA = 50
    TREND_SMA = 200
    ATR_PERIOD = 14
    STOP_ATR_MULT = 1.5
    RISK_PCT = 0.02
    MAX_HOLD = 15

    def init(self):
        self.fast = self.I(calc_sma, self.data.Close, self.FAST_SMA)
        self.slow = self.I(calc_sma, self.data.Close, self.SLOW_SMA)
        self.trend = self.I(calc_sma, self.data.Close, self.TREND_SMA)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)

        # Manual tracking
        self.entry_price = None
        self.trail_stop = None
        self.bars_held = 0
        self.initial_stop = None

    def next(self):
        price = self.data.Close[-1]
        high = self.data.High[-1]
        atr = self.atr[-1]

        # NaN guard
        if atr != atr or atr <= 0:
            return
        if self.fast[-1] != self.fast[-1] or self.slow[-1] != self.slow[-1]:
            return
        if self.trend[-1] != self.trend[-1]:
            return

        # ── EXIT LOGIC (check first) ──
        if self.position.is_short:
            self.bars_held += 1

            # Stop hit: price goes UP past trail stop
            if high >= self.trail_stop:
                self.position.close()
                self.entry_price = None
                self.trail_stop = None
                return

            # Max hold exit
            if self.bars_held >= self.MAX_HOLD:
                self.position.close()
                self.entry_price = None
                self.trail_stop = None
                return

            # Update trailing stop (moves DOWN for shorts)
            new_trail = price + atr * self.STOP_ATR_MULT
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            # Break-even at 0.8R
            risk = self.initial_stop - self.entry_price
            if risk > 0:
                r_mult = (self.entry_price - price) / risk
                if r_mult >= 0.8:
                    self.trail_stop = min(self.trail_stop, self.entry_price)

            return

        # ── ENTRY LOGIC ──
        # Gate: Close below SMA200 (bear regime)
        if price >= self.trend[-1]:
            return

        # Signal: Fast SMA crosses below slow SMA
        if self.fast[-2] >= self.slow[-2] and self.fast[-1] < self.slow[-1]:
            stop_dist = atr * self.STOP_ATR_MULT
            if stop_dist <= 0:
                return

            raw_size = self.RISK_PCT / (stop_dist / price)
            size = max(0.01, min(0.5, raw_size))

            self.sell(size=size)
            self.entry_price = price
            self.initial_stop = price + stop_dist  # Stop ABOVE entry for shorts
            self.trail_stop = self.initial_stop
            self.bars_held = 0


# ── Execution ─────────────────────────────────────────────────────────

if __name__ == '__main__':
    data_dir = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

    assets = ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']

    for asset_file in assets:
        filepath = os.path.join(data_dir, asset_file)
        if not os.path.exists(filepath):
            print(f"SKIP: {asset_file} not found")
            continue

        df = pd.read_csv(filepath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        # Ensure correct column names
        for col in ['Open', 'High', 'Low', 'Close', 'Volume']:
            if col not in df.columns:
                print(f"ERROR: Missing column {col} in {asset_file}")
                continue

        print(f"\n{'='*60}")
        print(f"SMOKE TEST SHORT: {asset_file}")
        print(f"Data: {df.index[0]} to {df.index[-1]} ({len(df)} bars)")
        print(f"{'='*60}")

        bt = Backtest(
            df,
            SmokeTestShort,
            cash=1_000_000,
            commission=0.0005,
            exclusive_orders=False
        )

        stats = bt.run()

        # Print key metrics
        print(f"Return [%]:       {stats['Return [%]']:.2f}")
        print(f"Sharpe Ratio:     {stats['Sharpe Ratio']:.4f}" if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else "Sharpe Ratio:     NaN")
        print(f"Max Drawdown [%]: {stats['Max. Drawdown [%]']:.2f}")
        print(f"# Trades:         {stats['# Trades']}")
        print(f"Win Rate [%]:     {stats['Win Rate [%]']:.1f}" if stats['Win Rate [%]'] == stats['Win Rate [%]'] else "Win Rate [%]:     NaN")
        print(f"Expectancy [%]:   {stats['Expectancy [%]']:.2f}" if stats['Expectancy [%]'] == stats['Expectancy [%]'] else "Expectancy [%]:   NaN")

        # Verify shorts are working
        if stats['# Trades'] > 0:
            print(f"[OK] Shorts executing correctly on {asset_file}")
        else:
            print(f"[WARN] Zero trades on {asset_file} -- check entry conditions")

    print(f"\n{'='*60}")
    print("SMOKE TEST COMPLETE")
    print(f"{'='*60}")
