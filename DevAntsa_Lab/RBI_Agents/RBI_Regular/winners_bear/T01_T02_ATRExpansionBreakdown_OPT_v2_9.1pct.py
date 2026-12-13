import pandas as pd
from backtesting import Strategy, Backtest
import numpy as np

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T02_ATRExpansionBreakdown(Strategy):
    MAX_UNITS = 3
    RISK_PER_UNIT = 0.015  # Increased to 1.5% per unit (from 1%) to boost returns since DD is under -5%

    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.avg_atr = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.atr)
        self.ema12 = self.I(lambda x: pd.Series(x).ewm(span=12).mean(), self.data.Close)
        self.ema26 = self.I(lambda x: pd.Series(x).ewm(span=26).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.low20 = self.I(lambda x: pd.Series(x).shift(1).rolling(20).min(), self.data.Low)
        self.high20 = self.I(lambda x: pd.Series(x).shift(1).rolling(20).max(), self.data.High)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)

        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.lowest_since_entry = None
        self.entry_atr = None  # New: Track ATR at entry for accurate R-multiple calculation

    def next(self):
        if self.atr[-1] is None or np.isnan(self.atr[-1]) or self.atr[-1] <= 0:
            return

        atr = self.atr[-1]

        # REVERSAL EXIT: Close ALL units if bear thesis breaks (BEFORE entry logic)
        if self.position and self.entry_price:
            reversal = False
            if self.data.Close[-1] >= self.sma200[-1]:
                reversal = True
            elif self.data.Close[-1] > self.high20[-1]:
                reversal = True
            elif self.ema12[-1] > self.ema26[-1]:
                reversal = True

            if reversal:
                self.position.close()
                print(f"Devantsa: EXIT reversal ({self.units} units) at {self.data.Close[-1]:.2f} - bear thesis broken")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.entry_atr = None  # Reset
                self.units = 0
                self.bars_held = 0
                return

        # PYRAMID SHORT ENTRY: same conditions for all units
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            # Pyramid only if existing SHORT position is profitable
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter and not self.position.is_short:
            bear_ok = self.data.Close[-1] < self.sma200[-1]  # Condition 1: BEAR gate
            atr_expand = self.atr[-1] > 1.3 * self.avg_atr[-1]  # Condition 2: ATR expansion
            ema_death = self.ema12[-1] < self.ema26[-1] < self.ema50[-1]  # Condition 3: EMA death cross
            breakdown = self.data.Close[-1] < self.low20[-1]  # Condition 4: breakdown below 20-bar low
            volume_ok = self.data.Volume[-1] > 1.5 * self.vol_avg[-1]  # Condition 5: volume

            if bear_ok and atr_expand and ema_death and breakdown and volume_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 2.5 * atr  # Iteration 2: Tighter base trail at 2.5x ATR (vs. potential previous 3.0x)
                raw_size = self.RISK_PER_UNIT / (stop_dist / entry_price)  # 1.5% risk per unit
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)  # SHORT entry!
                    self.units += 1
                    print(f"Devantsa: SHORT unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price + stop_dist  # Trail ABOVE for shorts
                        self.lowest_since_entry = self.data.Low[-1]  # Track LOWEST
                        self.entry_atr = atr  # New: Store entry ATR
                        self.bars_held = 0

        # EXIT - adaptive trailing stop management (REVERSED FOR SHORTS)
        if self.position and self.entry_price:
            self.bars_held += 1
            # Track LOWEST price since entry (not highest)
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Adaptive trail: tightens as profit grows (REVERSED for shorts)
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            # Iteration 2: Fix initial_risk_pct to use entry_atr (was using current atr, inconsistent)
            # Also aligns with 2.5x base multiple
            initial_risk_pct = 2.5 * self.entry_atr / self.entry_price if self.entry_atr else 0.025
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            # Iteration 2: Tighten R-thresholds to 1R/3R (medium trail starts at 1R instead of 1.5R; tight at 3R)
            if risk_multiples >= 3.0:
                trail_mult = 1.5   # Tight trail at 3R+ profit (lock in gains)
            elif risk_multiples >= 1.0:
                trail_mult = 2.0   # Medium trail at 1R+ profit (tightened from 1.5R)
            else:
                trail_mult = 2.5   # Initial trail

            # Trail ABOVE price for shorts
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:  # LOWER is better for short trail
                self.trailing_stop = new_trail

            # Exit ALL units when price RISES above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.entry_atr = None  # Reset
                self.units = 0
                self.bars_held = 0
            # Max hold safety valve (200 bars for pyramid strategies)
            elif self.bars_held >= 200:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.entry_atr = None  # Reset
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

    bt = Backtest(data, T02_ATRExpansionBreakdown, cash=1_000_000, commission=0.002)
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

            bt_test = Backtest(test_data, T02_ATRExpansionBreakdown, cash=1_000_000, commission=0.002)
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
        results_csv_path = f'results_bear/T02_ATRExpansionBreakdown.csv'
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