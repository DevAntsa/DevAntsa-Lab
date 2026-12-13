"""
BE09_S1_EntryRelaxation -- Test each BTC StructuralFade entry gate independently.

Baseline: BE08_S2 with 63 trades, S=1.063.
Test each gate relaxation one-at-a-time, then combine best ones.

Gates tested:
- Volume: 1.7 (baseline), 1.5, 1.3
- Struct shift: 18 (baseline), 15, 12
- RSI lookback: 3 (baseline), 4, 5
- RSI fade level: 50 (baseline), 55 (more lenient)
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

class EntryRelaxation(Strategy):
    SMA_PERIOD = 200
    RSI_PERIOD = 17
    RSI_FADE_LEVEL = 50
    RSI_LOOKBACK = 3
    STRUCT_SHIFT = 18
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
        self.rsi_4 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 4)
        self.rsi_5 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 5)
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

        # -- ENTRY LOGIC --
        if price >= self.sma200[-1]:
            return

        regime_scale = self._get_regime_scale()

        # RSI fade
        if self.rsi[-1] >= self.RSI_FADE_LEVEL:
            return

        rsi_was_above = False
        rsi_shifted_list = [self.rsi_1, self.rsi_2, self.rsi_3]
        if self.RSI_LOOKBACK >= 4:
            rsi_shifted_list.append(self.rsi_4)
        if self.RSI_LOOKBACK >= 5:
            rsi_shifted_list.append(self.rsi_5)

        for shifted_rsi in rsi_shifted_list:
            val = shifted_rsi[-1]
            if val == val and val >= self.RSI_FADE_LEVEL:
                rsi_was_above = True
                break
        if not rsi_was_above:
            return

        # Structural breakdown
        struct_ref = self.struct_low[-1]
        if struct_ref != struct_ref or price >= struct_ref:
            return

        # Volume
        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_RATIO:
            return

        # Open short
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


# -- Execution: Gate-by-gate relaxation sweep ----------------------------------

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

    # Define gate relaxation tests (one gate at a time)
    tests = [
        # name, param_overrides
        ("BASELINE (v1.7, s18, lb3, f50)", {}),
        # Volume relaxation
        ("VOL 1.5", {"VOL_RATIO": 1.5}),
        ("VOL 1.3", {"VOL_RATIO": 1.3}),
        ("VOL 1.0", {"VOL_RATIO": 1.0}),
        # Struct shift relaxation
        ("STRUCT 15", {"STRUCT_SHIFT": 15}),
        ("STRUCT 12", {"STRUCT_SHIFT": 12}),
        ("STRUCT 10", {"STRUCT_SHIFT": 10}),
        # RSI lookback relaxation
        ("RSI_LB 4", {"RSI_LOOKBACK": 4}),
        ("RSI_LB 5", {"RSI_LOOKBACK": 5}),
        # RSI fade level relaxation
        ("RSI_FADE 55", {"RSI_FADE_LEVEL": 55}),
        ("RSI_FADE 45", {"RSI_FADE_LEVEL": 45}),
    ]

    print("=" * 90)
    print("BE09_S1: BTC StructuralFade Gate-by-Gate Relaxation Sweep")
    print("=" * 90)
    print(f"{'Test':<40} {'S':>6} {'Ret%':>7} {'DD%':>7} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
    print("-" * 90)

    results = []
    for name, overrides in tests:
        # Apply overrides
        for k, v in overrides.items():
            setattr(EntryRelaxation, k, v)

        bt = Backtest(df, EntryRelaxation, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        comp = calc_composite(sharpe, ret, dd, wr)

        s_str = f"{sharpe:.3f}" if sharpe == sharpe else "NaN"
        wr_str = f"{wr:.1f}" if wr == wr else "NaN"
        print(f"{name:<40} {s_str:>6} {ret:>7.1f} {dd:>7.1f} {trades:>7} {wr_str:>6} {comp:>6.1f}")

        results.append((name, sharpe, ret, dd, trades, wr, comp, overrides))

        # Reset to baseline
        EntryRelaxation.VOL_RATIO = 1.7
        EntryRelaxation.STRUCT_SHIFT = 18
        EntryRelaxation.RSI_LOOKBACK = 3
        EntryRelaxation.RSI_FADE_LEVEL = 50

    # Now test best combinations (top 2-3 individual relaxations)
    print("\n" + "=" * 90)
    print("COMBINATION TESTS (best individual relaxations combined)")
    print("=" * 90)
    print(f"{'Test':<40} {'S':>6} {'Ret%':>7} {'DD%':>7} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
    print("-" * 90)

    combo_tests = [
        # Intermediate values (fine-grained)
        ("VOL 1.6", {"VOL_RATIO": 1.6}),
        ("STRUCT 16", {"STRUCT_SHIFT": 16}),
        ("STRUCT 17", {"STRUCT_SHIFT": 17}),
        ("VOL1.6 + STRUCT16", {"VOL_RATIO": 1.6, "STRUCT_SHIFT": 16}),
        ("VOL1.6 + STRUCT15", {"VOL_RATIO": 1.6, "STRUCT_SHIFT": 15}),
        # Best combos from round 1
        ("VOL1.5 + STRUCT15", {"VOL_RATIO": 1.5, "STRUCT_SHIFT": 15}),
        ("VOL1.5 + STRUCT16", {"VOL_RATIO": 1.5, "STRUCT_SHIFT": 16}),
        ("VOL1.5 + RSI_LB4", {"VOL_RATIO": 1.5, "RSI_LOOKBACK": 4}),
        ("VOL1.5 + STRUCT15 + RSI_LB4", {"VOL_RATIO": 1.5, "STRUCT_SHIFT": 15, "RSI_LOOKBACK": 4}),
    ]

    for name, overrides in combo_tests:
        for k, v in overrides.items():
            setattr(EntryRelaxation, k, v)

        bt = Backtest(df, EntryRelaxation, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        comp = calc_composite(sharpe, ret, dd, wr)

        s_str = f"{sharpe:.3f}" if sharpe == sharpe else "NaN"
        wr_str = f"{wr:.1f}" if wr == wr else "NaN"
        print(f"{name:<40} {s_str:>6} {ret:>7.1f} {dd:>7.1f} {trades:>7} {wr_str:>6} {comp:>6.1f}")

        # Reset
        EntryRelaxation.VOL_RATIO = 1.7
        EntryRelaxation.STRUCT_SHIFT = 18
        EntryRelaxation.RSI_LOOKBACK = 3
        EntryRelaxation.RSI_FADE_LEVEL = 50
