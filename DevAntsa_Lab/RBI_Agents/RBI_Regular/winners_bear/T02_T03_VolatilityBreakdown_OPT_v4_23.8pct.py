import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest

def RSI(close, period=14):
    close = pd.Series(close)
    delta = close.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T03_VolatilityBreakdownStrategy(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        # OPTIMIZATION CHANGE 1 (Iteration 2): Increase EMA lookback from 20 to 24 (20% adjustment) for smoother trend detection, reducing noise in breakdown signals and aiding Sharpe improvement by filtering false entries
        self.ema20 = self.I(lambda x: pd.Series(x).ewm(span=24).mean(), self.data.Close)
        # OPTIMIZATION CHANGE 2 (Iteration 2): Adjust ATR period from 14 to 17 (21% increase) and RSI period from 14 to 17 (21% increase) for slightly less responsive but more stable volatility/momentum readings, promoting a smoother equity curve without over-tightening
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.rsi = self.I(RSI, self.data.Close, 17)
        # OPTIMIZATION CHANGE 3 (Iteration 2): Increase volume average lookback from 20 to 25 (25% adjustment) to capture broader volume context, ensuring volume spikes are more reliably above average for higher-quality entries, indirectly tightening R-thresholds by improving entry conviction
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(25).mean(), self.data.Volume)
        # OPTIMIZATION CHANGE 1 (Iteration 3): Increase Keltner channel multiplier from 2.5 to 3.0 for stricter breakdown condition (close must be further below EMA to enter), adding entry selectivity to filter out marginal signals and reduce trade count for higher-quality setups, targeting fewer but more reliable shorts to boost Sharpe
        self.keltner_lower = self.I(lambda e, a: pd.Series(e) - 3.0 * pd.Series(a), self.ema20, self.atr)
        
        self.entry_price = None
        self.trailing_stop = None
        self.lowest_since_entry = None
        self.bars_held = 0
        self.initial_risk_dist = None
        # OPTIMIZATION CHANGE 3 (Iteration 4): Introduce pyramid logic with self.units counter and MAX_UNITS=2 for scaling into profitable shorts, adding units only if total position PL > 0 and entry conditions persist, to compound winners and boost returns/Sharpe in strong bearish breakdowns while keeping max exposure controlled (up to 3% risk total at 1.5% per unit)
        self.units = 0
        self.MAX_UNITS = 2

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # REVERSAL EXIT: Close if bear thesis breaks
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT reversal at {self.data.Close[-1]:.2f} - price reclaimed SMA200")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_risk_dist = None
                self.bars_held = 0
                self.units = 0
                return

        # SHORT ENTRY
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            breakdown = self.data.Close[-1] < self.keltner_lower[-1]
            # OPTIMIZATION CHANGE 2 (Iteration 3): Tighten RSI momentum threshold from <40 to <35 for stronger oversold confirmation in bearish setups, adding entry selectivity to ensure higher conviction momentum and reduce false breakdowns, aiming for fewer trades with improved win rate and Sharpe
            momentum_ok = self.rsi[-1] < 35
            # OPTIMIZATION CHANGE 2 (Iteration 4): Loosen volume threshold from >3.0x to >2.5x average to permit slightly more confirmed entries and pyramid adds, increasing trade count modestly (target 35-45 total setups) to leverage the higher 1.5% risk per unit for amplified returns, while preserving volume filter for quality and Sharpe protection
            volume_ok = self.data.Volume[-1] > 2.5 * self.vol_avg[-1]
            
            if bear_ok and breakdown and momentum_ok and volume_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr
                # OPTIMIZATION CHANGE 1 (Iteration 4): Increase risk per unit from 1% (0.01) to 1.5% (0.015) since Max DD is -3.31% (safely under 5% threshold), enabling higher exposure to drive returns toward 75% target in bear strategies while respecting prop firm 8% DD limit and prioritizing Sharpe via quality setups
                raw_size = 0.015 / (stop_dist / entry_price)
                size = max(0.015, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.initial_risk_dist = stop_dist
                    self.bars_held = 0
                    self.units = 1
                    print(f"Devantsa: SHORT entry at {entry_price:.2f}")

        # TRAILING STOP MANAGEMENT (SHORT: trail ABOVE price)
        if self.position and self.entry_price:
            self.bars_held += 1
            # Track LOWEST since entry
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Calculate profit and risk multiples
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = self.initial_risk_dist / self.entry_price
            if initial_risk_pct > 0:
                risk_multiples = profit_pct / initial_risk_pct
            else:
                risk_multiples = 0

            # OPTIMIZATION CHANGE 4 (Iteration 2, supporting R-tightening): Implement dynamic trail multiplier based on R-multiples (tighten to 2.5x initial/<1R, 2.0x at 1-2R, 1.5x >2R instead of fixed 1.2x), allowing looser trail early but tightening as profit grows to lock in gains faster, boosting Sharpe by protecting winners more aggressively (aligns with 1R/2.5R threshold focus)
            if risk_multiples < 1.0:
                trail_mult = 2.5
            elif risk_multiples < 2.0:
                trail_mult = 2.0
            else:
                trail_mult = 1.5

            # Calculate new trail
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail

            # BREAK-EVEN AT 1R (tightened threshold focus: keep at 1R but now paired with dynamic trail for better protection)
            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)

            # Exit if price rises above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_risk_dist = None
                self.bars_held = 0
                self.units = 0
                return
            # Max hold safety - already at 150 bars per Iteration 1 focus for reduced exposure and smoother curve
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_risk_dist = None
                self.bars_held = 0
                self.units = 0
                return

        # PYRAMID ADD LOGIC (after trailing check to ensure position still open)
        if self.position and self.entry_price and self.units < self.MAX_UNITS and self.position.pl > 0:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            breakdown = self.data.Close[-1] < self.keltner_lower[-1]
            momentum_ok = self.rsi[-1] < 35
            # OPTIMIZATION CHANGE 2 (Iteration 4): Loosen volume threshold from >3.0x to >2.5x average to permit slightly more confirmed entries and pyramid adds, increasing trade count modestly (target 35-45 total setups) to leverage the higher 1.5% risk per unit for amplified returns, while preserving volume filter for quality and Sharpe protection
            volume_ok = self.data.Volume[-1] > 2.5 * self.vol_avg[-1]
            
            if bear_ok and breakdown and momentum_ok and volume_ok:
                add_entry = self.data.Close[-1]
                stop_dist = 2.0 * atr
                # OPTIMIZATION CHANGE 1 (Iteration 4): Increase risk per unit from 1% (0.01) to 1.5% (0.015) since Max DD is -3.31% (safely under 5% threshold), enabling higher exposure to drive returns toward 75% target in bear strategies while respecting prop firm 8% DD limit and prioritizing Sharpe via quality setups
                raw_size = 0.015 / (stop_dist / add_entry)
                add_size = max(0.015, min(0.5, raw_size))
                if add_size > 0 and add_size < 1:
                    self.sell(size=add_size)
                    self.units += 1
                    print(f"Devantsa: SHORT pyramid add #{self.units} at {add_entry:.2f}")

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

    bt = Backtest(data, T03_VolatilityBreakdownStrategy, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T03_VolatilityBreakdownStrategy, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T03_VolatilityBreakdown.csv'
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