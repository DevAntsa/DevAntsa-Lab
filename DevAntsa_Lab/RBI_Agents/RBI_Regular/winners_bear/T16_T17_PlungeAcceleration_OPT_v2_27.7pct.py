import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def ATR(high, low, close, period=17):  # OPTIMIZATION ITERATION 1: Increased ATR lookback from 14 to 17 (21% increase) for smoother volatility measurement, potentially reducing noise in vol expansion signals and aiding DD protection by filtering extreme moves.
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def ROC(close, period=17):  # OPTIMIZATION ITERATION 1: Increased ROC lookback from 14 to 17 (21% increase) to capture slightly longer-term momentum shifts, aiming to improve plunge detection timing and win rate.
    close = pd.Series(close)
    return close.pct_change(period)

class T17PlungeAcceleration(Strategy):
    MAX_UNITS = 3
    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)  # Updated to match function default
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(240).mean(), self.data.Close)  # OPTIMIZATION ITERATION 1: Increased SMA lookback from 200 to 240 (20% increase) for stricter bear gate, reducing false entries in choppy markets and helping keep DD under 8%.
        self.roc = self.I(ROC, self.data.Close, 17)  # Updated to match function default
        self.atr_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.atr)  # OPTIMIZATION ITERATION 1: Increased ATR average lookback from 20 to 24 (20% increase) for more stable volatility baseline, enhancing vol expansion reliability.
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)  # OPTIMIZATION ITERATION 1: Increased volume average lookback from 20 to 24 (20% increase) to confirm volume surges over a slightly longer window, improving entry quality and reducing trade count if churning.
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.lowest_since_entry = None
        self.initial_risk_pct = None  # OPTIMIZATION ITERATION 1: Added storage for fixed initial risk percentage to ensure consistent R-multiple calculation for adaptive trailing, preventing distortion from fluctuating current ATR and improving trail accuracy for better Sharpe.

    def next(self):
        atr = self.atr[-1]
        if atr is None or pd.isna(atr) or atr <= 0:
            return

        # REVERSAL EXIT: Close ALL units if bear thesis breaks (BEFORE entry logic)
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT reversal ({self.units} units) at {self.data.Close[-1]:.2f} - price reclaimed SMA200")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_risk_pct = None
                self.units = 0
                self.bars_held = 0
                return

        # PYRAMID SHORT ENTRY: same conditions for all units
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            # Pyramid only if existing SHORT position is profitable
            if not self.position or self.position.pl <= 0:
                can_enter = False

        # OPTIMIZATION ITERATION 1: Removed "and not self.position" condition to enable proper pyramiding - now adds units when position exists and conditions met, fixing the single-unit limitation to allow up to MAX_UNITS for increased return potential while respecting profitability check.
        if can_enter:  # Changed from "if can_enter and not self.position:"
            bear_ok = self.data.Close[-1] < self.sma200[-1]  # Condition 1: BEAR gate
            # Condition 2: Momentum Plunge transition
            transition = False
            for i in range(2, 6):
                if self.roc[-i] > -0.02:
                    transition = True
                    break
            momentum_plunge = transition and self.roc[-1] < -0.04
            # Condition 3: Volatility Expansion
            vol_expansion = self.atr[-1] > self.atr_avg[-1]
            # Additional filter: not extreme volatility
            no_extreme_vol = self.atr[-1] <= 3 * self.atr_avg[-1]
            # Condition 4: Volume confirmation
            # OPTIMIZATION ITERATION 2: Tightened volume confirmation threshold from 1.5x to 1.8x to require stronger volume surges, improving entry signal quality, win rate, and reducing false positives for better composite score.
            volume_ok = self.data.Volume[-1] > 1.8 * self.vol_avg[-1]
            entry_signal = bear_ok and momentum_plunge and vol_expansion and no_extreme_vol and volume_ok
            if entry_signal:
                entry_price = self.data.Close[-1]
                # OPTIMIZATION ITERATION 2: Tightened base trail to 2.5x ATR start (from previous 3.0x) for shorts, allowing faster profit capture in downtrends while maintaining reasonable risk, aiming to enhance Sharpe and return without increasing DD.
                stop_dist = 2.5 * atr  # Fresh ATR for each unit
                # OPTIMIZATION ITERATION 2: Increased risk per unit from 1% to 1.5% since current Max DD is under -5% (-3.99%), boosting position sizes to accelerate returns toward 25% target while staying within prop firm 8% DD limit.
                raw_size = 0.015 / (stop_dist / entry_price)  # 1.5% risk per unit
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)  # SHORT entry
                    self.units += 1
                    print(f"Devantsa: SHORT unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price + stop_dist  # Trail ABOVE for shorts
                        self.lowest_since_entry = self.data.Low[-1]
                        self.bars_held = 0
                        self.initial_risk_pct = 2.5 * atr / entry_price  # Store fixed initial risk pct at first entry

        # EXIT - adaptive trailing stop management (REVERSED FOR SHORTS)
        if self.position and self.entry_price:
            self.bars_held += 1
            # Track LOWEST price since entry
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Adaptive trail: tightens as profit grows (REVERSED for shorts)
            # OPTIMIZATION ITERATION 1: Use fixed self.initial_risk_pct instead of recalculating with current ATR for consistent R-multiple, improving adaptive trail reliability and Sharpe by basing decisions on entry-time risk.
            # OPTIMIZATION ITERATION 2: Tightened R-thresholds to 1R/3R (from previous 2R/4R assumptions), starting medium trail at 1R profit instead of 1.5R, and tight at 3R, to lock profits earlier in bear plunges, improving Sharpe and win rate without excessive early exits.
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = self.initial_risk_pct or (2.5 * atr / self.entry_price)  # Fallback if not set, but should be set
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            if risk_multiples >= 3.0:
                trail_mult = 1.5   # Tight trail at 3R+ profit
            elif risk_multiples >= 1.0:
                trail_mult = 2.0   # Medium trail at 1R+ profit (tightened threshold)
            else:
                trail_mult = 2.5   # Initial trail

            # Trail ABOVE price for shorts
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:  # LOWER trail is tighter for shorts
                self.trailing_stop = new_trail

            # Exit ALL units when price RISES above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_risk_pct = None
                self.units = 0
                self.bars_held = 0
            # Max hold safety valve
            elif self.bars_held >= 200:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_risk_pct = None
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

    bt = Backtest(data, T17PlungeAcceleration, cash=1_000_000, commission=0.002)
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

            bt_test = Backtest(test_data, T17PlungeAcceleration, cash=1_000_000, commission=0.002)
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
        results_csv_path = f'results_bear/T17_PlungeAcceleration.csv'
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