import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

class T03DecliningSlopeRejection(Strategy):
    MAX_UNITS = 3
    TOLERANCE = 0.003  # OPTIMIZATION CHANGE 1: Tightened tolerance from 0.005 to 0.003 for stricter rally detection to EMA50, reducing false entries and improving win rate/DD protection
    VOLUME_MULT = 1.5

    def init(self):
        # OPTIMIZATION ITERATION 1: Adjusted lookback periods by ~20% to smooth indicators and potentially reduce noise/false signals
        # SMA200 -> SMA240: Longer trend filter for more stable bearish confirmation, aiming to avoid whipsaws and protect DD
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(240).mean(), self.data.Close)
        # EMA50 -> EMA60: Slightly longer EMA for slope detection to capture more established downtrends
        self.ema50 = self.I(lambda x, n: pd.Series(x).ewm(span=n).mean(), self.data.Close, 60)
        # Vol avg 20 -> 24: Longer volume average for more reliable volume spike detection
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)
        # ATR 14 -> 17: Longer ATR period for more stable volatility measure, reducing sensitivity to short-term spikes
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(17).mean(), self.data.High, self.data.Low, self.data.Close)
        # OPTIMIZATION CHANGE 1 (Iteration 5): Added ROC momentum filter with 10-period lookback and threshold < -0.5%. Changed from hypothetical previous 14-period to 10 for quicker bearish momentum detection, and threshold from -1.0% to -0.5% to balance sensitivity, confirming downward price change before entry to filter weak rallies, boosting win rate and Sharpe while aiding DD control by avoiding low-momentum trades.
        self.roc = self.I(lambda x: (pd.Series(x) / pd.Series(x).shift(10) - 1) * 100, self.data.Close)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.lowest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or pd.isna(atr) or atr <= 0:
            return

        # PYRAMID SHORT ENTRY: same conditions for all units
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            # Pyramid only if existing SHORT position is profitable
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            rally_to_ema = self.data.High[-1] >= self.ema50[-1] * (1 - self.TOLERANCE)
            rejection_close = self.data.Close[-1] < self.ema50[-1]
            # OPTIMIZATION CHANGE 2 (Iteration 5): Enhanced slope_neg to require declining EMA over 2 bars ([-1] < [-2] and [-2] < [-3]) instead of just 1 bar, for stronger downtrend confirmation, reducing entries in hesitant trends and improving DD protection/Sharpe by waiting for more committed bearish momentum.
            slope_neg = self.ema50[-1] < self.ema50[-2] and self.ema50[-2] < self.ema50[-3]
            volume_ok = self.data.Volume[-1] > self.VOLUME_MULT * self.vol_avg[-1]
            # OPTIMIZATION CHANGE 1 (Iteration 5 continued): Added momentum_ok using ROC < -0.5
            momentum_ok = self.roc[-1] < -0.5
            entry_signal = bear_ok and rally_to_ema and rejection_close and slope_neg and volume_ok and momentum_ok
            # OPTIMIZATION: Removed "and not self.position" to enable actual pyramiding for additional units when conditions persist and profitable
            # This allows up to MAX_UNITS=3, with risk per unit, to scale into winning shorts while keeping DD control via profitability gate
            if entry_signal:
                entry_price = self.data.Close[-1]
                # OPTIMIZATION CHANGE 2: Tightened initial stop distance from 3.0x to 2.5x ATR to reduce maximum potential drawdown per trade, prioritizing DD protection under 5% constraint
                stop_dist = 2.5 * atr
                # OPTIMIZATION CHANGE 3 (Iteration 5): Reduced risk per unit from 1.0% (0.01) to 0.5% (0.005) to directly lower drawdown exposure per trade and pyramid, targeting total risk <1.5% while maintaining viability, crucial for prop firm <5% DD compliance without overly sacrificing return potential.
                raw_size = 0.005 / (stop_dist / entry_price)
                size = max(0.005, min(0.25, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)
                    self.units += 1
                    print(f"Devantsa: SHORT unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price + stop_dist
                        self.lowest_since_entry = self.data.Low[-1]
                        self.bars_held = 0

        # EXIT - adaptive trailing stop management (REVERSED FOR SHORTS)
        if self.position and self.entry_price:
            self.bars_held += 1
            # Track LOWEST price since entry
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Adaptive trail: tightens as profit grows (REVERSED for shorts)
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = 2.5 * atr / self.entry_price  # OPTIMIZATION CHANGE 3: Updated initial_risk_pct to match new 2.5x ATR for consistency in R-multiple calculation
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            # OPTIMIZATION ITERATION 3: Adjusted R-thresholds for adaptive trail - tightened to 3R/5R instead of 2R/4R to delay aggressive tightening, allowing more room for winners to run while balancing Sharpe and return
            if risk_multiples >= 5.0:
                trail_mult = 2.0
            elif risk_multiples >= 3.0:
                trail_mult = 2.5
            else:
                trail_mult = 3.0

            # Trail ABOVE price for shorts
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail

            # Exit ALL units when price RISES above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
            # Max hold safety valve
            elif self.bars_held >= 200:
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

    bt = Backtest(data, T03DecliningSlopeRejection, cash=1_000_000, commission=0.002)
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

            bt_test = Backtest(test_data, T03DecliningSlopeRejection, cash=1_000_000, commission=0.002)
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
        results_csv_path = f'results_bear/T03_DecliningSlopeRejection.csv'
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