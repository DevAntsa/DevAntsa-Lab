import numpy as np
import pandas as pd
from backtesting import Strategy, Backtest

def compute_obv(close, volume):
    close = pd.Series(close)
    volume = pd.Series(volume)
    sign = np.sign(close.diff())
    obv = (sign * volume).fillna(0).cumsum()
    return obv

def obv_slope(obv, period=12):
    obv = pd.Series(obv)
    def linreg_slope(y):
        y = pd.Series(y)
        if len(y) < 2:
            return 0.0
        x = np.arange(len(y))
        return np.polyfit(x, y, 1)[0]
    return obv.rolling(period).apply(linreg_slope, raw=False)

def atr(high, low, close, period=17):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T16_OBVSlopeBreakout(Strategy):
    MAX_UNITS = 3

    def init(self):
        self.obv = self.I(compute_obv, self.data.Close, self.data.Volume)
        self.obv_slope = self.I(obv_slope, self.obv, 12)  # OPTIMIZATION: Increased OBV slope period from 10 to 12 (20% adjustment) to smooth signals and reduce noise/false entries
        self.high24 = self.I(lambda x: pd.Series(x).shift(1).rolling(24).max(), self.data.Close)  # OPTIMIZATION: Increased high lookback from 20 to 24 (20% adjustment) for stronger breakout confirmation, reducing trade frequency
        self.roc = self.I(lambda x: (pd.Series(x) - pd.Series(x).shift(17)) / pd.Series(x).shift(17) * 100, self.data.Close)  # OPTIMIZATION: Increased ROC lookback from 14 to 17 (~21% adjustment) to capture more sustained momentum, tightening entry filter
        self.sma240 = self.I(lambda x: pd.Series(x).rolling(240).mean(), self.data.Close)  # OPTIMIZATION: Increased SMA period from 200 to 240 (20% adjustment) for a more conservative trend filter
        self.atr = self.I(atr, self.data.High, self.data.Low, self.data.Close, 17)  # OPTIMIZATION: Increased ATR period from 14 to 17 (~21% adjustment) for more stable volatility measurement
        self.avg_vol = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)  # NEW: Added average volume indicator for volume confirmation filter to reduce churning
        # OPTIMIZATION (Iteration 2): Added short EMA for improved signal exits - exit on bearish cross below EMA12 to capture reversals earlier, inspired by DirectionalIgnition's high-Sharpe signal exits
        self.ema12 = self.I(lambda x: pd.Series(x).ewm(span=12).mean(), self.data.Close)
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
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            trend_ok = self.data.Close[-1] > self.sma240[-1]
            obv_pos = self.obv_slope[-1] > 0
            breakout = self.data.Close[-1] > self.high24[-1]
            roc_pos = self.roc[-1] > 1.5  # OPTIMIZATION: Tightened ROC threshold from >0 to >1.5 for stronger momentum gate, reducing low-quality entries and trade count
            # OPTIMIZATION (Iteration 2): Increased volume threshold from 1.3x to 1.5x average to add stricter entry filter, critically reducing trade count (from 293) to combat churning while ensuring higher-conviction entries
            vol_ok = self.data.Volume[-1] > 1.5 * self.avg_vol[-1] if self.avg_vol[-1] and self.avg_vol[-1] > 0 else False  # NEW: Added volume filter requiring current volume > 1.3x 20-period average to ensure conviction, strictly reducing churning trades
            entry_signal = trend_ok and obv_pos and breakout and roc_pos and vol_ok
            if entry_signal:
                entry_price = self.data.Close[-1]
                # OPTIMIZATION (Iteration 2): Tightened initial stop distance from 2.5x ATR to 2.0x ATR to further enhance drawdown protection (target <5% for prop firm), reducing risk exposure per unit while prioritizing DD over return
                stop_dist = 2.0 * atr  # OPTIMIZATION: Tightened initial stop distance from 3.5x ATR to 2.5x ATR to enhance drawdown protection (critical for prop firm <5% DD limit) while maintaining risk-reward
                # OPTIMIZATION (Iteration 2): Reduced risk per unit from 1.0% (0.01) to 0.5% (0.005) to aggressively protect max DD, ensuring total pyramid risk stays under prop firm limits without sacrificing unit integrity
                raw_size = 0.005 / (stop_dist / entry_price)
                size = max(0.005, min(0.25, raw_size))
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
            # OPTIMIZATION (Iteration 2): Improved signal exits by adding EMA12 bearish crossover (close crosses below EMA12) for earlier reversal detection, combined with existing conditions to boost Sharpe via timely exits without over-trading (emulates DirectionalIgnition's 1.09 Sharpe approach)
            ema_bear_cross = self.data.Close[-1] < self.ema12[-1] and (len(self.data) < 2 or self.data.Close[-2] >= self.ema12[-2])
            signal_exit = (self.obv_slope[-1] <= 0) or (self.roc[-1] < -2) or (self.data.Close[-1] < self.sma240[-1]) or ema_bear_cross  # OPTIMIZATION: Tightened ROC exit threshold from <-1 to <-2 for less sensitive exits, allowing winners more room while protecting against reversals
            if signal_exit:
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

            # OPTIMIZATION (Iteration 2): Updated initial_risk_pct to match new 2.0x ATR stop for consistent R-multiple calculations, ensuring trail logic aligns with tighter risk controls
            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 2.0 * atr / self.entry_price  # OPTIMIZATION: Updated initial_risk_pct to match new 2.5x ATR stop for consistent R-multiple calculations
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

    bt = Backtest(data, T16_OBVSlopeBreakout, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T16_OBVSlopeBreakout, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T16_OBVSlopeBreakout.csv'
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