import pandas as pd
import math
from backtesting import Strategy, Backtest

def williams_r(high, low, close, period=14):
    high_series = pd.Series(high)
    low_series = pd.Series(low)
    close_series = pd.Series(close)
    hh = high_series.rolling(period).max()
    ll = low_series.rolling(period).min()
    wr = -100 * (hh - close_series) / (hh - ll)
    return wr

def rsi(close, period=14):
    close = pd.Series(close)
    delta = close.diff()
    gain = delta.where(delta > 0, 0)
    loss = -delta.where(delta < 0, 0)
    avg_gain = gain.rolling(window=period, min_periods=1).mean()
    avg_loss = loss.rolling(window=period, min_periods=1).mean()
    rs = avg_gain / avg_loss
    rsi_val = 100 - (100 / (1 + rs))
    return rsi_val

class T09_OverboughtContinuation(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.wr = self.I(williams_r, self.data.High, self.data.Low, self.data.Close, 14)
        # OPTIMIZATION ITERATION 1: Changed from 20 to 30 periods for stricter breakout detection to reduce trade count and improve selectivity
        self.high30 = self.I(lambda x: pd.Series(x).rolling(30).max().shift(1), self.data.High)
        # OPTIMIZATION ITERATION 3: Changed low period from 30 to 25 for quicker detection of breakdown in signal exits, aiming to reduce drawdowns
        self.low25 = self.I(lambda x: pd.Series(x).rolling(25).min().shift(1), self.data.Low)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean().shift(1), self.data.Close)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        # OPTIMIZATION ITERATION 3: Added RSI indicator for additional signal exit condition to catch oversold reversals earlier
        self.rsi = self.I(rsi, self.data.Close, 14)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        close = self.data.Close[-1]
        high = self.data.High[-1]

        # PYRAMID ENTRY
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            trend_ok = close > self.sma200[-1]
            # OPTIMIZATION ITERATION 1: Tightened WR thresholds to -15 (unit 1) and -25 (unit 2) for higher selectivity, aiming to improve win rate and reduce churning
            if self.units == 0:
                momentum_ok = self.wr[-1] > -15
                breakout_ok = close > self.high30[-1]
                entry_signal = trend_ok and momentum_ok and breakout_ok
            else:
                momentum_ok = self.wr[-1] > -25
                entry_signal = trend_ok and momentum_ok
            if entry_signal:
                entry_price = close
                stop_dist = 2.5 * atr
                # OPTIMIZATION ITERATION 1: Reduced risk per unit to 0.5% (from 0.7%) to prioritize DD protection and bring max DD under 5% threshold
                raw_size = 0.005 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price - stop_dist
                        self.highest_since_entry = high
                        self.bars_held = 0

        # SIGNAL EXITS
        if self.position and self.entry_price:
            # OPTIMIZATION ITERATION 3: Improved signal exits by tightening WR threshold to -70 (from -60), using low25 instead of low30, adding RSI < 30, and trend reversal close < SMA200 to protect against reversals and improve Sharpe
            signal_exit = self.wr[-1] < -70 or close < self.low25[-1] or self.rsi[-1] < 30 or close < self.sma200[-1]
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
            if high > self.highest_since_entry:
                self.highest_since_entry = high

            profit_pct = (close - self.entry_price) / self.entry_price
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
            # OPTIMIZATION ITERATION 1: Reduced max hold to 100 bars (from 150) to limit exposure and protect against prolonged drawdowns
            elif self.bars_held >= 100:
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
    data = data.set_index(pd.to_datetime(data['datetime']))

    bt = Backtest(data, T09_OverboughtContinuation, cash=1_000_000, commission=0.001)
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
            test_data = test_data.set_index(pd.to_datetime(test_data['datetime']))

            bt_test = Backtest(test_data, T09_OverboughtContinuation, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T09_OverboughtContinuation.csv'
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