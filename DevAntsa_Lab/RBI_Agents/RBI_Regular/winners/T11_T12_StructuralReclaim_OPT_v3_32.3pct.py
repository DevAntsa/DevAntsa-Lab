import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys
import numpy as np

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def di_spread(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_high = high.shift(1)
    prev_low = low.shift(1)
    dm_plus = high - prev_high
    dm_minus = prev_low - low
    # Raw TR
    tr_raw = pd.concat([high - low, abs(high - close.shift(1)), abs(low - close.shift(1))], axis=1).max(axis=1)
    tr_smooth = tr_raw.ewm(alpha=1/period, adjust=False).mean()
    plus_dm = pd.Series(np.where((dm_plus > dm_minus) & (dm_plus > 0), dm_plus, 0.0), index=high.index)
    minus_dm = pd.Series(np.where((dm_minus > dm_plus) & (dm_minus > 0), dm_minus, 0.0), index=high.index)
    plus_dm_smooth = plus_dm.ewm(alpha=1/period, adjust=False).mean()
    minus_dm_smooth = minus_dm.ewm(alpha=1/period, adjust=False).mean()
    plus_di = 100 * (plus_dm_smooth / tr_smooth)
    minus_di = 100 * (minus_dm_smooth / tr_smooth)
    di_spread_val = abs(plus_di - minus_di)
    return di_spread_val

def adx_func(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_high = high.shift(1)
    prev_low = low.shift(1)
    dm_plus = high - prev_high
    dm_minus = prev_low - low
    # Raw TR
    tr_raw = pd.concat([high - low, abs(high - close.shift(1)), abs(low - close.shift(1))], axis=1).max(axis=1)
    tr_smooth = tr_raw.ewm(alpha=1/period, adjust=False).mean()
    plus_dm = pd.Series(np.where((dm_plus > dm_minus) & (dm_plus > 0), dm_plus, 0.0), index=high.index)
    minus_dm = pd.Series(np.where((dm_minus > dm_plus) & (dm_minus > 0), dm_minus, 0.0), index=high.index)
    plus_dm_smooth = plus_dm.ewm(alpha=1/period, adjust=False).mean()
    minus_dm_smooth = minus_dm.ewm(alpha=1/period, adjust=False).mean()
    plus_di = 100 * (plus_dm_smooth / tr_smooth)
    minus_di = 100 * (minus_dm_smooth / tr_smooth)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di + 1e-10)
    adx = dx.ewm(alpha=1/period, adjust=False).mean()
    return adx

class T12_StructuralReclaim(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close)
        # OPTIMIZATION CHANGE 1 (Iteration 2): Increased HH/LL period from 14 to 20 for more significant structural levels,
        # reducing false breakdowns and improving entry quality to protect DD and boost win rate.
        self.hh = self.I(lambda x: pd.Series(x).rolling(20).max(), self.data.High)
        self.ll = self.I(lambda x: pd.Series(x).rolling(20).min(), self.data.Low)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema14 = self.I(lambda x: pd.Series(x).ewm(span=14).mean(), self.data.Close)
        self.ema34 = self.I(lambda x: pd.Series(x).ewm(span=34).mean(), self.data.Close)
        # OPTIMIZATION CHANGE 1 (Iteration 3): Added DI Spread indicator and exit condition if spread < 5, to exit when directional strength weakens, inspired by B14, improving Sharpe by early exits on consolidation.
        self.di_spread = self.I(di_spread, self.data.High, self.data.Low, self.data.Close, period=14)
        # OPTIMIZATION CHANGE 2 (Iteration 3): Added ADX indicator and exit if ADX < 18, to avoid holding in low trend strength periods, enhancing DD protection.
        self.adx = self.I(adx_func, self.data.High, self.data.Low, self.data.Close, period=14)

        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        self.breakdown_level = None
        self.bars_since_bd = 0
        self.reclaimed_level = None
        self.consec_above = 0

    def next(self):
        if len(self.data) < 200:
            return

        atr = self.atr[-1]
        if atr is None or pd.isna(atr) or atr <= 0:
            return

        current_close = self.data.Close[-1]
        current_high = self.data.High[-1]
        current_low = self.data.Low[-1]

        # Breakdown tracking
        if self.breakdown_level is not None:
            self.bars_since_bd += 1
            if self.bars_since_bd > 3:
                self.breakdown_level = None
                self.bars_since_bd = 0
        else:
            if len(self.data) > 20 and not pd.isna(self.hh[-2]):  # Adjusted for new period
                if current_close < self.hh[-2]:
                    self.breakdown_level = self.hh[-2]
                    self.bars_since_bd = 0

        # Signal exits
        if self.position and self.entry_price is not None:
            signal_exit = False
            # Structural breakdown
            if current_close < self.ll[-1]:
                signal_exit = True
            # OPTIMIZATION CHANGE 3: Added reclaim level breach as signal exit to protect against quick reversals below
            # the reclaimed structure, enhancing DD protection (critical for prop firm <5% DD) without over-trading.
            if self.reclaimed_level is not None and current_close < self.reclaimed_level:
                signal_exit = True
            # EMA bearish crossover
            if not pd.isna(self.ema14[-2]) and not pd.isna(self.ema34[-2]) and not pd.isna(self.ema14[-1]) and not pd.isna(self.ema34[-1]):
                if self.ema14[-2] >= self.ema34[-2] and self.ema14[-1] < self.ema34[-1]:
                    signal_exit = True
            # New signal exits for Iteration 3
            if not pd.isna(self.di_spread[-1]) and self.di_spread[-1] < 5:
                signal_exit = True
            if not pd.isna(self.adx[-1]) and self.adx[-1] < 18:
                signal_exit = True
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {current_close:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.reclaimed_level = None
                self.consec_above = 0
                self.bars_held = 0
                self.breakdown_level = None
                return

        # Update bars_held
        if self.position:
            self.bars_held += 1
        else:
            self.bars_held = 0

        # Unit 1 Entry: Reclaim
        if self.units == 0 and self.breakdown_level is not None and self.bars_since_bd <= 3 and current_close > self.breakdown_level:
            trend_ok = current_close > self.sma200[-1]
            ema_ok = self.ema14[-1] > self.ema34[-1]
            if trend_ok and ema_ok and not pd.isna(self.sma200[-1]) and not pd.isna(self.ema14[-1]) and not pd.isna(self.ema34[-1]):
                entry_price = current_close
                # OPTIMIZATION CHANGE 2 (Iteration 2): Tightened initial stop from 2.5x to 2.0x ATR to reduce risk per trade,
                # prioritizing DD protection (current -8.87% -> target < -5%) while maintaining 0.7% risk sizing.
                stop_dist = 2.0 * atr
                raw_size = 0.007 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units = 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price - stop_dist
                    self.highest_since_entry = current_high
                    self.bars_held = 0
                    self.reclaimed_level = self.breakdown_level
                    self.consec_above = 1  # Entry bar is above
                    self.breakdown_level = None
                    self.bars_since_bd = 0

        # Pyramid add: Unit 2
        if self.units == 1 and self.position and self.position.is_long and self.position.pl > 0:
            # Update consec_above
            if current_close > self.reclaimed_level:
                self.consec_above += 1
            else:
                self.consec_above = 0
            # OPTIMIZATION CHANGE 4 (Bonus for selectivity): Increased consec_above threshold from 2 to 3 for pyramid adds,
            # adding entry selectivity to improve win rate and reduce over-exposure, aiding composite score (10% win rate weight).
            # Add condition
            if self.consec_above >= 3 and self.units < self.MAX_UNITS:
                entry_price_add = current_close
                # Use same tightened stop for consistency
                stop_dist = 2.0 * atr
                raw_size = 0.007 / (stop_dist / entry_price_add)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price_add:.2f}")

        # Trailing stop management
        if self.position and self.entry_price is not None:
            if current_high > self.highest_since_entry:
                self.highest_since_entry = current_high

            profit_pct = (current_close - self.entry_price) / self.entry_price
            initial_risk_pct = 2.0 * atr / self.entry_price  # Updated to match new stop_dist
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

            # Exit on trail hit
            if current_low <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {current_close:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.reclaimed_level = None
                self.consec_above = 0
                self.bars_held = 0
                self.breakdown_level = None
                return
            # OPTIMIZATION CHANGE 3 (Iteration 3): Reduced max hold bars from 150 to 100 to limit prolonged exposure in non-trending moves, targeting prop firm DD <5%.
            # Max hold
            elif self.bars_held >= 100:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {current_close:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.reclaimed_level = None
                self.consec_above = 0
                self.bars_held = 0
                self.breakdown_level = None
                return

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

    bt = Backtest(data, T12_StructuralReclaim, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T12_StructuralReclaim, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T12_StructuralReclaim.csv'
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