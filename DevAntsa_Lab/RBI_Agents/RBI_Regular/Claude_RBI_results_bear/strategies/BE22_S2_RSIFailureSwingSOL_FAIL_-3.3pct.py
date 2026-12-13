"""
BE22_S2_RSIFailureSwingSOL -- Port ETH's proven RSI Failure Swing to SOL.

ETH B15 results: S=1.384, +49.85%, DD=-3.41%, 171 trades, WF 3/3 ROBUST (111/124/110%).
RSI makes a high (old peak >55 in bars[-15:-6]), then fails to reach it (recent peak lower
in bars[-5:-1]), RSI rolling over = momentum deterioration.

Key ETH findings to adapt:
- Volume 1.5x (NOT 2.0x) -- first signal where 1.5x was optimal for ETH
- ADX > 20 (trending)
- Close < SMA200 (bear regime)
- SOL-specific: may need ADX>20 (stricter, proven for SOL shorts B11)
- SOL-specific: exits use quality-stratified params (this is medium-quality for SOL)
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

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)

def calc_rsi_rolling_max(data, period, window_start, window_end):
    """Calculate rolling max of RSI in a shifted window [bars_ago_start:bars_ago_end]"""
    rsi = RSI(data, period)
    # window_start is the older boundary (e.g., 15 bars ago)
    # window_end is the newer boundary (e.g., 6 bars ago)
    result = pd.Series(np.nan, index=rsi.index)
    for i in range(window_start, len(rsi)):
        window = rsi.iloc[max(0, i - window_start):i - window_end + 1]
        if len(window) > 0:
            result.iloc[i] = window.max()
    return result

def calc_rsi_rolling_max_recent(data, period, window_start, window_end):
    """Calculate rolling max of RSI in a recent window [bars_ago_start:bars_ago_end]"""
    rsi = RSI(data, period)
    result = pd.Series(np.nan, index=rsi.index)
    for i in range(window_start, len(rsi)):
        window = rsi.iloc[max(0, i - window_start):i - window_end + 1]
        if len(window) > 0:
            result.iloc[i] = window.max()
    return result


# -- Strategy ------------------------------------------------------------------

class RSIFailureSwingSOL(Strategy):
    # -- Common --
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    # -- RSI Failure Swing entry params --
    RSI_PERIOD = 14
    OLD_PEAK_THRESH = 50      # ITER2: between 48 (too many) and 55 (too few)
    OLD_WIN_START = 20        # keep from iter1
    OLD_WIN_END = 6
    RECENT_WIN_START = 6      # keep from iter1
    RECENT_WIN_END = 1
    ADX_MIN = 20
    VOL_RATIO_MIN = 2.0       # keep from iter1
    VOL_LOOKBACK = 20
    RISK_PCT = 0.020          # keep SOL standard

    # -- EXIT params (SOL Signal A high-quality architecture) --
    STOP_MULT = 1.5           # ITER2: high-quality gets wider stop (B12 proven for SOL EmaRej)
    BE_R = 0.6                # ITER2: high-quality BE (later than BCD)
    HOLD_Q = 12               # ITER2: high-quality hold
    HOLD_V = 11
    TRAIL_Q_START = 1.8       # ITER2: high-quality trail (wider)
    TRAIL_V_START = 2.0
    TRAIL_END = 0.3
    ATR_TARGET = 2.5          # ITER2: high-quality ATR target
    LOSER_BAR = 5             # ITER2: single loser cut (Signal A style)
    LOSER_R = -0.5            # ITER2: Signal A style
    P1R = 1.2                 # ITER2: high-quality (later first partial)
    P2R = 2.0
    P3R = 3.0
    PARTIAL1_PCT = 0.70
    PARTIAL2_PCT = 0.60
    PARTIAL3_PCT = 0.50

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)

        # RSI and rolling max windows
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.rsi_old_peak = self.I(calc_rsi_rolling_max, self.data.Close, self.RSI_PERIOD,
                                    self.OLD_WIN_START, self.OLD_WIN_END)
        self.rsi_recent_peak = self.I(calc_rsi_rolling_max_recent, self.data.Close, self.RSI_PERIOD,
                                       self.RECENT_WIN_START, self.RECENT_WIN_END)

        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_LOOKBACK)

        # State tracking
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

        # -- EXIT LOGIC --
        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else atr * 1.5
            if risk <= 0:
                risk = atr * 1.5
            r_mult = (self.entry_price - price) / risk

            max_hold = self.HOLD_V if is_volatile else self.HOLD_Q
            trail_start = self.TRAIL_V_START if is_volatile else self.TRAIL_Q_START

            # Stop hit
            if high >= self.trail_stop:
                self.position.close()
                self._reset()
                return

            # Single loser cut (Signal A style)
            if self.bars_held >= self.LOSER_BAR and r_mult < self.LOSER_R:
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
            if profit_pts > self.ATR_TARGET * atr:
                self.position.close()
                self._reset()
                return

            # Partial cascade
            if r_mult >= self.P3R and not self.partial3_done:
                self.position.close(portion=self.PARTIAL3_PCT)
                self.partial3_done = True
            elif r_mult >= self.P2R and not self.partial2_done:
                self.position.close(portion=self.PARTIAL2_PCT)
                self.partial2_done = True
            elif r_mult >= self.P1R and not self.partial1_done:
                self.position.close(portion=self.PARTIAL1_PCT)
                self.partial1_done = True

            # Break-even
            if r_mult >= self.BE_R:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            # Time-decay trail
            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (self.TRAIL_END - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            return

        # -- ENTRY LOGIC --
        # GATE: bear regime
        if price >= self.sma200[-1]:
            return

        # SIGNAL: RSI failure swing
        old_peak = self.rsi_old_peak[-1]
        recent_peak = self.rsi_recent_peak[-1]
        rsi_val = self.rsi[-1]

        if old_peak != old_peak or recent_peak != recent_peak or rsi_val != rsi_val:
            return

        # Old peak must be above threshold (meaningful peak)
        if old_peak < self.OLD_PEAK_THRESH:
            return

        # Recent peak must be LOWER than old peak (failure swing)
        if recent_peak >= old_peak:
            return

        # RSI must be rolling over (current < recent peak)
        if rsi_val >= recent_peak:
            return

        # CONFIRM: ADX trending
        adx_val = self.adx[-1]
        if adx_val != adx_val or adx_val < self.ADX_MIN:
            return

        # CONFIRM: volume
        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_RATIO_MIN:
            return

        # Position sizing
        regime_scale = self._get_regime_scale()
        risk_pct = self.RISK_PCT * regime_scale
        stop_dist = atr * self.STOP_MULT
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
        print(f"BE22_S2_RSIFailureSwingSOL SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, RSIFailureSwingSOL, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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

        comp = calc_composite(sharpe if sharpe == sharpe else 0, ret, dd, wr if wr == wr else 0)
        print(f"Composite:        {comp:.1f}")

    # Walk-forward on SOL (target asset)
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

        bt_tr = Backtest(df_train, RSIFailureSwingSOL, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, RSIFailureSwingSOL, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
