"""
BB20_S3_ElasticDonchianCombo
Bull Batch 20, Strategy 3: Dual entry -- ElasticReclaim + Donchian breakout.

CONCEPT: Portfolio diversification within a single strategy. Two DIFFERENT entry
signals with the SAME exit framework. ElasticReclaim catches pullback entries,
Donchian catches breakout entries. They fire on different bars = more trades
at diverse timing. Each entry uses quality-scaled risk from Record #13.
Donchian gets slightly lower base risk (1.5%) since it's a noisier signal.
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

def calc_prev_low(low):
    return pd.Series(low).shift(1)

def calc_prev_close(close):
    return pd.Series(close).shift(1)

def calc_donchian_high(high, period):
    return pd.Series(high).rolling(period).max()

def calc_prev_donchian(data):
    return pd.Series(data).shift(1)


class ElasticDonchianCombo(Strategy):
    # Elastic entry params
    EMA_PERIOD = 25
    SMA_TREND = 200
    SMA_FAST = 50
    # Donchian entry params
    DONCH_PERIOD = 20
    # Quality risk (Elastic)
    RISK_BASE = 0.019
    RISK_HIGH = 0.020
    RISK_LOW = 0.013
    QUALITY_HIGH = 1.0
    QUALITY_LOW = 0.5
    # Donchian risk (lower -- noisier signal)
    DONCH_RISK = 0.012    # FINAL: 1.2% (noisier signal = lower risk)
    # Shared exit params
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
    VERBOSE = False

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.donch_high = self.I(calc_donchian_high, self.data.High, self.DONCH_PERIOD)
        self.prev_donch = self.I(calc_prev_donchian, self.donch_high)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.prev_low = self.I(calc_prev_low, self.data.Low)
        self.prev_close = self.I(calc_prev_close, self.data.Close)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.ema[-1],
                                 self.prev_donch[-1], self.atr[-1], self.prev_low[-1],
                                 self.prev_close[-1]]):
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
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trailing_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.partial_stage = 0
        else:
            # Common gate
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return

            risk_pct = None

            # ENTRY 1: ElasticReclaim (pullback)
            elastic_signal = (self.prev_low[-1] < self.ema[-1] and
                            price > self.prev_close[-1] and
                            price > self.ema[-1])
            if elastic_signal:
                dip_depth = (self.ema[-1] - self.prev_low[-1]) / atr
                if dip_depth >= self.QUALITY_HIGH:
                    risk_pct = self.RISK_HIGH
                elif dip_depth >= self.QUALITY_LOW:
                    risk_pct = self.RISK_BASE
                else:
                    risk_pct = self.RISK_LOW

            # ENTRY 2: Donchian breakout (only if no elastic signal)
            if risk_pct is None:
                donch_signal = (price > self.prev_donch[-1])
                if donch_signal:
                    risk_pct = self.DONCH_RISK

            if risk_pct is not None:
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


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB20_S3_ElasticDonchianCombo -- dual entry (pullback + breakout)")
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
        bt = Backtest(df, ElasticDonchianCombo, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
