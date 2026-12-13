"""
BB_ALT6: Ensemble Multi-Lookback Donchian
Based on Zarattini et al. 2025 -- aggregate Donchian breakouts across multiple lookbacks.

Instead of single Donchian(20), run Donchian(10/15/20/30) and enter on consensus:
- S1: Majority vote (3/4 agree) on BTC
- S2: Any-2 vote (2/4 agree) on BTC -- more signals, lower quality?
- S3: Majority vote (3/4 agree) on SOL -- can ensemble unlock SOL for Donchian?

Baseline: DonchianModern BTC S=1.35, comp=51.2
"""
import pandas as pd
import numpy as np
import os
import warnings
warnings.filterwarnings("ignore")
from backtesting import Backtest, Strategy

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'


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

def calc_donchian_10(high):
    return pd.Series(high).shift(1).rolling(10).max()

def calc_donchian_15(high):
    return pd.Series(high).shift(1).rolling(15).max()

def calc_donchian_20(high):
    return pd.Series(high).shift(1).rolling(20).max()

def calc_donchian_30(high):
    return pd.Series(high).shift(1).rolling(30).max()


def compute_composite(ret, sharpe, dd, wr):
    sharpe_v = sharpe if sharpe == sharpe else 0
    wr_v = wr if wr == wr else 0
    sharpe_norm = min(max(sharpe_v, 0), 3.0) / 3.0
    return_norm = min(max(ret, 0), 200.0) / 200.0
    dd_norm = 1.0 - min(abs(dd), 50.0) / 50.0
    wr_norm = min(max(wr_v, 0), 100.0) / 100.0
    return (0.40 * sharpe_norm + 0.30 * return_norm + 0.20 * dd_norm + 0.10 * wr_norm) * 100


class EnsembleDonchian(Strategy):
    SMA_TREND = 200
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 200
    BE_THRESHOLD_R = 1.0
    DEEP_LOSER_BAR = 6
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
    RISK_PCT = 0.011
    # Ensemble params
    MIN_VOTES = 3  # 3/4 = majority, 2/4 = any-2, 4/4 = unanimous

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.atr_fast = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_slow = self.I(calc_atr_slow, self.data.High, self.data.Low, self.data.Close, 50)
        self.don_10 = self.I(calc_donchian_10, self.data.High)
        self.don_15 = self.I(calc_donchian_15, self.data.High)
        self.don_20 = self.I(calc_donchian_20, self.data.High)
        self.don_30 = self.I(calc_donchian_30, self.data.High)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.atr_fast[-1], self.atr_slow[-1],
                                 self.don_10[-1], self.don_15[-1], self.don_20[-1], self.don_30[-1]]):
            return
        price = self.data.Close[-1]
        high = self.data.High[-1]
        atr = self.atr_fast[-1]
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
            # Gate 1: Price > SMA(200)
            if price <= self.sma_trend[-1]:
                return
            # Gate 2: ATR expansion
            if self.atr_fast[-1] <= self.atr_slow[-1]:
                return

            # Ensemble vote: count how many Donchian channels show breakout
            votes = 0
            if high > self.don_10[-1]:
                votes += 1
            if high > self.don_15[-1]:
                votes += 1
            if high > self.don_20[-1]:
                votes += 1
            if high > self.don_30[-1]:
                votes += 1

            if votes >= self.MIN_VOTES:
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


