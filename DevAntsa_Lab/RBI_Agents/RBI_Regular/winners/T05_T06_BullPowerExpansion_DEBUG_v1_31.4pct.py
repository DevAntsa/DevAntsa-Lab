import pandas as pd
from backtesting import Strategy, Backtest

def ATR(high, low, close, period=14):
    high_low = pd.Series(high) - pd.Series(low)
    high_close = abs(pd.Series(high) - pd.Series(close).shift(1))
    low_close = abs(pd.Series(low) - pd.Series(close).shift(1))
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T06BullPowerExpansion(Strategy):
    MAX_UNITS = 2
    def init(self):
        self.ema13 = self.I(lambda x: pd.Series(x).ewm(span=13).mean(), self.data.Close)
        self.bullpower = self.I(lambda h, ema: pd.Series(h) - pd.Series(ema), self.data.High, self.ema13)
        self.ema_bp = self.I(lambda bp: pd.Series(bp).ewm(span=13).mean(), self.bullpower)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.ema21 = self.I(lambda x: pd.Series(x).ewm(span=21).mean(), self.data.Close)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # PYRAMID ENTRY
        can_enter = self.units < self.MAX_UNITS
        entry_signal = False
        add_signal = False

        if can_enter:
            if self.units == 0:
                if len(self.bullpower) >= 11:
                    past_max_bp = max(self.bullpower[-11:-1])
                    bp_expansion = self.bullpower[-1] > past_max_bp
                    bp_positive_5 = (self.bullpower[-1] > 0 and
                                     self.bullpower[-2] > 0 and
                                     self.bullpower[-3] > 0 and
                                     self.bullpower[-4] > 0 and
                                     self.bullpower[-5] > 0)
                    trend_ok = self.data.Close[-1] > self.sma200[-1]
                    volume_ok = self.data.Volume[-1] > 1.5 * self.vol_avg[-1]
                    entry_signal = bp_expansion and bp_positive_5 and trend_ok and volume_ok
                else:
                    entry_signal = False
            else:
                # Unit 2: only if profitable and add conditions
                if self.position and self.position.pl > 0:
                    bp_positive = self.bullpower[-1] > 0
                    bp_above_ema = self.bullpower[-1] > self.ema_bp[-1]
                    add_signal = bp_positive and bp_above_ema
                    entry_signal = add_signal
                else:
                    can_enter = False

        if can_enter and entry_signal:
            entry_price = self.data.Close[-1]
            stop_dist = 2.5 * atr
            raw_size = 0.005 / (stop_dist / entry_price)  # 0.5% risk per unit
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

        # SIGNAL EXITS
        if self.position and self.entry_price:
            signal_exit = False
            bp_weakness = (self.bullpower[-1] < 0 and self.bullpower[-2] < 0)
            trend_reversal = self.data.Close[-1] < self.ema21[-1]
            signal_exit = bp_weakness or trend_reversal
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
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
    data = data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')

    bt = Backtest(data, T06BullPowerExpansion, cash=1_000_000, commission=0.001)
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
            test_data = test_data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
            test_data['datetime'] = pd.to_datetime(test_data['datetime'])
            test_data = test_data.set_index('datetime')

            bt_test = Backtest(test_data, T06BullPowerExpansion, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T06_BullPowerExpansion.csv'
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