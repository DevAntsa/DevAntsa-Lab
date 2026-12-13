import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T16_ExpandingRedSequence(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.ema20 = self.I(lambda x: pd.Series(x).ewm(span=20).mean(), self.data.Close)  # OPTIMIZATION CHANGE 1 (ITER 3): Added EMA20 indicator and will use it for tighter short-term bearish momentum filter to improve entry quality and reduce false signals
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(25).mean(), self.data.Volume)  # OPTIMIZATION CHANGE 3 (ITER 3): Increased volume average lookback from 20 to 25 periods for smoother baseline, making high-volume spikes rarer and entries more selective
        self.entry_price = None
        self.trailing_stop = None
        self.lowest_since_entry = None
        self.bars_held = 0
        self.initial_atr = None

    def next(self):
        if self.atr[-1] is None or pd.isna(self.atr[-1]) or self.atr[-1] <= 0:
            return

        # REVERSAL EXIT (MANDATORY)
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT reversal at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_atr = None
                self.bars_held = 0
                return

        # POSITION MANAGEMENT
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_dist = 1.3 * self.initial_atr  # OPTIMIZATION CHANGE 2 (ITER 1): Tightened initial risk dist from 1.5x to 1.3x ATR for momentum strategy to reduce exposure and smooth equity curve
            initial_risk_pct = initial_risk_dist / self.entry_price
            risk_multiples = profit_pct / initial_risk_pct if initial_risk_pct > 0 else 0

            # Initial stop fixed until 1R
            if risk_multiples >= 1.0:
                # Breakeven
                self.trailing_stop = min(self.trailing_stop, self.entry_price)
                # Trail after breakeven with R-multiple based tightening
                trail_mult = 2.0 if risk_multiples < 2.5 else 1.5  # OPTIMIZATION CHANGE 3 (ITER 1): Added R-multiple based trail tightening (2.0x below 2.5R, 1.5x at/above 2.5R) to lock profits earlier and boost Sharpe
                new_trail = self.lowest_since_entry + trail_mult * self.atr[-1]
                if new_trail < self.trailing_stop:
                    self.trailing_stop = new_trail

            # Exit if price rises above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_atr = None
                self.bars_held = 0
                return

            # Max hold (reduced for smoother curve)
            if self.bars_held >= 120:  # OPTIMIZATION CHANGE 1 (ITER 1): Reduced max hold from 150 to 120 bars to limit exposure time and improve equity curve smoothness
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_atr = None
                self.bars_held = 0
                return

        # ENTRY LOGIC (SHORT ONLY, NO PYRAMID)
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            ema_ok = self.data.Close[-1] < self.ema20[-1]  # OPTIMIZATION CHANGE 1 (ITER 3): Tightened EMA filter from EMA50 to EMA20 for stronger short-term downward momentum requirement, enhancing entry selectivity and quality
            vol_ok = self.data.Volume[-1] > 2.5 * self.vol_avg[-1]  # OPTIMIZATION CHANGE 2 (ITER 3): Increased volume threshold from 2.0x to 2.5x average to filter for even higher conviction volume surges, reducing trade count and focusing on high-quality setups

            red1 = self.data.Close[-1] < self.data.Open[-1]
            red2 = self.data.Close[-2] < self.data.Open[-2]
            red3 = self.data.Close[-3] < self.data.Open[-3]
            body1 = abs(self.data.Close[-1] - self.data.Open[-1])
            body2 = abs(self.data.Close[-2] - self.data.Open[-2])
            body3 = abs(self.data.Close[-3] - self.data.Open[-3])
            sequence_ok = red1 and red2 and red3 and body1 > body2 and body2 > body3

            if bear_ok and ema_ok and vol_ok and sequence_ok:
                entry_price = self.data.Close[-1]
                atr = self.atr[-1]
                stop_dist = 1.3 * atr  # OPTIMIZATION CHANGE 2 (ITER 1): Applied tightened stop_dist = 1.3x ATR here to match position management
                raw_size = 0.015 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.initial_atr = atr
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
                    print(f"Devantsa: SHORT entry at {entry_price:.2f}")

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

    bt = Backtest(data, T16_ExpandingRedSequence, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T16_ExpandingRedSequence, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T16_ExpandingRedSequence.csv'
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