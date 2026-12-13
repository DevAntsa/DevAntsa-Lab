"""
BB37_S2_DonchianRangeExpansion
Bull Batch 23, Strategy 2: BTC Donchian breakout with full modern exit architecture.

CONCEPT: B8 DonchianCFT achieved BTC S=1.30 with basic exits (simple adaptive trail,
basic loser cuts, NO partials). Apply all B16-B21 innovations:
- Three-stage partial cascade (20%@1.5R, 25%@2.5R, 35%@3.5R)
- Standard adaptive trail (4R->2x, 2R->2.5x, <2R->3x)
- Patient loser cuts (R<-0.8 bar8, R<=0 bar20)
- ATR expansion filter (fast ATR > slow ATR)

Donchian 20-bar breakout is the PROVEN BTC entry (B1-B3, B8). Modern exits added
+0.35 Sharpe on SOL (1.24->1.61). Expect similar improvement on BTC.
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

def calc_atr_slow(high, low, close, period=50):
    return calc_atr(high, low, close, period)

def calc_prev_highest_high(high, period):
    return pd.Series(high).shift(1).rolling(period).max()

def calc_donchian_width(high, low, period):
    h = pd.Series(high).rolling(period).max()
    l = pd.Series(low).rolling(period).min()
    return h - l

def calc_donchian_width_avg(high, low, period, avg_period):
    width = calc_donchian_width(high, low, period)
    return width.rolling(avg_period).mean()


class DonchianRangeExpansion(Strategy):
    DONCHIAN_PERIOD = 20
    SMA_TREND = 200
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 200
    BE_THRESHOLD_R = 1.0
    # Patient loser cuts
    DEEP_LOSER_BAR = 6          # iter2: faster deep loser cut
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    # Adaptive trail
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0
    # Three-stage partial cascade
    STAGE1_R = 1.5
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.5
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.5
    STAGE3_PORTION = 0.35
    # Risk
    RISK_PCT = 0.011
    # NEW: post-BE trail tightening (from B35_S3 finding — 2.0x plateau for trend)
    POST_BE_MULT = 2.0
    # NEW: channel-width expansion gate. Current donchian width must exceed
    # WIDTH_THRESH * its own N-bar average to confirm real breakout momentum.
    WIDTH_AVG_PERIOD = 50
    WIDTH_THRESH = 1.00
    VERBOSE = False

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.atr_fast = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_slow = self.I(calc_atr_slow, self.data.High, self.data.Low, self.data.Close, 50)
        self.prev_high = self.I(calc_prev_highest_high, self.data.High, self.DONCHIAN_PERIOD)
        self.dch_width = self.I(calc_donchian_width, self.data.High, self.data.Low, self.DONCHIAN_PERIOD)
        self.dch_width_avg = self.I(calc_donchian_width_avg, self.data.High, self.data.Low, self.DONCHIAN_PERIOD, self.WIDTH_AVG_PERIOD)
        # Trade state
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0
        self.be_active = False

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.atr_fast[-1],
                                 self.atr_slow[-1], self.prev_high[-1]]):
            return
        price = self.data.Close[-1]
        high = self.data.High[-1]
        atr = self.atr_fast[-1]
        if atr <= 0:
            return

        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0

            # Break-even
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
                self.be_active = True

            # Three-stage partial cascade
            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3

            # Adaptive trailing (NEW: post-BE tightening override)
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
                if self.VERBOSE:
                    pnl_pct = (price - self.entry_price) / self.entry_price * 100
                    print(f"  EXIT ({exit_reason}) bar {self.bars_held}: "
                          f"entry={self.entry_price:.2f} exit={price:.2f} "
                          f"pnl={pnl_pct:+.2f}% R={r_mult:+.2f}")
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trailing_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.partial_stage = 0
                self.be_active = False
        else:
            # Gate 1: Price > SMA(200)
            if price <= self.sma_trend[-1]:
                return
            # Gate 2: Donchian breakout (new 20-bar high)
            if high <= self.prev_high[-1]:
                return
            # Gate 3: ATR expansion (momentum confirming)
            if self.atr_fast[-1] <= self.atr_slow[-1]:
                return
            # Gate 4 (NEW): Donchian channel WIDTH must exceed WIDTH_THRESH x its avg
            if self.dch_width[-1] != self.dch_width[-1] or self.dch_width_avg[-1] != self.dch_width_avg[-1]:
                return
            if self.dch_width[-1] <= self.dch_width_avg[-1] * self.WIDTH_THRESH:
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
                self.trailing_stop = price - self.TRAIL_LOW_MULT * atr
                self.bars_held = 0
                self.initial_risk = stop_dist
                self.partial_stage = 0
                if self.VERBOSE:
                    print(f"  BUY at {price:.2f}, stop={self.stop_price:.2f}, size={size:.3f}")


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    print(f"BB37_S2_DonchianRangeExpansion -- WIDTH_THRESH chop filter sweep")
    print("=" * 70)

    DonchianRangeExpansion.POST_BE_MULT = 2.0
    sweep_values = [1.00, 1.05, 1.10, 1.15, 1.20, 1.30, 1.50]
    assets = ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']
    all_results = []

    for mult in sweep_values:
        DonchianRangeExpansion.WIDTH_THRESH = mult
        print(f"\n{'='*70}\n  WIDTH_THRESH = {mult}\n{'='*70}")
        for fname in assets:
            fpath = os.path.join(DATA_DIR, fname)
            df = pd.read_csv(fpath).rename(columns={'datetime': 'Date'})
            df['Date'] = pd.to_datetime(df['Date'])
            df = df.set_index('Date')
            asset = fname.replace('.csv', '')
            bt = Backtest(df, DonchianRangeExpansion, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run()
            ret = stats['Return [%]']
            sharpe = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
            print(f"  {asset}: Ret={ret:+.1f}%, S={sharpe:.3f}, DD={dd:.1f}%, T={trades}, WR={wr:.1f}%")
            all_results.append({'mult': mult, 'asset': asset, 'return': ret, 'sharpe': sharpe,
                               'dd': dd, 'trades': trades, 'wr': wr})

    # BTC summary (primary asset for DonchianModern)
    print(f"\n\n=== BTC SWEEP SUMMARY ===")
    print(f"{'WIDTH_THRESH':<13} {'Return':<10} {'Sharpe':<8} {'DD':<8} {'Trades':<8} {'WR':<6}")
    for r in all_results:
        if r['asset'] == 'BTC-USD-4h':
            print(f"{r['mult']:<13.1f} {r['return']:+.1f}%{'':<4} {r['sharpe']:.3f}   {r['dd']:.1f}%   {r['trades']:<8} {r['wr']:.1f}%")
    # Skip single-run mode below
    import sys
    sys.exit(0)

    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    for fname in sorted(files_4h):
        fpath = os.path.join(DATA_DIR, fname)
        df = pd.read_csv(fpath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')
        asset = fname.replace('.csv', '')
        print(f"\n{'='*70}")
        print(f"--- {asset} ---")
        bt = Backtest(df, DonchianRangeExpansion, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
