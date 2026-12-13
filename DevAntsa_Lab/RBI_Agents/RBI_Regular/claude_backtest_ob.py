"""
ConfluentOBRetest - Order Block Retest at EMA50 in Sideways Markets
Hand-coded by Claude Opus 4.6 (no API cost)

Based on Batch 3 winner T13_ConfluentOrderBlock + Batch 4 ADX gate.
Entry: OB retest + near EMA50 + SMA200 floor + ADX<30 ceiling + bullish candle + volume
"""
import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest


def calc_adx(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, abs(h-c.shift(1)), abs(l-c.shift(1))], axis=1).max(axis=1)
    plus_dm = ((h - h.shift(1)).clip(lower=0)).where((h - h.shift(1)) > (l.shift(1) - l), 0)
    minus_dm = ((l.shift(1) - l).clip(lower=0)).where((l.shift(1) - l) > (h - h.shift(1)), 0)
    atr = tr.rolling(period).mean()
    plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    return dx.rolling(period).mean()


def detect_ob_retest(o, h, l, c):
    """Vectorized order block detection with lookahead-safe shift.
    OB = bearish candle followed by 5-bar rally above its open.
    Signal fires when price retests the OB zone (between close and open of that candle).
    Shifted by 5 bars to avoid lookahead bias."""
    op = pd.Series(o); cl = pd.Series(c); hi = pd.Series(h); lo = pd.Series(l)

    # Bearish candle: close < open
    bearish = cl < op

    # Rally confirmed: close 5 bars later > open of bearish candle
    rally = cl.shift(-5) > op

    # Valid OB: bearish + rally
    is_ob = bearish & rally

    # OB zone levels, shifted 5 bars forward (only visible after rally confirms)
    ob_top = op.where(is_ob, float('nan')).shift(5).ffill()
    ob_bottom = cl.where(is_ob, float('nan')).shift(5).ffill()

    # Price retesting OB zone: low dips into zone, close stays above bottom
    retest = (lo <= ob_top) & (cl >= ob_bottom)

    return retest.astype(float)


class ConfluentOBRetest(Strategy):
    MAX_UNITS = 3

    def init(self):
        # ATR for sizing and trailing
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                        abs(pd.Series(h)-pd.Series(c).shift(1)),
                        abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)

        # Trend filters
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)

        # ADX sideways gate
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close)

        # Volume average
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)

        # Order block retest signal
        self.ob_signal = self.I(detect_ob_retest,
                                self.data.Open, self.data.High,
                                self.data.Low, self.data.Close)

        # State tracking
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # PYRAMID ENTRY
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            # MANDATORY DUAL GATE
            bear_guard = self.data.Close[-1] > self.sma200[-1]
            sideways_gate = self.adx[-1] < 30

            # ORDER BLOCK RETEST near EMA50
            ob_retest = self.ob_signal[-1] > 0
            near_ema50 = abs(self.data.Close[-1] - self.ema50[-1]) < 1.5 * atr

            # CONFIRMATION
            bullish = self.data.Close[-1] > self.data.Open[-1]
            volume_ok = self.data.Volume[-1] > 1.3 * self.vol_avg[-1]

            if bear_guard and sideways_gate and ob_retest and near_ema50 and bullish and volume_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 3.5 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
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

        # EXIT - adaptive trailing stop
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = 3.5 * atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            if risk_multiples >= 4.0:
                trail_mult = 2.0
            elif risk_multiples >= 2.0:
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
            elif self.bars_held >= 200:
                self.position.close()
                print(f"Devantsa: EXIT max hold ({self.units} units) at {self.data.Close[-1]:.2f}")
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0


if __name__ == "__main__":
    import sys
    import os

    data_dir = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

    print("\nRunning initial backtest on BTC-USD-1h...")
    data = pd.read_csv(os.path.join(data_dir, 'BTC-USD-1h.csv'))
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, ConfluentOBRetest, cash=1_000_000, commission=0.002)
    stats = bt.run()

    print("\n" + "="*80)
    print("BACKTEST STATISTICS (Moon Dev's Format)")
    print("="*80)
    print(stats)
    print("="*80 + "\n")

    # Multi-data testing
    csv_files = [f for f in os.listdir(data_dir) if f.endswith('.csv') and '1h' in f]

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

            bt_test = Backtest(test_data, ConfluentOBRetest, cash=1_000_000, commission=0.002)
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
            print(f"  {csv_file}: Return={result_row['Return_%']:.2f}%, Sharpe={result_row['Sharpe']:.2f}, DD={result_row['Max_DD_%']:.2f}%, Trades={result_row['Trades']}")
        except Exception as e:
            print(f"  {csv_file}: ERROR - {str(e)}")

    if results:
        results_df = pd.DataFrame(results)
        os.makedirs('results_sideways', exist_ok=True)
        results_csv_path = 'results_sideways/ConfluentOBRetest.csv'
        results_df.to_csv(results_csv_path, index=False)
        avg_ret = results_df['Return_%'].mean()
        avg_sharpe = results_df['Sharpe'].mean()
        avg_dd = results_df['Max_DD_%'].mean()
        print(f"\n--- SUMMARY ---")
        print(f"Avg Return: {avg_ret:.2f}%")
        print(f"Avg Sharpe: {avg_sharpe:.2f}")
        print(f"Avg Max DD: {avg_dd:.2f}%")
        print(f"Tested on {len(results)} data sources")
    else:
        print("\nNo results generated")
