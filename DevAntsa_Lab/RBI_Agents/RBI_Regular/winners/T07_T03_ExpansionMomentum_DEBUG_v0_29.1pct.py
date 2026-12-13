import pandas as pd
import math
from backtesting import Strategy, Backtest

def ATR(high, low, close, period):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T03ExpansionMomentum(Strategy):
    MAX_UNITS = 2
    
    def init(self):
        self.atr9 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 9)
        self.atr28 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 28)
        self.ema10 = self.I(lambda x: pd.Series(x).ewm(span=10).mean(), self.data.Close)
        self.ema25 = self.I(lambda x: pd.Series(x).ewm(span=25).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.high15 = self.I(lambda x: pd.Series(x).shift(1).rolling(15).max(), self.data.High)
        self.low15 = self.I(lambda x: pd.Series(x).shift(1).rolling(15).min(), self.data.Low)
        
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        self.initial_risk_pct = 0.0

    def next(self):
        atr = self.atr9[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        close = self.data.Close[-1]
        high = self.data.High[-1]

        # Initial entry (unit 1)
        if self.units == 0 and not self.position:
            vol_expand = self.atr9[-1] > 1.25 * self.atr28[-1]
            breakout = close > self.high15[-1]
            ema_stack = (self.ema10[-1] > self.ema25[-1]) and (self.ema25[-1] > self.sma200[-1])
            if vol_expand and breakout and ema_stack:
                entry_price = close
                stop_dist = 2.0 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price - stop_dist
                    self.highest_since_entry = high
                    self.bars_held = 0
                    self.initial_risk_pct = stop_dist / entry_price

        # Pyramid add (unit 2)
        if self.units == 1 and self.position and self.position.pl > 0:
            vol_accel = self.atr9[-1] > 1.4 * self.atr28[-1]
            if vol_accel:
                current_atr = self.atr9[-1]
                stop_dist_add = 2.0 * current_atr
                raw_size = 0.01 / (stop_dist_add / close)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ADD unit {self.units} at {close:.2f}")
                    # Do not update entry_price or initial_risk_pct; keep initial for trail calc

        # Signal exits
        if self.position:
            self.bars_held += 1
            signal_exit = False
            vol_contract = self.atr9[-1] < 0.8 * self.atr28[-1]
            ema_cross_bear = (self.ema10[-2] >= self.ema25[-2]) and (self.ema10[-1] < self.ema25[-1])
            breakdown = close < self.low15[-1]
            if vol_contract or ema_cross_bear or breakdown:
                signal_exit = True
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal ({self.units} units) at {close:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                self.initial_risk_pct = 0.0
                return

            # Adaptive trailing stop management
            if self.entry_price and self.initial_risk_pct > 0:
                if high > self.highest_since_entry:
                    self.highest_since_entry = high

                profit_pct = (close - self.entry_price) / self.entry_price
                risk_multiples = profit_pct / max(self.initial_risk_pct, 0.001)

                if risk_multiples >= 3.0:
                    trail_mult = 2.0
                elif risk_multiples >= 1.5:
                    trail_mult = 2.5
                else:
                    trail_mult = 3.0

                current_atr = self.atr9[-1]
                new_trail = self.highest_since_entry - trail_mult * current_atr
                if new_trail > self.trailing_stop:
                    self.trailing_stop = new_trail

                # Exit on trail hit
                if self.data.Low[-1] <= self.trailing_stop:
                    self.position.close()
                    print(f"Devantsa: EXIT trail ({self.units} units) at {close:.2f}, held {self.bars_held} bars")
                    self.entry_price = None
                    self.trailing_stop = None
                    self.highest_since_entry = None
                    self.units = 0
                    self.bars_held = 0
                    self.initial_risk_pct = 0.0
                # Max hold safety valve
                elif self.bars_held >= 150:
                    self.position.close()
                    print(f"Devantsa: EXIT max hold ({self.units} units) at {close:.2f}")
                    self.entry_price = None
                    self.trailing_stop = None
                    self.highest_since_entry = None
                    self.units = 0
                    self.bars_held = 0
                    self.initial_risk_pct = 0.0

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

    bt = Backtest(data, T03ExpansionMomentum, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T03ExpansionMomentum, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T03_ExpansionMomentum.csv'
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