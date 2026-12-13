import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest

def directional_movement(high, low, close, period):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    delta_high = high.diff()
    delta_low = low.diff()
    up_move = delta_high.where((delta_high > -delta_low) & (delta_high > 0), 0.0)
    down_move = -delta_low.where((-delta_low > delta_high) & (-delta_low > 0), 0.0)
    tr = pd.concat([high - low, abs(high - close.shift(1)), abs(low - close.shift(1))], axis=1).max(axis=1)
    alpha = 1.0 / period
    plus_dm_smoothed = up_move.ewm(alpha=alpha).mean()
    minus_dm_smoothed = down_move.ewm(alpha=alpha).mean()
    tr_smoothed = tr.ewm(alpha=alpha).mean()
    plus_di = 100 * (plus_dm_smoothed / tr_smoothed)
    minus_di = 100 * (minus_dm_smoothed / tr_smoothed)
    dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
    adx = dx.ewm(alpha=alpha).mean()
    return adx, plus_di, minus_di

def atr(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr = pd.concat([high - low, abs(high - close.shift(1)), abs(low - close.shift(1))], axis=1).max(axis=1)
    alpha = 1.0 / period
    return tr.ewm(alpha=alpha).mean()

class T01_StrictIgnition(Strategy):
    def init(self):
        self.adx, self.plus_di, self.minus_di = self.I(directional_movement, self.data.High, self.data.Low, self.data.Close, 17)
        self.atr = self.I(atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.ema25 = self.I(lambda x: pd.Series(x).ewm(span=25).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda v: pd.Series(v).rolling(20).mean(), self.data.Volume)
        self.entry_price = None
        self.stop_price = None
        self.bars_held = 0
        self.highest = None
        self.atr_entry = None

    def next(self):
        if self.position:
            self.bars_held += 1
            # OPTIMIZATION CHANGE 1: Improve signal exits - Add SMA200 cross below as exit to protect long-term trend reversal
            exit_sma = self.data.Close[-1] < self.sma200[-1]
            # OPTIMIZATION CHANGE 2: Improve signal exits - Change DI exit to continuous bearish condition (plus_di < minus_di) instead of just cross, to exit on any bearish reversal signal
            exit_di_bear = self.plus_di[-1] < self.minus_di[-1]
            exit_adx = self.adx[-1] < 25  # Also slightly tighten ADX exit threshold from 20 to 25 to exit earlier on trend weakening
            exit_ema = self.data.Close[-1] < self.ema25[-1]
            if exit_adx or exit_di_bear or exit_ema or exit_sma:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.stop_price = None
                self.bars_held = 0
                self.highest = None
                self.atr_entry = None
                return
            # OPTIMIZATION CHANGE 3: Add adaptive trailing stop logic based on R-multiples (initial 3.0x ATR fixed, tighten to 2.5x/2.0x ATR trail from highest when 1R/2R profit reached) - This locks in profits and improves risk-adjusted returns like in DirectionalIgnition
            if self.highest is not None and self.atr_entry is not None:
                self.highest = max(self.highest, self.data.High[-1])
                r_profit = (self.highest - self.entry_price) / (3.0 * self.atr_entry)
                if r_profit >= 1.0:
                    trail_stop = self.highest - 2.5 * self.atr[-1]
                    if trail_stop > self.stop_price:
                        self.stop_price = trail_stop
                        print(f"Devantsa: Trail updated to {self.stop_price:.2f} (1R reached)")
                if r_profit >= 2.0:
                    trail_stop = self.highest - 2.0 * self.atr[-1]
                    if trail_stop > self.stop_price:
                        self.stop_price = trail_stop
                        print(f"Devantsa: Tight trail to {self.stop_price:.2f} (2R reached)")
            if self.stop_price and self.data.Low[-1] <= self.stop_price:
                self.position.close()
                print(f"Devantsa: EXIT stop at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.stop_price = None
                self.bars_held = 0
                self.highest = None
                self.atr_entry = None
                return
            if self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.stop_price = None
                self.bars_held = 0
                self.highest = None
                self.atr_entry = None
                return
        else:
            self.bars_held = 0
            if np.isnan(self.vol_avg[-1]) or np.isnan(self.adx[-1]):
                return
            adx_cross = self.adx[-2] <= 25 and self.adx[-1] > 25
            di_spread = self.plus_di[-1] >= self.minus_di[-1] + 5
            ema_ok = self.data.Close[-1] > self.ema25[-1]
            sma_ok = self.data.Close[-1] > self.sma200[-1]
            vol_ok = self.data.Volume[-1] > 1.1 * self.vol_avg[-1]
            if adx_cross and di_spread and ema_ok and sma_ok and vol_ok:
                atr_val = self.atr[-1]
                if atr_val is not None and atr_val > 0:
                    entry_p = self.data.Close[-1]
                    stop_dist = 3 * atr_val
                    initial_stop = entry_p - stop_dist
                    risk_pct = stop_dist / entry_p
                    if risk_pct > 0:
                        raw_size = 0.01 / risk_pct
                        size = max(0.01, min(0.5, raw_size))
                        if 0 < size < 1:
                            self.buy(size=size)
                            self.entry_price = entry_p
                            self.stop_price = initial_stop
                            self.bars_held = 0
                            self.highest = entry_p
                            self.atr_entry = atr_val
                            print(f"Devantsa: ENTRY at {entry_p:.2f}")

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

    bt = Backtest(data, T01_StrictIgnition, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T01_StrictIgnition, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T01_StrictIgnition.csv'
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