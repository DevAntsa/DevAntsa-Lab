"""
BB01_S3_PullbackBuy
Bull Batch 1, Strategy 3: Buy pullbacks to EMA(21) in stacked EMA uptrend.
Entry: Price pulls back near EMA(21), EMA(21)>EMA(50)>SMA(200) (stacked uptrend),
       RSI(14) was < 45 within last 3 bars (confirms dip).
Exit: Same common framework -- ATR trailing stop, break-even, max hold.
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


def RSI(data, period=14):
    s = pd.Series(data)
    delta = s.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(alpha=1.0/period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1.0/period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100.0 - (100.0 / (1.0 + rs))


def calc_atr(high, low, close, period=14):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def calc_rsi_min3(data, period=14):
    """Minimum RSI over the last 3 bars."""
    rsi = RSI(data, period)
    return rsi.rolling(3).min()


class PullbackBuy(Strategy):
    EMA_FAST = 21
    EMA_MED = 50
    SMA_TREND = 200
    RSI_PERIOD = 14
    RSI_DIP_THRESHOLD = 45
    PULLBACK_LOOKBACK = 5  # Look for low below EMA(21) in last N bars
    RISK_PCT = 0.015
    ATR_STOP_MULT = 1.3
    TRAIL_START_MULT = 2.0
    TRAIL_END_MULT = 1.0
    TRAIL_DECAY_BARS = 20
    BE_THRESHOLD_R = 0.8
    MAX_HOLD = 50
    POS_CAP = 0.5
    VERBOSE = True

    def init(self):
        self.ema_fast = self.I(calc_ema, self.data.Close, self.EMA_FAST)
        self.ema_med = self.I(calc_ema, self.data.Close, self.EMA_MED)
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.rsi_min3 = self.I(calc_rsi_min3, self.data.Close, self.RSI_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)

        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0

    def next(self):
        # NaN guard
        if any(v != v for v in [self.ema_fast[-1], self.ema_med[-1],
                                 self.sma_trend[-1], self.rsi[-1],
                                 self.rsi_min3[-1], self.atr[-1]]):
            return

        price = self.data.Close[-1]
        atr = self.atr[-1]

        if atr <= 0:
            return

        # === POSITION MANAGEMENT ===
        if self.position:
            self.bars_held += 1

            if self.initial_risk > 0:
                r_mult = (price - self.entry_price) / self.initial_risk
            else:
                r_mult = 0

            # Break-even
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price

            # Trailing stop with decay
            decay_pct = min(self.bars_held / self.TRAIL_DECAY_BARS, 1.0)
            trail_mult = self.TRAIL_START_MULT - (self.TRAIL_START_MULT - self.TRAIL_END_MULT) * decay_pct
            new_trail = price - trail_mult * atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            effective_stop = max(self.stop_price, self.trailing_stop)

            exit_reason = None
            if price <= effective_stop:
                exit_reason = "stop"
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

        # === ENTRY ===
        else:
            # Gate 1: Price above SMA(200)
            if price <= self.sma_trend[-1]:
                return

            # Gate 2: Stacked EMAs (uptrend confirmation)
            if not (self.ema_fast[-1] > self.ema_med[-1] > self.sma_trend[-1]):
                return

            # Signal: Low dipped below EMA(21) within last PULLBACK_LOOKBACK bars
            # AND current close is back above EMA(21) -- V-shaped recovery
            dipped = False
            lookback = min(self.PULLBACK_LOOKBACK, len(self.data.Low))
            for i in range(1, lookback + 1):
                if self.data.Low[-i] < self.ema_fast[-i]:
                    dipped = True
                    break
            if not dipped:
                return

            # Current close must be above EMA(21) (recovered from dip)
            if price <= self.ema_fast[-1]:
                return

            # Confirm: RSI dipped below threshold within last 3 bars
            if self.rsi_min3[-1] > self.RSI_DIP_THRESHOLD:
                return

            # Confirm2: RSI now recovering (current RSI > RSI dip threshold)
            if self.rsi[-1] <= self.RSI_DIP_THRESHOLD:
                return  # Still in the dip, wait for recovery

            # Position sizing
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
                    print(f"  BUY at {price:.2f}, ema21={self.ema_fast[-1]:.2f}, "
                          f"rsi={self.rsi[-1]:.1f}, rsi_min3={self.rsi_min3[-1]:.1f}, "
                          f"size={size:.3f}")


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB01_S3_PullbackBuy")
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

        bt = Backtest(df, PullbackBuy, cash=1_000_000, commission=0.001,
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
        sharpe_str = f"{sharpe:.4f}" if sharpe == sharpe else "NaN"
        print(f"  Sharpe: {sharpe_str}")
        print(f"  Max DD: {dd:.2f}%")
        print(f"  Trades: {trades}")
        wr_str = f"{wr:.1f}%" if wr == wr else "NaN"
        print(f"  Win Rate: {wr_str}")
        exp_str = f"{exp:.2f}%" if exp == exp else "NaN"
        print(f"  Expectancy: {exp_str}")

        # Yearly P&L
        equity = stats['_equity_curve']['Equity']
        yearly = equity.resample('YE').last().pct_change() * 100
        print(f"  Yearly P&L:")
        for year, year_ret in yearly.items():
            if year_ret == year_ret:
                print(f"    {year.year}: {year_ret:+.1f}%")

        # SMA200 benchmark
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

        # Composite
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
