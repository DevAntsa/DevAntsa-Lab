"""
BB_ALT8: Perpetual Futures Basis / Funding as Gate on OHLCV Strategies
Based on Kachnowski, He et al. -- basis/funding has short-term predictive power.

Instead of using funding as primary entry (FundingMomentumLong), use it as a
CONFIRMATION GATE on existing OHLCV strategies:
- Positive funding = longs dominant = bullish sentiment → CONFIRM bull entries
- Negative funding = shorts dominant → BLOCK bull entries (or reduce risk)
- Funding rising from negative = sentiment improving → strongest confirmation

Test on ElasticMultiSignal SOL and DonchianModern BTC.

Also test: funding as RISK SCALER (higher risk when funding positive, lower when negative).
"""
import pandas as pd
import numpy as np
import os
import warnings
warnings.filterwarnings("ignore")
from backtesting import Backtest, Strategy

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
ALT_DATA_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data'


def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()

def calc_ema(data, period):
    return pd.Series(data).ewm(span=period, adjust=False).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def calc_atr_slow(high, low, close, period=50):
    return calc_atr(high, low, close, period)

def calc_stoch_k(high, low, close, period=14):
    h = pd.Series(high).rolling(period).max()
    l = pd.Series(low).rolling(period).min()
    c = pd.Series(close)
    denom = (h - l).replace(0, 1e-10)
    return ((c - l) / denom) * 100

def calc_prev(data):
    return pd.Series(data).shift(1)

def calc_keltner_upper(close, high, low, ema_period=20, atr_period=14, mult=1.5):
    ema = pd.Series(close).ewm(span=ema_period, adjust=False).mean()
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period).mean()
    return ema + mult * atr

def calc_prev_highest_high(high, period):
    return pd.Series(high).shift(1).rolling(period).max()


def compute_composite(ret, sharpe, dd, wr):
    sv = sharpe if sharpe == sharpe else 0
    wv = wr if wr == wr else 0
    sn = min(max(sv, 0), 3.0) / 3.0
    rn = min(max(ret, 0), 200.0) / 200.0
    dn = 1.0 - min(abs(dd), 50.0) / 50.0
    wn = min(max(wv, 0), 100.0) / 100.0
    return (0.40*sn + 0.30*rn + 0.20*dn + 0.10*wn) * 100


def load_merged(asset_ohlcv, asset_funding):
    """Load OHLCV + funding rate, merge on 4h grid."""
    ohlcv = pd.read_csv(os.path.join(DATA_DIR, f'{asset_ohlcv}.csv'))
    ohlcv = ohlcv.rename(columns={'datetime': 'Date'})
    ohlcv['Date'] = pd.to_datetime(ohlcv['Date'])
    ohlcv = ohlcv.set_index('Date')

    funding = pd.read_csv(os.path.join(ALT_DATA_DIR, f'funding_{asset_funding}USDT.csv'))
    funding['timestamp'] = pd.to_datetime(funding['timestamp'])
    funding['timestamp'] = funding['timestamp'].dt.tz_localize(None)
    funding = funding.set_index('timestamp')
    funding = funding[['fundingRate']].sort_index()

    merged = ohlcv.copy()
    merged['funding'] = funding['fundingRate'].reindex(merged.index, method='ffill')
    merged['funding'] = merged['funding'].fillna(0)
    merged['funding_prev'] = merged['funding'].shift(1)
    return merged


