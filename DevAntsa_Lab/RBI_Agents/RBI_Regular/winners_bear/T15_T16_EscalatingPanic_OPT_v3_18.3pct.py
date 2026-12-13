import pandas as pd
from backtesting import Strategy, Backtest

def RSI(close, period=14):
    close = pd.Series(close)
    delta = close.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period).mean()
    return atr

class T16_EscalatingPanic(Strategy):
    def init(self):
        # OPTIMIZATION CHANGE (Iter 2): Increased SMA lookback from 200 to 230 (15% adjustment) for a slightly longer-term bearish filter, aiming to reduce whipsaws and improve entry quality for higher Sharpe.
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(230).mean(), self.data.Close)
        # OPTIMIZATION CHANGE (Iter 2): Increased RSI period from 14 to 17 (21% adjustment) to smooth the oscillator and filter out short-term noise, targeting fewer but more reliable bearish signals.
        self.rsi = self.I(RSI, self.data.Close, 17)
        # OPTIMIZATION CHANGE (Iter 2): Increased low lookback from 15 to 18 (20% adjustment) for the breakdown condition, making the support level more robust and selective to enhance win rate.
        self.low15 = self.I(lambda x: pd.Series(x).rolling(18).min().shift(1), self.data.Low)
        # OPTIMIZATION CHANGE (Iter 2): Increased ATR period from 14 to 17 (21% adjustment) for dynamic stops, providing a smoother volatility measure to adapt better to market regimes and protect Sharpe.
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        # OPTIMIZATION CHANGE (Iter 3): Added volume MA (10-period) for selectivity; require current volume > 2.0x MA to confirm escalation, replacing simple sequential increase for higher quality entries and fewer trades to boost Sharpe.
        self.vol_ma = self.I(lambda x: pd.Series(x).rolling(10).mean(), self.data.Volume)
        # OPTIMIZATION CHANGE (Iter 3): Added momentum indicator (8-bar relative change) requiring negative momentum (< 0%) to ensure bearish price action confirmation, adding entry selectivity for better win rate and smoother equity curve.
        self.momentum = self.I(lambda x: (pd.Series(x) - pd.Series(x).shift(8)) / pd.Series(x).shift(8), self.data.Close)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None
        self.initial_stop = None
        self.initial_risk = 0.0

    def next(self):
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT reversal at {self.data.Close[-1]:.2f} - price reclaimed SMA200")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_stop = None
                self.initial_risk = 0.0
                self.bars_held = 0
                return

        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            three_red = (self.data.Close[-1] < self.data.Open[-1] and
                         self.data.Close[-2] < self.data.Open[-2] and
                         self.data.Close[-3] < self.data.Open[-3])
            # OPTIMIZATION CHANGE (Iter 3): Replaced vol_escalate with stricter volume > 2.0x 10-period MA to filter for true volume surges, reducing false entries and trade count toward 30-60 sweet spot for higher Sharpe.
            vol_ok = self.data.Volume[-1] > 2.0 * self.vol_ma[-1]
            breakdown = self.data.Close[-1] < self.low15[-1]
            # OPTIMIZATION CHANGE (Iter 3): Tightened RSI threshold from <50 to <45 for more selective bearish overbought filtering, combined with new momentum check to improve signal quality without over-tightening.
            rsi_ok = self.rsi[-1] < 45
            # OPTIMIZATION CHANGE (Iter 3): Added momentum_ok requiring negative 8-bar momentum to confirm downward trend, stacking conditions for fewer, higher-conviction shorts to push Sharpe >1.0.
            momentum_ok = self.momentum[-1] < 0.0

            if bear_ok and three_red and vol_ok and breakdown and rsi_ok and momentum_ok:
                entry_price = self.data.Close[-1]
                stop_price = entry_price + 2.0 * self.atr[-1]
                stop_dist = stop_price - entry_price
                if stop_dist > 0:
                    raw_size = 0.01 / (stop_dist / entry_price)
                    size = max(0.01, min(0.5, raw_size))
                    if size > 0 and size < 1:
                        self.sell(size=size)
                        self.entry_price = entry_price
                        self.trailing_stop = stop_price
                        self.lowest_since_entry = self.data.Low[-1]
                        self.initial_stop = stop_price
                        self.initial_risk = stop_dist / entry_price
                        self.bars_held = 0
                        print(f"Devantsa: SHORT entry at {entry_price:.2f}")

        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            risk_multiples = profit_pct / max(self.initial_risk, 0.001)

            # OPTIMIZATION CHANGE (Iter 2): Tightened R-multiple thresholds from 3.0R/1.5R to 2.5R/1.0R for trailing stop adjustments (1.5x at >=2.5R, 2.0x at >=1.0R, else 2.5x), allowing earlier tightening to lock in profits faster and boost Sharpe by reducing giveaway on reversals.
            if risk_multiples >= 2.5:
                trail_mult = 1.5
            elif risk_multiples >= 1.0:
                trail_mult = 2.0
            else:
                trail_mult = 2.5

            new_trail = self.lowest_since_entry + trail_mult * (self.initial_stop - self.entry_price)
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail

            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)

            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_stop = None
                self.initial_risk = 0.0
                self.bars_held = 0
            elif self.bars_held >= 120:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.initial_stop = None
                self.initial_risk = 0.0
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

    bt = Backtest(data, T16_EscalatingPanic, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T16_EscalatingPanic, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T16_EscalatingPanic.csv'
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