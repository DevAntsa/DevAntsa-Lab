# T09 DirectionalIgnition - Sweep-Optimized (B10 Sweep, 294 backtests)
# Best BTC combo: AD (adx_thresh=25, ema_span=21) -> BTC S=1.232, R=+17.0%, DD=-2.7%
# Cross-asset: avgS=0.637, ETH S=0.310, SOL S=0.370
# Changes from baseline: adx_thresh 22->25, ema_span 25->21
# Signal: ADX cross above 25 + DI bullish + EMA(21) + SMA(200) + volume gate
# Exit: ADX cross below 25 OR DI bearish OR close<EMA(21) OR close<SMA(200)
# Validation: BTC MARGINAL (WF 6/9 all positive, WFO 2/3)
import pandas as pd
import numpy as np
from backtesting import Strategy

def wilders_smoothing(series, period):
    if len(series) == 0:
        return pd.Series(dtype=float)
    smoothed = series.copy()
    smoothed.iloc[:period] = np.nan
    if period > 0 and len(series) >= period:
        smoothed.iloc[period - 1] = series.iloc[:period].mean()
        for i in range(period, len(smoothed)):
            smoothed.iloc[i] = smoothed.iloc[i - 1] * (period - 1) / period + series.iloc[i] / period
    return smoothed

def calculate_atr(h, l, c, period=17):
    h = pd.Series(h)
    l = pd.Series(l)
    c = pd.Series(c)
    tr_df = pd.DataFrame({
        'tr1': h - l,
        'tr2': np.abs(h - c.shift(1)),
        'tr3': np.abs(l - c.shift(1))
    })
    tr = tr_df.max(axis=1)
    atr = wilders_smoothing(tr, period)
    return atr

def calculate_dmi(h, l, c, period=17):
    h = pd.Series(h)
    l = pd.Series(l)
    c = pd.Series(c)
    up = h.diff()
    down = l.shift(1) - l
    plus_dm = pd.Series(np.zeros(len(h)), index=h.index)
    minus_dm = pd.Series(np.zeros(len(h)), index=h.index)
    cond_plus = (up > down) & (up > 0)
    cond_minus = (down > up) & (down > 0)
    plus_dm[cond_plus] = up[cond_plus]
    minus_dm[cond_minus] = down[cond_minus]
    tr_df = pd.DataFrame({
        'tr1': h - l,
        'tr2': np.abs(h - c.shift(1)),
        'tr3': np.abs(l - c.shift(1))
    })
    tr = tr_df.max(axis=1)
    atr = wilders_smoothing(tr, period)
    p_dm = wilders_smoothing(plus_dm, period)
    m_dm = wilders_smoothing(minus_dm, period)
    pdi = 100 * (p_dm / atr)
    mdi = 100 * (m_dm / atr)
    dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    adx = wilders_smoothing(dx, period)
    return adx, pdi, mdi

class T09_DirectionalIgnition(Strategy):
    ADX_THRESH = 25      # was 22 -> more selective trend ignition
    EMA_SPAN = 21        # was 25 -> faster EMA exit cuts losers quicker

    def init(self):
        self.adx, self.pdi, self.mdi = self.I(calculate_dmi, self.data.High, self.data.Low, self.data.Close)
        self.atr = self.I(calculate_atr, self.data.High, self.data.Low, self.data.Close)
        self.ema21 = self.I(lambda x: pd.Series(x).ewm(span=self.EMA_SPAN).mean(), self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.highest_since_entry = None
        self.initial_atr = None

    def next(self):
        current_price = self.data.Close[-1]
        atr = self.atr[-1]
        if pd.isna(atr) or atr <= 0 or pd.isna(self.adx[-1]) or pd.isna(self.pdi[-1]) or pd.isna(self.mdi[-1]) or pd.isna(self.ema21[-1]) or pd.isna(self.sma200[-1]) or pd.isna(self.vol_avg[-1]):
            return

        adx_cross_up = self.adx[-1] > self.ADX_THRESH and self.adx[-2] <= self.ADX_THRESH
        pdi_gt_mdi = self.pdi[-1] > self.mdi[-1]
        above_ema = current_price > self.ema21[-1]
        above_sma = current_price > self.sma200[-1]
        vol_ok = self.data.Volume[-1] >= 1.1 * self.vol_avg[-1]
        entry_signal = adx_cross_up and pdi_gt_mdi and above_ema and above_sma and vol_ok

        if not self.position and entry_signal:
            entry_price = current_price
            stop_dist = 2.8 * atr
            raw_size = 0.01 / (stop_dist / entry_price)
            size = max(0.01, min(0.5, raw_size))
            if 0 < size < 1:
                self.buy(size=size)
                self.entry_price = entry_price
                self.trailing_stop = entry_price - stop_dist
                self.highest_since_entry = self.data.High[-1]
                self.initial_atr = atr
                self.bars_held = 0

        if self.position and self.entry_price:
            self.bars_held += 1

            adx_cross_down = self.adx[-1] < self.ADX_THRESH and self.adx[-2] >= self.ADX_THRESH
            di_bear = self.pdi[-1] < self.mdi[-1]
            below_ema = current_price < self.ema21[-1]
            below_sma = current_price < self.sma200[-1]
            signal_exit = adx_cross_down or di_bear or below_ema or below_sma

            if signal_exit:
                self.position.close()
                self._reset_trade_state()
                return

            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (current_price - self.entry_price) / self.entry_price
            initial_risk_pct = 2.8 * self.initial_atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            if risk_multiples >= 3.0:
                trail_mult = 2.0
            elif risk_multiples >= 1.5:
                trail_mult = 2.5
            else:
                trail_mult = 3.0

            current_atr = self.atr[-1]
            new_trail = self.highest_since_entry - trail_mult * current_atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                self._reset_trade_state()
                return
            elif self.bars_held >= 180:
                self.position.close()
                self._reset_trade_state()

    def _reset_trade_state(self):
        self.entry_price = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.initial_atr = None
        self.bars_held = 0
