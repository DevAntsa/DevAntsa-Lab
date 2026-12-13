import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def RSI(close, period=14):
    close = pd.Series(close)
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

class T04StructuralFade(Strategy):
    MAX_UNITS = 3
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)  # OPTIMIZATION ITERATION 2: Increased RSI period from 14 to 17 (~21% adjustment) for smoother momentum detection and reduced noise
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)  # OPTIMIZATION ITERATION 2: Increased volume average lookback from 20 to 24 (20% adjustment) for more stable volume confirmation
        self.low15 = self.I(lambda x: pd.Series(x).rolling(18).min().shift(1), self.data.Low)  # OPTIMIZATION ITERATION 2: Increased structural low lookback from 15 to 18 (20% adjustment) to capture broader breakdowns
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(17).mean(), self.data.High, self.data.Low, self.data.Close)  # OPTIMIZATION ITERATION 2: Increased ATR period from 14 to 17 (~21% adjustment) for less volatile stop calculations
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.lowest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # REVERSAL EXIT: Close ALL units if bear thesis breaks (BEFORE entry logic)
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT reversal ({self.units} units) at {self.data.Close[-1]:.2f} - price reclaimed SMA200")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        # PYRAMID SHORT ENTRY: same conditions for all units
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            # Pyramid only if existing SHORT position is profitable
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter and not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]  # Condition 1: BEAR gate
            rsi_fade = self.rsi[-1] < 50 and (self.rsi[-2] >= 50 or self.rsi[-3] >= 50)  # Condition 2: RSI momentum fade
            structural_break = self.data.Close[-1] < self.low15[-1]  # Condition 3: structural breakdown
            volume_ok = self.data.Volume[-1] > 1.5 * self.vol_avg[-1]  # Condition 4: volume (enhanced to 1.5x per rules)
            entry_signal = bear_ok and rsi_fade and structural_break and volume_ok
            if entry_signal:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr  # OPTIMIZATION ITERATION 1: Tightened initial stop from 2.5x to 2.0x ATR for smoother equity curve and better Sharpe
                raw_size = 0.01 / (stop_dist / entry_price)  # 1% risk per unit MANDATORY
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)  # SHORT entry!
                    self.units += 1
                    print(f"Devantsa: SHORT unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price + stop_dist  # Trail ABOVE for shorts
                        self.lowest_since_entry = self.data.Low[-1]  # Track LOWEST
                        self.bars_held = 0

        # EXIT - adaptive trailing stop management (REVERSED FOR SHORTS)
        if self.position and self.entry_price:
            self.bars_held += 1
            # Track LOWEST price since entry (not highest)
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Adaptive trail: tightens as profit grows (REVERSED for shorts)
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = 2.0 * atr / self.entry_price  # OPTIMIZATION ITERATION 1: Updated initial risk calculation to match tightened 2.0x ATR stop
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            # OPTIMIZATION ITERATION 2: Tightened R-thresholds (1R/2.5R instead of 1.5R/3R) - medium tightening (1.8x) starts at 1R, tight (1.5x) at 2.5R for earlier profit protection and improved Sharpe
            if risk_multiples >= 2.5:
                trail_mult = 1.5   # Tight trail at 2.5R+ profit (earlier than previous 3R)
            elif risk_multiples >= 1.0:
                trail_mult = 1.8   # Medium trail at 1R+ profit (earlier than previous 1.5R, tighter than initial 2.0x)
            else:
                trail_mult = 2.0   # Initial trail multiplier

            # Trail ABOVE price for shorts
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:  # LOWER is better for short trail
                self.trailing_stop = new_trail

            # BREAK-EVEN AT 1R: Once profitable by 1R, cap stop at entry price (zero risk)
            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)

            # Exit ALL units when price RISES above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
            # Max hold safety valve (reduced for pyramid strategies)
            elif self.bars_held >= 150:  # OPTIMIZATION ITERATION 1: Reduced max hold from 200 to 150 bars to exit sooner and reduce exposure for smoother equity
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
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

    bt = Backtest(data, T04StructuralFade, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T04StructuralFade, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T04_StructuralFade.csv'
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