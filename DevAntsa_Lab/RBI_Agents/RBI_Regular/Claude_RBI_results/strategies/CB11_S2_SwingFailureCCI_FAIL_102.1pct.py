"""
CB11_S2_SwingFailureCCI
SMC Swing Failure Pattern + CCI recovery.
Price drops to/below the N-bar low (liquidity sweep), then recovers above it
within RECLAIM_BARS bars. CCI must also show recovery from oversold.
This targets the exact bottom of sideways oscillations where stop hunts
create the best mean reversion entries.
Gates: Close > SMA200 + ADX < 28
Signal: Swing failure (new low + reclaim) + adaptive CCI recovery + velocity filter
Exit: Asymmetric regime exits (proven record config)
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

def calc_cci_min(high, low, close, period=20, lookback=5):
    cci = calc_cci(high, low, close, period)
    return cci.rolling(lookback).min()

def calc_cci_shift(high, low, close, period=20, shift=2):
    cci = calc_cci(high, low, close, period)
    return cci.shift(shift)

def calc_atr_percentile(high, low, close, atr_period=14, pctile_window=100):
    atr = calc_atr(high, low, close, atr_period)
    pctile = atr.rolling(pctile_window).apply(
        lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False
    )
    return pctile

def calc_sma(close, period=200):
    return pd.Series(close).rolling(period).mean()

def calc_rolling_low(low, period=10):
    """Rolling N-bar low for swing failure detection"""
    return pd.Series(low).rolling(period).min()

def calc_rolling_low_shifted(low, period=10):
    """Shifted rolling low -- the swing low BEFORE current bar's window"""
    return pd.Series(low).rolling(period).min().shift(1)


# ========== STRATEGY ==========

