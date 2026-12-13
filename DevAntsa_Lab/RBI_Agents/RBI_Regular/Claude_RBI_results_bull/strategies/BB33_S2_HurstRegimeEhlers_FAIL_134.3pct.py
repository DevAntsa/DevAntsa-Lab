"""
BB33_S2_HurstRegimeEhlers -- Rolling Hurst Exponent as Regime Gate on Ehlers IT
Bull Batch 33, Strategy 2

CONCEPT (Academic): Mandelbrot (1971) introduced the Hurst exponent (H) to
measure persistence in time series. Cont (2001) + Lillo & Farmer (2004) showed:
  - H > 0.5: Persistent (trending) -- past direction continues
  - H = 0.5: Random walk -- no prediction possible
  - H < 0.5: Anti-persistent (mean-reverting)

We use a ROLLING Hurst exponent (rescaled range method, R/S analysis) as a
REGIME GATE on top of the proven Ehlers IT crossover (BB31, WF=71% ROBUST).

Entry:
  GATE 1: Close > SMA(200) -- bull confirmation
  GATE 2: SMA(50) > SMA(200) -- trend quality
  GATE 3: Rolling Hurst(100) > 0.55 -- trending regime confirmed
  SIGNAL: Ehlers IT crossover (close crosses above IT from below)

The hypothesis: filtering entries to ONLY trending regimes (H>0.55) should
improve WF by avoiding trades in random/choppy regimes.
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

def calc_ehlers_it(close):
    """Ehlers Instantaneous Trendline. Alpha=0.035 (sharp optimum from BB31)."""
    c = pd.Series(close).values
    n = len(c)
    it = np.full(n, np.nan)
    if n < 10:
        return pd.Series(it)
    it[0] = c[0]
    it[1] = c[1]
    alpha = 0.035
    for i in range(2, n):
        if np.isnan(c[i]) or np.isnan(c[i-1]) or np.isnan(c[i-2]):
            it[i] = it[i-1] if not np.isnan(it[i-1]) else c[i]
            continue
        it[i] = ((alpha - alpha**2 / 4.0) * c[i]
                 + (alpha**2 / 2.0) * c[i-1]
                 - (alpha - 3.0 * alpha**2 / 4.0) * c[i-2]
                 + 2.0 * (1.0 - alpha) * it[i-1]
                 - (1.0 - alpha)**2 * it[i-2])
    return pd.Series(it)

def calc_rolling_hurst(close, window=100):
    """Rolling Hurst exponent using Rescaled Range (R/S) method.
    For each window, compute R/S statistic and estimate H = log(R/S) / log(n/2).
    Simplified method using sub-windows of increasing size.
    """
    c = pd.Series(close).values
    n = len(c)
    hurst = np.full(n, np.nan)

    for i in range(window, n):
        segment = c[i-window:i]
        if np.any(np.isnan(segment)):
            continue

        # Log returns for the segment
        log_ret = np.diff(np.log(segment + 1e-10))
        if len(log_ret) < 10:
            continue

        # R/S analysis with multiple sub-windows
        rs_list = []
        ns_list = []
        for sub_n in [10, 20, 30, 50]:
            if sub_n > len(log_ret):
                continue
            num_blocks = len(log_ret) // sub_n
            if num_blocks < 1:
                continue
            rs_values = []
            for b in range(num_blocks):
                block = log_ret[b * sub_n:(b + 1) * sub_n]
                mean_b = np.mean(block)
                deviations = np.cumsum(block - mean_b)
                R = np.max(deviations) - np.min(deviations)
                S = np.std(block, ddof=1)
                if S > 1e-10:
                    rs_values.append(R / S)
            if rs_values:
                rs_list.append(np.log(np.mean(rs_values)))
                ns_list.append(np.log(sub_n))

        if len(rs_list) >= 2:
            # Linear regression of log(R/S) on log(n) -> slope = H
            x = np.array(ns_list)
            y = np.array(rs_list)
            slope = np.polyfit(x, y, 1)[0]
            hurst[i] = np.clip(slope, 0.0, 1.0)

    return pd.Series(hurst)

def calc_prev(data):
    return pd.Series(data).shift(1)


class HurstRegimeEhlers(Strategy):
    # --- Entry ---
    SMA_TREND = 200
    SMA_FAST = 50
    HURST_WINDOW = 100
    HURST_THRESHOLD = 0.55  # H > 0.55 = trending regime
    # --- Position sizing ---
    ATR_STOP_MULT = 3.2     # wider stop (proven for Ehlers IT)
    ATR_PERIOD = 14
    POS_CAP = 0.7
    RISK_PCT = 0.020
    # --- Exit: trail (Ehlers IT optimized from BB31) ---
    TRAIL_HIGH_R = 3.0
    TRAIL_HIGH_MULT = 1.5
    TRAIL_MID_R = 1.5
    TRAIL_MID_MULT = 2.0
    TRAIL_LOW_MULT = 2.5
    # --- Exit: partials ---
    STAGE1_R = 1.0
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.0
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.0
    STAGE3_PORTION = 0.35
    # --- Exit: risk management ---
    BE_THRESHOLD_R = 1.5
    MAX_HOLD = 100
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    VERBOSE = True

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.it_line = self.I(calc_ehlers_it, self.data.Close)
        self.hurst = self.I(calc_rolling_hurst, self.data.Close, self.HURST_WINDOW)
        self.prev_close = self.I(calc_prev, self.data.Close)
        self.prev_it = self.I(calc_prev, self.it_line)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.atr[-1],
                                 self.it_line[-1], self.hurst[-1],
                                 self.prev_close[-1], self.prev_it[-1]]):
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
            # Partial profit cascade
            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3
            # Tiered trailing stop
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
            # Exit conditions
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
                    print(f"EXIT {exit_reason} @ {price:.2f} R={r_mult:.2f} bars={self.bars_held}")
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trailing_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.partial_stage = 0
        else:
            # Entry gates
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return
            # Hurst regime gate: only trade in trending regimes
            if self.hurst[-1] < self.HURST_THRESHOLD:
                return
            # Ehlers IT crossover
            if self.prev_close[-1] < self.prev_it[-1] and price > self.it_line[-1]:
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
                    if self.VERBOSE:
                        print(f"BUY @ {price:.2f} Hurst={self.hurst[-1]:.3f} size={size:.3f}")


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB33_S2_HurstRegimeEhlers -- Rolling Hurst Regime Gate + Ehlers IT")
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
        bt = Backtest(df, HurstRegimeEhlers, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(VERBOSE=False)
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        exp = stats['Expectancy [%]']
        print(f"  Return: {ret:.2f}%")
        print(f"  Sharpe: {sharpe:.4f}" if sharpe == sharpe else "  Sharpe: NaN")
        print(f"  Max DD: {dd:.2f}%")
        print(f"  Trades: {trades}")
        print(f"  Win Rate: {wr:.1f}%" if wr == wr else "  Win Rate: NaN")
        print(f"  Expectancy: {exp:.2f}%" if exp == exp else "  Expectancy: NaN")
        # Yearly P&L
        equity = stats['_equity_curve']['Equity']
        yearly = equity.resample('YE').last().pct_change() * 100
        print(f"  Yearly P&L:")
        for year, year_ret in yearly.items():
            if year_ret == year_ret:
                print(f"    {year.year}: {year_ret:+.1f}%")
        # SMA200 benchmark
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
        # Composite score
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
