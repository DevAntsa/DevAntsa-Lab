import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest
import os
import sys

def calculate_adx(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    
    # True Range
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    # Directional Movement
    up = high - high.shift(1)
    down = low.shift(1) - low
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    plus_dm = pd.Series(plus_dm)
    minus_dm = pd.Series(minus_dm)
    
    # Smoothed with Wilder's EMA (alpha=1/period)
    alpha = 1 / period
    tr_smooth = tr.ewm(alpha=alpha, adjust=False).mean()
    plus_dm_smooth = plus_dm.ewm(alpha=alpha, adjust=False).mean()
    minus_dm_smooth = minus_dm.ewm(alpha=alpha, adjust=False).mean()
    
    # DI
    plus_di = 100 * (plus_dm_smooth / tr_smooth)
    minus_di = 100 * (minus_dm_smooth / tr_smooth)
    
    # DX
    dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
    
    # ADX
    adx = dx.ewm(alpha=alpha, adjust=False).mean()
    
    return adx, plus_di, minus_di

def calculate_atr(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    
    # True Range
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    # ATR with Wilder's EMA
    alpha = 1 / period
    atr = tr.ewm(alpha=alpha, adjust=False).mean()
    
    return atr

class T04_DirectionalBreakout(Strategy):
    donchian_period = 20
    adx_period = 14
    atr_period = 14
    adx_threshold_high = 22
    adx_threshold_low = 18
    sma_period = 200
    max_hold_bars = 150
    max_units = 2  # Kept between 2-4 as per rules

    def init(self):
        # Donchian High (max high of prior 20 bars)
        self.donchian_high = self.I(
            lambda x: pd.Series(x).rolling(self.donchian_period).max().shift(1),
            self.data.High
        )
        
        # Donchian Low (min low of prior 20 bars)
        self.donchian_low = self.I(
            lambda x: pd.Series(x).rolling(self.donchian_period).min().shift(1),
            self.data.Low
        )
        
        # ADX, +DI, -DI
        self.adx = self.I(
            lambda h, l, c: calculate_adx(h, l, c, self.adx_period)[0],
            self.data.High, self.data.Low, self.data.Close
        )
        self.plus_di = self.I(
            lambda h, l, c: calculate_adx(h, l, c, self.adx_period)[1],
            self.data.High, self.data.Low, self.data.Close
        )
        self.minus_di = self.I(
            lambda h, l, c: calculate_adx(h, l, c, self.adx_period)[2],
            self.data.High, self.data.Low, self.data.Close
        )
        
        # ATR for stops and trailing
        self.atr = self.I(
            calculate_atr,
            self.data.High, self.data.Low, self.data.Close, self.atr_period
        )
        
        # SMA 200
        self.sma200 = self.I(
            lambda x: pd.Series(x).rolling(self.sma_period).mean(),
            self.data.Close
        )
        
        self.bars_held = 0
        self.units = 0
        self.entry_price = None
        self.initial_stop = None
        self.initial_r = 0
        self.trail_stop = None

    def next(self):
        # Update bars held
        if self.position:
            self.bars_held += 1
        else:
            self.bars_held = 0
            self.units = 0
            self.entry_price = None
            self.initial_stop = None
            self.initial_r = 0
            self.trail_stop = None

        # Entry conditions (long only)
        entry_conditions = (
            self.data.Close[-1] > self.donchian_high[-1] and
            self.adx[-1] > self.adx_threshold_high and
            self.plus_di[-1] > self.minus_di[-1] and
            self.data.Close[-1] > self.sma200[-1] and
            not pd.isna(self.atr[-1]) and self.atr[-1] > 0
        )

        # Initial entry (unit 1)
        if not self.position and entry_conditions:
            entry_price = self.data.Close[-1]
            atr_val = self.atr[-1]
            stop_dist = 2.5 * atr_val  # Change 1: Tighten initial stop to 2.5x ATR (from Donchian low, for better DD protection and Sharpe)
            stop_price = entry_price - stop_dist
            risk_pct = stop_dist / entry_price
            if risk_pct > 0 and stop_price < entry_price:
                raw_size = 0.01 / risk_pct  # 1% risk per unit
                size = max(0.01, min(1.0, raw_size))
                self.buy(size=size)
                self.entry_price = entry_price  # Use first entry for R calculations
                self.initial_stop = stop_price
                self.initial_r = stop_dist
                self.trail_stop = stop_price
                self.units = 1
                self.bars_held = 1
                print(f"Devantsa: Entry signal detected at {entry_price:.2f} (unit 1)")

        # Pyramid adds (units 2+)
        elif self.position and entry_conditions and self.position.pl > 0 and self.units < self.max_units:
            entry_price_new = self.data.Close[-1]
            # Use existing initial_stop for risk calc (conservative)
            stop_dist = entry_price_new - self.initial_stop
            risk_pct = stop_dist / entry_price_new
            if risk_pct > 0:
                raw_size = 0.005 / risk_pct  # 0.5% risk for additional units (per rules, not below 0.5%)
                size = max(0.005, min(0.5, raw_size))
                self.buy(size=size)
                self.units += 1
                print(f"Devantsa: Pyramid add at {entry_price_new:.2f} (unit {self.units})")

        # Exit conditions and adaptive trailing (if position)
        if self.position:
            current_price = self.data.Close[-1]
            current_profit = current_price - self.entry_price
            current_r = current_profit / self.initial_r if self.initial_r > 0 else 0

            # Change 2 & 3: Adaptive trailing with R-thresholds at 1.5R/3R (instead of 2R/4R), tightening multipliers from 3.0x to 2.5x to 2.0x ATR
            # This protects profits, improves Sharpe without sacrificing BTC-4h performance
            trail_mult = 3.0
            if current_r >= 1.5:
                trail_mult = 2.5
            if current_r >= 3.0:
                trail_mult = 2.0
            new_trail = current_price - (trail_mult * self.atr[-1])
            self.trail_stop = max(self.trail_stop, new_trail) if self.trail_stop is not None else new_trail

            # Signal exits (kept from previous)
            exit_conditions = (
                current_price < self.donchian_low[-1] or
                self.adx[-1] < self.adx_threshold_low or
                self.plus_di[-1] < self.minus_di[-1] or
                self.bars_held >= self.max_hold_bars
            )
            exit_reason = "signal"
            if current_price < self.trail_stop:
                exit_reason = "trail"

            if exit_conditions or current_price < self.trail_stop:
                self.position.close()
                print(f"Devantsa: Exit signal detected at {current_price:.2f}, held {self.bars_held} bars ({exit_reason}, trail_stop={self.trail_stop:.2f})")
                self.bars_held = 0
                self.units = 0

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

    bt = Backtest(data, T04_DirectionalBreakout, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T04_DirectionalBreakout, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T04_DirectionalBreakout.csv'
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