"""
BE25_S2_MAMAFAMADeath -- Ehlers MAMA/FAMA death cross SHORT.

DSP concept: MESA Adaptive Moving Average (MAMA) adapts its smoothing to the
dominant cycle period using Hilbert Transform. FAMA (Following Adaptive MA) is
the slower companion. When MAMA crosses below FAMA in a bear regime, the
adaptive system has detected the relief rally has failed.

Entry logic:
  GATE: Close < SMA(200) (bear regime)
  SIGNAL: MAMA death cross (MAMA was >= FAMA, now MAMA < FAMA) within last 2 bars
  CONFIRM: RSI(14) < 50
  CONFIRM: Volume > 2.0x avg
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

def calc_ema(data, period):
    s = pd.Series(data)
    return s.ewm(span=period, min_periods=period, adjust=False).mean()

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)

def _calc_mama_fama_core(close_data, fast_limit=0.5, slow_limit=0.05):
    """Ehlers MAMA/FAMA using Hilbert Transform for adaptive smoothing."""
    close = np.array(close_data, dtype=float)
    n = len(close)

    smooth = np.zeros(n)
    detrender = np.zeros(n)
    i1 = np.zeros(n)
    q1 = np.zeros(n)
    ji = np.zeros(n)
    jq = np.zeros(n)
    i2 = np.zeros(n)
    q2 = np.zeros(n)
    re_arr = np.zeros(n)
    im_arr = np.zeros(n)
    period = np.zeros(n)
    smooth_period = np.zeros(n)
    phase = np.zeros(n)
    mama = np.full(n, np.nan)
    fama = np.full(n, np.nan)

    for i in range(6, n):
        # Smooth price (4-bar weighted average)
        smooth[i] = (4 * close[i] + 3 * close[i-1] + 2 * close[i-2] + close[i-3]) / 10.0

        # Hilbert Transform period factor
        pf = 0.075 * period[i-1] + 0.54

        # Detrend
        detrender[i] = (0.0962 * smooth[i] + 0.5769 * smooth[max(0,i-2)]
                        - 0.5769 * smooth[max(0,i-4)] - 0.0962 * smooth[max(0,i-6)]) * pf

        # InPhase and Quadrature
        q1[i] = (0.0962 * detrender[i] + 0.5769 * detrender[max(0,i-2)]
                 - 0.5769 * detrender[max(0,i-4)] - 0.0962 * detrender[max(0,i-6)]) * pf
        i1[i] = detrender[max(0, i-3)]

        # Advance phase by 90 degrees
        ji[i] = (0.0962 * i1[i] + 0.5769 * i1[max(0,i-2)]
                 - 0.5769 * i1[max(0,i-4)] - 0.0962 * i1[max(0,i-6)]) * pf
        jq[i] = (0.0962 * q1[i] + 0.5769 * q1[max(0,i-2)]
                 - 0.5769 * q1[max(0,i-4)] - 0.0962 * q1[max(0,i-6)]) * pf

        # Phasor addition
        i2[i] = i1[i] - jq[i]
        q2[i] = q1[i] + ji[i]

        # Smooth I and Q
        i2[i] = 0.2 * i2[i] + 0.8 * i2[i-1]
        q2[i] = 0.2 * q2[i] + 0.8 * q2[i-1]

        # Period measurement
        re_arr[i] = i2[i] * i2[i-1] + q2[i] * q2[i-1]
        im_arr[i] = i2[i] * q2[i-1] - q2[i] * i2[i-1]
        re_arr[i] = 0.2 * re_arr[i] + 0.8 * re_arr[i-1]
        im_arr[i] = 0.2 * im_arr[i] + 0.8 * im_arr[i-1]

        if abs(im_arr[i]) > 1e-10 and abs(re_arr[i]) > 1e-10:
            atan_val = np.arctan(im_arr[i] / re_arr[i])
            if abs(atan_val) > 1e-10:
                period[i] = 2.0 * np.pi / atan_val
            else:
                period[i] = period[i-1]
        else:
            period[i] = period[i-1]

        # Clamp period
        if period[i] > 1.5 * period[i-1] and period[i-1] > 0:
            period[i] = 1.5 * period[i-1]
        if period[i] < 0.67 * period[i-1]:
            period[i] = 0.67 * period[i-1]
        period[i] = max(6.0, min(50.0, period[i]))
        period[i] = 0.2 * period[i] + 0.8 * period[i-1]
        smooth_period[i] = 0.33 * period[i] + 0.67 * smooth_period[i-1]

        # Phase
        if abs(i1[i]) > 1e-10:
            phase[i] = np.degrees(np.arctan(q1[i] / i1[i]))
        else:
            phase[i] = phase[i-1]

        # Delta phase -> adaptive alpha
        delta_phase = phase[i-1] - phase[i]
        if delta_phase < 1.0:
            delta_phase = 1.0
        alpha = fast_limit / delta_phase
        alpha = max(slow_limit, min(fast_limit, alpha))

        # MAMA and FAMA
        prev_mama = mama[i-1] if not np.isnan(mama[i-1]) else close[i]
        prev_fama = fama[i-1] if not np.isnan(fama[i-1]) else close[i]
        mama[i] = alpha * close[i] + (1.0 - alpha) * prev_mama
        fama[i] = 0.5 * alpha * mama[i] + (1.0 - 0.5 * alpha) * prev_fama

    return mama, fama

def calc_mama(close, fast_limit=0.5, slow_limit=0.05):
    mama, fama = _calc_mama_fama_core(close, fast_limit, slow_limit)
    return pd.Series(mama)

def calc_fama(close, fast_limit=0.5, slow_limit=0.05):
    mama, fama = _calc_mama_fama_core(close, fast_limit, slow_limit)
    return pd.Series(fama)


# -- Strategy ------------------------------------------------------------------

class MAMAFAMADeath(Strategy):
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    RSI_PERIOD = 14
    MAMA_FAST = 0.5
    MAMA_SLOW = 0.05
    RSI_MAX = 50                    # ITER2: restore RSI filter
    VOL_MULT = 2.0                  # ITER2: restore volume filter
    VOL_PERIOD = 15
    RISK_PCT = 0.020
    POS_CAP = 0.5

    VOL_THRESHOLD = 0.5
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    STOP_MULT = 1.5
    BE_R = 0.8
    HOLD_Q = 11
    HOLD_V = 10
    TRAIL_QS = 1.8
    TRAIL_VS = 2.0
    TRAIL_END = 0.3
    ATR_Q = 1.2
    ATR_V = 2.0
    LOSER_BAR = 5
    LOSER_R = -0.5

    P1R = 1.2
    P2R = 2.0
    P3R = 3.0
    P1_PCT = 0.35
    P2_PCT = 0.40
    P3_PCT = 0.50

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_PERIOD)
        self.mama = self.I(calc_mama, self.data.Close, self.MAMA_FAST, self.MAMA_SLOW)
        self.fama = self.I(calc_fama, self.data.Close, self.MAMA_FAST, self.MAMA_SLOW)
        self.ema_fast = self.I(calc_ema, self.data.Close, 20)
        self.ema_slow = self.I(calc_ema, self.data.Close, 50)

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

        # -- EXIT LOGIC --
        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else atr * self.STOP_MULT
            if risk <= 0:
                risk = atr * self.STOP_MULT
            r_mult = (self.entry_price - price) / risk

            max_hold = self.HOLD_V if is_volatile else self.HOLD_Q
            trail_start = self.TRAIL_VS if is_volatile else self.TRAIL_QS
            atr_target = self.ATR_V if is_volatile else self.ATR_Q

            if high >= self.trail_stop:
                self.position.close()
                self._reset()
                return

            if self.bars_held >= self.LOSER_BAR and r_mult < self.LOSER_R:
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

            if r_mult >= self.P3R and not self.partial3_done:
                self.position.close(portion=self.P3_PCT)
                self.partial3_done = True
            elif r_mult >= self.P2R and not self.partial2_done:
                self.position.close(portion=self.P2_PCT)
                self.partial2_done = True
            elif r_mult >= self.P1R and not self.partial1_done:
                self.position.close(portion=self.P1_PCT)
                self.partial1_done = True

            if r_mult >= self.BE_R:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (self.TRAIL_END - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            return

        # -- ENTRY LOGIC: MAMA/FAMA Death Cross --
        if price >= self.sma200[-1]:
            return

        # STRUCTURAL: Death cross (EMA20 < EMA50)
        ema_f = self.ema_fast[-1]
        ema_s = self.ema_slow[-1]
        if ema_f != ema_f or ema_s != ema_s:
            return
        if ema_f >= ema_s:
            return  # no death cross = no short

        # Check MAMA/FAMA values
        m1 = self.mama[-1]
        m2 = self.mama[-2]
        m3 = self.mama[-3]
        f1 = self.fama[-1]
        f2 = self.fama[-2]
        f3 = self.fama[-3]

        if any(v != v for v in [m1, m2, m3, f1, f2, f3]):
            return

        # SIGNAL: Death cross within last 2 bars
        cross_now = (m2 >= f2 and m1 < f1)
        cross_prev = (m3 >= f3 and m2 < f2 and m1 < f1)
        if not (cross_now or cross_prev):
            return

        # CONFIRM: RSI
        rsi_val = self.rsi[-1]
        if rsi_val != rsi_val or rsi_val >= self.RSI_MAX:
            return

        # CONFIRM: Volume
        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_MULT:
            return

        # Position sizing
        regime_scale = self._get_regime_scale()
        risk_pct = self.RISK_PCT * regime_scale
        stop_dist = atr * self.STOP_MULT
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
        print(f"BE25_S2_MAMAFAMADeath SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, MAMAFAMADeath, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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

    # Walk-forward
    for wf_asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv']:
        filepath = os.path.join(data_dir, wf_asset)
        if not os.path.exists(filepath):
            continue
        df = pd.read_csv(filepath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        total_bars = len(df)
        print(f"\n--- {wf_asset} WALK-FORWARD ---")
        for split_pct in [0.70, 0.60, 0.50]:
            train_end = int(total_bars * split_pct)
            df_train = df.iloc[:train_end].copy()
            df_test = df.iloc[train_end:].copy()

            bt_tr = Backtest(df_train, MAMAFAMADeath, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            bt_te = Backtest(df_test, MAMAFAMADeath, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats_tr = bt_tr.run()
            stats_te = bt_te.run()

            s_tr = stats_tr['Sharpe Ratio']
            s_te = stats_te['Sharpe Ratio']

            if s_tr == s_tr and s_tr > 0 and s_te == s_te:
                ratio = s_te / s_tr
                print(f"  {int(split_pct*100)}/{int((1-split_pct)*100)}: Train S={s_tr:.4f} ({stats_tr['# Trades']}), Test S={s_te:.4f} ({stats_te['# Trades']}), Ratio={ratio:.0%} {'ROBUST' if ratio >= 0.70 else 'WEAK'}")
            else:
                s_tr_s = 'NaN' if s_tr != s_tr else f'{s_tr:.4f}'
                s_te_s = 'NaN' if s_te != s_te else f'{s_te:.4f}'
                print(f"  {int(split_pct*100)}/{int((1-split_pct)*100)}: Train S={s_tr_s}, Test S={s_te_s} -- Cannot compute ratio")
