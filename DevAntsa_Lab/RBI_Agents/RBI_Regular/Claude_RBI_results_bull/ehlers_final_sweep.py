"""Final fine-tuning around best config: stop 3.0x + combo 8 params."""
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


class EhlersOpt(Strategy):
    SMA_TREND = 200
    SMA_FAST = 50
    ATR_STOP_MULT = 3.0
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 100
    BE_THRESHOLD_R = 1.5
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    TRAIL_HIGH_R = 3.0
    TRAIL_HIGH_MULT = 1.5
    TRAIL_MID_R = 1.5
    TRAIL_MID_MULT = 2.0
    TRAIL_LOW_MULT = 2.5
    STAGE1_R = 1.0
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.0
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.0
    STAGE3_PORTION = 0.35
    RISK_PCT = 0.020
    VERBOSE = True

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


DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
assets = ['SOL-USD-4h.csv', 'BTC-USD-4h.csv', 'ETH-USD-4h.csv']

def run_all(label, **kwargs):
    results = {}
    for fname in assets:
        fpath = os.path.join(DATA_DIR, fname)
        df = pd.read_csv(fpath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')
        asset = fname.replace('.csv', '').replace('-USD-4h', '')
        bt = Backtest(df, EhlersOpt, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(VERBOSE=False, **kwargs)
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio'] if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else 0
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]'] if stats['Win Rate [%]'] == stats['Win Rate [%]'] else 0
        sharpe_norm = min(max(sharpe, 0), 3.0) / 3.0
        return_norm = min(max(ret, 0), 200.0) / 200.0
        dd_norm = 1.0 - min(abs(dd), 50.0) / 50.0
        wr_norm = min(max(wr, 0), 100.0) / 100.0
        comp = (0.40 * sharpe_norm + 0.30 * return_norm + 0.20 * dd_norm + 0.10 * wr_norm) * 100
        results[asset] = {'S': sharpe, 'Ret': ret, 'DD': dd, 'T': trades, 'WR': wr, 'Comp': comp}

        # Print yearly for SOL
        if asset == 'SOL':
            equity = stats['_equity_curve']['Equity']
            yearly = equity.resample('YE').last().pct_change() * 100
            yearly_str = ", ".join([f"{y.year}:{r:+.1f}%" for y, r in yearly.items() if r == r])
    sol = results['SOL']
    btc = results['BTC']
    eth = results['ETH']
    print(f"\n  {label}")
    print(f"    SOL: S={sol['S']:5.2f} Ret={sol['Ret']:+7.1f}% DD={sol['DD']:6.2f}% T={sol['T']:3d} WR={sol['WR']:4.1f}% Comp={sol['Comp']:5.1f}")
    print(f"    BTC: S={btc['S']:5.2f} Ret={btc['Ret']:+7.1f}% DD={btc['DD']:6.2f}% T={btc['T']:3d} WR={btc['WR']:4.1f}% Comp={btc['Comp']:5.1f}")
    print(f"    ETH: S={eth['S']:5.2f} Ret={eth['Ret']:+7.1f}% DD={eth['DD']:6.2f}% T={eth['T']:3d} WR={eth['WR']:4.1f}% Comp={eth['Comp']:5.1f}")
    return results

print("=" * 100)
print("FINAL FINE-TUNING -- ALL ASSETS")
print("=" * 100)

# Current best: stop 3.0x + combo 8
print("\n--- BEST SO FAR (stop 3.0x + combo 8) ---")
run_all("BEST: stop 3.0x + trail 1.5/2.0/2.5 + R 3.0/1.5 + stage 1.0/2.0/3.0 + hold 100 + BE 1.5R")

# Stop fine-tune
print("\n--- STOP FINE-TUNE ---")
run_all("stop 2.8x", ATR_STOP_MULT=2.8)
run_all("stop 3.2x", ATR_STOP_MULT=3.2)
run_all("stop 3.5x", ATR_STOP_MULT=3.5)

# Lower risk for better Sharpe/DD (since stop is wide, position will be small)
print("\n--- RISK WITH 3.0x STOP ---")
run_all("risk 1.5%", RISK_PCT=0.015)
run_all("risk 1.8%", RISK_PCT=0.018)
run_all("risk 2.2%", RISK_PCT=0.022)

# Trail fine-tune with 3.0x stop
print("\n--- TRAIL FINE-TUNE ---")
run_all("trail 1.3/1.8/2.3", TRAIL_HIGH_MULT=1.3, TRAIL_MID_MULT=1.8, TRAIL_LOW_MULT=2.3)
run_all("trail 1.7/2.2/2.7", TRAIL_HIGH_MULT=1.7, TRAIL_MID_MULT=2.2, TRAIL_LOW_MULT=2.7)

# Deep loser with wider stop
print("\n--- LOSER CUTS WITH 3.0x ---")
run_all("deep loser bar10 R<-1.0", DEEP_LOSER_BAR=10, DEEP_LOSER_R=-1.0)
run_all("deep loser bar6 R<-0.6", DEEP_LOSER_BAR=6, DEEP_LOSER_R=-0.6)

# BEST: stop 3.0x + risk 1.5% (if higher Sharpe)
print("\n--- COMBINED BEST ---")
run_all("stop 3.2x + risk 1.8%", ATR_STOP_MULT=3.2, RISK_PCT=0.018)
run_all("stop 3.0x + trail 1.3/1.8/2.3", TRAIL_HIGH_MULT=1.3, TRAIL_MID_MULT=1.8, TRAIL_LOW_MULT=2.3)

print("\n" + "=" * 100)
print("DONE")
