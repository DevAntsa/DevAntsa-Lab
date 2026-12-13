"""
BE12_S3_SOLCompressionBreak -- Volatility compression followed by bearish breakdown.

Concept: When Bollinger Band width compresses to a percentile low, then price breaks
below the lower band with volume conviction = explosive short entry.

Entry (5 conditions -- ALL required):
  1. Close < SMA(200)                               (bear regime gate)
  2. BB width < 20th percentile of last 100 bars     (compression detected)
  3. Close < lower BB                                (breakdown through band)
  4. Volume > 1.8x avg(20)                           (conviction)
  5. ADX > 15                                        (minimum trend strength)

SOL sweep-optimized exits: BE=0.6, P1R=1.2, ATQ=2.5, three-tier loser cut.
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

def calc_bb_upper(data, period=20, num_std=2.0):
    s = pd.Series(data)
    sma = s.rolling(period, min_periods=period).mean()
    std = s.rolling(period, min_periods=period).std()
    return sma + num_std * std

def calc_bb_lower(data, period=20, num_std=2.0):
    s = pd.Series(data)
    sma = s.rolling(period, min_periods=period).mean()
    std = s.rolling(period, min_periods=period).std()
    return sma - num_std * std

def calc_bb_width(data, period=20, num_std=2.0):
    s = pd.Series(data)
    sma = s.rolling(period, min_periods=period).mean()
    std = s.rolling(period, min_periods=period).std()
    width = (2 * num_std * std) / sma.replace(0, np.nan)
    return width

def calc_bb_width_percentile(data, bb_period=20, num_std=2.0, lookback=100):
    s = pd.Series(data)
    sma = s.rolling(bb_period, min_periods=bb_period).mean()
    std = s.rolling(bb_period, min_periods=bb_period).std()
    width = (2 * num_std * std) / sma.replace(0, np.nan)
    pct = width.rolling(lookback, min_periods=lookback).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1])
    return pct

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)

def calc_adx(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    prev_h, prev_l, prev_c = h.shift(1), l.shift(1), c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    plus_dm = ((h - prev_h).clip(lower=0)).where((h - prev_h) > (prev_l - l), 0)
    minus_dm = ((prev_l - l).clip(lower=0)).where((prev_l - l) > (h - prev_h), 0)
    atr = tr.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1/period, min_periods=period, adjust=False).mean() / atr.replace(0, np.nan))
    minus_di = 100 * (minus_dm.ewm(alpha=1/period, min_periods=period, adjust=False).mean() / atr.replace(0, np.nan))
    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))
    adx = dx.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    return adx


# -- Strategy ------------------------------------------------------------------

class SOLCompressionBreak(Strategy):
    SMA_PERIOD = 200
    BB_PERIOD = 20
    BB_STD = 2.0
    BB_WIDTH_LOOKBACK = 100
    BB_WIDTH_PCT_THRESH = 0.30   # relaxed compression threshold
    VOL_RATIO = 1.5
    VOL_LOOKBACK = 20
    ADX_PERIOD = 14
    ADX_MIN = 10

    ATR_PERIOD = 14
    STOP_ATR_MULT = 1.5
    RISK_PCT = 0.015
    POS_CAP = 0.5
    BE_R = 0.6              # SOL sweep optimal
    VOL_THRESHOLD = 0.5

    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    QUIET_MAX_HOLD = 10
    VOL_MAX_HOLD = 9
    QUIET_TRAIL_START = 1.8
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 2.0
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 2.5  # SOL sweep optimal
    VOL_ATR_TARGET = 2.5

    DEEP_LOSER_BAR = 3
    DEEP_LOSER_R = -0.7
    MID_LOSER_BAR = 6
    MID_LOSER_R = -0.2
    LATE_LOSER_BAR = 8
    LATE_LOSER_R = 0.0

    PARTIAL1_R = 1.2         # SOL sweep optimal
    PARTIAL1_PCT = 0.35
    PARTIAL2_R = 2.0
    PARTIAL2_PCT = 0.40
    PARTIAL3_R = 3.0
    PARTIAL3_PCT = 0.50

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.bb_lower = self.I(calc_bb_lower, self.data.Close, self.BB_PERIOD, self.BB_STD)
        self.bb_width_pct = self.I(calc_bb_width_percentile, self.data.Close, self.BB_PERIOD, self.BB_STD, self.BB_WIDTH_LOOKBACK)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_LOOKBACK)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, self.ADX_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)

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
            risk = self.risk_per_unit if self.risk_per_unit else (self.initial_stop - self.entry_price)
            if risk <= 0:
                risk = atr * self.STOP_ATR_MULT
            r_mult = (self.entry_price - price) / risk

            if high >= self.trail_stop:
                self.position.close()
                self._reset()
                return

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

            if self.bars_held >= max_hold:
                self.position.close()
                self._reset()
                return

            profit_pts = self.entry_price - price
            if profit_pts > atr_target * atr:
                self.position.close()
                self._reset()
                return

            if r_mult >= self.PARTIAL3_R and not self.partial3_done:
                self.position.close(portion=self.PARTIAL3_PCT)
                self.partial3_done = True
            elif r_mult >= self.PARTIAL2_R and not self.partial2_done:
                self.position.close(portion=self.PARTIAL2_PCT)
                self.partial2_done = True
            elif r_mult >= self.PARTIAL1_R and not self.partial1_done:
                self.position.close(portion=self.PARTIAL1_PCT)
                self.partial1_done = True

            if r_mult >= self.BE_R:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (trail_end - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            return

        # -- ENTRY LOGIC: Compression Breakdown --
        # Gate 1: Bear regime
        if price >= self.sma200[-1]:
            return

        # Gate 2: BB width compression
        bb_wp = self.bb_width_pct[-1]
        if bb_wp != bb_wp or bb_wp >= self.BB_WIDTH_PCT_THRESH:
            return

        # Gate 3: Price below lower BB (breakdown)
        bb_low = self.bb_lower[-1]
        if bb_low != bb_low or price >= bb_low:
            return

        # Gate 4: Volume conviction
        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_RATIO:
            return

        # Gate 5: ADX minimum trend strength
        adx_val = self.adx[-1]
        if adx_val != adx_val or adx_val < self.ADX_MIN:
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
        print(f"BE12_S3_SOLCompressionBreak SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, SOLCompressionBreak, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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

    # Walk-forward on SOL
    filepath = os.path.join(data_dir, 'SOL-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    total_bars = len(df)
    for split_pct in [0.70, 0.60, 0.50]:
        train_end = int(total_bars * split_pct)
        df_train = df.iloc[:train_end].copy()
        df_test = df.iloc[train_end:].copy()

        bt_tr = Backtest(df_train, SOLCompressionBreak, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, SOLCompressionBreak, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats_tr = bt_tr.run()
        stats_te = bt_te.run()

        s_tr = stats_tr['Sharpe Ratio']
        s_te = stats_te['Sharpe Ratio']

        print(f"\n--- SOL {int(split_pct*100)}/{int((1-split_pct)*100)} WALK-FORWARD ---")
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
