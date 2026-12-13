"""
BE13_S2_SOLExpandingBody -- Groq's expanding body concept with Claude exits.

Groq got SOL S=1.065, DD=-2.90% with primitive exits (SMA200 reversal + flat trail).
Claude's SOL-optimized exit architecture should significantly improve this.

Entry (3 conditions -- ALL required):
    1. Close < SMA(200)                              (bear gate)
    2. 2 consecutive expanding red bodies             (selling acceleration)
       - bars -1, -2, -3: red_n AND red_n1 AND body_n > body_n1 > body_n2
    3. Volume > 2.0x avg(25)                         (conviction)

Exit: Claude SOL-optimized architecture
    - BE at 0.6R, partials at 1.2/2.0/3.0R
    - Three-tier loser cut (bar3/-0.7, bar6/-0.2, bar8/0.0)
    - Time-decay trail, ATR target 2.5x
    - Max hold 10/9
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

def calc_shifted(data, shift_bars):
    s = pd.Series(data)
    return s.shift(shift_bars)


# -- Strategy ------------------------------------------------------------------

class SOLExpandingBody(Strategy):
    # -- Entry params --
    SMA_PERIOD = 200
    VOL_AVG_PERIOD = 25
    VOL_MULT = 2.0

    # -- Common --
    ATR_PERIOD = 14
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5
    RISK_PCT = 0.025

    # -- Exit architecture (SOL sweep optimal) --
    STOP_ATR_MULT = 1.3
    BE_R = 0.3

    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    QUIET_MAX_HOLD = 10
    VOL_MAX_HOLD = 9
    QUIET_TRAIL_START = 1.5
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 1.7
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 2.5
    VOL_ATR_TARGET = 2.5

    # Three-tier loser cut
    DEEP_LOSER_BAR = 2
    DEEP_LOSER_R = -1.0
    MID_LOSER_BAR = 5
    MID_LOSER_R = -0.2
    LATE_LOSER_BAR = 6
    LATE_LOSER_R = 0.0

    PARTIAL1_R = 1.0
    PARTIAL1_PCT = 0.35
    PARTIAL2_R = 1.5
    PARTIAL2_PCT = 0.40
    PARTIAL3_R = 2.5
    PARTIAL3_PCT = 0.50

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.vol_avg = self.I(calc_vol_avg, self.data.Volume, self.VOL_AVG_PERIOD)

        # Body sizes and red candle flags for current and previous bars
        self.body_0 = self.I(calc_body_size, self.data.Open, self.data.Close)
        self.body_1 = self.I(calc_shifted, self.body_0, 1)
        self.body_2 = self.I(calc_shifted, self.body_0, 2)
        self.red_0 = self.I(calc_is_red, self.data.Open, self.data.Close)
        self.red_1 = self.I(calc_shifted, self.red_0, 1)

        # Position tracking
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
        sma = self.sma200[-1]
        if sma != sma:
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

            # Three-tier loser cut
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

            # Max hold
            if self.bars_held >= max_hold:
                self.position.close()
                self._reset()
                return

            # ATR target
            profit_pts = self.entry_price - price
            if profit_pts > atr_target * atr:
                self.position.close()
                self._reset()
                return

            # Partial profit cascade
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

        # -- ENTRY LOGIC --
        # Gate 1: Below SMA200
        if price >= sma:
            return

        # Gate 2: 2 consecutive expanding red bodies
        red_n = self.red_0[-1]
        red_n1 = self.red_1[-1]
        if red_n != red_n or red_n1 != red_n1:
            return
        if red_n < 0.5 or red_n1 < 0.5:
            return

        body_n = self.body_0[-1]
        body_n1 = self.body_1[-1]
        body_n2 = self.body_2[-1]
        if body_n != body_n or body_n1 != body_n1 or body_n2 != body_n2:
            return
        if not (body_n > body_n1 > body_n2):
            return

        # Gate 3: Volume conviction
        vol = self.data.Volume[-1]
        vol_a = self.vol_avg[-1]
        if vol_a != vol_a or vol_a <= 0:
            return
        if vol < self.VOL_MULT * vol_a:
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


# -- Execution -----------------------------------------------------------------

def calc_composite(sharpe, ret, dd, wr):
    s_n = min(max(sharpe if sharpe == sharpe else 0, 0), 2.0) / 2.0
    r_n = min(max(ret, 0), 50.0) / 50.0
    d_n = 1.0 - min(abs(dd), 50.0) / 50.0
    w_n = min(max(wr if wr == wr else 0, 0), 100.0) / 100.0
    return (0.45 * s_n + 0.25 * r_n + 0.20 * d_n + 0.10 * w_n) * 100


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
        print(f"BE13_S2_SOLExpandingBody SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, SOLExpandingBody, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        exp = stats['Expectancy [%]']

        print(f"Return [%]:       {ret:.2f}")
        print(f"Sharpe Ratio:     {sharpe:.4f}" if sharpe == sharpe else "Sharpe Ratio:     NaN")
        print(f"Max Drawdown [%]: {dd:.2f}")
        print(f"# Trades:         {trades}")
        print(f"Win Rate [%]:     {wr:.1f}" if wr == wr else "Win Rate [%]:     NaN")
        print(f"Expectancy [%]:   {exp:.2f}" if exp == exp else "Expectancy [%]:   NaN")

        s = sharpe if sharpe == sharpe else 0
        w = wr if wr == wr else 0
        comp = calc_composite(s, ret, dd, w)
        print(f"Composite:        {comp:.1f}")

    # Walk-forward on SOL
    filepath = os.path.join(data_dir, 'SOL-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    total_bars = len(df)
    for split_pct in [0.70, 0.60, 0.50]:
        train_end = int(total_bars * split_pct)
        df_train = df.iloc[:train_end].copy()
        df_test = df.iloc[train_end:].copy()

        bt_tr = Backtest(df_train, SOLExpandingBody, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, SOLExpandingBody, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats_tr = bt_tr.run()
        stats_te = bt_te.run()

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
