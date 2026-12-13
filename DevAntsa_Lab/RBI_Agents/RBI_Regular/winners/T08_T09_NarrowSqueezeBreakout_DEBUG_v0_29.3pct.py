import pandas as pd
import numpy as np
from backtesting import Strategy
from backtesting import Backtest

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = np.abs(high - prev_close)
    tr3 = np.abs(low - prev_close)
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(window=period).mean()

def directional_indicators(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_high = high.shift(1)
    prev_low = low.shift(1)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = np.abs(high - prev_close)
    tr3 = np.abs(low - prev_close)
    tr = pd.DataFrame({'tr1': tr1, 'tr2': tr2, 'tr3': tr3}).max(axis=1)
    dm_plus = np.where((high - prev_high) > (prev_low - low),
                       np.maximum(high - prev_high, 0), 0)
    dm_minus = np.where((prev_low - low) > (high - prev_high),
                        np.maximum(prev_low - low, 0), 0)
    dm_plus = pd.Series(dm_plus, index=high.index)
    dm_minus = pd.Series(dm_minus, index=high.index)
    alpha = 1 / period
    atr_di = tr.ewm(alpha=alpha, adjust=False).mean()
    plus_di = 100 * dm_plus.ewm(alpha=alpha, adjust=False).mean() / atr_di
    minus_di = 100 * dm_minus.ewm(alpha=alpha, adjust=False).mean() / atr_di
    return plus_di, minus_di

class T09_NarrowSqueezeBreakout(Strategy):
    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.ema20 = self.I(lambda x: pd.Series(x).ewm(span=20).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.band_ratio = self.I(lambda a, e: 3.0 * pd.Series(a) / pd.Series(e), self.atr, self.ema20)
        self.sma_band20 = self.I(lambda r: pd.Series(r).rolling(20).mean(), self.band_ratio)
        self.atr_avg = self.I(lambda a: pd.Series(a).rolling(20).mean(), self.atr)
        self.plus_di, self.minus_di = self.I(directional_indicators, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0

    def next(self):
        if np.isnan(self.sma200[-1]) or np.isnan(self.ema20[-1]) or np.isnan(self.atr[-1]) or np.isnan(self.band_ratio[-1]) or np.isnan(self.sma_band20[-1]) or np.isnan(self.atr_avg[-1]) or np.isnan(self.plus_di[-1]) or np.isnan(self.minus_di[-1]):
            return

        atr = self.atr[-1]
        if atr <= 0:
            return

        if self.position and self.entry_price is not None:
            self.bars_held += 1

            # Signal exits
            ema_exit = self.data.Close[-1] < self.ema20[-1]
            di_exit = self.plus_di[-1] < self.minus_di[-1] and self.plus_di[-2] >= self.minus_di[-2]
            if ema_exit or di_exit:
                self.position.close()
                reason = "EMA" if ema_exit else "DI cross" if di_exit else "signal"
                print(f"Devantsa: EXIT signal ({reason}) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.bars_held = 0
                return

            # Trail stop to EMA20
            new_trail = self.ema20[-1]
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            # Check trail hit
            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.bars_held = 0
                return

            # Max hold
            if self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.bars_held = 0
                return
        else:
            self.bars_held = 0

        # Entry
        if not self.position:
            squeeze = self.band_ratio[-1] < self.sma_band20[-1]
            upper_current = self.ema20[-1] + 1.5 * self.atr[-1]
            upper_prev = self.ema20[-2] + 1.5 * self.atr[-2]
            breakout = self.data.Close[-1] > upper_current and self.data.Close[-2] <= upper_prev
            di_ok = self.plus_di[-1] > self.minus_di[-1]
            trend_ok = self.data.Close[-1] > self.sma200[-1]
            atr_ok = self.atr[-1] >= 0.5 * self.atr_avg[-1]

            if squeeze and breakout and di_ok and trend_ok and atr_ok:
                entry_price = self.data.Close[-1]
                lower = self.ema20[-1] - 1.5 * self.atr[-1]
                stop_dist = entry_price - lower
                if stop_dist > 0:
                    raw_size = 0.01 / (stop_dist / entry_price)
                    size = max(0.01, min(0.5, raw_size))
                    if 0 < size < 1:
                        self.buy(size=size)
                        self.entry_price = entry_price
                        self.trailing_stop = lower
                        self.bars_held = 0
                        print(f"Devantsa: ENTRY at {entry_price:.2f}")

# MOON DEV'S MULTI-DATA TESTING FRAMEWORK
# Tests this strategy on 25+ data sources automatically!
if __name__ == "__main__":
    import sys
    import os
    from backtesting import Backtest
    import pandas as pd

    # FIRST: Run standard backtest and print stats (REQUIRED for parsing!)
    print("\nRunning initial backtest for stats extraction...")
    data = pd.read_csv('C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv')
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, T09_NarrowSqueezeBreakout, cash=1_000_000, commission=0.001)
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
            test_data = pd.read_csv(os.path.join(data_dir, csv_file))
            test_data['datetime'] = pd.to_datetime(test_data['datetime'])
            test_data = test_data.set_index('datetime')
            test_data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

            bt_test = Backtest(test_data, T09_NarrowSqueezeBreakout, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T09_NarrowSqueezeBreakout.csv'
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