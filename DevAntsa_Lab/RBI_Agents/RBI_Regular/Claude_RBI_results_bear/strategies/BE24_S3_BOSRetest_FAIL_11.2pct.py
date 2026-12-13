"""
BE24_S3_BOSRetest -- Break of Structure + Retest SHORT.

SMC concept: Price breaks below a swing low (structural break / BOS),
then retraces up toward the broken level (failed bounce at former support).
Short on the retest with rejection.

Entry logic:
  GATE: Close < SMA(200) (bear regime)
  SIGNAL: Price recently broke below swing low (BOS happened within last N bars)
  SIGNAL: Current price has retraced back near the broken level
  CONFIRM: Red candle (rejection at the level)
  CONFIRM: Volume > 1.5x avg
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

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)

def calc_is_red(open_data, close_data):
    o = pd.Series(open_data)
    c = pd.Series(close_data)
    return (c < o).astype(float)

def calc_swing_low(low, lookback):
    """Rolling min of low over lookback bars, shifted by 1 to exclude current."""
    l = pd.Series(low)
    return l.shift(1).rolling(lookback, min_periods=lookback).min()

def calc_swing_low_shifted(low, lookback, shift):
    """Swing low from N bars ago (to detect if BOS happened recently)."""
    l = pd.Series(low)
    sl = l.shift(1).rolling(lookback, min_periods=lookback).min()
    return sl.shift(shift)


# -- Strategy ------------------------------------------------------------------

class BOSRetest(Strategy):
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    # BOS params
    SWING_LOOKBACK = 20       # bars to define swing low
    BOS_LOOKBACK = 8          # ITER2: revert (12 added junk)
    RETEST_ATR_DIST = 0.5     # BEST: baseline (tight retest = high quality, 14 trades)
    VOL_MULT = 1.5            # ITER2: revert (vol filter keeps quality)
    VOL_PERIOD = 15
    RISK_PCT = 0.020

    # Exit params
    STOP_MULT = 1.5
    BE_R = 1.0
    HOLD_Q = 15
    HOLD_V = 13
    TRAIL_QS = 1.8
    TRAIL_VS = 2.0
    TRAIL_END = 0.3
    ATR_Q = 1.2
    ATR_V = 2.0
    LOSER_BAR = 6
    LOSER_R = -0.7

    P1R = 0.8
    P2R = 2.0
    P3R = 3.0
    P1_PCT = 0.35
    P2_PCT = 0.40
    P3_PCT = 0.50

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_PERIOD)
        self.is_red = self.I(calc_is_red, self.data.Open, self.data.Close)

        # Pre-calculate swing lows at different time shifts for BOS detection
        self.swing_low_now = self.I(calc_swing_low, self.data.Low, self.SWING_LOOKBACK)
        # Swing low from BOS_LOOKBACK bars ago (the level that was broken)
        self.swing_low_past = self.I(calc_swing_low_shifted, self.data.Low, self.SWING_LOOKBACK, self.BOS_LOOKBACK)

        # Trade state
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

    def _check_bos_happened(self):
        """Check if a BOS happened in the recent BOS_LOOKBACK window.
        BOS = close broke below the swing low at some point recently."""
        try:
            past_level = self.swing_low_past[-1]
            if past_level != past_level:
                return False, 0

            # Check if any close in the last BOS_LOOKBACK bars broke below the past swing low
            for lookback in range(2, self.BOS_LOOKBACK + 1):
                close_bar = self.data.Close[-lookback]
                if close_bar != close_bar:
                    continue
                if close_bar < past_level:
                    return True, past_level
            return False, 0
        except (IndexError, KeyError):
            return False, 0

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
            risk = self.risk_per_unit if self.risk_per_unit else atr * self.STOP_MULT
            if risk <= 0:
                risk = atr * self.STOP_MULT
            r_mult = (self.entry_price - price) / risk

            max_hold = self.HOLD_V if is_volatile else self.HOLD_Q
            trail_start = self.TRAIL_VS if is_volatile else self.TRAIL_QS
            atr_target = self.ATR_V if is_volatile else self.ATR_Q

            if high >= self.trail_stop:
                self.position.close()
                self._reset()
                return

            if self.bars_held >= self.LOSER_BAR and r_mult < self.LOSER_R:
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

            if r_mult >= self.P3R and not self.partial3_done:
                self.position.close(portion=self.P3_PCT)
                self.partial3_done = True
            elif r_mult >= self.P2R and not self.partial2_done:
                self.position.close(portion=self.P2_PCT)
                self.partial2_done = True
            elif r_mult >= self.P1R and not self.partial1_done:
                self.position.close(portion=self.P1_PCT)
                self.partial1_done = True

            if r_mult >= self.BE_R:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (self.TRAIL_END - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            return

        # -- ENTRY LOGIC: BOS + Retest --
        if price >= self.sma200[-1]:
            return

        # SIGNAL: BOS happened recently
        bos_happened, broken_level = self._check_bos_happened()
        if not bos_happened:
            return

        # SIGNAL: Current price has retraced near the broken level
        # Price should be near (within RETEST_ATR_DIST * ATR) of the broken level
        dist = abs(price - broken_level)
        if dist > self.RETEST_ATR_DIST * atr:
            return

        # Price should be AT or BELOW the broken level (support now resistance)
        # Allow slight overshoot (within 0.3 ATR above)
        if price > broken_level + 0.3 * atr:
            return

        # CONFIRM: Red candle (rejection)
        red = self.is_red[-1]
        if red != red or red < 0.5:
            return

        # CONFIRM: Volume
        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_MULT:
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
        print(f"BE24_S3_BOSRetest SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, BOSRetest, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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

    # Walk-forward on BTC and ETH
    for wf_asset in ['BTC-USD-4h.csv', 'ETH-USD-4h.csv']:
        filepath = os.path.join(data_dir, wf_asset)
        df = pd.read_csv(filepath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        total_bars = len(df)
        print(f"\n--- {wf_asset} WALK-FORWARD ---")
        for split_pct in [0.70, 0.60, 0.50]:
            train_end = int(total_bars * split_pct)
            df_train = df.iloc[:train_end].copy()
            df_test = df.iloc[train_end:].copy()

            bt_tr = Backtest(df_train, BOSRetest, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            bt_te = Backtest(df_test, BOSRetest, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats_tr = bt_tr.run()
            stats_te = bt_te.run()

            s_tr = stats_tr['Sharpe Ratio']
            s_te = stats_te['Sharpe Ratio']

            if s_tr == s_tr and s_tr > 0 and s_te == s_te:
                ratio = s_te / s_tr
                print(f"  {int(split_pct*100)}/{int((1-split_pct)*100)}: Train S={s_tr:.4f} ({stats_tr['# Trades']}), Test S={s_te:.4f} ({stats_te['# Trades']}), Ratio={ratio:.0%} {'ROBUST' if ratio >= 0.70 else 'WEAK'}")
            else:
                s_tr_s = 'NaN' if s_tr != s_tr else f'{s_tr:.4f}'
                s_te_s = 'NaN' if s_te != s_te else f'{s_te:.4f}'
                print(f"  {int(split_pct*100)}/{int((1-split_pct)*100)}: Train S={s_tr_s}, Test S={s_te_s} -- Cannot compute ratio")
