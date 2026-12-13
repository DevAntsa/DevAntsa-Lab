import pandas as pd
import numpy as np
from backtesting import Strategy

def directional_indicator(high, low, close, n=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = pd.Series(0.0, index=high.index)
    minus_dm = pd.Series(0.0, index=high.index)
    plus_dm[(up_move > down_move) & (up_move > 0)] = up_move[(up_move > down_move) & (up_move > 0)]
    minus_dm[(down_move > up_move) & (down_move > 0)] = down_move[(down_move > up_move) & (down_move > 0)]
    tr = pd.DataFrame({
        'hl': high - low,
        'hc': abs(high - close.shift(1)),
        'lc': abs(low - close.shift(1))
    }).max(axis=1)
    atr = tr.ewm(alpha=1/n).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1/n).mean() / atr
    minus_di = 100 * minus_dm.ewm(alpha=1/n).mean() / atr
    return plus_di, minus_di

def adx_calc(high, low, close, n=14):
    plus_di, minus_di = directional_indicator(high, low, close, n)
    di_diff = abs(plus_di - minus_di)
    di_sum = plus_di + minus_di
    dx = 100 * (di_diff / di_sum).fillna(0)
    adx_val = dx.ewm(alpha=1/n).mean()
    return adx_val

class B14_DIBreakoutPyramid(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.plus_di = self.I(lambda h, l, c: directional_indicator(h, l, c, 14)[0],
                              self.data.High, self.data.Low, self.data.Close)
        self.minus_di = self.I(lambda h, l, c: directional_indicator(h, l, c, 14)[1],
                               self.data.High, self.data.Low, self.data.Close)
        self.di_spread = self.I(lambda pd_i, md: pd_i - md, self.plus_di, self.minus_di)
        self.adx = self.I(lambda h, l, c: adx_calc(h, l, c, 14),
                          self.data.High, self.data.Low, self.data.Close)
        self.donch_high = self.I(lambda x: pd.Series(x).rolling(20).max().shift(1), self.data.High)
        self.donch_low = self.I(lambda x: pd.Series(x).rolling(20).min().shift(1), self.data.Low)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        self.units = 0
        self.bars_held = 0

    def next(self):
        atr = self.atr[-1]
        if pd.isna(atr) or atr <= 0:
            return

        current_close = self.data.Close[-1]
        di_spread_val = self.di_spread[-1]
        if pd.isna(di_spread_val):
            return
        adx_val = self.adx[-1]
        if pd.isna(adx_val):
            return
        dh = self.donch_high[-1]
        if pd.isna(dh):
            return
        dl = self.donch_low[-1]
        if pd.isna(dl):
            return
        sma = self.sma200[-1]
        if pd.isna(sma):
            return

        if self.position:
            self.bars_held += 1

        # Entry unit 1: DI spread > 18 + Donchian breakout + SMA200 trend
        if self.units == 0:
            if (di_spread_val > 18 and
                current_close > dh and
                current_close > sma):
                stop_dist = 2.5 * atr
                raw_size = 0.007 / (stop_dist / current_close)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    self.bars_held = 0

        # Pyramid add unit 2: profitable + DI spread widening > 20
        elif self.units == 1:
            if self.position.pl > 0 and di_spread_val > 20:
                stop_dist = 2.5 * atr
                raw_size = 0.007 / (stop_dist / current_close)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1

        # Exits: DI spread contraction, Donchian low, ADX death, max hold
        if self.position:
            signal_exit = (di_spread_val < 5 or
                           current_close < dl or
                           adx_val < 18)
            if signal_exit or self.bars_held >= 150:
                self.position.close()
                self.units = 0
                self.bars_held = 0

# MOON DEV'S MULTI-DATA TESTING FRAMEWORK
if __name__ == "__main__":
    import sys
    import os
    from backtesting import Backtest

    print("\nRunning initial backtest for stats extraction...")
    data = pd.read_csv(r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data\BTC-USD-4h.csv')
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, B14_DIBreakoutPyramid, cash=1_000_000, commission=0.001)
    stats = bt.run()

    print("\n" + "="*80)
    print("BACKTEST STATISTICS")
    print("="*80)
    print(stats)
    print("="*80 + "\n")

    data_dir = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    csv_files = sorted([f for f in os.listdir(data_dir) if f.endswith('.csv') and '4h' in f])

    print("\n" + "="*80)
    print(f"MULTI-DATA BACKTEST - Testing on {len(csv_files)} Data Sources!")
    print("="*80)

    results = []
    for csv_file in csv_files:
        try:
            test_data = pd.read_csv(os.path.join(data_dir, csv_file))
            test_data['datetime'] = pd.to_datetime(test_data['datetime'])
            test_data = test_data.set_index('datetime')
            test_data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

            bt_test = Backtest(test_data, B14_DIBreakoutPyramid, cash=1_000_000, commission=0.001)
            test_stats = bt_test.run()

            result_row = {
                'Data_Source': csv_file.replace('.csv', ''),
                'Return_%': float(test_stats['Return [%]']),
                'Max_DD_%': float(test_stats['Max. Drawdown [%]']),
                'Sharpe': float(test_stats['Sharpe Ratio']) if test_stats['Sharpe Ratio'] == test_stats['Sharpe Ratio'] else 0.0,
                'Sortino': float(test_stats['Sortino Ratio']) if test_stats['Sortino Ratio'] == test_stats['Sortino Ratio'] else 0.0,
                'Trades': int(test_stats['# Trades']),
                'Expectancy_%': float(test_stats['Expectancy [%]']) if test_stats['Expectancy [%]'] == test_stats['Expectancy [%]'] else 0.0
            }
            results.append(result_row)
            print(f"  {csv_file}: Return={result_row['Return_%']:.2f}%, Sharpe={result_row['Sharpe']:.2f}, DD={result_row['Max_DD_%']:.2f}%, Trades={result_row['Trades']}")
        except Exception as e:
            print(f"  {csv_file}: ERROR - {str(e)}")

    if results:
        results_df = pd.DataFrame(results)
        print(f"\nAvg Return: {results_df['Return_%'].mean():.2f}%")
        print(f"Avg Sharpe: {results_df['Sharpe'].mean():.2f}")
        print(f"Avg DD: {results_df['Max_DD_%'].mean():.2f}%")
