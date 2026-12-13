import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest
import os
import sys
import math

def heikin_ashi_bullish(o, h, l, c):
    o = pd.Series(o)
    h = pd.Series(h)
    l = pd.Series(l)
    c = pd.Series(c)
    ha_close = (o + h + l + c) / 4
    ha_open = pd.Series(index=o.index, dtype=float)
    if len(o) > 0:
        ha_open.iloc[0] = (o.iloc[0] + c.iloc[0]) / 2
    for i in range(1, len(o)):
        ha_open.iloc[i] = (ha_open.iloc[i-1] + ha_close.iloc[i-1]) / 2
    bullish = (ha_close > ha_open).astype(float)
    return bullish.values

def get_adx_di(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    delta_high = high.diff()
    delta_low = low.diff()
    plus_dm = np.where((delta_high > -delta_low) & (delta_high > 0), delta_high, 0.0)
    minus_dm = np.where((-delta_low > delta_high) & (-delta_low > 0), -delta_low, 0.0)
    plus_dm = pd.Series(plus_dm)
    minus_dm = pd.Series(minus_dm)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    alpha = 1 / period
    tr_smooth = tr.ewm(alpha=alpha, adjust=False).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=alpha, adjust=False).mean() / tr_smooth)
    minus_di = 100 * (minus_dm.ewm(alpha=alpha, adjust=False).mean() / tr_smooth)
    dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
    adx = dx.ewm(alpha=alpha, adjust=False).mean()
    return adx.values, plus_di.values, minus_di.values

class T07_HeikinContinuation(Strategy):
    MAX_UNITS = 2

    def init(self):
        self.ha_bull = self.I(heikin_ashi_bullish, self.data.Open, self.data.High, self.data.Low, self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.adx, self.plus_di, self.minus_di = self.I(get_adx_di, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        # OPTIMIZATION CHANGE 1 (Iteration 2): Added volume filter to reduce churning on high-volume assets like SOL
        self.avg_vol = self.I(lambda v: pd.Series(v).rolling(20).mean(), self.data.Volume)
        # OPTIMIZATION CHANGE 2 (Iteration 2): Added stacked EMA filter (EMA20 > EMA50) for stricter trend confirmation, reduces false entries and trade count
        self.ema20 = self.I(lambda x: pd.Series(x).ewm(span=20).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        # OPTIMIZATION CHANGE 1 (Iteration 3): Added Donchian low (20-period) for signal exit on break below channel low (B14 inspired)
        self.don_low = self.I(lambda l: pd.Series(l).rolling(20).min(), self.data.Low)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        self.consecutive_bull = 0
        self.consecutive_bear = 0

    def next(self):
        current_ha_bull = self.ha_bull[-1] == 1.0
        if current_ha_bull:
            self.consecutive_bull += 1
            self.consecutive_bear = 0
        else:
            self.consecutive_bull = 0
            self.consecutive_bear += 1

        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # PYRAMID ENTRY
        can_enter = self.units < self.MAX_UNITS
        if self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False
            min_consec = 7  # OPTIMIZATION CHANGE 3 (Iteration 2): Tightened min_consec for pyramid (from 6) to increase selectivity, reduce trade count
        else:
            min_consec = 5  # OPTIMIZATION CHANGE 4 (Iteration 2): Tightened min_consec for initial entry (from 4) to reduce churning, especially on SOL

        trend_ok = self.data.Close[-1] > self.sma200[-1]
        # OPTIMIZATION CHANGE 2 (continued): Added EMA stack filter
        ema_stack_ok = self.ema20[-1] > self.ema50[-1]
        strength_ok = self.adx[-1] > 25  # OPTIMIZATION CHANGE 5 (Iteration 2): Increased ADX threshold (from 20) for stronger trends only, reduces entries below 400 trades
        # OPTIMIZATION CHANGE 1 (continued): Added volume filter
        vol_ok = self.data.Volume[-1] > 1.5 * self.avg_vol[-1] if self.avg_vol[-1] is not None else True
        consec_ok = self.consecutive_bull >= min_consec

        if can_enter and trend_ok and ema_stack_ok and strength_ok and vol_ok and consec_ok:
            entry_price = self.data.Close[-1]
            stop_dist = 2.0 * atr  # OPTIMIZATION CHANGE 6 (Iteration 2 Focus): Tightened initial stop from 2.5x to 2.0x ATR for better risk control and higher Sharpe
            raw_size = 0.007 / (stop_dist / entry_price)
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

        # SIGNAL EXITS
        if self.position and self.entry_price:
            # OPTIMIZATION CHANGE 2 (Iteration 3): Added DI spread calculation and exit condition |DI+ - DI-| < 5 (B14 inspired, improves early exit on weakening directional momentum)
            di_spread = abs(self.plus_di[-1] - self.minus_di[-1]) if not np.isnan(self.plus_di[-1]) and not np.isnan(self.minus_di[-1]) else 100
            # OPTIMIZATION CHANGE 3 (Iteration 3): Tightened consecutive_bear exit to >=3 (from 2) to avoid premature exits on minor HA bear candles, hold through noise
            # OPTIMIZATION CHANGE 1 (Iteration 3 continued): Added Donchian low break for exit
            don_break = self.data.Close[-1] < self.don_low[-1] if not np.isnan(self.don_low[-1]) else False
            signal_exit = (self.consecutive_bear >= 3) or (self.adx[-1] < 18) or (di_spread < 5) or don_break
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        # EXIT - adaptive trailing stop management
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 2.0 * atr / self.entry_price  # OPTIMIZATION CHANGE 6 (continued): Updated to match new 2.0x initial stop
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
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
            elif self.bars_held >= 150:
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
    data = pd.read_csv('C:\\Users\\anton\\MoneyGlich\\moon-dev-ai-agents\\DevAntsa_Lab\\RBI_Agents\\RBI_FullData\\rbi_full_data\\BTC-USD-4h.csv')
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, T07_HeikinContinuation, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T07_HeikinContinuation, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T07_HeikinContinuation.csv'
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