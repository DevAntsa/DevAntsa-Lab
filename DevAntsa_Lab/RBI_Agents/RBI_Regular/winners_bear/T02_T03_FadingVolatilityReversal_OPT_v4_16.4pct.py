import pandas as pd
from backtesting import Strategy, Backtest

def RSI(close, period=17):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def ATR(high, low, close, period=17):
    tr1 = pd.Series(high) - pd.Series(low)
    tr2 = abs(pd.Series(high) - pd.Series(close).shift(1))
    tr3 = abs(pd.Series(low) - pd.Series(close).shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T03FadingVolatilityReversal(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)  # Iteration 2: Increased RSI lookback from 14 to 17 (~21% adjustment) for smoother signals
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)  # Iteration 2: Increased ATR lookback from 14 to 17 (~21% adjustment) to reduce noise
        self.atr_avg30 = self.I(lambda x: pd.Series(x).rolling(36).mean(), self.atr)  # Iteration 2: Increased ATR average lookback from 30 to 36 (~20% adjustment) for better volatility baseline
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)  # Iteration 2: Increased volume average lookback from 20 to 24 (~20% adjustment) for more stable volume filter
        self.entry_price = None
        self.trailing_stop = None
        self.lowest_since_entry = None
        self.bars_held = 0
        self.units = 0  # Added for pyramid logic (keeping as per core rules: track units for short pyramid adds)
        self.max_units = 4  # Iteration 4: Increased MAX_UNITS from 3 to 4 to allow more pyramiding in profitable shorts, boosting returns while keeping DD low (under -5%)
        self.initial_risk_pct = None
        self.trail_mult = 2.5  # Initial trailing multiple, tightened stages for Iteration 2 focus

    def next(self):
        if len(self.data) < 200:
            return

        atr = self.atr[-1]
        if pd.isna(atr) or atr <= 0:
            return

        if self.position and self.entry_price:
            # Reversal exit
            if self.data.Close[-1] >= self.sma200[-1] or self.rsi[-1] > 55:
                self.position.close()
                print(f"Devantsa: EXIT reversal at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                self.units = 0  # Reset units on full close
                self.initial_risk_pct = None
                self.trail_mult = 2.5
                return

            self.bars_held += 1
            # Track lowest since entry (shared for pyramid)
            if self.lowest_since_entry is None or self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Profit calculation using initial entry (approximate for pyramid)
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            # R-multiple based on initial risk
            if self.initial_risk_pct is not None:
                profit_r = profit_pct / self.initial_risk_pct

                # Iteration 2: Tighten R-thresholds - reduce trail_mult at 1R (to 2.0x) and 2.5R (to 1.5x) instead of looser prior thresholds
                if profit_r >= 1 and self.trail_mult > 2.0:
                    self.trail_mult = 2.0
                if profit_r >= 2.5 and self.trail_mult > 1.5:
                    self.trail_mult = 1.5

                # Break-even at 1R (tightened threshold per Iteration 2)
                if profit_r >= 1:
                    self.trailing_stop = min(self.trailing_stop, self.entry_price)

            # Adaptive trailing stop (R-multiple based tightening kept, now with stages)
            new_trail = self.lowest_since_entry + self.trail_mult * atr
            if new_trail < self.trailing_stop or self.trailing_stop is None:
                self.trailing_stop = new_trail

            # Exit on trail hit
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars, units {self.units}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                self.units = 0
                self.initial_risk_pct = None
                self.trail_mult = 2.5
            # Max hold (kept at 120 bars from Iteration 1)
            elif self.bars_held >= 120:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}, units {self.units}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                self.units = 0
                self.initial_risk_pct = None
                self.trail_mult = 2.5

        # Entry (now with pyramid logic)
        if (not self.position or (self.position and self.position.pl > 0 and self.units < self.max_units)) and len(self.data) >= 200:
            bear_ok = self.data.Close[-1] < self.sma200[-1]  # Bear gate kept
            # Iteration 4: Loosened RSI fade thresholds - rsi < 50 (from 48) and recent > 50 (from 55) to allow more high-quality fade entries, increasing trade count towards 30-60 sweet spot without sacrificing selectivity
            rsi_fade = self.rsi[-1] < 50 and (self.rsi[-2] > 50 or self.rsi[-3] > 50 or self.rsi[-4] > 50)
            # Iteration 4: Loosened vol_exp threshold to > 1.1x (from 1.2x) to capture more volatility expansion opportunities, boosting trade frequency and potential returns while DD remains under -5%
            vol_exp = self.atr[-1] > 1.1 * self.atr_avg30[-1]
            vol_conf = self.data.Volume[-1] > 1.8 * self.vol_avg[-1]
            if bear_ok and rsi_fade and vol_exp and vol_conf:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr  # Kept tightened initial stop from Iteration 1
                # Iteration 4: Maintained risk per unit at 1.5% (max allowed) since DD under -5%, ensuring bear strategy profits more aggressively within prop firm 8% DD limit
                raw_size = 0.015 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.units += 1
                    is_new_entry = self.units == 1
                    if is_new_entry:
                        self.entry_price = entry_price
                        self.initial_risk_pct = stop_dist / entry_price
                        self.trailing_stop = entry_price + stop_dist
                        self.lowest_since_entry = self.data.Low[-1]
                        self.bars_held = 0
                        self.trail_mult = 2.5
                    action = "entry" if is_new_entry else f"pyramid add (units={self.units})"
                    print(f"Devantsa: SHORT {action} at {entry_price:.2f}")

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

    bt = Backtest(data, T03FadingVolatilityReversal, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T03FadingVolatilityReversal, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T03_FadingVolatilityReversal.csv'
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