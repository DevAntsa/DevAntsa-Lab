"""
BB05_S3_VolRegimeDonchian
Bull Batch 5, Strategy 3: Multi-timeframe volatility regime filter.

CONCEPT: Most losing Donchian trades happen in LOW volatility / choppy periods.
Use two multi-timeframe filters to only trade in expanding-volatility regimes:
  1. EMA(300) -- approximates daily EMA(50) on 4h. Stronger trend gate than SMA(200).
  2. ATR percentile -- only trade when current ATR is above its 50th percentile
     over the last 120 bars. This filters the quiet, choppy periods.

Why this could work:
  - The losing trades are mostly in choppy, low-vol periods where breakouts fail
  - ATR percentile is a regime filter, not a signal -- it removes bad ENVIRONMENTS
  - EMA(300) is daily-scale trend confirmation (slower = fewer false signals)
  - Like CCI(60) in sideways -- different timeframe = different information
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


def calc_atr_percentile(high, low, close, atr_period=14, lookback=120):
    """ATR percentile rank over lookback window. Returns 0-100."""
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period).mean()
    # Percentile rank: what % of values in lookback window are below current
    def pct_rank(x):
        if len(x) < 2 or x.iloc[-1] != x.iloc[-1]:
            return np.nan
        current = x.iloc[-1]
        below = (x.iloc[:-1] < current).sum()
        return below / (len(x) - 1) * 100
    pctile = atr.rolling(lookback).apply(pct_rank, raw=False)
    return pctile


class VolRegimeDonchian(Strategy):
    DONCHIAN_PERIOD = 20
    SMA_TREND = 200
    EMA_DAILY = 300          # Approximates daily EMA(50) on 4h
    ATR_PCTILE_FLOOR = 40    # Only trade when ATR > 40th percentile
    RISK_PCT = 0.0065
    ATR_STOP_MULT = 1.3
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
        self.ema_daily = self.I(calc_ema, self.data.Close, self.EMA_DAILY)
        self.atr_fast = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr_slow = self.I(calc_atr_slow, self.data.High, self.data.Low, self.data.Close, 50)
        self.prev_high = self.I(calc_prev_highest_high, self.data.High, self.DONCHIAN_PERIOD)
        self.atr_pctile = self.I(calc_atr_percentile, self.data.High, self.data.Low,
                                  self.data.Close, 14, 120)

        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.ema_daily[-1],
                                 self.atr_fast[-1], self.atr_slow[-1],
                                 self.prev_high[-1], self.atr_pctile[-1]]):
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
            # Gate 1: Price > SMA(200) AND Price > EMA(300) (dual trend confirmation)
            if price <= self.sma_trend[-1]:
                return
            if price <= self.ema_daily[-1]:
                return
            # Gate 2: Donchian breakout
            if high <= self.prev_high[-1]:
                return
            # Gate 3: ATR expansion
            if self.atr_fast[-1] <= self.atr_slow[-1]:
                return
            # Gate 4: Volatility regime -- ATR must be above percentile floor
            if self.atr_pctile[-1] < self.ATR_PCTILE_FLOOR:
                return

            stop_dist = self.ATR_STOP_MULT * atr
            if stop_dist <= 0:
                return

            raw_size = self.RISK_PCT / (stop_dist / price)
            size = max(0.01, min(self.POS_CAP, raw_size))

            if 0 < size < 1:
                self.buy(size=size)
                self.entry_price = price
                self.stop_price = price - stop_dist
                self.trailing_stop = price - self.TRAIL_START_MULT * atr
                self.bars_held = 0
                self.initial_risk = stop_dist

                if self.VERBOSE:
                    print(f"  BUY at {price:.2f}, atr_pctile={self.atr_pctile[-1]:.0f}, "
                          f"stop={self.stop_price:.2f}, size={size:.3f}")


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB05_S3_VolRegimeDonchian")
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

        bt = Backtest(df, VolRegimeDonchian, cash=1_000_000, commission=0.001,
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
