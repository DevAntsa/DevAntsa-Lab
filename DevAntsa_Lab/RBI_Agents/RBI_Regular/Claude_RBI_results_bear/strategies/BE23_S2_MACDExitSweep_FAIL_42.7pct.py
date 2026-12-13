"""
BE23_S2_MACDExitSweep -- Grid sweep exit params on MACDDecay BTC standalone.

Baseline: MACDDecay BTC S=1.04, +41.4%, DD=-4.02%, 106 trades, comp 67.8
Uses StructuralFade-style exits (STOP=1.3, BE=1.0, P1R=1.0).
B8/B11 proved exit params are entry-specific.
MACD fires during momentum decay -- maybe needs wider stops like PanicCascade?

Sweep: STOP x BE x P1R x ATR_TARGET (4 params, ~108 combos)
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import warnings
warnings.filterwarnings('ignore')
from itertools import product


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


# -- Strategy ------------------------------------------------------------------

class MACDExitSweep(Strategy):
    # -- Regime --
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    # -- MACD entry params (B22 iter4 proven) --
    MACD_FAST = 12
    MACD_SLOW = 26
    MACD_SIGNAL = 9
    STRUCT_SHIFT = 8
    VOL_RATIO_MIN = 2.0
    VOL_LOOKBACK = 20
    ADX_MIN = 20
    RSI_MAX = 50
    RISK_PCT = 0.015

    # -- EXIT params (to be swept) --
    STOP_MULT = 1.3
    BE_R = 1.0
    P1R = 1.0
    P2R = 1.5
    P3R = 2.5
    PARTIAL1_PCT = 0.50
    PARTIAL2_PCT = 0.50
    PARTIAL3_PCT = 0.50
    HOLD_Q = 15
    HOLD_V = 13
    TRAIL_Q_START = 2.0
    TRAIL_V_START = 2.0
    TRAIL_END = 0.3
    ATR_TARGET = 1.2
    LOSER_BAR = 6
    LOSER_R = -0.7

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.macd_hist = self.I(calc_macd_hist, self.data.Close, self.MACD_FAST, self.MACD_SLOW, self.MACD_SIGNAL)
        self.macd_hist_prev = self.I(calc_macd_hist_shifted, self.data.Close, self.MACD_FAST, self.MACD_SLOW, self.MACD_SIGNAL, 1)
        self.struct_low = self.I(calc_shifted, self.data.Low, self.STRUCT_SHIFT)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_LOOKBACK)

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
            risk = self.risk_per_unit if self.risk_per_unit else atr * 1.5
            if risk <= 0:
                risk = atr * 1.5
            r_mult = (self.entry_price - price) / risk

            max_hold = self.HOLD_V if is_volatile else self.HOLD_Q
            trail_start = self.TRAIL_V_START if is_volatile else self.TRAIL_Q_START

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
            if profit_pts > self.ATR_TARGET * atr:
                self.position.close()
                self._reset()
                return

            if r_mult >= self.P3R and not self.partial3_done:
                self.position.close(portion=self.PARTIAL3_PCT)
                self.partial3_done = True
            elif r_mult >= self.P2R and not self.partial2_done:
                self.position.close(portion=self.PARTIAL2_PCT)
                self.partial2_done = True
            elif r_mult >= self.P1R and not self.partial1_done:
                self.position.close(portion=self.PARTIAL1_PCT)
                self.partial1_done = True

            if r_mult >= self.BE_R:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (self.TRAIL_END - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            return

        # -- ENTRY LOGIC --
        if price >= self.sma200[-1]:
            return

        hist = self.macd_hist[-1]
        hist_prev = self.macd_hist_prev[-1]
        if hist != hist or hist_prev != hist_prev:
            return
        if hist >= 0:
            return
        if hist >= hist_prev:
            return

        struct_ref = self.struct_low[-1]
        if struct_ref != struct_ref or price >= struct_ref:
            return

        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_RATIO_MIN:
            return

        adx_val = self.adx[-1]
        if adx_val != adx_val or adx_val < self.ADX_MIN:
            return

        rsi_val = self.rsi[-1]
        if rsi_val != rsi_val or rsi_val >= self.RSI_MAX:
            return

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
    filepath = os.path.join(data_dir, 'BTC-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    # Grid sweep: STOP x BE x P1R x ATR_TARGET
    stop_vals = [1.2, 1.3, 1.5]
    be_vals = [0.8, 1.0, 1.2]
    p1r_vals = [0.8, 1.0, 1.2]
    atr_target_vals = [1.0, 1.2, 1.5, 2.0]

    combos = list(product(stop_vals, be_vals, p1r_vals, atr_target_vals))
    print(f"Running {len(combos)} exit param combos on BTC...")

    results = []
    for i, (stop, be, p1r, atr_t) in enumerate(combos):
        bt = Backtest(df, MACDExitSweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(
            STOP_MULT=stop,
            BE_R=be,
            P1R=p1r,
            ATR_TARGET=atr_t,
        )

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd_val = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']

        s = sharpe if sharpe == sharpe else 0
        w = wr if wr == wr else 0
        comp = calc_composite(s, ret, dd_val, w)

        results.append({
            'stop': stop, 'be': be, 'p1r': p1r, 'atr_t': atr_t,
            'sharpe': s, 'ret': ret, 'dd': dd_val, 'trades': trades, 'wr': w, 'comp': comp,
        })

    # Sort by composite
    results.sort(key=lambda x: x['comp'], reverse=True)

    print(f"\n{'='*80}")
    print(f"TOP 10 CONFIGS (of {len(combos)})")
    print(f"{'='*80}")
    print(f"{'Rank':>4} | {'STOP':>5} | {'BE':>4} | {'P1R':>4} | {'ATR_T':>5} | {'S':>6} | {'Ret%':>6} | {'DD%':>6} | {'Tr':>4} | {'WR%':>5} | {'Comp':>5}")
    print("-" * 80)
    for rank, r in enumerate(results[:10], 1):
        print(f"{rank:4d} | {r['stop']:5.1f} | {r['be']:4.1f} | {r['p1r']:4.1f} | {r['atr_t']:5.1f} | {r['sharpe']:6.3f} | {r['ret']:6.1f} | {r['dd']:6.1f} | {r['trades']:4d} | {r['wr']:5.1f} | {r['comp']:5.1f}")

    print(f"\nBOTTOM 3:")
    for r in results[-3:]:
        print(f"  STOP={r['stop']}, BE={r['be']}, P1R={r['p1r']}, ATR_T={r['atr_t']}: S={r['sharpe']:.3f}, Ret={r['ret']:.1f}%, comp={r['comp']:.1f}")

    # Baseline comparison
    baseline = [r for r in results if r['stop'] == 1.3 and r['be'] == 1.0 and r['p1r'] == 1.0 and r['atr_t'] == 1.2]
    if baseline:
        b = baseline[0]
        rank = results.index(b) + 1
        print(f"\nBASELINE (STOP=1.3, BE=1.0, P1R=1.0, ATR_T=1.2): rank {rank}/{len(combos)}, comp={b['comp']:.1f}")

    # Run walk-forward on top config
    best = results[0]
    print(f"\n--- WALK-FORWARD on top config: STOP={best['stop']}, BE={best['be']}, P1R={best['p1r']}, ATR_T={best['atr_t']} ---")

    total_bars = len(df)
    for split_pct in [0.70, 0.60, 0.50]:
        train_end = int(total_bars * split_pct)
        df_train = df.iloc[:train_end].copy()
        df_test = df.iloc[train_end:].copy()

        bt_tr = Backtest(df_train, MACDExitSweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, MACDExitSweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats_tr = bt_tr.run(STOP_MULT=best['stop'], BE_R=best['be'], P1R=best['p1r'], ATR_TARGET=best['atr_t'])
        stats_te = bt_te.run(STOP_MULT=best['stop'], BE_R=best['be'], P1R=best['p1r'], ATR_TARGET=best['atr_t'])

        s_tr = stats_tr['Sharpe Ratio']
        s_te = stats_te['Sharpe Ratio']

        print(f"\n  BTC {int(split_pct*100)}/{int((1-split_pct)*100)} WALK-FORWARD:")
        if s_tr == s_tr and s_tr > 0 and s_te == s_te:
            ratio = s_te / s_tr
            print(f"  Train S={s_tr:.4f} ({stats_tr['# Trades']} trades)")
            print(f"  Test  S={s_te:.4f} ({stats_te['# Trades']} trades)")
            print(f"  Ratio: {ratio:.2%} {'ROBUST' if ratio >= 0.70 else 'WEAK'}")
        else:
            s_tr_s = 'NaN' if s_tr != s_tr else f'{s_tr:.4f}'
            s_te_s = 'NaN' if s_te != s_te else f'{s_te:.4f}'
            print(f"  Train S={s_tr_s}, Test S={s_te_s}")
            print(f"  Cannot compute ratio")
