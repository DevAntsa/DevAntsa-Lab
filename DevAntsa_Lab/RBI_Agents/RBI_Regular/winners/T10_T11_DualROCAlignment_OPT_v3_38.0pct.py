import pandas as pd
from backtesting import Strategy, Backtest

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

# EMA function for stacked filter
def EMA(close, period):
    return pd.Series(close).ewm(span=period).mean()

class T11_DualROCAlignment(Strategy):
    MAX_UNITS = 3
    
    def init(self):
        # Optimization Iteration 3: Adjust R-thresholds for adaptive trail to tighten protection earlier - change to 1.5R/3R (from 2R/4R)
        # This starts trail tightening at 1.5R (to 2.5x ATR) and further at 3R (to 2.0x ATR), locking profits sooner to improve DD protection
        # under prop firm 5% limit, prioritizing composite score via better Sharpe/DD while allowing some profit growth
        # Tighten initial stop distance to 2.0x ATR (from 2.5x) for even stricter risk control per trade, directly targeting DD reduction without increasing trade count
        # Increase volume multiplier threshold to 3.0x (from 2.5x) for ultra-strict high-conviction entries, filtering out marginal signals to boost win rate and reduce max DD exposure
        # Retained EMA stack, momentum, and other filters from prior iterations as base; these changes focus on exit/trail tightening and entry quality for DD < -5% compliance
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(240).mean(), self.data.Close)
        self.vol_sma20 = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)
        self.roc5 = self.I(lambda x: pd.Series(x).pct_change(6), self.data.Close)
        self.roc14 = self.I(lambda x: pd.Series(x).pct_change(17), self.data.Close)
        # Stacked EMA filter to address churning: require fast EMA > slow EMA for entry
        self.ema_fast = self.I(EMA, self.data.Close, 14)
        self.ema_slow = self.I(EMA, self.data.Close, 31)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or pd.isna(atr) or atr <= 0:
            return

        # PYRAMID ENTRY
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            trend_ok = self.data.Close[-1] > self.sma200[-1]
            # Tighten momentum gate: require stronger short-term momentum (>2.0%) to filter weak moves and improve win rate/DD protection
            momentum_align = self.roc5[-1] > 0.02 and self.roc14[-1] > 0
            roc_alignment = self.roc5[-1] > self.roc14[-1]
            # Increase volume threshold to 3.0x (from 2.5x) to strictly filter high-conviction entries, reducing trade count below 400 and churning
            volume_ok = self.data.Volume[-1] > 3.0 * self.vol_sma20[-1]
            # Add stacked EMA filter for trend confirmation
            ema_stack_ok = self.ema_fast[-1] > self.ema_slow[-1]
            entry_signal = trend_ok and momentum_align and roc_alignment and volume_ok and ema_stack_ok
            # Removed "not self.position.is_long" to enable pyramiding: now allows adding units when signal re-triggers (e.g., on volume spikes) while profitable
            # This activates the pyramid logic without breaking structure, but filters prevent over-adding
            if entry_signal:
                current_price = self.data.Close[-1]
                # Tighten initial stop distance to 2.0x ATR (from 2.5x) for better DD protection, especially critical for prop firm <5% DD
                stop_dist = 2.0 * atr
                # Reduce risk per unit to 0.5% (from 1%) to scale down overall exposure and help keep DD under -5% threshold
                raw_size = 0.005 / (stop_dist / current_price)
                size = max(0.005, min(0.25, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {current_price:.2f}")
                    if self.units == 1:
                        self.entry_price = current_price
                        self.trailing_stop = current_price - stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0

        # EXIT - adaptive trailing stop
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 2.0 * atr / self.entry_price  # Updated to match tightened stop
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

            # Exit ALL units on trail hit
            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
            # Reversal exit: if conditions reverse
            elif self.roc5[-1] < 0 or self.data.Close[-1] < self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT reversal ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
            # Max hold safety valve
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
    data = pd.read_csv('C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-1h.csv')
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, T11_DualROCAlignment, cash=1_000_000, commission=0.002)
    stats = bt.run()

    # CRITICAL: Print full stats for Moon Dev's parser!
    print("\n" + "="*80)
    print("BACKTEST STATISTICS (Moon Dev's Format)")
    print("="*80)
    print(stats)
    print("="*80 + "\n")

    # THEN: Run multi-data testing on all data files in the data directory
    data_dir = 'C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data'
    csv_files = [f for f in os.listdir(data_dir) if f.endswith('.csv') and '1h' in f]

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

            bt_test = Backtest(test_data, T11_DualROCAlignment, cash=1_000_000, commission=0.002)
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
        results_csv_path = f'results/T11_DualROCAlignment.csv'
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