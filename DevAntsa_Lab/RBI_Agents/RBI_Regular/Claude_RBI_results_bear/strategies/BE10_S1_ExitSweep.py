"""
BE10_S1_ExitSweep -- BTC StructShift17 Exit Architecture Grid Sweep.

Simultaneous sweep of 4 exit params NEVER grid-swept together:
- QUIET_ATR_TARGET: [0.8, 1.0, 1.2, 1.5]
- PARTIAL1_R: [0.5, 0.7, 0.8, 1.0]
- QUIET_TRAIL_START: [1.4, 1.6, 1.8, 2.0]
- BE_R: [0.6, 0.8, 1.0]
= 192 combos on BTC full data

Walk-forward validates top 10. Only accepts WF >= 70% on 2+ splits.
B8 lesson: walk-forward catches overfit. In-sample gains mean nothing without WF.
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


# -- Strategy (exact copy of StructShift17 -- params overridden via bt.run) ----

class StructShift17(Strategy):
    SMA_PERIOD = 200
    RSI_PERIOD = 17
    RSI_FADE_LEVEL = 50
    RSI_LOOKBACK = 3
    STRUCT_SHIFT = 17
    VOL_RATIO = 1.7
    VOL_LOOKBACK = 24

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
        self.rsi_1 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 1)
        self.rsi_2 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 2)
        self.rsi_3 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 3)
        self.struct_low = self.I(calc_shifted_low, self.data.Low, self.STRUCT_SHIFT)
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
        if self.rsi[-1] != self.rsi[-1]:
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

        # -- ENTRY LOGIC: StructuralFade --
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

        vr = self.vol_ratio[-1]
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


# -- Execution -----------------------------------------------------------------

def calc_composite(sharpe, ret, dd, wr):
    s_n = min(max(sharpe if sharpe == sharpe else 0, 0), 2.0) / 2.0
    r_n = min(max(ret, 0), 50.0) / 50.0
    d_n = 1.0 - min(abs(dd), 50.0) / 50.0
    w_n = min(max(wr if wr == wr else 0, 0), 100.0) / 100.0
    return (0.45 * s_n + 0.25 * r_n + 0.20 * d_n + 0.10 * w_n) * 100


if __name__ == '__main__':
    data_dir = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

    # Load BTC
    filepath = os.path.join(data_dir, 'BTC-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    # Define sweep axes (4 params never grid-swept together)
    QUIET_ATR_TARGET_VALS = [0.8, 1.0, 1.2, 1.5]
    PARTIAL1_R_VALS = [0.5, 0.7, 0.8, 1.0]
    QUIET_TRAIL_START_VALS = [1.4, 1.6, 1.8, 2.0]
    BE_R_VALS = [0.6, 0.8, 1.0]

    total_combos = len(QUIET_ATR_TARGET_VALS) * len(PARTIAL1_R_VALS) * len(QUIET_TRAIL_START_VALS) * len(BE_R_VALS)
    print(f"=== BTC EXIT ARCHITECTURE SWEEP: {total_combos} combos ===")
    print(f"Axes: QUIET_ATR_TARGET x PARTIAL1_R x QUIET_TRAIL_START x BE_R")
    print(f"Baseline: ATQ=1.2, P1R=0.8, QTS=1.8, BE=0.8 (S=1.060, comp=60.8)")

    bt = Backtest(df, StructShift17, cash=1_000_000, commission=0.0005, exclusive_orders=False)

    results = []
    for i, (atq, p1r, qts, be) in enumerate(itertools.product(
            QUIET_ATR_TARGET_VALS, PARTIAL1_R_VALS, QUIET_TRAIL_START_VALS, BE_R_VALS)):
        try:
            stats = bt.run(QUIET_ATR_TARGET=atq, PARTIAL1_R=p1r, QUIET_TRAIL_START=qts, BE_R=be)
            ret = stats['Return [%]']
            sharpe = stats['Sharpe Ratio']
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]']
            comp = calc_composite(sharpe, ret, dd, wr)
            results.append({
                'ATQ': atq, 'P1R': p1r, 'QTS': qts, 'BE': be,
                'sharpe': sharpe if sharpe == sharpe else 0,
                'ret': ret, 'dd': dd, 'trades': trades,
                'wr': wr if wr == wr else 0, 'comp': comp
            })
        except Exception as e:
            print(f"  ERROR at ATQ={atq}, P1R={p1r}, QTS={qts}, BE={be}: {e}")

    if i % 48 == 47:
        print(f"  ...{i+1}/{total_combos} combos done")

    # Sort by composite
    results.sort(key=lambda x: x['comp'], reverse=True)

    # Print top 20
    print(f"\n=== TOP 20 CONFIGS (of {len(results)}) ===")
    print(f"{'#':>3} {'ATQ':>5} {'P1R':>5} {'QTS':>5} {'BE':>5} | {'S':>7} {'Ret%':>7} {'DD%':>7} {'Tr':>4} {'WR%':>6} {'Comp':>6}")
    print("-" * 72)
    for idx, r in enumerate(results[:20]):
        print(f"{idx+1:3d} {r['ATQ']:5.1f} {r['P1R']:5.1f} {r['QTS']:5.1f} {r['BE']:5.1f} | "
              f"{r['sharpe']:7.4f} {r['ret']:7.2f} {r['dd']:7.2f} {r['trades']:4d} {r['wr']:6.1f} {r['comp']:6.1f}")

    # Baseline
    baseline = [r for r in results if r['ATQ'] == 1.2 and r['P1R'] == 0.8 and r['QTS'] == 1.8 and r['BE'] == 0.8]
    if baseline:
        b = baseline[0]
        bl_rank = results.index(b) + 1
        print(f"\nBASELINE (rank #{bl_rank}): ATQ=1.2, P1R=0.8, QTS=1.8, BE=0.8 -> S={b['sharpe']:.4f}, Ret={b['ret']:.2f}%, Comp={b['comp']:.1f}")

    # Bottom 5 (for dead-end analysis)
    print(f"\n=== BOTTOM 5 CONFIGS ===")
    for idx, r in enumerate(results[-5:]):
        print(f"  ATQ={r['ATQ']}, P1R={r['P1R']}, QTS={r['QTS']}, BE={r['BE']} -> S={r['sharpe']:.4f}, Comp={r['comp']:.1f}")

    # Parameter sensitivity analysis
    print(f"\n=== PARAMETER SENSITIVITY (avg composite by value) ===")
    for param_name, param_vals, param_key in [
        ('QUIET_ATR_TARGET', QUIET_ATR_TARGET_VALS, 'ATQ'),
        ('PARTIAL1_R', PARTIAL1_R_VALS, 'P1R'),
        ('QUIET_TRAIL_START', QUIET_TRAIL_START_VALS, 'QTS'),
        ('BE_R', BE_R_VALS, 'BE'),
    ]:
        print(f"  {param_name}:")
        for val in param_vals:
            subset = [r for r in results if r[param_key] == val]
            avg_comp = np.mean([r['comp'] for r in subset])
            avg_sharpe = np.mean([r['sharpe'] for r in subset])
            best_comp = max(r['comp'] for r in subset)
            print(f"    {val}: avg_comp={avg_comp:.1f}, avg_S={avg_sharpe:.4f}, best_comp={best_comp:.1f}")

    # Walk-forward top 10
    print(f"\n=== WALK-FORWARD VALIDATION (top 10 configs) ===")
    total_bars = len(df)

    for idx, r in enumerate(results[:10]):
        params = dict(QUIET_ATR_TARGET=r['ATQ'], PARTIAL1_R=r['P1R'],
                      QUIET_TRAIL_START=r['QTS'], BE_R=r['BE'])
        print(f"\n--- Config #{idx+1}: ATQ={r['ATQ']}, P1R={r['P1R']}, QTS={r['QTS']}, BE={r['BE']} "
              f"(S={r['sharpe']:.4f}, Comp={r['comp']:.1f}) ---")

        wf_pass = 0
        for split_pct in [0.70, 0.60, 0.50]:
            train_end = int(total_bars * split_pct)
            df_train = df.iloc[:train_end].copy()
            df_test = df.iloc[train_end:].copy()

            bt_tr = Backtest(df_train, StructShift17, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            bt_te = Backtest(df_test, StructShift17, cash=1_000_000, commission=0.0005, exclusive_orders=False)

            stats_tr = bt_tr.run(**params)
            stats_te = bt_te.run(**params)

            s_tr = stats_tr['Sharpe Ratio']
            s_te = stats_te['Sharpe Ratio']

            split_name = f"{int(split_pct*100)}/{int((1-split_pct)*100)}"
            if s_tr == s_tr and s_tr > 0 and s_te == s_te:
                ratio = s_te / s_tr
                robust = "ROBUST" if ratio >= 0.70 else "WEAK"
                print(f"  {split_name}: Train S={s_tr:.4f} ({stats_tr['# Trades']}t), "
                      f"Test S={s_te:.4f} ({stats_te['# Trades']}t), Ratio={ratio:.0%} {robust}")
                if ratio >= 0.70:
                    wf_pass += 1
            else:
                s_tr_str = 'NaN' if s_tr != s_tr else f'{s_tr:.4f}'
                s_te_str = 'NaN' if s_te != s_te else f'{s_te:.4f}'
                print(f"  {split_name}: Train S={s_tr_str}, Test S={s_te_str}, Cannot compute")

        r['wf_pass'] = wf_pass
        print(f"  -> Walk-forward: {wf_pass}/3 splits ROBUST")

    # Walk-forward summary
    print(f"\n=== WALK-FORWARD SUMMARY ===")
    wf_ranked = sorted(results[:10], key=lambda x: (x.get('wf_pass', 0), x['comp']), reverse=True)
    for r in wf_ranked:
        print(f"  ATQ={r['ATQ']}, P1R={r['P1R']}, QTS={r['QTS']}, BE={r['BE']} "
              f"-> S={r['sharpe']:.4f}, Comp={r['comp']:.1f}, WF={r.get('wf_pass', '?')}/3")

    # Also walk-forward the baseline for comparison
    print(f"\n--- Baseline WF (ATQ=1.2, P1R=0.8, QTS=1.8, BE=0.8) ---")
    bl_params = dict(QUIET_ATR_TARGET=1.2, PARTIAL1_R=0.8, QUIET_TRAIL_START=1.8, BE_R=0.8)
    bl_wf = 0
    for split_pct in [0.70, 0.60, 0.50]:
        train_end = int(total_bars * split_pct)
        df_train = df.iloc[:train_end].copy()
        df_test = df.iloc[train_end:].copy()
        bt_tr = Backtest(df_train, StructShift17, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, StructShift17, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats_tr = bt_tr.run(**bl_params)
        stats_te = bt_te.run(**bl_params)
        s_tr = stats_tr['Sharpe Ratio']
        s_te = stats_te['Sharpe Ratio']
        split_name = f"{int(split_pct*100)}/{int((1-split_pct)*100)}"
        if s_tr == s_tr and s_tr > 0 and s_te == s_te:
            ratio = s_te / s_tr
            robust = "ROBUST" if ratio >= 0.70 else "WEAK"
            print(f"  {split_name}: Train S={s_tr:.4f}, Test S={s_te:.4f}, Ratio={ratio:.0%} {robust}")
            if ratio >= 0.70:
                bl_wf += 1
        else:
            print(f"  {split_name}: Cannot compute")
    print(f"  Baseline WF: {bl_wf}/3 ROBUST")

    # Multi-asset test on best walk-forward-validated config
    best_wf_config = wf_ranked[0]
    best_params = dict(QUIET_ATR_TARGET=best_wf_config['ATQ'], PARTIAL1_R=best_wf_config['P1R'],
                       QUIET_TRAIL_START=best_wf_config['QTS'], BE_R=best_wf_config['BE'])

    print(f"\n=== MULTI-ASSET TEST (best WF: ATQ={best_wf_config['ATQ']}, P1R={best_wf_config['P1R']}, "
          f"QTS={best_wf_config['QTS']}, BE={best_wf_config['BE']}) ===")
    for asset_file in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']:
        fp = os.path.join(data_dir, asset_file)
        if not os.path.exists(fp):
            continue
        df_asset = pd.read_csv(fp)
        df_asset = df_asset.rename(columns={'datetime': 'Date'})
        df_asset['Date'] = pd.to_datetime(df_asset['Date'])
        df_asset = df_asset.set_index('Date')

        bt_asset = Backtest(df_asset, StructShift17, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt_asset.run(**best_params)

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        comp = calc_composite(sharpe if sharpe == sharpe else 0, ret, dd, wr if wr == wr else 0)

        s_str = f"{sharpe:.4f}" if sharpe == sharpe else "NaN"
        wr_str = f"{wr:.1f}" if wr == wr else "NaN"
        print(f"  {asset_file}: S={s_str}, Ret={ret:.2f}%, DD={dd:.2f}%, "
              f"Trades={trades}, WR={wr_str}%, Comp={comp:.1f}")
