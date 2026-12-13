"""
BB28_S1_SupertrendEntry
Bull Batch 28, Strategy 1: Pure Supertrend entry signal.

CONCEPT: Supertrend is an ATR-based trend indicator that creates dynamic support/resistance.
When price crosses above the Supertrend line, a bullish trend is confirmed.
Entry: Supertrend flips from bearish to bullish (prev close <= Supertrend, current close > Supertrend)
+ SMA200/SMA50 gate. This is a TREND FLIP entry -- different timing than pullback entries.

Supertrend(period=10, mult=3.0) is the standard crypto setting.
Uses BB21 exit architecture (standard trail + three-stage partials + patient loser cuts).
Multi-signal: Supertrend primary + Stoch/Keltner secondary.
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy


def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()

def calc_ema(data, period):
    return pd.Series(data).ewm(span=period, adjust=False).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def calc_supertrend(high, low, close, period=10, mult=3.0):
    """Supertrend indicator. Returns the Supertrend line."""
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    hl2 = (h + l) / 2
    upper_band = hl2 + mult * atr
    lower_band = hl2 - mult * atr

    supertrend = pd.Series(np.nan, index=c.index)
    direction = pd.Series(1, index=c.index)  # 1 = bullish, -1 = bearish

    for i in range(period, len(c)):
        if np.isnan(atr.iloc[i]):
            continue
        # Carry forward bands (don't let them move against trend)
        if i > period:
            if lower_band.iloc[i] < lower_band.iloc[i-1] and c.iloc[i-1] > lower_band.iloc[i-1]:
                lower_band.iloc[i] = lower_band.iloc[i-1]
            if upper_band.iloc[i] > upper_band.iloc[i-1] and c.iloc[i-1] < upper_band.iloc[i-1]:
                upper_band.iloc[i] = upper_band.iloc[i-1]

        if i == period:
            direction.iloc[i] = 1 if c.iloc[i] > upper_band.iloc[i] else -1
        else:
            prev_dir = direction.iloc[i-1]
            if prev_dir == 1:
                direction.iloc[i] = -1 if c.iloc[i] < lower_band.iloc[i] else 1
            else:
                direction.iloc[i] = 1 if c.iloc[i] > upper_band.iloc[i] else -1

        supertrend.iloc[i] = lower_band.iloc[i] if direction.iloc[i] == 1 else upper_band.iloc[i]

    return supertrend

def calc_supertrend_dir(high, low, close, period=10, mult=3.0):
    """Returns 1 for bullish, -1 for bearish."""
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    hl2 = (h + l) / 2
    upper_band = hl2 + mult * atr
    lower_band = hl2 - mult * atr

    direction = pd.Series(0.0, index=c.index)

    for i in range(period, len(c)):
        if np.isnan(atr.iloc[i]):
            continue
        if i > period:
            if lower_band.iloc[i] < lower_band.iloc[i-1] and c.iloc[i-1] > lower_band.iloc[i-1]:
                lower_band.iloc[i] = lower_band.iloc[i-1]
            if upper_band.iloc[i] > upper_band.iloc[i-1] and c.iloc[i-1] < upper_band.iloc[i-1]:
                upper_band.iloc[i] = upper_band.iloc[i-1]

        if i == period:
            direction.iloc[i] = 1.0 if c.iloc[i] > upper_band.iloc[i] else -1.0
        else:
            prev_dir = direction.iloc[i-1]
            if prev_dir >= 1:
                direction.iloc[i] = -1.0 if c.iloc[i] < lower_band.iloc[i] else 1.0
            else:
                direction.iloc[i] = 1.0 if c.iloc[i] > upper_band.iloc[i] else -1.0

    return direction

def calc_prev_dir(data):
    return pd.Series(data).shift(1)

def calc_stoch_k(high, low, close, period=14):
    h = pd.Series(high).rolling(period).max()
    l = pd.Series(low).rolling(period).min()
    c = pd.Series(close)
    denom = (h - l).replace(0, 1e-10)
    return ((c - l) / denom) * 100

def calc_prev_stoch(data):
    return pd.Series(data).shift(1)

def calc_keltner_upper(close, high, low, ema_period=20, atr_period=14, mult=1.5):
    ema = pd.Series(close).ewm(span=ema_period, adjust=False).mean()
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period).mean()
    return ema + mult * atr

def calc_prev_keltner(data):
    return pd.Series(data).shift(1)

def calc_prev_close(close):
    return pd.Series(close).shift(1)


class SupertrendEntry(Strategy):
    # Common params (from BB21 record)
    SMA_TREND = 200
    SMA_FAST = 50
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
    # Supertrend params
    ST_PERIOD = 10
    ST_MULT = 3.0
    ST_RISK = 0.019
    # Signal 2: Stochastic
    STOCH_PERIOD = 14
    STOCH_OVERSOLD = 30
    STOCH_RECLAIM = 40
    STOCH_RISK = 0.013
    # Signal 3: Keltner
    KELTNER_EMA = 20
    KELTNER_MULT = 1.5
    KELTNER_RISK = 0.012
    VERBOSE = True

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.st_dir = self.I(calc_supertrend_dir, self.data.High, self.data.Low, self.data.Close,
                             self.ST_PERIOD, self.ST_MULT)
        self.prev_dir = self.I(calc_prev_dir, self.st_dir)
        self.stoch_k = self.I(calc_stoch_k, self.data.High, self.data.Low, self.data.Close, self.STOCH_PERIOD)
        self.prev_stoch = self.I(calc_prev_stoch, self.stoch_k)
        self.keltner_upper = self.I(calc_keltner_upper, self.data.Close, self.data.High, self.data.Low,
                                     self.KELTNER_EMA, self.ATR_PERIOD, self.KELTNER_MULT)
        self.prev_keltner = self.I(calc_prev_keltner, self.keltner_upper)
        self.prev_close = self.I(calc_prev_close, self.data.Close)
        # Trade state
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.atr[-1],
                                 self.st_dir[-1], self.prev_dir[-1],
                                 self.stoch_k[-1], self.prev_stoch[-1],
                                 self.keltner_upper[-1], self.prev_keltner[-1],
                                 self.prev_close[-1]]):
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
                if self.VERBOSE:
                    pl = (price - self.entry_price) / self.entry_price * 100
                    print(f"  EXIT {exit_reason} | R={r_mult:.1f} | PL={pl:+.1f}% | bars={self.bars_held}")
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trailing_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.partial_stage = 0
        else:
            # Trend gate
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return

            risk_pct = None

            # SIGNAL 1: Supertrend flip to bullish
            st_flip = (self.prev_dir[-1] <= 0 and self.st_dir[-1] >= 1)
            if st_flip:
                risk_pct = self.ST_RISK

            # SIGNAL 2: Stochastic dip-reclaim
            if risk_pct is None:
                stoch_signal = (self.prev_stoch[-1] < self.STOCH_OVERSOLD and
                              self.stoch_k[-1] > self.STOCH_RECLAIM)
                if stoch_signal:
                    risk_pct = self.STOCH_RISK

            # SIGNAL 3: Keltner breakout
            if risk_pct is None:
                keltner_signal = (self.prev_close[-1] <= self.prev_keltner[-1] and
                                price > self.keltner_upper[-1])
                if keltner_signal:
                    risk_pct = self.KELTNER_RISK

            if risk_pct is not None:
                stop_dist = self.ATR_STOP_MULT * atr
                if stop_dist <= 0:
                    return
                raw_size = risk_pct / (stop_dist / price)
                size = max(0.01, min(self.POS_CAP, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.entry_price = price
                    self.stop_price = price - stop_dist
                    self.trailing_stop = price - self.TRAIL_LOW_MULT * atr
                    self.bars_held = 0
                    self.initial_risk = stop_dist
                    self.partial_stage = 0
                    if self.VERBOSE:
                        print(f"  ENTRY | price={price:.2f} | st_dir={self.st_dir[-1]:.0f}")


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB28_S1_SupertrendEntry -- Supertrend flip + Stoch + Keltner")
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
        bt = Backtest(df, SupertrendEntry, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
        sma200_col = df['close'].rolling(200).mean() if 'close' in df.columns else df['Close'].rolling(200).mean()
        close_col = df['close'] if 'close' in df.columns else df['Close']
        benchmark_equity = 1_000_000
        in_market = False
        entry_px = 0.0
        for i in range(200, len(df)):
            if not in_market and close_col.iloc[i] > sma200_col.iloc[i]:
                in_market = True
                entry_px = close_col.iloc[i]
            elif in_market and close_col.iloc[i] < sma200_col.iloc[i]:
                in_market = False
                benchmark_equity *= close_col.iloc[i] / entry_px
        if in_market:
            benchmark_equity *= close_col.iloc[-1] / entry_px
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
