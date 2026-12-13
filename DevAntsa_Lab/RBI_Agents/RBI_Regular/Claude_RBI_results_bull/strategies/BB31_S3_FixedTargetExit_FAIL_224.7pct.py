"""
BB31_S3_FixedTargetExit
Bull Batch 31, Strategy 3: CCI zero-cross entry with FIXED ATR profit targets.

CONCEPT: RADICAL EXIT ARCHITECTURE CHANGE. Every batch for 30 batches has used
trailing stops + partial cascade. What if we REPLACE trailing stops with FIXED
profit targets?

Research insight: Crypto gives back gains fast. Fixed targets may capture profits
that trailing stops let slip away. This is the anti-thesis of "let winners run."

Entry: CCI(20) zero-cross (proven, comp=72.1) -- use known good entry
Exit: FIXED targets:
  - Target 1: 3x ATR from entry -> close 40% of position
  - Target 2: 5x ATR from entry -> close 40% of remaining
  - Target 3: 8x ATR from entry -> close all
  - Stop: 2.0x ATR below entry (tighter, since we're taking profits early)
  - Max hold: 60 bars (shorter, since we expect to hit targets)
  - NO trailing stop (radical change)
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

def calc_cci(high, low, close, period=20):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tp = (h + l + c) / 3.0
    sma_tp = tp.rolling(period).mean()
    mean_dev = tp.rolling(period).apply(lambda x: np.mean(np.abs(x - x.mean())), raw=True)
    mean_dev = mean_dev.replace(0, 1e-10)
    return (tp - sma_tp) / (0.015 * mean_dev)

def calc_prev(data):
    return pd.Series(data).shift(1)


class FixedTargetExit(Strategy):
    CCI_PERIOD = 20
    SMA_TREND = 200
    SMA_FAST = 50
    ATR_STOP_MULT = 2.0      # tighter stop since we take profits early
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 100            # more time to hit targets
    BE_THRESHOLD_R = 1.0      # still use break-even
    DEEP_LOSER_BAR = 6        # faster loser cut
    DEEP_LOSER_R = -0.7
    MOD_LOSER_BAR = 15
    MOD_LOSER_R = 0.0
    # FIXED TARGETS (in ATR multiples from entry)
    TARGET1_ATR = 2.0         # tighter first target: 2.0x ATR
    TARGET1_PORTION = 0.40    # close 40% at target (lock more profit early)
    TARGET2_ATR = 999.0       # disabled (use trailing stop instead)
    TARGET2_PORTION = 0.0
    TARGET3_ATR = 999.0       # disabled
    RISK_PCT = 0.020
    VERBOSE = True

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, self.CCI_PERIOD)
        self.prev_cci = self.I(calc_prev, self.cci)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.entry_atr = 0.0    # ATR at entry (fixed for target calc)
        self.bars_held = 0
        self.initial_risk = 0.0
        self.target_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.atr[-1],
                                 self.cci[-1], self.prev_cci[-1]]):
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
            # Fixed profit targets (using entry ATR, not current)
            profit_atr = (price - self.entry_price) / self.entry_atr if self.entry_atr > 0 else 0
            if self.target_stage < 1 and profit_atr >= self.TARGET1_ATR:
                self.position.close(portion=self.TARGET1_PORTION)
                self.target_stage = 1
            elif self.target_stage < 2 and profit_atr >= self.TARGET2_ATR:
                self.position.close(portion=self.TARGET2_PORTION)
                self.target_stage = 2
            elif self.target_stage < 3 and profit_atr >= self.TARGET3_ATR:
                # Final target: close everything
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.entry_atr = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.target_stage = 0
                return
            # HYBRID: trailing stop kicks in after first target hit
            if self.target_stage >= 1:
                trail_dist = 2.5 * atr
                new_trail = price - trail_dist
                if new_trail > self.stop_price:
                    self.stop_price = new_trail
            # Exit conditions
            exit_reason = None
            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                exit_reason = "deep_loser"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
                exit_reason = "mod_loser"
            elif price <= self.stop_price:
                exit_reason = "stop"
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = "max_hold"
            if exit_reason:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.entry_atr = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.target_stage = 0
        else:
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return
            if self.prev_cci[-1] < 0 and self.cci[-1] > 0:
                stop_dist = self.ATR_STOP_MULT * atr
                if stop_dist <= 0:
                    return
                raw_size = self.RISK_PCT / (stop_dist / price)
                size = max(0.01, min(self.POS_CAP, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.entry_price = price
                    self.stop_price = price - stop_dist
                    self.entry_atr = atr  # freeze ATR at entry for targets
                    self.bars_held = 0
                    self.initial_risk = stop_dist
                    self.target_stage = 0


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    print(f"BB31_S3_FixedTargetExit -- CCI zero-cross + fixed ATR profit targets")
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
        bt = Backtest(df, FixedTargetExit, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
