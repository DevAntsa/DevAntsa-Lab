"""
CB31_S3_ConfirmationDelay
Entry confirmation delay: wait 1 bar after signal fires before entering.
On bar N: signal fires (CCI crosses recovery) -> set pending.
On bar N+1: if CCI still > CONFIRM_FLOOR -> enter. Else cancel.
Thesis: false CCI recoveries reverse within 1 bar, real ones hold.
Same confirmation for WR and ROC. BTC_CROSS exempt (already rare).
All other architecture identical to record CB29_S2.
CRITICAL: exclusive_orders=False for partial close support.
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
    return calc_cci(high, low, close, period).rolling(lookback).min()

def calc_cci_shift(high, low, close, period=20, shift=2):
    return calc_cci(high, low, close, period).shift(shift)

def calc_atr_percentile(high, low, close, atr_period=14, pctile_window=100):
    atr = calc_atr(high, low, close, atr_period)
    return atr.rolling(pctile_window).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False)

def calc_sma(close, period=200):
    return pd.Series(close).rolling(period).mean()

def calc_williams_r(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    hh = h.rolling(period).max(); ll = l.rolling(period).min()
    return -100 * (hh - c) / (hh - ll).clip(lower=0.0001)

def calc_wr_min(high, low, close, wr_period=14, lookback=5):
    return calc_williams_r(high, low, close, wr_period).rolling(lookback).min()

def calc_roc(close, period=10):
    c = pd.Series(close)
    return ((c - c.shift(period)) / c.shift(period).clip(lower=0.0001)) * 100

def calc_roc_percentile(close, roc_period=10, pctile_window=100):
    roc = calc_roc(close, roc_period)
    return roc.rolling(pctile_window).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False)

def calc_roc_pctile_min(close, roc_period=10, pctile_window=100, lookback=5):
    return calc_roc_percentile(close, roc_period, pctile_window).rolling(lookback).min()


# ========== STRATEGY ==========

class ConfirmationDelay(Strategy):
    CCI_RISK = 0.02
    WR_RISK = 0.01
    ROC_RISK = 0.005
    BTC_CROSS_RISK = 0.005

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

    WR_OVERSOLD_QUIET = -70
    WR_RECOVERY_QUIET = -30
    WR_OVERSOLD_VOL = -75
    WR_RECOVERY_VOL = -35

    ROC_OVERSOLD_QUIET = 15
    ROC_RECOVERY_QUIET = 60
    ROC_OVERSOLD_VOL = 12
    ROC_RECOVERY_VOL = 55

    BTC_CCI_OVERSOLD = -100
    BTC_CCI_RECOVERY = -10
    BTC_CCI_VELOCITY = 120

    # CONFIRMATION DELAY: thresholds for bar N+1
    CCI_CONFIRM_FLOOR = -15   # CCI must stay above this 1 bar later
    WR_CONFIRM_FLOOR = -35    # WR must stay above this 1 bar later
    ROC_CONFIRM_FLOOR = 55    # ROC pctile must stay above this 1 bar later

    SLOW_CCI_PERIOD = 60
    SLOW_CCI_FLOOR = -20

    QUIET_TRAIL_START = 2.0
    QUIET_TRAIL_END = 0.5
    QUIET_MAX_HOLD = 12
    VOL_TRAIL_START = 2.5
    VOL_TRAIL_END = 0.7
    VOL_MAX_HOLD = 13

    QUIET_CCI_EXIT = 190
    QUIET_RSI_EXIT = 68
    VOL_CCI_EXIT = 260
    VOL_RSI_EXIT = 75

    BREAKEVEN_R = 0.8
    QUIET_ATR_TARGET = 1.5
    VOL_ATR_TARGET = 2.5

    WINNER_EXTEND_QUIET = 18
    WINNER_EXTEND_VOL = 20
    WINNER_R_THRESH = 0.3

    DEEP_LOSER_BAR = 7
    DEEP_LOSER_R = -0.9
    MOD_LOSER_BAR = 10
    MOD_LOSER_R = 0.0
    TREAD_LOSER_BAR = 99
    TREAD_LOSER_R = 0.3

    STAGE1_R = 1.5
    STAGE1_PORTION = 0.35
    STAGE2_R = 2.5
    STAGE2_PORTION = 0.40
    STAGE3_R = 3.5
    STAGE3_PORTION = 0.50
    PARTIAL_EXTEND_BARS = 4

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, 20)
        self.cci_min5 = self.I(calc_cci_min, self.data.High, self.data.Low, self.data.Close, 20, self.CCI_LOOKBACK)
        self.cci_prev = self.I(calc_cci_shift, self.data.High, self.data.Low, self.data.Close, 20, self.CCI_VEL_BARS)
        self.atr_pctile = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, 14, 100)
        self.slow_cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, self.SLOW_CCI_PERIOD)
        self.wr = self.I(calc_williams_r, self.data.High, self.data.Low, self.data.Close, 14)
        self.wr_min5 = self.I(calc_wr_min, self.data.High, self.data.Low, self.data.Close, 14, self.CCI_LOOKBACK)
        self.roc_pctile_ind = self.I(calc_roc_percentile, self.data.Close, 10, 100)
        self.roc_pctile_min = self.I(calc_roc_pctile_min, self.data.Close, 10, 100, self.CCI_LOOKBACK)

        self.has_btc_cross = hasattr(self.data, 'BTC_CCI')
        if self.has_btc_cross:
            self.btc_cci_ind = self.I(lambda x: pd.Series(x), self.data.BTC_CCI)
            self.btc_cci_min5_ind = self.I(lambda x: pd.Series(x), self.data.BTC_CCI_min5)
            self.btc_cci_prev_ind = self.I(lambda x: pd.Series(x), self.data.BTC_CCI_prev)

        self.entry_price = 0.0; self.stop_price = 0.0; self.trail_stop = 0.0
        self.bars_held = 0; self.units_filled = 0; self.entry_atr = 0.0
        self.entry_regime = "QUIET"; self.partial_stage = 0; self.entry_signal = "CCI"

        # Confirmation delay state
        self.pending_signal = None  # signal type waiting for confirmation
        self.pending_risk = 0.0
        self.pending_regime = "QUIET"

    def next(self):
        if (self.atr[-1] is None or self.atr[-1] != self.atr[-1] or self.atr[-1] <= 0 or
            self.adx[-1] != self.adx[-1] or self.sma200[-1] != self.sma200[-1] or
            self.cci[-1] != self.cci[-1] or self.cci_min5[-1] != self.cci_min5[-1] or
            self.rsi[-1] != self.rsi[-1] or self.atr_pctile[-1] != self.atr_pctile[-1] or
            self.cci_prev[-1] != self.cci_prev[-1] or self.slow_cci[-1] != self.slow_cci[-1] or
            self.wr[-1] != self.wr[-1] or self.wr_min5[-1] != self.wr_min5[-1] or
            self.roc_pctile_ind[-1] != self.roc_pctile_ind[-1] or self.roc_pctile_min[-1] != self.roc_pctile_min[-1]):
            return

        price = self.data.Close[-1]

        # ---- EXIT LOGIC ---- (identical to record)
        if self.position.is_long:
            self.bars_held += 1
            if self.entry_regime == "QUIET":
                trail_start, trail_end, base_max_hold = self.QUIET_TRAIL_START, self.QUIET_TRAIL_END, self.QUIET_MAX_HOLD
                cci_exit, rsi_exit = self.QUIET_CCI_EXIT, self.QUIET_RSI_EXIT
                winner_extend, atr_target = self.WINNER_EXTEND_QUIET, self.QUIET_ATR_TARGET
            else:
                trail_start, trail_end, base_max_hold = self.VOL_TRAIL_START, self.VOL_TRAIL_END, self.VOL_MAX_HOLD
                cci_exit, rsi_exit = self.VOL_CCI_EXIT, self.VOL_RSI_EXIT
                winner_extend, atr_target = self.WINNER_EXTEND_VOL, self.VOL_ATR_TARGET

            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0
            effective_max_hold = winner_extend if r_multiple > self.WINNER_R_THRESH else base_max_hold
            if self.partial_stage > 0: effective_max_hold += self.PARTIAL_EXTEND_BARS

            decay_frac = min(self.bars_held / max(base_max_hold, 1), 1.0)
            trail_mult = trail_start - (trail_start - trail_end) * decay_frac
            new_trail = price - trail_mult * self.atr[-1]
            if self.partial_stage > 0 or r_multiple >= self.BREAKEVEN_R:
                new_trail = max(new_trail, self.entry_price)
            self.trail_stop = max(self.trail_stop, new_trail)

            profit_in_atr = (price - self.entry_price) / max(self.atr[-1], 0.001) if self.atr[-1] > 0 else 0

            if self.partial_stage == 0 and r_multiple >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION); self.partial_stage = 1
                self.trail_stop = max(self.trail_stop, self.entry_price)
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  PARTIAL_S1 {self.STAGE1_PORTION:.0%} | PL: {pl_pct:+.2f}% | R: {r_multiple:.2f} | Bars: {self.bars_held}"); return
            if self.partial_stage == 1 and r_multiple >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION); self.partial_stage = 2
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  PARTIAL_S2 {self.STAGE2_PORTION:.0%}rem | PL: {pl_pct:+.2f}% | R: {r_multiple:.2f} | Bars: {self.bars_held}"); return
            if self.partial_stage == 2 and r_multiple >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION); self.partial_stage = 3
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  PARTIAL_S3 {self.STAGE3_PORTION:.0%}rem | PL: {pl_pct:+.2f}% | R: {r_multiple:.2f} | Bars: {self.bars_held}"); return

            exit_reason = None
            if price <= self.stop_price: exit_reason = "STOP"
            elif price <= self.trail_stop: exit_reason = "TRAIL"
            elif profit_in_atr >= atr_target: exit_reason = f"ATR_TARGET({atr_target:.1f}x)"
            elif self.cci[-1] > cci_exit: exit_reason = f"CCI>{cci_exit}"
            elif self.rsi[-1] > rsi_exit: exit_reason = f"RSI>{rsi_exit}"
            elif price < self.sma200[-1]: exit_reason = "SMA200"
            elif self.bars_held >= self.DEEP_LOSER_BAR and r_multiple <= self.DEEP_LOSER_R: exit_reason = "DEEP_CUT"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_multiple <= self.MOD_LOSER_R: exit_reason = "MOD_CUT"
            elif self.bars_held >= self.TREAD_LOSER_BAR and r_multiple <= self.TREAD_LOSER_R: exit_reason = "TREAD_CUT"
            elif self.bars_held >= effective_max_hold: exit_reason = f"MAX_HOLD({effective_max_hold})"

            if exit_reason:
                self.position.close()
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                stage_tag = f" [stage{self.partial_stage}]" if self.partial_stage > 0 else ""
                print(f"  EXIT {exit_reason}{stage_tag} | PL: {pl_pct:+.2f}% | Bars: {self.bars_held} | R: {r_multiple:.2f}")
                self.entry_price = 0.0; self.stop_price = 0.0; self.trail_stop = 0.0
                self.bars_held = 0; self.units_filled = 0; self.entry_atr = 0.0
                self.entry_regime = "QUIET"; self.partial_stage = 0
            return

        # ---- CHECK PENDING CONFIRMATION ----
        if self.pending_signal is not None:
            confirmed = False
            if self.pending_signal == "CCI":
                confirmed = self.cci[-1] > self.CCI_CONFIRM_FLOOR
            elif self.pending_signal == "WR":
                confirmed = self.wr[-1] > self.WR_CONFIRM_FLOOR
            elif self.pending_signal == "ROC":
                confirmed = self.roc_pctile_ind[-1] > self.ROC_CONFIRM_FLOOR

            if confirmed:
                # Execute the delayed entry
                atr_val = self.atr[-1]
                stop_dist = self.STOP_MULT * atr_val
                if stop_dist > 0:
                    raw_size = self.pending_risk / (stop_dist / price)
                    size = max(0.01, min(0.5, raw_size))
                    regime = self.pending_regime
                    if 0 < size < 1:
                        self.buy(size=size)
                        self.entry_price = price; self.entry_atr = atr_val
                        self.stop_price = price - stop_dist
                        self.trail_stop = price - (self.QUIET_TRAIL_START if regime == "QUIET" else self.VOL_TRAIL_START) * atr_val
                        self.bars_held = 0; self.units_filled += 1
                        self.entry_regime = regime; self.partial_stage = 0; self.entry_signal = self.pending_signal
                        print(f"  ENTRY [{self.pending_signal}+CONFIRM] | Price: {price:.2f} | Stop: {self.stop_price:.2f} | Risk: {self.pending_risk:.1%} | Regime: {regime}")
            else:
                print(f"  CANCEL [{self.pending_signal}] confirmation failed | CCI: {self.cci[-1]:.1f} | WR: {self.wr[-1]:.1f}")

            # Clear pending regardless
            self.pending_signal = None
            self.pending_risk = 0.0
            self.pending_regime = "QUIET"
            return  # Don't check for new signals on same bar as confirmation

        # ---- ENTRY LOGIC (signal detection -> set pending) ----
        if self.units_filled >= self.MAX_UNITS: return
        if price <= self.sma200[-1]: return
        if self.adx[-1] >= self.ADX_CEIL: return
        atr_pct = self.atr_pctile[-1]
        regime = "QUIET" if atr_pct < self.ATR_PCTILE_THRESH else "VOL"
        if self.slow_cci[-1] < self.SLOW_CCI_FLOOR: return

        signal = None
        risk_pct = 0

        # CCI signal -> pending confirmation
        if regime == "QUIET":
            cci_os, cci_rec = self.CCI_OVERSOLD_QUIET, self.CCI_RECOVERY_QUIET
        else:
            cci_os, cci_rec = self.CCI_OVERSOLD_VOL, self.CCI_RECOVERY_VOL
        if (self.cci_min5[-1] < cci_os and self.cci[-1] > cci_rec and
                (self.cci[-1] - self.cci_prev[-1]) >= self.CCI_VELOCITY):
            signal = "CCI"
            risk_pct = self.CCI_RISK

        # WR signal -> pending confirmation
        if signal is None:
            if regime == "QUIET":
                wr_os, wr_rec = self.WR_OVERSOLD_QUIET, self.WR_RECOVERY_QUIET
            else:
                wr_os, wr_rec = self.WR_OVERSOLD_VOL, self.WR_RECOVERY_VOL
            if self.wr_min5[-1] < wr_os and self.wr[-1] > wr_rec:
                signal = "WR"
                risk_pct = self.WR_RISK

        # ROC signal -> pending confirmation
        if signal is None:
            if regime == "QUIET":
                roc_os, roc_rec = self.ROC_OVERSOLD_QUIET, self.ROC_RECOVERY_QUIET
            else:
                roc_os, roc_rec = self.ROC_OVERSOLD_VOL, self.ROC_RECOVERY_VOL
            if self.roc_pctile_min[-1] < roc_os and self.roc_pctile_ind[-1] > roc_rec:
                signal = "ROC"
                risk_pct = self.ROC_RISK

        # BTC_CROSS signal -> IMMEDIATE entry (no confirmation, already rare)
        if signal is None and self.has_btc_cross:
            btc_cci = self.btc_cci_ind[-1]
            btc_cci_min = self.btc_cci_min5_ind[-1]
            btc_cci_prev = self.btc_cci_prev_ind[-1]
            if (btc_cci == btc_cci and btc_cci_min == btc_cci_min and btc_cci_prev == btc_cci_prev):
                if (btc_cci_min < self.BTC_CCI_OVERSOLD and btc_cci > self.BTC_CCI_RECOVERY and
                    (btc_cci - btc_cci_prev) >= self.BTC_CCI_VELOCITY):
                    signal = "BTC_CROSS"
                    risk_pct = self.BTC_CROSS_RISK
                    # Immediate entry for BTC_CROSS
                    atr_val = self.atr[-1]
                    stop_dist = self.STOP_MULT * atr_val
                    if stop_dist > 0:
                        raw_size = risk_pct / (stop_dist / price)
                        size = max(0.01, min(0.5, raw_size))
                        if 0 < size < 1:
                            self.buy(size=size)
                            self.entry_price = price; self.entry_atr = atr_val
                            self.stop_price = price - stop_dist
                            self.trail_stop = price - (self.QUIET_TRAIL_START if regime == "QUIET" else self.VOL_TRAIL_START) * atr_val
                            self.bars_held = 0; self.units_filled += 1
                            self.entry_regime = regime; self.partial_stage = 0; self.entry_signal = signal
                            print(f"  ENTRY [{signal}] | Price: {price:.2f} | Stop: {self.stop_price:.2f} | Risk: {risk_pct:.1%} | Regime: {regime}")
                    return

        if signal is None: return

        # Set pending for CCI/WR/ROC (will be confirmed next bar)
        self.pending_signal = signal
        self.pending_risk = risk_pct
        self.pending_regime = regime


# ========== EXECUTION ==========
if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    RESULTS_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results'

    btc_path = os.path.join(DATA_DIR, 'BTC-USD-4h.csv')
    btc_df = pd.read_csv(btc_path, parse_dates=['datetime'])
    btc_df = btc_df.rename(columns={'datetime': 'Date', 'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
    btc_df = btc_df.set_index('Date')

    btc_cci = calc_cci(btc_df['High'].values, btc_df['Low'].values, btc_df['Close'].values, 20)
    btc_cci_min5 = btc_cci.rolling(5).min(); btc_cci_prev = btc_cci.shift(2)
    btc_indicators = pd.DataFrame({'BTC_CCI': btc_cci.values, 'BTC_CCI_min5': btc_cci_min5.values, 'BTC_CCI_prev': btc_cci_prev.values}, index=btc_df.index)

    files = sorted(glob.glob(os.path.join(DATA_DIR, '*4h*.csv')))
    all_results = []

    for fpath in files:
        fname = os.path.basename(fpath); asset = fname.replace('.csv', ''); is_btc = 'BTC' in asset
        print(f"\n{'='*60}\n  BACKTESTING: ConfirmationDelay on {asset}\n{'='*60}")

        df = pd.read_csv(fpath, parse_dates=['datetime'])
        df = df.rename(columns={'datetime': 'Date', 'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
        df = df.set_index('Date'); df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()
        if not is_btc:
            df = df.join(btc_indicators, how='left')
            df['BTC_CCI'] = df['BTC_CCI'].fillna(0); df['BTC_CCI_min5'] = df['BTC_CCI_min5'].fillna(0); df['BTC_CCI_prev'] = df['BTC_CCI_prev'].fillna(0)

        bt = Backtest(df, ConfirmationDelay, cash=1_000_000, commission=0.001, exclusive_orders=False)
        stats = bt.run(); print(stats)
        all_results.append({'Strategy': 'CB31_S3_ConfirmationDelay', 'Batch': 31, 'Asset': asset,
            'Return%': round(stats['Return [%]'], 2), 'Sharpe': round(stats['Sharpe Ratio'], 4) if pd.notna(stats['Sharpe Ratio']) else 0,
            'MaxDD%': round(stats['Max. Drawdown [%]'], 2), 'Trades': stats['# Trades'],
            'WinRate%': round(stats['Win Rate [%]'], 2) if pd.notna(stats['Win Rate [%]']) else 0,
            'Expectancy%': round(stats['Expectancy [%]'], 2) if pd.notna(stats['Expectancy [%]']) else 0})

    results_df = pd.DataFrame(all_results)
    csv_path = os.path.join(RESULTS_DIR, 'backtest_stats.csv')
    if os.path.exists(csv_path): results_df.to_csv(csv_path, mode='a', header=False, index=False)
    else: results_df.to_csv(csv_path, index=False)
    print("\n\n=== SUMMARY ===")
    for r in all_results:
        print(f"  {r['Asset']}: Ret={r['Return%']:.1f}%, S={r['Sharpe']:.2f}, DD={r['MaxDD%']:.1f}%, Trades={r['Trades']}, WR={r['WinRate%']:.1f}%")
