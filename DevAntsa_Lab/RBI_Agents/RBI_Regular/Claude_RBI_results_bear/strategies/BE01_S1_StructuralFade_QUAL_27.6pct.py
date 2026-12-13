"""
BE01_S1_StructuralFade -- Bear SHORT strategy
Concept: RSI fade below 50 (was >=50 within N bars) + structural breakdown
         (close < shifted low) + SMA200 bear gate + volume conviction.
Inspired by Groq StructuralFade (ETH S=1.46, DD=-1.24%).

Asymmetric SHORT exit architecture:
- Three-stage partial cascade: 1.2R / 2.0R / 3.0R
- Time-decay trailing stop: 1.8x -> 0.3x ATR
- ATR profit targets: 1.2x (quiet) / 2.0x (volatile)
- Deep loser cut: bar 5, R < -0.5
- Break-even at 0.8R
- Max hold: 11 (quiet) / 10 (volatile)
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import warnings
warnings.filterwarnings('ignore')


# -- Helper functions (OUTSIDE class) ------------------------------------------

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
    """RSI shifted by N bars (for checking recent RSI values)."""
    rsi = RSI(data, period)
    return rsi.shift(shift_bars)

def calc_shifted_low(low, shift_bars):
    """Low price shifted by N bars (structural breakdown reference)."""
    s = pd.Series(low)
    return s.shift(shift_bars)

def calc_vol_ratio(volume, lookback):
    """Volume relative to average."""
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)


# -- Strategy ------------------------------------------------------------------

class StructuralFade(Strategy):
    # Entry parameters
    SMA_PERIOD = 200
    RSI_PERIOD = 17
    RSI_FADE_LEVEL = 50          # RSI must drop below this
    RSI_LOOKBACK = 3             # RSI was >= FADE_LEVEL within this many bars
    STRUCT_SHIFT = 18            # Structural breakdown: close < low[N bars ago]
    VOL_RATIO = 1.5              # Volume must be >= this x average
    VOL_LOOKBACK = 24            # Volume average lookback

    # Risk / position
    ATR_PERIOD = 14
    STOP_ATR_MULT = 1.3
    RISK_PCT = 0.02
    POS_CAP = 0.5
    BE_R = 0.8                   # Break-even trigger

    # Asymmetric exit params
    QUIET_MAX_HOLD = 15
    VOL_MAX_HOLD = 13
    QUIET_TRAIL_START = 1.8      # ATR multiplier at entry
    QUIET_TRAIL_END = 0.3        # ATR multiplier at max hold
    VOL_TRAIL_START = 2.0        # Slightly wider for volatile
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 1.2       # Take profit at N x ATR
    VOL_ATR_TARGET = 2.0

    # Loser cut
    DEEP_LOSER_BAR = 5
    DEEP_LOSER_R = -0.5

    # Partial cascade (R-multiples)
    PARTIAL1_R = 1.2
    PARTIAL1_PCT = 0.35
    PARTIAL2_R = 2.0
    PARTIAL2_PCT = 0.40
    PARTIAL3_R = 3.0
    PARTIAL3_PCT = 0.50

    # ATR percentile threshold for quiet vs volatile
    VOL_THRESHOLD = 0.5

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.rsi_1 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 1)
        self.rsi_2 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 2)
        self.rsi_3 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 3)
        self.rsi_4 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 4)
        self.rsi_5 = self.I(calc_rsi_shifted, self.data.Close, self.RSI_PERIOD, 5)
        self.struct_low = self.I(calc_shifted_low, self.data.Low, self.STRUCT_SHIFT)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_LOOKBACK)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)

        # Manual tracking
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

        # NaN guards
        if atr != atr or atr <= 0:
            return
        if self.sma200[-1] != self.sma200[-1]:
            return
        if self.rsi[-1] != self.rsi[-1]:
            return

        # Determine regime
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

            # 1. Stop hit (price goes UP past trail stop)
            if high >= self.trail_stop:
                self.position.close()
                self._reset_state()
                return

            # 2. Deep loser cut
            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                self.position.close()
                self._reset_state()
                return

            # 3. Max hold exit
            if self.bars_held >= max_hold:
                self.position.close()
                self._reset_state()
                return

            # 4. ATR profit target
            profit_pts = self.entry_price - price
            if profit_pts > atr_target * atr:
                self.position.close()
                self._reset_state()
                return

            # 5. Partial cascade
            if r_mult >= self.PARTIAL3_R and not self.partial3_done:
                self.position.close(portion=self.PARTIAL3_PCT)
                self.partial3_done = True
            elif r_mult >= self.PARTIAL2_R and not self.partial2_done:
                self.position.close(portion=self.PARTIAL2_PCT)
                self.partial2_done = True
            elif r_mult >= self.PARTIAL1_R and not self.partial1_done:
                self.position.close(portion=self.PARTIAL1_PCT)
                self.partial1_done = True

            # 6. Break-even
            if r_mult >= self.BE_R:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            # 7. Time-decay trailing stop (moves DOWN for shorts)
            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (trail_end - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail

            return

        # -- ENTRY LOGIC --
        # Gate 1: Close < SMA200 (bear regime)
        if price >= self.sma200[-1]:
            return

        # Signal: RSI fades below 50 (was >= 50 within RSI_LOOKBACK bars)
        if self.rsi[-1] >= self.RSI_FADE_LEVEL:
            return  # RSI not yet below fade level

        rsi_was_above = False
        for shifted_rsi in [self.rsi_1, self.rsi_2, self.rsi_3]:
            val = shifted_rsi[-1]
            if val == val and val >= self.RSI_FADE_LEVEL:
                rsi_was_above = True
                break

        if not rsi_was_above:
            return

        # Confirm: Structural breakdown (close < shifted low)
        struct_ref = self.struct_low[-1]
        if struct_ref != struct_ref:
            return
        if price >= struct_ref:
            return

        # Confirm: Volume conviction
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

    def _reset_state(self):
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
            print(f"SKIP: {asset_file} not found")
            continue

        df = pd.read_csv(filepath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        print(f"\n{'='*60}")
        print(f"BE01_S1_StructuralFade SHORT: {asset_file}")
        print(f"{'='*60}")

        bt = Backtest(df, StructuralFade, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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

        # Composite score
        s_n = min(max(sharpe if sharpe == sharpe else 0, 0), 2.0) / 2.0
        r_n = min(max(ret, 0), 50.0) / 50.0
        d_n = 1.0 - min(abs(dd), 50.0) / 50.0
        w_n = min(max(wr if wr == wr else 0, 0), 100.0) / 100.0
        comp = (0.45 * s_n + 0.25 * r_n + 0.20 * d_n + 0.10 * w_n) * 100
        print(f"Composite:        {comp:.1f}")
