"""
BE08_S3_BTCGridSweep -- Grid sweep optimization on BTC StructuralFade.

S2 sequential iteration found BTC S=1.063 with specific params.
Grid sweep tests combinations simultaneously to find multi-parameter synergies
(same methodology that pushed ETH from S=1.41 to S=1.60 in B6).

Sweep axes:
1. VOL_RATIO: [1.5, 1.7, 1.9] (sweet spot search)
2. PARTIAL1_R: [0.5, 0.8, 1.0] (partial timing)
3. DEEP_LOSER_BAR/R: [(5,-0.5), (6,-0.7), (7,-0.9)] (loser cut timing)
4. STOP_ATR_MULT: [1.2, 1.3, 1.4] (stop distance)

Total: 3x3x3x3 = 81 combinations on BTC-4h.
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

def RSI(data, period=14):
    s = pd.Series(data)
    delta = s.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.ewm(alpha=1/period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def calc_rsi_shifted(data, period, shift_bars):
    rsi = RSI(data, period)
    return rsi.shift(shift_bars)

def calc_shifted_low(low, shift_bars):
    s = pd.Series(low)
    return s.shift(shift_bars)

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)


# -- Strategy ------------------------------------------------------------------

class BTCGridSweep(Strategy):
    # Entry params (fixed)
    SMA_PERIOD = 200
    RSI_PERIOD = 17
    RSI_FADE_LEVEL = 50
    STRUCT_SHIFT = 18
    VOL_LOOKBACK = 24
    ATR_PERIOD = 14
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5

    # Regime filter (fixed)
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    # Fixed exit params (B1 optimal for BTC)
    RISK_PCT = 0.02
    BE_R = 0.8
    QUIET_MAX_HOLD = 15
    VOL_MAX_HOLD = 13
    QUIET_TRAIL_START = 1.8
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 2.0
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 1.2
    VOL_ATR_TARGET = 2.0
    PARTIAL2_R = 2.0
    PARTIAL2_PCT = 0.40
    PARTIAL3_R = 3.0
    PARTIAL3_PCT = 0.50
    PARTIAL1_PCT = 0.35

    # SWEEP AXES (class-level defaults, overridden per combo)
    VOL_RATIO = 1.7
    PARTIAL1_R = 0.8
    DEEP_LOSER_BAR = 6
    DEEP_LOSER_R = -0.7
    STOP_ATR_MULT = 1.3

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.rsi_1 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 1)
        self.rsi_2 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 2)
        self.rsi_3 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 3)
        self.struct_low = self.I(calc_shifted_low, self.data.Low, self.STRUCT_SHIFT)
        self.vol_ratio_ind = self.I(calc_vol_ratio, self.data.Volume, self.VOL_LOOKBACK)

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
        if self.rsi[-1] != self.rsi[-1]:
            return

        atr_p = self.atr_pct[-1]
        is_volatile = (atr_p == atr_p and atr_p >= self.VOL_THRESHOLD)
        max_hold = self.VOL_MAX_HOLD if is_volatile else self.QUIET_MAX_HOLD
        trail_start = self.VOL_TRAIL_START if is_volatile else self.QUIET_TRAIL_START
        trail_end = self.VOL_TRAIL_END if is_volatile else self.QUIET_TRAIL_END
        atr_target = self.VOL_ATR_TARGET if is_volatile else self.QUIET_ATR_TARGET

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

        # Entry
        if price >= self.sma200[-1]:
            return

        regime_scale = self._get_regime_scale()

        if self.rsi[-1] >= self.RSI_FADE_LEVEL:
            return

        rsi_was_above = False
        for shifted_rsi in [self.rsi_1, self.rsi_2, self.rsi_3]:
            val = shifted_rsi[-1]
            if val == val and val >= self.RSI_FADE_LEVEL:
                rsi_was_above = True
                break
        if not rsi_was_above:
            return

        struct_ref = self.struct_low[-1]
        if struct_ref != struct_ref or price >= struct_ref:
            return

        vr = self.vol_ratio_ind[-1]
        if vr != vr or vr < self.VOL_RATIO:
            return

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


# -- Grid Sweep ----------------------------------------------------------------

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

    # Sweep axes
    vol_ratios = [1.5, 1.7, 1.9]
    partial1_rs = [0.5, 0.8, 1.0]
    loser_cuts = [(5, -0.5), (6, -0.7), (7, -0.9)]
    stops = [1.2, 1.3, 1.4]

    results = []
    total = len(vol_ratios) * len(partial1_rs) * len(loser_cuts) * len(stops)
    count = 0

    print(f"=== BTC Grid Sweep: {total} combinations ===\n")

    for vr, p1r, (lb, lr), stop in itertools.product(vol_ratios, partial1_rs, loser_cuts, stops):
        count += 1

        bt = Backtest(df, BTCGridSweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(
            VOL_RATIO=vr,
            PARTIAL1_R=p1r,
            DEEP_LOSER_BAR=lb,
            DEEP_LOSER_R=lr,
            STOP_ATR_MULT=stop
        )

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd_val = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']

        sharpe = sharpe if sharpe == sharpe else 0
        wr = wr if wr == wr else 0

        comp = calc_composite(sharpe, ret, dd_val, wr)

        results.append({
            'vol_ratio': vr, 'p1r': p1r, 'loser_bar': lb, 'loser_r': lr,
            'stop': stop, 'sharpe': sharpe, 'ret': ret, 'dd': dd_val,
            'trades': trades, 'wr': wr, 'comp': comp
        })

        if count % 27 == 0 or count == total:
            print(f"  [{count}/{total}] Last: vr={vr} p1r={p1r} lb={lb} lr={lr} stop={stop} -> S={sharpe:.3f} ret={ret:.1f}% comp={comp:.1f}")

    # Sort by composite
    results.sort(key=lambda x: x['comp'], reverse=True)

    print(f"\n{'='*80}")
    print(f"TOP 10 COMBINATIONS (by composite)")
    print(f"{'='*80}")
    print(f"{'Rank':<5} {'Vol':>4} {'P1R':>4} {'LBar':>4} {'LR':>5} {'Stop':>5} {'S':>7} {'Ret%':>7} {'DD%':>7} {'Trd':>4} {'WR%':>5} {'Comp':>5}")
    print('-' * 80)
    for i, r in enumerate(results[:10]):
        print(f"{i+1:<5} {r['vol_ratio']:>4.1f} {r['p1r']:>4.1f} {r['loser_bar']:>4} {r['loser_r']:>5.1f} {r['stop']:>5.1f} {r['sharpe']:>7.3f} {r['ret']:>7.1f} {r['dd']:>7.1f} {r['trades']:>4} {r['wr']:>5.1f} {r['comp']:>5.1f}")

    print(f"\n{'='*80}")
    print(f"TOP 10 BY SHARPE")
    print(f"{'='*80}")
    results_by_sharpe = sorted(results, key=lambda x: x['sharpe'], reverse=True)
    for i, r in enumerate(results_by_sharpe[:10]):
        print(f"{i+1:<5} {r['vol_ratio']:>4.1f} {r['p1r']:>4.1f} {r['loser_bar']:>4} {r['loser_r']:>5.1f} {r['stop']:>5.1f} {r['sharpe']:>7.3f} {r['ret']:>7.1f} {r['dd']:>7.1f} {r['trades']:>4} {r['wr']:>5.1f} {r['comp']:>5.1f}")

    # S2 baseline for comparison
    print(f"\n--- S2 BASELINE: vol=1.7 p1r=0.8 lb=6 lr=-0.7 stop=1.3 ---")
    baseline = [r for r in results if r['vol_ratio']==1.7 and r['p1r']==0.8 and r['loser_bar']==6 and r['loser_r']==-0.7 and r['stop']==1.3]
    if baseline:
        b = baseline[0]
        print(f"S={b['sharpe']:.3f} ret={b['ret']:.1f}% DD={b['dd']:.1f}% trades={b['trades']} WR={b['wr']:.1f}% comp={b['comp']:.1f}")
