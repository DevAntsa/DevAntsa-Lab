"""
BB31_S1_VolatilitySqueeze
Bull Batch 31, Strategy 1: TTM Squeeze / BB-KC Squeeze breakout.

CONCEPT: When Bollinger Bands contract INSIDE Keltner Channels, volatility is
compressing ("squeeze"). When BB expand back OUTSIDE KC, the squeeze releases
and a directional breakout occurs. Use momentum histogram (linear regression
of close minus midline) to determine direction.

This is a STATE-BASED entry -- not an oscillator cross. It fires when the
market transitions from low-vol compression to expansion. Completely different
information channel than CCI/EMA/Donchian.

Entry: Squeeze releases (BB exits KC) + momentum histogram > 0 + Close > SMA200
Exit: Standard cascade framework (proven in B21+)
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy


def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def calc_bb_upper(close, period=20, mult=2.0):
    c = pd.Series(close)
    sma = c.rolling(period).mean()
    std = c.rolling(period).std()
    return sma + mult * std

def calc_bb_lower(close, period=20, mult=2.0):
    c = pd.Series(close)
    sma = c.rolling(period).mean()
    std = c.rolling(period).std()
    return sma - mult * std

def calc_kc_upper(high, low, close, ema_period=20, atr_mult=1.5, atr_period=14):
    c = pd.Series(close)
    ema = c.ewm(span=ema_period, adjust=False).mean()
    h, l = pd.Series(high), pd.Series(low)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period).mean()
    return ema + atr_mult * atr

def calc_kc_lower(high, low, close, ema_period=20, atr_mult=1.5, atr_period=14):
    c = pd.Series(close)
    ema = c.ewm(span=ema_period, adjust=False).mean()
    h, l = pd.Series(high), pd.Series(low)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period).mean()
    return ema - atr_mult * atr

def calc_squeeze_momentum(high, low, close, period=20):
    """Linear regression value of (close - midline) over period bars.
    Positive = upward momentum from the squeeze."""
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    highest = h.rolling(period).max()
    lowest = l.rolling(period).min()
    sma = c.rolling(period).mean()
    midline = (highest + lowest) / 2.0
    midline = (midline + sma) / 2.0
    delta = c - midline
    # Simple momentum: use delta directly (positive = price above midline)
    return delta

def calc_squeeze_on(close, high, low, bb_period=20, bb_mult=2.0, kc_ema=20, kc_mult=1.5, kc_atr=14):
    """Returns 1 when squeeze is ON (BB inside KC), 0 when off."""
    bb_u = calc_bb_upper(close, bb_period, bb_mult)
    bb_l = calc_bb_lower(close, bb_period, bb_mult)
    kc_u = calc_kc_upper(high, low, close, kc_ema, kc_mult, kc_atr)
    kc_l = calc_kc_lower(high, low, close, kc_ema, kc_mult, kc_atr)
    squeeze = ((bb_u < kc_u) & (bb_l > kc_l)).astype(float)
    return squeeze

def calc_prev(data):
    return pd.Series(data).shift(1)


class VolatilitySqueeze(Strategy):
    BB_PERIOD = 20
    BB_MULT = 2.0
    KC_EMA = 20
    KC_MULT = 1.5             # revert to original
    KC_ATR = 14
    SMA_TREND = 200
    SMA_FAST = 50
    REQUIRE_SMA50_GATE = False # disable SMA50 gate, squeeze is the filter
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 200
    BE_THRESHOLD_R = 1.0
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0
    STAGE1_R = 1.5
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.5
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.5
    STAGE3_PORTION = 0.35
    RISK_PCT = 0.020
    VERBOSE = True

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.squeeze_on = self.I(calc_squeeze_on, self.data.Close, self.data.High, self.data.Low,
                                  self.BB_PERIOD, self.BB_MULT, self.KC_EMA, self.KC_MULT, self.KC_ATR)
        self.prev_squeeze = self.I(calc_prev, self.squeeze_on)
        self.momentum = self.I(calc_squeeze_momentum, self.data.High, self.data.Low, self.data.Close, self.BB_PERIOD)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.atr[-1],
                                 self.squeeze_on[-1], self.prev_squeeze[-1], self.momentum[-1]]):
            return
        price = self.data.Close[-1]
        atr = self.atr[-1]
        if atr <= 0:
            return

        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3
            if r_mult >= self.TRAIL_HIGH_R:
                trail_dist = self.TRAIL_HIGH_MULT * atr
            elif r_mult >= self.TRAIL_MID_R:
                trail_dist = self.TRAIL_MID_MULT * atr
            else:
                trail_dist = self.TRAIL_LOW_MULT * atr
            new_trail = price - trail_dist
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail
            effective_stop = max(self.stop_price, self.trailing_stop)
            exit_reason = None
            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                exit_reason = "deep_loser"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
                exit_reason = "mod_loser"
            elif price <= effective_stop:
                exit_reason = "stop"
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = "max_hold"
            if exit_reason:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trailing_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.partial_stage = 0
        else:
            if price <= self.sma_trend[-1]:
                return
            # Skip SMA50 gate if disabled (squeeze itself may be quality filter)
            # Squeeze release: was ON (1), now OFF (0) + upward momentum
            if self.prev_squeeze[-1] == 1.0 and self.squeeze_on[-1] == 0.0 and self.momentum[-1] > 0:
                stop_dist = self.ATR_STOP_MULT * atr
                if stop_dist <= 0:
                    return
                raw_size = self.RISK_PCT / (stop_dist / price)
                size = max(0.01, min(self.POS_CAP, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.entry_price = price
                    self.stop_price = price - stop_dist
                    self.trailing_stop = price - self.TRAIL_LOW_MULT * atr
                    self.bars_held = 0
                    self.initial_risk = stop_dist
                    self.partial_stage = 0


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB31_S1_VolatilitySqueeze -- TTM Squeeze breakout entry")
    print("=" * 70)
    for fname in sorted(files_4h):
        fpath = os.path.join(DATA_DIR, fname)
        df = pd.read_csv(fpath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')
        asset = fname.replace('.csv', '')
        print(f"\n{'='*70}")
        print(f"--- {asset} ---")
        bt = Backtest(df, VolatilitySqueeze, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(VERBOSE=False)
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        print(f"  Return: {ret:.2f}%")
        print(f"  Sharpe: {sharpe:.4f}" if sharpe == sharpe else "  Sharpe: NaN")
        print(f"  Max DD: {dd:.2f}%")
        print(f"  Trades: {trades}")
        print(f"  Win Rate: {wr:.1f}%" if wr == wr else "  Win Rate: NaN")
        equity = stats['_equity_curve']['Equity']
        yearly = equity.resample('YE').last().pct_change() * 100
        print(f"  Yearly P&L:")
        for year, year_ret in yearly.items():
            if year_ret == year_ret:
                print(f"    {year.year}: {year_ret:+.1f}%")
        sma200_col = df['Close'].rolling(200).mean()
        benchmark_equity = 1_000_000
        in_market = False
        entry_px = 0.0
        for i in range(200, len(df)):
            if not in_market and df['Close'].iloc[i] > sma200_col.iloc[i]:
                in_market = True
                entry_px = df['Close'].iloc[i]
            elif in_market and df['Close'].iloc[i] < sma200_col.iloc[i]:
                in_market = False
                benchmark_equity *= df['Close'].iloc[i] / entry_px
        if in_market:
            benchmark_equity *= df['Close'].iloc[-1] / entry_px
        sma200_ret = (benchmark_equity / 1_000_000 - 1) * 100
        print(f"  SMA200 B&H benchmark: {sma200_ret:+.1f}%")
        print(f"  Alpha vs SMA200 B&H: {ret - sma200_ret:+.1f}%")
        sharpe_v = sharpe if sharpe == sharpe else 0
        wr_v = wr if wr == wr else 0
        sharpe_norm = min(max(sharpe_v, 0), 3.0) / 3.0
        return_norm = min(max(ret, 0), 200.0) / 200.0
        dd_norm = 1.0 - min(abs(dd), 50.0) / 50.0
        wr_norm = min(max(wr_v, 0), 100.0) / 100.0
        composite = (0.40 * sharpe_norm + 0.30 * return_norm + 0.20 * dd_norm + 0.10 * wr_norm) * 100
        print(f"  Composite: {composite:.1f}/100")
    print(f"\n{'='*70}")
    print("DONE")
