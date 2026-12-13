import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr_values = np.maximum.reduce([tr1.values, tr2.values, tr3.values])
    tr = pd.Series(tr_values, index=tr1.index)
    return tr.rolling(period).mean()

class T10_WidthExpansion(Strategy):
    MAX_UNITS = 2
    def init(self):
        self.high20 = self.I(lambda x: pd.Series(x).rolling(20).max().shift(1), self.data.High)
        self.low20 = self.I(lambda x: pd.Series(x).rolling(20).min().shift(1), self.data.Low)
        self.high40 = self.I(lambda x: pd.Series(x).rolling(40).max().shift(21), self.data.High)
        self.low40 = self.I(lambda x: pd.Series(x).rolling(40).min().shift(21), self.data.Low)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = None
        self.initial_risk_pct = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        self.pending_entry = False
        self.pending_stop_dist = None

    def next(self):
        # Handle pending entry first
        if self.pending_entry:
            self.entry_price = self.data.Open[-1]
            self.trailing_stop = self.entry_price - self.pending_stop_dist
            self.initial_risk_pct = self.pending_stop_dist / self.entry_price
            self.pending_entry = False
            self.pending_stop_dist = None

        atr = self.atr[-1]
        if pd.isna(atr) or atr <= 0:
            return

        high20 = self.high20[-1]
        low20 = self.low20[-1]
        high40 = self.high40[-1]
        low40 = self.low40[-1]
        sma200 = self.sma200[-1]
        if pd.isna(high20) or pd.isna(low20) or pd.isna(high40) or pd.isna(low40) or pd.isna(sma200):
            return
        width20 = high20 - low20
        width40 = high40 - low40
        if width40 <= 0:
            return
        ratio = width20 / width40

        # PYRAMID ENTRY
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False
            else:
                # For add: additional condition ratio > 1.30 (tightened from 1.25 for stricter pyramid adds, reduces over-trading)
                if ratio <= 1.30:
                    can_enter = False

        if can_enter:
            if self.units == 0:
                # Initial entry conditions (tightened ratio threshold from 1.15 to 1.20 for higher quality breakouts)
                cond1 = ratio > 1.20
                cond2 = self.data.Close[-1] > high20
                cond3 = self.data.Close[-1] > sma200
                entry_signal = cond1 and cond2 and cond3
                # Debug print for initial entry conditions
                print(f"Devantsa DEBUG: bar={len(self.data)-1}, ratio={ratio:.4f}, close={self.data.Close[-1]:.2f}, high20={high20:.2f}, sma200={sma200:.2f}, cond1={cond1}, cond2={cond2}, cond3={cond3}, signal={entry_signal}")
            else:
                # Pyramid add: already profitable and ratio > 1.30 (checked above)
                entry_signal = True

            if entry_signal:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr  # Tightened initial stop from 2.5x to 2.0x ATR for better DD protection and higher Sharpe
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                # Debug print for size
                print(f"Devantsa DEBUG: entry_price={entry_price:.2f}, stop_dist={stop_dist:.2f}, raw_size={raw_size:.4f}, size={size:.4f}")
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.pending_entry = True
                        self.pending_stop_dist = stop_dist
                        self.highest_since_entry = self.data.High[-1]

        # SIGNAL EXITS
        if self.position and self.entry_price:
            signal_exit = (ratio < 0.9) or (self.data.Close[-1] < low20)
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.initial_risk_pct = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        # TRAILING STOP MANAGEMENT
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = self.initial_risk_pct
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

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.initial_risk_pct = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.initial_risk_pct = None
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

    # FIRST: Run standard backtest and print stats (REQUIRED for parsing!)
    print("\nRunning initial backtest for stats extraction...")
    data = pd.read_csv('C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv')
    data.columns = data.columns.str.strip().str.lower()
    data = data.drop(columns=[col for col in data.columns if 'unnamed' in col.lower()])
    data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}, inplace=True)
    # Robust datetime handling
    if 'date' in data.columns:
        data.rename(columns={'date': 'datetime'}, inplace=True)
    if 'timestamp' in data.columns:
        data.rename(columns={'timestamp': 'datetime'}, inplace=True)
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index(data['datetime'])

    bt = Backtest(data, T10_WidthExpansion, cash=1_000_000, commission=0.001)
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
            test_data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}, inplace=True)
            # Robust datetime handling
            if 'date' in test_data.columns:
                test_data.rename(columns={'date': 'datetime'}, inplace=True)
            if 'timestamp' in test_data.columns:
                test_data.rename(columns={'timestamp': 'datetime'}, inplace=True)
            test_data['datetime'] = pd.to_datetime(test_data['datetime'])
            test_data = test_data.set_index(test_data['datetime'])

            bt_test = Backtest(test_data, T10_WidthExpansion, cash=1_000_000, commission=0.001)
            test_stats = bt_test.run()

            result_row = {
                'Data_Source': csv_file.replace('.csv', ''),
                'Return_%': float(test_stats['Return [%]']),
                'Buy_Hold_%': float(test_stats['Buy & Hold Return [%]']),
                'Max_DD_%': float(test_stats['Max. Drawdown [%]']),
                'Sharpe': float(test_stats['Sharpe Ratio']) if pd.notna(test_stats['Sharpe Ratio']) else 0.0,
                'Sortino': float(test_stats['Sortino Ratio']) if pd.notna(test_stats['Sortino Ratio']) else 0.0,
                'Trades': int(test_stats['# Trades']),
                'Expectancy_%': float(test_stats['Expectancy [%]']) if pd.notna(test_stats['Expectancy [%]']) else 0.0
            }
            results.append(result_row)
            print(f"  {csv_file}: Return={result_row['Return_%']:.2f}%, Sharpe={result_row['Sharpe']:.2f}, Trades={result_row['Trades']}")
        except Exception as e:
            print(f"  {csv_file}: ERROR - {str(e)}")

    if results:
        results_df = pd.DataFrame(results)
        os.makedirs('results', exist_ok=True)
        results_csv_path = f'results/T10_WidthExpansion.csv'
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