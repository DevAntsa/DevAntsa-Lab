"""
BE23_S1_BTCDualSignal -- BTC 2-signal SHORT portfolio: PanicCascade + MACDDecay.

PanicCascade: S=1.169, +45.8%, 88 trades, WF 3/3 ROBUST (85/112/100%)
MACDDecay: S=1.04, +41.4%, 106 trades, WF 3/3 ROBUST (87/108/86%)

Signal-specific exit architecture (B8/B14 discovery: exits are entry-specific):
  PanicCascade: STOP=1.5, BE=1.2, P1R=0.8 (sweep-proven B11)
  MACDDecay: STOP=1.3, BE=1.0, P1R=1.0 (B22 iter4 best)

Equal risk per signal: 1.0% each (total 2.0% max risk).
Priority: PanicCascade first (higher Sharpe), then MACD.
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

def calc_ema(data, period):
    s = pd.Series(data)
    return s.ewm(span=period, min_periods=period, adjust=False).mean()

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

def calc_adx(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    plus_dm = h.diff().clip(lower=0)
    minus_dm = (-l.diff()).clip(lower=0)
    plus_dm[plus_dm < minus_dm] = 0
    minus_dm[minus_dm < plus_dm] = 0
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/period, min_periods=period).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr)
    minus_di = 100 * (minus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr)
    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))
    adx = dx.ewm(alpha=1/period, min_periods=period).mean()
    return adx

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)

def calc_macd_hist(data, fast=12, slow=26, signal=9):
    s = pd.Series(data)
    ema_fast = s.ewm(span=fast, min_periods=fast, adjust=False).mean()
    ema_slow = s.ewm(span=slow, min_periods=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, min_periods=signal, adjust=False).mean()
    return macd_line - signal_line

def calc_macd_hist_shifted(data, fast, slow, signal, shift):
    hist = calc_macd_hist(data, fast, slow, signal)
    return hist.shift(shift)

def calc_shifted(data, shift_bars):
    s = pd.Series(data)
    return s.shift(shift_bars)

def calc_is_red(open_data, close_data):
    o = pd.Series(open_data)
    c = pd.Series(close_data)
    return (c < o).astype(float)

def calc_shifted_red(open_data, close_data, shift):
    red = calc_is_red(open_data, close_data)
    return red.shift(shift)


# -- Strategy ------------------------------------------------------------------

class BTCDualSignal(Strategy):
    # -- Shared regime params --
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    # -- Signal A: PanicCascade entry params --
    SIG_A_RSI_PERIOD = 17
    SIG_A_RSI_ENTRY = 42
    SIG_A_EMA_FAST = 20
    SIG_A_EMA_SLOW = 50
    SIG_A_VOL_MULT = 2.0
    SIG_A_VOL_PERIOD = 10
    SIG_A_RISK = 0.020          # ITER1: full Panic risk (matching standalone)

    # -- Signal A: PanicCascade exit params (B11 sweep-proven) --
    SIG_A_STOP = 1.5
    SIG_A_BE = 1.2
    SIG_A_P1R = 0.8
    SIG_A_P2R = 2.0
    SIG_A_P3R = 3.0
    SIG_A_P1_PCT = 0.35
    SIG_A_P2_PCT = 0.40
    SIG_A_P3_PCT = 0.50
    SIG_A_HOLD_Q = 15
    SIG_A_HOLD_V = 13
    SIG_A_TRAIL_QS = 1.8
    SIG_A_TRAIL_VS = 2.0
    SIG_A_TRAIL_END = 0.3
    SIG_A_ATR_Q = 1.0
    SIG_A_ATR_V = 2.0
    SIG_A_LOSER_BAR = 6
    SIG_A_LOSER_R = -0.7

    # -- Signal B: MACDDecay entry params --
    SIG_B_MACD_FAST = 12
    SIG_B_MACD_SLOW = 26
    SIG_B_MACD_SIGNAL = 9
    SIG_B_STRUCT_SHIFT = 8
    SIG_B_VOL_MIN = 2.0
    SIG_B_VOL_LOOKBACK = 20
    SIG_B_ADX_MIN = 20
    SIG_B_RSI_MAX = 50
    SIG_B_RISK = 0.005           # BEST: 0.5% MACD risk (iter1 comp 69.9, WF 3/3 ROBUST 110/120/95%)

    # -- Signal B: MACDDecay exit params (B22 iter4 best) --
    SIG_B_STOP = 1.3
    SIG_B_BE = 1.0
    SIG_B_P1R = 1.0
    SIG_B_P2R = 1.5
    SIG_B_P3R = 2.5
    SIG_B_P1_PCT = 0.50
    SIG_B_P2_PCT = 0.50
    SIG_B_P3_PCT = 0.50
    SIG_B_HOLD_Q = 15
    SIG_B_HOLD_V = 13
    SIG_B_TRAIL_QS = 2.0
    SIG_B_TRAIL_VS = 2.0
    SIG_B_TRAIL_END = 0.3
    SIG_B_ATR_TARGET = 1.2
    SIG_B_LOSER_BAR = 6
    SIG_B_LOSER_R = -0.7

    def init(self):
        # Shared indicators
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)

        # Signal A: PanicCascade indicators
        self.rsi_a = self.I(RSI, self.data.Close, self.SIG_A_RSI_PERIOD)
        self.ema_fast_a = self.I(calc_ema, self.data.Close, self.SIG_A_EMA_FAST)
        self.ema_slow_a = self.I(calc_ema, self.data.Close, self.SIG_A_EMA_SLOW)
        self.vol_ratio_a = self.I(calc_vol_ratio, self.data.Volume, self.SIG_A_VOL_PERIOD)
        self.is_red_0 = self.I(calc_is_red, self.data.Open, self.data.Close)
        self.is_red_1 = self.I(calc_shifted_red, self.data.Open, self.data.Close, 1)
        self.is_red_2 = self.I(calc_shifted_red, self.data.Open, self.data.Close, 2)

        # Signal B: MACDDecay indicators
        self.macd_hist = self.I(calc_macd_hist, self.data.Close, self.SIG_B_MACD_FAST, self.SIG_B_MACD_SLOW, self.SIG_B_MACD_SIGNAL)
        self.macd_hist_prev = self.I(calc_macd_hist_shifted, self.data.Close, self.SIG_B_MACD_FAST, self.SIG_B_MACD_SLOW, self.SIG_B_MACD_SIGNAL, 1)
        self.struct_low_b = self.I(calc_shifted, self.data.Low, self.SIG_B_STRUCT_SHIFT)
        self.rsi_b = self.I(RSI, self.data.Close, 14)
        self.adx_b = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.vol_ratio_b = self.I(calc_vol_ratio, self.data.Volume, self.SIG_B_VOL_LOOKBACK)

        # State tracking
        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False
        self.active_signal = None  # 'A' or 'B'

    def _get_regime_scale(self):
        roc_l = self.roc_long[-1]
        if roc_l != roc_l:
            return 1.0
        if roc_l > self.REGIME_BULL_THRESH:
            return self.REGIME_SCALE
        return 1.0

    def _check_panic(self, price):
        """Check PanicCascade entry conditions."""
        r0 = self.is_red_0[-1]
        r1 = self.is_red_1[-1]
        r2 = self.is_red_2[-1]
        if r0 != r0 or r1 != r1 or r2 != r2:
            return False
        if r0 < 1.0 or r1 < 1.0 or r2 < 1.0:
            return False

        vr = self.vol_ratio_a[-1]
        if vr != vr or vr < self.SIG_A_VOL_MULT:
            return False

        rsi_val = self.rsi_a[-1]
        if rsi_val != rsi_val or rsi_val >= self.SIG_A_RSI_ENTRY:
            return False

        ema_f = self.ema_fast_a[-1]
        ema_s = self.ema_slow_a[-1]
        if ema_f != ema_f or ema_s != ema_s:
            return False
        if ema_f >= ema_s:
            return False

        return True

    def _check_macd(self, price):
        """Check MACDDecay entry conditions."""
        hist = self.macd_hist[-1]
        hist_prev = self.macd_hist_prev[-1]
        if hist != hist or hist_prev != hist_prev:
            return False
        if hist >= 0:
            return False
        if hist >= hist_prev:
            return False

        struct_ref = self.struct_low_b[-1]
        if struct_ref != struct_ref or price >= struct_ref:
            return False

        vr = self.vol_ratio_b[-1]
        if vr != vr or vr < self.SIG_B_VOL_MIN:
            return False

        adx_val = self.adx_b[-1]
        if adx_val != adx_val or adx_val < self.SIG_B_ADX_MIN:
            return False

        rsi_val = self.rsi_b[-1]
        if rsi_val != rsi_val or rsi_val >= self.SIG_B_RSI_MAX:
            return False

        return True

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

        # -- EXIT LOGIC (signal-specific) --
        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else atr * 1.5
            if risk <= 0:
                risk = atr * 1.5
            r_mult = (self.entry_price - price) / risk

            # Get signal-specific exit params
            if self.active_signal == 'A':
                be_r = self.SIG_A_BE
                p1r, p2r, p3r = self.SIG_A_P1R, self.SIG_A_P2R, self.SIG_A_P3R
                p1_pct, p2_pct, p3_pct = self.SIG_A_P1_PCT, self.SIG_A_P2_PCT, self.SIG_A_P3_PCT
                max_hold = self.SIG_A_HOLD_V if is_volatile else self.SIG_A_HOLD_Q
                trail_start = self.SIG_A_TRAIL_VS if is_volatile else self.SIG_A_TRAIL_QS
                trail_end = self.SIG_A_TRAIL_END
                atr_target = self.SIG_A_ATR_V if is_volatile else self.SIG_A_ATR_Q
                loser_bar = self.SIG_A_LOSER_BAR
                loser_r = self.SIG_A_LOSER_R
            else:  # Signal B
                be_r = self.SIG_B_BE
                p1r, p2r, p3r = self.SIG_B_P1R, self.SIG_B_P2R, self.SIG_B_P3R
                p1_pct, p2_pct, p3_pct = self.SIG_B_P1_PCT, self.SIG_B_P2_PCT, self.SIG_B_P3_PCT
                max_hold = self.SIG_B_HOLD_V if is_volatile else self.SIG_B_HOLD_Q
                trail_start = self.SIG_B_TRAIL_VS if is_volatile else self.SIG_B_TRAIL_QS
                trail_end = self.SIG_B_TRAIL_END
                atr_target = self.SIG_B_ATR_TARGET
                loser_bar = self.SIG_B_LOSER_BAR
                loser_r = self.SIG_B_LOSER_R

            # Stop hit
            if high >= self.trail_stop:
                self.position.close()
                self._reset()
                return

            # Loser cut
            if self.bars_held >= loser_bar and r_mult < loser_r:
                self.position.close()
                self._reset()
                return

            # Max hold
            if self.bars_held >= max_hold:
                self.position.close()
                self._reset()
                return

            # ATR profit target
            profit_pts = self.entry_price - price
            if profit_pts > atr_target * atr:
                self.position.close()
                self._reset()
                return

            # Partial cascade
            if r_mult >= p3r and not self.partial3_done:
                self.position.close(portion=p3_pct)
                self.partial3_done = True
            elif r_mult >= p2r and not self.partial2_done:
                self.position.close(portion=p2_pct)
                self.partial2_done = True
            elif r_mult >= p1r and not self.partial1_done:
                self.position.close(portion=p1_pct)
                self.partial1_done = True

            # Break-even
            if r_mult >= be_r:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            # Time-decay trail
            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (trail_end - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            return

        # -- ENTRY LOGIC (bear regime gate) --
        if price >= self.sma200[-1]:
            return

        regime_scale = self._get_regime_scale()

        # Priority: PanicCascade first (higher Sharpe)
        if self._check_panic(price):
            risk_pct = self.SIG_A_RISK * regime_scale
            stop_dist = atr * self.SIG_A_STOP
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
            self.active_signal = 'A'
            return

        # Secondary: MACDDecay
        if self._check_macd(price):
            risk_pct = self.SIG_B_RISK * regime_scale
            stop_dist = atr * self.SIG_B_STOP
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
            self.active_signal = 'B'
            return

    def _reset(self):
        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False
        self.active_signal = None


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
        print(f"BE23_S1_BTCDualSignal SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, BTCDualSignal, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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

    # Walk-forward on BTC
    filepath = os.path.join(data_dir, 'BTC-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    total_bars = len(df)
    for split_pct in [0.70, 0.60, 0.50]:
        train_end = int(total_bars * split_pct)
        df_train = df.iloc[:train_end].copy()
        df_test = df.iloc[train_end:].copy()

        bt_tr = Backtest(df_train, BTCDualSignal, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, BTCDualSignal, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats_tr = bt_tr.run()
        stats_te = bt_te.run()

        s_tr = stats_tr['Sharpe Ratio']
        s_te = stats_te['Sharpe Ratio']

        print(f"\n--- BTC {int(split_pct*100)}/{int((1-split_pct)*100)} WALK-FORWARD ---")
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
