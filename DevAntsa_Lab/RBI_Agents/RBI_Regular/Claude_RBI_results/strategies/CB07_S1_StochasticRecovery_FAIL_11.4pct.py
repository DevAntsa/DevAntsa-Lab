"""
CB07_S1_StochasticRecovery
Stochastic %K(14,3) crosses above %D from oversold (<25) in sideways (ADX<28).
MFI>45 volume-weighted confirmation. Proven B6 exit architecture.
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

def calc_stochastic(high, low, close, k_period=14, d_period=3):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    lowest_low = l.rolling(k_period).min()
    highest_high = h.rolling(k_period).max()
    raw_k = 100 * (c - lowest_low) / (highest_high - lowest_low).clip(lower=0.0001)
    k = raw_k.rolling(d_period).mean()  # slow %K
    d = k.rolling(d_period).mean()       # %D
    return k, d

def calc_mfi(high, low, close, volume, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close); v = pd.Series(volume)
    typical_price = (h + l + c) / 3
    money_flow = typical_price * v
    delta = typical_price.diff()
    pos_flow = (money_flow.where(delta > 0, 0)).rolling(period).sum()
    neg_flow = (money_flow.where(delta < 0, 0)).rolling(period).sum()
    mfi = 100 - (100 / (1 + pos_flow / neg_flow.clip(lower=1)))
    return mfi

def calc_sma(close, period=200):
    return pd.Series(close).rolling(period).mean()

def calc_ema(close, period=50):
    return pd.Series(close).ewm(span=period).mean()


# ========== STRATEGY ==========

class StochasticRecovery(Strategy):
    # Parameters
    RISK_PCT = 0.01       # 1% risk per unit
    MAX_UNITS = 2
    STOP_MULT = 1.5       # ATR multiplier for stop
    MAX_HOLD = 10         # bars
    ADX_CEIL = 28
    STOCH_OVERSOLD = 25   # %K must have been below this (strict)
    MFI_FLOOR = 45        # volume confirmation
    OVERSOLD_LOOKBACK = 5 # unused
    STOCH_K_PERIOD = 14   # standard period
    RSI_ENTRY_CAP = 0     # disabled

    # Trail config (B6 proven: 2.0/1.8/1.5x at 0/1.0/2.5R)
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
        self.stoch_k, self.stoch_d = self.I(calc_stochastic, self.data.High, self.data.Low, self.data.Close, 14, 3, overlay=False)
        self.mfi = self.I(calc_mfi, self.data.High, self.data.Low, self.data.Close, self.data.Volume, 14)
        # Shifted values for cross detection
        self.stoch_k_prev = self.I(lambda x: pd.Series(x).shift(1), self.stoch_k)
        self.stoch_d_prev = self.I(lambda x: pd.Series(x).shift(1), self.stoch_d)
        # Was %K below oversold within lookback bars?
        self.stoch_k_min5 = self.I(lambda x: pd.Series(x).rolling(self.OVERSOLD_LOOKBACK).min(), self.stoch_k)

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
            self.stoch_k[-1] != self.stoch_k[-1] or self.stoch_d[-1] != self.stoch_d[-1] or
            self.mfi[-1] != self.mfi[-1] or self.rsi[-1] != self.rsi[-1]):
            return

        price = self.data.Close[-1]

        # ---- EXIT LOGIC ----
        if self.position.is_long:
            self.bars_held += 1

            # Update trailing stop
            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0
            if r_multiple >= self.TRAIL_THRESH2:
                trail_mult = self.TRAIL_R2
            elif r_multiple >= self.TRAIL_THRESH1:
                trail_mult = self.TRAIL_R1
            else:
                trail_mult = self.TRAIL_R0
            new_trail = price - trail_mult * self.atr[-1]

            # Break-even at 1R
            if r_multiple >= 1.0:
                new_trail = max(new_trail, self.entry_price)

            self.trail_stop = max(self.trail_stop, new_trail)

            exit_reason = None

            # 1. Hard stop
            if price <= self.stop_price:
                exit_reason = "STOP"
            # 2. Trail stop
            elif price <= self.trail_stop:
                exit_reason = "TRAIL"
            # 3. RSI > 70 signal exit
            elif self.rsi[-1] > 70:
                exit_reason = "RSI>70"
            # 4. SMA200 structural exit
            elif price < self.sma200[-1]:
                exit_reason = "SMA200"
            # 5. Max hold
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
        # Signal: Stochastic %K crosses above %D from oversold
        # %K was below oversold threshold (prev bar) AND %K crosses above %D
        if self.stoch_k_prev[-1] is None or self.stoch_k_prev[-1] != self.stoch_k_prev[-1]:
            return
        if self.stoch_d_prev[-1] is None or self.stoch_d_prev[-1] != self.stoch_d_prev[-1]:
            return
        k_cross_d = (self.stoch_k_prev[-1] < self.stoch_d_prev[-1] and
                     self.stoch_k[-1] > self.stoch_d[-1])
        k_was_oversold = self.stoch_k_prev[-1] < self.STOCH_OVERSOLD  # strict: prev bar oversold

        if not (k_cross_d and k_was_oversold):
            return

        # Confirm: MFI > floor (if enabled) + RSI cap
        if self.MFI_FLOOR > 0 and self.mfi[-1] < self.MFI_FLOOR:
            return
        if self.RSI_ENTRY_CAP > 0 and self.rsi[-1] > self.RSI_ENTRY_CAP:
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
            print(f"  ENTRY | Price: {price:.2f} | Stop: {self.stop_price:.2f} | ATR: {atr_val:.2f} | Unit: {self.units_filled}")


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
        print(f"  BACKTESTING: StochasticRecovery on {asset}")
        print(f"{'='*60}")

        df = pd.read_csv(fpath, parse_dates=['datetime'])
        df = df.rename(columns={
            'datetime': 'Date', 'open': 'Open', 'high': 'High',
            'low': 'Low', 'close': 'Close', 'volume': 'Volume'
        })
        df = df.set_index('Date')
        df = df[['Open', 'High', 'Low', 'Close', 'Volume']]
        df = df.dropna()

        bt = Backtest(df, StochasticRecovery, cash=1_000_000, commission=0.001, exclusive_orders=True)
        stats = bt.run()
        print(stats)

        all_results.append({
            'Strategy': 'CB07_S1_StochasticRecovery',
            'Batch': 7,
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
