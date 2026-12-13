"""
BE22_S1_CrossAssetBTCLeads -- Cross-asset SHORT: BTC weakness triggers SOL/ETH shorts.

Novel concept: When BTC breaks down (ROC < threshold), alts amplify the move 2-3x.
This is a fundamentally different information source from price-action on the target asset.

Entry logic:
  GATE: Target asset Close < SMA(200) (bear regime)
  SIGNAL: BTC ROC(10) < -3.0% (BTC breaking down)
  CONFIRM: Target RSI < 50 (not overbought)
  CONFIRM: Volume > 1.5x avg (conviction)
  CONFIRM: ADX > 18 (trending)

BTC data is loaded as extra columns in the target asset DataFrame.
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

def calc_roc_long(data, period):
    s = pd.Series(data)
    return ((s - s.shift(period)) / s.shift(period)) * 100


# -- Strategy ------------------------------------------------------------------

class CrossAssetBTCLeads(Strategy):
    # -- Regime & common --
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    # -- Cross-asset entry params --
    BTC_ROC_PERIOD = 10
    BTC_ROC_THRESH = -5.0     # ITER1: tighten from -3.0 (more extreme BTC breakdowns only)
    RSI_PERIOD = 14
    RSI_MAX = 45              # ITER1: tighten from 50
    ADX_MIN = 20              # ITER1: tighten from 18
    VOL_RATIO_MIN = 2.0       # ITER1: raise from 1.5 (proven essential at 2.0x)
    VOL_LOOKBACK = 20
    RISK_PCT = 0.020

    # -- EXIT params (use proven SOL BCD architecture for medium-quality signal) --
    STOP_MULT = 1.3
    BE_R = 0.20
    HOLD_Q = 11
    HOLD_V = 9
    TRAIL_Q_START = 1.0
    TRAIL_V_START = 1.1
    TRAIL_END = 0.3
    ATR_TARGET = 2.3
    DEEP_LOSER_BAR = 2
    DEEP_LOSER_R = -1.0
    MID_LOSER_BAR = 5
    MID_LOSER_R = -0.2
    LATE_LOSER_BAR = 6
    LATE_LOSER_R = 0.0
    P1R = 0.6
    P2R = 1.5
    P3R = 2.5
    PARTIAL1_PCT = 0.70
    PARTIAL2_PCT = 0.60
    PARTIAL3_PCT = 0.50

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)

        # Target asset indicators
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_LOOKBACK)

        # BTC cross-asset indicators (loaded as extra columns in DataFrame)
        self.btc_roc = self.I(calc_roc, self.data.BTC_Close, self.BTC_ROC_PERIOD)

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

        # SIGNAL: BTC breaking down
        btc_roc = self.btc_roc[-1]
        if btc_roc != btc_roc or btc_roc >= self.BTC_ROC_THRESH:
            return

        # CONFIRM: target RSI not overbought
        rsi_val = self.rsi[-1]
        if rsi_val != rsi_val or rsi_val >= self.RSI_MAX:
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

    # Load BTC reference data
    btc_path = os.path.join(data_dir, 'BTC-USD-4h.csv')
    btc_df = pd.read_csv(btc_path)
    btc_df = btc_df.rename(columns={'datetime': 'Date'})
    btc_df['Date'] = pd.to_datetime(btc_df['Date'])
    btc_df = btc_df.set_index('Date')

    # Test on SOL and ETH (BTC as trigger, not as target)
    target_assets = ['SOL-USD-4h.csv', 'ETH-USD-4h.csv', 'BTC-USD-4h.csv']

    for asset_file in target_assets:
        filepath = os.path.join(data_dir, asset_file)
        if not os.path.exists(filepath):
            continue
        df = pd.read_csv(filepath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        # Merge BTC data as extra columns
        # For BTC-as-target, BTC_Close is same as Close (self-referential, still valid)
        common_idx = df.index.intersection(btc_df.index)
        df = df.loc[common_idx].copy()
        btc_aligned = btc_df.loc[common_idx]
        df['BTC_Close'] = btc_aligned['Close'].values

        print(f"\n{'='*60}")
        print(f"BE22_S1_CrossAssetBTCLeads SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, CrossAssetBTCLeads, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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

    # Walk-forward on SOL (primary target)
    filepath = os.path.join(data_dir, 'SOL-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    common_idx = df.index.intersection(btc_df.index)
    df = df.loc[common_idx].copy()
    btc_aligned = btc_df.loc[common_idx]
    df['BTC_Close'] = btc_aligned['Close'].values

    total_bars = len(df)
    for split_pct in [0.70, 0.60, 0.50]:
        train_end = int(total_bars * split_pct)
        df_train = df.iloc[:train_end].copy()
        df_test = df.iloc[train_end:].copy()

        bt_tr = Backtest(df_train, CrossAssetBTCLeads, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, CrossAssetBTCLeads, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
