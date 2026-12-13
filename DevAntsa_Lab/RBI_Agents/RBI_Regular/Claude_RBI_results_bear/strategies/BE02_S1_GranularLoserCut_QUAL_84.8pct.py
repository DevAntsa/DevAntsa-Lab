"""
BE02_S1_GranularLoserCut -- Bear SHORT strategy
Base: AccelBreakdown (record #1, ETH S=1.08, comp 72.5)
Change: Add MODERATE loser cut (R<=0 at bar 8) on top of existing deep cut (R<-0.5 at bar 5).
Granular loser cut was the single biggest Sharpe improvement in sideways (+10%).
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import warnings
warnings.filterwarnings('ignore')


# -- Helper functions (exact copy from record) ---------------------------------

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

def calc_roc(data, period=10):
    s = pd.Series(data)
    return ((s - s.shift(period)) / s.shift(period)) * 100

def calc_roc_shifted(data, period, shift):
    roc = calc_roc(data, period)
    return roc.shift(shift)

def calc_shifted_low(low, shift_bars):
    s = pd.Series(low)
    return s.shift(shift_bars)

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)


# -- Strategy ------------------------------------------------------------------

class GranularLoserCut(Strategy):
    # Entry parameters (EXACT copy from record)
    SMA_PERIOD = 200
    ROC_PERIOD = 10
    ROC_THRESHOLD = -4.0
    STRUCT_SHIFT = 8
    VOL_RATIO = 2.0
    VOL_LOOKBACK = 20

    # Risk / position (EXACT copy)
    ATR_PERIOD = 14
    STOP_ATR_MULT = 1.3
    RISK_PCT = 0.02
    POS_CAP = 0.5
    BE_R = 0.8

    # Asymmetric exit params (EXACT copy)
    QUIET_MAX_HOLD = 10
    VOL_MAX_HOLD = 9
    QUIET_TRAIL_START = 1.8
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 2.0
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 1.2
    VOL_ATR_TARGET = 2.0

    # THREE-TIER loser cut (THE INNOVATION)
    DEEP_LOSER_BAR = 3           # Deeply underwater: cut very early
    DEEP_LOSER_R = -0.7
    MOD_LOSER_BAR = 6            # Moderately losing: cut at bar 6
    MOD_LOSER_R = -0.2
    MILD_LOSER_BAR = 9           # Flat/mild losers: cut at bar 9
    MILD_LOSER_R = 0.0

    # Partial cascade (smaller portions to let winners run)
    PARTIAL1_R = 1.2
    PARTIAL1_PCT = 0.20
    PARTIAL2_R = 2.0
    PARTIAL2_PCT = 0.25
    PARTIAL3_R = 3.0
    PARTIAL3_PCT = 0.35

    VOL_THRESHOLD = 0.5

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.roc = self.I(calc_roc, self.data.Close, self.ROC_PERIOD)
        self.roc_prev = self.I(calc_roc_shifted, self.data.Close, self.ROC_PERIOD, self.ROC_PERIOD)
        self.struct_low = self.I(calc_shifted_low, self.data.Low, self.STRUCT_SHIFT)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_LOOKBACK)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)

        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False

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

            # Stop hit
            if high >= self.trail_stop:
                self.position.close()
                self._reset()
                return

            # GRANULAR loser cut: deep losers first, then moderate losers
            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                self.position.close()
                self._reset()
                return
            if self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
                self.position.close()
                self._reset()
                return
            if self.bars_held >= self.MILD_LOSER_BAR and r_mult <= self.MILD_LOSER_R:
                self.position.close()
                self._reset()
                return

            # Max hold
            if self.bars_held >= max_hold:
                self.position.close()
                self._reset()
                return

            # ATR profit target
            profit_pts = self.entry_price - price
            if profit_pts > atr_target * atr:
                self.position.close()
                self._reset()
                return

            # Partial cascade
            if r_mult >= self.PARTIAL3_R and not self.partial3_done:
                self.position.close(portion=self.PARTIAL3_PCT)
                self.partial3_done = True
            elif r_mult >= self.PARTIAL2_R and not self.partial2_done:
                self.position.close(portion=self.PARTIAL2_PCT)
                self.partial2_done = True
            elif r_mult >= self.PARTIAL1_R and not self.partial1_done:
                self.position.close(portion=self.PARTIAL1_PCT)
                self.partial1_done = True

            # Break-even
            if r_mult >= self.BE_R:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            # Time-decay trail
            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (trail_end - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            return

        # -- ENTRY LOGIC (EXACT copy from record) --
        if price >= self.sma200[-1]:
            return

        roc_val = self.roc[-1]
        if roc_val != roc_val or roc_val >= self.ROC_THRESHOLD:
            return

        roc_prev = self.roc_prev[-1]
        if roc_prev != roc_prev or roc_val >= roc_prev:
            return

        if self.STRUCT_SHIFT > 0:
            struct_ref = self.struct_low[-1]
            if struct_ref != struct_ref or price >= struct_ref:
                return

        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_RATIO:
            return

        # -- OPEN SHORT --
        stop_dist = atr * self.STOP_ATR_MULT
        if stop_dist <= 0:
            return

        raw_size = self.RISK_PCT / (stop_dist / price)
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

if __name__ == '__main__':
    data_dir = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    assets = ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']

    for asset_file in assets:
        filepath = os.path.join(data_dir, asset_file)
        if not os.path.exists(filepath):
            continue

        df = pd.read_csv(filepath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        print(f"\n{'='*60}")
        print(f"BE02_S1_GranularLoserCut SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, GranularLoserCut, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        exp = stats['Expectancy [%]']

        print(f"Return [%]:       {ret:.2f}")
        s_str = f"{sharpe:.4f}" if sharpe == sharpe else "NaN"
        print(f"Sharpe Ratio:     {s_str}")
        print(f"Max Drawdown [%]: {dd:.2f}")
        print(f"# Trades:         {trades}")
        wr_str = f"{wr:.1f}" if wr == wr else "NaN"
        print(f"Win Rate [%]:     {wr_str}")
        exp_str = f"{exp:.2f}" if exp == exp else "NaN"
        print(f"Expectancy [%]:   {exp_str}")

        s_n = min(max(sharpe if sharpe == sharpe else 0, 0), 2.0) / 2.0
        r_n = min(max(ret, 0), 50.0) / 50.0
        d_n = 1.0 - min(abs(dd), 50.0) / 50.0
        w_n = min(max(wr if wr == wr else 0, 0), 100.0) / 100.0
        comp = (0.45 * s_n + 0.25 * r_n + 0.20 * d_n + 0.10 * w_n) * 100
        print(f"Composite:        {comp:.1f}")
