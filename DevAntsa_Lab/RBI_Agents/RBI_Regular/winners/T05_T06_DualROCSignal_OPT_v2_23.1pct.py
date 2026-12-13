import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def ROC(close, period):
    close = pd.Series(close)
    return close.pct_change(period)

class T06_DualROCSignal(Strategy):
    MAX_UNITS = 3
    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.roc5 = self.I(ROC, self.data.Close, 5)
        self.roc21 = self.I(ROC, self.data.Close, 21)
        self.ema14 = self.I(lambda x, n: pd.Series(x).ewm(span=n).mean(), self.data.Close, 14)
        self.ema30 = self.I(lambda x, n: pd.Series(x).ewm(span=n).mean(), self.data.Close, 30)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or pd.isna(atr) or atr <= 0:
            return

        # PYRAMID ENTRY
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            roc5_val = self.roc5[-1]
            roc21_val = self.roc21[-1]
            ema14_val = self.ema14[-1]
            ema30_val = self.ema30[-1]
            sma200_val = self.sma200[-1]
            vol_ok = self.data.Volume[-1] > 1.5 * self.vol_avg[-1]
            trend_ok = self.data.Close[-1] > sma200_val
            ema_ok = ema14_val > ema30_val
            momentum_ok = roc5_val > 0.02 and roc21_val > 0 and roc5_val > roc21_val
            entry_signal = trend_ok and ema_ok and momentum_ok and vol_ok
            if entry_signal and not pd.isna(roc5_val) and not pd.isna(roc21_val) and not pd.isna(ema14_val) and not pd.isna(ema30_val) and not pd.isna(sma200_val):
                entry_price = self.data.Close[-1]
                stop_dist = 3.0 * atr  # CHANGE 1: Tightened initial stop from 3.5x to 3.0x ATR to reduce risk per trade and improve Sharpe by limiting downside exposure
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price - stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0

        # SIGNAL EXITS (before trailing check) - Iteration 2 Focus: Improved with crossover detection and additional momentum loss signal
        if self.position and self.entry_price:
            roc5_val = self.roc5[-1]
            roc21_val = self.roc21[-1]
            # CHANGE 2: Enhanced signal exits with ROC crossovers (reversal detection) and price below EMA14 for faster exit on weakening momentum
            roc5_cross_bear = (self.roc5[-2] >= 0 and roc5_val < 0) if len(self.roc5) > 1 else False
            roc21_cross_bear = (self.roc21[-2] >= -0.01 and roc21_val < -0.01) if len(self.roc21) > 1 else False
            ema_cross_bear = self.ema14[-2] > self.ema30[-2] and self.ema14[-1] <= self.ema30[-1]
            price_below_ema = self.data.Close[-1] < self.ema14[-1]
            signal_exit = roc5_cross_bear or roc21_cross_bear or ema_cross_bear or price_below_ema
            if signal_exit and not pd.isna(roc5_val) and not pd.isna(roc21_val):
                self.position.close()
                print(f"Devantsa: EXIT signal ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        # TRAILING STOP MANAGEMENT (safety net)
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 3.0 * atr / self.entry_price  # Updated to match new stop_dist
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            # CHANGE 3: Tightened trailing multiples (from 2.0/2.5/3.0 to 1.8/2.2/2.8) to lock in profits earlier and boost Sharpe without sacrificing too much upside
            if risk_multiples >= 4.0:
                trail_mult = 1.8
            elif risk_multiples >= 2.0:
                trail_mult = 2.2
            else:
                trail_mult = 2.8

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
            elif self.bars_held >= 200:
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
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, T06_DualROCSignal, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T06_DualROCSignal, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T06_DualROCSignal.csv'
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