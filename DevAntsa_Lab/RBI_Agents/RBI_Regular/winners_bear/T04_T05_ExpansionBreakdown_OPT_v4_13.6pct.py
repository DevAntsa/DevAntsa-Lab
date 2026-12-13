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

def Momentum(close, period=14):
    close = pd.Series(close)
    return close - close.shift(period)

class ExpansionBreakdown(Strategy):
    MAX_UNITS = 4  # OPTIMIZATION CHANGE (Iteration 4): Increased MAX_UNITS from 3 to 4 to allow more pyramiding in strong bear trends, boosting potential returns with low current DD (-1.91%)
    STOP_MULT = 2.5  # OPTIMIZATION CHANGE (Iteration 2): Increased initial stop distance to 2.5x ATR (tighter base trail vs. previous 3.0x assumption, allows more room initially while enabling tighter trailing)

    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr_sma = self.I(lambda x: pd.Series(x).rolling(50).mean(), self.atr)
        self.low20 = self.I(lambda x: pd.Series(x).rolling(20).min().shift(1), self.data.Low)
        # OPTIMIZATION CHANGE (Iteration 3): Shorten momentum lookback from 14 to 10 periods for faster detection of downward momentum shifts in volatile crypto markets
        self.momentum14 = self.I(Momentum, self.data.Close, 10)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.lowest_since_entry = None

    def next(self):
        if self.atr[-1] is None or pd.isna(self.atr[-1]) or self.atr[-1] <= 0:
            return

        atr = self.atr[-1]

        # Reversal and vol contraction exits
        if self.position:
            if (self.data.Close[-1] >= self.sma200[-1] or
                self.momentum14[-1] >= 0 or
                self.atr[-1] < 1.1 * self.atr_sma[-1]):
                self.position.close()
                print(f"Devantsa: EXIT reversal/vol_contract ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        # PYRAMID SHORT ENTRY
        can_enter = self.units < self.MAX_UNITS
        entry_signal = False
        if can_enter:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            vol_exp = self.atr[-1] > 1.3 * self.atr_sma[-1]
            breakdown = self.data.Close[-1] < self.low20[-1]
            # OPTIMIZATION CHANGE (Iteration 4): Loosened momentum threshold from -1.0*ATR to -0.5*ATR to allow more entry signals in moderate bearish conditions, increasing trade opportunities and return potential without significantly raising risk
            neg_mom = self.momentum14[-1] < -0.5 * atr
            # OPTIMIZATION CHANGE (Iteration 3): Increase volume multiplier from 1.5x to 2.0x for stricter confirmation of expansion breakouts, aiming to capture higher-conviction trades with better risk-reward
            volume_ok = self.data.Volume[-1] > 2.0 * self.vol_avg[-1]
            entry_signal = bear_ok and vol_exp and breakdown and neg_mom and volume_ok

            if self.units > 0:
                # Pyramid only if existing SHORT position is profitable
                if not self.position or self.position.pl <= 0:
                    can_enter = False

        if can_enter and entry_signal and (not self.position or self.position.is_short):
            entry_price = self.data.Close[-1]
            stop_dist = self.STOP_MULT * atr  # OPTIMIZATION CHANGE (Iteration 2): Use class STOP_MULT=2.5 for consistent initial stop distance
            # OPTIMIZATION CHANGE (Iteration 4): Increased risk per unit from 1% (0.01) to 1.5% (0.015) since Max DD is -1.91% well under -7%, enabling higher returns for bear strategy profitability while preserving low drawdown
            raw_size = 0.015 / (stop_dist / entry_price)
            size = max(0.01, min(0.5, raw_size))
            if size > 0 and size < 1:
                self.sell(size=size)
                self.units += 1
                print(f"Devantsa: SHORT unit {self.units} at {entry_price:.2f}")
                if self.units == 1:
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0

        # TRAILING STOP MANAGEMENT (SHORT: trail ABOVE price)
        if self.position and self.entry_price:
            self.bars_held += 1

            # Track LOWEST since entry
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Adaptive trail (adjusted for 2.5x initial) - OPTIMIZATION CHANGE (Iteration 2): Tighten R-thresholds to 1R/3R (vs. previous 2R/4R); base trail_mult=2.5x ATR, tighten to 1.5x at 1R profit, 1.0x at 3R profit for earlier protection of gains
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = self.STOP_MULT * atr / self.entry_price  # Updated to use STOP_MULT=2.5 (approx using current ATR)
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            if risk_multiples >= 3.0:
                trail_mult = 1.0
            elif risk_multiples >= 1.0:
                trail_mult = 1.5
            else:
                trail_mult = self.STOP_MULT  # 2.5

            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:  # Tighten trail (lower is better for short)
                self.trailing_stop = new_trail

            # Exit if price RISES above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
            # Max hold (adjusted conservative for strategy) - OPTIMIZATION CHANGE (Iteration 2): Increased max hold to 100 bars (required floor for pyramid strategies, allows longer trends to develop for better returns without excessive exposure)
            elif self.bars_held >= 100:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0

if __name__ == "__main__":
    import sys
    import os
    from backtesting import Backtest
    import pandas as pd

    # FIRST: Run standard backtest and print stats (REQUIRED for parsing!)
    print("\nRunning initial backtest for stats extraction...")
    data_path = 'C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv'
    data = pd.read_csv(data_path)
    data.columns = data.columns.str.strip().str.lower()
    data = data.drop(columns=[col for col in data.columns if 'unnamed' in col.lower()])
    data = data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index(pd.to_datetime(data['datetime']))

    bt = Backtest(data, ExpansionBreakdown, cash=1_000_000, commission=0.002)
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
            test_path = os.path.join(data_dir, csv_file)
            test_data = pd.read_csv(test_path)
            test_data.columns = test_data.columns.str.strip().str.lower()
            test_data = test_data.drop(columns=[col for col in test_data.columns if 'unnamed' in col.lower()])
            test_data = test_data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
            test_data['datetime'] = pd.to_datetime(test_data['datetime'])
            test_data = test_data.set_index(pd.to_datetime(test_data['datetime']))

            bt_test = Backtest(test_data, ExpansionBreakdown, cash=1_000_000, commission=0.002)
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
        results_csv_path = f'results_bear/T05_ExpansionBreakdown.csv'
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