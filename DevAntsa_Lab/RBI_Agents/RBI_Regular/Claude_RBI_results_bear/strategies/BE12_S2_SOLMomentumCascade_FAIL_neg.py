"""
BE12_S2_SOLMomentumCascade -- Novel concept: multi-indicator momentum cascade.

When ALL momentum indicators flip bearish simultaneously on SOL, it signals
the end of a recovery bounce and the start of the next leg down.

Entry (5 conditions -- ALL required):
  1. Close < SMA(200)                    (bear regime gate)
  2. RSI(17) < 45 AND was >= 45 within last 4 bars (RSI fade -- bounce exhausting)
  3. MACD histogram < 0 AND was > 0 within last 4 bars (MACD flipping bearish)
  4. ROC(10) < 0                         (momentum negative)
  5. Volume > 1.5x avg(20)              (selling conviction)

The cascade concept: SOL bounces create temporary RSI/MACD recovery.
When BOTH flip back to bearish in the same window, the bounce is exhausting.
Volume confirms the reversal is real.

Uses SOL-optimized exit architecture from B12 S1 sweep:
- BE_R=0.6 (protect early -- SOL bounces are violent)
- P1R=1.2 (profit late -- quality winners run)
- ATQ=2.5 (wider target)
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

def calc_roc(data, period):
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

def calc_macd_histogram(data, fast=12, slow=26, signal=9):
    s = pd.Series(data)
    ema_fast = s.ewm(span=fast, min_periods=fast, adjust=False).mean()
    ema_slow = s.ewm(span=slow, min_periods=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, min_periods=signal, adjust=False).mean()
    return macd_line - signal_line

def calc_macd_hist_shifted(data, fast, slow, signal, shift_bars):
    hist = calc_macd_histogram(data, fast, slow, signal)
    return hist.shift(shift_bars)

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)


# -- Strategy ------------------------------------------------------------------

class SOLMomentumCascade(Strategy):
    SMA_PERIOD = 200
    RSI_PERIOD = 17
    RSI_CASCADE_LEVEL = 45
    RSI_LOOKBACK = 4       # bars to look back for RSI was-above check
    MACD_FAST = 12
    MACD_SLOW = 26
    MACD_SIGNAL = 9
    MACD_LOOKBACK = 4      # bars to look back for MACD was-positive check
    ROC_PERIOD = 10
    ROC_THRESHOLD = 0.0    # just negative
    VOL_RATIO = 2.0
    VOL_LOOKBACK = 20
    STRUCT_SHIFT = 12      # structural breakdown lookback

    ATR_PERIOD = 14
    STOP_ATR_MULT = 1.5
    RISK_PCT = 0.02
    POS_CAP = 0.5
    BE_R = 0.6              # SOL sweep optimal
    VOL_THRESHOLD = 0.5

    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    QUIET_MAX_HOLD = 12
    VOL_MAX_HOLD = 11
    QUIET_TRAIL_START = 1.8
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 2.0
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 2.5  # SOL sweep optimal
    VOL_ATR_TARGET = 2.5

    DEEP_LOSER_BAR = 5
    DEEP_LOSER_R = -0.5

    PARTIAL1_R = 1.2         # SOL sweep optimal
    PARTIAL1_PCT = 0.35
    PARTIAL2_R = 2.0
    PARTIAL2_PCT = 0.40
    PARTIAL3_R = 3.0
    PARTIAL3_PCT = 0.50

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.rsi_1 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 1)
        self.rsi_2 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 2)
        self.rsi_3 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 3)
        self.rsi_4 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 4)

        self.macd_hist = self.I(calc_macd_histogram, self.data.Close,
                                self.MACD_FAST, self.MACD_SLOW, self.MACD_SIGNAL)
        self.macd_hist_1 = self.I(calc_macd_hist_shifted, self.data.Close,
                                   self.MACD_FAST, self.MACD_SLOW, self.MACD_SIGNAL, 1)
        self.macd_hist_2 = self.I(calc_macd_hist_shifted, self.data.Close,
                                   self.MACD_FAST, self.MACD_SLOW, self.MACD_SIGNAL, 2)
        self.macd_hist_3 = self.I(calc_macd_hist_shifted, self.data.Close,
                                   self.MACD_FAST, self.MACD_SLOW, self.MACD_SIGNAL, 3)
        self.macd_hist_4 = self.I(calc_macd_hist_shifted, self.data.Close,
                                   self.MACD_FAST, self.MACD_SLOW, self.MACD_SIGNAL, 4)

        self.roc = self.I(calc_roc, self.data.Close, self.ROC_PERIOD)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_LOOKBACK)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.struct_low = self.I(lambda low, s: pd.Series(low).shift(s), self.data.Low, self.STRUCT_SHIFT)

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

        # -- ENTRY LOGIC: MomentumCascade --
        # Gate 1: Bear regime
        if price >= self.sma200[-1]:
            return

        # Gate 2: RSI cascade -- currently below level, was above within lookback
        rsi_val = self.rsi[-1]
        if rsi_val != rsi_val or rsi_val >= self.RSI_CASCADE_LEVEL:
            return

        rsi_was_above = False
        for shifted_rsi in [self.rsi_1, self.rsi_2, self.rsi_3, self.rsi_4]:
            val = shifted_rsi[-1]
            if val == val and val >= self.RSI_CASCADE_LEVEL:
                rsi_was_above = True
                break
        if not rsi_was_above:
            return

        # Gate 3: MACD histogram cascade -- currently negative, was positive within lookback
        macd_val = self.macd_hist[-1]
        if macd_val != macd_val or macd_val >= 0:
            return

        macd_was_positive = False
        for shifted_macd in [self.macd_hist_1, self.macd_hist_2, self.macd_hist_3, self.macd_hist_4]:
            val = shifted_macd[-1]
            if val == val and val > 0:
                macd_was_positive = True
                break
        if not macd_was_positive:
            return

        # Gate 4: ROC strongly negative
        roc_val = self.roc[-1]
        if roc_val != roc_val or roc_val >= self.ROC_THRESHOLD:
            return

        # Gate 5: Volume conviction
        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_RATIO:
            return

        # Gate 6: Structural breakdown
        struct_ref = self.struct_low[-1]
        if struct_ref != struct_ref or price >= struct_ref:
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
        print(f"BE12_S2_SOLMomentumCascade SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, SOLMomentumCascade, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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

        bt_tr = Backtest(df_train, SOLMomentumCascade, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, SOLMomentumCascade, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
