import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def calculate_slope(series, window=5):
    series = pd.Series(series)
    return (series - series.shift(window)) / window

def load_data(file_path):
    data = pd.read_csv(file_path)
    data.columns = data.columns.str.strip().str.lower()
    data = data.drop(columns=[col for col in data.columns if 'unnamed' in col.lower()])
    col_map = {'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}
    date_col = None
    for possible in ['datetime', 'date', 'time']:
        if possible in data.columns:
            date_col = possible
            col_map[possible] = 'Datetime'
            break
    if date_col is None:
        print(f"ERROR: No date column found in {file_path}")
        return None
    data.rename(columns=col_map, inplace=True)
    if 'Datetime' not in data.columns:
        print(f"ERROR: Failed to rename date column in {file_path}")
        return None
    data['Datetime'] = pd.to_datetime(data['Datetime'])
    data = data.set_index('Datetime')
    required = ['Open', 'High', 'Low', 'Close', 'Volume']
    missing = [col for col in required if col not in data.columns]
    if missing:
        print(f"ERROR: Missing columns {missing} in {file_path}")
        return None
    print(f"Devantsa: Loaded {len(data)} bars from {file_path}")
    return data

class T17_SlopeAcceleratedBreakout(Strategy):
    MAX_UNITS = 3

    def init(self):
        self.ema12 = self.I(lambda x: pd.Series(x).ewm(span=12).mean(), self.data.Close)
        self.ema30 = self.I(lambda x: pd.Series(x).ewm(span=30).mean(), self.data.Close)
        self.ema12_slope = self.I(lambda ema: calculate_slope(ema, 5), self.ema12)
        self.ema30_slope = self.I(lambda ema: calculate_slope(ema, 5), self.ema30)
        self.don_high = self.I(lambda h: pd.Series(h).rolling(20).max().shift(1), self.data.High)
        self.don_low = self.I(lambda l: pd.Series(l).rolling(20).min().shift(1), self.data.Low)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda v: pd.Series(v).rolling(20).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0

    def next(self):
        if self.position:
            self.bars_held += 1
        else:
            self.bars_held = 0

        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter and len(self.data) > 200:
            slope_pos = self.ema12_slope[-1] > 0 if not pd.isna(self.ema12_slope[-1]) else False
            slope_acc = self.ema12_slope[-1] > self.ema12_slope[-2] if not pd.isna(self.ema12_slope[-1]) and not pd.isna(self.ema12_slope[-2]) else False
            slope_fast = self.ema12_slope[-1] > self.ema30_slope[-1] if not pd.isna(self.ema12_slope[-1]) and not pd.isna(self.ema30_slope[-1]) else False
            ema_stack = self.ema12[-1] > self.ema30[-1] if not pd.isna(self.ema12[-1]) and not pd.isna(self.ema30[-1]) else False
            breakout = self.data.Close[-1] > self.don_high[-1] if not pd.isna(self.don_high[-1]) else False
            trend_ok = self.data.Close[-1] > self.sma200[-1] if not pd.isna(self.sma200[-1]) else False
            volume_ok = self.data.Volume[-1] > 1.5 * self.vol_avg[-1] if not pd.isna(self.vol_avg[-1]) else False

            entry_signal = slope_pos and slope_acc and slope_fast and ema_stack and breakout and trend_ok and volume_ok
            if not entry_signal:
                # Debug: print only if most conditions true, to avoid flood
                true_count = sum([slope_pos, slope_acc, slope_fast, ema_stack, breakout, trend_ok, volume_ok])
                if true_count >= 5:
                    print(f"Devantsa DEBUG bar {len(self.data)}: {true_count}/7 conditions. pos={slope_pos}, acc={slope_acc}, fast={slope_fast}, stack={ema_stack}, break={breakout}, trend={trend_ok}, vol={volume_ok}")
            if entry_signal:
                entry_price = self.data.Close[-1]
                donlow = self.don_low[-1]
                if pd.isna(donlow):
                    print(f"Devantsa DEBUG: NaN donlow at bar {len(self.data)}")
                    return
                stop_dist = entry_price - donlow
                if stop_dist <= 0:
                    print(f"Devantsa DEBUG: Invalid stop_dist {stop_dist} at bar {len(self.data)}")
                    return
                risk_pct = stop_dist / entry_price
                if risk_pct <= 0:
                    print(f"Devantsa DEBUG: Invalid risk_pct {risk_pct} at bar {len(self.data)}")
                    return
                raw_size = 0.01 / risk_pct
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}, size={size:.4f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = donlow
                        self.bars_held = 0
                else:
                    print(f"Devantsa DEBUG: Invalid size {size} at bar {len(self.data)}")

        if self.position and self.entry_price:
            signal_exit = False
            slope_neg = self.ema12_slope[-1] < 0 if not pd.isna(self.ema12_slope[-1]) else False
            close_below_low = self.data.Close[-1] < self.don_low[-1] if not pd.isna(self.don_low[-1]) else False
            signal_exit = slope_neg or close_below_low
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.units = 0
                self.bars_held = 0
                return

            self.trailing_stop = max(self.trailing_stop, self.don_low[-1])

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars, trail={self.trailing_stop:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.units = 0
                self.bars_held = 0
            elif self.bars_held >= 200:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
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
    file_path = 'C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv'
    data = load_data(file_path)
    if data is None:
        print("Failed to load initial data. Exiting.")
        sys.exit(1)

    bt = Backtest(data, T17_SlopeAcceleratedBreakout, cash=1_000_000, commission=0.001)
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
            file_path = os.path.join(data_dir, csv_file)
            test_data = load_data(file_path)
            if test_data is None:
                print(f"  {csv_file}: SKIPPED - loading failed")
                continue

            bt_test = Backtest(test_data, T17_SlopeAcceleratedBreakout, cash=1_000_000, commission=0.001)
            test_stats = bt_test.run()

            result_row = {
                'Data_Source': csv_file.replace('.csv', ''),
                'Return_%': float(test_stats['Return [%]']) if pd.notna(test_stats['Return [%]']) else 0.0,
                'Buy_Hold_%': float(test_stats['Buy & Hold Return [%]']) if pd.notna(test_stats['Buy & Hold Return [%]']) else 0.0,
                'Max_DD_%': float(test_stats['Max. Drawdown [%]']) if pd.notna(test_stats['Max. Drawdown [%]']) else 0.0,
                'Sharpe': float(test_stats['Sharpe Ratio']) if pd.notna(test_stats['Sharpe Ratio']) else 0.0,
                'Sortino': float(test_stats['Sortino Ratio']) if pd.notna(test_stats['Sortino Ratio']) else 0.0,
                'Trades': int(test_stats['# Trades']) if pd.notna(test_stats['# Trades']) else 0,
                'Expectancy_%': float(test_stats['Expectancy [%]']) if pd.notna(test_stats['Expectancy [%]']) else 0.0
            }
            results.append(result_row)
            print(f"  {csv_file}: Return={result_row['Return_%']:.2f}%, Sharpe={result_row['Sharpe']:.2f}, Trades={result_row['Trades']}")
        except Exception as e:
            print(f"  {csv_file}: ERROR - {str(e)}")

    if results:
        import pandas as pd
        results_df = pd.DataFrame(results)
        os.makedirs('results', exist_ok=True)
        results_csv_path = f'results/T17_SlopeAcceleratedBreakout.csv'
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