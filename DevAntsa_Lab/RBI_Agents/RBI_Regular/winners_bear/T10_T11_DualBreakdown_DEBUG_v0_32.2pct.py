import pandas as pd
from backtesting import Strategy, Backtest

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def ROC(close, period=10):
    return (pd.Series(close) / pd.Series(close).shift(period) - 1) * 100

class T11_DualBreakdown(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.roc = self.I(ROC, self.data.Close, 10)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None

    def next(self):
        if self.atr[-1] is None or pd.isna(self.atr[-1]) or self.atr[-1] <= 0:
            return

        # REVERSAL EXIT: Close if bear thesis breaks
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT reversal at {self.data.Close[-1]:.2f} - price reclaimed SMA200")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                return

        # Entry logic (simple trailing, no pyramid)
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            if not bear_ok:
                return

            # Path A: AccelBreakdown
            prior_low_a = min(self.data.Close[-18:-1]) if len(self.data.Close) >= 18 else self.data.Close[-1]
            path_a = (self.roc[-1] < -2) and (self.roc[-1] < self.roc[-11] if len(self.roc) >= 11 else False) and (self.data.Close[-1] < prior_low_a) and (self.data.Volume[-1] > 2.0 * self.vol_avg[-1])

            # Path B: StructuralBreakdown
            prior_low_b = min(self.data.Close[-18:-1]) if len(self.data.Close) >= 18 else self.data.Close[-1]
            prior_high_max = max(self.data.High[-12:-5]) if len(self.data.High) >= 12 else self.data.High[-1]
            path_b = (self.data.High[-1] < prior_high_max) and (self.data.Close[-1] < prior_low_b) and (self.rsi[-1] < 45) and (self.data.Volume[-1] > 2.0 * self.vol_avg[-1])

            if path_a or path_b:
                entry_price = self.data.Close[-1]
                stop_dist = 1.2 * self.atr[-1]
                raw_size = 0.012 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
                    print(f"Devantsa: SHORT entry at {entry_price:.2f}")

        # Exit logic (trailing stop for shorts)
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = (self.trailing_stop - self.entry_price) / self.entry_price if self.trailing_stop > self.entry_price else 0.001
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            trail_mult = 2.0
            if risk_multiples >= 1.0:
                # ROC-adaptive trail at 1R+
                roc_improving = self.roc[-1] > self.roc[-11] if len(self.roc) >= 11 else False
                trail_mult = 1.5 if roc_improving else 2.0
                # Break-even
                self.trailing_stop = min(self.trailing_stop, self.entry_price)

            new_trail = self.lowest_since_entry + trail_mult * self.atr[-1]
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail

            # Exit on trail hit (price rises above trail)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
            # Max hold
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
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

    bt = Backtest(data, T11_DualBreakdown, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T11_DualBreakdown, cash=1_000_000, commission=0.001)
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
        os.makedirs('results_bear', exist_ok=True)
        results_csv_path = f'results_bear/T11_DualBreakdown.csv'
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