"""
BB11_S2_StochasticReclaim
Bull Batch 11, Strategy 2: Stochastic %K dip below 20, reclaim above 30 entry.

CONCEPT: Instead of EMA dip-reclaim, use Stochastic oscillator for clearer
oversold/overbought levels. Stochastic %K(14) dips below 20 (oversold) then
recovers above 30 (reclaiming). This should give higher WR because Stochastic
has well-defined reversal zones.

SMA(200) gate + SMA(50) > SMA(200) trend confirmation.
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy


def calc_sma(data, period):
    s = pd.Series(data)
    return s.rolling(period).mean()


def calc_atr(high, low, close, period=14):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def calc_stoch_k(high, low, close, period=14):
    """Stochastic %K."""
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    hh = h.rolling(period).max()
    ll = l.rolling(period).min()
    denom = hh - ll
    denom = denom.replace(0, 1e-10)
    return ((c - ll) / denom) * 100


def calc_stoch_k_prev(high, low, close, period=14):
    """Previous bar's Stochastic %K."""
    k = calc_stoch_k(high, low, close, period)
    return k.shift(1)


def calc_stoch_k_min3(high, low, close, period=14):
    """Minimum %K over last 3 bars."""
    k = calc_stoch_k(high, low, close, period)
    return k.rolling(3).min()


class StochasticReclaim(Strategy):
    STOCH_PERIOD = 14
    STOCH_OVERSOLD = 30        # iter1: relax 20->30 for more trades
    STOCH_RECLAIM = 40         # iter1: relax 30->40
    SMA_TREND = 200
    SMA_FAST = 50
    RISK_PCT = 0.012           # iter2: 1.1%->1.2% (SOL DD=-8.98% has 1% buffer)
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 200
    BE_THRESHOLD_R = 1.0
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    VERBOSE = False

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.stoch_k = self.I(calc_stoch_k, self.data.High, self.data.Low, self.data.Close, self.STOCH_PERIOD)
        self.stoch_k_min3 = self.I(calc_stoch_k_min3, self.data.High, self.data.Low, self.data.Close, self.STOCH_PERIOD)

        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.atr[-1],
                                 self.stoch_k[-1], self.stoch_k_min3[-1]]):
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
        else:
            # Gate 1: Price > SMA(200)
            if price <= self.sma_trend[-1]:
                return
            # Gate 2: SMA(50) > SMA(200) -- uptrend confirmed
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return
            # Gate 3: Stochastic %K dipped below oversold recently (last 3 bars)
            if self.stoch_k_min3[-1] >= self.STOCH_OVERSOLD:
                return
            # Gate 4: Stochastic %K has recovered above reclaim level
            if self.stoch_k[-1] <= self.STOCH_RECLAIM:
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


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB11_S2_StochasticReclaim -- Stoch %K dip-reclaim entry")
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

        bt = Backtest(df, StochasticReclaim, cash=1_000_000, commission=0.0005,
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
