import pandas as pd
from backtesting import Strategy

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period).mean()
    return atr

class T04_TripleSlopeAlign(Strategy):
    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.ema8 = self.I(lambda x: pd.Series(x).ewm(span=8).mean(), self.data.Close)
        self.ema21 = self.I(lambda x: pd.Series(x).ewm(span=21).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        # OPTIMIZATION CHANGE 3: Increase Donchian channel period from 14 to 20 to reduce trade frequency (fewer false breakouts, targets trade count <150)
        self.hh = self.I(lambda x: pd.Series(x).rolling(20).max(), self.data.High)
        self.ll = self.I(lambda x: pd.Series(x).rolling(20).min(), self.data.Low)
        self.entry_price = None
        self.initial_atr = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.bars_held = 0

    def next(self):
        if len(self.data) < 205:
            return

        atr = self.atr[-1]
        if pd.isna(atr) or atr <= 0:
            return

        if not self.position:
            slope8 = self.ema8[-1] - self.ema8[-4]
            slope21 = self.ema21[-1] - self.ema21[-4]
            # OPTIMIZATION CHANGE 2: Add EMA alignment condition (ema8 > ema21 > sma200) to ensure stronger bullish stacking, tightening entries and improving trend quality (reduces whipsaws, aids Sharpe and DD)
            ema_align = self.ema8[-1] > self.ema21[-1] > self.sma200[-1]
            cond1 = slope8 > 0
            cond2 = slope21 > 0
            cond3 = slope8 > slope21
            cond4 = self.data.Close[-1] > self.hh[-2]
            cond5 = self.data.Close[-1] > self.sma200[-1]
            # Combined entry now requires all original + new EMA alignment
            if cond1 and cond2 and cond3 and cond4 and cond5 and ema_align:
                entry_price = self.data.Close[-1]
                # OPTIMIZATION CHANGE 1 (Iteration 1 Focus): Tighten initial stop from 2.5x ATR to 2.0x ATR to improve DD protection (reduces max loss per trade, targets DD < -5%, aligns with DirectionalBreakout S=1.20)
                stop_dist = 2.0 * atr
                risk_pct = stop_dist / entry_price
                raw_size = 0.01 / risk_pct
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.entry_price = entry_price
                    self.initial_atr = atr
                    self.trailing_stop = entry_price - stop_dist
                    self.highest_since_entry = self.data.High[-1]
                    self.bars_held = 0
                    print(f"Devantsa: ENTRY at {entry_price:.2f}")

        if self.position and self.entry_price is not None:
            self.bars_held += 1
            slope8_exit = self.ema8[-1] - self.ema8[-4] < 0
            ll_break = self.data.Close[-1] < self.ll[-2]
            if slope8_exit or ll_break:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.initial_atr = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.bars_held = 0
                return

            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            # Update initial_risk_pct to match new 2.0x stop
            initial_risk_pct = (2.0 * self.initial_atr) / self.entry_price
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

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.initial_atr = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.initial_atr = None
                self.trailing_stop = None
                self.highest_since_entry = None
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

    bt = Backtest(data, T04_TripleSlopeAlign, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T04_TripleSlopeAlign, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T04_TripleSlopeAlign.csv'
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