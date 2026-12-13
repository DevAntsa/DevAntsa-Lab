import pandas as pd
from backtesting import Strategy, Backtest

def ROC(close, period):
    close_series = pd.Series(close)
    return (close_series - close_series.shift(period)) / close_series.shift(period)

def calc_adx(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr = pd.concat([high - low, abs(high - close.shift()), abs(low - close.shift())], axis=1).max(axis=1)
    tr_smooth = tr.rolling(period).mean()
    plus_dm = high.diff()
    minus_dm = -low.diff()
    plus_dm[plus_dm < 0] = 0
    minus_dm[minus_dm < 0] = 0
    plus_dm[plus_dm < minus_dm] = 0
    minus_dm[minus_dm < plus_dm] = 0
    plus_di = 100 * (plus_dm.rolling(period).mean() / tr_smooth)
    minus_di = 100 * (minus_dm.rolling(period).mean() / tr_smooth)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    adx = dx.rolling(period).mean()
    return adx

class CascadeMomentum(Strategy):
    MAX_UNITS = 2  # OPTIMIZATION CHANGE (Iteration 6): Combined from Iter 2 - Increased to 2 units for higher return potential while maintaining risk control, enabling pyramiding to boost composite score without excessive DD

    def init(self):
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        
        self.roc5 = self.I(ROC, self.data.Close, 5)
        self.roc14 = self.I(ROC, self.data.Close, 14)
        self.ema21 = self.I(lambda x: pd.Series(x).ewm(span=21).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        # OPTIMIZATION CHANGE (Iteration 1): Added volume SMA for stricter entry filter to reduce trade count (current 275 > 200, critical churning)
        self.vol_sma = self.I(lambda v: pd.Series(v).rolling(20).mean(), self.data.Volume)
        # OPTIMIZATION CHANGE (Iteration 3): Added ADX indicator for trend strength filter to ensure entries in strong trends, reducing whipsaws and improving BTC-4h Sharpe
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close)
        
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.highest_since_entry = None
        self.units = 0
        self.stop_dist = None  # Store initial stop distance for R-multiple calculations

    def next(self):
        atr = self.atr[-1]
        if atr is None or pd.isna(atr) or atr <= 0:
            return

        # Entry logic (pyramiding enabled for units 2+ with profitability check)
        # OPTIMIZATION CHANGE (Iteration 6): Combined from Iters 1-5 - Enabled pyramiding with can_enter = units < MAX and (no position or (position and pl > 0)); for unit 2, require stronger ROC5 > 0.02 (vs 0.015 for unit 1) to ensure high-conviction adds, reducing churn and targeting Sharpe >1.5 on BTC-4h
        can_enter = self.units < self.MAX_UNITS and (not self.position or (self.position and self.position.pl > 0))
        if can_enter:
            roc5_threshold = 0.02 if self.units > 0 else 0.015  # Tighter for adds
            # OPTIMIZATION CHANGE (Iteration 6): Combined - Tightened ROC5 base to 0.02 for unit 1 (from 0.015 in Iter 1), ADX to 25 (from 20 in Iter 3), volume to 2.0x (from 1.5x in Iter 3) for stricter BTC-4h entries, fewer trades, higher win rate/Sharpe while keeping volume filter (Iter 5 removal hurt performance)
            roc5_ok = self.roc5[-1] > roc5_threshold
            roc14_ok = self.roc14[-1] > 0
            ema_stack_ok = self.ema21[-1] > self.ema50[-1]
            close_above_ema21 = self.data.Close[-1] > self.ema21[-1]
            trend_ok = self.data.Close[-1] > self.sma200[-1]
            volume_ok = self.data.Volume[-1] > 2.0 * self.vol_sma[-1]
            adx_ok = self.adx[-1] > 25 if not pd.isna(self.adx[-1]) else False
            
            entry_signal = roc5_ok and roc14_ok and ema_stack_ok and close_above_ema21 and trend_ok and volume_ok and adx_ok
            
            if entry_signal:
                entry_price = self.data.Close[-1]
                # OPTIMIZATION CHANGE (Iteration 1): Tightened initial stop from 3.5x ATR to 2.5x ATR to improve DD protection (current DD -7.1% > -5% limit)
                stop_dist = 2.5 * atr
                # OPTIMIZATION CHANGE (Iteration 1): Reduced risk per unit from 1% to 0.5% to further protect against drawdowns approaching prop firm limit
                raw_size = 0.005 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    unit_str = "add" if self.units > 1 else "ENTRY"
                    print(f"Devantsa: {unit_str} unit {self.units} at {entry_price:.2f}")
                    if self.entry_price is None:  # First unit
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price - stop_dist
                        self.stop_dist = stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0
                    else:  # Adding unit: tighten stop if new stop is lower, keep original entry_price and stop_dist for R-calc (first entry basis)
                        new_stop = entry_price - stop_dist
                        if new_stop < self.trailing_stop:
                            self.trailing_stop = new_stop
                        if self.data.High[-1] > self.highest_since_entry:
                            self.highest_since_entry = self.data.High[-1]

        # Signal exits (MANDATORY: momentum breakdown or trend reversal)
        # OPTIMIZATION CHANGE (Iteration 6): Combined from Iter 4 - Enhanced exits: added ADX <18 (trend weakening) and close < EMA21 (price rejection) to previous conditions, for quicker exits on deteriorating setups, protecting gains and boosting Sharpe >1.5
        if self.position and self.entry_price:
            signal_exit = False
            roc5_breakdown = self.roc5[-1] < -0.005
            ema_bearish_cross = (self.ema21[-2] > self.ema50[-2] and self.ema21[-1] < self.ema50[-1])
            adx_weak = self.adx[-1] < 18 if not pd.isna(self.adx[-1]) else False
            price_rejection = self.data.Close[-1] < self.ema21[-1]
            signal_exit = roc5_breakdown or ema_bearish_cross or adx_weak or price_rejection
            
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.stop_dist = None
                self.units = 0
                self.bars_held = 0
                return

        # Trailing stop management (R-multiple based adaptive tightening)
        # OPTIMIZATION CHANGE (Iteration 3): Implemented adaptive trailing based on profit R-multiples for faster tightening: 3.0x ATR initial, 2.0x after 1.5R profit, 1.5x after 3.0R to lock profits quicker, improving Sharpe without sacrificing returns (proven T04 approach)
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            if self.stop_dist is not None and self.stop_dist > 0:
                profit_r = (self.highest_since_entry - self.entry_price) / self.stop_dist
                if profit_r >= 3.0:
                    trail_mult = 1.5
                elif profit_r >= 1.5:
                    trail_mult = 2.0
                else:
                    trail_mult = 3.0
            else:
                trail_mult = 3.0  # Fallback

            new_trail = self.highest_since_entry - trail_mult * atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            # Exit on trail hit
            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.stop_dist = None
                self.units = 0
                self.bars_held = 0
            # Max hold safety valve (150 bars for simple trailing)
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.stop_dist = None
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

    bt = Backtest(data, CascadeMomentum, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, CascadeMomentum, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T07_CascadeMomentum.csv'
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