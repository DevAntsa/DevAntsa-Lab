"""
BB21_S1_ElasticATRRegime
Bull Batch 21, Strategy 1: ATR percentile regime-adaptive parameters.

CONCEPT: Markets alternate between high and low volatility regimes.
High vol: wider stops/trails, lower risk (bigger moves = more DD risk)
Low vol: can afford tighter trails, slightly higher risk (calmer markets)
Use ATR percentile (rolling 100-bar window) to classify regime.
This mirrors B5's ATR percentile filter but applies it to PARAMETERS not entry.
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

def calc_atr_percentile(high, low, close, atr_period=14, pctile_window=100):
    """Rolling percentile rank of current ATR within recent history"""
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period).mean()
    return atr.rolling(pctile_window).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False)

def calc_prev_low(low):
    return pd.Series(low).shift(1)

def calc_prev_close(close):
    return pd.Series(close).shift(1)


class ElasticATRRegime(Strategy):
    EMA_PERIOD = 25
    SMA_TREND = 200
    SMA_FAST = 50
    # Base risk params (from Record #13)
    RISK_BASE = 0.019
    RISK_HIGH_QUAL = 0.020
    RISK_LOW_QUAL = 0.013
    QUALITY_HIGH = 1.0
    QUALITY_LOW = 0.5
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 200
    BE_THRESHOLD_R = 1.0
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    # Standard trail params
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
    # Regime thresholds
    HIGH_VOL_PCTILE = 70   # Above this = high vol regime
    LOW_VOL_PCTILE = 30    # Below this = low vol regime
    # Regime adjustments
    HIGH_VOL_RISK_MULT = 0.85    # Reduce risk in high vol
    LOW_VOL_RISK_MULT = 1.15     # Increase risk in low vol
    HIGH_VOL_TRAIL_MULT = 1.15   # Wider trail in high vol
    LOW_VOL_TRAIL_MULT = 0.90    # Tighter trail in low vol
    VERBOSE = False

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pctile = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close,
                                  self.ATR_PERIOD, 100)
        self.prev_low = self.I(calc_prev_low, self.data.Low)
        self.prev_close = self.I(calc_prev_close, self.data.Close)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0
        self.regime_trail_mult = 1.0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.ema[-1],
                                 self.atr[-1], self.atr_pctile[-1],
                                 self.prev_low[-1], self.prev_close[-1]]):
            return
        price = self.data.Close[-1]
        atr = self.atr[-1]
        if atr <= 0:
            return
        atr_pct = self.atr_pctile[-1]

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
            # Regime-adjusted trail
            tm = self.regime_trail_mult
            if r_mult >= self.TRAIL_HIGH_R:
                trail_dist = self.TRAIL_HIGH_MULT * tm * atr
            elif r_mult >= self.TRAIL_MID_R:
                trail_dist = self.TRAIL_MID_MULT * tm * atr
            else:
                trail_dist = self.TRAIL_LOW_MULT * tm * atr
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
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trailing_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.partial_stage = 0
                self.regime_trail_mult = 1.0
        else:
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return
            if self.prev_low[-1] >= self.ema[-1]:
                return
            if price <= self.prev_close[-1]:
                return
            if price <= self.ema[-1]:
                return
            # Quality-scaled base risk
            dip_depth = (self.ema[-1] - self.prev_low[-1]) / atr
            if dip_depth >= self.QUALITY_HIGH:
                base_risk = self.RISK_HIGH_QUAL
            elif dip_depth >= self.QUALITY_LOW:
                base_risk = self.RISK_BASE
            else:
                base_risk = self.RISK_LOW_QUAL
            # Regime adjustment
            if atr_pct >= self.HIGH_VOL_PCTILE:
                risk_pct = base_risk * self.HIGH_VOL_RISK_MULT
                self.regime_trail_mult = self.HIGH_VOL_TRAIL_MULT
            elif atr_pct <= self.LOW_VOL_PCTILE:
                risk_pct = base_risk * self.LOW_VOL_RISK_MULT
                self.regime_trail_mult = self.LOW_VOL_TRAIL_MULT
            else:
                risk_pct = base_risk
                self.regime_trail_mult = 1.0
            stop_dist = self.ATR_STOP_MULT * atr
            if stop_dist <= 0:
                return
            raw_size = risk_pct / (stop_dist / price)
            size = max(0.01, min(self.POS_CAP, raw_size))
            if 0 < size < 1:
                self.buy(size=size)
                self.entry_price = price
                self.stop_price = price - stop_dist
                self.trailing_stop = price - self.TRAIL_LOW_MULT * self.regime_trail_mult * atr
                self.bars_held = 0
                self.initial_risk = stop_dist
                self.partial_stage = 0


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB21_S1_ElasticATRRegime -- ATR percentile regime-adaptive params")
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
        bt = Backtest(df, ElasticATRRegime, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
        equity = stats['_equity_curve']['Equity']
        yearly = equity.resample('YE').last().pct_change() * 100
        print(f"  Yearly P&L:")
        for year, year_ret in yearly.items():
            if year_ret == year_ret:
                print(f"    {year.year}: {year_ret:+.1f}%")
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
