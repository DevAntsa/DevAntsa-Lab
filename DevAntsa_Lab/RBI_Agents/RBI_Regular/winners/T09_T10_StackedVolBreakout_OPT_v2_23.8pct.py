import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest

def ATR(high, low, close, period):
    tr = pd.concat([
        pd.Series(high) - pd.Series(low),
        abs(pd.Series(high) - pd.Series(close).shift(1)),
        abs(pd.Series(low) - pd.Series(close).shift(1))
    ], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T10_StackedVolBreakout(Strategy):
    MAX_UNITS = 2  # Optimization Iteration 2: Retained MAX_UNITS=2 (tighter risk vs. 3) to limit exposure while allowing controlled pyramiding, aligning with DirectionalBreakout S=1.20

    def init(self):
        self.ema8 = self.I(lambda x: pd.Series(x).ewm(span=8).mean(), self.data.Close)
        self.ema21 = self.I(lambda x: pd.Series(x).ewm(span=21).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 9)
        self.atr_long = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 28)
        self.hh12 = self.I(lambda x: pd.Series(x).rolling(12).max(), self.data.High)
        self.ll12 = self.I(lambda x: pd.Series(x).rolling(12).min(), self.data.Low)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        self.stop_dist = None

    def next(self):
        if not self.position:
            self.bars_held = 0
            self.entry_price = None
            self.trailing_stop = None
            self.highest_since_entry = None
            self.units = 0
            self.stop_dist = None

        atr_current = self.atr[-1]
        if atr_current is None or np.isnan(atr_current) or atr_current <= 0:
            return

        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        entry_signal = (
            self.ema8[-1] > self.ema21[-1] > self.ema50[-1] and
            atr_current > 1.35 * self.atr_long[-1] and  # Optimization Iteration 2: Increased volatility expansion threshold from 1.25x to 1.35x for stricter entry filtering, targeting higher-quality breakouts to boost Sharpe and win rate
            self.data.Close[-1] > self.hh12[-2] and
            self.data.Close[-1] > self.sma200[-1]
        )

        if can_enter and entry_signal:
            entry_price = self.data.Close[-1]
            stop_dist = 2.2 * atr_current  # Optimization Iteration 2: Tightened initial stop from 2.5x to 2.2x ATR for enhanced DD protection and improved risk-adjusted returns, balancing R:R without excessive tightening
            risk_per_unit = 0.005 if self.units >= 1 else 0.01  # Optimization Iteration 2: Reduced risk per unit to 0.5% for second pyramid add (from 1%) to tighten overall exposure, prevent over-leveraging, and protect composite score
            raw_size = risk_per_unit / (stop_dist / entry_price)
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
                    self.stop_dist = stop_dist

        if self.position and self.entry_price:
            self.bars_held += 1
            signal_exit = (
                (self.ema8[-2] >= self.ema21[-2] and self.ema8[-1] < self.ema21[-1]) or
                self.atr[-1] < 0.75 * self.atr_long[-1] or  # Optimization Iteration 2: Tightened volatility contraction exit from 0.8x to 0.75x for earlier profit locking on fading momentum, aiming to reduce drawdowns and enhance Sharpe
                self.data.Close[-1] < self.ll12[-2]
            )
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.stop_dist = None
                self.bars_held = 0
                return

            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = self.stop_dist / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            if risk_multiples >= 3.0:
                trail_mult = 2.0
            elif risk_multiples >= 1.5:
                trail_mult = 2.5
            else:
                trail_mult = 3.0

            new_trail = self.highest_since_entry - trail_mult * self.atr[-1]
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.stop_dist = None
                self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.stop_dist = None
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

    bt = Backtest(data, T10_StackedVolBreakout, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T10_StackedVolBreakout, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T10_StackedVolBreakout.csv'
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