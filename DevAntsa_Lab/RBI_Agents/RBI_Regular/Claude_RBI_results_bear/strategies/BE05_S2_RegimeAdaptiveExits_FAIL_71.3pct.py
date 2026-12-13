"""
BE05_S2_RegimeAdaptiveExits -- Bear SHORT strategy
Based on B5 S1 RegimeFilterBear (ETH S=1.41, comp 81.4, RECORD #4).
ADDITION: Exits adapt to regime -- faster profit-taking in bull, wider in bear.

S1 scales RISK by regime. S2 scales EXITS by regime:
- Bull regime (ROC > 15%): Faster partials, shorter max hold, tighter ATR targets.
  Shorts in bull markets should lock profits FAST since rallies are sharp.
- Bear/flat regime: Standard (or slightly wider) exit params to let winners run.

Hypothesis: S1 reduces position size in bull years but still holds trades the
same duration. In bull markets, even winning short trades reverse quickly.
Faster exits should improve 2023/2024 P&L specifically.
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


# -- Strategy ------------------------------------------------------------------

class RegimeAdaptiveExits(Strategy):
    # -- SHARED params --
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5

    # REGIME FILTER (from S1)
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6  # Risk scaling in bull (same as S1)

    # BEAR/FLAT EXIT PARAMS (standard -- from B3 proven set)
    BEAR_QUIET_MAX_HOLD = 10
    BEAR_VOL_MAX_HOLD = 9
    BEAR_QUIET_TRAIL_START = 1.5
    BEAR_QUIET_TRAIL_END = 0.3
    BEAR_VOL_TRAIL_START = 2.0
    BEAR_VOL_TRAIL_END = 0.3
    BEAR_QUIET_ATR_TARGET = 1.5
    BEAR_VOL_ATR_TARGET = 2.5
    BEAR_BE_R = 1.2
    BEAR_PARTIAL1_R = 0.5
    BEAR_PARTIAL2_R = 1.2
    BEAR_PARTIAL3_R = 2.0

    # BULL EXIT PARAMS (NEW -- only max hold + ATR target differ)
    BULL_QUIET_MAX_HOLD = 8
    BULL_VOL_MAX_HOLD = 7
    BULL_QUIET_TRAIL_START = 1.5
    BULL_QUIET_TRAIL_END = 0.3
    BULL_VOL_TRAIL_START = 2.0
    BULL_VOL_TRAIL_END = 0.3
    BULL_QUIET_ATR_TARGET = 1.2
    BULL_VOL_ATR_TARGET = 2.0
    BULL_BE_R = 1.2
    BULL_PARTIAL1_R = 0.5
    BULL_PARTIAL2_R = 1.2
    BULL_PARTIAL3_R = 2.0

    # Partial percentages (same in both regimes)
    PARTIAL1_PCT = 0.30
    PARTIAL2_PCT = 0.35
    PARTIAL3_PCT = 0.45

    # THREE-TIER loser cut (same in both regimes)
    DEEP_LOSER_BAR = 3
    DEEP_LOSER_R = -0.7
    MOD_LOSER_BAR = 6
    MOD_LOSER_R = -0.2
    MILD_LOSER_BAR = 9
    MILD_LOSER_R = 0.0

    # -- SIGNAL 1: AccelBreakdown --
    SIG1_RISK = 0.015
    SIG1_STOP_MULT = 1.3
    SIG1_ROC_PERIOD = 10
    SIG1_ROC_THRESH = -4.0
    SIG1_STRUCT_SHIFT = 8
    SIG1_VOL_RATIO = 2.0
    SIG1_VOL_LB = 20

    # -- SIGNAL 2: LowerHighPattern --
    SIG2_RISK = 0.015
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
    SIG3_RISK = 0.015
    SIG3_STOP_MULT = 1.3
    SIG3_MFI_PERIOD = 17
    SIG3_MFI_THRESH = 30
    SIG3_STRUCT_SHIFT = 21
    SIG3_VOL_RATIO = 2.0
    SIG3_VOL_LB = 23

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)

        # Regime filter
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)

        # Signal 1: AccelBreakdown indicators
        self.roc = self.I(calc_roc, self.data.Close, self.SIG1_ROC_PERIOD)
        self.roc_prev = self.I(calc_roc_shifted, self.data.Close, self.SIG1_ROC_PERIOD, self.SIG1_ROC_PERIOD)
        self.struct_low_8 = self.I(calc_shifted_low, self.data.Low, self.SIG1_STRUCT_SHIFT)
        self.vol_ratio_20 = self.I(calc_vol_ratio, self.data.Volume, self.SIG1_VOL_LB)

        # Signal 2: LowerHighPattern indicators
        self.rsi = self.I(RSI, self.data.Close, self.SIG2_RSI_PERIOD)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, self.SIG2_ADX_PERIOD)
        self.high_window = self.I(calc_rolling_max_high, self.data.High, self.SIG2_HIGH_WIN_START, self.SIG2_HIGH_WIN_END)
        self.low_window = self.I(calc_rolling_min_low, self.data.Low, self.SIG2_LOW_WIN_START, self.SIG2_LOW_WIN_END)

        # Signal 3: MFI Distribution indicators
        self.mfi = self.I(calc_mfi, self.data.High, self.data.Low, self.data.Close, self.data.Volume, self.SIG3_MFI_PERIOD)
        self.struct_low_21 = self.I(calc_shifted_low, self.data.Low, self.SIG3_STRUCT_SHIFT)
        self.vol_ratio_23 = self.I(calc_vol_ratio, self.data.Volume, self.SIG3_VOL_LB)

        # Position tracking
        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False
        self.trade_in_bull = False  # Track regime at entry time

    def _is_bull_regime(self):
        """Check if we're in bull momentum regime."""
        roc_l = self.roc_long[-1]
        if roc_l != roc_l:
            return False
        return roc_l > self.REGIME_BULL_THRESH

    def _get_regime_scale(self):
        if self._is_bull_regime():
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

        # Select exit params based on regime at ENTRY time
        if self.trade_in_bull:
            max_hold = self.BULL_VOL_MAX_HOLD if is_volatile else self.BULL_QUIET_MAX_HOLD
            trail_start = self.BULL_VOL_TRAIL_START if is_volatile else self.BULL_QUIET_TRAIL_START
            trail_end = self.BULL_VOL_TRAIL_END if is_volatile else self.BULL_QUIET_TRAIL_END
            atr_target = self.BULL_VOL_ATR_TARGET if is_volatile else self.BULL_QUIET_ATR_TARGET
            be_r = self.BULL_BE_R
            p1_r = self.BULL_PARTIAL1_R
            p2_r = self.BULL_PARTIAL2_R
            p3_r = self.BULL_PARTIAL3_R
        else:
            max_hold = self.BEAR_VOL_MAX_HOLD if is_volatile else self.BEAR_QUIET_MAX_HOLD
            trail_start = self.BEAR_VOL_TRAIL_START if is_volatile else self.BEAR_QUIET_TRAIL_START
            trail_end = self.BEAR_VOL_TRAIL_END if is_volatile else self.BEAR_QUIET_TRAIL_END
            atr_target = self.BEAR_VOL_ATR_TARGET if is_volatile else self.BEAR_QUIET_ATR_TARGET
            be_r = self.BEAR_BE_R
            p1_r = self.BEAR_PARTIAL1_R
            p2_r = self.BEAR_PARTIAL2_R
            p3_r = self.BEAR_PARTIAL3_R

        # -- EXIT LOGIC --
        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else (self.initial_stop - self.entry_price)
            if risk <= 0:
                risk = atr * 1.3
            r_mult = (self.entry_price - price) / risk

            if high >= self.trail_stop:
                self.position.close()
                self._reset()
                return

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

            if self.bars_held >= max_hold:
                self.position.close()
                self._reset()
                return

            profit_pts = self.entry_price - price
            if profit_pts > atr_target * atr:
                self.position.close()
                self._reset()
                return

            if r_mult >= p3_r and not self.partial3_done:
                self.position.close(portion=self.PARTIAL3_PCT)
                self.partial3_done = True
            elif r_mult >= p2_r and not self.partial2_done:
                self.position.close(portion=self.PARTIAL2_PCT)
                self.partial2_done = True
            elif r_mult >= p1_r and not self.partial1_done:
                self.position.close(portion=self.PARTIAL1_PCT)
                self.partial1_done = True

            if r_mult >= be_r:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (trail_end - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            return

        # -- ENTRY LOGIC --
        if price >= self.sma200[-1]:
            return

        regime_scale = self._get_regime_scale()
        is_bull = self._is_bull_regime()

        # SIGNAL 1: AccelBreakdown
        if self._check_accel_breakdown(price, atr):
            self._open_short(price, atr, self.SIG1_RISK * regime_scale, self.SIG1_STOP_MULT, is_bull)
            return

        # SIGNAL 2: LowerHighPattern
        if self._check_lower_high(price, atr):
            self._open_short(price, atr, self.SIG2_RISK * regime_scale, self.SIG2_STOP_MULT, is_bull)
            return

        # SIGNAL 3: MFI Distribution
        if self._check_mfi_distribution(price, atr):
            self._open_short(price, atr, self.SIG3_RISK * regime_scale, self.SIG3_STOP_MULT, is_bull)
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

    def _open_short(self, price, atr, risk_pct, stop_mult, is_bull):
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
        self.trade_in_bull = is_bull

    def _reset(self):
        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False
        self.trade_in_bull = False


# -- Execution -----------------------------------------------------------------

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
        print(f"BE05_S2_RegimeAdaptiveExits SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, RegimeAdaptiveExits, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        exp = stats['Expectancy [%]']

        print(f"Return [%]:       {ret:.2f}")
        s_str = f"{sharpe:.4f}" if sharpe == sharpe else "NaN"
        print(f"Sharpe Ratio:     {s_str}")
        print(f"Max Drawdown [%]: {dd:.2f}")
        print(f"# Trades:         {trades}")
        wr_str = f"{wr:.1f}" if wr == wr else "NaN"
        print(f"Win Rate [%]:     {wr_str}")
        exp_str = f"{exp:.2f}" if exp == exp else "NaN"
        print(f"Expectancy [%]:   {exp_str}")

        s_n = min(max(sharpe if sharpe == sharpe else 0, 0), 2.0) / 2.0
        r_n = min(max(ret, 0), 50.0) / 50.0
        d_n = 1.0 - min(abs(dd), 50.0) / 50.0
        w_n = min(max(wr if wr == wr else 0, 0), 100.0) / 100.0
        comp = (0.45 * s_n + 0.25 * r_n + 0.20 * d_n + 0.10 * w_n) * 100
        print(f"Composite:        {comp:.1f}")
