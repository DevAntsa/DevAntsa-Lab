import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest
import os
import sys

def true_range(high, low, close):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    hl = high - low
    hc = abs(high - close.shift(1))
    lc = abs(low - close.shift(1))
    tr = pd.concat([hl, hc, lc], axis=1).max(axis=1)
    return tr

def plus_dm(high, low):
    high = pd.Series(high)
    low = pd.Series(low)
    raw_dm_plus = high - high.shift(1)
    raw_dm_minus = low.shift(1) - low
    dm_plus = raw_dm_plus.where((raw_dm_plus > raw_dm_minus) & (raw_dm_plus > 0), 0.0)
    dm_minus = raw_dm_minus.where((raw_dm_minus > raw_dm_plus) & (raw_dm_minus > 0), 0.0)
    return dm_plus, dm_minus

def compute_atr(high, low, close, n):
    tr = true_range(high, low, close)
    atr = tr.ewm(alpha=1/n, adjust=False).mean()
    return atr

def compute_pdi(high, low, close, n):
    tr = true_range(high, low, close)
    dm_plus, _ = plus_dm(high, low)
    atr = tr.ewm(alpha=1/n, adjust=False).mean()
    sm_dm_plus = dm_plus.ewm(alpha=1/n, adjust=False).mean()
    pdi = 100 * (sm_dm_plus / np.maximum(atr, 0.001))
    return pdi

def compute_mdi(high, low, close, n):
    tr = true_range(high, low, close)
    _, dm_minus = plus_dm(high, low)
    atr = tr.ewm(alpha=1/n, adjust=False).mean()
    sm_dm_minus = dm_minus.ewm(alpha=1/n, adjust=False).mean()
    mdi = 100 * (sm_dm_minus / np.maximum(atr, 0.001))
    return mdi

def compute_adx(high, low, close, n):
    tr = true_range(high, low, close)
    dm_plus, dm_minus = plus_dm(high, low)
    atr = tr.ewm(alpha=1/n, adjust=False).mean()
    sm_dm_plus = dm_plus.ewm(alpha=1/n, adjust=False).mean()
    sm_dm_minus = dm_minus.ewm(alpha=1/n, adjust=False).mean()
    pdi = 100 * (sm_dm_plus / np.maximum(atr, 0.001))
    mdi = 100 * (sm_dm_minus / np.maximum(atr, 0.001))
    dx = (abs(pdi - mdi) / np.maximum(pdi + mdi, 0.001)) * 100
    adx = dx.ewm(alpha=1/n, adjust=False).mean()
    return adx

class T11_DualSignalFusion(Strategy):
    MAX_UNITS = 2

    def init(self):
        high = self.data.High
        low = self.data.Low
        close = self.data.Close
        self.atr14 = self.I(compute_atr, high, low, close, 14)
        self.atr9 = self.I(compute_atr, high, low, close, 9)
        self.atr28 = self.I(compute_atr, high, low, close, 28)
        self.adx = self.I(compute_adx, high, low, close, 14)
        self.pdi = self.I(compute_pdi, high, low, close, 14)
        self.mdi = self.I(compute_mdi, high, low, close, 14)
        self.don_high = self.I(lambda x: pd.Series(x).rolling(20).max().shift(1), high)
        self.high14 = self.I(lambda x: pd.Series(x).rolling(14).max().shift(1), high)
        self.low14 = self.I(lambda x: pd.Series(x).rolling(14).min().shift(1), low)
        self.ema8 = self.I(lambda x: pd.Series(x).ewm(span=8).mean(), close)
        self.ema21 = self.I(lambda x: pd.Series(x).ewm(span=21).mean(), close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), close)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr14[-1]
        if np.isnan(atr) or atr <= 0:
            return

        if self.units < self.MAX_UNITS:
            shared_ok = self.data.Close[-1] > self.sma200[-1] and self.pdi[-1] > self.mdi[-1]
            pathA_ok = self.data.Close[-1] > self.don_high[-1] and self.adx[-1] > 22
            pathB_ok = self.atr9[-1] > 1.25 * self.atr28[-1] and self.data.Close[-1] > self.high14[-1] and self.ema8[-1] > self.ema21[-1]
            any_path = pathA_ok or pathB_ok
            both_paths = pathA_ok and pathB_ok

            if shared_ok and any_path:
                print(f"Devantsa: Entry conditions met - shared_ok: {shared_ok}, pathA: {pathA_ok}, pathB: {pathB_ok}, units: {self.units}")

            if self.units == 0:
                if shared_ok and any_path:
                    entry_price = self.data.Close[-1]
                    stop_dist = 2.5 * atr
                    raw_size = 0.01 / (stop_dist / entry_price)
                    size = max(0.01, min(0.5, raw_size))
                    print(f"Devantsa: Calculated size: {size:.4f} for entry at {entry_price:.2f}")
                    if 0 < size < 1:
                        self.buy(size=size)
                        self.units += 1
                        print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price - stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0

            elif self.units == 1:
                if self.data.Close[-1] > self.entry_price and shared_ok and both_paths:
                    entry_price = self.data.Close[-1]
                    stop_dist = 2.5 * atr
                    raw_size = 0.01 / (stop_dist / entry_price)
                    size = max(0.01, min(0.5, raw_size))
                    print(f"Devantsa: Calculated size: {size:.4f} for second unit at {entry_price:.2f}")
                    if 0 < size < 1:
                        self.buy(size=size)
                        self.units += 1
                        print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")

        if self.position and self.entry_price:
            signal_exit = False
            cross_bear = self.pdi[-2] > self.mdi[-2] and self.pdi[-1] <= self.mdi[-1]
            signal_exit = (self.data.Close[-1] < self.low14[-1]) or (self.adx[-1] < 18) or cross_bear
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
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

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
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

    # FIRST: Run standard backtest and print stats (REQUIRED for parsing!)
    print("\nRunning initial backtest for stats extraction...")
    data = pd.read_csv('C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv')
    data.columns = data.columns.str.strip().str.lower()
    data = data.drop(columns=[col for col in data.columns if 'unnamed' in col.lower()])
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data = data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})

    bt = Backtest(data, T11_DualSignalFusion, cash=1_000_000, commission=0.001)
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
            test_data = test_data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})

            bt_test = Backtest(test_data, T11_DualSignalFusion, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T11_DualSignalFusion.csv'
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