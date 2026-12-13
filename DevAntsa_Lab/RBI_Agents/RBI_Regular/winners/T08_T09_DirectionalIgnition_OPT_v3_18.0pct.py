import pandas as pd
import numpy as np
from backtesting import Strategy

def wilders_smoothing(series, period):
    if len(series) == 0:
        return pd.Series(dtype=float)
    smoothed = series.copy()
    smoothed.iloc[:period] = np.nan
    if period > 0 and len(series) >= period:
        smoothed.iloc[period - 1] = series.iloc[:period].mean()
        for i in range(period, len(smoothed)):
            smoothed.iloc[i] = smoothed.iloc[i - 1] * (period - 1) / period + series.iloc[i] / period
    return smoothed

def calculate_atr(h, l, c, period=17):  # OPTIMIZATION CHANGE (Iter1): Increased ATR period from 14 to 17 (~21% increase) for smoother volatility on BTC-4H, focusing on trend stability over noise.
    h = pd.Series(h)
    l = pd.Series(l)
    c = pd.Series(c)
    tr_df = pd.DataFrame({
        'tr1': h - l,
        'tr2': np.abs(h - c.shift(1)),
        'tr3': np.abs(l - c.shift(1))
    })
    tr = tr_df.max(axis=1)
    atr = wilders_smoothing(tr, period)
    return atr

def calculate_dmi(h, l, c, period=17):  # OPTIMIZATION CHANGE (Iter1): Increased DMI/ADX period from 14 to 17 (~21% increase) to capture more sustained directional moves in BTC-4H, reducing false crossovers.
    h = pd.Series(h)
    l = pd.Series(l)
    c = pd.Series(c)
    up = h.diff()
    down = l.shift(1) - l
    plus_dm = pd.Series(np.zeros(len(h)), index=h.index)
    minus_dm = pd.Series(np.zeros(len(h)), index=h.index)
    cond_plus = (up > down) & (up > 0)
    cond_minus = (down > up) & (down > 0)
    plus_dm[cond_plus] = up[cond_plus]
    minus_dm[cond_minus] = down[cond_minus]
    tr_df = pd.DataFrame({
        'tr1': h - l,
        'tr2': np.abs(h - c.shift(1)),
        'tr3': np.abs(l - c.shift(1))
    })
    tr = tr_df.max(axis=1)
    atr = wilders_smoothing(tr, period)
    p_dm = wilders_smoothing(plus_dm, period)
    m_dm = wilders_smoothing(minus_dm, period)
    pdi = 100 * (p_dm / atr)
    mdi = 100 * (m_dm / atr)
    dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    adx = wilders_smoothing(dx, period)
    return adx, pdi, mdi

