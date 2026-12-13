import pandas as pd
import numpy as np
from backtesting import Strategy

def ADX(high, low, close, period=14):
    high = pd.Series(high)
    low = pd.Series(low)
    close = pd.Series(close)
    
    up_move = high - high.shift(1)
    down_move = low.shift(1) - low
    
    condition_plus = (up_move > down_move) & (up_move > 0)
    condition_minus = (down_move > up_move) & (down_move > 0)
    
    plus_dm = pd.Series(0.0, index=high.index)
    plus_dm.loc[condition_plus] = up_move.loc[condition_plus]
    
    minus_dm = pd.Series(0.0, index=high.index)
    minus_dm.loc[condition_minus] = down_move.loc[condition_minus]
    
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    alpha = 1.0 / period
    tr_smooth = tr.ewm(alpha=alpha, adjust=False).mean()
    plus_smooth = plus_dm.ewm(alpha=alpha, adjust=False).mean()
    minus_smooth = minus_dm.ewm(alpha=alpha, adjust=False).mean()
    
    tr_smooth_safe = pd.Series(np.maximum(tr_smooth.values, 1e-9), index=tr_smooth.index)
    plus_di = 100 * (plus_smooth / tr_smooth_safe)
    minus_di = 100 * (minus_smooth / tr_smooth_safe)
    
    denom = plus_di + minus_di
    dx = pd.Series(0.0, index=denom.index)
    mask = denom > 0
    diff = (plus_di - minus_di).abs()
    dx.loc[mask] = 100 * (diff.loc[mask] / denom.loc[mask])
    adx = dx.ewm(alpha=alpha, adjust=False).mean()
    
    return adx.values

class T07_TripleEMAPyramid(Strategy):
    MAX_UNITS = 2
    
    def init(self):
        self.atr = self.I(lambda h, l, c: pd.concat([pd.Series(h) - pd.Series(l), (pd.Series(h) - pd.Series(c).shift(1)).abs(), (pd.Series(l) - pd.Series(c).shift(1)).abs()], axis=1).max(axis=1).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        
        self.entry_price = None
        self.initial_atr = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema8 = self.I(lambda x: pd.Series(x).ewm(span=8).mean(), self.data.Close)
        self.ema21 = self.I(lambda x: pd.Series(x).ewm(span=21).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.adx = self.I(ADX, self.data.High, self.data.Low, self.data.Close, 14)
        self.hh14 = self.I(lambda x: pd.Series(x).rolling(14).max().shift(1), self.data.High)
        self.ll14 = self.I(lambda x: pd.Series(x).rolling(14).min().shift(1), self.data.Low)
        self.hh20 = self.I(lambda x: pd.Series(x).rolling(20).max().shift(1), self.data.High)
    
    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return
        
        # Initial entry
        if self.units == 0:
            ema_stack = self.ema8[-1] > self.ema21[-1] > self.ema50[-1]
            adx_ok = self.adx[-1] > 22
            breakout = self.data.Close[-1] > self.hh14[-1]
            trend_ok = self.data.Close[-1] > self.sma200[-1]
            if ema_stack and adx_ok and breakout and trend_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 2.5 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.initial_atr = atr
                        self.trailing_stop = entry_price - stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0
        
        # Pyramid add
        if self.units < self.MAX_UNITS and self.units > 0 and self.position.pl > 0:
            pyramid_breakout = self.data.Close[-1] > self.hh20[-1]
            adx_strong = self.adx[-1] > 25
            if pyramid_breakout and adx_strong:
                entry_price = self.data.Close[-1]
                stop_dist = 2.5 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: PYRAMID unit {self.units} at {entry_price:.2f}")
        
        # Signal exits
        if self.position and self.entry_price:
            ema_cross_bear = self.ema8[-2] >= self.ema21[-2] and self.ema8[-1] < self.ema21[-1]
            adx_weak = self.adx[-1] < 18
            breakdown = self.data.Close[-1] < self.ll14[-1]
            signal_exit = ema_cross_bear or adx_weak or breakdown
            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self.entry_price = None
                self.initial_atr = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return
        
        # Adaptive trailing stop management
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]
            
            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 2.5 * self.initial_atr / self.entry_price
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
                self.initial_atr = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.initial_atr = None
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
    data.columns = data.columns.str.strip().str.lower()
    data = data.drop(columns=[col for col in data.columns if 'unnamed' in col.lower()])
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data = data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})

    bt = Backtest(data, T07_TripleEMAPyramid, cash=1_000_000, commission=0.001)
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
            test_data.columns = test_data.columns.str.strip().str.lower()
            test_data = test_data.drop(columns=[col for col in test_data.columns if 'unnamed' in col.lower()])
            test_data['datetime'] = pd.to_datetime(test_data['datetime'])
            test_data = test_data.set_index('datetime')
            test_data = test_data.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})

            bt_test = Backtest(test_data, T07_TripleEMAPyramid, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T07_TripleEMAPyramid.csv'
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