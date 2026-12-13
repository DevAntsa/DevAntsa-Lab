"""
BB10_S3_DualEntryPortfolio
Bull Batch 10, Strategy 3: Combine Donchian breakout + ElasticReclaim in one strategy.

CONCEPT: Two entry signals in one strategy:
  Entry A: Donchian 20-bar breakout + ATR expansion (proven BTC S=1.30)
  Entry B: EMA(15) dip-reclaim pullback (proven SOL S=1.24)

Different timing = more trades = more return.
Donchian fires on breakouts, ElasticReclaim fires on pullbacks -- almost no overlap.
Same exit architecture for both.

Risk: 1.1% each signal. Combined could see 250+ trades.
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


def calc_prev_low(low):
    s = pd.Series(low)
    return s.shift(1)


def calc_prev_close(close):
    s = pd.Series(close)
    return s.shift(1)


class DualEntryPortfolio(Strategy):
    # Shared params
    SMA_TREND = 200
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 200
    BE_THRESHOLD_R = 1.0
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0

    # Donchian entry params
    DONCHIAN_PERIOD = 20
    DONCHIAN_RISK = 0.009       # FINAL: 0.9% uniform risk (both BTC+SOL qualify)

    # ElasticReclaim entry params
    EMA_PERIOD = 15
    ELASTIC_RISK = 0.009        # FINAL: 0.9% uniform risk

    VERBOSE = False

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.atr_fast = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_slow = self.I(calc_atr_slow, self.data.High, self.data.Low, self.data.Close, 50)
        self.prev_high = self.I(calc_prev_highest_high, self.data.High, self.DONCHIAN_PERIOD)
        self.prev_low = self.I(calc_prev_low, self.data.Low)
        self.prev_close = self.I(calc_prev_close, self.data.Close)

        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.entry_type = ""

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.ema[-1], self.atr_fast[-1],
                                 self.atr_slow[-1], self.prev_high[-1],
                                 self.prev_low[-1], self.prev_close[-1]]):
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

            exit_reason = None
            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                exit_reason = "deep_loser_cut"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
                exit_reason = "mod_loser_cut"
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
                self.entry_type = ""

        else:
            # Gate 1: Price > SMA(200) -- shared
            if price <= self.sma_trend[-1]:
                return

            # Try Donchian entry first (breakout)
            donchian_signal = (high > self.prev_high[-1] and self.atr_fast[-1] > self.atr_slow[-1])

            # Try ElasticReclaim entry (pullback)
            elastic_signal = (self.prev_low[-1] < self.ema[-1] and
                            price > self.prev_close[-1] and
                            price > self.ema[-1])

            if donchian_signal:
                risk_pct = self.DONCHIAN_RISK
                entry_name = "donchian"
            elif elastic_signal:
                risk_pct = self.ELASTIC_RISK
                entry_name = "elastic"
            else:
                return

            stop_dist = self.ATR_STOP_MULT * atr
            if stop_dist <= 0:
                return

            raw_size = risk_pct / (stop_dist / price)
            size = max(0.01, min(self.POS_CAP, raw_size))

            if 0 < size < 1:
                self.buy(size=size)
                self.entry_price = price
                self.stop_price = price - stop_dist
                self.trailing_stop = price - 3.0 * atr
                self.bars_held = 0
                self.initial_risk = stop_dist
                self.entry_type = entry_name


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB10_S3_DualEntryPortfolio -- Donchian + ElasticReclaim Combined")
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

        bt = Backtest(df, DualEntryPortfolio, cash=1_000_000, commission=0.0005,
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
