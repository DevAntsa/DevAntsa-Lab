import pandas as pd
import numpy as np
import math
from backtesting import Strategy, Backtest

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

class T16ClosingFootprint(Strategy):
    def init(self):
        # OPTIMIZATION CHANGE (Iteration 1): Adjusted ATR lookback from 14 to 17 (21% increase) for smoother volatility in 4h BTC, aiming to reduce false signals and improve DD protection.
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                        abs(pd.Series(h)-pd.Series(c).shift(1)),
                        abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(17).mean(), self.data.High, self.data.Low, self.data.Close)
        
        self.csr = self.I(lambda h, l, c: pd.Series(
            np.where(pd.Series(h) - pd.Series(l) > 0,
                     (pd.Series(c) - pd.Series(l)) / (pd.Series(h) - pd.Series(l)),
                     0)
        ), self.data.High, self.data.Low, self.data.Close)
        
        # OPTIMIZATION CHANGE (Iteration 1): Adjusted CSR average lookback from 5 to 6 (20% increase) to better capture sustained closing strength, reducing whipsaws.
        self.csr_avg5 = self.I(lambda x: pd.Series(x).rolling(6).mean(), self.csr)
        
        # OPTIMIZATION CHANGE (Iteration 1): Adjusted ROC lookback from 21 to 26 (24% increase) for a slower momentum confirmation in BTC-4h, prioritizing trend alignment over quick signals to boost Sharpe.
        self.roc21 = self.I(lambda x: (pd.Series(x) / pd.Series(x).shift(26) - 1) * 100, self.data.Close)
        
        # OPTIMIZATION CHANGE (Iteration 1): Adjusted SMA lookback from 200 to 240 (20% increase) for a more stable long-term trend filter, enhancing DD protection by avoiding entries in choppy regimes.
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(240).mean(), self.data.Close)
        
        # OPTIMIZATION CHANGE (Iteration 1): Adjusted volume average lookback from 20 to 24 (20% increase) to confirm volume surges more reliably, filtering out noise in BTC volume patterns.
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)
        
        self.entry_price = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.bars_held = 0

    def _reset(self):
        self.entry_price = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.bars_held = 0

    def next(self):
        current_close = self.data.Close[-1]
        current_high = self.data.High[-1]
        current_low = self.data.Low[-1]
        current_volume = self.data.Volume[-1]
        atr = self.atr[-1]
        
        if atr is None or math.isnan(atr) or atr <= 0:
            return

        # Entry
        if not self.position:
            csr_ok = self.csr_avg5[-1] > 0.6 if not math.isnan(self.csr_avg5[-1]) else False
            roc_ok = self.roc21[-1] > 0 if not math.isnan(self.roc21[-1]) else False
            trend_ok = current_close > self.sma200[-1] if not math.isnan(self.sma200[-1]) else False
            volume_ok = current_volume > 1.5 * self.vol_avg[-1] if not math.isnan(self.vol_avg[-1]) else False
            
            if csr_ok and roc_ok and trend_ok and volume_ok:
                entry_price = current_close
                # OPTIMIZATION CHANGE (Iteration 1, additional for DD protection): Tightened initial stop from 3.5x to 3.0x ATR (14% reduction) to cap downside risk, prioritizing prop firm DD <5% constraint without sacrificing too many winners.
                stop_dist = 3.0 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price - stop_dist
                    self.highest_since_entry = current_high
                    self.bars_held = 0
                    print(f"Devantsa: ENTRY at {entry_price:.2f}")

        # Exit
        if self.position and self.entry_price:
            self.bars_held += 1
            if current_high > self.highest_since_entry:
                self.highest_since_entry = current_high
            
            # OPTIMIZATION CHANGE (Iteration 1, additional for balance): Slightly tightened trail distance from 3.0x to 2.7x ATR (10% reduction) to lock profits faster, aiding Sharpe and DD without over-trailing.
            trail_dist = 2.7 * atr
            new_trail = self.highest_since_entry - trail_dist
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail
            
            if current_low <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {current_close:.2f}, held {self.bars_held} bars")
                self._reset()
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {current_close:.2f}")
                self._reset()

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

    bt = Backtest(data, T16ClosingFootprint, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T16ClosingFootprint, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T16_ClosingFootprint.csv'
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