"""
BE13_S3_SOLTSIDecaySweep -- Grid sweep on TSI Decay exit params.

Applies S2 findings (BE=0.3, stop 1.3x, earlier partials, wider deep loser)
to TSI Decay entry and sweeps critical exit parameters.

Sweep axes (144 combos):
  BE_R:          [0.2, 0.3, 0.4, 0.6]
  STOP_ATR_MULT: [1.1, 1.3, 1.5]
  P1R:           [0.8, 1.0, 1.2]
  DEEP_LOSER_R:  [-0.5, -0.7, -1.0, -1.3]

Entry (5 conditions -- ALL required, from B12 S2):
  1. Close < SMA(200)                        (bear regime gate)
  2. TSI(25,13) < -5 AND TSI declining       (worsening momentum)
  3. Close < 10-bar shifted low              (structural weakness)
  4. Volume > 2.0x avg(20)                   (selling conviction)
  5. ADX > 20                                (trend strength)

Exit: SOL-optimized architecture with swept params.
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import warnings
import itertools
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

def calc_shifted_low(low, shift_bars):
    s = pd.Series(low)
    return s.shift(shift_bars)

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

class SOLTSIDecaySweep(Strategy):
    # Entry params (fixed from B12)
    SMA_PERIOD = 200
    TSI_R = 25
    TSI_S = 13
    TSI_THRESH = -5.0
    STRUCT_SHIFT = 10
    VOL_RATIO = 2.0
    VOL_LOOKBACK = 20
    ADX_PERIOD = 14
    ADX_MIN = 20

    # Risk & sizing
    ATR_PERIOD = 14
    RISK_PCT = 0.015
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5

    # SWEPT EXIT PARAMS (optimal from 144-combo grid)
    STOP_ATR_MULT = 1.3
    BE_R = 0.3
    PARTIAL1_R = 1.0
    DEEP_LOSER_R = -1.0

    # Fixed exit params
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    QUIET_MAX_HOLD = 10
    VOL_MAX_HOLD = 9
    QUIET_TRAIL_START = 1.8
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 2.0
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 2.5
    VOL_ATR_TARGET = 2.5

    DEEP_LOSER_BAR = 3
    MID_LOSER_BAR = 6
    MID_LOSER_R = -0.2
    LATE_LOSER_BAR = 8
    LATE_LOSER_R = 0.0

    PARTIAL1_PCT = 0.35
    PARTIAL2_R = 2.0
    PARTIAL2_PCT = 0.40
    PARTIAL3_R = 3.0
    PARTIAL3_PCT = 0.50

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.tsi = self.I(calc_tsi, self.data.Close, self.TSI_R, self.TSI_S)
        self.tsi_2 = self.I(calc_tsi_shifted, self.data.Close, self.TSI_R, self.TSI_S, 2)
        self.struct_low = self.I(calc_shifted_low, self.data.Low, self.STRUCT_SHIFT)
        self.vol_ratio_ind = self.I(calc_vol_ratio, self.data.Volume, self.VOL_LOOKBACK)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, self.ADX_PERIOD)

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

        # -- ENTRY LOGIC: TSI Decay --
        if price >= self.sma200[-1]:
            return

        tsi_val = self.tsi[-1]
        tsi_prev = self.tsi_2[-1]
        if tsi_val != tsi_val or tsi_prev != tsi_prev:
            return
        if tsi_val >= self.TSI_THRESH:
            return
        if tsi_val >= tsi_prev:
            return

        struct_ref = self.struct_low[-1]
        if struct_ref != struct_ref or price >= struct_ref:
            return

        vr = self.vol_ratio_ind[-1]
        if vr != vr or vr < self.VOL_RATIO:
            return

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

    # Sweep axes
    be_r_values = [0.2, 0.3, 0.4, 0.6]
    stop_values = [1.1, 1.3, 1.5]
    p1r_values = [0.8, 1.0, 1.2]
    deep_r_values = [-0.5, -0.7, -1.0, -1.3]

    combos = list(itertools.product(be_r_values, stop_values, p1r_values, deep_r_values))
    print(f"=== SOL TSI Decay Exit Sweep: {len(combos)} combos ===")

    results = []
    for i, (be_r, stop_mult, p1r, deep_r) in enumerate(combos):
        try:
            bt = Backtest(df, SOLTSIDecaySweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run(
                BE_R=be_r,
                STOP_ATR_MULT=stop_mult,
                PARTIAL1_R=p1r,
                DEEP_LOSER_R=deep_r,
            )

            ret = stats['Return [%]']
            sharpe = stats['Sharpe Ratio']
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]']

            s = sharpe if sharpe == sharpe else 0
            w = wr if wr == wr else 0
            comp = calc_composite(s, ret, dd, w)

            results.append({
                'be_r': be_r, 'stop': stop_mult, 'p1r': p1r, 'deep_r': deep_r,
                'sharpe': s, 'ret': ret, 'dd': dd, 'trades': trades, 'wr': w, 'comp': comp
            })

            if (i + 1) % 36 == 0:
                print(f"  ... {i+1}/{len(combos)} complete")
        except Exception as e:
            print(f"  ERROR at combo {i}: {e}")
            continue

    # Sort by composite
    results.sort(key=lambda x: x['comp'], reverse=True)

    print(f"\n{'='*80}")
    print(f"TOP 15 COMBOS (by composite)")
    print(f"{'='*80}")
    print(f"{'Rank':<5} {'BE_R':<6} {'STOP':<6} {'P1R':<6} {'DEEP_R':<8} {'S':<8} {'Ret%':<8} {'DD%':<8} {'Trds':<6} {'WR%':<7} {'Comp':<6}")
    print("-" * 80)
    for rank, r in enumerate(results[:15], 1):
        print(f"{rank:<5} {r['be_r']:<6.1f} {r['stop']:<6.1f} {r['p1r']:<6.1f} {r['deep_r']:<8.1f} {r['sharpe']:<8.3f} {r['ret']:<8.2f} {r['dd']:<8.2f} {r['trades']:<6} {r['wr']:<7.1f} {r['comp']:<6.1f}")

    # Also show baseline for comparison
    print(f"\nBaseline (B12 optimal): BE=0.6, STOP=1.5, P1R=1.2, DEEP_R=-0.7")

    # Run best combo on all assets + walk-forward
    if results:
        best = results[0]
        print(f"\n{'='*80}")
        print(f"BEST COMBO: BE={best['be_r']}, STOP={best['stop']}, P1R={best['p1r']}, DEEP_R={best['deep_r']}")
        print(f"SOL: S={best['sharpe']:.3f}, Ret={best['ret']:.2f}%, DD={best['dd']:.2f}%, Trades={best['trades']}, WR={best['wr']:.1f}%, Comp={best['comp']:.1f}")
        print(f"{'='*80}")

        # Run on BTC and ETH
        for asset_file in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv']:
            fp = os.path.join(data_dir, asset_file)
            if not os.path.exists(fp):
                continue
            df_a = pd.read_csv(fp)
            df_a = df_a.rename(columns={'datetime': 'Date'})
            df_a['Date'] = pd.to_datetime(df_a['Date'])
            df_a = df_a.set_index('Date')

            bt = Backtest(df_a, SOLTSIDecaySweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run(
                BE_R=best['be_r'],
                STOP_ATR_MULT=best['stop'],
                PARTIAL1_R=best['p1r'],
                DEEP_LOSER_R=best['deep_r'],
            )
            ret = stats['Return [%]']
            sharpe = stats['Sharpe Ratio']
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]']
            s = sharpe if sharpe == sharpe else 0
            w = wr if wr == wr else 0
            comp = calc_composite(s, ret, dd, w)
            print(f"{asset_file}: S={s:.3f}, Ret={ret:.2f}%, DD={dd:.2f}%, Trades={trades}, WR={w:.1f}%, Comp={comp:.1f}")

        # Walk-forward on SOL with best params
        total_bars = len(df)
        for split_pct in [0.70, 0.60, 0.50]:
            train_end = int(total_bars * split_pct)
            df_train = df.iloc[:train_end].copy()
            df_test = df.iloc[train_end:].copy()

            bt_tr = Backtest(df_train, SOLTSIDecaySweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            bt_te = Backtest(df_test, SOLTSIDecaySweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats_tr = bt_tr.run(BE_R=best['be_r'], STOP_ATR_MULT=best['stop'], PARTIAL1_R=best['p1r'], DEEP_LOSER_R=best['deep_r'])
            stats_te = bt_te.run(BE_R=best['be_r'], STOP_ATR_MULT=best['stop'], PARTIAL1_R=best['p1r'], DEEP_LOSER_R=best['deep_r'])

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
