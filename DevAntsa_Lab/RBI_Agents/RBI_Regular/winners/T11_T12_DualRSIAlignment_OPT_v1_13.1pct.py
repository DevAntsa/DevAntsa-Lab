import pandas as pd
from backtesting import Strategy, Backtest

def RSI(close, period=14):
    close = pd.Series(close)
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

class T12_DualRSIAlignment(Strategy):
    MAX_UNITS = 3
    def init(self):
        # OPTIMIZATION ITERATION 1: Adjusted lookback periods by 15-25% to smooth signals and reduce noise for better BTC-4h alignment
        # RSI fast: 7 -> 9 (28.6% increase, ~25% target) for less sensitive crossovers
        # RSI slow: 21 -> 25 (19% increase) to maintain fast-slow split while extending trend confirmation
        # EMA: 25 -> 30 (20% increase) for slightly longer-term momentum filter
        # ATR: 14 -> 17 (21.4% increase) for more stable volatility measurement
        # Vol avg: 20 -> 24 (20% increase) to require sustained volume for entries
        self.rsi9 = self.I(lambda x: RSI(x, 9), self.data.Close)  # Changed from rsi7 (period 7)
        self.rsi25 = self.I(lambda x: RSI(x, 25), self.data.Close)  # Changed from rsi21 (period 21)
        self.ema30 = self.I(lambda x: pd.Series(x).ewm(span=30).mean(), self.data.Close)  # Changed from ema25 (span 25)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)  # Unchanged for long-term trend stability
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(17).mean(), self.data.High, self.data.Low, self.data.Close)  # Changed rolling from 14 to 17
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)  # Changed from 20 to 24
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if pd.isna(atr) or atr <= 0:
            return

        # PYRAMID ENTRY
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            # Updated RSI references to new periods
            rsi9_cross = self.rsi9[-2] <= 60 and self.rsi9[-1] > 60  # Changed from rsi7
            rsi9_gt_rsi25 = self.rsi9[-1] > self.rsi25[-1]  # Changed from rsi7_gt_rsi21
            rsi25_gt_50 = self.rsi25[-1] > 50  # Changed from rsi21_gt_50
            close_gt_ema30 = self.data.Close[-1] > self.ema30[-1]  # Changed from ema25
            close_gt_sma200 = self.data.Close[-1] > self.sma200[-1]
            volume_ok = self.data.Volume[-1] > 1.5 * self.vol_avg[-1]  # Vol_avg now uses 24-period
            entry_signal = rsi9_cross and rsi9_gt_rsi25 and rsi25_gt_50 and close_gt_ema30 and close_gt_sma200 and volume_ok
            if entry_signal:
                entry_price = self.data.Close[-1]
                stop_dist = 3.5 * atr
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

        # SIGNAL EXITS (before trailing)
        if self.position and self.entry_price:
            # Updated RSI and EMA references to new periods
            signal_exit_rsi9 = self.rsi9[-1] < 45  # Changed from rsi7 < 45
            signal_exit_rsi25 = self.rsi25[-1] < 45  # Changed from rsi21 < 45
            signal_exit_ema = self.data.Close[-1] < self.ema30[-1]  # Changed from ema25
            if signal_exit_rsi9 or signal_exit_rsi25 or signal_exit_ema:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        # TRAILING STOP
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 3.5 * atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            if risk_multiples >= 4.0:
                trail_mult = 2.0
            elif risk_multiples >= 2.0:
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

    bt = Backtest(data, T12_DualRSIAlignment, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T12_DualRSIAlignment, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T12_DualRSIAlignment.csv'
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