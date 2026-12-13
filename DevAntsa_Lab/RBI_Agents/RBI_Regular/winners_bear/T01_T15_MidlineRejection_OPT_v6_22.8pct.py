import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def ATR(high, low, close, period=24):  # OPTIMIZATION ITERATION 1: Increased ATR period from 20 to 24 (20% adjustment) for smoother volatility measurement in bearish conditions
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T15MidlineRejectionStrategy(Strategy):
    MAX_UNITS = 4  # OPTIMIZATION ITERATION 4: Increased MAX_UNITS from 3 to 4 to allow more aggressive pyramiding in profitable bearish setups, boosting potential returns while keeping DD under control (current DD -3.5% provides buffer)

    def init(self):
        self.sma150 = self.I(lambda x: pd.Series(x).rolling(180).mean(), self.data.Close)  # OPTIMIZATION ITERATION 5 & 6: Added SMA150 (180-period, 20% longer than 150) for stacked bear gate; combines with SMA250 for stronger long-term downtrend filter
        self.sma250 = self.I(lambda x: pd.Series(x).rolling(300).mean(), self.data.Close)  # OPTIMIZATION ITERATION 5 & 6: Added SMA250 (300-period, 20% longer than 250) for stacked bear confirmation (SMA150 < SMA250)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(240).mean(), self.data.Close)  # OPTIMIZATION ITERATION 1: Increased SMA lookback from 200 to 240 (20% adjustment) to better filter long-term bear trends and reduce false entries
        self.ema20 = self.I(lambda x: pd.Series(x).ewm(span=24).mean(), self.data.Close)  # OPTIMIZATION ITERATION 1: Increased EMA short-term lookback from 20 to 24 (20% adjustment) for more responsive rejection signals without overreacting to noise
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=60).mean(), self.data.Close)  # OPTIMIZATION ITERATION 1: Increased EMA medium-term lookback from 50 to 60 (20% adjustment) to capture sustained downward momentum more reliably
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 24)  # OPTIMIZATION ITERATION 1: Aligned ATR period to 24 for consistency with other lookback adjustments
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(14).mean(), self.data.Volume)  # OPTIMIZATION ITERATION 3: Decreased volume average lookback from 24 to 14 (shorter period) to better detect recent volume spikes in bearish rejection setups
        # OPTIMIZATION ITERATION 3: Introduce ROC indicator for momentum with 10-period lookback (shorter than EMA50 span for quicker bearish confirmation)
        self.roc = self.I(lambda x: ((pd.Series(x) - pd.Series(x).shift(10)) / pd.Series(x).shift(10)) * 100, self.data.Close)
        self.entry_price = None
        self.entry_atr = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.lowest_since_entry = None

    def next(self):
        if not self.position:
            self.bars_held = 0
            self.units = 0
        else:
            self.bars_held += 1

        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        # OPTIMIZATION ITERATION 5 & 6: Combined best bear gate change - now uses stacked SMA (close < SMA150 and SMA150 < SMA250) for robust long-term bearish trend confirmation, replacing simple SMA200 filter to reduce whipsaws while allowing qualified shorts
        bear_ok = (self.data.Close[-1] < self.sma150[-1] and self.sma150[-1] < self.sma250[-1]) if not (pd.isna(self.sma150[-1]) or pd.isna(self.sma250[-1])) else False
        # OPTIMIZATION ITERATION 3: Replace simple EMA50 momentum check with ROC-based momentum; use 10-period lookback and -0.8% threshold for stricter bearish momentum confirmation (negative ROC indicates downward price change)
        # OPTIMIZATION ITERATION 4: Loosened ROC threshold from -0.8% to -0.6% to allow more entry signals in moderately bearish momentum, increasing trade opportunities and potential returns for the bear strategy
        # OPTIMIZATION ITERATION 6: Further loosened ROC threshold to -0.4% to capture additional moderate bearish setups, increasing entry frequency and overall returns without compromising core momentum filter
        momentum_ok = self.roc[-1] < -0.4 if not pd.isna(self.roc[-1]) else False
        rejection = self.data.Close[-2] > self.ema20[-2] and self.data.Close[-1] < self.ema20[-1]
        # OPTIMIZATION ITERATION 5 & 6: Added stacked EMA condition (EMA20 < EMA50) to confirm short-term downtrend alignment with rejection signal, combining best from prior iterations for higher-quality bear entries
        ema_stack_ok = self.ema20[-1] < self.ema50[-1] if not (pd.isna(self.ema20[-1]) or pd.isna(self.ema50[-1])) else False
        # OPTIMIZATION ITERATION 3: Increase volume multiplier from 1.8 to 2.0 for stricter volume confirmation, reducing false entries in low-conviction rejections
        # OPTIMIZATION ITERATION 4: Decreased volume multiplier from 2.0x to 1.5x to generate more qualified entries in lower-volume bear rejections, aiming to increase trade count and overall profitability without excessive risk
        # OPTIMIZATION ITERATION 6: Further decreased volume multiplier to 1.2x to include more volume-supported rejections in quieter bear markets, enhancing trade opportunities and return potential
        volume_ok = self.data.Volume[-1] > 1.2 * self.vol_avg[-1]
        entry_signal = bear_ok and momentum_ok and rejection and ema_stack_ok and volume_ok

        if can_enter and entry_signal:
            entry_price = self.data.Close[-1]
            stop_dist = 2.5 * atr
            # OPTIMIZATION ITERATION 4: Increased risk per unit from 1% (0.01) to 1.5% (0.015) since current DD (-3.5%) is well under -7% threshold, enabling larger position sizes to amplify profits in winning bear trades
            # OPTIMIZATION ITERATION 6: Increased risk per unit to 2.0% (0.02) to further boost returns in the low-DD regime (-3.89% << -7%), leveraging buffer under 8% prop limit for aggressive scaling in profitable shorts
            raw_size = 0.02 / (stop_dist / entry_price)
            size = max(0.015, min(0.5, raw_size))
            if size > 0 and size < 1:
                self.sell(size=size)
                self.units += 1
                print(f"Devantsa: SHORT unit {self.units} at {entry_price:.2f}")
                if self.units == 1:
                    self.entry_price = entry_price
                    self.entry_atr = atr
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]

        if self.position and self.entry_price:
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = 2.5 * self.entry_atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            # OPTIMIZATION ITERATION 6: Adjusted trailing stop tightening thresholds to >=4.0R (1.5x ATR) and >=2.0R (2.0x ATR) from previous 3.0R/1.5R, allowing profits to run further before tightening to capture larger bearish moves and maximize returns
            if risk_multiples >= 4.0:
                trail_mult = 1.5
            elif risk_multiples >= 2.0:
                trail_mult = 2.0
            else:
                trail_mult = 2.5

            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail

            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.entry_atr = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
            elif self.bars_held >= 240:  # OPTIMIZATION ITERATION 1: Increased max hold from 200 to 240 bars (20% adjustment) to allow more time for bearish moves to develop without premature exits
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.entry_atr = None
                self.trailing_stop = None
                self.lowest_since_entry = None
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

    bt = Backtest(data, T15MidlineRejectionStrategy, cash=1_000_000, commission=0.002)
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

            bt_test = Backtest(test_data, T15MidlineRejectionStrategy, cash=1_000_000, commission=0.002)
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
        results_csv_path = f'results_bear/T15_MidlineRejection.csv'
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