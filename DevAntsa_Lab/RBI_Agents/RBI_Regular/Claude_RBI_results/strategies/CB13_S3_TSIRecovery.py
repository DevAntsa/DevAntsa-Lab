"""
CB13_S3_TSIRecovery
True Strength Index (TSI) recovery as entry signal instead of CCI.
Tests cross-asset generalization -- BTC/ETH may respond better to TSI.

TSI(25,13) double-smooths momentum, measuring "quality of momentum change"
rather than CCI's "deviation from mean." TSI was partially validated in B5 S2
(BTC +33%, S=0.63, 106 trades -- best non-CCI BTC result ever).

Entry CHANGED: TSI recovery from oversold zone.
Exit: IDENTICAL to record (time-decay trail + hybrid CCI/RSI + 0.8R BE).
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
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tp = (h + l + c) / 3
    sma_tp = tp.rolling(period).mean()
    mean_dev = tp.rolling(period).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    cci = (tp - sma_tp) / (0.015 * mean_dev.clip(lower=0.0001))
    return cci

def calc_tsi(close, long_period=25, short_period=13):
    """True Strength Index: double-smoothed momentum"""
    c = pd.Series(close)
    delta = c.diff()
    # Double smooth the price change
    smooth1 = delta.ewm(span=long_period, adjust=False).mean()
    double_smooth = smooth1.ewm(span=short_period, adjust=False).mean()
    # Double smooth the absolute price change
    abs_smooth1 = delta.abs().ewm(span=long_period, adjust=False).mean()
    abs_double_smooth = abs_smooth1.ewm(span=short_period, adjust=False).mean()
    tsi = 100 * double_smooth / abs_double_smooth.clip(lower=0.0001)
    return tsi

def calc_tsi_min(close, long_period=25, short_period=13, lookback=5):
    tsi = calc_tsi(close, long_period, short_period)
    return tsi.rolling(lookback).min()

def calc_tsi_shift(close, long_period=25, short_period=13, shift=2):
    tsi = calc_tsi(close, long_period, short_period)
    return tsi.shift(shift)

def calc_atr_percentile(high, low, close, atr_period=14, pctile_window=100):
    atr = calc_atr(high, low, close, atr_period)
    pctile = atr.rolling(pctile_window).apply(
        lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False
    )
    return pctile

def calc_sma(close, period=200):
    return pd.Series(close).rolling(period).mean()


# ========== STRATEGY ==========

class TSIRecovery(Strategy):
    RISK_PCT = 0.02
    MAX_UNITS = 2
    STOP_MULT = 1.5
    ADX_CEIL = 28
    TSI_LOOKBACK = 10

    ATR_PCTILE_THRESH = 40

    # TSI ENTRY THRESHOLDS (regime-adaptive)
    TSI_OVERSOLD_QUIET = -8
    TSI_RECOVERY_QUIET = 0
    TSI_OVERSOLD_VOL = -15
    TSI_RECOVERY_VOL = -5

    TSI_VELOCITY = 2
    TSI_VEL_BARS = 2

    # TIME-DECAY TRAILING STOP (from record)
    QUIET_TRAIL_START = 2.0
    QUIET_TRAIL_END = 0.5
    QUIET_MAX_HOLD = 12
    VOL_TRAIL_START = 2.5
    VOL_TRAIL_END = 0.7
    VOL_MAX_HOLD = 13

    # HYBRID CCI+RSI EXITS (from record)
    QUIET_CCI_EXIT = 190
    QUIET_RSI_EXIT = 68
    VOL_CCI_EXIT = 260
    VOL_RSI_EXIT = 75

    BREAKEVEN_R = 0.8

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, 20)
        self.tsi = self.I(calc_tsi, self.data.Close, 25, 13)
        self.tsi_min5 = self.I(calc_tsi_min, self.data.Close, 25, 13, self.TSI_LOOKBACK)
        self.tsi_prev = self.I(calc_tsi_shift, self.data.Close, 25, 13, self.TSI_VEL_BARS)
        self.atr_pctile = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, 14, 100)

        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trail_stop = 0.0
        self.bars_held = 0
        self.units_filled = 0
        self.entry_atr = 0.0
        self.entry_regime = "QUIET"

    def next(self):
        if (self.atr[-1] is None or self.atr[-1] != self.atr[-1] or self.atr[-1] <= 0 or
            self.adx[-1] != self.adx[-1] or self.sma200[-1] != self.sma200[-1] or
            self.cci[-1] != self.cci[-1] or self.rsi[-1] != self.rsi[-1] or
            self.tsi[-1] != self.tsi[-1] or self.tsi_min5[-1] != self.tsi_min5[-1] or
            self.tsi_prev[-1] != self.tsi_prev[-1] or
            self.atr_pctile[-1] != self.atr_pctile[-1]):
            return

        price = self.data.Close[-1]

        # ---- EXIT LOGIC (identical to record: time-decay trail + hybrid CCI/RSI) ----
        if self.position.is_long:
            self.bars_held += 1

            if self.entry_regime == "QUIET":
                trail_start = self.QUIET_TRAIL_START
                trail_end = self.QUIET_TRAIL_END
                max_hold = self.QUIET_MAX_HOLD
                cci_exit = self.QUIET_CCI_EXIT
                rsi_exit = self.QUIET_RSI_EXIT
            else:
                trail_start = self.VOL_TRAIL_START
                trail_end = self.VOL_TRAIL_END
                max_hold = self.VOL_MAX_HOLD
                cci_exit = self.VOL_CCI_EXIT
                rsi_exit = self.VOL_RSI_EXIT

            decay_frac = min(self.bars_held / max(max_hold, 1), 1.0)
            trail_mult = trail_start - (trail_start - trail_end) * decay_frac

            new_trail = price - trail_mult * self.atr[-1]

            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0
            if r_multiple >= self.BREAKEVEN_R:
                new_trail = max(new_trail, self.entry_price)

            self.trail_stop = max(self.trail_stop, new_trail)

            exit_reason = None
            if price <= self.stop_price:
                exit_reason = "STOP"
            elif price <= self.trail_stop:
                exit_reason = "TRAIL"
            elif self.cci[-1] > cci_exit:
                exit_reason = f"CCI>{cci_exit}"
            elif self.rsi[-1] > rsi_exit:
                exit_reason = f"RSI>{rsi_exit}"
            elif price < self.sma200[-1]:
                exit_reason = "SMA200"
            elif self.bars_held >= max_hold:
                exit_reason = "MAX_HOLD"

            if exit_reason:
                self.position.close()
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  EXIT {exit_reason} | PL: {pl_pct:+.2f}% | Bars: {self.bars_held} | TSI: {self.tsi[-1]:.1f} | Trail: {trail_mult:.2f}x")
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trail_stop = 0.0
                self.bars_held = 0
                self.units_filled = 0
                self.entry_atr = 0.0
                self.entry_regime = "QUIET"
            return

        # ---- ENTRY LOGIC (TSI recovery instead of CCI) ----
        if self.units_filled >= self.MAX_UNITS:
            return
        if price <= self.sma200[-1]:
            return
        if self.adx[-1] >= self.ADX_CEIL:
            return

        atr_pct = self.atr_pctile[-1]
        if atr_pct < self.ATR_PCTILE_THRESH:
            tsi_oversold = self.TSI_OVERSOLD_QUIET
            tsi_recovery = self.TSI_RECOVERY_QUIET
            regime = "QUIET"
        else:
            tsi_oversold = self.TSI_OVERSOLD_VOL
            tsi_recovery = self.TSI_RECOVERY_VOL
            regime = "VOL"

        # TSI must have been oversold within lookback window
        if self.tsi_min5[-1] >= tsi_oversold:
            return
        # TSI must now be recovering (above recovery threshold)
        if self.tsi[-1] <= tsi_recovery:
            return

        # TSI velocity check
        tsi_delta = self.tsi[-1] - self.tsi_prev[-1]
        if tsi_delta < self.TSI_VELOCITY:
            return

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
            if regime == "QUIET":
                self.trail_stop = price - self.QUIET_TRAIL_START * atr_val
            else:
                self.trail_stop = price - self.VOL_TRAIL_START * atr_val
            self.bars_held = 0
            self.units_filled += 1
            self.entry_regime = regime
            print(f"  ENTRY | Price: {price:.2f} | Stop: {self.stop_price:.2f} | TSI: {self.tsi[-1]:.1f} | Regime: {regime}")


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
        print(f"  BACKTESTING: TSIRecovery on {asset}")
        print(f"{'='*60}")

        df = pd.read_csv(fpath, parse_dates=['datetime'])
        df = df.rename(columns={
            'datetime': 'Date', 'open': 'Open', 'high': 'High',
            'low': 'Low', 'close': 'Close', 'volume': 'Volume'
        })
        df = df.set_index('Date')
        df = df[['Open', 'High', 'Low', 'Close', 'Volume']]
        df = df.dropna()

        bt = Backtest(df, TSIRecovery, cash=1_000_000, commission=0.001, exclusive_orders=True)
        stats = bt.run()
        print(stats)

        all_results.append({
            'Strategy': 'CB13_S3_TSIRecovery',
            'Batch': 13,
            'Asset': asset,
            'Return%': round(stats['Return [%]'], 2),
            'Sharpe': round(stats['Sharpe Ratio'], 4) if pd.notna(stats['Sharpe Ratio']) else 0,
            'MaxDD%': round(stats['Max. Drawdown [%]'], 2),
            'Trades': stats['# Trades'],
            'WinRate%': round(stats['Win Rate [%]'], 2) if pd.notna(stats['Win Rate [%]']) else 0,
            'Expectancy%': round(stats['Expectancy [%]'], 2) if pd.notna(stats['Expectancy [%]']) else 0,
        })

    results_df = pd.DataFrame(all_results)
    csv_path = os.path.join(RESULTS_DIR, 'backtest_stats.csv')
    if os.path.exists(csv_path):
        results_df.to_csv(csv_path, mode='a', header=False, index=False)
    else:
        results_df.to_csv(csv_path, index=False)

    print("\n\n=== SUMMARY ===")
    for r in all_results:
        print(f"  {r['Asset']}: Ret={r['Return%']:.1f}%, S={r['Sharpe']:.2f}, DD={r['MaxDD%']:.1f}%, Trades={r['Trades']}, WR={r['WinRate%']:.1f}%")
