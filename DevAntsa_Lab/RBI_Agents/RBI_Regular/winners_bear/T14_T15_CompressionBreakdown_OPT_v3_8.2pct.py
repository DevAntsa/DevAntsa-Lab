from backtesting import Strategy, Backtest
import pandas as pd

class T15CompressionBreakdown(Strategy):
    MAX_UNITS = 2

    def init(self):
        # OPTIMIZATION CHANGE (Iteration 3): Further increased lookback periods slightly for more selective signals, building on iter2 adjustments.
        # Low/High periods: 18 -> 20 (broader range detection to filter out minor breakdowns, aiming for higher-quality entries and fewer trades).
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h) - pd.Series(l),
                       abs(pd.Series(h) - pd.Series(c).shift(1)),
                       abs(pd.Series(l) - pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(17).mean(), self.data.High, self.data.Low, self.data.Close)
        self.sma_atr = self.I(lambda x: pd.Series(x).rolling(36).mean(), self.atr)
        self.roc = self.I(lambda x: pd.Series(x).pct_change(12), self.data.Close)
        self.low15 = self.I(lambda x: pd.Series(x).shift(1).rolling(20).min(), self.data.Low)
        self.high15 = self.I(lambda x: pd.Series(x).shift(1).rolling(20).max(), self.data.High)
        self.vol_sma = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.lowest_since_entry = None
        self.initial_risk_pct = None

    def _reset(self):
        self.entry_price = None
        self.trailing_stop = None
        self.lowest_since_entry = None
        self.units = 0
        self.bars_held = 0
        self.initial_risk_pct = None

    def next(self):
        if len(self.data) < 300:
            return
        atr = self.atr[-1]
        if pd.isna(atr) or atr <= 0:
            return
        if self.position:
            self.bars_held += 1
        # Reversal exit
        if self.position and self.entry_price:
            reversal = (self.data.Close[-1] >= self.sma200[-1]) or \
                       (self.roc[-1] > 0 and self.roc[-2] > 0) or \
                       (self.data.Close[-1] > self.high15[-1])
            if reversal:
                self.position.close()
                reason = "reversal"
                if self.data.Close[-1] >= self.sma200[-1]:
                    reason = "reversal (SMA200 reclaim)"
                elif self.roc[-1] > 0 and self.roc[-2] > 0:
                    reason = "reversal (momentum flip)"
                else:
                    reason = "reversal (above 15-bar high)"
                print(f"Devantsa: EXIT {reason} ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self._reset()
                return
        # Entry logic
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if self.position.pl <= 0:
                can_enter = False
        if can_enter and not self.position and not pd.isna(self.low15[-1]) and not pd.isna(self.high15[-1]) and not pd.isna(self.vol_sma[-1]):
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            compression_lagged = self.atr[-3] < self.sma_atr[-3]
            expansion_current = self.atr[-1] > self.sma_atr[-1]
            breakdown = self.data.Close[-1] < self.low15[-1]
            # OPTIMIZATION CHANGE (Iteration 3): Added stronger momentum threshold - ROC < -0.005 (instead of just <0) for more selective negative momentum confirmation.
            # This filters out weak breakdowns, targeting higher-quality shorts to improve win rate and Sharpe.
            momentum_neg = self.roc[-1] < -0.005
            # OPTIMIZATION CHANGE (Iteration 3): Increased volume threshold from 1.8x to 2.0x SMA for stricter confirmation of conviction.
            # Fewer but higher-conviction trades to reduce noise, improve selectivity, and boost overall Sharpe by avoiding low-volume false signals.
            volume_ok = self.data.Volume[-1] > 2.0 * self.vol_sma[-1]
            if bear_ok and compression_lagged and expansion_current and breakdown and momentum_neg and volume_ok:
                entry_price = self.data.Close[-1]
                high15_val = self.high15[-1]
                atr_val = self.atr[-1]
                dist1 = high15_val - entry_price
                dist2 = 1.3 * atr_val
                stop_dist = min(dist1, dist2)
                if stop_dist > 0:
                    raw_size = 0.01 / (stop_dist / entry_price)
                    size = max(0.01, min(0.5, raw_size))
                    if 0 < size < 1:
                        self.sell(size=size)
                        self.units += 1
                        print(f"Devantsa: SHORT unit {self.units} at {entry_price:.2f}")
                        if self.units == 1:
                            self.entry_price = entry_price
                            self.trailing_stop = entry_price + stop_dist
                            self.lowest_since_entry = self.data.Low[-1]
                            self.initial_risk_pct = stop_dist / entry_price
                            self.bars_held = 1
                        else:
                            # Adjust trail for new unit if tighter
                            new_dist1 = self.high15[-1] - self.data.Close[-1]
                            new_dist2 = 1.3 * self.atr[-1]
                            new_stop_dist = min(new_dist1, new_dist2)
                            new_stop_price = self.data.Close[-1] + new_stop_dist
                            if new_stop_price < self.trailing_stop:
                                self.trailing_stop = new_stop_price
        # Trailing stop management
        if self.position and self.entry_price:
            if pd.isna(self.lowest_since_entry) or self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = self.initial_risk_pct
            if initial_risk_pct is None or initial_risk_pct <= 0:
                return
            risk_multiples = profit_pct / initial_risk_pct
            if risk_multiples >= 2.5:
                trail_mult = 1.5
            elif risk_multiples >= 1.0:
                trail_mult = 2.0
            else:
                trail_mult = 2.5
            new_trail = self.lowest_since_entry + trail_mult * self.atr[-1]
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail
            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self._reset()
                return
            if self.bars_held >= 60:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}, held {self.bars_held} bars")
                self._reset()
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

    bt = Backtest(data, T15CompressionBreakdown, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T15CompressionBreakdown, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results_bear/T15_CompressionBreakdown.csv'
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