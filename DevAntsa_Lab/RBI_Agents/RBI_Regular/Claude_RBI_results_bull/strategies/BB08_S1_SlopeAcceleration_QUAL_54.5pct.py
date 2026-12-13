"""
BB08_S1_SlopeAcceleration
Bull Batch 8, Strategy 1: EMA slope acceleration entry (from Groq SteepeningSlopeBreakout).

CFT PROP FIRM MODE: 10% DD limit, 0.05% commission (Bybit), optimize for RETURN.

CONCEPT: Enter when EMA(21) slope accelerates beyond 2x its rolling average.
This captures the INFLECTION POINT where a trend accelerates -- different timing
than Donchian breakout (which triggers on price level). Slope acceleration detects
rate-of-change in trend = higher quality entries.

Groq reference: SteepeningSlopeBreakout SOL-4h S=1.48, DD=-3.3%
Adaptations for our framework:
  - Add SMA(200) trend gate (mandatory)
  - Use adaptive trailing stop (Groq pattern: tighten as R grows)
  - Wider stops (2.5x ATR vs our old 1.3x)
  - Higher risk (1.5% vs old 0.7%)
  - Volume confirmation (2x average)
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


def calc_ema_slope(data, ema_period, slope_lookback=3):
    """EMA slope: difference over lookback bars."""
    s = pd.Series(data)
    ema = s.ewm(span=ema_period, adjust=False).mean()
    slope = ema - ema.shift(slope_lookback)
    return slope


def calc_avg_slope(data, ema_period, slope_lookback=3, avg_period=20):
    """Rolling average of absolute EMA slope."""
    s = pd.Series(data)
    ema = s.ewm(span=ema_period, adjust=False).mean()
    slope = (ema - ema.shift(slope_lookback)).abs()
    return slope.rolling(avg_period).mean()


def calc_atr(high, low, close, period=14):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def calc_volume_ratio(volume, period=20):
    s = pd.Series(volume)
    avg = s.rolling(period).mean()
    return s / avg.replace(0, np.nan)


class SlopeAcceleration(Strategy):
    EMA_PERIOD = 21
    SLOPE_LOOKBACK = 3
    AVG_SLOPE_PERIOD = 20
    SLOPE_MULT = 2.0          # Slope must be > 2x average slope
    SMA_TREND = 200
    VOL_RATIO_MIN = 2.0       # Volume > 2x average
    RISK_PCT = 0.012           # 1.2% risk (iter1: 1.5% gave BTC DD>10%)
    ATR_STOP_MULT = 2.5        # Wider stop (Groq uses 2.5x)
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 150             # Longer hold (Groq uses 150)
    BE_THRESHOLD_R = 1.0       # Break-even at 1R
    VERBOSE = True

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.ema_slope = self.I(calc_ema_slope, self.data.Close, self.EMA_PERIOD, self.SLOPE_LOOKBACK)
        self.avg_slope = self.I(calc_avg_slope, self.data.Close, self.EMA_PERIOD, self.SLOPE_LOOKBACK, self.AVG_SLOPE_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.vol_ratio = self.I(calc_volume_ratio, self.data.Volume, 20)

        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.ema[-1], self.ema_slope[-1],
                                 self.avg_slope[-1], self.atr[-1], self.vol_ratio[-1]]):
            return

        price = self.data.Close[-1]
        atr = self.atr[-1]

        if atr <= 0:
            return

        if self.position:
            self.bars_held += 1

            if self.initial_risk > 0:
                r_mult = (price - self.entry_price) / self.initial_risk
            else:
                r_mult = 0

            # Break-even at threshold
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price

            # Adaptive trailing (Groq pattern: tighter as R grows)
            if r_mult >= 4.0:
                trail_dist = 2.0 * atr
            elif r_mult >= 2.0:
                trail_dist = 2.5 * atr
            else:
                trail_dist = 3.0 * atr

            new_trail = price - trail_dist
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            effective_stop = max(self.stop_price, self.trailing_stop)

            # Signal exit: slope turned negative or price below EMA
            signal_exit = (self.ema_slope[-1] < 0 and self.bars_held > 5) or \
                          (price < self.sma_trend[-1] and self.bars_held > 10)

            exit_reason = None
            if price <= effective_stop:
                exit_reason = "stop"
            elif signal_exit:
                exit_reason = "signal"
            elif self.bars_held >= self.MAX_HOLD:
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
            # Gate 1: Price > SMA(200)
            if price <= self.sma_trend[-1]:
                return
            # Gate 2: Price > EMA(21)
            if price <= self.ema[-1]:
                return
            # Gate 3: EMA slope is positive AND > 2x average slope (ACCELERATION)
            if self.ema_slope[-1] <= 0:
                return
            if self.avg_slope[-1] <= 0:
                return
            if self.ema_slope[-1] < self.SLOPE_MULT * self.avg_slope[-1]:
                return
            # Gate 4: Volume confirmation
            if self.vol_ratio[-1] < self.VOL_RATIO_MIN:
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
                self.trailing_stop = price - 3.0 * atr
                self.bars_held = 0
                self.initial_risk = stop_dist

                if self.VERBOSE:
                    slope_ratio = self.ema_slope[-1] / self.avg_slope[-1] if self.avg_slope[-1] > 0 else 0
                    print(f"  BUY at {price:.2f}, slope_ratio={slope_ratio:.1f}x, "
                          f"vol={self.vol_ratio[-1]:.1f}x, stop={self.stop_price:.2f}, size={size:.3f}")


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB08_S1_SlopeAcceleration -- CFT MODE (0.05% commission, 10% DD limit)")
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

        bt = Backtest(df, SlopeAcceleration, cash=1_000_000, commission=0.0005,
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
