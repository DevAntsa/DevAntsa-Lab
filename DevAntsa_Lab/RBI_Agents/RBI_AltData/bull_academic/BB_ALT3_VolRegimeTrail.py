"""
BB_ALT3: Volatility-Regime Adaptive Trail
Based on AdaptiveTrend paper (arxiv 2602.11708) -- trail width calibrated to ATR percentile regime.

Instead of fixed R-multiple trail (4R->2x, 2R->2.5x, <2R->3x), adapt trail width:
- High vol (ATR pctile > 70): WIDER trail (let volatile moves breathe)
- Normal vol (30-70): Standard trail
- Low vol (< 30): TIGHTER trail (capture smaller moves, don't give back)

S1: ElasticMultiSignal SOL (baseline comp=74.6)
S2: DonchianModern BTC (baseline comp=~51)
S3: Ehlers IT SOL (baseline comp=79.3)
"""
import pandas as pd
import numpy as np
import os
import warnings
warnings.filterwarnings("ignore", message=".*Broker canceled.*")
warnings.filterwarnings("ignore")
from backtesting import Backtest, Strategy


DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'


def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()

def calc_ema(data, period):
    return pd.Series(data).ewm(span=period, adjust=False).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def calc_atr_slow(high, low, close, period=50):
    return calc_atr(high, low, close, period)

def calc_atr_pctile(high, low, close, period=14, lookback=100):
    """Rolling ATR percentile over lookback window."""
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    return atr.rolling(lookback).rank(pct=True) * 100

def calc_stoch_k(high, low, close, period=14):
    h = pd.Series(high).rolling(period).max()
    l = pd.Series(low).rolling(period).min()
    c = pd.Series(close)
    denom = (h - l).replace(0, 1e-10)
    return ((c - l) / denom) * 100

def calc_prev(data):
    return pd.Series(data).shift(1)

def calc_keltner_upper(close, high, low, ema_period=20, atr_period=14, mult=1.5):
    ema = pd.Series(close).ewm(span=ema_period, adjust=False).mean()
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period).mean()
    return ema + mult * atr

def calc_prev_highest_high(high, period):
    return pd.Series(high).shift(1).rolling(period).max()

def calc_ehlers_it(close):
    c = pd.Series(close).values
    n = len(c)
    it = np.full(n, np.nan)
    if n < 10:
        return pd.Series(it)
    it[0] = c[0]
    it[1] = c[1]
    alpha = 0.035
    for i in range(2, n):
        if np.isnan(c[i]) or np.isnan(c[i-1]) or np.isnan(c[i-2]):
            it[i] = it[i-1] if not np.isnan(it[i-1]) else c[i]
            continue
        it[i] = ((alpha - alpha**2 / 4.0) * c[i]
                 + (alpha**2 / 2.0) * c[i-1]
                 - (alpha - 3.0 * alpha**2 / 4.0) * c[i-2]
                 + 2.0 * (1.0 - alpha) * it[i-1]
                 - (1.0 - alpha)**2 * it[i-2])
    return pd.Series(it)


def compute_composite(ret, sharpe, dd, wr):
    sharpe_v = sharpe if sharpe == sharpe else 0
    wr_v = wr if wr == wr else 0
    sharpe_norm = min(max(sharpe_v, 0), 3.0) / 3.0
    return_norm = min(max(ret, 0), 200.0) / 200.0
    dd_norm = 1.0 - min(abs(dd), 50.0) / 50.0
    wr_norm = min(max(wr_v, 0), 100.0) / 100.0
    return (0.40 * sharpe_norm + 0.30 * return_norm + 0.20 * dd_norm + 0.10 * wr_norm) * 100


def get_vol_regime_trail(r_mult, atr_pctile, config):
    """Returns trail_dist_multiplier based on R-multiple AND vol regime."""
    # Determine base trail from R-multiple (standard approach)
    high_r = config['trail_high_r']
    high_mult = config['trail_high_mult']
    mid_r = config['trail_mid_r']
    mid_mult = config['trail_mid_mult']
    low_mult = config['trail_low_mult']

    if r_mult >= high_r:
        base_mult = high_mult
    elif r_mult >= mid_r:
        base_mult = mid_mult
    else:
        base_mult = low_mult

    # Apply vol regime adjustment
    vol_high_th = config['vol_high_th']
    vol_low_th = config['vol_low_th']
    vol_high_scale = config['vol_high_scale']   # > 1.0 = wider trail in high vol
    vol_low_scale = config['vol_low_scale']     # < 1.0 = tighter trail in low vol

    if atr_pctile > vol_high_th:
        return base_mult * vol_high_scale
    elif atr_pctile < vol_low_th:
        return base_mult * vol_low_scale
    else:
        return base_mult


