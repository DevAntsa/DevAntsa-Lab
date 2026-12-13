"""
CB09_S1_KeltnerChannelRecovery
New signal family: Price dips below lower Keltner Channel (EMA20 - 2*ATR14)
within last 5 bars, then recovers back above it. KC uses ATR-based bands
which are more stable than BB's StdDev in crypto volatility.
Gates: Close > SMA200 + ADX < 28. B8 exit architecture. No volume filter.
"""
import pandas as pd
import numpy as np
import os
import glob
from backtesting import Backtest, Strategy

# ========== HELPER FUNCTIONS ==========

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

def calc_atr(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, abs(h-c.shift(1)), abs(l-c.shift(1))], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def calc_cci(high, low, close, period=20):
    """Commodity Channel Index"""
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tp = (h + l + c) / 3
    sma_tp = tp.rolling(period).mean()
    mean_dev = tp.rolling(period).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    cci = (tp - sma_tp) / (0.015 * mean_dev.clip(lower=0.0001))
    return cci

def calc_sma(close, period=200):
    return pd.Series(close).rolling(period).mean()

def calc_ema(close, period=20):
    return pd.Series(close).ewm(span=period).mean()

def calc_kc_lower(high, low, close, ema_period=20, atr_period=14, mult=2.0):
    """Lower Keltner Channel: EMA - mult * ATR"""
    ema = pd.Series(close).ewm(span=ema_period).mean()
    atr = calc_atr(high, low, close, atr_period)
    return ema - mult * atr

def calc_was_below_kc(close, high, low, ema_period=20, atr_period=14, mult=2.0, lookback=5):
    """Was close below lower KC within last N bars? Returns 1.0 if yes."""
    c = pd.Series(close)
    kc_lower = calc_kc_lower(high, low, close, ema_period, atr_period, mult)
    below = (c < kc_lower).astype(float)
    was_below = below.rolling(lookback).max()  # 1.0 if any bar was below
    return was_below


# ========== STRATEGY ==========

class KeltnerChannelRecovery(Strategy):
    # Parameters
    RISK_PCT = 0.02       # 2% risk per unit
    MAX_UNITS = 2
    STOP_MULT = 1.5       # ATR multiplier for stop
    MAX_HOLD = 12         # bars (B7 proven)
    ADX_CEIL = 28
    KC_EMA = 20           # KC EMA period
    KC_MULT = 2.0         # KC ATR multiplier for band width
    KC_LOOKBACK = 5       # bars to check if was below lower KC

    # Trail config (B7 proven)
    TRAIL_R0 = 2.0
    TRAIL_R1 = 1.8
    TRAIL_R2 = 1.5
    TRAIL_THRESH1 = 1.0
    TRAIL_THRESH2 = 2.5

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.kc_lower = self.I(calc_kc_lower, self.data.High, self.data.Low, self.data.Close, self.KC_EMA, 14, self.KC_MULT)
        self.was_below_kc = self.I(calc_was_below_kc, self.data.Close, self.data.High, self.data.Low, self.KC_EMA, 14, self.KC_MULT, self.KC_LOOKBACK)
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, 20)

        # State tracking
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trail_stop = 0.0
        self.bars_held = 0
        self.units_filled = 0
        self.entry_atr = 0.0

    def next(self):
        # NaN guard
        if (self.atr[-1] is None or self.atr[-1] != self.atr[-1] or self.atr[-1] <= 0 or
            self.adx[-1] != self.adx[-1] or self.sma200[-1] != self.sma200[-1] or
            self.rsi[-1] != self.rsi[-1] or self.kc_lower[-1] != self.kc_lower[-1] or
            self.was_below_kc[-1] != self.was_below_kc[-1] or
            self.cci[-1] != self.cci[-1]):
            return

        price = self.data.Close[-1]

        # ---- EXIT LOGIC ----
        if self.position.is_long:
            self.bars_held += 1

            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0
            if r_multiple >= self.TRAIL_THRESH2:
                trail_mult = self.TRAIL_R2
            elif r_multiple >= self.TRAIL_THRESH1:
                trail_mult = self.TRAIL_R1
            else:
                trail_mult = self.TRAIL_R0
            new_trail = price - trail_mult * self.atr[-1]

            if r_multiple >= 1.0:
                new_trail = max(new_trail, self.entry_price)

            self.trail_stop = max(self.trail_stop, new_trail)

            exit_reason = None

            if price <= self.stop_price:
                exit_reason = "STOP"
            elif price <= self.trail_stop:
                exit_reason = "TRAIL"
            elif self.rsi[-1] > 70:
                exit_reason = "RSI>70"
            elif price < self.sma200[-1]:
                exit_reason = "SMA200"
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = "MAX_HOLD"

            if exit_reason:
                self.position.close()
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  EXIT {exit_reason} | PL: {pl_pct:+.2f}% | Bars: {self.bars_held}")
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trail_stop = 0.0
                self.bars_held = 0
                self.units_filled = 0
                self.entry_atr = 0.0
            return

        # ---- ENTRY LOGIC ----
        if self.units_filled >= self.MAX_UNITS:
            return

        # Gate 1: Close > SMA200
        if price <= self.sma200[-1]:
            return
        # Gate 2: ADX < 28
        if self.adx[-1] >= self.ADX_CEIL:
            return

        # Signal: Was below lower KC within 5 bars AND now above lower KC (recovered)
        if self.was_below_kc[-1] < 1.0:
            return  # wasn't below KC recently
        if price <= self.kc_lower[-1]:
            return  # still below KC, hasn't recovered yet

        # ---- EXECUTE ENTRY ----
        atr_val = self.atr[-1]
        stop_dist = self.STOP_MULT * atr_val
        if stop_dist <= 0:
            return

        raw_size = self.RISK_PCT / (stop_dist / price)
        size = max(0.01, min(0.5, raw_size))

        if 0 < size < 1:
            self.buy(size=size)
            self.entry_price = price
            self.entry_atr = atr_val
            self.stop_price = price - stop_dist
            self.trail_stop = price - self.TRAIL_R0 * atr_val
            self.bars_held = 0
            self.units_filled += 1
            print(f"  ENTRY | Price: {price:.2f} | Stop: {self.stop_price:.2f} | KC_lower: {self.kc_lower[-1]:.2f} | Unit: {self.units_filled}")


