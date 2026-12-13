"""
BB26_S3_FRAMATRIXPortfolio
Bull Batch 26, Strategy 3: Multi-signal tiered portfolio with FRAMA + TRIX + Heikin-Ashi.

CONCEPT: The sideways pipeline proved multi-signal portfolios set records (CB24_S2 CCI+WR+ROC).
Apply same approach to bull entries:
- FRAMA(60) crossover as primary at 1.5% risk
- TRIX(15) signal-line crossover as secondary at 0.8% risk
- Heikin-Ashi color flip as tertiary at 0.5% risk
All signals fire on DIFFERENT bars -> more trades, equity curve smoothing.
Shared exit framework with granular loser cuts and 0.8R break-even.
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

def calc_trix(close, period=15):
    """Triple-smoothed EMA rate-of-change."""
    c = pd.Series(close)
    ema1 = c.ewm(span=period, adjust=False).mean()
    ema2 = ema1.ewm(span=period, adjust=False).mean()
    ema3 = ema2.ewm(span=period, adjust=False).mean()
    trix = ema3.pct_change() * 100
    return trix

def calc_trix_signal(close, trix_period=15, signal_period=9):
    """Signal line = SMA of TRIX."""
    trix = calc_trix(close, trix_period)
    return trix.rolling(signal_period).mean()

def calc_ha_color(open_arr, high_arr, low_arr, close_arr, smooth_period=4):
    """Compute smoothed Heikin-Ashi color. 1=green, -1=red, 0=doji."""
    o = pd.Series(open_arr, dtype=float)
    h = pd.Series(high_arr, dtype=float)
    l = pd.Series(low_arr, dtype=float)
    c = pd.Series(close_arr, dtype=float)
    ha_close = (o + h + l + c) / 4.0
    ha_open = pd.Series(np.nan, index=o.index, dtype=float)
    ha_open.iloc[0] = (o.iloc[0] + c.iloc[0]) / 2.0
    for i in range(1, len(o)):
        ha_open.iloc[i] = (ha_open.iloc[i-1] + ha_close.iloc[i-1]) / 2.0
    ha_close_smooth = ha_close.ewm(span=smooth_period, adjust=False).mean()
    ha_open_smooth = ha_open.ewm(span=smooth_period, adjust=False).mean()
    color = pd.Series(0, index=o.index, dtype=float)
    color[ha_close_smooth > ha_open_smooth] = 1.0
    color[ha_close_smooth < ha_open_smooth] = -1.0
    return color

def calc_adx(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    plus_dm = h.diff()
    minus_dm = -l.diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr_s = tr.ewm(alpha=1/period, min_periods=period).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr_s.replace(0, 1e-10))
    minus_di = 100 * (minus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr_s.replace(0, 1e-10))
    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, 1e-10))
    return dx.ewm(alpha=1/period, min_periods=period).mean()

def calc_prev(data):
    return pd.Series(data).shift(1)


class FRAMATRIXPortfolio(Strategy):
    # FRAMA params
    FRAMA_PERIOD = 60
    FRAMA_FC = 4
    FRAMA_SC = 300
    # TRIX params
    TRIX_PERIOD = 15
    TRIX_SIGNAL = 9
    # HA params
    HA_SMOOTH = 4
    ADX_FLOOR = 15
    ADX_PERIOD = 14
    # Trend gates
    SMA_TREND = 200
    SMA_FAST = 50
    # Risk: tiered by signal
    FRAMA_RISK = 0.015
    TRIX_RISK = 0.010
    HA_RISK = 0.000
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    # Exit: granular (from sideways)
    DEEP_LOSER_BAR = 7
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 18
    MOD_LOSER_R = 0.0
    MAX_HOLD = 200
    BE_THRESHOLD_R = 0.8
    # Trail
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0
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
        # FRAMA indicators
        self.frama = self.I(calc_frama, self.data.Close, self.FRAMA_PERIOD, self.FRAMA_FC, self.FRAMA_SC)
        self.frama_slope = self.I(calc_frama_slope, self.frama)
        self.prev_close = self.I(calc_prev, self.data.Close)
        self.prev_frama = self.I(calc_prev, self.frama)
        # TRIX indicators
        self.trix = self.I(calc_trix, self.data.Close, self.TRIX_PERIOD)
        self.trix_signal = self.I(calc_trix_signal, self.data.Close, self.TRIX_PERIOD, self.TRIX_SIGNAL)
        self.prev_trix = self.I(calc_prev, self.trix)
        self.prev_trix_signal = self.I(calc_prev, self.trix_signal)
        # HA indicators
        self.ha_color = self.I(calc_ha_color, self.data.Open, self.data.High,
                               self.data.Low, self.data.Close, self.HA_SMOOTH)
        self.prev_ha_color = self.I(calc_prev, self.ha_color)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, self.ADX_PERIOD)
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
                                 self.prev_close[-1], self.prev_frama[-1],
                                 self.trix[-1], self.trix_signal[-1],
                                 self.prev_trix[-1], self.prev_trix_signal[-1],
                                 self.ha_color[-1], self.prev_ha_color[-1],
                                 self.adx[-1]]):
            return
        price = self.data.Close[-1]
        atr = self.atr[-1]
        if atr <= 0:
            return

        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3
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
            # Common trend gate
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return

            # Check signals in priority order: FRAMA > TRIX > HA
            signal = None
            risk_pct = 0.0

            # Signal 1: FRAMA crossover (primary)
            frama_cross = (self.prev_close[-1] <= self.prev_frama[-1] and
                          price > self.frama[-1])
            frama_rising = self.frama_slope[-1] > 0
            if frama_cross and frama_rising:
                signal = "FRAMA"
                risk_pct = self.FRAMA_RISK

            # Signal 2: TRIX crossover (secondary, only if FRAMA didn't fire)
            if signal is None:
                trix_cross = (self.prev_trix[-1] <= self.prev_trix_signal[-1] and
                             self.trix[-1] > self.trix_signal[-1])
                if trix_cross:
                    signal = "TRIX"
                    risk_pct = self.TRIX_RISK

            # Signal 3: HA color flip (tertiary, only if neither above fired)
            if signal is None:
                ha_flip = (self.prev_ha_color[-1] <= 0 and self.ha_color[-1] > 0)
                if ha_flip and self.adx[-1] >= self.ADX_FLOOR:
                    signal = "HA"
                    risk_pct = self.HA_RISK

            if signal is None:
                return

            # Execute entry
            stop_dist = self.ATR_STOP_MULT * atr
            if stop_dist <= 0:
                return
            raw_size = risk_pct / (stop_dist / price)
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
                    print(f"  ENTRY {signal} | price={price:.2f} | risk={risk_pct*100:.1f}%")


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB26_S3_FRAMATRIXPortfolio -- FRAMA+TRIX+HA multi-signal portfolio")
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
        bt = Backtest(df, FRAMATRIXPortfolio, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
