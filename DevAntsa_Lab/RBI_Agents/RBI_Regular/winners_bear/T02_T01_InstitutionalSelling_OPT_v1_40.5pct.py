import pandas as pd
from backtesting import Strategy, Backtest

def OBV(close, volume):
    close, volume = pd.Series(close), pd.Series(volume)
    direction = close.diff().apply(lambda x: 1 if x > 0 else (-1 if x < 0 else 0))
    return (direction * volume).cumsum()

def ATR(high, low, close, period=14):
    high, low, close = pd.Series(high), pd.Series(low), pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T01_InstitutionalSelling(Strategy):
    MAX_UNITS = 1
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.obv = self.I(OBV, self.data.Close, self.data.Volume)
        self.prev_obv_min15 = self.I(lambda obv: pd.Series(obv).rolling(15).min().shift(1), self.obv)
        self.low14 = self.I(lambda x: pd.Series(x).rolling(14).min().shift(1), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.lowest_since_entry = None
        self.initial_stop_dist = None
        self.break_even_hit = False

    def next(self):
        if self.atr[-1] is None or pd.isna(self.atr[-1]) or self.atr[-1] <= 0:
            return

        atr = self.atr[-1]
        close = self.data.Close[-1]
        high = self.data.High[-1]
        low = self.data.Low[-1]
        volume = self.data.Volume[-1]

        # REVERSAL EXIT: Close ALL units if bear thesis breaks (BEFORE entry logic)
        if self.position and self.entry_price:
            if close >= self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT reversal ({self.units} units) at {close:.2f} - price reclaimed SMA200")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
                self.break_even_hit = False
                self.initial_stop_dist = None
                return

        # SINGLE UNIT SHORT ENTRY: same conditions
        can_enter = self.units < self.MAX_UNITS and not self.position

        if can_enter:
            bear_ok = close < self.sma200[-1]  # Condition 1: BEAR gate
            obv_collapse = self.obv[-1] < self.prev_obv_min15[-1]  # Condition 2: OBV collapse
            price_breakdown = close < self.low14[-1]  # Condition 3: price breakdown
            volume_surge = volume > 2.0 * self.vol_avg[-1]  # OPTIMIZATION: Tightened volume surge threshold from 1.8x to 2.0x for stricter entry filtering, reducing trade count >100 and improving entry quality for higher Sharpe
            entry_signal = bear_ok and obv_collapse and price_breakdown and volume_surge
            if entry_signal:
                entry_price = close
                stop_dist = 1.5 * atr  # OPTIMIZATION (Iteration 1): Tightened initial stop from 1.8x ATR to 1.5x ATR to reduce risk exposure and smooth equity curve, targeting better DD control under 8% and higher Sharpe
                self.initial_stop_dist = stop_dist
                raw_size = 0.015 / (stop_dist / entry_price)  # 1.5% risk per unit
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)  # SHORT entry!
                    self.units += 1
                    print(f"Devantsa: SHORT unit {self.units} at {entry_price:.2f}")
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist  # Trail ABOVE for shorts
                    self.lowest_since_entry = low  # Track LOWEST
                    self.bars_held = 0
                    self.break_even_hit = False

        # EXIT - trailing stop management (REVERSED FOR SHORTS)
        if self.position and self.entry_price:
            self.bars_held += 1
            # Track LOWEST price since entry (not highest)
            if low < self.lowest_since_entry:
                self.lowest_since_entry = low

            # Calculate profit multiples
            profit_pct = (self.entry_price - close) / self.entry_price
            initial_risk_pct = self.initial_stop_dist / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            # Break-Even at 1R
            if risk_multiples >= 1.0 and not self.break_even_hit:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)
                self.break_even_hit = True

            # Trailing after break-even: 2.0x ATR above lowest (OPTIMIZATION: Tightened from 2.2x to 2.0x for smoother trailing and better protection of profits, enhancing Sharpe)
            if self.break_even_hit:
                trail_mult = 2.0
                new_trail = self.lowest_since_entry + trail_mult * atr
                if new_trail < self.trailing_stop:  # LOWER trail is tighter for shorts
                    self.trailing_stop = new_trail

            # Exit ALL units when price RISES above trail
            if high >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {close:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
                self.break_even_hit = False
                self.initial_stop_dist = None
            # Max hold safety valve (reduced to 120 bars for Iteration 1)
            elif self.bars_held >= 120:  # OPTIMIZATION (Iteration 1): Reduced max hold from 150 to 120 bars to limit exposure time, promote quicker exits, and smooth equity curve for higher Sharpe
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {close:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
                self.break_even_hit = False
                self.initial_stop_dist = None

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

    bt = Backtest(data, T01_InstitutionalSelling, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T01_InstitutionalSelling, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T01_InstitutionalSelling.csv'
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