class SwingFailureCCI(Strategy):
    RISK_PCT = 0.02
    MAX_UNITS = 2
    STOP_MULT = 1.5
    ADX_CEIL = 28
    CCI_LOOKBACK = 5

    ATR_PCTILE_THRESH = 40
    CCI_OVERSOLD_QUIET = -60
    CCI_RECOVERY_QUIET = -10
    CCI_OVERSOLD_VOL = -80
    CCI_RECOVERY_VOL = -15

    CCI_VELOCITY = 70
    CCI_VEL_BARS = 2

    # Swing failure parameters
    SWING_PERIOD = 5       # N-bar low lookback for swing detection
    RECLAIM_BARS = 10      # Low must have been touched/breached within last N bars

    # Asymmetric exits (record config)
    QUIET_RSI_EXIT = 68
    QUIET_MAX_HOLD = 12
    QUIET_TRAIL_R0 = 1.8
    QUIET_TRAIL_R1 = 1.5
    QUIET_TRAIL_R2 = 1.2

    VOL_RSI_EXIT = 75
    VOL_MAX_HOLD = 13
    VOL_TRAIL_R0 = 2.5
    VOL_TRAIL_R1 = 2.0
    VOL_TRAIL_R2 = 1.5

    TRAIL_THRESH1 = 1.0
    TRAIL_THRESH2 = 2.5

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, 20)
        self.cci_min5 = self.I(calc_cci_min, self.data.High, self.data.Low, self.data.Close, 20, self.CCI_LOOKBACK)
        self.cci_prev = self.I(calc_cci_shift, self.data.High, self.data.Low, self.data.Close, 20, self.CCI_VEL_BARS)
        self.atr_pctile = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, 14, 100)

        # Swing failure detection: rolling low and shifted rolling low
        self.swing_low = self.I(calc_rolling_low, self.data.Low, self.SWING_PERIOD)
        self.swing_low_prev = self.I(calc_rolling_low_shifted, self.data.Low, self.SWING_PERIOD)

        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trail_stop = 0.0
        self.bars_held = 0
        self.units_filled = 0
        self.entry_atr = 0.0
        self.entry_regime = "QUIET"
        # Track recent lows for swing failure
        self.recent_low_touch = 0  # bars since last low touch/breach

    def next(self):
        if (self.atr[-1] is None or self.atr[-1] != self.atr[-1] or self.atr[-1] <= 0 or
            self.adx[-1] != self.adx[-1] or self.sma200[-1] != self.sma200[-1] or
            self.cci[-1] != self.cci[-1] or self.cci_min5[-1] != self.cci_min5[-1] or
            self.rsi[-1] != self.rsi[-1] or
            self.atr_pctile[-1] != self.atr_pctile[-1] or
            self.cci_prev[-1] != self.cci_prev[-1] or
            self.swing_low[-1] != self.swing_low[-1] or
            self.swing_low_prev[-1] != self.swing_low_prev[-1]):
            return

        price = self.data.Close[-1]
        current_low = self.data.Low[-1]

        # Track swing failure: did price touch/breach the rolling N-bar low recently?
        # A "touch" = current bar low is within 0.2% of the rolling low, or breached below
        swing_low_val = self.swing_low_prev[-1]  # use shifted to avoid look-ahead
        if swing_low_val > 0 and current_low <= swing_low_val * 1.002:
            self.recent_low_touch = 0  # reset counter - low touched THIS bar
        else:
            self.recent_low_touch += 1

        # ---- EXIT LOGIC (regime-adaptive) ----
        if self.position.is_long:
            self.bars_held += 1

            if self.entry_regime == "QUIET":
                rsi_exit = self.QUIET_RSI_EXIT
                max_hold = self.QUIET_MAX_HOLD
                trail_r0 = self.QUIET_TRAIL_R0
                trail_r1 = self.QUIET_TRAIL_R1
                trail_r2 = self.QUIET_TRAIL_R2
            else:
                rsi_exit = self.VOL_RSI_EXIT
                max_hold = self.VOL_MAX_HOLD
                trail_r0 = self.VOL_TRAIL_R0
                trail_r1 = self.VOL_TRAIL_R1
                trail_r2 = self.VOL_TRAIL_R2

            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0

            if r_multiple >= self.TRAIL_THRESH2:
                trail_mult = trail_r2
            elif r_multiple >= self.TRAIL_THRESH1:
                trail_mult = trail_r1
            else:
                trail_mult = trail_r0
            new_trail = price - trail_mult * self.atr[-1]

            if r_multiple >= 1.0:
                new_trail = max(new_trail, self.entry_price)

            self.trail_stop = max(self.trail_stop, new_trail)

            exit_reason = None
            if price <= self.stop_price:
                exit_reason = "STOP"
            elif price <= self.trail_stop:
                exit_reason = "TRAIL"
            elif self.rsi[-1] > rsi_exit:
                exit_reason = f"RSI>{rsi_exit}"
            elif price < self.sma200[-1]:
                exit_reason = "SMA200"
            elif self.bars_held >= max_hold:
                exit_reason = "MAX_HOLD"

            if exit_reason:
                self.position.close()
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  EXIT {exit_reason} | PL: {pl_pct:+.2f}% | Bars: {self.bars_held} | Regime: {self.entry_regime}")
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trail_stop = 0.0
                self.bars_held = 0
                self.units_filled = 0
                self.entry_atr = 0.0
                self.entry_regime = "QUIET"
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

        # Gate 3 (NEW): Swing failure -- price must have touched/breached N-bar low
        # within last RECLAIM_BARS bars, AND price has now recovered above the low
        if self.recent_low_touch > self.RECLAIM_BARS:
            return  # No recent swing low touch
        if price <= swing_low_val:
            return  # Still below the low, not yet reclaimed

        # Adaptive regime CCI thresholds
        atr_pct = self.atr_pctile[-1]
        if atr_pct < self.ATR_PCTILE_THRESH:
            cci_oversold = self.CCI_OVERSOLD_QUIET
            cci_recovery = self.CCI_RECOVERY_QUIET
            regime = "QUIET"
        else:
            cci_oversold = self.CCI_OVERSOLD_VOL
            cci_recovery = self.CCI_RECOVERY_VOL
            regime = "VOL"

        # CCI recovery signal
        if self.cci_min5[-1] >= cci_oversold:
            return
        if self.cci[-1] <= cci_recovery:
            return

        # Velocity filter
        cci_delta = self.cci[-1] - self.cci_prev[-1]
        if cci_delta < self.CCI_VELOCITY:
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
            if regime == "QUIET":
                self.trail_stop = price - self.QUIET_TRAIL_R0 * atr_val
            else:
                self.trail_stop = price - self.VOL_TRAIL_R0 * atr_val
            self.bars_held = 0
            self.units_filled += 1
            self.entry_regime = regime
            print(f"  ENTRY | Price: {price:.2f} | Stop: {self.stop_price:.2f} | CCI: {self.cci[-1]:.1f} | SwingLow: {swing_low_val:.2f} | LowAge: {self.recent_low_touch} | Regime: {regime}")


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
        print(f"  BACKTESTING: SwingFailureCCI on {asset}")
        print(f"{'='*60}")

        df = pd.read_csv(fpath, parse_dates=['datetime'])
        df = df.rename(columns={
            'datetime': 'Date', 'open': 'Open', 'high': 'High',
            'low': 'Low', 'close': 'Close', 'volume': 'Volume'
        })
        df = df.set_index('Date')
        df = df[['Open', 'High', 'Low', 'Close', 'Volume']]
        df = df.dropna()

        bt = Backtest(df, SwingFailureCCI, cash=1_000_000, commission=0.001, exclusive_orders=True)
        stats = bt.run()
        print(stats)

        all_results.append({
            'Strategy': 'CB11_S2_SwingFailureCCI',
            'Batch': 11,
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
