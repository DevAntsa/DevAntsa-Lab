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

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

class T06ExpansionSequential(Strategy):
    # Simple trailing stop mode - no pyramiding
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        # Optimization Iteration 2: Adjusted ATR period from 14 to 17 (21% increase) for smoother volatility measurement, aiming for reduced noise and higher Sharpe
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        # Optimization Iteration 2: Adjusted ATR average lookback from 50 to 40 (20% reduction) for more responsive expansion detection without overreacting
        self.atr_avg50 = self.I(lambda x: pd.Series(x).rolling(40).mean(), self.atr)
        # Optimization Iteration 2: Adjusted low lookback from 20 to 23 (15% increase) for a slightly broader support break detection, improving entry quality
        self.low20_prev = self.I(lambda x: pd.Series(x).rolling(23).min().shift(1), self.data.Low)
        # Optimization Iteration 2: Adjusted ROC lookback from 10 to 12 (20% increase) for stronger momentum confirmation over a marginally longer period
        self.roc10 = self.I(lambda x: ((pd.Series(x) - pd.Series(x).shift(12)) / pd.Series(x).shift(12)) * 100, self.data.Close)
        # Optimization Iteration 2: Adjusted volume average lookback from 20 to 17 (15% reduction) for quicker volume surge detection, enhancing selectivity
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(17).mean(), self.data.Volume)
        
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None
        self.initial_risk = None

    def next(self):
        if self.atr[-1] is None or pd.isna(self.atr[-1]) or self.atr[-1] <= 0:
            return

        # REVERSAL EXIT: Close if bear thesis breaks (BEFORE entry logic)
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

        # Entry logic: only if no position
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            # Optimization Iteration 1: Tightened volume threshold to 2.0x for higher selectivity and fewer trades (aiming for 30-60 trades to boost Sharpe)
            volume_ok = self.data.Volume[-1] > 2.0 * self.vol_avg[-1]

            # Path A
            # Optimization Iteration 1: Tightened ATR expansion to 1.5x for stronger volatility filter, improving entry quality
            atr_exp = self.atr[-1] > 1.5 * self.atr_avg50[-1]
            break_low = self.data.Close[-1] < self.low20_prev[-1]
            # Optimization Iteration 4: Tightened ROC threshold to <-1.2% (from -1.0%) for stronger bearish momentum confirmation, aiming to filter out weaker entries and improve win rate/Sharpe
            roc_neg = self.roc10[-1] < -1.2
            pathA = atr_exp and break_low and roc_neg

            # Path B: 3 consecutive red bars with decreasing closes and increasing volume
            red1 = self.data.Close[-1] < self.data.Open[-1]
            red2 = self.data.Close[-2] < self.data.Open[-2]
            red3 = self.data.Close[-3] < self.data.Open[-3]
            decreasing_closes = self.data.Close[-1] < self.data.Close[-2] < self.data.Close[-3]
            increasing_vol_pathb = self.data.Volume[-1] > self.data.Volume[-2] > self.data.Volume[-3]
            pathB = red1 and red2 and red3 and decreasing_closes and increasing_vol_pathb

            if bear_ok and volume_ok and (pathA or pathB):
                entry_price = self.data.Close[-1]
                atr = self.atr[-1]
                # Optimization Iteration 1: Tightened initial stop to 2.0x ATR (from 2.5x) for reduced risk exposure and smoother equity curve to target Sharpe >1.0
                # Optimization Iteration 4: Widened initial stop to 2.2x ATR (from 2.0x) to provide more breathing room, reducing stop-outs on volatile moves and targeting higher win rate for Sharpe improvement >1.0
                stop_dist = 2.2 * atr
                # Optimization Iteration 4: Increased risk per trade to 1.5% (from 1%) since current DD -4.95% <5%, to boost returns toward 25%+ while maintaining prop firm 8% DD safety and prioritizing Sharpe
                raw_size = 0.015 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
                    self.initial_risk = stop_dist
                    print(f"Devantsa: SHORT at {entry_price:.2f}")

        # Exit logic: trailing stop management (reversed for shorts)
        if self.position and self.entry_price:
            self.bars_held += 1

            # Track LOWEST price since entry
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Adaptive trailing stop
            current_price = self.data.Close[-1]
            profit_pct = (self.entry_price - current_price) / self.entry_price
            initial_risk_pct = self.initial_risk / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            # Optimization Iteration 4: Further tightened R-thresholds for even earlier trail tightening (0.75R for 2.0x mult, 2.0R for 1.5x mult from 1.0R/2.5R) to lock profits sooner, reduce volatility, and elevate Sharpe toward 1.0+
            if risk_multiples >= 2.0:
                trail_mult = 1.5
            elif risk_multiples >= 0.75:
                trail_mult = 2.0
            else:
                trail_mult = 2.5

            new_trail = self.lowest_since_entry + trail_mult * self.atr[-1]
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail

            # BREAK-EVEN AT 1R
            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)

            # Exit if price rises above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                self.initial_risk = None
            # Optimization Iteration 4: Reduced max hold to 130 bars (from 150) for faster turnover, limiting exposure and supporting smoother equity curve to target Sharpe >1.0
            elif self.bars_held >= 130:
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
    import pandas as pd

    # FIRST: Run standard backtest and print stats (REQUIRED for parsing!)
    print("\nRunning initial backtest for stats extraction...")
    data = pd.read_csv('C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv')
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, T06ExpansionSequential, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T06ExpansionSequential, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T06_ExpansionSequential.csv'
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