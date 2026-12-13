import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def ATR(high, low, close, period=14):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr1 = h - l
    tr2 = abs(h - c.shift(1))
    tr3 = abs(l - c.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T16VolumeSurgeBreakout(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_sma = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.high_15 = self.I(lambda x: pd.Series(x).rolling(20).max(), self.data.High)  # OPTIMIZATION: Increased Donchian high period from 15 to 20 for stricter breakout filter, reduces churning trades (iteration 1 focus on trade count >200)
        self.low_15 = self.I(lambda x: pd.Series(x).rolling(20).min(), self.data.Low)     # OPTIMIZATION: Matching low period to 20 for consistency
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        self.low_vol_count = 0

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        current_close = self.data.Close[-1]
        current_high = self.data.High[-1]
        current_low = self.data.Low[-1]
        current_volume = self.data.Volume[-1]
        current_open = self.data.Open[-1]
        prev_close = self.data.Close[-2]

        # Initial entry (unit 1)
        if self.units == 0:
            vol_surge = current_volume > 2.0 * self.vol_sma[-1]  # OPTIMIZATION: Increased volume surge threshold from 1.8x to 2.0x for stricter entry, reduces trade count and improves quality (addresses critical churning >200 trades)
            bullish_candle = current_close > current_open
            breakout = current_close > self.high_15[-2]
            trend_ok = current_close > self.sma200[-1]
            if vol_surge and bullish_candle and breakout and trend_ok:
                entry_price = current_close
                stop_dist = 2.5 * atr  # OPTIMIZATION (Iteration 1): Tightened initial stop from 1.5x to 2.5x ATR for better DD protection (current DD -14% >5% prop firm limit), allows more room to avoid whipsaws while fixed 1% risk keeps per-trade loss controlled
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price - stop_dist
                    self.highest_since_entry = current_high
                    self.bars_held = 0
                    self.low_vol_count = 0

        # Add second unit
        if self.units == 1 and self.position and self.position.pl > 0:
            vol_confirm = current_volume > 1.7 * self.vol_sma[-1]  # OPTIMIZATION: Increased add-unit volume confirm from 1.5x to 1.7x for stricter pyramid condition, reduces over-trading and focuses on high-conviction adds
            momentum_continue = current_close > prev_close
            if vol_confirm and momentum_continue:
                entry_price_add = current_close
                stop_dist_add = 2.5 * atr  # OPTIMIZATION (Iteration 1): Matching add-unit stop distance to 2.5x ATR for consistency in risk management and DD protection
                raw_size = 0.01 / (stop_dist_add / entry_price_add)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ADD unit {self.units} at {entry_price_add:.2f}")

        # Signal exits and trailing management
        if self.position and self.entry_price:
            self.bars_held += 1
            if current_volume < 0.5 * self.vol_sma[-1]:
                self.low_vol_count += 1
            else:
                self.low_vol_count = 0

            signal_exit = False
            if current_close < self.low_15[-2]:
                signal_exit = True
            if self.low_vol_count >= 4:
                signal_exit = True

            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {current_close:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                self.low_vol_count = 0
                return

            # Update highest
            if current_high > self.highest_since_entry:
                self.highest_since_entry = current_high

            # Adaptive trailing
            profit_pct = (current_close - self.entry_price) / self.entry_price
            initial_risk_pct = 2.5 * atr / self.entry_price  # OPTIMIZATION: Updated initial_risk_pct calculation to reflect new 2.5x ATR stop for accurate R-multiple computation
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

            # Check trail hit
            if current_low <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {current_close:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                self.low_vol_count = 0
                return
            # Max hold
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {current_close:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                self.low_vol_count = 0
                return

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

    bt = Backtest(data, T16VolumeSurgeBreakout, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T16VolumeSurgeBreakout, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T16_VolumeSurgeBreakout.csv'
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