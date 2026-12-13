"""
BE02_S3_LowerHighPattern -- Bear SHORT strategy
New entry concept: Lower high formation (descending peaks) + structural breakdown.
Groq reference: bear_bearish_lower_high ETH S=1.44, DD=-3.40%
Entry: Close < SMA200, High < max(highs[-11:-5]), Close < min(lows[-18:-1]),
       ADX > 20, RSI < 45, Volume > 2x avg(20).
Exit: Proven B2 architecture (three-tier loser cut + ultra-fast partials + short hold).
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

def calc_rsi(data, period=14):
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
    plus_dm = h.diff()
    minus_dm = -l.diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr_sm = tr.ewm(alpha=1/period, min_periods=period).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr_sm.replace(0, np.nan))
    minus_di = 100 * (minus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr_sm.replace(0, np.nan))
    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))
    adx = dx.ewm(alpha=1/period, min_periods=period).mean()
    return adx

def calc_max_high_window(high, start, end):
    """Max of highs from bar[-end] to bar[-start] (shifted window)."""
    h = pd.Series(high)
    return h.shift(start).rolling(end - start, min_periods=end - start).max()

def calc_min_low_window(low, lookback):
    """Min of lows from bar[-lookback] to bar[-1]."""
    l = pd.Series(low)
    return l.shift(1).rolling(lookback, min_periods=lookback).min()

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)


# -- Strategy ------------------------------------------------------------------

class LowerHighPattern(Strategy):
    # Entry parameters (from Groq reference)
    SMA_PERIOD = 200
    RSI_PERIOD = 17
    RSI_MAX = 47
    ADX_PERIOD = 14
    ADX_MIN = 15
    HIGH_WINDOW_START = 5        # max(highs[-11:-5]) -- original
    HIGH_WINDOW_END = 14         # wider lookback for significant lower highs
    LOW_LOOKBACK = 18            # min(lows[-18:-1])
    VOL_RATIO = 2.0
    VOL_LOOKBACK = 20

    # Risk / position
    ATR_PERIOD = 14
    STOP_ATR_MULT = 1.5
    RISK_PCT = 0.02
    POS_CAP = 0.5
    BE_R = 0.8

    # Asymmetric exit params (proven B2)
    QUIET_MAX_HOLD = 10
    VOL_MAX_HOLD = 9
    QUIET_TRAIL_START = 1.8
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 2.0
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 1.2
    VOL_ATR_TARGET = 2.0

    # THREE-TIER loser cut (proven B2 S1)
    DEEP_LOSER_BAR = 3
    DEEP_LOSER_R = -0.7
    MOD_LOSER_BAR = 6
    MOD_LOSER_R = -0.2
    MILD_LOSER_BAR = 9
    MILD_LOSER_R = 0.0

    # Ultra-fast partial cascade (proven B2 S2)
    PARTIAL1_R = 0.5
    PARTIAL1_PCT = 0.30
    PARTIAL2_R = 1.2
    PARTIAL2_PCT = 0.35
    PARTIAL3_R = 2.0
    PARTIAL3_PCT = 0.45

    VOL_THRESHOLD = 0.5

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.rsi = self.I(calc_rsi, self.data.Close, self.RSI_PERIOD)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, self.ADX_PERIOD)
        self.max_high = self.I(calc_max_high_window, self.data.High, self.HIGH_WINDOW_START, self.HIGH_WINDOW_END)
        self.min_low = self.I(calc_min_low_window, self.data.Low, self.LOW_LOOKBACK)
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

            # Three-tier loser cut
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

            # Ultra-fast partial cascade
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

        # -- ENTRY LOGIC (Lower High Pattern) --
        # Gate 1: Below SMA200
        if price >= self.sma200[-1]:
            return

        # Gate 2: Lower high -- current high < max of highs from 5-11 bars ago
        mh = self.max_high[-1]
        if mh != mh or self.data.High[-1] >= mh:
            return

        # Gate 3: Structural breakdown -- close < min of lows from past 18 bars
        ml = self.min_low[-1]
        if ml != ml or price >= ml:
            return

        # Gate 4: ADX > 20 (trending market)
        adx_val = self.adx[-1]
        if adx_val != adx_val or adx_val < self.ADX_MIN:
            return

        # Gate 5: RSI < 45 (bearish momentum)
        rsi_val = self.rsi[-1]
        if rsi_val != rsi_val or rsi_val >= self.RSI_MAX:
            return

        # Gate 6: Volume conviction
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
        print(f"BE02_S3_LowerHighPattern SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, LowerHighPattern, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
