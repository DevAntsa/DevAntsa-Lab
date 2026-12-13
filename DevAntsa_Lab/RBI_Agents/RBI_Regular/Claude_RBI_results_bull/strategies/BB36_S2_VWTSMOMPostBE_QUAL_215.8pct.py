"""
BB36_S2_VWTSMOMPostBE -- Volume-Weighted Time-Series Momentum
Bull Batch 33, Strategy 1

CONCEPT (Academic): Moskowitz, Ooi & Pedersen (2012) "Time Series Momentum"
showed that past returns predict future returns across asset classes.
Baltas & Kosowski (2020) improved this by weighting returns by relative volume,
because high-volume moves carry more information than low-volume moves.

VW_Return = sum(return_i * (volume_i / avg_volume)) over lookback period
When VW_Return crosses above 0 from negative, momentum has shifted bullish.

Entry:
  GATE 1: Close > SMA(200) -- bull confirmation
  GATE 2: SMA(50) > SMA(200) -- trend quality
  SIGNAL: VW_TSMOM crosses above threshold from below
  (Volume-weighted cumulative return over lookback crosses positive)

Exit: Proven bull exit framework (tiered trailing stop, partial cascade,
      break-even, loser cuts)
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

def calc_vw_tsmom(close, volume, lookback=20):
    """Volume-Weighted Time-Series Momentum.
    VW_Return = sum of (bar_return * relative_volume) over lookback.
    Relative volume = volume / SMA(volume, lookback).
    Captures momentum weighted by conviction (volume).
    """
    c = pd.Series(close)
    v = pd.Series(volume)
    bar_return = c.pct_change()
    avg_vol = v.rolling(lookback).mean()
    rel_vol = v / avg_vol.clip(lower=1)  # avoid div by zero
    vw_return = bar_return * rel_vol
    vw_tsmom = vw_return.rolling(lookback).sum()
    return vw_tsmom

def calc_prev(data):
    return pd.Series(data).shift(1)


class VWTSMOMPostBE(Strategy):
    # --- Entry ---
    SMA_TREND = 200
    SMA_FAST = 50
    TSMOM_LOOKBACK = 18
    TSMOM_THRESHOLD = -0.01  # cross above this (slightly negative = catch recovery)
    # --- Position sizing ---
    ATR_STOP_MULT = 2.0      # tighter stop (sweep: 2.0x peak at 1.5% risk)
    ATR_PERIOD = 14
    POS_CAP = 0.7
    RISK_PCT = 0.015          # lower risk for DD control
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
    BE_THRESHOLD_R = 1.0
    MAX_HOLD = 150
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    # NEW: post-BE trail tightening (B35_S3 / B36_S1 finding)
    POST_BE_MULT = 2.0
    VERBOSE = False

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.vw_tsmom = self.I(calc_vw_tsmom, self.data.Close, self.data.Volume, self.TSMOM_LOOKBACK)
        self.prev_vw = self.I(calc_prev, self.vw_tsmom)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0
        self.be_active = False

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.atr[-1],
                                 self.vw_tsmom[-1], self.prev_vw[-1]]):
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
                self.be_active = True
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
            # Tiered trailing stop (NEW: post-BE override)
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
                self.be_active = False
        else:
            # Entry gates
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return
            # VW-TSMOM crossover: prev < threshold, current >= threshold
            if self.prev_vw[-1] < self.TSMOM_THRESHOLD and self.vw_tsmom[-1] >= self.TSMOM_THRESHOLD:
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
                        print(f"BUY @ {price:.2f} VW_TSMOM={self.vw_tsmom[-1]:.4f} size={size:.3f}")


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    print(f"BB36_S2_VWTSMOMPostBE -- POST_BE_MULT sweep on BTC/ETH/SOL")
    print("=" * 70)

    sweep_values = [0.8, 1.0, 1.3, 1.5, 1.8, 2.0, 2.5, 3.0]
    assets = ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']
    all_results = []
    for mult in sweep_values:
        VWTSMOMPostBE.POST_BE_MULT = mult
        print(f"\n{'='*70}\n  POST_BE_MULT = {mult}\n{'='*70}")
        for fname in assets:
            fpath = os.path.join(DATA_DIR, fname)
            df = pd.read_csv(fpath).rename(columns={'datetime': 'Date'})
            df['Date'] = pd.to_datetime(df['Date'])
            df = df.set_index('Date')
            asset = fname.replace('.csv', '')
            bt = Backtest(df, VWTSMOMPostBE, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run()
            ret = stats['Return [%]']
            sharpe = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
            print(f"  {asset}: Ret={ret:+.1f}%, S={sharpe:.3f}, DD={dd:.1f}%, T={trades}, WR={wr:.1f}%")
            all_results.append({'mult': mult, 'asset': asset, 'return': ret, 'sharpe': sharpe,
                               'dd': dd, 'trades': trades, 'wr': wr})
    # SOL summary (primary asset for VW-TSMOM)
    print(f"\n\n=== SOL SWEEP SUMMARY ===")
    print(f"{'POST_BE_MULT':<13} {'Return':<10} {'Sharpe':<8} {'DD':<8} {'Trades':<8} {'WR':<6}")
    for r in all_results:
        if r['asset'] == 'SOL-USD-4h':
            print(f"{r['mult']:<13.1f} {r['return']:+.1f}%{'':<4} {r['sharpe']:.3f}   {r['dd']:.1f}%   {r['trades']:<8} {r['wr']:.1f}%")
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
        bt = Backtest(df, VWTSMOMPostBE, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
        # SMA200 B&H benchmark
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