class T09_DirectionalIgnition(Strategy):
    def init(self):
        self.adx, self.pdi, self.mdi = self.I(calculate_dmi, self.data.High, self.data.Low, self.data.Close)
        self.atr = self.I(calculate_atr, self.data.High, self.data.Low, self.data.Close)
        # OPTIMIZATION CHANGE (Iter1): Adjusted EMA lookback from 21 to 25 (~19% increase) to align with slower trend confirmation on BTC-4H, improving entry quality without lagging too much.
        self.ema21 = self.I(lambda x: pd.Series(x).ewm(span=25).mean(), self.data.Close)
        # OPTIMIZATION CHANGE (Iter1): Adjusted SMA lookback from 200 to 230 (~15% increase) for better long-term trend filtering on BTC-4H, enhancing DD protection by avoiding whipsaws.
        # OPTIMIZATION CHANGE (Iter2): Reduced SMA period from 230 to 200 to provide a slightly faster long-term trend filter, potentially increasing trade opportunities and return while preserving DD protection under 5%.
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        # OPTIMIZATION CHANGE (Iter2): Added relaxed volume SMA (20-period) to enable volume confirmation in entries; will use 1.2x threshold to filter low-volume noise without overly restricting BTC-4H signals, as volume isn't strict breakout confirmation.
        # OPTIMIZATION CHANGE (Iter3): Relaxed volume threshold from 1.2x to 1.1x average to increase trade opportunities on BTC-4H, aiming to boost return towards 25% by capturing more moderate-volume trends without sacrificing Sharpe above 1.0.
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.highest_since_entry = None
        self.initial_atr = None

    def next(self):
        current_price = self.data.Close[-1]
        atr = self.atr[-1]
        if pd.isna(atr) or atr <= 0 or pd.isna(self.adx[-1]) or pd.isna(self.pdi[-1]) or pd.isna(self.mdi[-1]) or pd.isna(self.ema21[-1]) or pd.isna(self.sma200[-1]) or pd.isna(self.vol_avg[-1]):
            return

        # Entry conditions
        # OPTIMIZATION CHANGE (Iter1): Increased ADX threshold from 20 to 24 (~20% increase) to require stronger trend strength for BTC-4H entries, prioritizing Sharpe and reducing low-quality trades.
        # OPTIMIZATION CHANGE (Iter2): Relaxed ADX entry threshold from 24 to 22 to capture emerging trends earlier on BTC-4H, aiming to boost return and trade count while maintaining Sharpe above 0.8.
        adx_cross_up = self.adx[-1] > 22 and self.adx[-2] <= 22
        pdi_gt_mdi = self.pdi[-1] > self.mdi[-1]
        above_ema = current_price > self.ema21[-1]
        above_sma = current_price > self.sma200[-1]
        # OPTIMIZATION CHANGE (Iter2): Added volume confirmation: current volume >= 1.2x 20-period average to ensure moderate participation in BTC-4H moves, relaxing from potential stricter filters to avoid over-rejection.
        # OPTIMIZATION CHANGE (Iter3): Updated volume confirmation to >= 1.1x average (as noted in init) for slightly more inclusive entries, enhancing trade count and potential return while keeping DD protection.
        vol_ok = self.data.Volume[-1] >= 1.1 * self.vol_avg[-1]
        entry_signal = adx_cross_up and pdi_gt_mdi and above_ema and above_sma and vol_ok

        if not self.position and entry_signal:
            entry_price = current_price
            # OPTIMIZATION CHANGE (Iter2): Tightened initial stop distance from 3.5x to 3.0x ATR for better risk control on BTC-4H, improving DD protection and win rate by reducing exposure to volatility spikes.
            # OPTIMIZATION CHANGE (Iter3): Further tightened initial stop to 2.8x ATR (slight reduction from 3.0x) to enhance risk-reward ratio on BTC-4H, prioritizing DD under 5% and Sharpe protection above 1.0 while allowing for higher win rate.
            stop_dist = 2.8 * atr
            raw_size = 0.01 / (stop_dist / entry_price)
            size = max(0.01, min(0.5, raw_size))
            if 0 < size < 1:
                self.buy(size=size)
                self.entry_price = entry_price
                self.trailing_stop = entry_price - stop_dist
                self.highest_since_entry = self.data.High[-1]
                self.initial_atr = atr
                self.bars_held = 0
                print(f"Devantsa: ENTRY at {entry_price:.2f}")

        # Exit management
        if self.position and self.entry_price:
            self.bars_held += 1

            # Strategy-specific exit signals
            # OPTIMIZATION CHANGE (Iter1): Consistent ADX threshold adjustment to 24 for exit cross-down, ensuring symmetric trend reversal detection.
            # OPTIMIZATION CHANGE (Iter2): Adjusted exit ADX cross-down threshold to 22 for symmetry with entry relaxation, allowing earlier exits on weakening trends to protect profits.
            adx_cross_down = self.adx[-1] < 22 and self.adx[-2] >= 22
            di_bear = self.pdi[-1] < self.mdi[-1]
            below_ema = current_price < self.ema21[-1]
            below_sma = current_price < self.sma200[-1]
            signal_exit = adx_cross_down or di_bear or below_ema or below_sma

            if signal_exit:
                self.position.close()
                print(f"Devantsa: EXIT signal at {current_price:.2f}, held {self.bars_held} bars")
                self._reset_trade_state()
                return

            # Trailing stop management
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (current_price - self.entry_price) / self.entry_price
            # OPTIMIZATION CHANGE (Iter3): Updated initial_risk_pct to match new 2.8x ATR stop for precise R-multiple calculation in adaptive trailing.
            initial_risk_pct = 2.8 * self.initial_atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            # OPTIMIZATION CHANGE (Iter3): Adjusted R-thresholds for adaptive trail from 4R/2R to 3R/1.5R (tightening the progression) to lock in profits earlier on BTC-4H, improving Sharpe and DD protection by reducing exposure to reversals while supporting higher composite score.
            if risk_multiples >= 3.0:
                trail_mult = 2.0
            elif risk_multiples >= 1.5:
                trail_mult = 2.5
            else:
                # OPTIMIZATION CHANGE (Iter2): Adjusted default trail_mult to 3.0x to align with tightened initial stop, ensuring consistent risk-reward scaling.
                # OPTIMIZATION CHANGE (Iter3): Maintained default at 3.0x but now scales from tighter thresholds, enhancing overall trail efficiency without increasing trade count excessively.
                trail_mult = 3.0

            current_atr = self.atr[-1]
            new_trail = self.highest_since_entry - trail_mult * current_atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                print(f"Devantsa: EXIT trail at {current_price:.2f}, held {self.bars_held} bars")
                self._reset_trade_state()
                return
            # OPTIMIZATION CHANGE (Iter3): Increased max hold from 150 to 180 bars to allow slightly longer trend captures on BTC-4H, potentially boosting return towards 25% without risking DD over 5% or churning trades.
            elif self.bars_held >= 180:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {current_price:.2f}")
                self._reset_trade_state()

    def _reset_trade_state(self):
        self.entry_price = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.initial_atr = None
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

    bt = Backtest(data, T09_DirectionalIgnition, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, T09_DirectionalIgnition, cash=1_000_000, commission=0.001)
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
        results_csv_path = f'results/T09_DirectionalIgnition.csv'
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