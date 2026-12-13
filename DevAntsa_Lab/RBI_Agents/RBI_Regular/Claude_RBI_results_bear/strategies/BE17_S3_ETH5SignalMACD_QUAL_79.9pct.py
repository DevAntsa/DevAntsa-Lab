"""
BE17_S3_ETH5SignalMACD -- 5-signal ETH bear SHORT portfolio.

Add MACD Histogram Decline as 5th entry signal to 4-signal portfolio.
From B5: MACDDecayBear standalone ETH S=1.29, +64.6%, 260 trades.
MACD histogram declining from peak + structural breakdown + volume.

Base: BE17_S3_ETH5SignalMACD (RECORD #8, comp 92.8)
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import warnings
warnings.filterwarnings('ignore')


# -- Helper functions ----------------------------------------------------------

def calc_sma(data, period):
    s = pd.Series(data)
    return s.rolling(period, min_periods=period).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    return tr.rolling(period, min_periods=period).mean()

def calc_atr_percentile(high, low, close, atr_period=14, lookback=100):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period, min_periods=atr_period).mean()
    pct = atr.rolling(lookback, min_periods=lookback).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1])
    return pct

def calc_roc(data, period=10):
    s = pd.Series(data)
    return ((s - s.shift(period)) / s.shift(period)) * 100

def calc_roc_shifted(data, period, shift):
    roc = calc_roc(data, period)
    return roc.shift(shift)

def calc_roc_long(data, period):
    s = pd.Series(data)
    return ((s - s.shift(period)) / s.shift(period)) * 100

def calc_shifted_low(low, shift_bars):
    s = pd.Series(low)
    return s.shift(shift_bars)

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)

def RSI(data, period=14):
    s = pd.Series(data)
    delta = s.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.ewm(alpha=1/period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def calc_rsi_shifted(data, period, shift):
    rsi = RSI(data, period)
    return rsi.shift(shift)

def calc_adx(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    plus_dm = h.diff()
    minus_dm = -l.diff()
    plus_dm[plus_dm < 0] = 0
    minus_dm[minus_dm < 0] = 0
    mask = plus_dm > minus_dm
    plus_dm[~mask] = 0
    minus_dm[mask] = 0
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/period, min_periods=period).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr)
    minus_di = 100 * (minus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = dx.ewm(alpha=1/period, min_periods=period).mean()
    return adx

def calc_rolling_max_high(high, window_start, window_end):
    h = pd.Series(high)
    rolled = h.shift(window_end).rolling(window_start - window_end, min_periods=1).max()
    return rolled

def calc_rolling_min_low(low, window_start, window_end):
    l = pd.Series(low)
    rolled = l.shift(window_end).rolling(window_start - window_end, min_periods=1).min()
    return rolled

def calc_mfi(high, low, close, volume, period=17):
    h, l, c, v = pd.Series(high), pd.Series(low), pd.Series(close), pd.Series(volume)
    tp = (h + l + c) / 3
    mf = tp * v
    tp_diff = tp.diff()
    pos_mf = mf.where(tp_diff > 0, 0)
    neg_mf = mf.where(tp_diff < 0, 0)
    pos_sum = pos_mf.rolling(period, min_periods=period).sum()
    neg_sum = neg_mf.rolling(period, min_periods=period).sum()
    mr = pos_sum / neg_sum.replace(0, np.nan)
    mfi = 100 - (100 / (1 + mr))
    return mfi

def calc_rsi_max_window(data, period, shift_start, window_size):
    rsi = RSI(data, period)
    shifted = rsi.shift(shift_start)
    return shifted.rolling(window_size, min_periods=window_size).max()

def calc_rsi_max_recent(data, period, shift_start, window_size):
    rsi = RSI(data, period)
    shifted = rsi.shift(shift_start)
    return shifted.rolling(window_size, min_periods=window_size).max()


def calc_macd_hist(data, fast=12, slow=26, signal=9):
    s = pd.Series(data)
    ema_fast = s.ewm(span=fast, min_periods=fast).mean()
    ema_slow = s.ewm(span=slow, min_periods=slow).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, min_periods=signal).mean()
    hist = macd_line - signal_line
    return hist

def calc_macd_hist_shifted(data, fast, slow, signal, shift):
    hist = calc_macd_hist(data, fast, slow, signal)
    return hist.shift(shift)

def calc_macd_hist_max(data, fast, slow, signal, shift_start, window):
    hist = calc_macd_hist(data, fast, slow, signal)
    shifted = hist.shift(shift_start)
    return shifted.rolling(window, min_periods=window).max()


# -- Strategy ------------------------------------------------------------------

class ETH5SignalMACD(Strategy):
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5

    # Regime filter (long-term)
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6
    # Short-term regime filter (NEW)
    SHORT_ROC_PERIOD = 50
    SHORT_BULL_THRESH = 3.0
    DUAL_SCALE = 0.0  # when BOTH long and short are bullish -- block entirely

    # -- HIGH quality exit params (revert to shared = record params) --
    HIGH_P1R = 0.2
    HIGH_BE_R = 1.2
    HIGH_HOLD_Q = 10
    HIGH_HOLD_V = 9
    HIGH_TRAIL_QS = 1.5
    HIGH_TRAIL_VS = 2.0

    # -- MEDIUM quality exit params (same as HIGH = effectively shared) --
    MED_P1R = 0.2
    MED_BE_R = 1.2
    MED_HOLD_Q = 10
    MED_HOLD_V = 9
    MED_TRAIL_QS = 1.5
    MED_TRAIL_VS = 2.0

    # Shared exit params
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 1.5
    VOL_ATR_TARGET = 2.5

    # Three-tier loser cut (shared)
    DEEP_LOSER_BAR = 3
    DEEP_LOSER_R = -0.7
    MOD_LOSER_BAR = 6
    MOD_LOSER_R = -0.2
    MILD_LOSER_BAR = 9
    MILD_LOSER_R = 0.0

    # Partial cascade (shared % but signal-specific P1R)
    PARTIAL1_PCT = 0.45
    PARTIAL2_R = 1.2
    PARTIAL2_PCT = 0.60
    PARTIAL3_R = 2.0
    PARTIAL3_PCT = 0.55

    # -- SIGNAL 1: AccelBreakdown --
    SIG1_RISK = 0.012
    SIG1_STOP_MULT = 1.2
    SIG1_ROC_PERIOD = 10
    SIG1_ROC_THRESH = -4.0
    SIG1_STRUCT_SHIFT = 8
    SIG1_VOL_RATIO = 2.0
    SIG1_VOL_LB = 20

    # -- SIGNAL 2: LowerHighPattern --
    SIG2_RISK = 0.012
    SIG2_STOP_MULT = 1.5
    SIG2_RSI_PERIOD = 17
    SIG2_RSI_THRESH = 47
    SIG2_ADX_PERIOD = 14
    SIG2_ADX_THRESH = 15
    SIG2_HIGH_WIN_START = 14
    SIG2_HIGH_WIN_END = 5
    SIG2_LOW_WIN_START = 18
    SIG2_LOW_WIN_END = 1
    SIG2_VOL_RATIO = 2.0
    SIG2_VOL_LB = 20

    # -- SIGNAL 3: MFI Distribution --
    SIG3_RISK = 0.012
    SIG3_STOP_MULT = 1.2
    SIG3_MFI_PERIOD = 17
    SIG3_MFI_THRESH = 30
    SIG3_STRUCT_SHIFT = 21
    SIG3_VOL_RATIO = 2.0
    SIG3_VOL_LB = 23

    # -- SIGNAL 4: RSI Failure Swing --
    SIG4_RISK = 0.012
    SIG4_STOP_MULT = 1.2
    SIG4_RSI_PERIOD = 17
    SIG4_OLD_PEAK_THRESH = 55
    SIG4_BOUNCE_MIN = 40
    SIG4_RSI_ENTRY_MAX = 48
    SIG4_OLD_WIN_SHIFT = 6
    SIG4_OLD_WIN_SIZE = 10
    SIG4_RECENT_WIN_SHIFT = 1
    SIG4_RECENT_WIN_SIZE = 5
    SIG4_VOL_MULT = 1.5
    SIG4_VOL_LB = 20

    # -- SIGNAL 5: MACD Histogram Decline --
    SIG5_RISK = 0.003
    SIG5_STOP_MULT = 1.2
    SIG5_FAST = 12
    SIG5_SLOW = 26
    SIG5_SIGNAL = 9
    SIG5_STRUCT_SHIFT = 10
    SIG5_VOL_RATIO = 2.5
    SIG5_VOL_LB = 20
    SIG5_HIST_PEAK_SHIFT = 2
    SIG5_HIST_PEAK_WIN = 8

    def init(self):
        # Shared indicators
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.roc_short = self.I(calc_roc_long, self.data.Close, self.SHORT_ROC_PERIOD)

        # Signal 1 indicators
        self.roc = self.I(calc_roc, self.data.Close, self.SIG1_ROC_PERIOD)
        self.roc_prev = self.I(calc_roc_shifted, self.data.Close, self.SIG1_ROC_PERIOD, self.SIG1_ROC_PERIOD)
        self.struct_low_8 = self.I(calc_shifted_low, self.data.Low, self.SIG1_STRUCT_SHIFT)
        self.vol_ratio_20 = self.I(calc_vol_ratio, self.data.Volume, self.SIG1_VOL_LB)

        # Signal 2 indicators
        self.rsi = self.I(RSI, self.data.Close, self.SIG2_RSI_PERIOD)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, self.SIG2_ADX_PERIOD)
        self.high_window = self.I(calc_rolling_max_high, self.data.High, self.SIG2_HIGH_WIN_START, self.SIG2_HIGH_WIN_END)
        self.low_window = self.I(calc_rolling_min_low, self.data.Low, self.SIG2_LOW_WIN_START, self.SIG2_LOW_WIN_END)

        # Signal 3 indicators
        self.mfi = self.I(calc_mfi, self.data.High, self.data.Low, self.data.Close, self.data.Volume, self.SIG3_MFI_PERIOD)
        self.struct_low_21 = self.I(calc_shifted_low, self.data.Low, self.SIG3_STRUCT_SHIFT)
        self.vol_ratio_23 = self.I(calc_vol_ratio, self.data.Volume, self.SIG3_VOL_LB)

        # Signal 4 indicators
        self.rsi_prev = self.I(calc_rsi_shifted, self.data.Close, self.SIG4_RSI_PERIOD, 1)
        self.rsi_old_peak = self.I(calc_rsi_max_window, self.data.Close, self.SIG4_RSI_PERIOD,
                                    self.SIG4_OLD_WIN_SHIFT, self.SIG4_OLD_WIN_SIZE)
        self.rsi_recent_peak = self.I(calc_rsi_max_recent, self.data.Close, self.SIG4_RSI_PERIOD,
                                       self.SIG4_RECENT_WIN_SHIFT, self.SIG4_RECENT_WIN_SIZE)
        self.vol_ratio_s4 = self.I(calc_vol_ratio, self.data.Volume, self.SIG4_VOL_LB)

        # Signal 5 indicators
        self.macd_hist = self.I(calc_macd_hist, self.data.Close, self.SIG5_FAST, self.SIG5_SLOW, self.SIG5_SIGNAL)
        self.macd_hist_prev = self.I(calc_macd_hist_shifted, self.data.Close, self.SIG5_FAST, self.SIG5_SLOW, self.SIG5_SIGNAL, 1)
        self.macd_hist_peak = self.I(calc_macd_hist_max, self.data.Close, self.SIG5_FAST, self.SIG5_SLOW, self.SIG5_SIGNAL, self.SIG5_HIST_PEAK_SHIFT, self.SIG5_HIST_PEAK_WIN)
        self.struct_low_s5 = self.I(calc_shifted_low, self.data.Low, self.SIG5_STRUCT_SHIFT)
        self.vol_ratio_s5 = self.I(calc_vol_ratio, self.data.Volume, self.SIG5_VOL_LB)

        # State tracking
        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False
        self.signal_quality = None  # 'HIGH' or 'MED'

    def _get_regime_scale(self):
        roc_l = self.roc_long[-1]
        if roc_l != roc_l:
            return 1.0
        if roc_l > self.REGIME_BULL_THRESH:
            roc_s = self.roc_short[-1]
            if roc_s == roc_s and roc_s > self.SHORT_BULL_THRESH:
                return self.DUAL_SCALE  # both bullish = extra protection
            return self.REGIME_SCALE
        return 1.0

    def next(self):
        price = self.data.Close[-1]
        high = self.data.High[-1]
        atr = self.atr[-1]

        if atr != atr or atr <= 0:
            return
        if self.sma200[-1] != self.sma200[-1]:
            return

        atr_p = self.atr_pct[-1]
        is_volatile = (atr_p == atr_p and atr_p >= self.VOL_THRESHOLD)

        # -- EXIT LOGIC (quality-stratified) --
        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else (self.initial_stop - self.entry_price)
            if risk <= 0:
                risk = atr * 1.2
            r_mult = (self.entry_price - price) / risk

            # Select exit params based on signal quality
            if self.signal_quality == 'HIGH':
                p1r = self.HIGH_P1R
                be_r = self.HIGH_BE_R
                max_hold = self.HIGH_HOLD_V if is_volatile else self.HIGH_HOLD_Q
                trail_start = self.HIGH_TRAIL_VS if is_volatile else self.HIGH_TRAIL_QS
            else:
                p1r = self.MED_P1R
                be_r = self.MED_BE_R
                max_hold = self.MED_HOLD_V if is_volatile else self.MED_HOLD_Q
                trail_start = self.MED_TRAIL_VS if is_volatile else self.MED_TRAIL_QS

            trail_end = self.VOL_TRAIL_END if is_volatile else self.QUIET_TRAIL_END
            atr_target = self.VOL_ATR_TARGET if is_volatile else self.QUIET_ATR_TARGET

            # Stop hit
            if high >= self.trail_stop:
                self.position.close()
                self._reset()
                return

            # Three-tier loser cut (shared)
            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                self.position.close()
                self._reset()
                return
            if self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
                self.position.close()
                self._reset()
                return
            if self.bars_held >= self.MILD_LOSER_BAR and r_mult <= self.MILD_LOSER_R:
                self.position.close()
                self._reset()
                return

            # Max hold
            if self.bars_held >= max_hold:
                self.position.close()
                self._reset()
                return

            # ATR target
            profit_pts = self.entry_price - price
            if profit_pts > atr_target * atr:
                self.position.close()
                self._reset()
                return

            # Partials (signal-specific P1R, shared P2R/P3R)
            if r_mult >= self.PARTIAL3_R and not self.partial3_done:
                self.position.close(portion=self.PARTIAL3_PCT)
                self.partial3_done = True
            elif r_mult >= self.PARTIAL2_R and not self.partial2_done:
                self.position.close(portion=self.PARTIAL2_PCT)
                self.partial2_done = True
            elif r_mult >= p1r and not self.partial1_done:
                self.position.close(portion=self.PARTIAL1_PCT)
                self.partial1_done = True

            # Break-even (signal-specific)
            if r_mult >= be_r:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            # Time-decay trail (signal-specific start)
            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (trail_end - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            return

        # -- ENTRY LOGIC: Bear regime gate --
        if price >= self.sma200[-1]:
            return

        regime_scale = self._get_regime_scale()
        if regime_scale <= 0:
            return  # block entries in double-bull regime

        # Signal priority: AccelBreakdown -> LowerHigh -> MFI -> RSI FailureSwing
        if self._check_accel_breakdown(price, atr):
            self._open_short(price, atr, self.SIG1_RISK * regime_scale, self.SIG1_STOP_MULT, 'MED')
            return
        if self._check_lower_high(price, atr):
            self._open_short(price, atr, self.SIG2_RISK * regime_scale, self.SIG2_STOP_MULT, 'MED')
            return
        if self._check_mfi_distribution(price, atr):
            self._open_short(price, atr, self.SIG3_RISK * regime_scale, self.SIG3_STOP_MULT, 'MED')
            return
        if self._check_rsi_failure_swing(price, atr):
            self._open_short(price, atr, self.SIG4_RISK * regime_scale, self.SIG4_STOP_MULT, 'HIGH')
            return
        if self._check_macd_decline(price, atr):
            self._open_short(price, atr, self.SIG5_RISK * regime_scale, self.SIG5_STOP_MULT, 'MED')
            return

    def _check_accel_breakdown(self, price, atr):
        roc_val = self.roc[-1]
        if roc_val != roc_val or roc_val >= self.SIG1_ROC_THRESH:
            return False
        roc_prev = self.roc_prev[-1]
        if roc_prev != roc_prev or roc_val >= roc_prev:
            return False
        struct_ref = self.struct_low_8[-1]
        if struct_ref != struct_ref or price >= struct_ref:
            return False
        vr = self.vol_ratio_20[-1]
        if vr != vr or vr < self.SIG1_VOL_RATIO:
            return False
        return True

    def _check_lower_high(self, price, atr):
        rsi_val = self.rsi[-1]
        if rsi_val != rsi_val or rsi_val >= self.SIG2_RSI_THRESH:
            return False
        adx_val = self.adx[-1]
        if adx_val != adx_val or adx_val < self.SIG2_ADX_THRESH:
            return False
        high_ref = self.high_window[-1]
        if high_ref != high_ref:
            return False
        if self.data.High[-1] >= high_ref:
            return False
        low_ref = self.low_window[-1]
        if low_ref != low_ref or price >= low_ref:
            return False
        vr = self.vol_ratio_20[-1]
        if vr != vr or vr < self.SIG2_VOL_RATIO:
            return False
        return True

    def _check_mfi_distribution(self, price, atr):
        mfi_val = self.mfi[-1]
        if mfi_val != mfi_val or mfi_val >= self.SIG3_MFI_THRESH:
            return False
        struct_ref = self.struct_low_21[-1]
        if struct_ref != struct_ref or price >= struct_ref:
            return False
        vr = self.vol_ratio_23[-1]
        if vr != vr or vr < self.SIG3_VOL_RATIO:
            return False
        return True

    def _check_rsi_failure_swing(self, price, atr):
        old_peak = self.rsi_old_peak[-1]
        if old_peak != old_peak or old_peak < self.SIG4_OLD_PEAK_THRESH:
            return False
        recent_peak = self.rsi_recent_peak[-1]
        if recent_peak != recent_peak or recent_peak < self.SIG4_BOUNCE_MIN:
            return False
        if recent_peak >= old_peak:
            return False
        rsi_val = self.rsi[-1]
        rsi_prev = self.rsi_prev[-1]
        if rsi_val != rsi_val or rsi_prev != rsi_prev:
            return False
        if rsi_val >= self.SIG4_RSI_ENTRY_MAX:
            return False
        if rsi_val >= rsi_prev:
            return False
        if self.SIG4_VOL_MULT > 0:
            vr = self.vol_ratio_s4[-1]
            if vr != vr or vr < self.SIG4_VOL_MULT:
                return False
        return True

    def _check_macd_decline(self, price, atr):
        hist = self.macd_hist[-1]
        hist_prev = self.macd_hist_prev[-1]
        if hist != hist or hist_prev != hist_prev:
            return False
        # Histogram must be negative (bearish) and declining
        if hist >= 0:
            return False
        if hist >= hist_prev:
            return False
        # Histogram must have had a positive peak recently (was bullish, now turned)
        peak = self.macd_hist_peak[-1]
        if peak != peak or peak <= 0:
            return False
        # Structural breakdown
        struct_ref = self.struct_low_s5[-1]
        if struct_ref != struct_ref or price >= struct_ref:
            return False
        # Volume confirmation
        vr = self.vol_ratio_s5[-1]
        if vr != vr or vr < self.SIG5_VOL_RATIO:
            return False
        return True

    def _open_short(self, price, atr, risk_pct, stop_mult, quality):
        stop_dist = atr * stop_mult
        if stop_dist <= 0:
            return
        raw_size = risk_pct / (stop_dist / price)
        size = max(0.01, min(self.POS_CAP, raw_size))
        self.sell(size=size)
        self.entry_price = price
        self.initial_stop = price + stop_dist
        self.trail_stop = self.initial_stop
        self.risk_per_unit = stop_dist
        self.bars_held = 0
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False
        self.signal_quality = quality

    def _reset(self):
        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False
        self.signal_quality = None


# -- Execution -----------------------------------------------------------------

def calc_composite(sharpe, ret, dd, wr):
    s_n = min(max(sharpe if sharpe == sharpe else 0, 0), 2.0) / 2.0
    r_n = min(max(ret, 0), 50.0) / 50.0
    d_n = 1.0 - min(abs(dd), 50.0) / 50.0
    w_n = min(max(wr if wr == wr else 0, 0), 100.0) / 100.0
    return (0.45 * s_n + 0.25 * r_n + 0.20 * d_n + 0.10 * w_n) * 100


if __name__ == '__main__':
    data_dir = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    assets = ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']

    for asset_file in assets:
        filepath = os.path.join(data_dir, asset_file)
        if not os.path.exists(filepath):
            continue
        df = pd.read_csv(filepath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        print(f"\n{'='*60}")
        print(f"BE17_S3_ETH5SignalMACD SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, ETH5SignalMACD, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        exp = stats['Expectancy [%]']

        print(f"Return [%]:       {ret:.2f}")
        print(f"Sharpe Ratio:     {sharpe:.4f}" if sharpe == sharpe else "Sharpe Ratio:     NaN")
        print(f"Max Drawdown [%]: {dd:.2f}")
        print(f"# Trades:         {trades}")
        print(f"Win Rate [%]:     {wr:.1f}" if wr == wr else "Win Rate [%]:     NaN")
        print(f"Expectancy [%]:   {exp:.2f}" if exp == exp else "Expectancy [%]:   NaN")

        comp = calc_composite(sharpe if sharpe == sharpe else 0, ret, dd, wr if wr == wr else 0)
        print(f"Composite:        {comp:.1f}")

    # Walk-forward on ETH
    filepath = os.path.join(data_dir, 'ETH-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    total_bars = len(df)
    for split_pct in [0.70, 0.60, 0.50]:
        train_end = int(total_bars * split_pct)
        df_train = df.iloc[:train_end].copy()
        df_test = df.iloc[train_end:].copy()

        bt_tr = Backtest(df_train, ETH5SignalMACD, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, ETH5SignalMACD, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats_tr = bt_tr.run()
        stats_te = bt_te.run()

        s_tr = stats_tr['Sharpe Ratio']
        s_te = stats_te['Sharpe Ratio']

        print(f"\n--- ETH {int(split_pct*100)}/{int((1-split_pct)*100)} WALK-FORWARD ---")
        if s_tr == s_tr and s_tr > 0 and s_te == s_te:
            ratio = s_te / s_tr
            print(f"Train S={s_tr:.4f} ({stats_tr['# Trades']} trades)")
            print(f"Test  S={s_te:.4f} ({stats_te['# Trades']} trades)")
            print(f"Ratio: {ratio:.2%} {'ROBUST' if ratio >= 0.70 else 'WEAK'}")
        else:
            s_tr_s = 'NaN' if s_tr != s_tr else f'{s_tr:.4f}'
            s_te_s = 'NaN' if s_te != s_te else f'{s_te:.4f}'
            print(f"Train S={s_tr_s}, Test S={s_te_s}")
            print("Cannot compute ratio (NaN or negative train Sharpe)")
