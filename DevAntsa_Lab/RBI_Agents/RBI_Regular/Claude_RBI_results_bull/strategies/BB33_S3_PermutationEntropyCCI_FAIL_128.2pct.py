"""
BB33_S3_PermutationEntropyCCI -- Permutation Entropy Quality Gate on CCI Zero-Cross
Bull Batch 33, Strategy 3

CONCEPT (Academic): Bandt & Pompe (2002) introduced Permutation Entropy (PE)
as a complexity/regularity measure for time series. PE measures the "orderliness"
of consecutive data points by counting ordinal patterns.

  PE near 1.0 = random/chaotic (no structure, hard to predict)
  PE near 0.0 = highly structured/regular (easy to predict)

Zunino et al. (2009) + Riedl et al. (2013) applied PE to financial markets:
- Low PE periods = markets show exploitable structure
- High PE periods = markets are effectively random

We use PE as a QUALITY GATE on CCI(20) zero-cross >+12 (BB30 record, comp=77.3):
Only enter when PE < threshold (market has structure that CCI can exploit).

Entry:
  GATE 1: Close > SMA(200) -- bull confirmation
  GATE 2: SMA(50) > SMA(200) -- trend quality
  GATE 3: PE(close, order=4, window=30) < 0.85 -- market shows structure
  SIGNAL: CCI(20) crosses above +12 from below

Exit: Standard bull exit framework (2.5x stop, 0.8R BE from BB30)
"""
import pandas as pd
import numpy as np
import os
from math import factorial, log
from backtesting import Backtest, Strategy


def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def calc_cci(close, high, low, period=20):
    """Commodity Channel Index."""
    tp = (pd.Series(high) + pd.Series(low) + pd.Series(close)) / 3.0
    sma_tp = tp.rolling(period).mean()
    mad = tp.rolling(period).apply(lambda x: np.mean(np.abs(x - np.mean(x))), raw=True)
    cci = (tp - sma_tp) / (0.015 * mad.clip(lower=1e-10))
    return cci

def calc_permutation_entropy(close, order=4, window=30):
    """Rolling Permutation Entropy.
    For each window of data, compute the distribution of ordinal patterns
    of length 'order' and calculate Shannon entropy of this distribution,
    normalized to [0, 1].

    PE = -sum(p_i * log(p_i)) / log(order!)
    """
    c = pd.Series(close).values
    n = len(c)
    pe = np.full(n, np.nan)
    max_entropy = log(factorial(order))
    if max_entropy == 0:
        return pd.Series(pe)

    for i in range(window + order - 1, n):
        segment = c[i - window:i + 1]
        if np.any(np.isnan(segment)):
            continue

        # Count ordinal patterns
        pattern_counts = {}
        for j in range(len(segment) - order + 1):
            sub = segment[j:j + order]
            # Get ordinal pattern (rank order)
            pattern = tuple(np.argsort(sub))
            pattern_counts[pattern] = pattern_counts.get(pattern, 0) + 1

        # Compute Shannon entropy
        total = sum(pattern_counts.values())
        if total == 0:
            continue
        entropy = 0.0
        for count in pattern_counts.values():
            p = count / total
            if p > 0:
                entropy -= p * log(p)

        # Normalize to [0, 1]
        pe[i] = entropy / max_entropy

    return pd.Series(pe)

def calc_prev(data):
    return pd.Series(data).shift(1)


class PermutationEntropyCCI(Strategy):
    # --- Entry ---
    SMA_TREND = 200
    SMA_FAST = 50
    CCI_PERIOD = 20
    CCI_THRESHOLD = 12       # cross above +12 (proven from BB30)
    PE_ORDER = 4
    PE_WINDOW = 30
    PE_THRESHOLD = 0.85       # PE < 0.85 = structured market
    # --- Position sizing ---
    ATR_STOP_MULT = 2.2       # tighter stop (proven for CCI from BB30)
    ATR_PERIOD = 14
    POS_CAP = 0.7
    RISK_PCT = 0.020
    # --- Exit: trail ---
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0
    # --- Exit: partials ---
    STAGE1_R = 1.5
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.5
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.5
    STAGE3_PORTION = 0.35
    # --- Exit: risk management ---
    BE_THRESHOLD_R = 0.8      # tighter BE (proven for CCI)
    MAX_HOLD = 150
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    VERBOSE = True

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.cci = self.I(calc_cci, self.data.Close, self.data.High, self.data.Low, self.CCI_PERIOD)
        self.pe = self.I(calc_permutation_entropy, self.data.Close, self.PE_ORDER, self.PE_WINDOW)
        self.prev_cci = self.I(calc_prev, self.cci)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.atr[-1],
                                 self.cci[-1], self.pe[-1], self.prev_cci[-1]]):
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
            # Permutation entropy gate: only trade structured markets
            if self.pe[-1] >= self.PE_THRESHOLD:
                return
            # CCI zero-cross above threshold
            if self.prev_cci[-1] < self.CCI_THRESHOLD and self.cci[-1] >= self.CCI_THRESHOLD:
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
                        print(f"BUY @ {price:.2f} CCI={self.cci[-1]:.1f} PE={self.pe[-1]:.3f} size={size:.3f}")


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB33_S3_PermutationEntropyCCI -- Permutation Entropy Gate + CCI Zero-Cross")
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
        bt = Backtest(df, PermutationEntropyCCI, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
