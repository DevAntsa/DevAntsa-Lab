import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest

def compute_atr(high, low, close, period):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = abs(high - prev_close)
    tr3 = abs(low - prev_close)
    tr = pd.DataFrame({'tr1': tr1, 'tr2': tr2, 'tr3': tr3}).max(axis=1)
    return tr.rolling(window=period).mean()

def compute_adx_df(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_high = high.shift(1)
    prev_low = low.shift(1)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = abs(high - prev_close)
    tr3 = abs(low - prev_close)
    tr = pd.DataFrame({'tr1': tr1, 'tr2': tr2, 'tr3': tr3}).max(axis=1)
    up_move = high - prev_high
    down_move = prev_low - low
    dm_plus = pd.Series(np.where((up_move > down_move) & (up_move > 0), up_move, 0), index=high.index)
    dm_minus = pd.Series(np.where((down_move > up_move) & (down_move > 0), down_move, 0), index=high.index)
    atr_smooth = tr.rolling(period).mean()
    dm_plus_smooth = dm_plus.rolling(period).mean()
    dm_minus_smooth = dm_minus.rolling(period).mean()
    plus_di = 100 * (dm_plus_smooth / atr_smooth)
    minus_di = 100 * (dm_minus_smooth / atr_smooth)
    dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
    adx = dx.rolling(period).mean()
    return {'adx': adx, 'plus_di': plus_di, 'minus_di': minus_di, 'atr14': atr_smooth}

class T03_ATRSurgeGate(Strategy):
    def init(self):
        self.atr9 = self.I(lambda h, l, c: compute_atr(h, l, c, 9), self.data.High, self.data.Low, self.data.Close)
        self.atr30 = self.I(lambda h, l, c: compute_atr(h, l, c, 30), self.data.High, self.data.Low, self.data.Close)
        self.adx = self.I(lambda h, l, c: compute_adx_df(h, l, c)['adx'], self.data.High, self.data.Low, self.data.Close)
        self.plus_di = self.I(lambda h, l, c: compute_adx_df(h, l, c)['plus_di'], self.data.High, self.data.Low, self.data.Close)
        self.minus_di = self.I(lambda h, l, c: compute_adx_df(h, l, c)['minus_di'], self.data.High, self.data.Low, self.data.Close)
        self.atr14 = self.I(lambda h, l, c: compute_adx_df(h, l, c)['atr14'], self.data.High, self.data.Low, self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.entry_price = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.bars_held = 0
        self.initial_risk = None  # OPTIMIZATION ITERATION 3: Track initial risk for R-multiple calculations in adaptive trailing

    def next(self):
        if len(self.data) < 200:
            return

        atr9 = self.atr9[-1]
        atr30 = self.atr30[-1]
        adx_val = self.adx[-1]
        pdi = self.plus_di[-1]
        mdi = self.minus_di[-1]
        atr14 = self.atr14[-1]
        close = self.data.Close[-1]
        sma200 = self.sma200[-1]
        high = self.data.High[-1]
        low = self.data.Low[-1]

        if (atr9 is None or np.isnan(atr9) or atr9 <= 0 or
            atr30 is None or np.isnan(atr30) or atr30 <= 0 or
            np.isnan(adx_val) or np.isnan(pdi) or np.isnan(mdi) or
            np.isnan(atr14) or atr14 <= 0 or
            np.isnan(sma200)):
            return

        # Entry
        if not self.position:
            # OPTIMIZATION ITERATION 3: Tighten entry filters - surge to 1.5x ATR30 and ADX >25 for higher quality signals, aiming to boost win rate and reduce drawdowns while focusing on stronger BTC-4h trends
            surge = atr9 > 1.5 * atr30
            adx_gate = adx_val > 25
            di_bias = pdi > mdi
            trend_ok = close > sma200
            if surge and adx_gate and di_bias and trend_ok:
                entry_price = close
                stop_dist = 2.5 * atr14
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price - stop_dist
                    self.highest_since_entry = high
                    self.initial_risk = stop_dist  # Set initial risk for adaptive trailing
                    self.bars_held = 0
                    print(f"Devantsa: Entry signal detected at {entry_price:.2f}")

        # Position management
        if self.position and self.entry_price:
            self.bars_held += 1

            # Update highest
            if high > self.highest_since_entry:
                self.highest_since_entry = high

            # Signal exits
            signal_exit = False
            atr9_now = self.atr9[-1]
            atr30_now = self.atr30[-1]
            adx_now = self.adx[-1]
            pdi_now = self.plus_di[-1]
            mdi_now = self.minus_di[-1]
            if atr9_now < 0.7 * atr30_now:
                signal_exit = True
            elif adx_now < 18:
                signal_exit = True
            elif (len(self.plus_di) >= 2 and
                  self.plus_di[-2] >= self.minus_di[-2] and
                  self.plus_di[-1] < self.minus_di[-1]):
                signal_exit = True
            # OPTIMIZATION ITERATION 3: Add trend break exit if close < SMA200 to protect against trend reversals, enhancing DD protection and Sharpe by early exits on trend failure
            elif close < sma200:
                signal_exit = True

            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {close:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.initial_risk = None
                self.bars_held = 0
                return

            # OPTIMIZATION ITERATION 3: Implement adaptive trailing stop with thresholds at 1.5R profit to tighten trail distance from 3.0x ATR to 1.5x ATR for faster profit locking, improved win rate preservation, and higher Sharpe (faster tightening as in T04)
            profit = self.highest_since_entry - self.entry_price
            r_multiple = profit / self.initial_risk if self.initial_risk and self.initial_risk > 0 else 0
            trail_dist = 3.0 * atr14 if r_multiple < 1.5 else 1.5 * atr14
            new_trail = self.highest_since_entry - trail_dist
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            if low <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {close:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.initial_risk = None
                self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {close:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.initial_risk = None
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

    bt = Backtest(data, T03_ATRSurgeGate, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T03_ATRSurgeGate, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T03_ATRSurgeGate.csv'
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