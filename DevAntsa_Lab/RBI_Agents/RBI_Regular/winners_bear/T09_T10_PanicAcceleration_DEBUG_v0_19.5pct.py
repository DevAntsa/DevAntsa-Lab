import pandas as pd
from backtesting import Strategy, Backtest

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def ADX_DI(high, low, close, period=14):
    high, low, close = pd.Series(high), pd.Series(low), pd.Series(close)
    plus_dm = high.diff(); minus_dm = -low.diff()
    plus_dm[plus_dm < 0] = 0; minus_dm[minus_dm < 0] = 0
    plus_dm[plus_dm < minus_dm] = 0; minus_dm[minus_dm < plus_dm] = 0
    tr = pd.concat([high-low, abs(high-close.shift(1)), abs(low-close.shift(1))], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    plus_di = 100 * plus_dm.rolling(period).mean() / atr
    minus_di = 100 * minus_dm.rolling(period).mean() / atr
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    adx = dx.rolling(period).mean()
    return adx, plus_di, minus_di

class T10_PanicAcceleration(Strategy):
    MAX_UNITS = 1  # No pyramiding

    def init(self):
        self.sma230 = self.I(lambda x: pd.Series(x).rolling(230).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(10).mean(), self.data.Volume)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.mom = self.I(lambda x: pd.Series(x).pct_change(8), self.data.Close)
        self.ema20 = self.I(lambda x, n: pd.Series(x).ewm(span=n).mean(), self.data.Close, 20)
        self.ema50 = self.I(lambda x, n: pd.Series(x).ewm(span=n).mean(), self.data.Close, 50)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        self.roc10 = self.I(lambda x: pd.Series(x).pct_change(10), self.data.Close)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None
        self.units = 0
        self.initial_risk = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # REVERSAL EXIT: Close ALL units if bear thesis breaks (BEFORE entry logic)
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma230[-1]:
                self.position.close()
                print(f"Devantsa: EXIT reversal ({self.units} units) at {self.data.Close[-1]:.2f} - price reclaimed SMA230")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
                self.initial_risk = None
                return

        # SIMPLE SHORT ENTRY: no pyramid
        can_enter = self.units < self.MAX_UNITS and not self.position
        if can_enter:
            bear_ok = self.data.Close[-1] < self.sma230[-1]  # Condition 1: BEAR gate
            red1 = self.data.Close[-1] < self.data.Open[-1]
            red2 = self.data.Close[-2] < self.data.Open[-2]
            red3 = self.data.Close[-3] < self.data.Open[-3]
            consecutive_red = red1 and red2 and red3  # Condition 2: 3 consecutive red candles
            rsi_ok = self.rsi[-1] < 42  # Condition 4: Oversold momentum
            mom_down = self.mom[-1] < 0  # Condition 5: Downward acceleration
            ema_death = self.ema20[-1] < self.ema50[-1]  # Condition 6: EMA trend confirmation
            volume_ok = self.data.Volume[-1] > 2.0 * self.vol_avg[-1]  # Condition 3: volume (final)

            entry_signal = bear_ok and consecutive_red and volume_ok and rsi_ok and mom_down and ema_death
            if entry_signal:
                entry_price = self.data.Close[-1]
                stop_dist = 1.8 * atr
                raw_size = 0.012 / (stop_dist / entry_price)  # 1.2% risk per unit
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)  # SHORT entry!
                    self.units += 1
                    print(f"Devantsa: SHORT unit {self.units} at {entry_price:.2f}")
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist  # Trail ABOVE for shorts
                    self.lowest_since_entry = self.data.Low[-1]  # Track LOWEST
                    self.bars_held = 0
                    self.initial_risk = stop_dist / entry_price

        # EXIT - adaptive trailing stop management (REVERSED FOR SHORTS)
        if self.position and self.entry_price:
            self.bars_held += 1
            # Track LOWEST price since entry (not highest)
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            # Adaptive trail: tightens as profit grows (REVERSED for shorts)
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            risk_multiples = profit_pct / max(self.initial_risk, 0.001)

            # ROC-adaptive trail with 10-period lookback (at 1R+ only)
            roc_adaptive_mult = 2.0  # Default
            if risk_multiples >= 1.0:
                if hasattr(self, 'roc10') and self.roc10[-1] is not None and self.roc10[-11] is not None:
                    if self.roc10[-1] > self.roc10[-11]:  # ROC recovering (less negative) -> tighten
                        roc_adaptive_mult = 1.5
                    else:
                        roc_adaptive_mult = 2.0

            # Base adaptive trail
            if risk_multiples >= 2.5:
                trail_mult = 1.5
            elif risk_multiples >= 0.8:
                trail_mult = 1.5
            else:
                trail_mult = 2.0

            # Apply ROC-adaptive if at 1R+
            if risk_multiples >= 1.0:
                trail_mult = roc_adaptive_mult

            # Trail ABOVE price for shorts (DYNAMIC ATR)
            new_trail = self.lowest_since_entry + trail_mult * self.atr[-1]
            if new_trail < self.trailing_stop:  # LOWER is better for short trail
                self.trailing_stop = new_trail

            # BREAK-EVEN AT 1R: Once profitable by 1R, cap stop at entry price (zero risk)
            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)

            # Exit ALL units when price RISES above trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
                self.initial_risk = None
            # Max hold safety valve (150 bars)
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
                self.initial_risk = None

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

    bt = Backtest(data, T10_PanicAcceleration, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T10_PanicAcceleration, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T10_PanicAcceleration.csv'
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