import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest
import os
import sys

def compute_adx(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    tr_smooth = tr.rolling(period).mean()
    up = high.diff(1)
    down = -low.diff(1)
    dm_plus = up.where((up > down) & (up > 0), 0.0)
    dm_minus = down.where((down > up) & (down > 0), 0.0)
    dm_plus_smooth = dm_plus.rolling(period).mean()
    dm_minus_smooth = dm_minus.rolling(period).mean()
    di_plus = 100 * (dm_plus_smooth / np.maximum(tr_smooth, 0.001))
    di_minus = 100 * (dm_minus_smooth / np.maximum(tr_smooth, 0.001))
    dx = 100 * np.abs(di_plus - di_minus) / np.maximum(di_plus + di_minus, 0.001)
    adx = dx.rolling(period).mean()
    return adx

def compute_di_plus(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    up = high.diff(1)
    down = -low.diff(1)
    dm_plus = up.where((up > down) & (up > 0), 0.0)
    dm_minus = down.where((down > up) & (down > 0), 0.0)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    tr_smooth = tr.rolling(period).mean()
    dm_plus_smooth = dm_plus.rolling(period).mean()
    dm_minus_smooth = dm_minus.rolling(period).mean()
    di_plus = 100 * (dm_plus_smooth / np.maximum(tr_smooth, 0.001))
    di_minus = 100 * (dm_minus_smooth / np.maximum(tr_smooth, 0.001))
    return di_plus

def compute_di_minus(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    up = high.diff(1)
    down = -low.diff(1)
    dm_plus = up.where((up > down) & (up > 0), 0.0)
    dm_minus = down.where((down > up) & (down > 0), 0.0)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    tr_smooth = tr.rolling(period).mean()
    dm_plus_smooth = dm_plus.rolling(period).mean()
    dm_minus_smooth = dm_minus.rolling(period).mean()
    di_plus = 100 * (dm_plus_smooth / np.maximum(tr_smooth, 0.001))
    di_minus = 100 * (dm_minus_smooth / np.maximum(tr_smooth, 0.001))
    return di_minus

class T09_RisingADXTrend(Strategy):
    def init(self):
        self.high20 = self.I(lambda x: pd.Series(x).rolling(20).max().shift(1), self.data.High)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.adx = self.I(compute_adx, self.data.High, self.data.Low, self.data.Close)
        self.di_plus = self.I(compute_di_plus, self.data.High, self.data.Low, self.data.Close)
        self.di_minus = self.I(compute_di_minus, self.data.High, self.data.Low, self.data.Close)
        self.atr = self.I(lambda h, l, c: pd.Series(pd.concat([pd.Series(h) - pd.Series(l), abs(pd.Series(h) - pd.Series(c).shift(1)), abs(pd.Series(l) - pd.Series(c).shift(1))], axis=1).max(axis=1)).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        self.entry_price = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.bars_held = 0

    def next(self):
        atr = self.atr[-1]
        if pd.isna(atr) or atr <= 0:
            return

        if not self.position:
            adx_strong = self.adx[-1] > 25
            adx_rising = self.adx[-1] > self.adx[-2] > self.adx[-3] > self.adx[-4]
            di_bull = self.di_plus[-1] > self.di_minus[-1]
            breakout = self.data.Close[-1] > self.high20[-1]
            trend_ok = self.data.Close[-1] > self.sma200[-1]
            volume_ok = self.data.Volume[-1] > 1.2 * self.vol_avg[-1]
            if adx_strong and adx_rising and di_bull and breakout and trend_ok and volume_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 3.5 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price - stop_dist
                    self.highest_since_entry = self.data.High[-1]
                    self.bars_held = 0
                    print(f"Devantsa: ENTRY at {entry_price:.2f}")

        if self.position:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            adx_declining = self.adx[-1] < self.adx[-2] < self.adx[-3] < self.adx[-4]
            di_cross_bear = self.di_plus[-1] < self.di_minus[-1] and self.di_plus[-2] >= self.di_minus[-2]
            if adx_declining or di_cross_bear:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.bars_held = 0
                return

            new_trail = self.highest_since_entry - 3.0 * atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.bars_held = 0

# MOON DEV'S MULTI-DATA TESTING FRAMEWORK
# Tests this strategy on 25+ data sources automatically!
if __name__ == "__main__":
    import sys
    import os
    from backtesting import Backtest
    import pandas as pd

    # FIRST: Run standard backtest and print stats (REQUIRED for parsing!)
    print("\nRunning initial backtest for stats extraction...")
    data_path = 'C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv'
    data = pd.read_csv(data_path)
    data.columns = data.columns.str.strip().str.lower()
    data = data.drop(columns=[col for col in data.columns if 'unnamed' in col.lower()])
    data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}, inplace=True)
    data = data.set_index(pd.to_datetime(data['datetime']))

    bt = Backtest(data, T09_RisingADXTrend, cash=1_000_000, commission=0.001)
    stats = bt.run()

    # CRITICAL: Print full stats for Moon Dev's parser!
    print("\n" + "="*80)
    print("BACKTEST STATISTICS (Moon Dev's Format)")
    print("="*80)
    print(stats)
    print("="*80 + "\n")

    # THEN: Run multi-data testing on all data files in the data directory
    data_dir = 'C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data'
    csv_files = [f for f in os.listdir(data_dir) if f.endswith('.csv') and '4h' in f]

    print("\n" + "="*80)
    print(f"MULTI-DATA BACKTEST - Testing on {len(csv_files)} Data Sources!")
    print("="*80)

    results = []
    for csv_file in csv_files:
        try:
            test_data_path = os.path.join(data_dir, csv_file)
            test_data = pd.read_csv(test_data_path)
            test_data.columns = test_data.columns.str.strip().str.lower()
            test_data = test_data.drop(columns=[col for col in test_data.columns if 'unnamed' in col.lower()])
            test_data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}, inplace=True)
            test_data = test_data.set_index(pd.to_datetime(test_data['datetime']))

            bt_test = Backtest(test_data, T09_RisingADXTrend, cash=1_000_000, commission=0.001)
            test_stats = bt_test.run()

            result_row = {
                'Data_Source': csv_file.replace('.csv', ''),
                'Return_%': float(test_stats['Return [%]']),
                'Buy_Hold_%': float(test_stats['Buy & Hold Return [%]']),
                'Max_DD_%': float(test_stats['Max. Drawdown [%]']),
                'Sharpe': float(test_stats['Sharpe Ratio']) if test_stats['Sharpe Ratio'] == test_stats['Sharpe Ratio'] else 0.0,
                'Sortino': float(test_stats['Sortino Ratio']) if test_stats['Sortino Ratio'] == test_stats['Sortino Ratio'] else 0.0,
                'Trades': int(test_stats['# Trades']),
                'Expectancy_%': float(test_stats['Expectancy [%]']) if test_stats['Expectancy [%]'] == test_stats['Expectancy [%]'] else 0.0
            }
            results.append(result_row)
            print(f"  {csv_file}: Return={result_row['Return_%']:.2f}%, Sharpe={result_row['Sharpe']:.2f}, Trades={result_row['Trades']}")
        except Exception as e:
            print(f"  {csv_file}: ERROR - {str(e)}")

    if results:
        import pandas as pd
        results_df = pd.DataFrame(results)
        os.makedirs('results', exist_ok=True)
        results_csv_path = f'results/T09_RisingADXTrend.csv'
        new_avg_return = results_df['Return_%'].mean()
        save_it = True
        if os.path.exists(results_csv_path):
            try:
                old_df = pd.read_csv(results_csv_path)
                old_avg_return = old_df['Return_%'].mean()
                if new_avg_return <= old_avg_return:
                    save_it = False
                    print(f"\nSkipping save: new avg return ({new_avg_return:.2f}%) <= existing ({old_avg_return:.2f}%)")
                else:
                    print(f"\nUpgrading results: {old_avg_return:.2f}% -> {new_avg_return:.2f}%")
            except Exception:
                pass
        if save_it:
            results_df.to_csv(results_csv_path, index=False)
            print(f"\nMulti-data results saved (avg return: {new_avg_return:.2f}%)")
        print(f"Tested on {len(results)} different data sources")
    else:
        print("\nNo results generated - check for errors above")