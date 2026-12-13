import numpy as np
import pandas as pd
from backtesting import Strategy

def aroon(high, low, n=14):
    hs = pd.Series(high)
    ls = pd.Series(low)
    au = hs.rolling(n).apply(lambda x: 100 * (np.argmax(x) + 1) / n)
    ad = ls.rolling(n).apply(lambda x: 100 * (np.argmin(x) + 1) / n)
    return au, ad

class T02_AroonDominance(Strategy):
    MAX_UNITS = 2

    def init(self):
        def atr_calc(h, l, c):
            hl = pd.Series(h) - pd.Series(l)
            hcl = abs(pd.Series(h) - pd.Series(c).shift(1))
            lcl = abs(pd.Series(l) - pd.Series(c).shift(1))
            tr = pd.concat([hl, hcl, lcl], axis=1).max(axis=1)
            return tr.rolling(14).mean()

        self.atr = self.I(atr_calc, self.data.High, self.data.Low, self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(14).mean(), self.data.Volume)
        self.lowest_low = self.I(lambda x: pd.Series(x).rolling(14).min(), self.data.Low)
        self.aroon_up = self.I(lambda h, l: aroon(h, l, 14)[0], self.data.High, self.data.Low)
        self.aroon_down = self.I(lambda h, l: aroon(h, l, 14)[1], self.data.High, self.data.Low)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        current_price = self.data.Close[-1]
        current_high = self.data.High[-1]
        current_low = self.data.Low[-1]

        initial_entry = (
            not self.position and
            self.aroon_up[-1] > 85 and
            self.aroon_down[-1] < 25 and
            current_price > self.sma200[-1] and
            self.data.Volume[-1] > 1.5 * self.vol_avg[-1]
        )

        can_pyramid = (
            self.position and
            self.position.pl > 0 and
            self.aroon_up[-1] > 70 and
            self.units < self.MAX_UNITS
        )

        if initial_entry:
            entry_price = current_price
            stop_dist = 2.5 * atr
            raw_size = 0.005 / (stop_dist / entry_price)
            size = max(0.01, min(0.5, raw_size))
            if size > 0 and size < 1:
                self.buy(size=size)
                self.units += 1
                print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                self.entry_price = entry_price
                self.trailing_stop = entry_price - stop_dist
                self.highest_since_entry = current_high
                self.bars_held = 0

        elif can_pyramid:
            entry_price_add = current_price
            stop_dist = 2.5 * atr
            raw_size = 0.005 / (stop_dist / entry_price_add)
            size = max(0.01, min(0.5, raw_size))
            if size > 0 and size < 1:
                self.buy(size=size)
                self.units += 1
                print(f"Devantsa: ENTRY unit {self.units} at {entry_price_add:.2f}")

        if self.position:
            self.bars_held += 1

            signal_exit = False
            if len(self.aroon_down) >= 2:
                if self.aroon_down[-2] <= 70 and self.aroon_down[-1] > 70:
                    signal_exit = True
            if current_price < self.lowest_low[-1]:
                signal_exit = True

            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal ({self.units} units) at {current_price:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

            if self.position and self.entry_price:
                if current_high > self.highest_since_entry:
                    self.highest_since_entry = current_high

                profit_pct = (current_price - self.entry_price) / self.entry_price
                initial_risk_pct = 2.5 * atr / self.entry_price
                risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

                if risk_multiples >= 3.0:
                    trail_mult = 2.0
                elif risk_multiples >= 1.5:
                    trail_mult = 2.5
                else:
                    trail_mult = 3.0

                new_trail = self.highest_since_entry - trail_mult * atr
                if new_trail > self.trailing_stop:
                    self.trailing_stop = new_trail

                if current_low <= self.trailing_stop:
                    self.position.close()
                    print(f"Devantsa: EXIT trail ({self.units} units) at {current_price:.2f}, held {self.bars_held} bars")
                    self.entry_price = None
                    self.trailing_stop = None
                    self.highest_since_entry = None
                    self.units = 0
                    self.bars_held = 0
                elif self.bars_held >= 150:
                    self.position.close()
                    print(f"Devantsa: EXIT max hold ({self.units} units) at {current_price:.2f}")
                    self.entry_price = None
                    self.trailing_stop = None
                    self.highest_since_entry = None
                    self.units = 0
                    self.bars_held = 0

# MOON DEV'S MULTI-DATA TESTING FRAMEWORK
# Tests this strategy on 25+ data sources automatically!
if __name__ == "__main__":
    import sys
    import os
    from backtesting import Backtest
    import pandas as pd
    import numpy as np

    # FIRST: Run standard backtest and print stats (REQUIRED for parsing!)
    print("\nRunning initial backtest for stats extraction...")
    data = pd.read_csv('C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv')
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, T02_AroonDominance, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T02_AroonDominance, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T02_AroonDominance.csv'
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