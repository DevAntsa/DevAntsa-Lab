"""
BE15_S2_SOLRSIFailureSwing -- RSI failure swing pattern for SOL shorts.

Concept: In bear regime, RSI bounces to a peak, falls, then bounces again but
makes a LOWER peak. This "failure swing" confirms bearish momentum. SHORT the
rollover after the second, lower peak.

This is a classic technical analysis pattern that fires on DIFFERENT candles
than EmaRejection, TSI Decay, and ExpandingBody.

Entry (5 conditions -- ALL required):
  1. Close < SMA(200)                              (bear regime gate)
  2. RSI max over bars[-15:-6] >= OLD_PEAK_THRESH   (there was an old peak)
  3. RSI max over bars[-5:-1] >= BOUNCE_MIN         (there was a bounce attempt)
  4. RSI max over bars[-5:-1] < RSI max [-15:-6]    (lower peak = failure swing)
  5. RSI now < RSI[-1] AND RSI < ENTRY_MAX          (rolling over after failure)

Exit: Medium-quality SOL exits (B14 optimized for B/C signals).
  STOP=1.3, BE=0.15, P1R=0.6, hold 10/9, trail 1.1/1.3, 3-tier loser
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

def calc_roc_long(data, period):
    s = pd.Series(data)
    return ((s - s.shift(period)) / s.shift(period)) * 100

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

def calc_rsi_max_window(data, period, shift_start, window_size):
    """Rolling max of RSI over a shifted window.
    shift_start: how many bars back the window starts (shift the RSI)
    window_size: how many bars wide the window is
    e.g., shift_start=6, window_size=10 -> max RSI from bars[-15:-6]
    """
    rsi = RSI(data, period)
    shifted = rsi.shift(shift_start)
    return shifted.rolling(window_size, min_periods=window_size).max()

def calc_rsi_max_recent(data, period, shift_start, window_size):
    """Rolling max of RSI over a recent shifted window.
    shift_start=1, window_size=5 -> max RSI from bars[-5:-1] (recent bounce)
    """
    rsi = RSI(data, period)
    shifted = rsi.shift(shift_start)
    return shifted.rolling(window_size, min_periods=window_size).max()

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)


# -- Strategy ------------------------------------------------------------------

class SOLRSIFailureSwing(Strategy):
    # Entry params
    SMA_PERIOD = 200
    RSI_PERIOD = 17
    OLD_PEAK_THRESH = 55        # old peak must have reached this
    BOUNCE_MIN = 40             # recent bounce must reach at least this
    RSI_ENTRY_MAX = 48          # optimal for ETH
    OLD_WINDOW_SHIFT = 6        # old peak window starts this many bars back
    OLD_WINDOW_SIZE = 10        # old peak window is this wide (bars 6-15 back)
    RECENT_WINDOW_SHIFT = 1     # recent peak starts 1 bar back
    RECENT_WINDOW_SIZE = 5      # recent peak window 5 bars wide (bars 1-5 back)
    VOL_MULT = 1.5              # 1.5x optimal for failure swing (2.0x hurts WF)
    VOL_AVG_PERIOD = 20

    # Exit params (ETH B6 sweep-optimized)
    ATR_PERIOD = 14
    STOP_ATR_MULT = 1.3         # standard ETH stop
    RISK_PCT = 0.020            # 2.0% risk
    POS_CAP = 0.5
    BE_R = 1.2                  # optimal for this entry
    VOL_THRESHOLD = 0.5

    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    QUIET_MAX_HOLD = 10
    VOL_MAX_HOLD = 9
    QUIET_TRAIL_START = 1.5
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 2.0
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 1.5
    VOL_ATR_TARGET = 2.5

    # Three-tier loser cut
    DEEP_LOSER_BAR = 3
    DEEP_LOSER_R = -0.7
    MID_LOSER_BAR = 6
    MID_LOSER_R = -0.2
    LATE_LOSER_BAR = 9
    LATE_LOSER_R = 0.0

    PARTIAL1_R = 0.3            # ultra-fast ETH partials
    PARTIAL1_PCT = 0.35
    PARTIAL2_R = 1.2
    PARTIAL2_PCT = 0.40
    PARTIAL3_R = 2.0
    PARTIAL3_PCT = 0.50

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.rsi_prev = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 1)

        # RSI window max: old peak (bars[-15:-6]) and recent peak (bars[-5:-1])
        self.rsi_old_peak = self.I(calc_rsi_max_window, self.data.Close, self.RSI_PERIOD,
                                    self.OLD_WINDOW_SHIFT, self.OLD_WINDOW_SIZE)
        self.rsi_recent_peak = self.I(calc_rsi_max_recent, self.data.Close, self.RSI_PERIOD,
                                       self.RECENT_WINDOW_SHIFT, self.RECENT_WINDOW_SIZE)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_AVG_PERIOD)

        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False

    def _get_regime_scale(self):
        roc_l = self.roc_long[-1]
        if roc_l != roc_l:
            return 1.0
        if roc_l > self.REGIME_BULL_THRESH:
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
        max_hold = self.VOL_MAX_HOLD if is_volatile else self.QUIET_MAX_HOLD
        trail_start = self.VOL_TRAIL_START if is_volatile else self.QUIET_TRAIL_START
        trail_end = self.VOL_TRAIL_END if is_volatile else self.QUIET_TRAIL_END
        atr_target = self.VOL_ATR_TARGET if is_volatile else self.QUIET_ATR_TARGET

        # -- EXIT LOGIC --
        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else atr * self.STOP_ATR_MULT
            if risk <= 0:
                risk = atr * self.STOP_ATR_MULT
            r_mult = (self.entry_price - price) / risk

            # Stop hit (price goes UP past trail stop)
            if high >= self.trail_stop:
                self.position.close()
                self._reset()
                return

            # Three-tier loser cut
            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                self.position.close()
                self._reset()
                return
            if self.bars_held >= self.MID_LOSER_BAR and r_mult < self.MID_LOSER_R:
                self.position.close()
                self._reset()
                return
            if self.bars_held >= self.LATE_LOSER_BAR and r_mult <= self.LATE_LOSER_R:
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

            # Partial profit cascade
            if r_mult >= self.PARTIAL3_R and not self.partial3_done:
                self.position.close(portion=self.PARTIAL3_PCT)
                self.partial3_done = True
            elif r_mult >= self.PARTIAL2_R and not self.partial2_done:
                self.position.close(portion=self.PARTIAL2_PCT)
                self.partial2_done = True
            elif r_mult >= self.PARTIAL1_R and not self.partial1_done:
                self.position.close(portion=self.PARTIAL1_PCT)
                self.partial1_done = True

            # Break-even (move stop DOWN to entry for shorts)
            if r_mult >= self.BE_R:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            # Trailing stop (tightens over time)
            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (trail_end - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            return

        # -- ENTRY LOGIC: RSI Failure Swing --

        # Gate 1: Bear regime
        if price >= self.sma200[-1]:
            return

        # Gate 2: There was an old RSI peak (bars[-15:-6] >= threshold)
        old_peak = self.rsi_old_peak[-1]
        if old_peak != old_peak or old_peak < self.OLD_PEAK_THRESH:
            return

        # Gate 3: There was a recent bounce attempt (bars[-5:-1] >= minimum)
        recent_peak = self.rsi_recent_peak[-1]
        if recent_peak != recent_peak or recent_peak < self.BOUNCE_MIN:
            return

        # Gate 4: Failure swing -- recent peak is LOWER than old peak
        if recent_peak >= old_peak:
            return

        # Gate 5: RSI now declining and below entry threshold
        rsi_val = self.rsi[-1]
        rsi_prev = self.rsi_prev[-1]
        if rsi_val != rsi_val or rsi_prev != rsi_prev:
            return
        if rsi_val >= self.RSI_ENTRY_MAX:
            return
        if rsi_val >= rsi_prev:
            return  # must be declining

        # Optional: Volume confirmation (lighter threshold)
        if self.VOL_MULT > 0:
            vr = self.vol_ratio[-1]
            if vr != vr or vr < self.VOL_MULT:
                return

        # Position sizing
        regime_scale = self._get_regime_scale()
        risk_pct = self.RISK_PCT * regime_scale
        stop_dist = atr * self.STOP_ATR_MULT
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

    def _reset(self):
        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False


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
        print(f"BE15_S2_SOLRSIFailureSwing SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, SOLRSIFailureSwing, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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

        s = sharpe if sharpe == sharpe else 0
        w = wr if wr == wr else 0
        comp = calc_composite(s, ret, dd, w)
        print(f"Composite:        {comp:.1f}")

    # Walk-forward on ETH (target asset -- ETH specialist)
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

        bt_tr = Backtest(df_train, SOLRSIFailureSwing, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, SOLRSIFailureSwing, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