# ============================================================
# S1: ElasticMultiSignal SOL + Funding Gate
# ============================================================
class ElasticMultiSignalFundingGate(Strategy):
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
    EMA_PERIOD = 25
    ELASTIC_RISK = 0.019
    ELASTIC_RISK_HIGH = 0.020
    ELASTIC_RISK_LOW = 0.013
    QUALITY_HIGH = 1.0
    QUALITY_LOW = 0.5
    STOCH_PERIOD = 14
    STOCH_OVERSOLD = 30
    STOCH_RECLAIM = 40
    STOCH_RISK = 0.013
    KELTNER_EMA = 20
    KELTNER_MULT = 1.5
    KELTNER_RISK = 0.012
    # Funding gate modes:
    # 0 = no gate (baseline)
    # 1 = require funding >= 0 (positive sentiment)
    # 2 = require funding rising (curr > prev)
    # 3 = block when funding < -0.0001 (deeply negative = bearish)
    # 4 = risk scaler: 1.2x risk when funding>0, 0.8x when funding<0
    FUNDING_MODE = 0

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.prev_low = self.I(calc_prev, self.data.Low)
        self.prev_close = self.I(calc_prev, self.data.Close)
        self.stoch_k = self.I(calc_stoch_k, self.data.High, self.data.Low, self.data.Close, self.STOCH_PERIOD)
        self.prev_stoch = self.I(calc_prev, self.stoch_k)
        self.keltner_upper = self.I(calc_keltner_upper, self.data.Close, self.data.High, self.data.Low,
                                     self.KELTNER_EMA, self.ATR_PERIOD, self.KELTNER_MULT)
        self.prev_keltner = self.I(calc_prev, self.keltner_upper)
        self.funding = self.I(lambda: pd.Series(self.data.df['funding'].values))
        self.funding_prev = self.I(lambda: pd.Series(self.data.df['funding_prev'].values))
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.ema[-1],
                                 self.atr[-1], self.prev_low[-1], self.prev_close[-1],
                                 self.stoch_k[-1], self.prev_stoch[-1],
                                 self.keltner_upper[-1], self.prev_keltner[-1]]):
            return
        price = self.data.Close[-1]
        atr = self.atr[-1]
        if atr <= 0:
            return
        funding = self.funding[-1]
        funding_prev = self.funding_prev[-1]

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

            # FUNDING GATE
            mode = self.FUNDING_MODE
            if mode == 1 and funding < 0:
                return
            elif mode == 2 and not (funding > funding_prev):
                return
            elif mode == 3 and funding < -0.0001:
                return

            risk_pct = None
            elastic_signal = (self.prev_low[-1] < self.ema[-1] and
                            price > self.prev_close[-1] and price > self.ema[-1])
            if elastic_signal:
                dip_depth = (self.ema[-1] - self.prev_low[-1]) / atr
                if dip_depth >= self.QUALITY_HIGH:
                    risk_pct = self.ELASTIC_RISK_HIGH
                elif dip_depth >= self.QUALITY_LOW:
                    risk_pct = self.ELASTIC_RISK
                else:
                    risk_pct = self.ELASTIC_RISK_LOW
            if risk_pct is None:
                stoch_signal = (self.prev_stoch[-1] < self.STOCH_OVERSOLD and
                              self.stoch_k[-1] > self.STOCH_RECLAIM)
                if stoch_signal:
                    risk_pct = self.STOCH_RISK
            if risk_pct is None:
                keltner_signal = (self.prev_close[-1] <= self.prev_keltner[-1] and
                                price > self.keltner_upper[-1])
                if keltner_signal:
                    risk_pct = self.KELTNER_RISK

            if risk_pct is not None:
                # Risk scaler mode
                if mode == 4:
                    if funding >= 0:
                        risk_pct *= 1.2
                    else:
                        risk_pct *= 0.8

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


