"""
BB35_S3_EhlersBESweep (Cat A #1 - Profit Retention)
Base: BB31_S2_EhlersInstantTrend (SOL 4h, S=1.62, +250.9%).
Innovation: post-BE trail tightening. Once break-even activates (r_mult >= 1.0R),
switch trail multiplier from the baseline adaptive schedule to a tighter fixed
value. Sweeps 6 POST_BE_MULT values to find the profit-retention sweet spot.

Rationale: BE lock preserves capital but the post-BE trail stays wide (3x ATR),
letting winners retrace a long way before triggering. A tighter post-BE trail
should lock more of the unrealized gain without cutting trends too short.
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

def calc_prev(data):
    return pd.Series(data).shift(1)


class EhlersBETightened(Strategy):
    EHLERS_ALPHA = 0.07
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
    RISK_PCT = 0.020
    # NEW: post-BE trail tightening. Once stop moves to BE, override all trail
    # multipliers with this tighter value.
    POST_BE_MULT = 2.0
    VERBOSE = False

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.it_line = self.I(calc_ehlers_it, self.data.Close)
        self.prev_close = self.I(calc_prev, self.data.Close)
        self.prev_it = self.I(calc_prev, self.it_line)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0
        self.be_active = False

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.atr[-1],
                                 self.it_line[-1], self.prev_close[-1], self.prev_it[-1]]):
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
                self.be_active = True

            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3

            # NEW: post-BE tightening overrides default adaptive trail
            if self.be_active:
                trail_dist = self.POST_BE_MULT * atr
            elif r_mult >= self.TRAIL_HIGH_R:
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
                self.be_active = False
        else:
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return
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
                    self.be_active = False


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    print("BB35_S3: EhlersBESweep -- post-BE trail tightening sweep")
    print("=" * 70)

    # Sweep post-BE trail multiplier
    sweep_values = [0.8, 1.0, 1.3, 1.5, 1.8, 2.0, 2.5, 3.0]  # 3.0 == baseline (no tighten)
    assets = ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']

    results = []
    for mult in sweep_values:
        EhlersBETightened.POST_BE_MULT = mult
        print(f"\n{'='*50}")
        print(f"  POST_BE_MULT = {mult}")
        print(f"{'='*50}")
        for fname in assets:
            fpath = os.path.join(DATA_DIR, fname)
            df = pd.read_csv(fpath).rename(columns={'datetime': 'Date'})
            df['Date'] = pd.to_datetime(df['Date'])
            df = df.set_index('Date')
            asset = fname.replace('.csv', '')
            bt = Backtest(df, EhlersBETightened, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run()
            ret = stats['Return [%]']
            sharpe = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
            print(f"  {asset}: Ret={ret:+.1f}%, S={sharpe:.3f}, DD={dd:.1f}%, T={trades}, WR={wr:.1f}%")
            results.append({'mult': mult, 'asset': asset, 'return': ret, 'sharpe': sharpe,
                           'dd': dd, 'trades': trades, 'wr': wr})

    print("\n\n=== SOL SWEEP SUMMARY ===")
    print(f"{'POST_BE_MULT':<13} {'Return':<10} {'Sharpe':<8} {'DD':<8} {'Trades':<8} {'WR':<6}")
    for r in results:
        if r['asset'] == 'SOL-USD-4h':
            print(f"{r['mult']:<13.1f} {r['return']:+.1f}%{'':<3} {r['sharpe']:.3f}  "
                  f"{r['dd']:.1f}%   {r['trades']:<8} {r['wr']:.1f}%")
