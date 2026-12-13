import numpy as np
import pandas as pd
from backtesting import Strategy, Backtest

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = np.abs(high - prev_close)
    tr3 = np.abs(low - prev_close)
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(window=period).mean()

def compute_adx(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_high = high.shift(1)
    prev_low = low.shift(1)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = np.abs(high - prev_close)
    tr3 = np.abs(low - prev_close)
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period).mean()
    dm_plus = high - prev_high
    dm_minus = prev_low - low
    plus_dm = np.where((dm_plus > dm_minus) & (dm_plus > 0), dm_plus, 0.0)
    minus_dm = np.where((dm_minus > dm_plus) & (dm_minus > 0), dm_minus, 0.0)
    plus_di = 100 * (pd.Series(plus_dm).rolling(window=period).mean() / atr)
    minus_di = 100 * (pd.Series(minus_dm).rolling(window=period).mean() / atr)
    dx = (np.abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
    adx = dx.rolling(window=period).mean()
    return adx, plus_di, minus_di

class T01KeltnerFusion(Strategy):
    MAX_UNITS = 2  # OPTIMIZATION CHANGE 1 (Iteration 2): Increased from 1 to 2 to allow controlled pyramiding for tighter risk management, as per DirectionalBreakout S=1.20 reference. This enables adding a second unit only after 1R profit, improving return potential without excessive DD.

    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.ema20 = self.I(lambda x: pd.Series(x).ewm(span=20).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.adx = self.I(lambda h, l, c: compute_adx(pd.Series(h), pd.Series(l), pd.Series(c), 14)[0], self.data.High, self.data.Low, self.data.Close)
        self.plus_di = self.I(lambda h, l, c: compute_adx(pd.Series(h), pd.Series(l), pd.Series(c), 14)[1], self.data.High, self.data.Low, self.data.Close)
        self.minus_di = self.I(lambda h, l, c: compute_adx(pd.Series(h), pd.Series(l), pd.Series(c), 14)[2], self.data.High, self.data.Low, self.data.Close)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        self.initial_stop = None  # OPTIMIZATION CHANGE 2 (General fix for Iteration 2): Added to store the original stop level for accurate R-multiple calculation. Previously, trailing_stop updates inflated risk_multiples incorrectly.
        self.initial_risk = 0.0  # OPTIMIZATION CHANGE 2: Store initial risk % for consistent R-multiple vs. entry risk, standard for trailing stops.

    def next(self):
        atr = self.atr[-1]
        if pd.isna(atr) or atr <= 0:
            return

        current_close = self.data.Close[-1]
        current_high = self.data.High[-1]
        current_low = self.data.Low[-1]

        # Entry logic for first unit
        can_enter = self.units < self.MAX_UNITS and self.units == 0  # Only enter first unit if no position yet
        if can_enter:
            keltner_mult = 2.0  # OPTIMIZATION CHANGE 3 (Iteration 2): Increased Keltner multiplier from 1.8 to 2.0 for tighter channel, reducing noise entries, improving win rate and Sharpe on BTC-4h by focusing on stronger breakouts. Also added EMA20 > SMA200 filter for better trend alignment.
            upper_band = self.ema20[-1] + keltner_mult * atr
            lower_band = self.ema20[-1] - keltner_mult * atr
            keltner_breakout = current_close > upper_band
            trend_strength = self.adx[-1] > 28  # OPTIMIZATION CHANGE 1 (Iteration 3): Increased ADX threshold from 25 to 28 for stronger trend filter, reducing trade count and improving BTC-4h Sharpe quality by selecting higher conviction entries.
            directional_bias = self.plus_di[-1] > self.minus_di[-1]
            macro_trend = current_close > self.sma200[-1] and self.ema20[-1] > self.sma200[-1]  # Added EMA > SMA for confirmed uptrend.
            entry_signal = keltner_breakout and trend_strength and directional_bias and macro_trend
            if entry_signal:
                entry_price = current_close
                stop_dist = entry_price - lower_band
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = lower_band
                    self.initial_stop = lower_band  # Store initial
                    self.initial_risk = (entry_price - lower_band) / entry_price  # Store initial risk %
                    self.highest_since_entry = current_high
                    self.bars_held = 0
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")

        # Pyramid logic for additional units (only for MAX_UNITS=2)
        if self.position and self.units < self.MAX_UNITS and self.position.pl > 0:
            profit_pct = (current_close - self.entry_price) / self.entry_price
            risk_multiples = profit_pct / self.initial_risk if self.initial_risk > 0 else 0
            keltner_mult = 2.0  # Same as entry
            upper_band = self.ema20[-1] + keltner_mult * atr
            pyramid_signal = (risk_multiples >= 1.5 and  # OPTIMIZATION CHANGE 2 (Iteration 3): Tightened pyramid threshold from 1.0R to 1.5R to add units only after more confirmed profit, reducing risk of reversal adds and enhancing DD protection.
                              self.bars_held >= 3 and  # Avoid immediate add, allow some consolidation
                              current_close > upper_band and  # Resumption of breakout strength
                              self.adx[-1] > 28)  # OPTIMIZATION CHANGE 1 (Iteration 3): Aligned pyramid ADX to 28 for consistency in trend strength.
            if pyramid_signal:
                current_stop_dist = current_close - self.trailing_stop
                current_stop_pct = current_stop_dist / current_close if current_stop_dist > 0 else self.initial_risk
                raw_size = 0.01 / current_stop_pct  # Risk 1% on current trailed stop distance
                size = max(0.01, min(0.5, raw_size))
                if size > 0:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: PYRAMID unit {self.units} at {current_close:.2f}, R={risk_multiples:.1f}")
                    if current_high > self.highest_since_entry:
                        self.highest_since_entry = current_high
                    # Do not reset bars_held or entry_price; use first entry for overall R

        # Signal exits (applies to entire position)
        if self.position and self.entry_price:
            di_cross_bear = self.plus_di[-1] < self.minus_di[-1] and self.plus_di[-2] > self.minus_di[-2]
            signal_exit = (current_close < self.ema20[-1] or
                           self.adx[-1] < 18 or
                           di_cross_bear)
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {current_close:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.initial_stop = None
                self.initial_risk = 0.0
                self.units = 0
                self.bars_held = 0
                return

            self.bars_held += 1
            if current_high > self.highest_since_entry:
                self.highest_since_entry = current_high

            # Adaptive trailing stop management (fixed for accurate R-multiple)
            profit_pct = (current_close - self.entry_price) / self.entry_price
            initial_risk_pct = self.initial_risk if self.initial_risk > 0 else 0.001
            risk_multiples = profit_pct / initial_risk_pct if initial_risk_pct > 0 else 0

            if risk_multiples >= 3.0:
                trail_mult = 2.0
            elif risk_multiples >= 1.5:
                trail_mult = 2.5
            else:
                trail_mult = 3.0  # OPTIMIZATION CHANGE 3 (Iteration 3): Updated trailing thresholds to 1.5R (2.5x ATR) and 3.0R (2.0x ATR) for faster profit locking, inspired by T04 S=1.20, to improve Sharpe by reducing exposure during pullbacks while preserving upside in BTC-4h trends. Initial remains 3.0x for room to breathe.

            new_trail = self.highest_since_entry - trail_mult * atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            # Exit on trail hit (closes entire position)
            if current_low <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {current_close:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.initial_stop = None
                self.initial_risk = 0.0
                self.units = 0
                self.bars_held = 0
                return

            # Max hold safety valve (150 bars for non-pyramid, kept for pyramid from first entry)
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {current_close:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.initial_stop = None
                self.initial_risk = 0.0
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

    bt = Backtest(data, T01KeltnerFusion, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T01KeltnerFusion, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T01_KeltnerFusion.csv'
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