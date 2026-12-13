"""
BB05_S2_BreakOfStructure
Bull Batch 5, Strategy 2: SMC Break of Structure entry.

CONCEPT: Unlike Donchian (any new high), BOS requires a PULLBACK first.
The sequence is: uptrend -> pullback (price dips) -> breakout above the
pre-pullback swing high. This structural confirmation means the pullback
was just a retracement, not a reversal.

Entry conditions:
  1. Price > SMA(200) -- bull market gate
  2. Price was recently below EMA(10) within last PULLBACK_WINDOW bars (confirms pullback happened)
  3. Current high breaks above the highest high of last SWING_PERIOD bars (BOS)
  4. ATR expansion confirms momentum behind the break
  5. Stop = lowest low during the pullback window (structural support)

Why this could work:
  - Higher quality than Donchian: requires pullback proof before breakout
  - Stop placement at structural support (pullback low) is natural and tight
  - Captures the "continuation after shakeout" pattern that drives trends
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy


def calc_sma(data, period):
    s = pd.Series(data)
    return s.rolling(period).mean()


def calc_ema(data, period):
    s = pd.Series(data)
    return s.ewm(span=period, adjust=False).mean()


def calc_atr(high, low, close, period=14):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def calc_atr_slow(high, low, close, period=50):
    return calc_atr(high, low, close, period)


def calc_prev_highest_high(high, period):
    s = pd.Series(high)
    return s.shift(1).rolling(period).max()


def calc_recent_low(low, period):
    """Lowest low in recent N bars (including current)"""
    s = pd.Series(low)
    return s.rolling(period).min()


def calc_ema_short(data, period=10):
    s = pd.Series(data)
    return s.ewm(span=period, adjust=False).mean()


def calc_low_below_ema(low, close, ema_period=10, lookback=8):
    """Returns 1 if any low in the past lookback bars was below EMA, else 0.
    This detects whether a pullback occurred recently."""
    s_low = pd.Series(low)
    s_close = pd.Series(close)
    ema = s_close.ewm(span=ema_period, adjust=False).mean()
    below = (s_low < ema).astype(float)
    had_pullback = below.rolling(lookback).max()
    return had_pullback


class BreakOfStructure(Strategy):
    SWING_PERIOD = 20        # Break above N-bar high
    PULLBACK_WINDOW = 8      # Must have had pullback within last N bars
    EMA_PULLBACK = 10        # Pullback = low below EMA(10)
    SMA_TREND = 200
    RISK_PCT = 0.007
    TRAIL_START_MULT = 1.5
    TRAIL_END_MULT = 1.0
    TRAIL_DECAY_BARS = 20
    BE_THRESHOLD_R = 0.8
    MAX_HOLD_DEFAULT = 50
    MAX_HOLD_WINNER = 80
    WINNER_R_THRESHOLD = 0.3
    DEEP_LOSER_BAR = 4
    DEEP_LOSER_R = -0.6
    MOD_LOSER_BAR = 10
    MOD_LOSER_R = 0.0
    POS_CAP = 0.7
    VERBOSE = True

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.atr_fast = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr_slow = self.I(calc_atr_slow, self.data.High, self.data.Low, self.data.Close, 50)
        self.prev_high = self.I(calc_prev_highest_high, self.data.High, self.SWING_PERIOD)
        self.recent_low = self.I(calc_recent_low, self.data.Low, self.PULLBACK_WINDOW)
        self.had_pullback = self.I(calc_low_below_ema, self.data.Low, self.data.Close,
                                    self.EMA_PULLBACK, self.PULLBACK_WINDOW)

        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.atr_fast[-1],
                                 self.atr_slow[-1], self.prev_high[-1],
                                 self.recent_low[-1], self.had_pullback[-1]]):
            return

        price = self.data.Close[-1]
        high = self.data.High[-1]
        atr = self.atr_fast[-1]

        if atr <= 0:
            return

        if self.position:
            self.bars_held += 1

            if self.initial_risk > 0:
                r_mult = (price - self.entry_price) / self.initial_risk
            else:
                r_mult = 0

            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price

            decay_pct = min(self.bars_held / self.TRAIL_DECAY_BARS, 1.0)
            trail_mult = self.TRAIL_START_MULT - (self.TRAIL_START_MULT - self.TRAIL_END_MULT) * decay_pct
            new_trail = price - trail_mult * atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            effective_stop = max(self.stop_price, self.trailing_stop)
            max_hold = self.MAX_HOLD_WINNER if r_mult > self.WINNER_R_THRESHOLD else self.MAX_HOLD_DEFAULT

            exit_reason = None
            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                exit_reason = "deep_loser_cut"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
                exit_reason = "mod_loser_cut"
            elif price <= effective_stop:
                exit_reason = "stop"
            elif self.bars_held >= max_hold:
                exit_reason = "max_hold"

            if exit_reason:
                if self.VERBOSE:
                    pnl_pct = (price - self.entry_price) / self.entry_price * 100
                    print(f"  EXIT ({exit_reason}) bar {self.bars_held}: "
                          f"entry={self.entry_price:.2f} exit={price:.2f} "
                          f"pnl={pnl_pct:+.2f}% R={r_mult:+.2f}")
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trailing_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0

        else:
            # Gate 1: Bull market
            if price <= self.sma_trend[-1]:
                return
            # Gate 2: Break of structure -- high breaks above N-bar high
            if high <= self.prev_high[-1]:
                return
            # Gate 3: Recent pullback occurred (low touched below EMA10 in last N bars)
            if self.had_pullback[-1] < 1.0:
                return
            # Gate 4: ATR expansion
            if self.atr_fast[-1] <= self.atr_slow[-1]:
                return

            # Stop = recent low during pullback window (structural support)
            pullback_low = self.recent_low[-1]
            stop_dist = price - pullback_low

            if stop_dist <= 0:
                return

            # Cap stop distance at 2x ATR to avoid huge stops
            stop_dist = min(stop_dist, 2.0 * atr)
            actual_stop = price - stop_dist

            raw_size = self.RISK_PCT / (stop_dist / price)
            size = max(0.01, min(self.POS_CAP, raw_size))

            if 0 < size < 1:
                self.buy(size=size)
                self.entry_price = price
                self.stop_price = actual_stop
                self.trailing_stop = price - self.TRAIL_START_MULT * atr
                self.bars_held = 0
                self.initial_risk = stop_dist

                if self.VERBOSE:
                    print(f"  BUY (BOS) at {price:.2f}, pullback_low={pullback_low:.2f}, "
                          f"stop={actual_stop:.2f}, size={size:.3f}")


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB05_S2_BreakOfStructure")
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

        bt = Backtest(df, BreakOfStructure, cash=1_000_000, commission=0.001,
                      exclusive_orders=False)
        stats = bt.run()

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        exp = stats.get('Expectancy [%]', float('nan'))

        print(f"\n  RESULTS:")
        print(f"  Return: {ret:.2f}%")
        print(f"  Sharpe: {sharpe:.4f}" if sharpe == sharpe else "  Sharpe: NaN")
        print(f"  Max DD: {dd:.2f}%")
        print(f"  Trades: {trades}")
        print(f"  Win Rate: {wr:.1f}%" if wr == wr else "  Win Rate: NaN")
        print(f"  Expectancy: {exp:.2f}%" if exp == exp else "  Expectancy: NaN")

        equity = stats['_equity_curve']['Equity']
        yearly = equity.resample('YE').last().pct_change() * 100
        print(f"  Yearly P&L:")
        for year, year_ret in yearly.items():
            if year_ret == year_ret:
                print(f"    {year.year}: {year_ret:+.1f}%")

        sma200_col = df['Close'].rolling(200).mean()
        benchmark_equity = 1_000_000.0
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
