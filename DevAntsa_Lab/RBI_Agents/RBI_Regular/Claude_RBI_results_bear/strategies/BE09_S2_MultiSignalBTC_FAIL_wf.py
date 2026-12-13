"""
BE09_S2_MultiSignalBTC -- Two-signal BTC bear portfolio.

Signal 1: StructuralFade (primary, 2% risk) -- proven BTC S=1.063
Signal 2: EmaRejection (secondary, 1% risk) -- SOL S=0.98 in B1, test on BTC

Both signals use BTC-proven exit architecture (B1 simple exits + regime filter).
Trades fire on DIFFERENT bars = more total trades = more robust optimization.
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
    return s.ewm(span=period, min_periods=period).mean()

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

def calc_adx(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    plus_dm = h.diff().clip(lower=0)
    minus_dm = (-l.diff()).clip(lower=0)
    plus_dm[plus_dm < minus_dm] = 0
    minus_dm[minus_dm < plus_dm] = 0
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr_s = tr.ewm(alpha=1/period, min_periods=period).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr_s)
    minus_di = 100 * (minus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr_s)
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
    atr_s = tr.ewm(alpha=1/period, min_periods=period).mean()
    return 100 * (plus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr_s)

def calc_minus_di(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    minus_dm = (-l.diff()).clip(lower=0)
    plus_dm = h.diff().clip(lower=0)
    minus_dm[minus_dm < plus_dm] = 0
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr_s = tr.ewm(alpha=1/period, min_periods=period).mean()
    return 100 * (minus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr_s)

def calc_ema_proximity_shifted(close, ema_data, threshold, shift):
    c = pd.Series(close)
    e = pd.Series(ema_data)
    prox = ((c - e).abs() / e) <= threshold
    return prox.astype(float).shift(shift)


# -- Strategy ------------------------------------------------------------------

class MultiSignalBTC(Strategy):
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5

    # Regime filter
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    # BTC-proven exit architecture (B1 simple)
    QUIET_MAX_HOLD = 15
    VOL_MAX_HOLD = 13
    QUIET_TRAIL_START = 1.8
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 2.0
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 1.2
    VOL_ATR_TARGET = 2.0
    STOP_ATR_MULT = 1.3
    BE_R = 0.8

    DEEP_LOSER_BAR = 6
    DEEP_LOSER_R = -0.7

    PARTIAL1_R = 0.8
    PARTIAL1_PCT = 0.35
    PARTIAL2_R = 2.0
    PARTIAL2_PCT = 0.40
    PARTIAL3_R = 3.0
    PARTIAL3_PCT = 0.50

    # Signal 1: StructuralFade params
    SIG1_RSI_PERIOD = 17
    SIG1_RSI_FADE = 50
    SIG1_RSI_LOOKBACK = 3
    SIG1_STRUCT_SHIFT = 17       # B9 S1 finding: STRUCT 17 = better walk-forward
    SIG1_VOL_RATIO = 1.7
    SIG1_VOL_LB = 24
    SIG1_RISK = 0.02

    # Signal 2: AccelBreakdown params (adapted for BTC)
    # B3 found AccelBreakdown is ETH-specialist (BTC S=0.47 with ETH params)
    # But that was with ETH exit architecture. Try with BTC exits.
    SIG2_ROC_PERIOD = 10
    SIG2_ROC_THRESH = -6.0      # BTC-specific: tighter filter (B3 found -6.0 for BTC)
    SIG2_STRUCT_SHIFT2 = 8      # Shorter for momentum entry
    SIG2_VOL_RATIO2 = 2.0       # Volume 2x for AccelBreakdown (universal)
    SIG2_VOL_LB2 = 20
    SIG2_RISK = 0.01

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)

        # Signal 1 indicators
        self.rsi = self.I(RSI, self.data.Close, self.SIG1_RSI_PERIOD)
        self.rsi_1 = self.I(calc_rsi_shifted, self.data.Close, self.SIG1_RSI_PERIOD, 1)
        self.rsi_2 = self.I(calc_rsi_shifted, self.data.Close, self.SIG1_RSI_PERIOD, 2)
        self.rsi_3 = self.I(calc_rsi_shifted, self.data.Close, self.SIG1_RSI_PERIOD, 3)
        self.struct_low = self.I(calc_shifted_low, self.data.Low, self.SIG1_STRUCT_SHIFT)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.SIG1_VOL_LB)

        # Signal 2 indicators (AccelBreakdown -- no acceleration check for BTC, B3 finding)
        self.roc_sig2 = self.I(calc_roc_long, self.data.Close, self.SIG2_ROC_PERIOD)
        self.struct_low2 = self.I(calc_shifted_low, self.data.Low, self.SIG2_STRUCT_SHIFT2)
        self.vol_ratio2 = self.I(calc_vol_ratio, self.data.Volume, self.SIG2_VOL_LB2)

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

    def _check_sig1(self, price):
        """StructuralFade signal."""
        if self.rsi[-1] >= self.SIG1_RSI_FADE:
            return False
        rsi_was_above = False
        for shifted_rsi in [self.rsi_1, self.rsi_2, self.rsi_3]:
            val = shifted_rsi[-1]
            if val == val and val >= self.SIG1_RSI_FADE:
                rsi_was_above = True
                break
        if not rsi_was_above:
            return False
        struct_ref = self.struct_low[-1]
        if struct_ref != struct_ref or price >= struct_ref:
            return False
        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.SIG1_VOL_RATIO:
            return False
        return True

    def _check_sig2(self, price):
        """AccelBreakdown signal (no acceleration check for BTC -- B3 finding)."""
        roc_val = self.roc_sig2[-1]
        if roc_val != roc_val or roc_val >= self.SIG2_ROC_THRESH:
            return False
        struct_ref = self.struct_low2[-1]
        if struct_ref != struct_ref or price >= struct_ref:
            return False
        vr = self.vol_ratio2[-1]
        if vr != vr or vr < self.SIG2_VOL_RATIO2:
            return False
        return True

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

        # -- EXIT LOGIC (same for all signals) --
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

        # Try Signal 1 first (higher risk)
        if self._check_sig1(price):
            risk_pct = self.SIG1_RISK * regime_scale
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
            return

        # Try Signal 2 (lower risk)
        if self._check_sig2(price):
            risk_pct = self.SIG2_RISK * regime_scale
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
        print(f"BE09_S2_MultiSignalBTC SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, MultiSignalBTC, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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

        comp = calc_composite(sharpe, ret, dd, wr)
        print(f"Composite:        {comp:.1f}")

    # Walk-forward on BTC
    filepath = os.path.join(data_dir, 'BTC-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    total_bars = len(df)
    for split_pct in [0.70, 0.60, 0.50]:
        train_end = int(total_bars * split_pct)
        df_train = df.iloc[:train_end].copy()
        df_test = df.iloc[train_end:].copy()

        bt_tr = Backtest(df_train, MultiSignalBTC, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, MultiSignalBTC, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats_tr = bt_tr.run()
        stats_te = bt_te.run()

        s_tr = stats_tr['Sharpe Ratio']
        s_te = stats_te['Sharpe Ratio']

        print(f"\n--- BTC {int(split_pct*100)}/{int((1-split_pct)*100)} WALK-FORWARD ---")
        if s_tr == s_tr and s_tr > 0 and s_te == s_te:
            ratio = s_te / s_tr
            print(f"Train S={s_tr:.4f} ({stats_tr['# Trades']} trades)")
            print(f"Test  S={s_te:.4f} ({stats_te['# Trades']} trades)")
            print(f"Ratio: {ratio:.2%} {'ROBUST' if ratio >= 0.70 else 'WEAK'}")
        else:
            print(f"Train S={'NaN' if s_tr != s_tr else f'{s_tr:.4f}'}")
            print(f"Test  S={'NaN' if s_te != s_te else f'{s_te:.4f}'}")
            print("Cannot compute ratio (NaN or negative train Sharpe)")
