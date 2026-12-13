import pandas as pd
from backtesting import Strategy, Backtest

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

class T06DualPathFadeStrategy(Strategy):
    MAX_HOLD_BARS = 120  # OPTIMIZATION CHANGE (Iter1): Reduced from 150 to 120 bars for tighter hold periods, aiming for smoother equity curve and reduced exposure time

    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.low20 = self.I(lambda x: pd.Series(x).rolling(20).min().shift(1), self.data.Low)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if pd.isna(atr) or atr <= 0:
            return

        # REVERSAL EXIT: Close if bear thesis breaks (BEFORE entry logic)
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT reversal at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                return

        # SIMPLE TRAILING STOP ENTRY (NO PYRAMID - MODE 1)
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            volume_ok = self.data.Volume[-1] > 2.0 * self.vol_avg[-1]  # OPTIMIZATION CHANGE (Iter1): Increased volume threshold from 1.5x to 2.0x to add stricter entry filter, reducing trade count towards 30-60 sweet spot for higher quality signals and better Sharpe

            # Path A: Sequential Red Bar Pattern
            red1 = self.data.Close[-3] < self.data.Open[-3]
            red2 = self.data.Close[-2] < self.data.Open[-2]
            red3 = self.data.Close[-1] < self.data.Open[-1]
            declining_closes = self.data.Close[-3] > self.data.Close[-2] > self.data.Close[-1]
            vol_confirm_a = self.data.Volume[-1] > (self.data.Volume[-2] + self.data.Volume[-3]) / 2
            path_a = red1 and red2 and red3 and declining_closes and vol_confirm_a

            # Path B: RSI Fade + Price Breakdown
            rsi_cross = self.rsi[-1] < 48 and (self.rsi[-2] > 52 or self.rsi[-3] > 52) and self.rsi[-1] < self.rsi[-2]
            breakdown = self.data.Close[-1] < self.low20[-1]
            path_b = rsi_cross and breakdown

            entry_signal = bear_ok and volume_ok and (path_a or path_b)

            if entry_signal:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr  # OPTIMIZATION CHANGE (Iter1): Tightened initial stop from 2.5x ATR to 2.0x ATR to reduce risk exposure, improve max DD (target <8%), and create smoother equity curve as Sharpe <0.6
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist  # Initial stop ABOVE for short
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
                    print(f"Devantsa: SHORT entry at {entry_price:.2f}")

        # TRAILING STOP MANAGEMENT (SIMPLE FIXED MULTIPLIER FOR MODE 1)
        if self.position and self.entry_price:
            self.bars_held += 1

            # Track LOWEST since entry
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # OPTIMIZATION CHANGE (Iter1): Tightened trailing stop multiplier from 3.0x ATR to 2.5x ATR above lowest for quicker exits on reversals, supporting smoother curve and DD protection
            new_trail = self.lowest_since_entry + 2.5 * atr
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail

            # Break-even at 1R profit
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = 2.0 * atr / self.entry_price  # Updated to match new initial stop distance
            if profit_pct >= initial_risk_pct:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)

            # Exit if price RISES above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
            # Max hold safety
            elif self.bars_held >= self.MAX_HOLD_BARS:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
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

    bt = Backtest(data, T06DualPathFadeStrategy, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T06DualPathFadeStrategy, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T06_DualPathFade.csv'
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