"""
BB26_S1_FRAMAGranularExit
Bull Batch 26, Strategy 1: FRAMA(60) entry + granular exit innovations from sideways pipeline.

CONCEPT: Same FRAMA crossover entry as B25_S2 (S=1.55 baseline) but with proven exit
improvements from the sideways pipeline (B12-B17 drove Sharpe from 1.42 to 1.83):
- Break-even at 0.8R (vs 1.0R) -- proven optimal in sideways
- Granular loser cut: deep loser R<-0.8 at bar 7 (vs bar 8), mod loser R<=0 at bar 18 (vs bar 20)
- Time-decay trailing: trail multiplier shrinks as bars_held increases (locks profits on aging trades)

Entry: Close crosses above FRAMA from below + FRAMA slope positive + Close > SMA200 + SMA50 > SMA200
Exit: Enhanced exit framework with granular loser cuts + time-decay trail + 0.8R BE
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

def calc_frama(close, period=60, fc=4, sc=300):
    """Fractal Adaptive Moving Average."""
    c = pd.Series(close, dtype=float)
    n = period
    half = n // 2
    frama = c.copy() * np.nan

    for i in range(n - 1, len(c)):
        high1 = c.iloc[i - n + 1:i - half + 1].max()
        low1 = c.iloc[i - n + 1:i - half + 1].min()
        high2 = c.iloc[i - half + 1:i + 1].max()
        low2 = c.iloc[i - half + 1:i + 1].min()
        high_all = c.iloc[i - n + 1:i + 1].max()
        low_all = c.iloc[i - n + 1:i + 1].min()

        n1 = (high1 - low1) / half if half > 0 else 0
        n2 = (high2 - low2) / half if half > 0 else 0
        n3 = (high_all - low_all) / n if n > 0 else 0

        if n1 > 0 and n2 > 0 and n3 > 0 and (n1 + n2) > 0:
            d = (np.log(n1 + n2) - np.log(n3)) / np.log(2)
        else:
            d = 1.0

        d = max(1.0, min(2.0, d))
        alpha = np.exp(-4.6 * (d - 1))
        alpha_fast = 2.0 / (fc + 1)
        alpha_slow = 2.0 / (sc + 1)
        alpha = max(alpha_slow, min(alpha_fast, alpha))

        if i == n - 1 or np.isnan(frama.iloc[i - 1]):
            frama.iloc[i] = c.iloc[i]
        else:
            frama.iloc[i] = alpha * c.iloc[i] + (1 - alpha) * frama.iloc[i - 1]

    return frama

def calc_frama_slope(data):
    return pd.Series(data).diff()

def calc_prev(data):
    return pd.Series(data).shift(1)


class FRAMAGranularExit(Strategy):
    # FRAMA params
    FRAMA_PERIOD = 60
    FRAMA_FC = 4
    FRAMA_SC = 300
    # Trend gates
    SMA_TREND = 200
    SMA_FAST = 50
    # Risk / sizing
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    RISK_PCT = 0.015
    # Exit: granular loser cuts (from sideways B17)
    DEEP_LOSER_BAR = 7
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 18
    MOD_LOSER_R = 0.0
    MAX_HOLD = 200
    # Exit: break-even at 0.8R (from sideways proven optimal)
    BE_THRESHOLD_R = 0.8
    # Exit: time-decay trail -- trail multiplier shrinks as trade ages
    # Base trail mults (same as B25 baseline)
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0
    # Time-decay: reduce trail mult by DECAY_PER_BAR for each bar held (floor at DECAY_FLOOR)
    TRAIL_DECAY_PER_BAR = 0.0
    TRAIL_DECAY_FLOOR = 1.5
    # Partial cascade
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
        self.frama = self.I(calc_frama, self.data.Close, self.FRAMA_PERIOD, self.FRAMA_FC, self.FRAMA_SC)
        self.frama_slope = self.I(calc_frama_slope, self.frama)
        self.prev_close = self.I(calc_prev, self.data.Close)
        self.prev_frama = self.I(calc_prev, self.frama)
        # Trade state
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.atr[-1],
                                 self.frama[-1], self.frama_slope[-1],
                                 self.prev_close[-1], self.prev_frama[-1]]):
            return
        price = self.data.Close[-1]
        atr = self.atr[-1]
        if atr <= 0:
            return

        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
            # Break-even at 0.8R
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            # Partial cascade
            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3
            # Time-decay adaptive trail
            if r_mult >= self.TRAIL_HIGH_R:
                base_mult = self.TRAIL_HIGH_MULT
            elif r_mult >= self.TRAIL_MID_R:
                base_mult = self.TRAIL_MID_MULT
            else:
                base_mult = self.TRAIL_LOW_MULT
            # Decay: reduce trail mult as trade ages
            decay = self.TRAIL_DECAY_PER_BAR * self.bars_held
            trail_mult = max(self.TRAIL_DECAY_FLOOR, base_mult - decay)
            trail_dist = trail_mult * atr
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
            # FRAMA crossover
            frama_cross = (self.prev_close[-1] <= self.prev_frama[-1] and
                          price > self.frama[-1])
            frama_rising = self.frama_slope[-1] > 0
            if not (frama_cross and frama_rising):
                return
            # Execute entry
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
                    print(f"  ENTRY FRAMA | price={price:.2f} | frama={self.frama[-1]:.2f}")


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB26_S1_FRAMAGranularExit -- FRAMA + granular exit innovations")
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
        bt = Backtest(df, FRAMAGranularExit, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
