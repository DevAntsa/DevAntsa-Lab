import pandas as pd
from backtesting import Strategy, Backtest
import os
import sys

def ROC(close, period=10):
    return pd.Series(close).pct_change(period) * 100

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = delta.where(delta > 0, 0).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

class T13_EMAStackBreakdown(Strategy):
    MAX_UNITS = 2  # OPTIMIZATION ITER 6: Combined best from iterations 1-5 (tightened stops/max hold, adjusted lookbacks/R-thresholds, increased risk/selectivity, added RSI/tightened entries). New: Reduced MAX_UNITS from 3 to 2 (within allowed 2-4 range) to limit exposure, promote smoother equity curve, enhance DD protection, and focus on higher-quality pyramid adds for maximized Sharpe while keeping return >5%
    RISK_PER_UNIT = 0.015  # OPTIMIZATION ITER 4: Increased risk per unit from 1% to 1.5% since DD is under -5%, to amplify returns and push toward 50% target while maintaining prop firm safety (max 1.5%)

    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(240).mean(), self.data.Close)  # OPTIMIZATION ITER 2: Increased SMA lookback from 200 to 240 (20% adjustment) for smoother long-term trend filter, reducing noise and false signals
        self.ema12 = self.I(lambda x: pd.Series(x).ewm(span=14).mean(), self.data.Close)  # OPTIMIZATION ITER 2: Adjusted EMA12 lookback from 12 to 14 (~17% increase) to capture slightly broader short-term trends, improving signal quality
        self.ema26 = self.I(lambda x: pd.Series(x).ewm(span=30).mean(), self.data.Close)  # OPTIMIZATION ITER 2: Increased EMA26 from 26 to 30 (15% adjustment) for more stable EMA death cross detection
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=60).mean(), self.data.Close)  # OPTIMIZATION ITER 2: Increased EMA50 from 50 to 60 (20% adjustment) to align with longer-term bear confirmation
        self.low20 = self.I(lambda x: pd.Series(x).shift(1).rolling(24).min(), self.data.Low)  # OPTIMIZATION ITER 2: Adjusted low lookback from 20 to 24 (20% increase) for a more robust support breakdown signal
        self.roc10 = self.I(ROC, self.data.Close, 12)  # OPTIMIZATION ITER 2: Increased ROC period from 10 to 12 (20% adjustment) to filter out short-term noise in momentum
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)  # OPTIMIZATION ITER 2: Increased volume average lookback from 20 to 24 (20% adjustment) for better volume surge detection
        self.rsi = self.I(RSI, self.data.Close, 14)  # OPTIMIZATION ITER 5: Added RSI(14) indicator to confirm bearish momentum in entry conditions
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(17).mean(), self.data.High, self.data.Low, self.data.Close)  # OPTIMIZATION ITER 2: Increased ATR period from 14 to 17 (~21% adjustment) for smoother volatility measure, aiding in consistent stop placement
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.lowest_since_entry = None

    def next(self):
        if self.atr is None or self.atr[-1] != self.atr[-1] or self.atr[-1] <= 0:
            return

        # REVERSAL EXIT: Close ALL units if bear thesis breaks (BEFORE entry logic)
        if self.position and self.entry_price:
            reversal = False
            if self.data.Close[-1] >= self.sma200[-1]:
                reversal = True
            elif self.data.Close[-1] > self.ema12[-1]:  # Price above EMA12
                reversal = True
            elif self.ema12[-1] > self.ema26[-1]:  # EMA stack unwinds
                reversal = True
            elif self.roc10[-1] > 0:  # Momentum positive
                reversal = True
            if reversal:
                self.position.close()
                print(f"Devantsa: EXIT reversal ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        # PYRAMID SHORT ENTRY: same conditions for all units
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            # Pyramid only if existing SHORT position is profitable
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter and not self.position.is_short:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            ema_death = self.ema12[-1] < self.ema26[-1] < self.ema50[-1]
            price_below_emas = (self.data.Close[-1] < self.ema12[-1] and
                                self.data.Close[-1] < self.ema26[-1] and
                                self.data.Close[-1] < self.ema50[-1])
            breakdown = self.data.Close[-1] < self.low20[-1]
            momentum_down = self.roc10[-1] < -2.5  # OPTIMIZATION ITER 6: Further tightened momentum threshold from -2.0 to -2.5 (25% stricter vs iter5) for even stronger downside confirmation, aiming to boost win rate >50%, reduce trades toward 30-40 sweet spot, and prioritize Sharpe maximization with quality setups
            volume_ok = self.data.Volume[-1] > 3.0 * self.vol_avg[-1]  # OPTIMIZATION ITER 6: Tightened volume threshold from 2.5x to 3.0x (20% stricter vs iter5, 50% vs iter3 baseline) for ultra-high conviction surges, targeting fewer high-quality trades (30-50 range) to smooth equity curve and elevate composite score (Sharpe dominant)
            rsi_bear = self.rsi[-1] < 35  # OPTIMIZATION ITER 6: Tightened RSI(14) threshold from <40 to <35 (12.5% stricter vs iter5) to ensure deeply bearish momentum, stacking selectivity for improved win rate and Sharpe while maintaining return >5% through better entry quality

            if (bear_ok and ema_death and price_below_emas and breakdown and
                momentum_down and volume_ok and rsi_bear):
                entry_price = self.data.Close[-1]
                atr = self.atr[-1]
                stop_dist = 2.0 * atr  # OPTIMIZATION ITER 1: Tightened initial stop from 2.5x ATR to 2.0x ATR to reduce max drawdown (target under 8%) and smooth equity curve for better Sharpe
                raw_size = self.RISK_PER_UNIT / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if size > 0 and size < 1:
                    self.sell(size=size)
                    self.units += 1
                    print(f"Devantsa: SHORT unit {self.units} at {entry_price:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price + stop_dist  # Trail ABOVE for shorts
                        self.lowest_since_entry = self.data.Low[-1]
                        self.bars_held = 0

        # EXIT - adaptive trailing stop management (REVERSED FOR SHORTS)
        if self.position and self.entry_price and self.position.is_short:
            self.bars_held += 1
            # Track LOWEST price since entry
            if self.data.Low[-1] < self.lowest_since_entry or self.lowest_since_entry is None:
                self.lowest_since_entry = self.data.Low[-1]

            # Adaptive trail: tightens as profit grows (REVERSED for shorts)
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = 2.0 * self.atr[-1] / self.entry_price  # OPTIMIZATION ITER 1: Updated initial risk calculation to match tightened 2.0x ATR stop for consistent R-multiple tracking
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            # OPTIMIZATION ITER 6: Further tightened R-thresholds from 1R/2.5R (iter2) to 0.8R/2.0R for even earlier profit protection - now tightens to 1.8x at 0.8R+, 1.2x at 2.0R+ to lock gains aggressively, minimize give-back, and drive Sharpe >1.0 with smoother curve (Sharpe improvement prioritized over marginal return gains)
            if risk_multiples >= 2.0:
                trail_mult = 1.2   # Tight trail at 2.0R+ profit
            elif risk_multiples >= 0.8:
                trail_mult = 1.8   # Medium trail at 0.8R+ profit
            else:
                trail_mult = 2.5   # Initial trail

            # Trail ABOVE price for shorts
            new_trail = self.lowest_since_entry + trail_mult * self.atr[-1]
            if new_trail < self.trailing_stop or self.trailing_stop is None:  # LOWER is better for short trail
                self.trailing_stop = new_trail

            # BREAK-EVEN AT 0.8R: Once profitable by 0.8R, cap stop at entry price (zero risk)
            if risk_multiples >= 0.8:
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
            # Max hold safety valve (reduced for smoother curve)
            elif self.bars_held >= 150:  # OPTIMIZATION ITER 1: Reduced max hold from 200 to 150 bars to exit stagnant trades faster, improving Sharpe by reducing exposure time
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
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

    bt = Backtest(data, T13_EMAStackBreakdown, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T13_EMAStackBreakdown, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T13_EMAStackBreakdown.csv'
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