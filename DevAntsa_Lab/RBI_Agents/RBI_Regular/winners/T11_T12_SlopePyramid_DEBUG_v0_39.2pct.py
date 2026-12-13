import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest
import os
import sys

def ATR(high, low, close, period=14):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr1 = h - l
    tr2 = abs(h - c.shift(1))
    tr3 = abs(l - c.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T12_SlopePyramid(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.don_high_prev = self.I(lambda h: pd.Series(h).shift(1).rolling(18).max(), self.data.High)
        self.don_low_prev = self.I(lambda l: pd.Series(l).shift(1).rolling(18).min(), self.data.Low)
        self.ema12 = self.I(lambda c: pd.Series(c).ewm(span=12).mean(), self.data.Close)
        self.slope = self.I(lambda e: (pd.Series(e) - pd.Series(e).shift(3)) / 3, self.ema12)
        self.avg_slope = self.I(lambda s: pd.Series(s).rolling(10).mean(), self.slope)
        self.sma200 = self.I(lambda c: pd.Series(c).rolling(200).mean(), self.data.Close)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        self.atr_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or np.isnan(atr) or atr <= 0:
            return
        slope = self.slope[-1]
        if np.isnan(slope):
            return
        avg_slope = self.avg_slope[-1]
        if np.isnan(avg_slope):
            return
        close = self.data.Close[-1]

        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            if self.units == 0:
                entry_signal = (close > self.don_high_prev[-1] and
                                slope > 0 and
                                slope > avg_slope and
                                close > self.sma200[-1])
            else:
                entry_signal = slope > 2 * avg_slope
            if entry_signal:
                current_entry = close
                if self.units == 0:
                    stop_dist = 2.5 * atr
                    self.atr_entry = atr
                else:
                    if self.trailing_stop is None or self.trailing_stop >= current_entry:
                        return
                    stop_dist = current_entry - self.trailing_stop
                raw_size = 0.01 / (stop_dist / current_entry)
                if self.units == 1:
                    raw_size *= 0.5
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {current_entry:.2f}")
                    if self.units == 1:
                        self.entry_price = current_entry
                        self.trailing_stop = current_entry - 2.5 * atr
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0

        if self.position and self.entry_price:
            signal_exit = (close < self.sma200[-1] or
                           close < self.don_low_prev[-1] or
                           slope < 0)
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {close:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.atr_entry = None
                self.units = 0
                self.bars_held = 0
                return

            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (close - self.entry_price) / self.entry_price
            initial_risk_pct = (2.5 * self.atr_entry) / self.entry_price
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
                print(f"Devantsa: EXIT trail ({self.units} units) at {close:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.atr_entry = None
                self.units = 0
                self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {close:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.atr_entry = None
                self.units = 0
                self.bars_held = 0

if __name__ == "__main__":
    # FIRST: Run standard backtest and print stats (REQUIRED for parsing!)
    print("\nRunning initial backtest for stats extraction...")
    data = pd.read_csv('C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv')
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, T12_SlopePyramid, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T12_SlopePyramid, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T12_SlopePyramid.csv'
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