# ============================================================
# S1: ElasticMultiSignal with Vol-Regime Trail
# ============================================================
class ElasticMultiSignalVolTrail(Strategy):
    SMA_TREND = 200
    SMA_FAST = 50
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 200
    BE_THRESHOLD_R = 1.0
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0
    STAGE1_R = 1.5
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.5
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.5
    STAGE3_PORTION = 0.35
    EMA_PERIOD = 25
    ELASTIC_RISK = 0.019
    ELASTIC_RISK_HIGH = 0.020
    ELASTIC_RISK_LOW = 0.013
    QUALITY_HIGH = 1.0
    QUALITY_LOW = 0.5
    STOCH_PERIOD = 14
    STOCH_OVERSOLD = 30
    STOCH_RECLAIM = 40
    STOCH_RISK = 0.013
    KELTNER_EMA = 20
    KELTNER_MULT = 1.5
    KELTNER_RISK = 0.012
    # Vol regime params
    VOL_HIGH_TH = 70
    VOL_LOW_TH = 30
    VOL_HIGH_SCALE = 1.25    # 25% wider trail in high vol
    VOL_LOW_SCALE = 0.80     # 20% tighter trail in low vol

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pctile = self.I(calc_atr_pctile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.prev_low = self.I(calc_prev, self.data.Low)
        self.prev_close = self.I(calc_prev, self.data.Close)
        self.stoch_k = self.I(calc_stoch_k, self.data.High, self.data.Low, self.data.Close, self.STOCH_PERIOD)
        self.prev_stoch = self.I(calc_prev, self.stoch_k)
        self.keltner_upper = self.I(calc_keltner_upper, self.data.Close, self.data.High, self.data.Low,
                                     self.KELTNER_EMA, self.ATR_PERIOD, self.KELTNER_MULT)
        self.prev_keltner = self.I(calc_prev, self.keltner_upper)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.ema[-1],
                                 self.atr[-1], self.atr_pctile[-1], self.prev_low[-1],
                                 self.prev_close[-1], self.stoch_k[-1], self.prev_stoch[-1],
                                 self.keltner_upper[-1], self.prev_keltner[-1]]):
            return
        price = self.data.Close[-1]
        atr = self.atr[-1]
        atr_pctile = self.atr_pctile[-1]
        if atr <= 0:
            return

        trail_config = {
            'trail_high_r': self.TRAIL_HIGH_R, 'trail_high_mult': self.TRAIL_HIGH_MULT,
            'trail_mid_r': self.TRAIL_MID_R, 'trail_mid_mult': self.TRAIL_MID_MULT,
            'trail_low_mult': self.TRAIL_LOW_MULT,
            'vol_high_th': self.VOL_HIGH_TH, 'vol_low_th': self.VOL_LOW_TH,
            'vol_high_scale': self.VOL_HIGH_SCALE, 'vol_low_scale': self.VOL_LOW_SCALE,
        }

        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3

            # VOL-REGIME ADAPTIVE TRAIL
            adapted_mult = get_vol_regime_trail(r_mult, atr_pctile, trail_config)
            trail_dist = adapted_mult * atr
            new_trail = price - trail_dist
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            effective_stop = max(self.stop_price, self.trailing_stop)
            exit_reason = None
            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                exit_reason = "deep_loser"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
                exit_reason = "mod_loser"
            elif price <= effective_stop:
                exit_reason = "stop"
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = "max_hold"
            if exit_reason:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trailing_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.partial_stage = 0
        else:
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return
            risk_pct = None
            elastic_signal = (self.prev_low[-1] < self.ema[-1] and
                            price > self.prev_close[-1] and price > self.ema[-1])
            if elastic_signal:
                dip_depth = (self.ema[-1] - self.prev_low[-1]) / atr
                if dip_depth >= self.QUALITY_HIGH:
                    risk_pct = self.ELASTIC_RISK_HIGH
                elif dip_depth >= self.QUALITY_LOW:
                    risk_pct = self.ELASTIC_RISK
                else:
                    risk_pct = self.ELASTIC_RISK_LOW
            if risk_pct is None:
                stoch_signal = (self.prev_stoch[-1] < self.STOCH_OVERSOLD and
                              self.stoch_k[-1] > self.STOCH_RECLAIM)
                if stoch_signal:
                    risk_pct = self.STOCH_RISK
            if risk_pct is None:
                keltner_signal = (self.prev_close[-1] <= self.prev_keltner[-1] and
                                price > self.keltner_upper[-1])
                if keltner_signal:
                    risk_pct = self.KELTNER_RISK
            if risk_pct is not None:
                stop_dist = self.ATR_STOP_MULT * atr
                if stop_dist <= 0:
                    return
                raw_size = risk_pct / (stop_dist / price)
                size = max(0.01, min(self.POS_CAP, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.entry_price = price
                    self.stop_price = price - stop_dist
                    adapted_init = get_vol_regime_trail(0, atr_pctile, trail_config)
                    self.trailing_stop = price - adapted_init * atr
                    self.bars_held = 0
                    self.initial_risk = stop_dist
                    self.partial_stage = 0


# ============================================================
# S2: DonchianModern with Vol-Regime Trail
# ============================================================
class DonchianModernVolTrail(Strategy):
    DONCHIAN_PERIOD = 20
    SMA_TREND = 200
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 200
    BE_THRESHOLD_R = 1.0
    DEEP_LOSER_BAR = 6
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0
    STAGE1_R = 1.5
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.5
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.5
    STAGE3_PORTION = 0.35
    RISK_PCT = 0.011
    VOL_HIGH_TH = 70
    VOL_LOW_TH = 30
    VOL_HIGH_SCALE = 1.25
    VOL_LOW_SCALE = 0.80

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.atr_fast = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_slow = self.I(calc_atr_slow, self.data.High, self.data.Low, self.data.Close, 50)
        self.atr_pctile = self.I(calc_atr_pctile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.prev_high = self.I(calc_prev_highest_high, self.data.High, self.DONCHIAN_PERIOD)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.atr_fast[-1],
                                 self.atr_slow[-1], self.atr_pctile[-1], self.prev_high[-1]]):
            return
        price = self.data.Close[-1]
        high = self.data.High[-1]
        atr = self.atr_fast[-1]
        atr_pctile = self.atr_pctile[-1]
        if atr <= 0:
            return

        trail_config = {
            'trail_high_r': self.TRAIL_HIGH_R, 'trail_high_mult': self.TRAIL_HIGH_MULT,
            'trail_mid_r': self.TRAIL_MID_R, 'trail_mid_mult': self.TRAIL_MID_MULT,
            'trail_low_mult': self.TRAIL_LOW_MULT,
            'vol_high_th': self.VOL_HIGH_TH, 'vol_low_th': self.VOL_LOW_TH,
            'vol_high_scale': self.VOL_HIGH_SCALE, 'vol_low_scale': self.VOL_LOW_SCALE,
        }

        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3

            adapted_mult = get_vol_regime_trail(r_mult, atr_pctile, trail_config)
            trail_dist = adapted_mult * atr
            new_trail = price - trail_dist
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            effective_stop = max(self.stop_price, self.trailing_stop)
            exit_reason = None
            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                exit_reason = "deep_loser"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
                exit_reason = "mod_loser"
            elif price <= effective_stop:
                exit_reason = "stop"
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = "max_hold"
            if exit_reason:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trailing_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.partial_stage = 0
        else:
            if price <= self.sma_trend[-1]:
                return
            if high <= self.prev_high[-1]:
                return
            if self.atr_fast[-1] <= self.atr_slow[-1]:
                return
            stop_dist = self.ATR_STOP_MULT * atr
            if stop_dist <= 0:
                return
            raw_size = self.RISK_PCT / (stop_dist / price)
            size = max(0.01, min(self.POS_CAP, raw_size))
            if 0 < size < 1:
                self.buy(size=size)
                self.entry_price = price
                self.stop_price = price - stop_dist
                adapted_init = get_vol_regime_trail(0, atr_pctile, trail_config)
                self.trailing_stop = price - adapted_init * atr
                self.bars_held = 0
                self.initial_risk = stop_dist
                self.partial_stage = 0


# ============================================================
# S3: Ehlers IT with Vol-Regime Trail
# ============================================================
class EhlersITVolTrail(Strategy):
    SMA_TREND = 200
    SMA_FAST = 50
    ATR_STOP_MULT = 3.2
    ATR_PERIOD = 14
    POS_CAP = 0.7
    RISK_PCT = 0.020
    TRAIL_HIGH_R = 3.0
    TRAIL_HIGH_MULT = 1.5
    TRAIL_MID_R = 1.5
    TRAIL_MID_MULT = 2.0
    TRAIL_LOW_MULT = 2.5
    STAGE1_R = 1.0
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.0
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.0
    STAGE3_PORTION = 0.35
    BE_THRESHOLD_R = 1.5
    MAX_HOLD = 100
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    VOL_HIGH_TH = 70
    VOL_LOW_TH = 30
    VOL_HIGH_SCALE = 1.25
    VOL_LOW_SCALE = 0.80

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pctile = self.I(calc_atr_pctile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.it_line = self.I(calc_ehlers_it, self.data.Close)
        self.prev_close = self.I(calc_prev, self.data.Close)
        self.prev_it = self.I(calc_prev, self.it_line)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.atr[-1],
                                 self.atr_pctile[-1], self.it_line[-1],
                                 self.prev_close[-1], self.prev_it[-1]]):
            return
        price = self.data.Close[-1]
        atr = self.atr[-1]
        atr_pctile = self.atr_pctile[-1]
        if atr <= 0:
            return

        trail_config = {
            'trail_high_r': self.TRAIL_HIGH_R, 'trail_high_mult': self.TRAIL_HIGH_MULT,
            'trail_mid_r': self.TRAIL_MID_R, 'trail_mid_mult': self.TRAIL_MID_MULT,
            'trail_low_mult': self.TRAIL_LOW_MULT,
            'vol_high_th': self.VOL_HIGH_TH, 'vol_low_th': self.VOL_LOW_TH,
            'vol_high_scale': self.VOL_HIGH_SCALE, 'vol_low_scale': self.VOL_LOW_SCALE,
        }

        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3

            adapted_mult = get_vol_regime_trail(r_mult, atr_pctile, trail_config)
            trail_dist = adapted_mult * atr
            new_trail = price - trail_dist
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            effective_stop = max(self.stop_price, self.trailing_stop)
            exit_reason = None
            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                exit_reason = "deep_loser"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
                exit_reason = "mod_loser"
            elif price <= effective_stop:
                exit_reason = "stop"
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = "max_hold"
            if exit_reason:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trailing_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.partial_stage = 0
        else:
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return
            if self.prev_close[-1] < self.prev_it[-1] and price > self.it_line[-1]:
                stop_dist = self.ATR_STOP_MULT * atr
                if stop_dist <= 0:
                    return
                raw_size = self.RISK_PCT / (stop_dist / price)
                size = max(0.01, min(self.POS_CAP, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.entry_price = price
                    self.stop_price = price - stop_dist
                    adapted_init = get_vol_regime_trail(0, atr_pctile, trail_config)
                    self.trailing_stop = price - adapted_init * atr
                    self.bars_held = 0
                    self.initial_risk = stop_dist
                    self.partial_stage = 0


# ============================================================
# SWEEP: Test multiple vol regime configs
# ============================================================
def run_sweep():
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    data = {}
    for fname in sorted(files_4h):
        fpath = os.path.join(DATA_DIR, fname)
        df = pd.read_csv(fpath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')
        asset = fname.replace('.csv', '')
        data[asset] = df

    # Vol regime configs to sweep
    configs = [
        {'name': 'baseline (no vol regime)', 'high_th': 100, 'low_th': 0, 'high_scale': 1.0, 'low_scale': 1.0},  # effectively disabled
        {'name': 'mild (1.15/0.85)', 'high_th': 70, 'low_th': 30, 'high_scale': 1.15, 'low_scale': 0.85},
        {'name': 'moderate (1.25/0.80)', 'high_th': 70, 'low_th': 30, 'high_scale': 1.25, 'low_scale': 0.80},
        {'name': 'aggressive (1.40/0.70)', 'high_th': 70, 'low_th': 30, 'high_scale': 1.40, 'low_scale': 0.70},
        {'name': 'wide bands (1.25/0.80, th 60/40)', 'high_th': 60, 'low_th': 40, 'high_scale': 1.25, 'low_scale': 0.80},
        {'name': 'narrow bands (1.25/0.80, th 80/20)', 'high_th': 80, 'low_th': 20, 'high_scale': 1.25, 'low_scale': 0.80},
        {'name': 'asymmetric wide-only (1.30/1.0)', 'high_th': 70, 'low_th': 30, 'high_scale': 1.30, 'low_scale': 1.00},
        {'name': 'asymmetric tight-only (1.0/0.75)', 'high_th': 70, 'low_th': 30, 'high_scale': 1.00, 'low_scale': 0.75},
    ]

    strategies = [
        ('S1: ElasticMultiSignal', ElasticMultiSignalVolTrail, 'SOL-USD-4h'),
        ('S2: DonchianModern', DonchianModernVolTrail, 'BTC-USD-4h'),
        ('S3: Ehlers IT', EhlersITVolTrail, 'SOL-USD-4h'),
    ]

    print("=" * 90)
    print("BB_ALT3: VOLATILITY-REGIME ADAPTIVE TRAIL SWEEP")
    print("=" * 90)

    for strat_name, strat_cls, target_asset in strategies:
        print(f"\n{'='*90}")
        print(f"  {strat_name} on {target_asset}")
        print(f"{'='*90}")
        print(f"  {'Config':<40} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
        print(f"  {'-'*40} {'-'*8} {'-'*8} {'-'*8} {'-'*7} {'-'*6} {'-'*6}")

        df = data[target_asset]
        best_comp = 0
        best_config = None

        for cfg in configs:
            bt = Backtest(df, strat_cls, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run(
                VOL_HIGH_TH=cfg['high_th'],
                VOL_LOW_TH=cfg['low_th'],
                VOL_HIGH_SCALE=cfg['high_scale'],
                VOL_LOW_SCALE=cfg['low_scale'],
            )
            ret = stats['Return [%]']
            sharpe = stats['Sharpe Ratio']
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]']
            comp = compute_composite(ret, sharpe, dd, wr)

            marker = ""
            if comp > best_comp:
                best_comp = comp
                best_config = cfg['name']
                marker = " <-- BEST"

            print(f"  {cfg['name']:<40} {sharpe:>8.3f} {ret:>8.1f} {dd:>8.2f} {trades:>7} {wr:>6.1f} {comp:>6.1f}{marker}")

        print(f"\n  BEST: {best_config} (comp={best_comp:.1f})")

        # Run best config on all assets
        if best_comp > 0:
            best_cfg = [c for c in configs if c['name'] == best_config][0]
            print(f"\n  --- Best config on ALL assets ---")
            for asset_name, asset_df in sorted(data.items()):
                bt = Backtest(asset_df, strat_cls, cash=1_000_000, commission=0.0005, exclusive_orders=False)
                stats = bt.run(
                    VOL_HIGH_TH=best_cfg['high_th'],
                    VOL_LOW_TH=best_cfg['low_th'],
                    VOL_HIGH_SCALE=best_cfg['high_scale'],
                    VOL_LOW_SCALE=best_cfg['low_scale'],
                )
                ret = stats['Return [%]']
                sharpe = stats['Sharpe Ratio']
                dd = stats['Max. Drawdown [%]']
                trades = stats['# Trades']
                wr = stats['Win Rate [%]']
                comp = compute_composite(ret, sharpe, dd, wr)
                print(f"    {asset_name}: S={sharpe:.3f}, Ret={ret:+.1f}%, DD={dd:.2f}%, Trades={trades}, WR={wr:.1f}%, Comp={comp:.1f}")

    print(f"\n{'='*90}")
    print("SWEEP COMPLETE")


if __name__ == "__main__":
    run_sweep()
