"""
BE14_S3_SOLTripleRiskSweep -- Grid sweep on risk allocation for 3-signal portfolio.

Uses S2's entry-specific exit architecture as base.
Sweeps risk allocation across 3 signals + position cap.

Sweep axes (54 combos):
  RISK_A (EmaRejection):  [1.5%, 2.0%, 2.5%]
  RISK_B (TSI Decay):     [0.5%, 1.0%, 1.5%]
  RISK_C (ExpandingBody): [0.8%, 1.5%, 2.0%]
  POS_CAP:                [0.5, 0.7]

Base exit params from S2 best:
  Signal A: STOP=1.5, BE=0.6, P1R=1.2, hold 12/11, trail 1.8/2.0, loser bar5/-0.5
  Signal B/C: STOP=1.3, BE=0.15, P1R=0.6, hold 10/9, trail 1.1/1.3, 3-tier loser
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import itertools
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

def calc_tsi(data, r=25, s=13):
    close = pd.Series(data)
    diff = close.diff()
    smooth1 = diff.ewm(span=r, min_periods=r, adjust=False).mean()
    smooth2 = smooth1.ewm(span=s, min_periods=s, adjust=False).mean()
    abs_smooth1 = diff.abs().ewm(span=r, min_periods=r, adjust=False).mean()
    abs_smooth2 = abs_smooth1.ewm(span=s, min_periods=s, adjust=False).mean()
    tsi = 100 * (smooth2 / abs_smooth2.replace(0, np.nan))
    return tsi

def calc_tsi_shifted(data, r, s, shift_bars):
    tsi = calc_tsi(data, r, s)
    return tsi.shift(shift_bars)

def calc_shifted(data, shift_bars):
    s = pd.Series(data)
    return s.shift(shift_bars)

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)

def calc_vol_avg(volume, period):
    v = pd.Series(volume)
    return v.rolling(period, min_periods=period).mean()

def calc_body_size(open_data, close_data):
    o = pd.Series(open_data)
    c = pd.Series(close_data)
    return (c - o).abs()

def calc_is_red(open_data, close_data):
    o = pd.Series(open_data)
    c = pd.Series(close_data)
    return (c < o).astype(float)


# -- Strategy ------------------------------------------------------------------

class SOLTripleRiskSweep(Strategy):
    # -- Common --
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    # -- Signal A: EmaRejection params --
    EMA_PERIOD = 50
    ADX_PERIOD = 14
    ADX_MIN = 20
    RSI_PERIOD = 17
    RSI_MAX = 45
    PROXIMITY_THRESHOLD = 0.008
    REJECTION_MULT = 0.985
    RISK_A = 0.020  # Sweep best: 2.0%

    # -- Signal A: EmaRejection EXIT params (B12 optimal) --
    STOP_A = 1.5
    BE_A = 0.6
    HOLD_Q_A = 12
    HOLD_V_A = 11
    TRAIL_Q_START_A = 1.8
    TRAIL_V_START_A = 2.0
    TRAIL_END_A = 0.3
    ATR_TARGET_A = 2.5
    LOSER_BAR_A = 5
    LOSER_R_A = -0.5
    P1R_A = 1.2
    P2R_A = 2.0
    P3R_A = 3.0

    # -- Signal B: TSI Decay params --
    TSI_R = 25
    TSI_S = 13
    TSI_THRESH = -5.0
    STRUCT_SHIFT = 10
    VOL_RATIO_B = 2.0
    VOL_LOOKBACK_B = 20
    ADX_MIN_B = 20
    RISK_B = 0.005  # Sweep best: 0.5% (was 1.0%)

    # -- Signal B/C: Optimized EXIT params (S2 iter12 best) --
    STOP_BC = 1.3
    BE_BC = 0.15
    HOLD_Q_BC = 10
    HOLD_V_BC = 9
    TRAIL_Q_START_BC = 1.1
    TRAIL_V_START_BC = 1.3
    TRAIL_END_BC = 0.3
    ATR_TARGET_BC = 2.5
    DEEP_LOSER_BAR_BC = 2
    DEEP_LOSER_R_BC = -1.0
    MID_LOSER_BAR_BC = 5
    MID_LOSER_R_BC = -0.2
    LATE_LOSER_BAR_BC = 6
    LATE_LOSER_R_BC = 0.0
    P1R_BC = 0.6
    P2R_BC = 1.5
    P3R_BC = 2.5

    # -- Signal C: ExpandingBody params --
    VOL_AVG_PERIOD_C = 25
    VOL_MULT_C = 2.0
    RISK_C = 0.020  # Sweep best: 2.0% (was 1.5%)

    # Shared partial sizes
    PARTIAL1_PCT = 0.35
    PARTIAL2_PCT = 0.40
    PARTIAL3_PCT = 0.50

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, self.ADX_PERIOD)

        self.ema50 = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.plus_di = self.I(calc_plus_di, self.data.High, self.data.Low, self.data.Close, self.ADX_PERIOD)
        self.minus_di = self.I(calc_minus_di, self.data.High, self.data.Low, self.data.Close, self.ADX_PERIOD)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.prox_0 = self.I(calc_ema_proximity, self.data.Close, self.ema50, self.PROXIMITY_THRESHOLD)
        self.prox_1 = self.I(calc_ema_proximity_shifted, self.data.Close, self.ema50, self.PROXIMITY_THRESHOLD, 1)
        self.prox_2 = self.I(calc_ema_proximity_shifted, self.data.Close, self.ema50, self.PROXIMITY_THRESHOLD, 2)

        self.tsi = self.I(calc_tsi, self.data.Close, self.TSI_R, self.TSI_S)
        self.tsi_2 = self.I(calc_tsi_shifted, self.data.Close, self.TSI_R, self.TSI_S, 2)
        self.struct_low = self.I(calc_shifted, self.data.Low, self.STRUCT_SHIFT)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_LOOKBACK_B)

        self.vol_avg_c = self.I(calc_vol_avg, self.data.Volume, self.VOL_AVG_PERIOD_C)
        self.body_0 = self.I(calc_body_size, self.data.Open, self.data.Close)
        self.body_1 = self.I(calc_shifted, self.body_0, 1)
        self.body_2 = self.I(calc_shifted, self.body_0, 2)
        self.red_0 = self.I(calc_is_red, self.data.Open, self.data.Close)
        self.red_1 = self.I(calc_shifted, self.red_0, 1)

        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False
        self.signal_type = None

    def _get_regime_scale(self):
        roc_l = self.roc_long[-1]
        if roc_l != roc_l:
            return 1.0
        if roc_l > self.REGIME_BULL_THRESH:
            return self.REGIME_SCALE
        return 1.0

    def _check_signal_a(self, price):
        adx_val = self.adx[-1]
        if adx_val != adx_val or adx_val < self.ADX_MIN:
            return 0
        pdi = self.plus_di[-1]
        mdi = self.minus_di[-1]
        if pdi != pdi or mdi != mdi or mdi <= pdi:
            return 0
        rsi_val = self.rsi[-1]
        if rsi_val != rsi_val or rsi_val >= self.RSI_MAX:
            return 0
        was_near = False
        for prox in [self.prox_0, self.prox_1, self.prox_2]:
            val = prox[-1]
            if val == val and val > 0.5:
                was_near = True
                break
        if not was_near:
            return 0
        ema_val = self.ema50[-1]
        if ema_val != ema_val or price >= ema_val * self.REJECTION_MULT:
            return 0
        return self.RISK_A

    def _check_signal_b(self, price):
        tsi_val = self.tsi[-1]
        tsi_prev = self.tsi_2[-1]
        if tsi_val != tsi_val or tsi_prev != tsi_prev:
            return 0
        if tsi_val >= self.TSI_THRESH:
            return 0
        if tsi_val >= tsi_prev:
            return 0
        struct_ref = self.struct_low[-1]
        if struct_ref != struct_ref or price >= struct_ref:
            return 0
        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_RATIO_B:
            return 0
        adx_val = self.adx[-1]
        if adx_val != adx_val or adx_val < self.ADX_MIN_B:
            return 0
        return self.RISK_B

    def _check_signal_c(self, price):
        red_n = self.red_0[-1]
        red_n1 = self.red_1[-1]
        if red_n != red_n or red_n1 != red_n1:
            return 0
        if red_n < 0.5 or red_n1 < 0.5:
            return 0
        body_n = self.body_0[-1]
        body_n1 = self.body_1[-1]
        body_n2 = self.body_2[-1]
        if body_n != body_n or body_n1 != body_n1 or body_n2 != body_n2:
            return 0
        if not (body_n > body_n1 > body_n2):
            return 0
        vol = self.data.Volume[-1]
        vol_a = self.vol_avg_c[-1]
        if vol_a != vol_a or vol_a <= 0:
            return 0
        if vol < self.VOL_MULT_C * vol_a:
            return 0
        return self.RISK_C

    def _get_exit_params(self, is_volatile):
        if self.signal_type == 'A':
            max_hold = self.HOLD_V_A if is_volatile else self.HOLD_Q_A
            trail_start = self.TRAIL_V_START_A if is_volatile else self.TRAIL_Q_START_A
            trail_end = self.TRAIL_END_A
            atr_target = self.ATR_TARGET_A
            be_r = self.BE_A
            p1r = self.P1R_A
            p2r = self.P2R_A
            p3r = self.P3R_A
        else:
            max_hold = self.HOLD_V_BC if is_volatile else self.HOLD_Q_BC
            trail_start = self.TRAIL_V_START_BC if is_volatile else self.TRAIL_Q_START_BC
            trail_end = self.TRAIL_END_BC
            atr_target = self.ATR_TARGET_BC
            be_r = self.BE_BC
            p1r = self.P1R_BC
            p2r = self.P2R_BC
            p3r = self.P3R_BC
        return max_hold, trail_start, trail_end, atr_target, be_r, p1r, p2r, p3r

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

        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else atr * 1.5
            if risk <= 0:
                risk = atr * 1.5
            r_mult = (self.entry_price - price) / risk

            max_hold, trail_start, trail_end, atr_target, be_r, p1r, p2r, p3r = self._get_exit_params(is_volatile)

            if high >= self.trail_stop:
                self.position.close()
                self._reset()
                return

            if self.signal_type == 'A':
                if self.bars_held >= self.LOSER_BAR_A and r_mult < self.LOSER_R_A:
                    self.position.close()
                    self._reset()
                    return
            else:
                if self.bars_held >= self.DEEP_LOSER_BAR_BC and r_mult < self.DEEP_LOSER_R_BC:
                    self.position.close()
                    self._reset()
                    return
                if self.bars_held >= self.MID_LOSER_BAR_BC and r_mult < self.MID_LOSER_R_BC:
                    self.position.close()
                    self._reset()
                    return
                if self.bars_held >= self.LATE_LOSER_BAR_BC and r_mult <= self.LATE_LOSER_R_BC:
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

            if r_mult >= p3r and not self.partial3_done:
                self.position.close(portion=self.PARTIAL3_PCT)
                self.partial3_done = True
            elif r_mult >= p2r and not self.partial2_done:
                self.position.close(portion=self.PARTIAL2_PCT)
                self.partial2_done = True
            elif r_mult >= p1r and not self.partial1_done:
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

        if price >= self.sma200[-1]:
            return

        risk_pct = self._check_signal_a(price)
        sig = 'A'
        if risk_pct == 0:
            risk_pct = self._check_signal_b(price)
            sig = 'B'
        if risk_pct == 0:
            risk_pct = self._check_signal_c(price)
            sig = 'C'
        if risk_pct == 0:
            return

        regime_scale = self._get_regime_scale()
        risk_pct = risk_pct * regime_scale
        stop_mult = self.STOP_A if sig == 'A' else self.STOP_BC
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
        self.signal_type = sig

    def _reset(self):
        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False
        self.signal_type = None


# -- Execution: Grid Sweep -----------------------------------------------------

def calc_composite(sharpe, ret, dd, wr):
    s_n = min(max(sharpe if sharpe == sharpe else 0, 0), 2.0) / 2.0
    r_n = min(max(ret, 0), 50.0) / 50.0
    d_n = 1.0 - min(abs(dd), 50.0) / 50.0
    w_n = min(max(wr if wr == wr else 0, 0), 100.0) / 100.0
    return (0.45 * s_n + 0.25 * r_n + 0.20 * d_n + 0.10 * w_n) * 100


if __name__ == '__main__':
    data_dir = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

    # Load SOL data once
    filepath = os.path.join(data_dir, 'SOL-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    # Sweep grid
    risk_a_vals = [0.015, 0.020, 0.025]
    risk_b_vals = [0.005, 0.010, 0.015]
    risk_c_vals = [0.008, 0.015, 0.020]
    cap_vals = [0.5, 0.7]

    combos = list(itertools.product(risk_a_vals, risk_b_vals, risk_c_vals, cap_vals))
    print(f"Sweeping {len(combos)} combos on SOL-USD-4h...")

    results = []
    for i, (ra, rb, rc, cap) in enumerate(combos):
        bt = Backtest(df, SOLTripleRiskSweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(RISK_A=ra, RISK_B=rb, RISK_C=rc, POS_CAP=cap)

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']

        s = sharpe if sharpe == sharpe else 0
        w = wr if wr == wr else 0
        comp = calc_composite(s, ret, dd, w)

        results.append({
            'ra': ra, 'rb': rb, 'rc': rc, 'cap': cap,
            'sharpe': s, 'ret': ret, 'dd': dd, 'trades': trades,
            'wr': w, 'comp': comp
        })

        if (i + 1) % 9 == 0:
            print(f"  {i+1}/{len(combos)} done...")

    # Sort by composite
    results.sort(key=lambda x: x['comp'], reverse=True)

    print(f"\n{'='*80}")
    print(f"TOP 10 COMBOS (SOL-USD-4h)")
    print(f"{'='*80}")
    print(f"{'Rank':>4} {'RA%':>5} {'RB%':>5} {'RC%':>5} {'Cap':>4} {'S':>6} {'Ret%':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5} {'Comp':>5}")
    print("-" * 70)
    for rank, r in enumerate(results[:10], 1):
        print(f"{rank:>4} {r['ra']*100:>5.1f} {r['rb']*100:>5.1f} {r['rc']*100:>5.1f} {r['cap']:>4.1f} "
              f"{r['sharpe']:>6.3f} {r['ret']:>7.2f} {r['dd']:>7.2f} {r['trades']:>4} {r['wr']:>5.1f} {r['comp']:>5.1f}")

    # Run best combo on all assets + walk-forward
    best = results[0]
    print(f"\n{'='*60}")
    print(f"BEST COMBO: RA={best['ra']*100:.1f}% RB={best['rb']*100:.1f}% RC={best['rc']*100:.1f}% CAP={best['cap']}")
    print(f"SOL: S={best['sharpe']:.4f} Ret={best['ret']:.2f}% DD={best['dd']:.2f}% Trades={best['trades']} WR={best['wr']:.1f}% Comp={best['comp']:.1f}")
    print(f"{'='*60}")

    # Multi-asset with best combo
    assets = ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']
    for asset_file in assets:
        fp = os.path.join(data_dir, asset_file)
        if not os.path.exists(fp):
            continue
        dfa = pd.read_csv(fp)
        dfa = dfa.rename(columns={'datetime': 'Date'})
        dfa['Date'] = pd.to_datetime(dfa['Date'])
        dfa = dfa.set_index('Date')

        bt = Backtest(dfa, SOLTripleRiskSweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(RISK_A=best['ra'], RISK_B=best['rb'], RISK_C=best['rc'], POS_CAP=best['cap'])

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        exp = stats['Expectancy [%]']

        print(f"\n--- {asset_file} ---")
        print(f"Return [%]:       {ret:.2f}")
        print(f"Sharpe Ratio:     {sharpe:.4f}" if sharpe == sharpe else "Sharpe Ratio:     NaN")
        print(f"Max Drawdown [%]: {dd:.2f}")
        print(f"# Trades:         {trades}")
        print(f"Win Rate [%]:     {wr:.1f}" if wr == wr else "Win Rate [%]:     NaN")
        print(f"Expectancy [%]:   {exp:.2f}" if exp == exp else "Expectancy [%]:   NaN")

    # Walk-forward on SOL with best combo
    total_bars = len(df)
    for split_pct in [0.70, 0.60, 0.50]:
        train_end = int(total_bars * split_pct)
        df_train = df.iloc[:train_end].copy()
        df_test = df.iloc[train_end:].copy()

        bt_tr = Backtest(df_train, SOLTripleRiskSweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, SOLTripleRiskSweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats_tr = bt_tr.run(RISK_A=best['ra'], RISK_B=best['rb'], RISK_C=best['rc'], POS_CAP=best['cap'])
        stats_te = bt_te.run(RISK_A=best['ra'], RISK_B=best['rb'], RISK_C=best['rc'], POS_CAP=best['cap'])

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
