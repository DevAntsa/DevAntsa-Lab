"""
BE09_S3_ReducedParam -- Simplified BTC StructuralFade with fewer parameters.

Problem: 63 trades can only support ~8-10 tunable params. Current strategy has ~25.
Solution: Hardcode everything that's proven stable, remove complexity.

Simplifications:
- No ATR percentile regime split (always use "quiet" params)
- No partial cascade (hold to ATR target or trail stop)
- Hardcode loser cut, break-even, trail
- Fixed trail multiplier (no time-decay)
- Result: ~8 tunable params vs ~25

Fewer parameters = harder to overfit = better walk-forward.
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

class ReducedParam(Strategy):
    # Entry params (tunable: 5)
    SMA_PERIOD = 200          # Fixed
    RSI_PERIOD = 17           # Tunable
    RSI_FADE_LEVEL = 50       # Tunable
    STRUCT_SHIFT = 17         # B9 S1 finding: STRUCT 17 = better walk-forward
    VOL_RATIO = 1.7           # Tunable
    VOL_LOOKBACK = 24         # Fixed

    # Risk (tunable: 2)
    RISK_PCT = 0.02           # Tunable
    STOP_ATR_MULT = 1.3       # Tunable
    POS_CAP = 0.5             # Fixed

    # Regime filter (fixed)
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    # Exit params (keep partials + time-decay trail -- proven in S3 iter0)
    # Simplification: no quiet/vol split (always use quiet params)
    MAX_HOLD = 15             # Fixed (no quiet/vol split)
    TRAIL_START = 1.8         # Time-decay trail start (kept from B8)
    TRAIL_END = 0.3           # Time-decay trail end
    ATR_TARGET = 1.2          # Fixed single target (B8 quiet value)
    LOSER_BAR = 6             # Fixed
    LOSER_R = -0.7            # Fixed
    BE_R = 0.8                # Fixed

    # Partial cascade (KEPT -- proven valuable in iter 0)
    PARTIAL1_R = 0.8
    PARTIAL1_PCT = 0.35
    PARTIAL2_R = 2.0
    PARTIAL2_PCT = 0.40
    PARTIAL3_R = 3.0
    PARTIAL3_PCT = 0.50

    # Total tunable: ~9 (RSI_PERIOD, RSI_FADE, STRUCT_SHIFT, VOL_RATIO, RISK, STOP, ATR_TARGET, TRAIL_START, MAX_HOLD)
    # Removed: ATR percentile regime split (quiet/vol), separate hold/trail/target params

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.rsi_1 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 1)
        self.rsi_2 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 2)
        self.rsi_3 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 3)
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

        # -- EXIT LOGIC (simplified: no regime split, but keep partials + time-decay trail) --
        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else atr * self.STOP_ATR_MULT
            if risk <= 0:
                risk = atr * self.STOP_ATR_MULT
            r_mult = (self.entry_price - price) / risk

            # Stop hit
            if high >= self.trail_stop:
                self.position.close()
                self._reset()
                return

            # Loser cut
            if self.bars_held >= self.LOSER_BAR and r_mult < self.LOSER_R:
                self.position.close()
                self._reset()
                return

            # Max hold
            if self.bars_held >= self.MAX_HOLD:
                self.position.close()
                self._reset()
                return

            # ATR profit target
            profit_pts = self.entry_price - price
            if profit_pts > self.ATR_TARGET * atr:
                self.position.close()
                self._reset()
                return

            # Partial cascade (kept from B8 -- proven valuable)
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

            # Time-decay trailing stop (kept from B8 -- proven valuable)
            hold_frac = min(self.bars_held / self.MAX_HOLD, 1.0)
            trail_mult = self.TRAIL_START + (self.TRAIL_END - self.TRAIL_START) * hold_frac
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
        for shifted_rsi in [self.rsi_1, self.rsi_2, self.rsi_3]:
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
        print(f"BE09_S3_ReducedParam SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, ReducedParam, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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

        bt_tr = Backtest(df_train, ReducedParam, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        bt_te = Backtest(df_test, ReducedParam, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
