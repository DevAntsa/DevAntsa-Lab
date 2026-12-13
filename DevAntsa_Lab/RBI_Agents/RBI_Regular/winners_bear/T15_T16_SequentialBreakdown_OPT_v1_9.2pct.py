import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def ATR(high, low, close, period=17):  # OPTIMIZATION ITERATION 1: Increased ATR period from 14 to 17 (~21% adjustment) for smoother volatility in 4h timeframe
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

class T16SequentialBreakdown(Strategy):
    MAX_UNITS = 1  # Single position as per strategy

    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(240).mean(), self.data.Close)  # OPTIMIZATION ITERATION 1: Adjusted SMA lookback from 200 to 240 (~20% increase) for bear gate to capture longer-term trend stability
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)  # OPTIMIZATION ITERATION 1: Using updated ATR period
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)  # OPTIMIZATION ITERATION 1: Increased volume average lookback from 20 to 24 (~20% adjustment) for better volume baseline in volatile crypto
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None
        self.units = 0

    def next(self):
        atr = self.atr[-1]
        if atr is None or pd.isna(atr) or atr <= 0:
            return

        vol_avg_val = self.vol_avg[-1] if not pd.isna(self.vol_avg[-1]) else 0

        # PYRAMID SHORT ENTRY (but MAX_UNITS=1, so no adds)
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            # Check for 3 consecutive red bars with decreasing closes and increasing volume
            if len(self.data) < 3:
                return

            current_close = self.data.Close[-1]
            current_open = self.data.Open[-1]
            current_high = self.data.High[-1]
            current_volume = self.data.Volume[-1]

            prev1_close = self.data.Close[-2]
            prev1_open = self.data.Open[-2]
            prev1_volume = self.data.Volume[-2]

            prev2_close = self.data.Close[-3]
            prev2_open = self.data.Open[-3]
            prev2_volume = self.data.Volume[-3]
            first_high = self.data.High[-3]  # High of 1st red bar

            bear_ok = current_close < self.sma200[-1]  # Condition 1: BEAR gate (using adjusted SMA)

            red1 = prev2_close < prev2_open
            red2 = prev1_close < prev1_open
            red3 = current_close < current_open

            decreasing_closes = current_close < prev1_close < prev2_close

            increasing_vol = current_volume > prev1_volume > prev2_volume

            volume_ok = current_volume > 1.5 * vol_avg_val  # Condition 3: volume surge (additional filter, using adjusted vol_avg)

            entry_signal = bear_ok and red1 and red2 and red3 and decreasing_closes and increasing_vol and volume_ok

            if entry_signal and not self.position:
                entry_price = current_close
                # Stop above high of 1st red bar, or ATR-based, whichever tighter (above entry)
                atr_stop_dist = 2.5 * atr
                pattern_stop_dist = first_high - entry_price
                stop_dist = max(atr_stop_dist, pattern_stop_dist) if pattern_stop_dist > 0 else atr_stop_dist
                raw_size = 0.01 / (stop_dist / entry_price)  # 1% risk per unit
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)  # SHORT entry
                    self.units += 1
                    print(f"Devantsa: SHORT unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price + stop_dist  # Initial trail ABOVE for shorts
                        self.lowest_since_entry = self.data.Low[-1]
                        self.bars_held = 0

        # EXIT - simple trailing stop management (MODE 1: fixed trail, no pyramid adds)
        if self.position and self.entry_price:
            self.bars_held += 1
            # Track LOWEST price since entry
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Fixed trail: 3.0x ATR above lowest
            trail_mult = 3.0
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:  # LOWER trail is better for shorts
                self.trailing_stop = new_trail

            # Exit if price RISES above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
            # Emergency exit if close > SMA200
            elif self.data.Close[-1] > self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT SMA200 cross ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
            # Time-based exit: Adjusted to 24 bars (20% increase from 20) for longer holds in adjusted lookbacks
            elif self.bars_held >= 24:  # OPTIMIZATION ITERATION 1: Increased time-based exit from 20 to 24 bars (~20% adjustment) to allow more room for trends post-lookback changes
                self.position.close()
                print(f"Devantsa: EXIT time-based ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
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

    bt = Backtest(data, T16SequentialBreakdown, cash=1_000_000, commission=0.002)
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

            bt_test = Backtest(test_data, T16SequentialBreakdown, cash=1_000_000, commission=0.002)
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
        results_csv_path = f'results_bear/T16_SequentialBreakdown.csv'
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