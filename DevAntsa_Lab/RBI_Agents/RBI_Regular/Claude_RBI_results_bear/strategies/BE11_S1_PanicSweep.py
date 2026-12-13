"""
BE11_S1_PanicSweep -- 192-combo grid sweep on PanicCascade exit params.

B10 proved exit params don't transfer from StructuralFade to PanicCascade.
BE_R=1.0/QTS=2.0 from StructuralFade sweep had ZERO effect on PanicCascade.
This sweep finds PanicCascade's OWN optimal exit surface.

Sweep axes (4 params, 192 combos):
- STOP_ATR_MULT: [1.1, 1.3, 1.5]     -- panic entries may need different stop
- BE_R: [0.6, 0.8, 1.0, 1.2]         -- when to tighten to break-even
- QUIET_ATR_TARGET: [0.8, 1.0, 1.2, 1.5]  -- profit target distance
- PARTIAL1_R: [0.5, 0.8, 1.0, 1.2]   -- first partial take-profit

Walk-forward validation of top 10 + baseline comparison.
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

def calc_vol_ratio_short(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)

def calc_is_red(open_data, close_data):
    o = pd.Series(open_data)
    c = pd.Series(close_data)
    return (c < o).astype(float)

def calc_shifted_red(open_data, close_data, shift):
    red = calc_is_red(open_data, close_data)
    return red.shift(shift)


# -- Strategy ------------------------------------------------------------------

class PanicCascade(Strategy):
    # Entry params (fixed from B10 iter2)
    SMA_PERIOD = 200
    RSI_PERIOD = 17
    RSI_ENTRY = 42
    EMA_FAST = 20
    EMA_SLOW = 50
    VOL_MULT = 2.0
    VOL_AVG_PERIOD = 10

    # Exit params (to be swept)
    ATR_PERIOD = 14
    STOP_ATR_MULT = 1.3
    RISK_PCT = 0.02
    POS_CAP = 0.5
    BE_R = 0.8
    VOL_THRESHOLD = 0.5

    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    QUIET_MAX_HOLD = 15
    VOL_MAX_HOLD = 13
    QUIET_TRAIL_START = 1.8
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 2.0
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 1.2
    VOL_ATR_TARGET = 2.0

    DEEP_LOSER_BAR = 6
    DEEP_LOSER_R = -0.7

    PARTIAL1_R = 0.8
    PARTIAL1_PCT = 0.35
    PARTIAL2_R = 2.0
    PARTIAL2_PCT = 0.40
    PARTIAL3_R = 3.0
    PARTIAL3_PCT = 0.50

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.ema_fast = self.I(calc_ema, self.data.Close, self.EMA_FAST)
        self.ema_slow = self.I(calc_ema, self.data.Close, self.EMA_SLOW)
        self.vol_ratio = self.I(calc_vol_ratio_short, self.data.Volume, self.VOL_AVG_PERIOD)
        self.is_red_0 = self.I(calc_is_red, self.data.Open, self.data.Close)
        self.is_red_1 = self.I(calc_shifted_red, self.data.Open, self.data.Close, 1)
        self.is_red_2 = self.I(calc_shifted_red, self.data.Open, self.data.Close, 2)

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

        # -- ENTRY LOGIC: PanicCascade --
        if price >= self.sma200[-1]:
            return

        r0 = self.is_red_0[-1]
        r1 = self.is_red_1[-1]
        r2 = self.is_red_2[-1]
        if r0 != r0 or r1 != r1 or r2 != r2:
            return
        if r0 < 1.0 or r1 < 1.0 or r2 < 1.0:
            return

        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_MULT:
            return

        rsi_val = self.rsi[-1]
        if rsi_val != rsi_val or rsi_val >= self.RSI_ENTRY:
            return

        ema_f = self.ema_fast[-1]
        ema_s = self.ema_slow[-1]
        if ema_f != ema_f or ema_s != ema_s:
            return
        if ema_f >= ema_s:
            return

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

    # Load BTC data
    filepath = os.path.join(data_dir, 'BTC-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    # =============================================
    # GRID SWEEP: 192 combos
    # =============================================
    stop_vals = [1.1, 1.3, 1.5]
    be_vals = [0.6, 0.8, 1.0, 1.2]
    atq_vals = [0.8, 1.0, 1.2, 1.5]
    p1r_vals = [0.5, 0.8, 1.0, 1.2]

    total = len(stop_vals) * len(be_vals) * len(atq_vals) * len(p1r_vals)
    print(f"=== PanicCascade Exit Sweep: {total} combos ===")

    results = []
    for i, (stop, be, atq, p1r) in enumerate(itertools.product(stop_vals, be_vals, atq_vals, p1r_vals)):
        bt = Backtest(df, PanicCascade, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(
            STOP_ATR_MULT=stop,
            BE_R=be,
            QUIET_ATR_TARGET=atq,
            PARTIAL1_R=p1r,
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
            'stop': stop, 'be': be, 'atq': atq, 'p1r': p1r,
            'sharpe': s, 'ret': ret, 'dd': dd, 'trades': trades,
            'wr': w, 'comp': comp
        })

        if (i + 1) % 48 == 0:
            print(f"  ... {i+1}/{total} done")

    # Sort by composite
    results.sort(key=lambda x: x['comp'], reverse=True)

    print(f"\n=== TOP 10 CONFIGS (of {total}) ===")
    for j, r in enumerate(results[:10]):
        print(f"#{j+1}: STOP={r['stop']}, BE={r['be']}, ATQ={r['atq']}, P1R={r['p1r']}")
        print(f"     S={r['sharpe']:.4f}, Ret={r['ret']:.2f}%, DD={r['dd']:.2f}%, "
              f"T={r['trades']}, WR={r['wr']:.1f}%, Comp={r['comp']:.1f}")

    # Parameter sensitivity analysis
    print(f"\n=== PARAMETER SENSITIVITY ===")
    for param_name, param_vals, param_key in [
        ('STOP_ATR_MULT', stop_vals, 'stop'),
        ('BE_R', be_vals, 'be'),
        ('QUIET_ATR_TARGET', atq_vals, 'atq'),
        ('PARTIAL1_R', p1r_vals, 'p1r'),
    ]:
        print(f"\n{param_name}:")
        for v in param_vals:
            subset = [r for r in results if r[param_key] == v]
            avg_comp = np.mean([r['comp'] for r in subset])
            avg_s = np.mean([r['sharpe'] for r in subset])
            print(f"  {v}: avg comp={avg_comp:.1f}, avg S={avg_s:.4f}")

    # Baseline comparison
    print(f"\n=== BASELINE (B10 iter2: STOP=1.3, BE=0.8, ATQ=1.2, P1R=0.8) ===")
    baseline = [r for r in results if r['stop'] == 1.3 and r['be'] == 0.8 and r['atq'] == 1.2 and r['p1r'] == 0.8]
    if baseline:
        b = baseline[0]
        print(f"S={b['sharpe']:.4f}, Ret={b['ret']:.2f}%, DD={b['dd']:.2f}%, "
              f"T={b['trades']}, WR={b['wr']:.1f}%, Comp={b['comp']:.1f}")

    # =============================================
    # WALK-FORWARD VALIDATION OF TOP 10 + BASELINE
    # =============================================
    print(f"\n=== WALK-FORWARD VALIDATION (70/30, 60/40, 50/50) ===")
    total_bars = len(df)

    # Configs to validate: top 5 + baseline
    configs_to_test = []
    for r in results[:5]:
        configs_to_test.append((r['stop'], r['be'], r['atq'], r['p1r'], f"TOP(comp={r['comp']:.1f})"))
    if baseline:
        b = baseline[0]
        configs_to_test.append((b['stop'], b['be'], b['atq'], b['p1r'], f"BASELINE(comp={b['comp']:.1f})"))

    for stop, be, atq, p1r, label in configs_to_test:
        print(f"\n--- {label}: STOP={stop}, BE={be}, ATQ={atq}, P1R={p1r} ---")
        robust_count = 0
        for split_pct in [0.70, 0.60, 0.50]:
            train_end = int(total_bars * split_pct)
            df_train = df.iloc[:train_end].copy()
            df_test = df.iloc[train_end:].copy()

            bt_tr = Backtest(df_train, PanicCascade, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            bt_te = Backtest(df_test, PanicCascade, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats_tr = bt_tr.run(STOP_ATR_MULT=stop, BE_R=be, QUIET_ATR_TARGET=atq, PARTIAL1_R=p1r)
            stats_te = bt_te.run(STOP_ATR_MULT=stop, BE_R=be, QUIET_ATR_TARGET=atq, PARTIAL1_R=p1r)

            s_tr = stats_tr['Sharpe Ratio']
            s_te = stats_te['Sharpe Ratio']
            split_str = f"{int(split_pct*100)}/{int((1-split_pct)*100)}"

            if s_tr == s_tr and s_tr > 0 and s_te == s_te:
                ratio = s_te / s_tr
                robust = "ROBUST" if ratio >= 0.70 else "WEAK"
                if ratio >= 0.70:
                    robust_count += 1
                print(f"  {split_str}: Train S={s_tr:.4f} ({stats_tr['# Trades']}t), "
                      f"Test S={s_te:.4f} ({stats_te['# Trades']}t), "
                      f"Ratio={ratio:.0%} {robust}")
            else:
                s_tr_s = 'NaN' if s_tr != s_tr else f'{s_tr:.4f}'
                s_te_s = 'NaN' if s_te != s_te else f'{s_te:.4f}'
                print(f"  {split_str}: Train S={s_tr_s}, Test S={s_te_s} -- CANNOT COMPUTE")
        print(f"  ROBUST: {robust_count}/3")

    # =============================================
    # MULTI-ASSET TEST OF WINNER
    # =============================================
    winner = results[0]
    print(f"\n=== MULTI-ASSET TEST OF WINNER ===")
    print(f"Config: STOP={winner['stop']}, BE={winner['be']}, ATQ={winner['atq']}, P1R={winner['p1r']}")

    for asset_file in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
        fp = os.path.join(data_dir, asset_file)
        if not os.path.exists(fp):
            continue
        dfa = pd.read_csv(fp)
        dfa = dfa.rename(columns={'datetime': 'Date'})
        dfa['Date'] = pd.to_datetime(dfa['Date'])
        dfa = dfa.set_index('Date')

        bt = Backtest(dfa, PanicCascade, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(
            STOP_ATR_MULT=winner['stop'],
            BE_R=winner['be'],
            QUIET_ATR_TARGET=winner['atq'],
            PARTIAL1_R=winner['p1r'],
        )
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        exp = stats['Expectancy [%]']
        s = sharpe if sharpe == sharpe else 0
        w = wr if wr == wr else 0
        comp = calc_composite(s, ret, dd, w)

        print(f"\n{asset_file}:")
        print(f"  S={s:.4f}, Ret={ret:.2f}%, DD={dd:.2f}%, T={trades}, WR={w:.1f}%, Comp={comp:.1f}")
