"""
BE12_S1_SOLExitSweep -- Grid sweep on EmaRevival exit params for SOL.

B11 tested 5 manual iterations on SOLEmaRevival and baseline was optimal.
But B10/B11 proved that grid sweeps find synergies sequential iteration misses:
- B10: BTC StructuralFade S=1.06->1.153 (+8.8%), BE_R=1.0 dominant
- B11: BTC PanicCascade S=0.98->1.169 (+19.3%), STOP=1.5+BE=1.2 synergy

SOL's EmaRevival (S=1.116, 50 trades) was NEVER grid-swept.
Sweep 4 axes: STOP_ATR_MULT x BE_R x QUIET_ATR_TARGET x PARTIAL1_R
= 3 x 4 x 4 x 4 = 192 combos.

Entry: EmaRejection (B1/B11) -- Close < SMA200 + ADX>20 + DI->DI+ + RSI<45 +
price near EMA50 within 3 bars + Close < EMA50*0.985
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

class SOLExitSweep(Strategy):
    # Entry parameters (from B1/B11 EmaRejection -- FIXED, not swept)
    SMA_PERIOD = 200
    EMA_PERIOD = 50
    ADX_PERIOD = 14
    ADX_MIN = 20
    RSI_PERIOD = 17
    RSI_MAX = 45
    PROXIMITY_THRESHOLD = 0.008
    REJECTION_MULT = 0.985

    # Exit params (SWEEP AXES)
    ATR_PERIOD = 14
    STOP_ATR_MULT = 1.5          # SWEEP: [1.2, 1.5, 1.8]
    RISK_PCT = 0.02
    POS_CAP = 0.5
    BE_R = 1.0                    # SWEEP: [0.6, 0.8, 1.0, 1.2]
    VOL_THRESHOLD = 0.5

    # Regime filter (from B5)
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    QUIET_MAX_HOLD = 12
    VOL_MAX_HOLD = 11
    QUIET_TRAIL_START = 1.8
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 2.0
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 1.5        # SWEEP: [1.0, 1.5, 2.0, 2.5]
    VOL_ATR_TARGET = 2.5

    DEEP_LOSER_BAR = 5
    DEEP_LOSER_R = -0.5

    PARTIAL1_R = 0.8              # SWEEP: [0.5, 0.8, 1.0, 1.2]
    PARTIAL1_PCT = 0.35
    PARTIAL2_R = 2.0
    PARTIAL2_PCT = 0.40
    PARTIAL3_R = 3.0
    PARTIAL3_PCT = 0.50

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.ema50 = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, self.ADX_PERIOD)
        self.plus_di = self.I(calc_plus_di, self.data.High, self.data.Low, self.data.Close, self.ADX_PERIOD)
        self.minus_di = self.I(calc_minus_di, self.data.High, self.data.Low, self.data.Close, self.ADX_PERIOD)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)

        self.prox_0 = self.I(calc_ema_proximity, self.data.Close, self.ema50, self.PROXIMITY_THRESHOLD)
        self.prox_1 = self.I(calc_ema_proximity_shifted, self.data.Close, self.ema50, self.PROXIMITY_THRESHOLD, 1)
        self.prox_2 = self.I(calc_ema_proximity_shifted, self.data.Close, self.ema50, self.PROXIMITY_THRESHOLD, 2)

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
        if self.ema50[-1] != self.ema50[-1]:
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

        # -- ENTRY LOGIC: EmaRejection --
        if price >= self.sma200[-1]:
            return

        adx_val = self.adx[-1]
        if adx_val != adx_val or adx_val < self.ADX_MIN:
            return

        pdi = self.plus_di[-1]
        mdi = self.minus_di[-1]
        if pdi != pdi or mdi != mdi or mdi <= pdi:
            return

        rsi_val = self.rsi[-1]
        if rsi_val != rsi_val or rsi_val >= self.RSI_MAX:
            return

        was_near = False
        for prox in [self.prox_0, self.prox_1, self.prox_2]:
            val = prox[-1]
            if val == val and val > 0.5:
                was_near = True
                break
        if not was_near:
            return

        ema_val = self.ema50[-1]
        if price >= ema_val * self.REJECTION_MULT:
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


# -- Composite -----------------------------------------------------------------

def calc_composite(sharpe, ret, dd, wr):
    s_n = min(max(sharpe if sharpe == sharpe else 0, 0), 2.0) / 2.0
    r_n = min(max(ret, 0), 50.0) / 50.0
    d_n = 1.0 - min(abs(dd), 50.0) / 50.0
    w_n = min(max(wr if wr == wr else 0, 0), 100.0) / 100.0
    return (0.45 * s_n + 0.25 * r_n + 0.20 * d_n + 0.10 * w_n) * 100


# -- GRID SWEEP ----------------------------------------------------------------

if __name__ == '__main__':
    data_dir = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    filepath = os.path.join(data_dir, 'SOL-USD-4h.csv')

    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    # Sweep axes
    stop_vals = [1.2, 1.5, 1.8]
    be_vals = [0.6, 0.8, 1.0, 1.2]
    atq_vals = [1.0, 1.5, 2.0, 2.5]
    p1r_vals = [0.5, 0.8, 1.0, 1.2]

    total_combos = len(stop_vals) * len(be_vals) * len(atq_vals) * len(p1r_vals)
    print(f"=== SOL EmaRevival EXIT SWEEP: {total_combos} combos ===")

    results = []
    combo_num = 0

    for stop in stop_vals:
        for be in be_vals:
            for atq in atq_vals:
                for p1r in p1r_vals:
                    combo_num += 1
                    bt = Backtest(df, SOLExitSweep, cash=1_000_000,
                                  commission=0.0005, exclusive_orders=False)
                    stats = bt.run(STOP_ATR_MULT=stop, BE_R=be,
                                   QUIET_ATR_TARGET=atq, PARTIAL1_R=p1r)

                    ret = stats['Return [%]']
                    sharpe = stats['Sharpe Ratio']
                    ddown = stats['Max. Drawdown [%]']
                    trades = stats['# Trades']
                    wr = stats['Win Rate [%]']

                    s = sharpe if sharpe == sharpe else 0
                    w = wr if wr == wr else 0
                    comp = calc_composite(s, ret, ddown, w)

                    results.append({
                        'stop': stop, 'be': be, 'atq': atq, 'p1r': p1r,
                        'sharpe': s, 'ret': ret, 'dd': ddown,
                        'trades': trades, 'wr': w, 'comp': comp
                    })

                    if combo_num % 48 == 0:
                        print(f"  ...{combo_num}/{total_combos} combos done")

    # Sort by composite
    results.sort(key=lambda x: x['comp'], reverse=True)

    print(f"\n{'='*80}")
    print("TOP 10 CONFIGS (by composite):")
    print(f"{'='*80}")
    for i, r in enumerate(results[:10]):
        print(f"#{i+1}: STOP={r['stop']}, BE={r['be']}, ATQ={r['atq']}, P1R={r['p1r']} "
              f"| S={r['sharpe']:.4f}, Ret={r['ret']:.2f}%, DD={r['dd']:.2f}%, "
              f"Trades={r['trades']}, WR={r['wr']:.1f}%, Comp={r['comp']:.1f}")

    # Baseline comparison
    baseline = [r for r in results if r['stop']==1.5 and r['be']==1.0 and r['atq']==1.5 and r['p1r']==0.8]
    if baseline:
        b = baseline[0]
        print(f"\nBASELINE (STOP=1.5, BE=1.0, ATQ=1.5, P1R=0.8): "
              f"S={b['sharpe']:.4f}, Ret={b['ret']:.2f}%, Comp={b['comp']:.1f}")

    # Parameter sensitivity analysis
    print(f"\n{'='*80}")
    print("PARAMETER SENSITIVITY (avg composite):")
    print(f"{'='*80}")

    for param_name, param_vals, key in [
        ('STOP', stop_vals, 'stop'),
        ('BE_R', be_vals, 'be'),
        ('ATQ', atq_vals, 'atq'),
        ('P1R', p1r_vals, 'p1r'),
    ]:
        print(f"\n{param_name}:")
        for val in param_vals:
            subset = [r for r in results if r[key] == val]
            avg_comp = np.mean([r['comp'] for r in subset])
            avg_sharpe = np.mean([r['sharpe'] for r in subset])
            best = max(subset, key=lambda x: x['comp'])
            print(f"  {val}: avg_comp={avg_comp:.1f}, avg_S={avg_sharpe:.4f}, "
                  f"best_comp={best['comp']:.1f}")

    # Walk-forward validation of top 5 + baseline
    print(f"\n{'='*80}")
    print("WALK-FORWARD VALIDATION (top 5 + baseline):")
    print(f"{'='*80}")

    wf_configs = results[:5]
    if baseline and baseline[0] not in wf_configs:
        wf_configs.append(baseline[0])

    total_bars = len(df)
    for cfg in wf_configs:
        label = f"STOP={cfg['stop']},BE={cfg['be']},ATQ={cfg['atq']},P1R={cfg['p1r']}"
        print(f"\n--- {label} (full S={cfg['sharpe']:.4f}, comp={cfg['comp']:.1f}) ---")
        robust_count = 0
        for split_pct in [0.70, 0.60, 0.50]:
            train_end = int(total_bars * split_pct)
            df_train = df.iloc[:train_end].copy()
            df_test = df.iloc[train_end:].copy()

            bt_tr = Backtest(df_train, SOLExitSweep, cash=1_000_000,
                             commission=0.0005, exclusive_orders=False)
            bt_te = Backtest(df_test, SOLExitSweep, cash=1_000_000,
                             commission=0.0005, exclusive_orders=False)
            stats_tr = bt_tr.run(STOP_ATR_MULT=cfg['stop'], BE_R=cfg['be'],
                                  QUIET_ATR_TARGET=cfg['atq'], PARTIAL1_R=cfg['p1r'])
            stats_te = bt_te.run(STOP_ATR_MULT=cfg['stop'], BE_R=cfg['be'],
                                  QUIET_ATR_TARGET=cfg['atq'], PARTIAL1_R=cfg['p1r'])

            s_tr = stats_tr['Sharpe Ratio']
            s_te = stats_te['Sharpe Ratio']
            s_tr = s_tr if s_tr == s_tr else 0
            s_te = s_te if s_te == s_te else 0

            split_label = f"{int(split_pct*100)}/{int((1-split_pct)*100)}"
            if s_tr > 0:
                ratio = s_te / s_tr
                status = "ROBUST" if ratio >= 0.70 else "WEAK"
                if ratio >= 0.70:
                    robust_count += 1
                print(f"  {split_label}: Train S={s_tr:.4f} ({stats_tr['# Trades']}t), "
                      f"Test S={s_te:.4f} ({stats_te['# Trades']}t), "
                      f"Ratio={ratio:.0%} {status}")
            else:
                print(f"  {split_label}: Train S={s_tr:.4f}, Test S={s_te:.4f} -- cannot compute ratio")
        print(f"  Walk-forward: {robust_count}/3 ROBUST")

    # Multi-asset test of winner
    winner = results[0]
    print(f"\n{'='*80}")
    print(f"MULTI-ASSET TEST (winner config):")
    print(f"{'='*80}")
    for asset_file in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
        fp = os.path.join(data_dir, asset_file)
        if not os.path.exists(fp):
            continue
        adf = pd.read_csv(fp)
        adf = adf.rename(columns={'datetime': 'Date'})
        adf['Date'] = pd.to_datetime(adf['Date'])
        adf = adf.set_index('Date')

        bt = Backtest(adf, SOLExitSweep, cash=1_000_000,
                      commission=0.0005, exclusive_orders=False)
        stats = bt.run(STOP_ATR_MULT=winner['stop'], BE_R=winner['be'],
                       QUIET_ATR_TARGET=winner['atq'], PARTIAL1_R=winner['p1r'])

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        ddown = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        s = sharpe if sharpe == sharpe else 0
        w = wr if wr == wr else 0
        comp = calc_composite(s, ret, ddown, w)
        print(f"{asset_file}: S={s:.4f}, Ret={ret:.2f}%, DD={ddown:.2f}%, "
              f"Trades={trades}, WR={w:.1f}%, Comp={comp:.1f}")
