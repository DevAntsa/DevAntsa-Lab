"""
CB09_S2_CCICascadeEntry
Enhancement of AdaptiveRegimeCCI with intelligent MAX_UNITS=2 usage.
Unit 1: Standard adaptive CCI recovery (regime-aware -60/-10 or -80/-15).
Unit 2: If already holding Unit 1 and CCI re-dips below oversold + recovers AGAIN,
add second unit at potentially better price.
This maximizes capital deployment without adding a second signal family.
Gates: Close > SMA200 + ADX < 28. No EMA50 gate (proven harmful for adaptive CCI).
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

def calc_atr_percentile(high, low, close, atr_period=14, pctile_window=100):
    atr = calc_atr(high, low, close, atr_period)
    pctile = atr.rolling(pctile_window).apply(
        lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False
    )
    return pctile

def calc_sma(close, period=200):
    return pd.Series(close).rolling(period).mean()


# ========== STRATEGY ==========

class CCICascadeEntry(Strategy):
    # Parameters
    RISK_PCT = 0.02       # 2% risk per unit (B8 proven)
    MAX_UNITS = 2
    STOP_MULT = 1.5
    MAX_HOLD = 12
    ADX_CEIL = 28
    CCI_LOOKBACK = 5

    # Adaptive CCI thresholds (B8 record config)
    ATR_PCTILE_THRESH = 40
    CCI_OVERSOLD_QUIET = -60
    CCI_RECOVERY_QUIET = -10
    CCI_OVERSOLD_VOL = -80
    CCI_RECOVERY_VOL = -15

    # Cascade: min bars between Unit 1 and Unit 2 entry
    CASCADE_MIN_BARS = 3  # must hold at least 3 bars before adding Unit 2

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
        self.cci_min5 = self.I(calc_cci_min, self.data.High, self.data.Low, self.data.Close, 20, self.CCI_LOOKBACK)
        self.atr_pctile = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, 14, 100)

        # State tracking
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trail_stop = 0.0
        self.bars_held = 0
        self.units_filled = 0
        self.entry_atr = 0.0
        self.avg_entry = 0.0  # weighted average entry for multi-unit

    def next(self):
        # NaN guard
        if (self.atr[-1] is None or self.atr[-1] != self.atr[-1] or self.atr[-1] <= 0 or
            self.adx[-1] != self.adx[-1] or self.sma200[-1] != self.sma200[-1] or
            self.cci[-1] != self.cci[-1] or self.cci_min5[-1] != self.cci_min5[-1] or
            self.rsi[-1] != self.rsi[-1] or
            self.atr_pctile[-1] != self.atr_pctile[-1]):
            return

        price = self.data.Close[-1]

        # ---- EXIT LOGIC ----
        if self.position.is_long:
            self.bars_held += 1

            ref_price = self.avg_entry if self.avg_entry > 0 else self.entry_price
            r_multiple = (price - ref_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0

            if r_multiple >= self.TRAIL_THRESH2:
                trail_mult = self.TRAIL_R2
            elif r_multiple >= self.TRAIL_THRESH1:
                trail_mult = self.TRAIL_R1
            else:
                trail_mult = self.TRAIL_R0
            new_trail = price - trail_mult * self.atr[-1]

            if r_multiple >= 1.0:
                new_trail = max(new_trail, ref_price)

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
                pl_pct = (price - ref_price) / ref_price * 100 if ref_price > 0 else 0
                print(f"  EXIT {exit_reason} | PL: {pl_pct:+.2f}% | Bars: {self.bars_held} | Units: {self.units_filled}")
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trail_stop = 0.0
                self.bars_held = 0
                self.units_filled = 0
                self.entry_atr = 0.0
                self.avg_entry = 0.0
                return

            # ---- UNIT 2 CASCADE ENTRY (while holding) ----
            if self.units_filled == 1 and self.bars_held >= self.CASCADE_MIN_BARS:
                # Same gates must still hold + price must be below entry (true dip)
                if price > self.sma200[-1] and self.adx[-1] < self.ADX_CEIL and price < self.entry_price:
                    # Get regime-adaptive thresholds
                    atr_pct = self.atr_pctile[-1]
                    if atr_pct < self.ATR_PCTILE_THRESH:
                        cci_oversold = self.CCI_OVERSOLD_QUIET
                        cci_recovery = self.CCI_RECOVERY_QUIET
                    else:
                        cci_oversold = self.CCI_OVERSOLD_VOL
                        cci_recovery = self.CCI_RECOVERY_VOL

                    # CCI must have re-dipped below oversold AND recovered again
                    if self.cci_min5[-1] < cci_oversold and self.cci[-1] > cci_recovery:
                        atr_val = self.atr[-1]
                        stop_dist = self.STOP_MULT * atr_val
                        if stop_dist > 0:
                            raw_size = self.RISK_PCT / (stop_dist / price)
                            size = max(0.01, min(0.5, raw_size))
                            if 0 < size < 1:
                                self.buy(size=size)
                                # Update average entry
                                self.avg_entry = (self.entry_price + price) / 2.0
                                # Update stop to the tighter of the two
                                new_stop = price - stop_dist
                                self.stop_price = max(self.stop_price, new_stop)
                                self.units_filled = 2
                                regime = "QUIET" if atr_pct < self.ATR_PCTILE_THRESH else "VOL"
                                print(f"  CASCADE | Price: {price:.2f} | AvgEntry: {self.avg_entry:.2f} | CCI: {self.cci[-1]:.1f} | Regime: {regime} | Unit: 2")
            return

        # ---- UNIT 1 ENTRY LOGIC ----
        if self.units_filled >= self.MAX_UNITS:
            return

        # Gate 1: Close > SMA200
        if price <= self.sma200[-1]:
            return
        # Gate 2: ADX < 28
        if self.adx[-1] >= self.ADX_CEIL:
            return

        # Adaptive CCI thresholds
        atr_pct = self.atr_pctile[-1]
        if atr_pct < self.ATR_PCTILE_THRESH:
            cci_oversold = self.CCI_OVERSOLD_QUIET
            cci_recovery = self.CCI_RECOVERY_QUIET
        else:
            cci_oversold = self.CCI_OVERSOLD_VOL
            cci_recovery = self.CCI_RECOVERY_VOL

        # Signal: CCI was below oversold within 5 bars AND now above recovery
        if self.cci_min5[-1] >= cci_oversold:
            return
        if self.cci[-1] <= cci_recovery:
            return

        # ---- EXECUTE UNIT 1 ENTRY ----
        atr_val = self.atr[-1]
        stop_dist = self.STOP_MULT * atr_val
        if stop_dist <= 0:
            return

        raw_size = self.RISK_PCT / (stop_dist / price)
        size = max(0.01, min(0.5, raw_size))

        if 0 < size < 1:
            self.buy(size=size)
            self.entry_price = price
            self.avg_entry = price
            self.entry_atr = atr_val
            self.stop_price = price - stop_dist
            self.trail_stop = price - self.TRAIL_R0 * atr_val
            self.bars_held = 0
            self.units_filled = 1
            regime = "QUIET" if atr_pct < self.ATR_PCTILE_THRESH else "VOL"
            print(f"  ENTRY | Price: {price:.2f} | Stop: {self.stop_price:.2f} | CCI: {self.cci[-1]:.1f} | ATRpct: {atr_pct:.0f} | Regime: {regime} | Unit: 1")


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
        print(f"  BACKTESTING: CCICascadeEntry on {asset}")
        print(f"{'='*60}")

        df = pd.read_csv(fpath, parse_dates=['datetime'])
        df = df.rename(columns={
            'datetime': 'Date', 'open': 'Open', 'high': 'High',
            'low': 'Low', 'close': 'Close', 'volume': 'Volume'
        })
        df = df.set_index('Date')
        df = df[['Open', 'High', 'Low', 'Close', 'Volume']]
        df = df.dropna()

        bt = Backtest(df, CCICascadeEntry, cash=1_000_000, commission=0.001, exclusive_orders=True)
        stats = bt.run()
        print(stats)

        all_results.append({
            'Strategy': 'CB09_S2_CCICascadeEntry',
            'Batch': 9,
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
