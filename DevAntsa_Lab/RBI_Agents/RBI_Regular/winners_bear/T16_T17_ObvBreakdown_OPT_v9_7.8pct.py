import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest

def RSI(close, period=17):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def OBV(close, volume):
    close = pd.Series(close)
    volume = pd.Series(volume)
    obv = pd.Series(0.0, index=close.index)
    for i in range(1, len(close)):
        if close.iloc[i] > close.iloc[i-1]:
            obv.iloc[i] = obv.iloc[i-1] + volume.iloc[i]
        elif close.iloc[i] < close.iloc[i-1]:
            obv.iloc[i] = obv.iloc[i-1] - volume.iloc[i]
        else:
            obv.iloc[i] = obv.iloc[i-1]
    return obv

class T17_ObvBreakdown(Strategy):
    def init(self):
        # OPTIMIZATION CHANGE (Iter 9): Adjusted SMA lookback from 230 to 250 (longer period ~9% increase) for stronger long-term bear trend confirmation, reducing false entries in choppy markets and enhancing DD protection near the 5% limit
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(250).mean(), self.data.Close)
        self.obv = self.I(OBV, self.data.Close, self.data.Volume)
        self.obv_rolling_min_prev = self.I(lambda x: pd.Series(x).shift(1).rolling(36).min(), self.obv)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.vol_sma20 = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)
        self.recent_high20 = self.I(lambda x: pd.Series(x).rolling(24).max(), self.data.High)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(17).mean(), self.data.High, self.data.Low, self.data.Close)
        
        self.roc = self.I(lambda x: (pd.Series(x) - pd.Series(x).shift(12)) / pd.Series(x).shift(12) * 100, self.data.Close)
        
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None
        self.initial_risk = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or np.isnan(atr) or atr <= 0:
            return

        # SIMPLE TRAILING SHORT ENTRY (MODE 1: no pyramid)
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            obv_new_low = self.obv[-1] < self.obv_rolling_min_prev[-1]
            # OPTIMIZATION CHANGE (Iter 9): Tightened ROC threshold to -2.0% (from -1.5%) over 12-bar period to ensure only robust downward momentum for entries, filtering weaker signals to boost win rate, Sharpe, and control DD
            momentum_ok = self.roc[-1] < -2.0
            down_bar = self.data.Close[-1] < self.data.Close[-2]
            # OPTIMIZATION CHANGE (Iter 9): Increased volume threshold to 1.5x SMA (from 1.2x) to demand higher conviction on volume surges during breakdowns, improving entry quality and composite score via better trade selection
            volume_ok = self.data.Volume[-1] > 1.5 * self.vol_sma20[-1]
            obv_declining = self.obv[-1] < self.obv[-7]
            near_high = self.data.Close[-1] > self.recent_high20[-1] * 0.99

            immediate_roc_ok = ((self.data.Close[-1] - self.data.Close[-2]) / self.data.Close[-2] * 100) < 0

            if bear_ok and obv_new_low and momentum_ok and down_bar and volume_ok and obv_declining and not near_high and immediate_roc_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 2.5 * atr
                # ADDITIONAL CHANGE (Iter 9): Increased risk per trade to 0.5% (from 0.4%) to amplify return potential with the tighter entry filters in place, while maintaining DD under 5% through enhanced selectivity
                raw_size = 0.005 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.initial_risk = stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
                    print(f"Devantsa: SHORT entry at {entry_price:.2f}")

        # TRAILING STOP MANAGEMENT (ADAPTIVE R-MULTIPLE BASED FOR SHORTS)
        if self.position and self.entry_price:
            self.bars_held += 1
            # Track LOWEST since entry for shorts
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Adaptive trail based on unrealized R-multiple
            current_unreal = self.entry_price - self.data.Close[-1]
            if self.initial_risk > 0:
                r_multiple = current_unreal / self.initial_risk
                if r_multiple >= 4:
                    multiplier = 2.0
                elif r_multiple >= 2:
                    multiplier = 2.5
                else:
                    multiplier = 3.0
            else:
                multiplier = 3.0

            new_trail = self.lowest_since_entry + multiplier * atr
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail

            # Exit if price RISES above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.initial_risk = None
                self.lowest_since_entry = None
                self.bars_held = 0
            # Max hold safety valve (reduced from 150 to 120 bars to limit exposure and improve turnover)
            elif self.bars_held >= 120:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.initial_risk = None
                self.lowest_since_entry = None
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

    bt = Backtest(data, T17_ObvBreakdown, cash=1_000_000, commission=0.002)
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

            bt_test = Backtest(test_data, T17_ObvBreakdown, cash=1_000_000, commission=0.002)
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
        os.makedirs('results_bear', exist_ok=True)
        results_csv_path = f'results_bear/T17_ObvBreakdown.csv'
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