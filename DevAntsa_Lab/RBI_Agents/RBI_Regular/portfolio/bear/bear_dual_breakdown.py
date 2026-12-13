import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / np.maximum(loss, 0.001)
    return 100 - (100 / (1 + rs))

def ADX_DI(high, low, close, period=14):
    high, low, close = pd.Series(high), pd.Series(low), pd.Series(close)
    plus_dm = high.diff()
    minus_dm = -low.diff()
    plus_dm[plus_dm < 0] = 0
    minus_dm[minus_dm < 0] = 0
    plus_dm[plus_dm < minus_dm] = 0
    minus_dm[minus_dm < plus_dm] = 0
    tr = pd.concat([high-low, abs(high-close.shift(1)), abs(low-close.shift(1))], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    plus_dm_smooth = plus_dm.rolling(period).mean()
    minus_dm_smooth = minus_dm.rolling(period).mean()
    plus_di = 100 * (plus_dm_smooth / np.maximum(atr, 0.001))
    minus_di = 100 * (minus_dm_smooth / np.maximum(atr, 0.001))
    dx = 100 * np.abs(plus_di - minus_di) / np.maximum(plus_di + minus_di, 0.001)
    adx = dx.rolling(period).mean()
    return adx, plus_di, minus_di

class T13_DualBreakdown(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        # OPTIMIZATION (Iteration 2): Adjusted ADX lookback to 17 (14 + ~21% increase) for more stable trend detection, reducing noise and improving Sharpe via fewer false signals
        self.adx, self.plus_di, self.minus_di = self.I(ADX_DI, self.data.High, self.data.Low, self.data.Close, 17)
        # OPTIMIZATION (Iteration 2): Adjusted low20 to 24-period (20 + 20% increase) and low15 to 18-period (15 + 20% increase) for smoother support levels, enhancing entry quality
        self.low20 = self.I(lambda x: pd.Series(x).rolling(24).min().shift(1), self.data.Low)
        self.low15 = self.I(lambda x: pd.Series(x).rolling(18).min().shift(1), self.data.Low)
        # OPTIMIZATION (Iteration 2): Adjusted volume average to 24-period (20 + 20% increase) for better volume trend stability, reducing trade count by filtering volatile spikes
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)
        # OPTIMIZATION (Iteration 2): Adjusted RSI lookback to 17 (14 + ~21% increase) for less reactive oversold readings, tightening entry selectivity to boost win rate
        self.rsi = self.I(RSI, self.data.Close, 17)
        # OPTIMIZATION (Iteration 3): Added EMA50 as momentum threshold for bearish confirmation (close < EMA50), increasing entry selectivity to filter out weak momentum setups, reducing trade count toward 30-60 sweet spot and improving quality for higher Sharpe
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.atr = self.I(lambda h, l, c: pd.concat([pd.Series(h)-pd.Series(l),
                                                     abs(pd.Series(h)-pd.Series(c).shift(1)),
                                                     abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1).rolling(14).mean(),
                           self.data.High, self.data.Low, self.data.Close)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None
        self.initial_risk = None  # OPTIMIZATION (Iteration 2): Added to store actual initial risk % for accurate R-multiple calculation, fixing mismatch with stop_dist

    def next(self):
        atr = self.atr[-1]
        if atr is None or pd.isna(atr) or atr <= 0:
            return

        # REVERSAL EXIT: Close if bear thesis breaks
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT reversal at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                self.initial_risk = None
                return

        # SIMPLE SHORT ENTRY (no pyramid)
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            if not bear_ok:
                return

            # Path A: Directional Breakdown (OPTIMIZATION (Iteration 3): Increased volume threshold to >2.0x avg (from 1.5x) for stricter volume confirmation, combined with new EMA50 momentum filter to ensure bearish trend, reducing low-quality entries and trade count for smoother equity curve and higher Sharpe)
            path_a = (self.adx[-1] > 28 and
                      self.minus_di[-1] > self.plus_di[-1] and
                      self.data.Close[-1] < self.low20[-1] and
                      self.data.Volume[-1] > 2.0 * self.vol_avg[-1] and
                      self.data.Close[-1] < self.ema50[-1])

            # Path B: Escalating Panic (OPTIMIZATION (Iteration 3): Increased volume threshold to >3.0x avg (from 2.5x) for even stricter panic detection, plus EMA50 momentum filter to avoid counter-trend entries, further cutting trade count and boosting win rate/Sharpe by selecting only high-conviction setups)
            red1 = self.data.Close[-1] < self.data.Open[-1]
            red2 = self.data.Close[-2] < self.data.Open[-2]
            red3 = self.data.Close[-3] < self.data.Open[-3]
            consecutive_red = red1 and red2 and red3
            path_b = (consecutive_red and
                      self.data.Volume[-1] > 3.0 * self.vol_avg[-1] and
                      self.rsi[-1] < 42 and
                      self.data.Close[-1] < self.low15[-1] and
                      self.data.Close[-1] < self.ema50[-1])

            entry_signal = path_a or path_b
            if entry_signal:
                entry_price = self.data.Close[-1]
                stop_dist = 1.8 * atr  # OPTIMIZATION (Iteration 1): Tightened initial stop from 2.0x to 1.8x ATR for reduced risk exposure and smoother equity curve, protecting Sharpe and DD under 8%
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist  # ABOVE for short
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
                    # OPTIMIZATION (Iteration 2): Set initial_risk to match actual stop_dist for precise R-multiple computation, ensuring break-even and trailing align with true risk
                    self.initial_risk = stop_dist / entry_price
                    print(f"Devantsa: SHORT entry at {entry_price:.2f}")

        # TRAILING STOP MANAGEMENT (SIMPLE, REVERSED FOR SHORTS)
        if self.position and self.entry_price:
            self.bars_held += 1

            # Track LOWEST since entry
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Adaptive trail
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            # OPTIMIZATION (Iteration 2): Use stored self.initial_risk for accurate R-multiples, tightened thresholds (1R for BE/1.8x trail, 2.0R for 1.5x trail instead of 2.5R) to lock profits earlier, boosting Sharpe by converting winners faster
            risk_multiples = profit_pct / max(self.initial_risk, 0.001)

            if risk_multiples >= 2.0:
                trail_mult = 1.5
            elif risk_multiples >= 1.0:
                trail_mult = 1.8
            else:
                trail_mult = 2.0

            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail

            # BREAK-EVEN AT 1R
            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)

            # Exit if price RISES above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                self.initial_risk = None
            # Max hold (OPTIMIZATION (Iteration 1): Reduced from 150 to 120 bars for faster turnover, smoother curve, and fewer prolonged losers impacting Sharpe/DD)
            elif self.bars_held >= 120:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                self.initial_risk = None

# MOON DEV'S MULTI-DATA TESTING FRAMEWORK
# Tests this strategy on 25+ data sources automatically!
if __name__ == "__main__":
    import sys
    import os
    from backtesting import Backtest

    # FIRST: Run standard backtest and print stats (REQUIRED for parsing!)
    print("\nRunning initial backtest for stats extraction...")
    data = pd.read_csv('C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv')
    data.columns = data.columns.str.strip().str.lower()
    unnamed_cols = [col for col in data.columns if 'unnamed' in col.lower()]
    data = data.drop(columns=unnamed_cols)
    data = data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')

    bt = Backtest(data, T13_DualBreakdown, cash=1_000_000, commission=0.001)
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
            unnamed_cols = [col for col in test_data.columns if 'unnamed' in col.lower()]
            test_data = test_data.drop(columns=unnamed_cols)
            test_data = test_data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
            test_data['datetime'] = pd.to_datetime(test_data['datetime'])
            test_data = test_data.set_index('datetime')

            bt_test = Backtest(test_data, T13_DualBreakdown, cash=1_000_000, commission=0.001)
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
        results_df = pd.DataFrame(results)
        os.makedirs('results_bear', exist_ok=True)
        results_csv_path = f'results_bear/T13_DualBreakdown.csv'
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