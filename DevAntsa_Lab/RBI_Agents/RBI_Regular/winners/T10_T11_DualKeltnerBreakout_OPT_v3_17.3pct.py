import pandas as pd

def ATR(high, low, close, period):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr1 = h - l
    tr2 = abs(h - c.shift(1))
    tr3 = abs(l - c.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

from backtesting import Strategy, Backtest

class T11_DualKeltnerBreakout(Strategy):
    MAX_UNITS = 3

    def init(self):
        self.ema14 = self.I(lambda x: pd.Series(x).ewm(span=14).mean(), self.data.Close)
        self.atr10 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 10)
        self.ema28 = self.I(lambda x: pd.Series(x).ewm(span=28).mean(), self.data.Close)
        self.atr20 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 20)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        # OPTIMIZATION CHANGE (Iteration 1): Add volume SMA for stricter entry filter to reduce trade count (critical: 386 > 200, churning)
        self.vol_sma20 = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        # OPTIMIZATION CHANGE (Iteration 3): Store initial ATR and risk % at entry for accurate R-multiple calculation (fixes bug where current ATR was used, improving trailing consistency and Sharpe)
        self.initial_atr = None
        self.initial_risk_pct = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # PYRAMID ENTRY
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        # OPTIMIZATION CHANGE (Iteration 1): Tighten entry thresholds to reduce trade frequency and improve selectivity (from 1.5/1.0 to 2.0/1.5 ATR multiples)
        # Also add volume filter > 1.5x 20-period SMA to filter low-volume breakouts, reducing churn and improving win rate/DD protection
        # OPTIMIZATION CHANGE (Iteration 3): To reduce trade count (183>150) and improve selectivity/DD protection, further tighten entry multiples to 2.5x ATR10 and 2.0x ATR20 (from 2.0/1.5); increase volume filter to 2.0x SMA20 (from 1.5x) for stronger conviction entries, targeting fewer but higher-quality trades
        entry_signal = (self.data.Close[-1] > self.ema14[-1] + 2.5 * self.atr10[-1] and
                        self.data.Close[-1] > self.ema28[-1] + 2.0 * self.atr20[-1] and
                        self.data.Close[-1] > self.sma200[-1] and
                        self.data.Volume[-1] > 2.0 * self.vol_sma20[-1])

        if can_enter and entry_signal:
            entry_price = self.data.Close[-1]
            # OPTIMIZATION CHANGE (Iteration 1): Tighten initial stop to 2.5x ATR (from 3.5x) as per DirectionalBreakout S=1.20, reduces risk exposure for better DD protection (target < -5%)
            stop_dist = 2.5 * atr
            # OPTIMIZATION CHANGE (Iteration 1): Reduce risk per unit to 0.5% (from 1.0%) to prioritize DD protection under prop firm constraint, while keeping total risk manageable with pyramid
            raw_size = 0.005 / (stop_dist / entry_price)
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
                    # OPTIMIZATION CHANGE (Iteration 3): Initialize initial_atr and initial_risk_pct at entry for fixed R-multiple base (prevents volatility drift in calculations)
                    self.initial_atr = atr
                    self.initial_risk_pct = 2.5 * self.initial_atr / entry_price

        # SIGNAL EXITS
        if self.position and self.entry_price:
            signal_exit = (self.data.Close[-1] < self.ema14[-1] or
                           self.data.Close[-1] < self.ema28[-1])
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                self.initial_atr = None
                self.initial_risk_pct = None
                return

        # TRAILING STOP MANAGEMENT
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            # OPTIMIZATION CHANGE (Iteration 3): Use fixed self.initial_risk_pct for consistent R-multiple (from varying current ATR); faster tightening with 1.5R/3.0R thresholds (from 2.0R/4.0R) to lock profits sooner, boosting Sharpe and DD protection as in T04 S=1.20
            risk_multiples = profit_pct / max(self.initial_risk_pct, 0.001)

            if risk_multiples >= 3.0:
                trail_mult = 2.0
            elif risk_multiples >= 1.5:
                trail_mult = 2.5
            else:
                trail_mult = 3.0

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
                self.initial_atr = None
                self.initial_risk_pct = None
            elif self.bars_held >= 200:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                self.initial_atr = None
                self.initial_risk_pct = None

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

    bt = Backtest(data, T11_DualKeltnerBreakout, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T11_DualKeltnerBreakout, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T11_DualKeltnerBreakout.csv'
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