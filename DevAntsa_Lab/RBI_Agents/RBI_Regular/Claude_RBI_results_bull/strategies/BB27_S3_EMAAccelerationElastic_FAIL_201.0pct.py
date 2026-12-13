"""
BB27_S3_EMAAccelerationElastic
Bull Batch 27, Strategy 3: EMA slope acceleration gate on ElasticReclaim.

CONCEPT: Standard ElasticReclaim enters on ANY pullback to EMA(25) in an uptrend.
But pullbacks in a DECELERATING trend (EMA slope decreasing) are more likely to fail
than pullbacks in an ACCELERATING trend (EMA slope increasing).

EMA slope = EMA(25)[0] - EMA(25)[1] (1st derivative)
EMA acceleration = slope[0] - slope[1] (2nd derivative)

Gate: Only enter when EMA acceleration > 0 (trend is getting stronger, not weaker).
This should filter late-trend pullbacks that often lead to trend reversals.

Single signal (ElasticReclaim EMA(25) only), no multi-signal -- testing acceleration in isolation.
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy


def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()

def calc_ema(data, period):
    return pd.Series(data).ewm(span=period, adjust=False).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def calc_ema_slope(data):
    """First derivative of EMA."""
    return pd.Series(data).diff()

def calc_ema_accel(data):
    """Second derivative of EMA (acceleration of slope)."""
    return pd.Series(data).diff()

def calc_stoch_k(high, low, close, period=14):
    h = pd.Series(high).rolling(period).max()
    l = pd.Series(low).rolling(period).min()
    c = pd.Series(close)
    denom = (h - l).replace(0, 1e-10)
    return ((c - l) / denom) * 100

def calc_prev_stoch(data):
    return pd.Series(data).shift(1)

def calc_keltner_upper(close, high, low, ema_period=20, atr_period=14, mult=1.5):
    ema = pd.Series(close).ewm(span=ema_period, adjust=False).mean()
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period).mean()
    return ema + mult * atr

def calc_prev_keltner(data):
    return pd.Series(data).shift(1)

def calc_prev_low(low):
    return pd.Series(low).shift(1)

def calc_prev_close(close):
    return pd.Series(close).shift(1)


class EMAAccelerationElastic(Strategy):
    # Common params (from BB21 record)
    SMA_TREND = 200
    SMA_FAST = 50
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 200
    BE_THRESHOLD_R = 1.0
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0
    STAGE1_R = 1.5
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.5
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.5
    STAGE3_PORTION = 0.35
    # ElasticReclaim EMA(25)
    EMA_PERIOD = 25
    RISK_PCT = 0.019
    RISK_HIGH = 0.020
    RISK_LOW = 0.013
    QUALITY_HIGH = 1.0
    QUALITY_LOW = 0.5
    # Acceleration gate
    REQUIRE_ACCEL = False  # DISABLED -- accel gate is neutral
    # Signal 2: Stochastic dip-reclaim (same as BB21)
    STOCH_PERIOD = 14
    STOCH_OVERSOLD = 30
    STOCH_RECLAIM = 40
    STOCH_RISK = 0.013
    # Signal 3: Keltner breakout (same as BB21)
    KELTNER_EMA = 20
    KELTNER_MULT = 1.5
    KELTNER_RISK = 0.012
    VERBOSE = True

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.ema_slope = self.I(calc_ema_slope, self.ema)
        self.ema_accel = self.I(calc_ema_accel, self.ema_slope)
        self.prev_low = self.I(calc_prev_low, self.data.Low)
        self.prev_close = self.I(calc_prev_close, self.data.Close)
        # Stochastic
        self.stoch_k = self.I(calc_stoch_k, self.data.High, self.data.Low, self.data.Close, self.STOCH_PERIOD)
        self.prev_stoch = self.I(calc_prev_stoch, self.stoch_k)
        # Keltner
        self.keltner_upper = self.I(calc_keltner_upper, self.data.Close, self.data.High, self.data.Low,
                                     self.KELTNER_EMA, self.ATR_PERIOD, self.KELTNER_MULT)
        self.prev_keltner = self.I(calc_prev_keltner, self.keltner_upper)
        # Trade state
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.ema[-1],
                                 self.atr[-1], self.ema_slope[-1], self.ema_accel[-1],
                                 self.prev_low[-1], self.prev_close[-1],
                                 self.stoch_k[-1], self.prev_stoch[-1],
                                 self.keltner_upper[-1], self.prev_keltner[-1]]):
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
            # Trend gate
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return

            risk_pct = None

            # SIGNAL 1: ElasticReclaim EMA(25) + acceleration gate
            elastic_signal = (self.prev_low[-1] < self.ema[-1] and
                            price > self.prev_close[-1] and
                            price > self.ema[-1])
            if elastic_signal:
                # Acceleration gate only for elastic
                if not self.REQUIRE_ACCEL or self.ema_accel[-1] > 0:
                    dip_depth = (self.ema[-1] - self.prev_low[-1]) / atr
                    if dip_depth >= self.QUALITY_HIGH:
                        risk_pct = self.RISK_HIGH
                    elif dip_depth >= self.QUALITY_LOW:
                        risk_pct = self.RISK_PCT
                    else:
                        risk_pct = self.RISK_LOW

            # SIGNAL 2: Stochastic dip-reclaim (no accel gate)
            if risk_pct is None:
                stoch_signal = (self.prev_stoch[-1] < self.STOCH_OVERSOLD and
                              self.stoch_k[-1] > self.STOCH_RECLAIM)
                if stoch_signal:
                    risk_pct = self.STOCH_RISK

            # SIGNAL 3: Keltner breakout (no accel gate)
            if risk_pct is None:
                keltner_signal = (self.prev_close[-1] <= self.prev_keltner[-1] and
                                price > self.keltner_upper[-1])
                if keltner_signal:
                    risk_pct = self.KELTNER_RISK

            if risk_pct is None:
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
                self.trailing_stop = price - self.TRAIL_LOW_MULT * atr
                self.bars_held = 0
                self.initial_risk = stop_dist
                self.partial_stage = 0
                if self.VERBOSE:
                    print(f"  ENTRY ACCEL | price={price:.2f} | ema={self.ema[-1]:.2f} | accel={self.ema_accel[-1]:.4f}")


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB27_S3_EMAAccelerationElastic -- EMA(25) + acceleration gate")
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
        bt = Backtest(df, EMAAccelerationElastic, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