# ============================================================
# S2: DonchianModern BTC + Funding Gate
# ============================================================
class DonchianModernFundingGate(Strategy):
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
    FUNDING_MODE = 0

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.atr_fast = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_slow = self.I(calc_atr_slow, self.data.High, self.data.Low, self.data.Close, 50)
        self.prev_high = self.I(calc_prev_highest_high, self.data.High, self.DONCHIAN_PERIOD)
        self.funding = self.I(lambda: pd.Series(self.data.df['funding'].values))
        self.funding_prev = self.I(lambda: pd.Series(self.data.df['funding_prev'].values))
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.atr_fast[-1],
                                 self.atr_slow[-1], self.prev_high[-1]]):
            return
        price = self.data.Close[-1]
        high = self.data.High[-1]
        atr = self.atr_fast[-1]
        if atr <= 0:
            return
        funding = self.funding[-1]
        funding_prev = self.funding_prev[-1]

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
            if high <= self.prev_high[-1]:
                return
            if self.atr_fast[-1] <= self.atr_slow[-1]:
                return

            mode = self.FUNDING_MODE
            if mode == 1 and funding < 0:
                return
            elif mode == 2 and not (funding > funding_prev):
                return
            elif mode == 3 and funding < -0.0001:
                return

            risk = self.RISK_PCT
            if mode == 4:
                risk = risk * 1.2 if funding >= 0 else risk * 0.8

            stop_dist = self.ATR_STOP_MULT * atr
            if stop_dist <= 0:
                return
            raw_size = risk / (stop_dist / price)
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
    print("=" * 100)
    print("BB_ALT8: FUNDING AS GATE ON EXISTING OHLCV STRATEGIES")
    print("=" * 100)

    modes = [
        (0, 'No gate (baseline)'),
        (1, 'Require funding >= 0'),
        (2, 'Require funding rising'),
        (3, 'Block deep neg (<-0.01%)'),
        (4, 'Risk scaler (1.2x/0.8x)'),
    ]

    # ElasticMultiSignal SOL
    print(f"\n{'='*100}")
    print("  ElasticMultiSignal SOL + SOL funding gate")
    print(f"{'='*100}")
    df_sol = load_merged('SOL-USD-4h', 'SOL')
    print(f"  {'Mode':<30} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
    print(f"  {'-'*30} {'-'*8} {'-'*8} {'-'*8} {'-'*7} {'-'*6} {'-'*6}")

    for mode, name in modes:
        bt = Backtest(df_sol, ElasticMultiSignalFundingGate, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(FUNDING_MODE=mode)
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        comp = compute_composite(ret, sharpe, dd, wr)
        print(f"  {name:<30} {sharpe:>8.3f} {ret:>8.1f} {dd:>8.2f} {trades:>7} {wr:>6.1f} {comp:>6.1f}")

    # DonchianModern BTC
    print(f"\n{'='*100}")
    print("  DonchianModern BTC + BTC funding gate")
    print(f"{'='*100}")
    df_btc = load_merged('BTC-USD-4h', 'BTC')
    print(f"  {'Mode':<30} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
    print(f"  {'-'*30} {'-'*8} {'-'*8} {'-'*8} {'-'*7} {'-'*6} {'-'*6}")

    for mode, name in modes:
        bt = Backtest(df_btc, DonchianModernFundingGate, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(FUNDING_MODE=mode)
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        comp = compute_composite(ret, sharpe, dd, wr)
        print(f"  {name:<30} {sharpe:>8.3f} {ret:>8.1f} {dd:>8.2f} {trades:>7} {wr:>6.1f} {comp:>6.1f}")

    # Also test with ETH funding on SOL (cross-asset funding sentiment)
    print(f"\n{'='*100}")
    print("  ElasticMultiSignal SOL + BTC funding gate (cross-asset sentiment)")
    print(f"{'='*100}")
    df_sol_btc = load_merged('SOL-USD-4h', 'BTC')
    print(f"  {'Mode':<30} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
    print(f"  {'-'*30} {'-'*8} {'-'*8} {'-'*8} {'-'*7} {'-'*6} {'-'*6}")

    for mode, name in modes:
        bt = Backtest(df_sol_btc, ElasticMultiSignalFundingGate, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(FUNDING_MODE=mode)
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        comp = compute_composite(ret, sharpe, dd, wr)
        print(f"  {name:<30} {sharpe:>8.3f} {ret:>8.1f} {dd:>8.2f} {trades:>7} {wr:>6.1f} {comp:>6.1f}")

    print(f"\n{'='*100}")
    print("DONE")


if __name__ == "__main__":
    run_sweep()
