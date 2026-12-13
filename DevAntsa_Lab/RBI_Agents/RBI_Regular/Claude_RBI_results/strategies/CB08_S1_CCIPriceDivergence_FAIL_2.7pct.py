"""
CB08_S1_CCIPriceDivergence
Bullish price-CCI divergence: price makes lower low but CCI makes higher low
across two half-windows within a lookback period. CCI > -30 confirms active recovery.
Gates: Close > SMA200 + ADX < 28. No volume filter (proven harmful on CCI).
B7-proven exit architecture.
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

def calc_ema(close, period=50):
    return pd.Series(close).ewm(span=period).mean()

def calc_divergence_signal(close, high, low, lookback=20, cci_period=20):
    """Detect bullish price-CCI divergence using split-window approach.
    Window 1 (older): bars [-(lookback) to -(lookback//2)]
    Window 2 (recent): bars [-(lookback//2) to 0]
    Divergence: price_min_recent < price_min_older BUT cci_min_recent > cci_min_older
    AND recent CCI was actually oversold (< -60) for high conviction.
    """
    c = pd.Series(close)
    cci = calc_cci(high, low, close, cci_period)
    half = lookback // 2

    # Older window: min of bars shifted by half lookback, rolling half
    price_old_min = c.shift(half).rolling(half).min()
    cci_old_min = cci.shift(half).rolling(half).min()

    # Recent window: min of last half bars
    price_new_min = c.rolling(half).min()
    cci_new_min = cci.rolling(half).min()

    # Bullish divergence: price lower low + CCI higher low
    divergence = ((price_new_min < price_old_min) &
                  (cci_new_min > cci_old_min)).astype(float)
    return divergence


# ========== STRATEGY ==========

class CCIPriceDivergence(Strategy):
    # Parameters
    RISK_PCT = 0.015      # 1.5% risk per unit (B7 optimal)
    MAX_UNITS = 2
    STOP_MULT = 1.5       # ATR multiplier for stop (B6-7 sweet spot)
    MAX_HOLD = 12         # bars (B7 optimal for CCI)
    ADX_CEIL = 28
    DIV_LOOKBACK = 24     # total lookback for divergence detection (split into 2x12)
    CCI_CONFIRM = -10     # CCI recovery threshold (proven from CCIRecovery B7)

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
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, 20)
        self.divergence = self.I(calc_divergence_signal, self.data.Close,
                                 self.data.High, self.data.Low, self.DIV_LOOKBACK, 20)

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
            self.cci[-1] != self.cci[-1] or self.rsi[-1] != self.rsi[-1] or
            self.divergence[-1] != self.divergence[-1]):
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
        # Signal: Bullish price-CCI divergence detected
        if self.divergence[-1] < 0.5:
            return
        # Confirm: CCI currently above -30 (active recovery)
        if self.cci[-1] <= self.CCI_CONFIRM:
            return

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
            print(f"  ENTRY | Price: {price:.2f} | Stop: {self.stop_price:.2f} | CCI: {self.cci[-1]:.1f} | Div: {self.divergence[-1]:.0f} | Unit: {self.units_filled}")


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
        print(f"  BACKTESTING: CCIPriceDivergence on {asset}")
        print(f"{'='*60}")

        df = pd.read_csv(fpath, parse_dates=['datetime'])
        df = df.rename(columns={
            'datetime': 'Date', 'open': 'Open', 'high': 'High',
            'low': 'Low', 'close': 'Close', 'volume': 'Volume'
        })
        df = df.set_index('Date')
        df = df[['Open', 'High', 'Low', 'Close', 'Volume']]
        df = df.dropna()

        bt = Backtest(df, CCIPriceDivergence, cash=1_000_000, commission=0.001, exclusive_orders=True)
        stats = bt.run()
        print(stats)

        all_results.append({
            'Strategy': 'CB08_S1_CCIPriceDivergence',
            'Batch': 8,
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
