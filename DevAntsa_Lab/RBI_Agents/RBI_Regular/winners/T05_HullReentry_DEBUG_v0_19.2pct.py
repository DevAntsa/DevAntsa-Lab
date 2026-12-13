import numpy as np
import pandas as pd
from backtesting import Strategy

def wma_func(series, period):
    series = pd.Series(series)
    weights = np.arange(1, period + 1).astype(float)
    weights_sum = weights.sum()
    def weighted_avg(x):
        return np.dot(x, weights) / weights_sum
    return series.rolling(period).apply(weighted_avg, raw=True)

def hma_func(close, period=24):
    half_period = period // 2
    sqrt_period = int(np.sqrt(period))
    wma1 = wma_func(close, half_period)
    wma2 = wma_func(close, period)
    raw = 2 * wma1 - wma2
    hma = wma_func(raw, sqrt_period)
    return hma

def atr_func(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = abs(high - prev_close)
    tr3 = abs(low - prev_close)
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    return atr

class HullReentry(Strategy):
    def init(self):
        self.hma = self.I(hma_func, self.data.Close, 24)
        self.atr = self.I(atr_func, self.data.High, self.data.Low, self.data.Close, 14)
        self.mom = self.I(lambda x: pd.Series(x).pct_change(8), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)

    def next(self):
        if len(self.data) < 50:
            return
        if self.position:
            return
        slope_ok = all(self.hma[-i] > self.hma[-i-1] for i in range(1, 6))
        if not slope_ok:
            return
        reclaim = self.data.Close[-1] > self.hma[-1]
        pullback = self.data.Low[-1] <= self.hma[-1] + 0.5 * self.atr[-1]
        mom_ok = self.mom[-1] > 0.03
        vol_ok = self.data.Volume[-1] > 1.5 * self.vol_avg[-1]
        if reclaim and pullback and mom_ok and vol_ok:
            entry_price = self.data.Close[-1]
            atr_val = self.atr[-1]
            stop_dist = 3.5 * atr_val
            stop_price = entry_price - stop_dist
            tp_dist = 5.5 * stop_dist
            tp_price = entry_price + tp_dist
            risk_frac = stop_dist / entry_price
            if risk_frac > 0:
                raw_size = 0.005 / risk_frac
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size, sl=stop_price, tp=tp_price)
                    print("HullReentry: Entry signal detected")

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

    bt = Backtest(data, HullReentry, cash=1_000_000, commission=0.002)
    stats = bt.run()

    # CRITICAL: Print full stats for Moon Dev's parser!
    print("\n" + "="*80)
    print("BACKTEST STATISTICS (Moon Dev's Format)")
    print("="*80)
    print(stats)
    print("="*80 + "\n")

    # THEN: Run multi-data testing on all data files in the data directory
    data_dir = 'C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data'
    csv_files = [f for f in os.listdir(data_dir) if f.endswith('.csv')]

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

            bt_test = Backtest(test_data, HullReentry, cash=1_000_000, commission=0.002)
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
        results_df.to_csv(f'results/HullReentry.csv', index=False)
        print(f"\nMulti-data testing complete! Results saved in ./results/ folder")
        print(f"Tested on {len(results)} different data sources")
    else:
        print("\nNo results generated - check for errors above")