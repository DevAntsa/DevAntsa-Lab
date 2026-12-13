"""
BE23_S3_PanicMACDFilter -- PanicCascade + MACD histogram filter on BTC.

Baseline: PanicSweepOpt S=1.169, +45.8%, DD=-5.08%, 88 trades, comp 74.2

Concept: Add MACD histogram < 0 as quality filter on PanicCascade entry.
Only enter panic cascades when MACD confirms declining momentum.
Should reduce trades but increase trade quality (higher WR and Sharpe).

Also tests: risk amplification (2.5-3% risk) and tighter stops (1.3x).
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

def calc_macd_hist(data, fast=12, slow=26, signal=9):
    s = pd.Series(data)
    ema_fast = s.ewm(span=fast, min_periods=fast, adjust=False).mean()
    ema_slow = s.ewm(span=slow, min_periods=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, min_periods=signal, adjust=False).mean()
    return macd_line - signal_line


# -- Strategy ------------------------------------------------------------------

class PanicMACDFilter(Strategy):
    # Entry params (PanicSweepOpt B11)
    SMA_PERIOD = 200
    RSI_PERIOD = 17
    RSI_ENTRY = 42
    EMA_FAST = 20
    EMA_SLOW = 50
    VOL_MULT = 2.0
    VOL_AVG_PERIOD = 10

    # MACD filter (NEW)
    MACD_FAST = 12
    MACD_SLOW = 26
    MACD_SIGNAL = 9
    USE_MACD_FILTER = 1       # 1=on, 0=off (for testing)

    # Exit params (B11 sweep-proven)
    ATR_PERIOD = 14
    STOP_ATR_MULT = 1.5
    RISK_PCT = 0.02
    POS_CAP = 0.5
    BE_R = 1.2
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
    QUIET_ATR_TARGET = 1.0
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

        # MACD filter
        self.macd_hist = self.I(calc_macd_hist, self.data.Close, self.MACD_FAST, self.MACD_SLOW, self.MACD_SIGNAL)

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

        # -- ENTRY LOGIC: PanicCascade + MACD filter --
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

        # MACD FILTER (NEW): only enter when MACD histogram is negative
        if self.USE_MACD_FILTER:
            hist = self.macd_hist[-1]
            if hist != hist or hist >= 0:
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
    assets = ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']

    # Test with MACD filter ON
    print("=" * 60)
    print("MACD FILTER ON (USE_MACD_FILTER=1)")
    print("=" * 60)
    for asset_file in assets:
        filepath = os.path.join(data_dir, asset_file)
        if not os.path.exists(filepath):
            continue
        df = pd.read_csv(filepath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        bt = Backtest(df, PanicMACDFilter, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(USE_MACD_FILTER=1)

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        exp = stats['Expectancy [%]']

        s = sharpe if sharpe == sharpe else 0
        w = wr if wr == wr else 0
        comp = calc_composite(s, ret, dd, w)

        print(f"\n  {asset_file}: S={s:.4f}, Ret={ret:.1f}%, DD={dd:.1f}%, Trades={trades}, WR={w:.1f}%, comp={comp:.1f}")

    # Test with MACD filter OFF (verify matches PanicSweepOpt baseline)
    print(f"\n{'='*60}")
    print("MACD FILTER OFF (USE_MACD_FILTER=0) -- verify matches PanicSweepOpt")
    print("=" * 60)
    filepath = os.path.join(data_dir, 'BTC-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    bt = Backtest(df, PanicMACDFilter, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    stats = bt.run(USE_MACD_FILTER=0)
    ret = stats['Return [%]']
    sharpe = stats['Sharpe Ratio']
    dd = stats['Max. Drawdown [%]']
    trades = stats['# Trades']
    wr = stats['Win Rate [%]']
    s = sharpe if sharpe == sharpe else 0
    w = wr if wr == wr else 0
    comp = calc_composite(s, ret, dd, w)
    print(f"  BTC no-filter: S={s:.4f}, Ret={ret:.1f}%, DD={dd:.1f}%, Trades={trades}, WR={w:.1f}%, comp={comp:.1f}")

    # Walk-forward on BTC with MACD filter ON
    print(f"\n{'='*60}")
    print("WALK-FORWARD (MACD filter ON)")
    print("=" * 60)
    total_bars = len(df)
    for split_pct in [0.70, 0.60, 0.50]:
        train_end = int(total_bars * split_pct)
        df_train = df.iloc[:train_end].copy()
        df_test = df.iloc[train_end:].copy()

        bt_tr = Backtest(df_train, PanicMACDFilter, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, PanicMACDFilter, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats_tr = bt_tr.run(USE_MACD_FILTER=1)
        stats_te = bt_te.run(USE_MACD_FILTER=1)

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

    # Also test with higher risk + MACD filter
    print(f"\n{'='*60}")
    print("RISK AMPLIFICATION + MACD FILTER")
    print("=" * 60)
    for risk_pct in [0.025, 0.030]:
        bt = Backtest(df, PanicMACDFilter, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(USE_MACD_FILTER=1, RISK_PCT=risk_pct)
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        s = sharpe if sharpe == sharpe else 0
        w = wr if wr == wr else 0
        comp = calc_composite(s, ret, dd, w)
        print(f"  Risk {risk_pct*100:.1f}%: S={s:.4f}, Ret={ret:.1f}%, DD={dd:.1f}%, Trades={trades}, WR={w:.1f}%, comp={comp:.1f}")

    # Test tighter stop with MACD filter
    print(f"\n{'='*60}")
    print("TIGHTER STOP + MACD FILTER")
    print("=" * 60)
    for stop in [1.3, 1.5]:
        for risk in [0.020, 0.025]:
            bt = Backtest(df, PanicMACDFilter, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run(USE_MACD_FILTER=1, RISK_PCT=risk, STOP_ATR_MULT=stop)
            ret = stats['Return [%]']
            sharpe = stats['Sharpe Ratio']
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]']
            s = sharpe if sharpe == sharpe else 0
            w = wr if wr == wr else 0
            comp = calc_composite(s, ret, dd, w)
            print(f"  STOP={stop}, Risk={risk*100:.1f}%: S={s:.4f}, Ret={ret:.1f}%, DD={dd:.1f}%, Trades={trades}, WR={w:.1f}%, comp={comp:.1f}")
