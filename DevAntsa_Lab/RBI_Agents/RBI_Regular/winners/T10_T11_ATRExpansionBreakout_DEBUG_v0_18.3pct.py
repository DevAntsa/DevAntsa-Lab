import pandas as pd
from backtesting import Strategy

def ATR(high, low, close, period):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period).mean()
    return atr

class T11ATRExpansionBreakout(Strategy):
    def init(self):
        self.atr9 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 9)
        self.atr28 = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 28)
        self.donchian_high = self.I(lambda h: pd.Series(h).shift(1).rolling(20).max(), self.data.High)
        self.donchian_low = self.I(lambda l: pd.Series(l).shift(1).rolling(20).min(), self.data.Low)
        self.sma200 = self.I(lambda c: pd.Series(c).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda v: pd.Series(v).rolling(20).mean(), self.data.Volume)
        self.bars_held = 0

    def next(self):
        atr9 = self.atr9[-1]
        atr28 = self.atr28[-1]
        if atr9 != atr9 or atr28 != atr28 or atr9 <= 0 or atr28 <= 0:
            if self.position:
                self.bars_held += 1
                if self.bars_held >= 200:
                    self.position.close()
                    print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                    self.bars_held = 0
            return

        if self.position:
            self.bars_held += 1
            exit_vol = atr9 < 0.65 * atr28
            exit_don = self.data.Close[-1] < self.donchian_low[-1]
            if exit_vol or exit_don or self.bars_held >= 200:
                self.position.close()
                reason = 'vol' if exit_vol else 'don' if exit_don else 'max hold'
                print(f"Devantsa: EXIT {reason} at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.bars_held = 0
                return

        if not self.position:
            if self.vol_avg[-1] != self.vol_avg[-1] or self.donchian_high[-1] != self.donchian_high[-1] or self.donchian_low[-1] != self.donchian_low[-1] or self.sma200[-1] != self.sma200[-1]:
                return
            vol_ok = self.data.Volume[-1] > 1.2 * self.vol_avg[-1]
            expand_ok = atr9 > 1.2 * atr28
            breakout_ok = self.data.Close[-1] > self.donchian_high[-1]
            trend_ok = self.data.Close[-1] > self.sma200[-1]
            if vol_ok and expand_ok and breakout_ok and trend_ok:
                entry_price = self.data.Close[-1]
                sl_price = self.donchian_low[-1]
                if sl_price >= entry_price or sl_price != sl_price:
                    return
                stop_dist = entry_price - sl_price
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size, sl=sl_price)
                    print(f"Devantsa: ENTRY at {entry_price:.2f}, sl {sl_price:.2f}, size {size:.4f}")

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

    bt = Backtest(data, T11ATRExpansionBreakout, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T11ATRExpansionBreakout, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T11_ATRExpansionBreakout.csv'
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