# ========== EXECUTION ==========
if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    RESULTS_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results'

    files = sorted(glob.glob(os.path.join(DATA_DIR, '*4h*.csv')))
    all_results = []

    for fpath in files:
        fname = os.path.basename(fpath)
        asset = fname.replace('.csv', '')
        print(f"\n{'='*60}")
        print(f"  BACKTESTING: KeltnerChannelRecovery on {asset}")
        print(f"{'='*60}")

        df = pd.read_csv(fpath, parse_dates=['datetime'])
        df = df.rename(columns={
            'datetime': 'Date', 'open': 'Open', 'high': 'High',
            'low': 'Low', 'close': 'Close', 'volume': 'Volume'
        })
        df = df.set_index('Date')
        df = df[['Open', 'High', 'Low', 'Close', 'Volume']]
        df = df.dropna()

        bt = Backtest(df, KeltnerChannelRecovery, cash=1_000_000, commission=0.001, exclusive_orders=True)
        stats = bt.run()
        print(stats)

        all_results.append({
            'Strategy': 'CB09_S1_KeltnerChannelRecovery',
            'Batch': 9,
            'Asset': asset,
            'Return%': round(stats['Return [%]'], 2),
            'Sharpe': round(stats['Sharpe Ratio'], 4) if pd.notna(stats['Sharpe Ratio']) else 0,
            'MaxDD%': round(stats['Max. Drawdown [%]'], 2),
            'Trades': stats['# Trades'],
            'WinRate%': round(stats['Win Rate [%]'], 2) if pd.notna(stats['Win Rate [%]']) else 0,
            'Expectancy%': round(stats['Expectancy [%]'], 2) if pd.notna(stats['Expectancy [%]']) else 0,
        })

    # Save results
    results_df = pd.DataFrame(all_results)
    csv_path = os.path.join(RESULTS_DIR, 'backtest_stats.csv')
    if os.path.exists(csv_path):
        results_df.to_csv(csv_path, mode='a', header=False, index=False)
    else:
        results_df.to_csv(csv_path, index=False)

    print("\n\n=== SUMMARY ===")
    for r in all_results:
        print(f"  {r['Asset']}: Ret={r['Return%']:.1f}%, S={r['Sharpe']:.2f}, DD={r['MaxDD%']:.1f}%, Trades={r['Trades']}, WR={r['WinRate%']:.1f}%")
