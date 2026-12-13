import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def ATR(high, low, close, period):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(window=period).mean()

class T05KeltnerExpansion(Strategy):
    def init(self):
        # OPTIMIZATION CHANGES (Iteration 3): Focused on adaptive trailing stops and tighter risk management to improve Sharpe and DD protection.
        # - Tightened initial stop distance from 4.0x ATR to 3.0x ATR for reduced risk per trade and better DD control (helps protect against large losses).
        # - Implemented adaptive trailing stop multipliers based on unrealized R multiples: default 3.0x ATR trail, tighten to 2.0x ATR when >=1.5R profit achieved, further to 1.5x ATR at >=3.0R (replaces fixed 3.0x trail; aims to lock in profits dynamically without previous 2R/4R structure).
        # - Adjusted signal exit contraction threshold from 0.7x to 0.75x ATR_slow (less sensitive to minor volatility contractions, allowing trades to run longer for potential return gains while maintaining exit discipline).
        # These changes prioritize Sharpe improvement (via better profit protection) and DD under 5%, without repeating prior iterations' focus on lookbacks or basic signal exits.
        self.atr17 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.atr12 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 12)
        self.atr36 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 36)
        self.ema24 = self.I(lambda x: pd.Series(x).ewm(span=24).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)

        self.entry_price = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.bars_held = 0
        self.initial_risk = None
        self.trail_mult = None

    def next(self):
        atr17 = self.atr17[-1]
        if pd.isna(atr17) or atr17 <= 0:
            return

        # Entry
        if not self.position:
            breakout = self.data.Close[-1] > (self.ema24[-1] + 2 * atr17)
            expansion = self.atr12[-1] > self.atr36[-1]
            trend_ok = self.data.Close[-1] > self.sma200[-1]
            if breakout and expansion and trend_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 3.0 * atr17
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price - stop_dist
                    self.highest_since_entry = self.data.High[-1]
                    self.bars_held = 0
                    self.initial_risk = stop_dist
                    self.trail_mult = 3.0
                    print(f"Devantsa: Entry signal detected at {entry_price:.2f}")

        # Position management
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            # Adaptive trailing multiplier based on unrealized R
            if self.initial_risk and self.initial_risk > 0:
                current_profit = self.highest_since_entry - self.entry_price
                unrealized_r = current_profit / self.initial_risk
                if unrealized_r >= 3.0:
                    self.trail_mult = 1.5
                elif unrealized_r >= 1.5:
                    self.trail_mult = 2.0
                else:
                    self.trail_mult = 3.0

            # Signal exits first
            signal_exit = (self.data.Close[-1] < self.ema24[-1]) or (self.atr12[-1] < 0.75 * self.atr36[-1])
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.bars_held = 0
                self.initial_risk = None
                self.trail_mult = None
                return

            # Trailing stop (using adaptive multiplier)
            if self.trail_mult is not None:
                new_trail = self.highest_since_entry - self.trail_mult * self.atr17[-1]
                if new_trail > self.trailing_stop:
                    self.trailing_stop = new_trail

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.bars_held = 0
                self.initial_risk = None
                self.trail_mult = None
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.bars_held = 0
                self.initial_risk = None
                self.trail_mult = None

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

    bt = Backtest(data, T05KeltnerExpansion, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T05KeltnerExpansion, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T05_KeltnerExpansion.csv'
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