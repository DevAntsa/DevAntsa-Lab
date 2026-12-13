import numpy as np
import pandas as pd
from backtesting import Strategy, Backtest
import sys
import os

def load_data(filepath):
    data = pd.read_csv(filepath)
    data.columns = data.columns.str.strip().str.lower()
    data = data.drop(columns=[col for col in data.columns if 'unnamed' in col.lower()])
    data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}, inplace=True)
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data = data.drop(columns=['datetime'], errors='ignore')
    return data

def adx(high, low, close):
    period = 14
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    alpha = 1 / period
    
    # True Range
    tr1 = h - l
    tr2 = np.abs(h - c.shift(1))
    tr3 = np.abs(l - c.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    # Directional Movement
    dm_plus = h.diff()
    dm_minus = -l.diff()
    
    # +DM and -DM
    plus_dm_raw = np.where((dm_plus > dm_minus) & (dm_plus > 0), dm_plus, 0)
    minus_dm_raw = np.where((dm_minus > dm_plus) & (dm_minus > 0), dm_minus, 0)
    plus_dm = pd.Series(plus_dm_raw).ewm(alpha=alpha).mean()
    minus_dm = pd.Series(minus_dm_raw).ewm(alpha=alpha).mean()
    
    # Smoothed TR
    tr_smooth = tr.ewm(alpha=alpha).mean()
    
    # Prevent division by zero
    safe_tr = np.maximum(tr_smooth, 1e-6 * np.abs(c).mean() if len(c) > 0 else 1e-6)
    plus_di = 100 * (plus_dm / safe_tr)
    minus_di = 100 * (minus_dm / safe_tr)
    
    # DX
    sum_di = plus_di + minus_di
    dx = 100 * np.abs(plus_di - minus_di) / np.maximum(sum_di, 1e-6)
    dx = pd.Series(dx)  # Ensure it's a Series
    
    # ADX
    adx_val = dx.ewm(alpha=alpha).mean()
    return adx_val

def di_plus(high, low, close):
    period = 14
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    alpha = 1 / period
    
    # True Range
    tr1 = h - l
    tr2 = np.abs(h - c.shift(1))
    tr3 = np.abs(l - c.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    # Directional Movement
    dm_plus = h.diff()
    dm_minus = -l.diff()
    
    # +DM and -DM
    plus_dm_raw = np.where((dm_plus > dm_minus) & (dm_plus > 0), dm_plus, 0)
    minus_dm_raw = np.where((dm_minus > dm_plus) & (dm_minus > 0), dm_minus, 0)
    plus_dm = pd.Series(plus_dm_raw).ewm(alpha=alpha).mean()
    minus_dm = pd.Series(minus_dm_raw).ewm(alpha=alpha).mean()
    
    # Smoothed TR
    tr_smooth = tr.ewm(alpha=alpha).mean()
    
    # Prevent division by zero
    safe_tr = np.maximum(tr_smooth, 1e-6 * np.abs(c).mean() if len(c) > 0 else 1e-6)
    plus_di = 100 * (plus_dm / safe_tr)
    return plus_di

def di_minus(high, low, close):
    period = 14
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    alpha = 1 / period
    
    # True Range
    tr1 = h - l
    tr2 = np.abs(h - c.shift(1))
    tr3 = np.abs(l - c.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    # Directional Movement
    dm_plus = h.diff()
    dm_minus = -l.diff()
    
    # +DM and -DM
    plus_dm_raw = np.where((dm_plus > dm_minus) & (dm_plus > 0), dm_plus, 0)
    minus_dm_raw = np.where((dm_minus > dm_plus) & (dm_minus > 0), dm_minus, 0)
    plus_dm = pd.Series(plus_dm_raw).ewm(alpha=alpha).mean()
    minus_dm = pd.Series(minus_dm_raw).ewm(alpha=alpha).mean()
    
    # Smoothed TR
    tr_smooth = tr.ewm(alpha=alpha).mean()
    
    # Prevent division by zero
    safe_tr = np.maximum(tr_smooth, 1e-6 * np.abs(c).mean() if len(c) > 0 else 1e-6)
    minus_di = 100 * (minus_dm / safe_tr)
    return minus_di

class T06ConfluenceBreakout(Strategy):
    def init(self):
        self.adx = self.I(adx, self.data.High, self.data.Low, self.data.Close)
        self.di_plus = self.I(di_plus, self.data.High, self.data.Low, self.data.Close)
        self.di_minus = self.I(di_minus, self.data.High, self.data.Low, self.data.Close)
        
        self.atr9 = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h) - pd.Series(l),
                       np.abs(pd.Series(h) - pd.Series(c).shift(1)),
                       np.abs(pd.Series(l) - pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(9).mean(), self.data.High, self.data.Low, self.data.Close)
        
        self.atr28 = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h) - pd.Series(l),
                       np.abs(pd.Series(h) - pd.Series(c).shift(1)),
                       np.abs(pd.Series(l) - pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(28).mean(), self.data.High, self.data.Low, self.data.Close)
        
        self.atr14 = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h) - pd.Series(l),
                       np.abs(pd.Series(h) - pd.Series(c).shift(1)),
                       np.abs(pd.Series(l) - pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        
        self.donch_high = self.I(lambda x: pd.Series(x).rolling(20).max().shift(1), self.data.High)
        self.donch_low = self.I(lambda x: pd.Series(x).rolling(20).min().shift(1), self.data.Low)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        
        self.entry_price = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.bars_held = 0
        self.initial_stop_dist = None
        self.units = 0
        self.MAX_UNITS = 2
        self.risk_frac = 0.005  # 0.5% risk per unit
        # OPTIMIZATION (Iteration 5): Added pyramid parameters (MAX_UNITS=2, risk_frac=0.005) to enable scaling into profitable trends while adhering to 0.5% min risk per unit and DD <5% constraint
    
    def _reset(self):
        self.entry_price = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.bars_held = 0
        self.initial_stop_dist = None
        self.units = 0
    
    def next(self):
        atr = self.atr14[-1]
        if np.isnan(atr) or atr <= 0:
            return
        
        # Entry for first unit or add second unit
        if self.units == 0:  # No position
            entry_signal = (
                self.adx[-1] > 30 and  # OPTIMIZATION (Iteration 5): Tightened ADX threshold from 28 to 30 for stronger trend confirmation, filtering out weaker breakouts to improve win rate and BTC-4h Sharpe >0.5
                self.atr9[-1] > 1.20 * self.atr28[-1] and
                self.data.Close[-1] > self.donch_high[-1] and
                self.data.Close[-1] > self.sma200[-1]
                # OPTIMIZATION (Iteration 5): Removed volume filter entirely to match T04's no-volume approach, allowing entries in valid breakouts regardless of volume, targeting BTC-4h alpha and overall Sharpe improvement without sacrificing quality
            )
            if entry_signal:
                entry_price = self.data.Close[-1]
                stop_dist = 2.5 * atr
                rel_stop = stop_dist / entry_price
                raw_size = self.risk_frac / rel_stop
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price - stop_dist
                    self.highest_since_entry = self.data.High[-1]
                    self.bars_held = 0
                    self.initial_stop_dist = stop_dist
                    self.units = 1
                    print(f"Devantsa: ENTRY unit 1 at {entry_price:.2f}")
        elif self.position:  # Has position, check for pyramid add
            if self.units < self.MAX_UNITS and self.position.pl > 0:
                add_signal = (
                    self.adx[-1] > 25 and
                    self.atr9[-1] > 1.10 * self.atr28[-1] and
                    self.data.Close[-1] > self.sma200[-1]
                )
                if add_signal:
                    add_entry = self.data.Close[-1]
                    rel_stop_add = self.initial_stop_dist / add_entry
                    raw_size = self.risk_frac / rel_stop_add
                    size_add = max(0.01, min(0.5, raw_size))
                    if 0 < size_add < 1:
                        self.buy(size=size_add)
                        self.units += 1
                        print(f"Devantsa: ADD unit {self.units} at {add_entry:.2f}")
        
        # Signal exits (applies to entire position)
        if self.position and self.entry_price:
            signal_exit = (
                self.adx[-1] < 18 or
                self.atr9[-1] < 0.85 * self.atr28[-1] or
                self.data.Close[-1] < self.donch_low[-1] or
                self.di_plus[-1] < self.di_minus[-1]
            )
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars, units {self.units}")
                self._reset()
                return
        
        # Trailing stop management and position updates (applies to entire position)
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]
            
            profit = self.highest_since_entry - self.entry_price
            r_multiple = profit / self.initial_stop_dist if self.initial_stop_dist and self.initial_stop_dist > 0 else 0
            if r_multiple > 3.0:
                trail_mult = 2.0
            elif r_multiple > 1.5:
                trail_mult = 2.5
            else:
                trail_mult = 3.0
            new_trail = self.highest_since_entry - trail_mult * atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail
            
            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars, units {self.units}")
                self._reset()
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}, units {self.units}")
                self._reset()

# MOON DEV'S MULTI-DATA TESTING FRAMEWORK
# Tests this strategy on 25+ data sources automatically!
if __name__ == "__main__":
    # FIRST: Run standard backtest and print stats (REQUIRED for parsing!)
    print("\nRunning initial backtest for stats extraction...")
    data = load_data('C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv')

    bt = Backtest(data, T06ConfluenceBreakout, cash=1_000_000, commission=0.001)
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
            test_data = load_data(os.path.join(data_dir, csv_file))

            bt_test = Backtest(test_data, T06ConfluenceBreakout, cash=1_000_000, commission=0.001)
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
        results_df = pd.DataFrame(results)
        os.makedirs('results', exist_ok=True)
        results_csv_path = f'results/T06_ConfluenceBreakout.csv'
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