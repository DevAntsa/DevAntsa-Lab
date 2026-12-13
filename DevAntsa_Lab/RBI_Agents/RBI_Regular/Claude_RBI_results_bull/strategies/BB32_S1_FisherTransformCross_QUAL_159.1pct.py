"""BB32_S1_FisherTransformCross - Fisher Transform crossover entry for bull trend-following.

Fisher Transform normalizes prices to Gaussian distribution, creating sharp turning points.
Entry: Fisher crosses above its signal line from below + SMA200 gate + SMA50>SMA200.
Uses standard modern exit framework (ATR stop, trail, BE, partials, loser cuts).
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


def calc_fisher_transform(high, low, period=10):
    """Ehlers Fisher Transform. Returns (fisher, signal) as a 2-column array."""
    h = pd.Series(high).values
    l = pd.Series(low).values
    n = len(h)
    hl2 = (h + l) / 2.0

    maxh = pd.Series(hl2).rolling(period, min_periods=1).max().values
    minl = pd.Series(hl2).rolling(period, min_periods=1).min().values

    value = np.zeros(n)
    fisher = np.zeros(n)

    for i in range(1, n):
        rng = maxh[i] - minl[i]
        if rng < 1e-10:
            raw = 0.0
        else:
            raw = 2.0 * ((hl2[i] - minl[i]) / rng - 0.5)
        value[i] = 0.33 * raw + 0.67 * value[i - 1]
        value[i] = max(min(value[i], 0.999), -0.999)
        fisher[i] = 0.5 * np.log((1.0 + value[i]) / (1.0 - value[i])) + 0.5 * fisher[i - 1]

    return pd.Series(fisher)


def calc_fisher_signal(fisher_series):
    return pd.Series(fisher_series).shift(1)


def calc_prev(data):
    return pd.Series(data).shift(1)


class FisherTransformCross(Strategy):
    # Entry params
    FISHER_PERIOD = 20
    SMA_TREND = 200
    SMA_FAST = 50

    # Risk params
    RISK_PCT = 0.020
    POS_CAP = 0.7
    ATR_PERIOD = 14
    ATR_STOP_MULT = 3.2

    # Exit params
    MAX_HOLD = 200
    BE_THRESHOLD_R = 1.0
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0

    # Trail params
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0

    # Partial params
    STAGE1_R = 1.5
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.5
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.5
    STAGE3_PORTION = 0.35

    VERBOSE = True

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.fisher = self.I(calc_fisher_transform, self.data.High, self.data.Low, self.FISHER_PERIOD)
        self.fisher_signal = self.I(calc_fisher_signal, self.fisher)
        self.prev_fisher = self.I(calc_prev, self.fisher)
        self.prev_signal = self.I(calc_prev, self.fisher_signal)

        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.atr[-1],
                                 self.fisher[-1], self.fisher_signal[-1],
                                 self.prev_fisher[-1], self.prev_signal[-1]]):
            return

        price = self.data.Close[-1]
        atr = self.atr[-1]
        if atr <= 0:
            return

        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0

            # Break-even
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price

            # Partial closes
            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3

            # Trailing stop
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

            # Exit logic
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
            # Gate 1: Bull trend
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return

            # Signal: Fisher crosses above signal from below
            if self.prev_fisher[-1] < self.prev_signal[-1] and self.fisher[-1] > self.fisher_signal[-1]:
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

    assets = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    assets.sort()

    for fname in assets:
        fpath = os.path.join(DATA_DIR, fname)
        df = pd.read_csv(fpath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')
        asset = fname.replace('.csv', '')

        bt = Backtest(df, FisherTransformCross, cash=1_000_000, commission=0.001, exclusive_orders=False)
        stats = bt.run(VERBOSE=False)

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio'] if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else 0
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]'] if stats['Win Rate [%]'] == stats['Win Rate [%]'] else 0
        exp = stats['Expectancy [%]'] if stats['Expectancy [%]'] == stats['Expectancy [%]'] else 0

        sn = min(max(sharpe, 0), 3.0) / 3.0
        rn = min(max(ret, 0), 200.0) / 200.0
        dn = 1.0 - min(abs(dd), 50.0) / 50.0
        wn = min(max(wr, 0), 100.0) / 100.0
        comp = (0.40 * sn + 0.30 * rn + 0.20 * dn + 0.10 * wn) * 100

        print(f"\n{'='*60}")
        print(f"ASSET: {asset}")
        print(f"  Return:     {ret:+.1f}%")
        print(f"  Sharpe:     {sharpe:.2f}")
        print(f"  Max DD:     {dd:.2f}%")
        print(f"  Trades:     {trades}")
        print(f"  Win Rate:   {wr:.1f}%")
        print(f"  Expectancy: {exp:.2f}%")
        print(f"  Composite:  {comp:.1f}")

        # Yearly P&L
        equity = stats['_equity_curve']['Equity']
        yearly = equity.resample('YE').last().pct_change() * 100
        print(f"  Yearly P&L:")
        for year, yret in yearly.items():
            if yret == yret:
                print(f"    {year.year}: {yret:+.1f}%")

        # SMA200 benchmark
        sma200_col = df['Close'].rolling(200).mean()
        benchmark_equity = 1_000_000
        in_market = False
        entry_px = 0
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

    print(f"\n{'='*60}")
    print("DONE")
