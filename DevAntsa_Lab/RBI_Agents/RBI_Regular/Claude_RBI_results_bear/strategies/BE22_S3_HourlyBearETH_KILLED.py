"""
BE22_S3_HourlyBearETH -- First-ever 1h timeframe bear SHORT strategy.

1h data has 4x more candles than 4h (~45k vs ~11k bars). Potentially 4x more trades,
completely different trade timing, zero overlap with 4h strategies.

Key adaptations for 1h:
- SMA(800) = equivalent to 4h SMA(200) = ~33 days regime filter
- Shorter indicator lookbacks (everything / 4 approximately)
- AccelBreakdown concept: ROC + structural breakdown + volume
- ROC period: 10 on 4h -> try 20-40 on 1h (similar real-time lookback)
- Structural shift: 8 on 4h -> try 16-32 on 1h
- Exits adapted: more bars per hold (4x), but NOT 4x multiplied -- crypto moves
  happen in real time, so 1h exits should be 2-3x longer than 4h

Uses 1h data files: BTC-USD-1h.csv, ETH-USD-1h.csv, SOL-USD-1h.csv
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

def calc_atr_percentile(high, low, close, atr_period=14, lookback=200):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period, min_periods=atr_period).mean()
    pct = atr.rolling(lookback, min_periods=lookback).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1])
    return pct

def calc_roc(data, period):
    s = pd.Series(data)
    return ((s - s.shift(period)) / s.shift(period)) * 100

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

def calc_shifted(data, shift_bars):
    s = pd.Series(data)
    return s.shift(shift_bars)

def calc_roc_prev(data, period, shift):
    s = pd.Series(data)
    roc = ((s - s.shift(period)) / s.shift(period)) * 100
    return roc.shift(shift)

def calc_ema(data, period):
    s = pd.Series(data)
    return s.ewm(span=period, min_periods=period, adjust=False).mean()

def calc_plus_di(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    plus_dm = h.diff().clip(lower=0)
    minus_dm = (-l.diff()).clip(lower=0)
    plus_dm[plus_dm < minus_dm] = 0
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/period, min_periods=period).mean()
    return 100 * (plus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr)

def calc_minus_di(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    minus_dm = (-l.diff()).clip(lower=0)
    plus_dm = h.diff().clip(lower=0)
    minus_dm[minus_dm < plus_dm] = 0
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/period, min_periods=period).mean()
    return 100 * (minus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr)

def calc_ema_proximity(close, ema_data, threshold=0.005):
    c = pd.Series(close)
    e = pd.Series(ema_data)
    prox = ((c - e).abs() / e) <= threshold
    return prox.astype(float)

def calc_ema_proximity_shifted(close, ema_data, threshold, shift):
    c = pd.Series(close)
    e = pd.Series(ema_data)
    prox = ((c - e).abs() / e) <= threshold
    return prox.astype(float).shift(shift)


# -- Strategy ------------------------------------------------------------------

class HourlyBearETH(Strategy):
    # -- Regime --
    SMA_PERIOD = 800          # 800 * 1h = ~33 days, equivalent to 4h SMA200
    ATR_PERIOD = 28           # 2x 4h's 14 for smoother ATR on 1h
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5
    REGIME_ROC_PERIOD = 2000  # ~500 on 4h * 4 = 2000 1h bars
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    # -- EmaRejection entry adapted for 1h (ITER2: completely different concept) --
    EMA_PERIOD = 200          # EMA200 on 1h = ~8 days (vs EMA50 on 4h = ~8 days)
    ADX_MIN = 20
    RSI_PERIOD = 14
    RSI_MAX = 45
    PROXIMITY_THRESHOLD = 0.008
    VOL_RATIO_MIN = 2.0       # proven essential
    VOL_LOOKBACK = 40
    RISK_PCT = 0.020

    # -- EXIT params (ITER1: much longer holds, wider stops for 1h noise) --
    STOP_MULT = 1.5           # ITER1: wider from 1.2 (1h needs more room for noise)
    BE_R = 0.6                # ITER1: SOL-style early BE (protect from 1h bounces)
    HOLD_Q = 44               # ITER1: longer from 32 (~4.5x 4h hold, 1h needs more bars)
    HOLD_V = 36               # ITER1: longer from 24
    TRAIL_Q_START = 2.0       # ITER1: wider from 1.5 (1h noise needs room)
    TRAIL_V_START = 2.5       # ITER1: wider from 2.0
    TRAIL_END = 0.3
    ATR_TARGET = 3.0          # ITER1: wider from 2.5 (1h ATR is much smaller)

    # Three-tier loser cut (more relaxed for 1h)
    DEEP_LOSER_BAR = 8        # ITER1: more relaxed from 6
    DEEP_LOSER_R = -0.7
    MID_LOSER_BAR = 20        # ITER1: from 16
    MID_LOSER_R = -0.2
    LATE_LOSER_BAR = 30       # ITER1: from 24
    LATE_LOSER_R = 0.0

    # Partial cascade (keep ETH-style fast partials)
    P1R = 0.6                 # ITER1: SOL-style (from 0.3)
    P2R = 1.5                 # ITER1: wider from 1.2
    P3R = 2.5                 # ITER1: wider from 2.0
    PARTIAL1_PCT = 0.60
    PARTIAL2_PCT = 0.60
    PARTIAL3_PCT = 0.55

    def init(self):
        self.sma = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 200)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)

        # EmaRejection indicators
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.plus_di = self.I(calc_plus_di, self.data.High, self.data.Low, self.data.Close, 14)
        self.minus_di = self.I(calc_minus_di, self.data.High, self.data.Low, self.data.Close, 14)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_LOOKBACK)
        # Proximity indicators (was near EMA within last 3 bars)
        self.prox_0 = self.I(calc_ema_proximity, self.data.Close, self.ema, self.PROXIMITY_THRESHOLD)
        self.prox_1 = self.I(calc_ema_proximity_shifted, self.data.Close, self.ema, self.PROXIMITY_THRESHOLD, 1)
        self.prox_2 = self.I(calc_ema_proximity_shifted, self.data.Close, self.ema, self.PROXIMITY_THRESHOLD, 2)

        # State tracking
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
        if self.sma[-1] != self.sma[-1]:
            return

        atr_p = self.atr_pct[-1]
        is_volatile = (atr_p == atr_p and atr_p >= self.VOL_THRESHOLD)

        # -- EXIT LOGIC --
        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else atr * 1.5
            if risk <= 0:
                risk = atr * 1.5
            r_mult = (self.entry_price - price) / risk

            max_hold = self.HOLD_V if is_volatile else self.HOLD_Q
            trail_start = self.TRAIL_V_START if is_volatile else self.TRAIL_Q_START

            # Stop hit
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

            # ATR profit target
            profit_pts = self.entry_price - price
            if profit_pts > self.ATR_TARGET * atr:
                self.position.close()
                self._reset()
                return

            # Partial cascade
            if r_mult >= self.P3R and not self.partial3_done:
                self.position.close(portion=self.PARTIAL3_PCT)
                self.partial3_done = True
            elif r_mult >= self.P2R and not self.partial2_done:
                self.position.close(portion=self.PARTIAL2_PCT)
                self.partial2_done = True
            elif r_mult >= self.P1R and not self.partial1_done:
                self.position.close(portion=self.PARTIAL1_PCT)
                self.partial1_done = True

            # Break-even
            if r_mult >= self.BE_R:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            # Time-decay trail
            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (self.TRAIL_END - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            return

        # -- ENTRY LOGIC --
        # GATE: bear regime (SMA800 on 1h ~ SMA200 on 4h)
        if price >= self.sma[-1]:
            return

        # SIGNAL: EmaRejection -- price was near EMA then rejected below
        # Check if price was near EMA within last 3 bars
        was_near = False
        for prox in [self.prox_0, self.prox_1, self.prox_2]:
            val = prox[-1]
            if val == val and val > 0.5:
                was_near = True
                break
        if not was_near:
            return

        # Current price must be BELOW EMA (rejected)
        ema_val = self.ema[-1]
        if ema_val != ema_val or price >= ema_val * 0.985:
            return

        # CONFIRM: RSI below threshold
        rsi_val = self.rsi[-1]
        if rsi_val != rsi_val or rsi_val >= self.RSI_MAX:
            return

        # CONFIRM: ADX trending
        adx_val = self.adx[-1]
        if adx_val != adx_val or adx_val < self.ADX_MIN:
            return

        # CONFIRM: DI- > DI+ (bearish)
        pdi = self.plus_di[-1]
        mdi = self.minus_di[-1]
        if pdi != pdi or mdi != mdi or mdi <= pdi:
            return

        # CONFIRM: volume conviction
        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_RATIO_MIN:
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

    # Test on 1h data
    assets_1h = ['BTC-USD-1h.csv', 'ETH-USD-1h.csv', 'SOL-USD-1h.csv']

    for asset_file in assets_1h:
        filepath = os.path.join(data_dir, asset_file)
        if not os.path.exists(filepath):
            print(f"SKIP: {asset_file} not found")
            continue
        df = pd.read_csv(filepath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        print(f"\n{'='*60}")
        print(f"BE22_S3_HourlyBearETH SHORT (1h): {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, HourlyBearETH, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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

    # Walk-forward on ETH 1h (primary target)
    filepath = os.path.join(data_dir, 'ETH-USD-1h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    total_bars = len(df)
    for split_pct in [0.70, 0.60, 0.50]:
        train_end = int(total_bars * split_pct)
        df_train = df.iloc[:train_end].copy()
        df_test = df.iloc[train_end:].copy()

        bt_tr = Backtest(df_train, HourlyBearETH, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, HourlyBearETH, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats_tr = bt_tr.run()
        stats_te = bt_te.run()

        s_tr = stats_tr['Sharpe Ratio']
        s_te = stats_te['Sharpe Ratio']

        print(f"\n--- ETH-1h {int(split_pct*100)}/{int((1-split_pct)*100)} WALK-FORWARD ---")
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
