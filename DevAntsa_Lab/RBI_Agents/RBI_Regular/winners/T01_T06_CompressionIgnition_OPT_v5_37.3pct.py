import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys
import numpy as np  # Added for potential future expansions, but not used in this iteration

def ATR(high, low, close, period):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class CompressionIgnitionStrategy(Strategy):
    def init(self):
        self.atr9 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 9)
        self.atr30 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 30)
        self.ema21 = self.I(lambda x: pd.Series(x).ewm(span=21).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        # Iteration 4: Added Donchian low for signal exit (20-period lowest low, inspired by DirectionalBreakout)
        self.donchian_low = self.I(lambda x: pd.Series(x).rolling(20).min(), self.data.Low)
        # Iteration 5: No volume filter added or enforced (relaxed/removed for BTC to match T04 high Sharpe of 1.20; volume irrelevant for compression signals)
        
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0

    def next(self):
        atr9 = self.atr9[-1]
        atr30 = self.atr30[-1]
        if atr9 is None or atr30 is None or pd.isna(atr9) or pd.isna(atr30) or atr30 <= 0:
            return

        # Signal exits - Iteration 5 Optimization: Relaxed ATR compression exit threshold to 0.70 (from 0.65) to hold through minor contractions; removed Close < EMA21 exit to tolerate temporary pullbacks while relying on trailing stop and other filters for protection
        signal_exit = False
        if self.position:
            signal_exit = (
                (self.atr9[-1] < 0.70 * self.atr30[-1]) or 
                # (self.data.Close[-1] < self.ema21[-1]) removed
                (self.data.Close[-1] < self.sma200[-1]) or
                (self.data.Close[-1] < self.donchian_low[-1])
            )
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.bars_held = 0
                return

        if self.position:
            self.bars_held += 1
            # Update trailing stop to EMA(21) if higher
            potential_trail = self.ema21[-1]
            if potential_trail > self.trailing_stop:
                self.trailing_stop = potential_trail
            # Exit on trailing stop hit
            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.bars_held = 0
                return
            # Max hold safety valve
            if self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.bars_held = 0
                return
        else:
            self.bars_held = 0

        # Entry conditions
        if not self.position:
            # Iteration 5: Relaxed compression to single bar check at [-2] with threshold 0.90 (from dual bars at 0.85) for more entry opportunities without sacrificing quality; relaxed expansion to >0.95 (from >1.0) to capture milder breakouts
            compression = (
                (self.atr9[-2] < 0.90 * self.atr30[-2])
                # Removed [-3] check; threshold relaxed to 0.90 from 0.85
            )
            expansion = self.atr9[-1] > 0.95 * self.atr30[-1]
            price_above_ema = self.data.Close[-1] > self.ema21[-1]
            ema_above_sma = self.ema21[-1] > self.sma200[-1]

            if compression and expansion and price_above_ema and ema_above_sma:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr30
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price - stop_dist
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

    bt = Backtest(data, CompressionIgnitionStrategy, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, CompressionIgnitionStrategy, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T06_CompressionIgnition.csv'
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