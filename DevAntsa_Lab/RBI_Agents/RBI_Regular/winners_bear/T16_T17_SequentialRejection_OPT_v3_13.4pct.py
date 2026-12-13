import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def ATR(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

class T17_SequentialRejection(Strategy):
    def init(self):
        # OPTIMIZATION CHANGE for Iteration 2: Increased SMA lookback from 200 to 240 (20% longer) to better capture sustained bear trends and reduce false entries in choppy markets, aiming for smoother equity curve.
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(240).mean(), self.data.Close)
        # OPTIMIZATION CHANGE for Iteration 2: Increased EMA lookback from 50 to 60 (20% longer) to filter out short-term noise in rejection signals, improving entry quality and Sharpe.
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=60).mean(), self.data.Close)
        # OPTIMIZATION CHANGE for Iteration 2: Increased ROC lookback from 10 to 12 (20% longer) for a more robust momentum measure, reducing sensitivity to minor fluctuations and enhancing win rate stability.
        self.roc10 = self.I(lambda x: (pd.Series(x) / pd.Series(x).shift(12) - 1) * 100, self.data.Close)
        # OPTIMIZATION CHANGE for Iteration 2: Increased ATR period from 14 to 17 (≈21% longer) to base stops and trails on slightly smoother volatility, supporting tighter risk management without excessive whipsaws.
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        # OPTIMIZATION CHANGE for Iteration 2: Increased volume average lookback from 20 to 24 (20% longer) for more reliable volume surge detection, filtering low-conviction moves to boost trade quality.
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)
        
        self.entry_price = None
        self.trailing_stop = None
        self.lowest_since_entry = None
        self.bars_held = 0

    def next(self):
        if len(self.data) < 240:  # Updated to match new SMA length
            return
        
        atr_val = self.atr[-1]
        if pd.isna(atr_val) or atr_val <= 0:
            return
        
        # REVERSAL EXIT: Close if price reclaims SMA200
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT reversal SMA200 at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                return
        
        # Strategy-specific reversal exits
        if self.position and self.entry_price and len(self.data) >= 3:
            # Inverse Path A: 3 consecutive green bars with increasing bodies and volumes
            green1 = self.data.Close[-3] > self.data.Open[-3]
            green2 = self.data.Close[-2] > self.data.Open[-2]
            green3 = self.data.Close[-1] > self.data.Open[-1]
            body1 = abs(self.data.Close[-3] - self.data.Open[-3])
            body2 = abs(self.data.Close[-2] - self.data.Open[-2])
            body3 = abs(self.data.Close[-1] - self.data.Open[-1])
            vol1 = self.data.Volume[-3]
            vol2 = self.data.Volume[-2]
            vol3 = self.data.Volume[-1]
            inv_pathA = green1 and green2 and green3 and (body3 > body2 > body1) and (vol3 > vol2 > vol1)
            
            # Inverse Path B: Cross above EMA50 and ROC > 1%
            inv_pathB = (self.data.Close[-1] > self.ema50[-1] and self.data.Close[-2] <= self.ema50[-2]) and (self.roc10[-1] > 1)
            
            if inv_pathA or inv_pathB:
                self.position.close()
                print(f"Devantsa: EXIT reversal signal at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.bars_held = 0
                return
        
        # Entry logic (simple, no pyramid)
        if not self.position and len(self.data) >= 3:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            
            # Path A: 3 consecutive red bars with increasing bodies and volumes
            red1 = self.data.Close[-3] < self.data.Open[-3]
            red2 = self.data.Close[-2] < self.data.Open[-2]
            red3 = self.data.Close[-1] < self.data.Open[-1]
            body1 = abs(self.data.Close[-3] - self.data.Open[-3])
            body2 = abs(self.data.Close[-2] - self.data.Open[-2])
            body3 = abs(self.data.Close[-1] - self.data.Open[-1])
            vol1 = self.data.Volume[-3]
            vol2 = self.data.Volume[-2]
            vol3 = self.data.Volume[-1]
            # OPTIMIZATION CHANGE for Iteration 3: Increased Path A volume confirmation threshold to 2.0x average (from 1.5x) to add entry selectivity, focusing on stronger volume conviction for higher quality trades and smoother equity curve.
            vol_confirm = vol3 > 2.0 * self.vol_avg[-1]
            # OPTIMIZATION CHANGE for Iteration 3: Added bearish momentum threshold (ROC < -1.5%) to Path A to ensure consistent downward pressure, reducing entries in low-momentum environments and improving overall trade selectivity.
            roc_confirm = self.roc10[-1] < -1.5
            pathA = red1 and red2 and red3 and (body3 > body2 > body1) and (vol3 > vol2 > vol1) and vol_confirm and roc_confirm
            
            # Path B: Close < EMA50, recent above in last 3 bars, ROC < -1%, volume surge
            below_ema = self.data.Close[-1] < self.ema50[-1]
            # OPTIMIZATION CHANGE for Iteration 3: Replaced broad 'recent_above' with strict recent cross condition (Close[-2] >= EMA[-2] and Close[-1] < EMA[-1]) to enhance entry selectivity, capturing only fresh breakdowns for higher quality shorts and fewer trades.
            recent_cross = self.data.Close[-2] >= self.ema50[-2]
            # OPTIMIZATION CHANGE 2: Tightened ROC threshold to -1.5% for stronger bearish momentum, aiming for higher quality shorts
            roc_ok = self.roc10[-1] < -1.5
            # OPTIMIZATION CHANGE 3: Increased volume surge threshold to 2.0x average to filter for more significant volume, reducing trade frequency toward 30-60 sweet spot
            vol_surge = self.data.Volume[-1] > 2.0 * self.vol_avg[-1]
            pathB = below_ema and recent_cross and roc_ok and vol_surge
            
            if bear_ok and (pathA or pathB):
                entry_price = self.data.Close[-1]
                # OPTIMIZATION CHANGE 1 (part 2): Tightened initial stop to 2.0x ATR (from 2.5x) for Iteration 1 focus on smoother equity curve and protecting Sharpe >0.6
                stop_dist = 2.0 * atr_val
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
                    path_name = "Sequential" if pathA else "Rejection"
                    print(f"Devantsa: SHORT entry ({path_name}) at {entry_price:.2f}")
                    return
        
        # Trailing stop management (simple, no pyramid)
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]
            
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            # OPTIMIZATION CHANGE 1 (part 3): Updated initial_risk_pct to match tightened 2.0x ATR stop
            initial_risk_pct = 2.0 * atr_val / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)
            
            # OPTIMIZATION CHANGE for Iteration 2: Tightened R-multiple thresholds for trailing stops - now >=2.0R uses 1.5x ATR (was >=3.0R), >=1.0R uses 2.0x ATR (was >=1.5R), else 2.5x. This locks in profits earlier for better Sharpe without sacrificing too many winners.
            if risk_multiples >= 2.0:
                trail_mult = 1.5
            elif risk_multiples >= 1.0:
                trail_mult = 2.0
            else:
                trail_mult = 2.5
            
            new_trail = self.lowest_since_entry + trail_mult * atr_val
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
                self.bars_held = 0
                return
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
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

    bt = Backtest(data, T17_SequentialRejection, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T17_SequentialRejection, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T17_SequentialRejection.csv'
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