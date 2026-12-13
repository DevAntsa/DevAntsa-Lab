import pandas as pd
from backtesting import Strategy, Backtest

def RSI(close, period=14):
    close = pd.Series(close)
    delta = close.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

class T10EscalatingPanic(Strategy):
    SMA230_PERIOD = 276  # Increased by ~20% from 230 for smoother trend detection
    SMA200_PERIOD = 240  # Increased by 20% from 200
    EMA20_PERIOD = 24    # Increased by 20% from 20
    EMA50_PERIOD = 60    # Increased by 20% from 50
    RSI_PERIOD = 17      # Increased by ~21% from 14
    MOMENTUM_PERIOD = 10 # Increased by 25% from 8
    VOL_AVG_PERIOD = 24  # Increased by 20% from 20
    ATR_PERIOD = 17      # Increased by ~21% from 14
    VOLUME_MULTIPLIER = 2.5  # Increased by 25% to tighten volume spike filter, reducing trade count
    RSI_OVERSOLD = 42
    RSI_REBOUND = 52
    INITIAL_STOP_MULT = 2.0
    MAX_HOLD_BARS = 10
    RISK_PER_TRADE = 0.01
    EMA_PROFIT_BUFFER = 1.005

    def init(self):
        self.sma230 = self.I(lambda x: pd.Series(x).rolling(self.SMA230_PERIOD).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(self.SMA200_PERIOD).mean(), self.data.Close)
        self.ema20 = self.I(lambda x: pd.Series(x).ewm(span=self.EMA20_PERIOD).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=self.EMA50_PERIOD).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.momentum = self.I(lambda x: pd.Series(x) - pd.Series(x).shift(self.MOMENTUM_PERIOD), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(self.VOL_AVG_PERIOD).mean(), self.data.Volume)
        high = self.data.High
        low = self.data.Low
        close = self.data.Close
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h) - pd.Series(l),
                       abs(pd.Series(h) - pd.Series(c).shift(1)),
                       abs(pd.Series(l) - pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(self.ATR_PERIOD).mean(), high, low, close)

        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None
        self.initial_risk = None

    def next(self):
        if self.atr[-1] is None or pd.isna(self.atr[-1]) or self.atr[-1] <= 0:
            return

        # REVERSAL EXITS (multi-exit system - check first)
        if self.position and self.entry_price:
            close_price = self.data.Close[-1]
            ema50_price = self.ema50[-1]
            rsi_val = self.rsi[-1]
            sma200_val = self.sma200[-1]

            reversal_trigger = (
                close_price > sma200_val or
                close_price > ema50_price * self.EMA_PROFIT_BUFFER or
                rsi_val > self.RSI_REBOUND
            )

            if reversal_trigger:
                self.position.close()
                print(f"Devantsa: EXIT reversal at {close_price:.2f}")
                self._reset_trade()
                return

        # ENTRY LOGIC (single entry, no pyramiding)
        if not self.position:
            close_price = self.data.Close[-1]
            sma230_val = self.sma230[-1]
            ema20_val = self.ema20[-1]
            ema50_val = self.ema50[-1]
            rsi_val = self.rsi[-1]
            momentum_val = self.momentum[-1]
            vol_current = self.data.Volume[-1]
            vol_avg_val = self.vol_avg[-1]

            # Consecutive 3 red candles
            red_candle_1 = close_price < self.data.Open[-1]
            red_candle_2 = self.data.Close[-2] < self.data.Open[-2]
            red_candle_3 = self.data.Close[-3] < self.data.Open[-3]
            consecutive_red = red_candle_1 and red_candle_2 and red_candle_3

            # All entry conditions
            bear_ok = close_price < sma230_val
            volume_spike = vol_current > self.VOLUME_MULTIPLIER * vol_avg_val
            rsi_oversold = rsi_val < self.RSI_OVERSOLD
            momentum_down = momentum_val < 0
            ema_alignment = ema20_val < ema50_val

            if (bear_ok and consecutive_red and volume_spike and rsi_oversold and
                momentum_down and ema_alignment):

                atr_val = self.atr[-1]
                stop_dist = self.INITIAL_STOP_MULT * atr_val
                raw_size = self.RISK_PER_TRADE / (stop_dist / close_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = close_price
                    self.trailing_stop = close_price + stop_dist  # Initial stop above
                    self.lowest_since_entry = self.data.Low[-1]
                    self.initial_risk = stop_dist
                    self.bars_held = 0
                    print(f"Devantsa: SHORT entry at {close_price:.2f}")

        # TRAILING STOP LOGIC (if in position)
        if self.position and self.entry_price:
            self.bars_held += 1
            current_low = self.data.Low[-1]
            current_close = self.data.Close[-1]
            atr_val = self.atr[-1]

            # Update lowest since entry
            if current_low < self.lowest_since_entry:
                self.lowest_since_entry = current_low

            # Profit calculation for break-even and adaptive trailing
            profit_dist = self.entry_price - current_close
            profit_pct = profit_dist / self.entry_price
            initial_risk_pct = self.initial_risk / self.entry_price
            risk_multiples = profit_pct / initial_risk_pct if initial_risk_pct > 0 else 0

            # Break-even at +1R (tightened threshold)
            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)

            # Adaptive trailing multiplier based on R-multiples (tightened: 2.5R threshold for further tightening)
            if risk_multiples >= 2.5:
                trail_mult = 1.5
            elif risk_multiples >= 1.0:
                trail_mult = 2.0
            else:
                trail_mult = 2.5

            # Dynamic trail: use current close + trail_mult x ATR, but trail from lowest
            potential_trail = current_close + trail_mult * atr_val
            if potential_trail < self.trailing_stop:
                self.trailing_stop = potential_trail

            # Also ensure trailed from lowest
            lowest_trail = self.lowest_since_entry + trail_mult * atr_val
            self.trailing_stop = min(self.trailing_stop, lowest_trail)

            # Exit on trail hit (high breaches stop)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {current_close:.2f}, held {self.bars_held} bars")
                self._reset_trade()
                return

            # Max hold exit
            if self.bars_held >= self.MAX_HOLD_BARS:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {current_close:.2f}")
                self._reset_trade()

    def _reset_trade(self):
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None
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

    bt = Backtest(data, T10EscalatingPanic, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T10EscalatingPanic, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T10_EscalatingPanic.csv'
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