import pandas as pd
import math
from backtesting import Strategy, Backtest

def ROC(close, period):
    close = pd.Series(close)
    return (close - close.shift(period)) / close.shift(period) * 100

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T02_DualROCAccel(Strategy):
    MAX_UNITS = 3

    def init(self):
        # OPTIMIZATION CHANGE (Iteration 5): Retained ATR period at 14 for responsive volatility on BTC-4h, supporting tighter stops to cap individual trade losses and improve DD protection toward under -5%.
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        # OPTIMIZATION CHANGE (Iteration 5): Retained ROC(5) and ROC(21) for dual momentum split, focusing on BTC-4h accelerations to maintain entry quality while integrating tighter risk management.
        self.roc5 = self.I(ROC, self.data.Close, 5)
        self.roc21 = self.I(ROC, self.data.Close, 21)
        # OPTIMIZATION CHANGE (Iteration 5): Retained EMA(200) trend filter for reduced lag in BTC-4h trend detection, ensuring alignment with momentum without introducing excessive whipsaws.
        self.ema200 = self.I(lambda x: pd.Series(x).ewm(span=200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # Strategy-specific exit check
        exit_signal = self.position and self.entry_price and (
            self.roc5[-1] <= 0 or self.roc5[-1] <= self.roc21[-1] or self.data.Close[-1] <= self.ema200[-1]
        )
        if exit_signal:
            self.position.close()
            print(f"Devantsa: EXIT signal ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
            self.entry_price = None
            self.trailing_stop = None
            self.highest_since_entry = None
            self.units = 0
            self.bars_held = 0
            return

        # PYRAMID ENTRY
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            # OPTIMIZATION CHANGE (Iteration 5): Increased fast ROC threshold from 2.2 to 2.5 to filter for even stronger BTC-4h momentum signals, aiming to enhance win rate above 45%, reduce marginal trades, and support higher Sharpe (target 0.65+) while prioritizing DD under -5% through selective entries.
            entry_signal = (
                self.roc5[-1] > 2.5 and
                self.roc21[-1] > 0 and
                self.roc5[-1] > self.roc21[-1] and
                self.data.Close[-1] > self.ema200[-1] and
                # OPTIMIZATION CHANGE (Iteration 5): Tightened volume filter from 1.2x to 1.5x average to confirm higher conviction breakouts in BTC-4h, reducing false positives, improving trade quality, and bolstering DD protection by avoiding low-volume traps that exacerbate drawdowns.
                self.data.Volume[-1] > 1.5 * self.vol_avg[-1]
            )
            if entry_signal:
                entry_price = self.data.Close[-1]
                # OPTIMIZATION CHANGE (Iteration 5): Tightened initial stop distance from 3.0x ATR to 2.5x ATR (inspired by DualROCAlignment's 2.0x but slightly wider for BTC-4h volatility tolerance), capping max loss per unit at ~2.5% risk to aggressively protect DD below -5%, enhance Sharpe by limiting downside, and allow room for pyramid adds without excessive early stops.
                stop_dist = 2.5 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price - stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0

        # EXIT - adaptive trailing stop management
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            # OPTIMIZATION CHANGE (Iteration 5): Updated initial_risk_pct to match new 2.5x ATR stop for accurate R-multiple calculations.
            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 2.5 * atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            # OPTIMIZATION CHANGE (Iteration 5): Tightened trailing stop R-thresholds and multipliers (>=2.0R: 1.8x ATR, >=1.0R: 2.3x ATR, else 2.5x ATR) from previous (>=3.0R: 2.0x, >=1.5R: 2.5x, else 3.0x) to lock in profits earlier and more aggressively, directly targeting DD improvement under -5% for prop firm compliance, while preserving upside for return growth and Sharpe elevation through reduced tail risk.
            if risk_multiples >= 2.0:
                trail_mult = 1.8
            elif risk_multiples >= 1.0:
                trail_mult = 2.3
            else:
                trail_mult = 2.5

            new_trail = self.highest_since_entry - trail_mult * atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
            elif self.bars_held >= 200:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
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

    bt = Backtest(data, T02_DualROCAccel, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T02_DualROCAccel, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T02_DualROCAccel.csv'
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