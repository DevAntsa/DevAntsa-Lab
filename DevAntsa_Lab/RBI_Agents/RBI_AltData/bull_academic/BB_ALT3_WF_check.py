"""Walk-forward check for DonchianModern BTC with narrow-band vol-regime trail."""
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
def calc_atr_pctile(high, low, close, period=14, lookback=100):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    return atr.rolling(lookback).rank(pct=True) * 100
def calc_prev_highest_high(high, period):
    return pd.Series(high).shift(1).rolling(period).max()

def get_vol_regime_trail(r_mult, atr_pctile, config):
    if r_mult >= config['trail_high_r']:
        base = config['trail_high_mult']
    elif r_mult >= config['trail_mid_r']:
        base = config['trail_mid_mult']
    else:
        base = config['trail_low_mult']
    if atr_pctile > config['vol_high_th']:
        return base * config['vol_high_scale']
    elif atr_pctile < config['vol_low_th']:
        return base * config['vol_low_scale']
    return base

class DonchianModernVolTrail(Strategy):
    DONCHIAN_PERIOD = 20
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
    VOL_HIGH_TH = 80
    VOL_LOW_TH = 20
    VOL_HIGH_SCALE = 1.25
    VOL_LOW_SCALE = 0.80

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.atr_fast = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_slow = self.I(calc_atr_slow, self.data.High, self.data.Low, self.data.Close, 50)
        self.atr_pctile = self.I(calc_atr_pctile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.prev_high = self.I(calc_prev_highest_high, self.data.High, self.DONCHIAN_PERIOD)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.atr_fast[-1],
                                 self.atr_slow[-1], self.atr_pctile[-1], self.prev_high[-1]]):
            return
        price = self.data.Close[-1]
        high = self.data.High[-1]
        atr = self.atr_fast[-1]
        atr_pctile = self.atr_pctile[-1]
        if atr <= 0:
            return
        trail_config = {
            'trail_high_r': self.TRAIL_HIGH_R, 'trail_high_mult': self.TRAIL_HIGH_MULT,
            'trail_mid_r': self.TRAIL_MID_R, 'trail_mid_mult': self.TRAIL_MID_MULT,
            'trail_low_mult': self.TRAIL_LOW_MULT,
            'vol_high_th': self.VOL_HIGH_TH, 'vol_low_th': self.VOL_LOW_TH,
            'vol_high_scale': self.VOL_HIGH_SCALE, 'vol_low_scale': self.VOL_LOW_SCALE,
        }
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
            adapted_mult = get_vol_regime_trail(r_mult, atr_pctile, trail_config)
            trail_dist = adapted_mult * atr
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
            if high <= self.prev_high[-1]:
                return
            if self.atr_fast[-1] <= self.atr_slow[-1]:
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
                adapted_init = get_vol_regime_trail(0, atr_pctile, trail_config)
                self.trailing_stop = price - adapted_init * atr
                self.bars_held = 0
                self.initial_risk = stop_dist
                self.partial_stage = 0


df = pd.read_csv(os.path.join(DATA_DIR, 'BTC-USD-4h.csv'))
df = df.rename(columns={'datetime': 'Date'})
df['Date'] = pd.to_datetime(df['Date'])
df = df.set_index('Date')

n = len(df)
split = int(n * 0.7)
train_df = df.iloc[:split]
test_df = df.iloc[split:]

print(f"BTC-USD-4h: {n} bars, train={split} ({train_df.index[0].date()} to {train_df.index[-1].date()}), test={n-split} ({test_df.index[0].date()} to {test_df.index[-1].date()})")
print()

# Vol-regime trail (narrow bands)
for label, cfg in [
    ("Baseline (no vol regime)", {'VOL_HIGH_TH': 100, 'VOL_LOW_TH': 0, 'VOL_HIGH_SCALE': 1.0, 'VOL_LOW_SCALE': 1.0}),
    ("Narrow bands (1.25/0.80, th 80/20)", {'VOL_HIGH_TH': 80, 'VOL_LOW_TH': 20, 'VOL_HIGH_SCALE': 1.25, 'VOL_LOW_SCALE': 0.80}),
]:
    print(f"--- {label} ---")
    for split_name, split_df in [("TRAIN", train_df), ("TEST", test_df)]:
        bt = Backtest(split_df, DonchianModernVolTrail, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(**cfg)
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        print(f"  {split_name}: S={sharpe:.3f}, Ret={ret:+.1f}%, DD={dd:.2f}%, Trades={trades}, WR={wr:.1f}%")
    print()
