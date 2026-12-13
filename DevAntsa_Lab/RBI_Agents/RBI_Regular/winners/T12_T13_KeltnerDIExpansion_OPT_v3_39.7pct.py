import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest

def compute_di(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    dm_plus = high.diff()
    dm_minus = -low.diff()
    plus_dm = pd.Series(0.0, index=high.index)
    minus_dm = pd.Series(0.0, index=high.index)
    for i in range(1, len(high)):
        if dm_plus.iloc[i] > dm_minus.iloc[i] and dm_plus.iloc[i] > 0:
            plus_dm.iloc[i] = dm_plus.iloc[i]
        if dm_minus.iloc[i] > dm_plus.iloc[i] and dm_minus.iloc[i] > 0:
            minus_dm.iloc[i] = dm_minus.iloc[i]
    tr = pd.concat([
        high - low,
        abs(high - close.shift(1)),
        abs(low - close.shift(1))
    ], axis=1).max(axis=1)
    alpha = 1.0 / period
    atr_smooth = tr.ewm(alpha=alpha, adjust=False).mean()
    plus_di = 100 * pd.Series(plus_dm).ewm(alpha=alpha, adjust=False).mean() / atr_smooth
    minus_di = 100 * pd.Series(minus_dm).ewm(alpha=alpha, adjust=False).mean() / atr_smooth
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    adx = dx.ewm(alpha=alpha, adjust=False).mean()
    return plus_di, minus_di, adx

class T13KeltnerDIExpansion(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.ema20 = self.I(lambda x: pd.Series(x).ewm(span=20).mean(), self.data.Close)
        self.atr = self.I(lambda h, l, c: pd.concat([
            pd.Series(h) - pd.Series(l),
            abs(pd.Series(h) - pd.Series(c).shift(1)),
            abs(pd.Series(l) - pd.Series(c).shift(1))
        ], axis=1).max(axis=1).ewm(alpha=1/14, adjust=False).mean(), self.data.High, self.data.Low, self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        di_data = self.I(lambda h, l, c: compute_di(h, l, c, 14), self.data.High, self.data.Low, self.data.Close)
        self.plus_di = di_data[0]
        self.minus_di = di_data[1]
        self.adx = di_data[2]
        self.donchian_low = self.I(lambda x: pd.Series(x).rolling(20).min(), self.data.Low)

        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or pd.isna(atr) or atr <= 0:
            return

        # Optimization Iteration 3 changes:
        # 1. Added ADX computation within compute_di function and exposed as self.adx indicator to enable ADX-based filtering for exits and potentially entries, improving trend strength assessment for BTC-4h alpha without curve-fitting.
        # 2. Added 20-period Donchian low channel (self.donchian_low) to detect breakdowns below recent lows, enhancing signal exit precision by capturing momentum reversals early.
        # 3. Improved signal exits: Replaced basic EMA/DI cross with sophisticated conditions (DI spread < 5 OR Close < Donchian low OR ADX < 18), inspired by B14, to exit on weakening trends more aggressively, aiming to reduce max drawdown below -5% prop firm limit and boost Sharpe by cutting losses faster while preserving winners.
        # 4. Increased DI spread threshold to 18 (from 15) for both initial entry and pyramid add to raise entry selectivity, reducing false signals and trade churn, which supports win rate and composite score improvement; also added ADX > 20 filter for entries to ensure sufficient trend strength.
        upper_keltner = self.ema20[-1] + 2.0 * atr
        di_spread = self.plus_di[-1] - self.minus_di[-1]

        # Improved signal exit
        signal_exit = False
        if self.position and self.entry_price:
            signal_exit = (di_spread < 5) or (self.data.Close[-1] < self.donchian_low[-1]) or (self.adx[-1] < 18)
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        # Pyramid management
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            # Adaptive trailing stop
            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 2.0 * atr / self.entry_price  # Updated to match tightened 2.0x ATR stop
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            if risk_multiples >= 3.0:
                trail_mult = 2.0
            elif risk_multiples >= 1.5:
                trail_mult = 2.5
            else:
                trail_mult = 3.0

            new_trail = self.highest_since_entry - trail_mult * atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            # Trail exit
            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return
            # Max hold
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        # Add unit (unit 2)
        can_add = self.position and self.units == 1 and self.position.pl > 0 and di_spread > 18 and self.adx[-1] > 20  # Tightened to 18 + ADX filter
        if can_add:
            entry_price_add = self.data.Close[-1]
            stop_dist_add = 2.0 * atr  # Tightened to 2.0x ATR
            raw_size = 0.007 / (stop_dist_add / entry_price_add)  # Increased to 0.7% risk
            size = max(0.01, min(0.5, raw_size))
            if size > 0 and size < 1:
                self.buy(size=size)
                self.units += 1
                print(f"Devantsa: ENTRY unit {self.units} at {entry_price_add:.2f}")

        # Initial entry (unit 1)
        trend_ok = self.data.Close[-1] > self.sma200[-1]
        di_ok = self.plus_di[-1] > self.minus_di[-1]
        breakout_ok = self.data.Close[-1] > upper_keltner
        entry_signal = trend_ok and di_ok and breakout_ok and di_spread > 18 and self.adx[-1] > 20 and not self.position  # Tightened to 18 + ADX filter

        if entry_signal:
            entry_price = self.data.Close[-1]
            stop_dist = 2.0 * atr  # Tightened to 2.0x ATR
            raw_size = 0.007 / (stop_dist / entry_price)  # Increased to 0.7% risk
            size = max(0.01, min(0.5, raw_size))
            if size > 0 and size < 1:
                self.buy(size=size)
                self.units = 1
                print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                self.entry_price = entry_price
                self.trailing_stop = entry_price - stop_dist
                self.highest_since_entry = self.data.High[-1]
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

    bt = Backtest(data, T13KeltnerDIExpansion, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T13KeltnerDIExpansion, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T13_KeltnerDIExpansion.csv'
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