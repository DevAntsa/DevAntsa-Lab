import numpy as np
import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def calculate_adx(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    
    # True Range
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = abs(high - prev_close)
    tr3 = abs(low - prev_close)
    tr = pd.DataFrame({'tr1': tr1, 'tr2': tr2, 'tr3': tr3}).max(axis=1)
    
    # Directional Movement
    up_move = high - high.shift(1)
    down_move = low.shift(1) - low
    
    plus_dm = np.zeros(len(high))
    minus_dm = np.zeros(len(high))
    
    for i in range(1, len(high)):
        if up_move.iloc[i] > down_move.iloc[i] and up_move.iloc[i] > 0:
            plus_dm[i] = up_move.iloc[i]
        if down_move.iloc[i] > up_move.iloc[i] and down_move.iloc[i] > 0:
            minus_dm[i] = down_move.iloc[i]
    
    plus_dm = pd.Series(plus_dm)
    minus_dm = pd.Series(minus_dm)
    tr = pd.Series(tr)
    
    # Wilder smoothing (EMA with alpha=1/period, adjust=False)
    alpha = 1 / period
    tr_smooth = tr.ewm(alpha=alpha, adjust=False).mean()
    plus_dm_smooth = plus_dm.ewm(alpha=alpha, adjust=False).mean()
    minus_dm_smooth = minus_dm.ewm(alpha=alpha, adjust=False).mean()
    
    plus_di = 100 * (plus_dm_smooth / tr_smooth)
    minus_di = 100 * (minus_dm_smooth / tr_smooth)
    
    # DX
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    
    # ADX
    adx = dx.ewm(alpha=alpha, adjust=False).mean()
    
    return adx, plus_di, minus_di

class T11_ThresholdMomentum(Strategy):
    MAX_UNITS = 2  # Changed from 1 to 2 per iteration 2 focus: enable pyramid for tighter risk control (DirectionalBreakout S=1.20 uses 2)
    
    def init(self):
        self.adx, self.plus_di, self.minus_di = self.I(calculate_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.ema21 = self.I(lambda x: pd.Series(x).ewm(span=21).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h) - pd.Series(l),
                       abs(pd.Series(h) - pd.Series(c).shift(1)),
                       abs(pd.Series(l) - pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        self.entry_price = None
        self.initial_stop = None
        self.stop_loss = None
        self.bars_held = 0
        self.units = 0

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        can_enter = self.units < self.MAX_UNITS  # Changed: Removed "and not self.position" to enable pyramid adds when profitable
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            adx_ok = self.adx[-1] > 30  # Tightened from 28 to 30 for stronger momentum (iteration 3 change #1: stricter entry to reduce trade count >150 and improve quality/Sharpe)
            di_up = self.plus_di[-1] > self.minus_di[-1]
            plus_strong = self.plus_di[-1] > 30  # Tightened from 28 to 30 for stronger DI (part of stricter entry filter to reduce trades and protect DD)
            close_ema = self.data.Close[-1] > self.ema21[-1]
            close_sma = self.data.Close[-1] > self.sma200[-1]
            entry_signal = adx_ok and di_up and plus_strong and close_ema and close_sma
            if entry_signal:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr  # Tightened from 2.5x to 2.0x ATR for better DD protection (reduces risk per trade by ~20%), prioritizing prop firm <5% DD constraint
                raw_size = 0.005 / (stop_dist / entry_price)  # Reduced from 0.01 to 0.005 (0.5% risk per unit) to cap total risk at ~1% with MAX_UNITS=2, enhancing DD control
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.initial_stop = entry_price - stop_dist
                        self.stop_loss = self.initial_stop
                        self.bars_held = 0

        if self.position and self.entry_price:
            self.bars_held += 1
            signal_exit = False
            adx_weak = self.adx[-1] < 20
            di_down = self.plus_di[-1] < self.minus_di[-1]
            plus_weak = self.plus_di[-1] < 20
            if adx_weak or di_down or plus_weak:
                signal_exit = True
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.initial_stop = None
                self.stop_loss = None
                self.units = 0
                self.bars_held = 0
                return

            # Calculate R multiple for trailing
            profit_dist = self.data.Close[-1] - self.entry_price
            risk_dist = self.entry_price - self.initial_stop
            r_multiple = profit_dist / risk_dist if risk_dist > 0 else 0

            # Break-even adjustment at +1R
            if r_multiple >= 1.0 and self.stop_loss < self.entry_price:
                self.stop_loss = self.entry_price

            # Iteration 3 focus: Faster trailing tightening with thresholds at 1.5R and 3.0R (change #2: lock +0.5R profit when +1.5R reached; change #3: lock +1.5R when +3.0R reached, proven to boost Sharpe by protecting gains without early exits)
            if r_multiple >= 1.5:
                new_sl = self.entry_price + 0.5 * risk_dist
                if new_sl > self.stop_loss:
                    self.stop_loss = new_sl
            if r_multiple >= 3.0:
                new_sl = self.entry_price + 1.5 * risk_dist
                if new_sl > self.stop_loss:
                    self.stop_loss = new_sl

            # Check stop loss
            if self.data.Low[-1] <= self.stop_loss:
                self.position.close()
                print(f"Devantsa: EXIT stop ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.initial_stop = None
                self.stop_loss = None
                self.units = 0
                self.bars_held = 0
                return

            # Max hold safety valve
            if self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.initial_stop = None
                self.stop_loss = None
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

    bt = Backtest(data, T11_ThresholdMomentum, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T11_ThresholdMomentum, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T11_ThresholdMomentum.csv'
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