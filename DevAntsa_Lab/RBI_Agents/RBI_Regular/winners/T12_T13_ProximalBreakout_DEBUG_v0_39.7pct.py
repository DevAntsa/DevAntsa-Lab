import pandas as pd
from backtesting import Strategy, Backtest

class T13_ProximalBreakout(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema10 = self.I(lambda x: pd.Series(x).ewm(span=10).mean(), self.data.Close)
        self.ema25 = self.I(lambda x: pd.Series(x).ewm(span=25).mean(), self.data.Close)
        self.highest_high = self.I(lambda x: pd.Series(x).rolling(15).max().shift(1), self.data.High)
        self.lowest_low = self.I(lambda x: pd.Series(x).rolling(15).min().shift(1), self.data.Low)
        self.entry_price = None
        self.bars_held = 0

    def next(self):
        if self.sma200[-1] is None or pd.isna(self.sma200[-1]) or \
           self.ema10[-1] is None or pd.isna(self.ema10[-1]) or \
           self.ema25[-1] is None or pd.isna(self.ema25[-1]) or \
           self.highest_high[-1] is None or pd.isna(self.highest_high[-1]) or \
           self.lowest_low[-1] is None or pd.isna(self.lowest_low[-1]):
            return

        if self.position:
            self.bars_held += 1
            signal_exit = False
            # Momentum reversal: EMA10 crosses below EMA25
            if self.ema10[-1] < self.ema25[-1] and self.ema10[-2] >= self.ema25[-2]:
                signal_exit = True
            # Breakout failure: close < 15-bar lowest low (previous)
            if self.data.Close[-1] < self.lowest_low[-1]:
                signal_exit = True
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.bars_held = 0
                return
            # Max hold safety valve
            if self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.bars_held = 0
        else:
            self.bars_held = 0

            # Entry conditions
            proximity_ok = (self.data.Close[-1] >= self.sma200[-1]) and (self.data.Close[-1] <= 1.15 * self.sma200[-1])
            breakout_ok = self.data.Close[-1] > self.highest_high[-1]
            momentum_ok = (self.ema10[-1] > self.ema25[-1]) and (self.ema10[-1] > self.sma200[-1]) and (self.ema25[-1] > self.sma200[-1])

            if proximity_ok and breakout_ok and momentum_ok:
                entry_price = self.data.Close[-1]
                initial_stop = self.lowest_low[-1]
                stop_dist = entry_price - initial_stop
                if stop_dist > 0:
                    raw_size = 0.01 / (stop_dist / entry_price)  # 1% risk
                    size = max(0.01, min(0.5, raw_size))
                    if 0 < size < 1:
                        self.buy(size=size)
                        self.entry_price = entry_price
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
    data.columns = data.columns.str.strip().str.lower()
    data = data.drop(columns=[col for col in data.columns if 'unnamed' in col.lower()])
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, T13_ProximalBreakout, cash=1_000_000, commission=0.001)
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
            test_data.columns = test_data.columns.str.strip().str.lower()
            test_data = test_data.drop(columns=[col for col in test_data.columns if 'unnamed' in col.lower()])
            test_data['datetime'] = pd.to_datetime(test_data['datetime'])
            test_data = test_data.set_index('datetime')
            test_data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

            bt_test = Backtest(test_data, T13_ProximalBreakout, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T13_ProximalBreakout.csv'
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