def run_sweep():
    files_4h = [f for f in os.listdir(DATA_DIR) if '4h' in f and f.endswith('.csv')]
    data = {}
    for fname in sorted(files_4h):
        fpath = os.path.join(DATA_DIR, fname)
        df = pd.read_csv(fpath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')
        asset = fname.replace('.csv', '')
        data[asset] = df

    vote_configs = [
        {'name': 'Donchian(20) only (baseline)', 'min_votes': 1, 'note': 'Single period, reference'},
        {'name': '2/4 agree (any-2)', 'min_votes': 2, 'note': 'S2: more signals'},
        {'name': '3/4 agree (majority)', 'min_votes': 3, 'note': 'S1/S3: quality filter'},
        {'name': '4/4 agree (unanimous)', 'min_votes': 4, 'note': 'Strictest filter'},
    ]

    # Also test with different risk levels for higher-vote configs
    risk_configs = [0.011, 0.015, 0.020]

    targets = ['BTC-USD-4h', 'SOL-USD-4h', 'ETH-USD-4h']

    print("=" * 95)
    print("BB_ALT6: ENSEMBLE MULTI-LOOKBACK DONCHIAN SWEEP")
    print("=" * 95)

    for target in targets:
        df = data[target]
        print(f"\n{'='*95}")
        print(f"  {target}")
        print(f"{'='*95}")
        print(f"  {'Config':<40} {'Risk':>5} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
        print(f"  {'-'*40} {'-'*5} {'-'*8} {'-'*8} {'-'*8} {'-'*7} {'-'*6} {'-'*6}")

        best_comp = 0
        best_config = None

        for vcfg in vote_configs:
            for risk in risk_configs:
                bt = Backtest(df, EnsembleDonchian, cash=1_000_000, commission=0.0005, exclusive_orders=False)
                stats = bt.run(MIN_VOTES=vcfg['min_votes'], RISK_PCT=risk)
                ret = stats['Return [%]']
                sharpe = stats['Sharpe Ratio']
                dd = stats['Max. Drawdown [%]']
                trades = stats['# Trades']
                wr = stats['Win Rate [%]']
                comp = compute_composite(ret, sharpe, dd, wr)

                marker = ""
                if comp > best_comp:
                    best_comp = comp
                    best_config = f"{vcfg['name']} r={risk}"
                    marker = " <-- BEST"

                print(f"  {vcfg['name']:<40} {risk:>5.3f} {sharpe:>8.3f} {ret:>8.1f} {dd:>8.2f} {trades:>7} {wr:>6.1f} {comp:>6.1f}{marker}")

        print(f"\n  BEST: {best_config} (comp={best_comp:.1f})")

    # Walk-forward on best BTC config
    print(f"\n{'='*95}")
    print("WALK-FORWARD CHECK: BTC best config vs baseline")
    print(f"{'='*95}")

    btc_df = data['BTC-USD-4h']
    n = len(btc_df)
    split = int(n * 0.7)
    train_df = btc_df.iloc[:split]
    test_df = btc_df.iloc[split:]
    print(f"Train: {train_df.index[0].date()} to {train_df.index[-1].date()} ({split} bars)")
    print(f"Test:  {test_df.index[0].date()} to {test_df.index[-1].date()} ({n-split} bars)")

    for label, params in [
        ("Baseline Donchian(20)", {'MIN_VOTES': 1, 'RISK_PCT': 0.011}),
        ("3/4 majority r=0.011", {'MIN_VOTES': 3, 'RISK_PCT': 0.011}),
        ("3/4 majority r=0.015", {'MIN_VOTES': 3, 'RISK_PCT': 0.015}),
        ("4/4 unanimous r=0.011", {'MIN_VOTES': 4, 'RISK_PCT': 0.011}),
        ("2/4 any-2 r=0.011", {'MIN_VOTES': 2, 'RISK_PCT': 0.011}),
    ]:
        print(f"\n  --- {label} ---")
        for split_name, split_df in [("TRAIN", train_df), ("TEST", test_df)]:
            bt = Backtest(split_df, EnsembleDonchian, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run(**params)
            ret = stats['Return [%]']
            sharpe = stats['Sharpe Ratio']
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]']
            print(f"    {split_name}: S={sharpe:.3f}, Ret={ret:+.1f}%, DD={dd:.2f}%, Trades={trades}, WR={wr:.1f}%")

    print(f"\n{'='*95}")
    print("DONE")


if __name__ == "__main__":
    run_sweep()
