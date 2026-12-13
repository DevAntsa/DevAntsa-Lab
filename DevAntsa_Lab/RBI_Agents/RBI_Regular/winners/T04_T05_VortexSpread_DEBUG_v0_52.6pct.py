import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def vi_plus(high, low, close, period=14):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    vm_plus = (h - l.shift(1)).abs()
    tr_sum = tr.rolling(period).sum()
    vm_sum = vm_plus.rolling(period).sum()
    return vm_sum / tr_sum

def vi_minus(high, low, close, period=14):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    vm_minus = (l - h.shift(1)).abs()
    tr_sum = tr.rolling(period).sum()
    vm_sum = vm_minus.rolling(period).sum()
    return vm_sum / tr_sum

class T05VortexSpread(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.vi_plus = self.I(vi_plus, self.data.High, self.data.Low, self.data.Close, 14)
        self.vi_minus = self.I(vi_minus, self.data.High, self.data.Low, self.data.Close, 14)
        self.spread = self.I(lambda vp, vm: pd.Series(vp) - pd.Series(vm), self.vi_plus, self.vi_minus)
        self.spread_max9_prev = self.I(lambda x: pd.Series(x).rolling(9).max().shift(1), self.spread)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.low14 = self.I(lambda x: pd.Series(x).rolling(14).min().shift(1), self.data.Low)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        self.entry_price = None
        self.bars_held = 0
        self.units = 0

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # Initial entry
        if self.units == 0:
            spread_high = self.spread[-1] > self.spread_max9_prev[-1]
            trend_ok = self.data.Close[-1] > self.sma200[-1]
            volume_ok = self.data.Volume[-1] > 1.5 * self.vol_avg[-1]
            spread_ok = self.spread[-1] > 0.15
            if spread_ok and spread_high and trend_ok and volume_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 2.5 * atr
                raw_size = 0.005 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units = 1
                    self.entry_price = entry_price
                    self.bars_held = 0
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")

        # Pyramid add
        elif self.units == 1:
            if self.position.pl > 0 and self.spread[-1] > 0:
                entry_price = self.data.Close[-1]
                stop_dist = 2.5 * atr
                raw_size = 0.005 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ADD unit {self.units} at {entry_price:.2f}")

        # Exit logic
        if self.position:
            self.bars_held += 1
            crossover_bear = self.vi_minus[-1] > self.vi_plus[-1] and self.vi_minus[-2] <= self.vi_plus[-2]
            support_break = self.data.Close[-1] < self.low14[-1]
            if crossover_bear or support_break:
                self.position.close()
                exit_type = "crossover" if crossover_bear else "support"
                print(f"Devantsa: EXIT signal ({exit_type}) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.units = 0
                self.bars_held = 0
                return
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.units = 0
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
    data = pd.read_csv('C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv')
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, T05VortexSpread, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T05VortexSpread, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T05_VortexSpread.csv'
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