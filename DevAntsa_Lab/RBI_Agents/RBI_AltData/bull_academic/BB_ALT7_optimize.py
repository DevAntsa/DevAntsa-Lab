"""
BB_ALT7 OPTIMIZATION: Funding Slope ETH
Train S=0.696, Test S=1.350, WF=194% — extraordinary OOS. Problem: DD=-12%.

Goal: Bring DD under -10% (CFT limit) while preserving the WF ratio.

Optimization levers:
1. Risk: 0.5-1.5%
2. Stop: 1.5-3.0x ATR
3. BE: 0.5-1.5R
4. Partials: standard 3-stage cascade
5. Loser cuts: deep bar 5-8, mod bar 10-20
6. Max hold: 10-25 bars
7. Funding exit: fund<0, slope<0, or trail-only
8. Funding slope threshold: require slope > X
9. Trail: tight/standard/wide
10. Risk scaler by slope magnitude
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
def calc_rsi(close, period=14):
    c = pd.Series(close)
    delta = c.diff()
    gain = delta.where(delta > 0, 0.0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(period).mean()
    rs = gain / loss.replace(0, 1e-10)
    return 100.0 - (100.0 / (1.0 + rs))

def compute_composite(ret, sharpe, dd, wr):
    sv = sharpe if sharpe == sharpe else 0
    wv = wr if wr == wr else 0
    sn = min(max(sv, 0), 3.0) / 3.0
    rn = min(max(ret, 0), 200.0) / 200.0
    dn = 1.0 - min(abs(dd), 50.0) / 50.0
    wn = min(max(wv, 0), 100.0) / 100.0
    return (0.40*sn + 0.30*rn + 0.20*dn + 0.10*wn) * 100


def load_merged_eth():
    ohlcv = pd.read_csv(os.path.join(DATA_DIR, 'ETH-USD-4h.csv'))
    ohlcv = ohlcv.rename(columns={'datetime': 'Date'})
    ohlcv['Date'] = pd.to_datetime(ohlcv['Date'])
    ohlcv = ohlcv.set_index('Date')
    funding = pd.read_csv(os.path.join(ALT_DATA_DIR, 'funding_ETHUSDT.csv'))
    funding['timestamp'] = pd.to_datetime(funding['timestamp'])
    funding['timestamp'] = funding['timestamp'].dt.tz_localize(None)
    funding = funding.set_index('timestamp')
    funding = funding[['fundingRate']].sort_index()
    merged = ohlcv.copy()
    merged['funding'] = funding['fundingRate'].reindex(merged.index, method='ffill').fillna(0)
    merged['funding_prev'] = merged['funding'].shift(1)
    merged['funding_slope'] = merged['funding'].rolling(3).apply(
        lambda x: np.polyfit(range(len(x)), x, 1)[0] if len(x) == 3 else 0, raw=False)
    merged['funding_slope_prev'] = merged['funding_slope'].shift(1)
    return merged


class FundingSlopeOptimized(Strategy):
    RISK_PCT = 0.010
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    SMA_TREND = 200
    EMA_PERIOD = 100
    RSI_PERIOD = 14
    RSI_MIN = 50
    # Exit architecture
    BE_THRESHOLD_R = 0.8
    MAX_HOLD = 20
    DEEP_LOSER_BAR = 99   # disabled by default
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 99    # disabled by default
    MOD_LOSER_R = 0.0
    # Trail
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 1.5
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.0
    TRAIL_LOW_MULT = 2.5
    # Partials
    USE_PARTIALS = False
    STAGE1_R = 1.5
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.5
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.5
    STAGE3_PORTION = 0.35
    # Funding-specific
    USE_FUNDING_EXIT = True     # exit when funding < 0
    USE_SLOPE_EXIT = False      # exit when slope turns negative
    SLOPE_THRESHOLD = 0.0       # min slope for entry (0 = any positive)

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.rsi = self.I(calc_rsi, self.data.Close, self.RSI_PERIOD)
        self.funding = self.I(lambda: pd.Series(self.data.df['funding'].values))
        self.funding_slope = self.I(lambda: pd.Series(self.data.df['funding_slope'].values))
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.ema[-1], self.atr[-1], self.rsi[-1]]):
            return
        price = self.data.Close[-1]
        atr = self.atr[-1]
        if atr <= 0:
            return
        funding = self.funding[-1]
        slope = self.funding_slope[-1]

        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            if self.USE_PARTIALS:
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
            if self.USE_FUNDING_EXIT and funding < 0:
                exit_reason = "funding_neg"
            elif self.USE_SLOPE_EXIT and slope == slope and slope < 0:
                exit_reason = "slope_neg"
            elif self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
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
            if price <= self.ema[-1]:
                return
            if self.rsi[-1] <= self.RSI_MIN:
                return
            if slope != slope or slope <= self.SLOPE_THRESHOLD:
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


def run_optimization():
    df = load_merged_eth()
    n = len(df)
    split = int(n * 0.7)
    train_df = df.iloc[:split]
    test_df = df.iloc[split:]

    print("=" * 110)
    print("BB_ALT7 OPTIMIZATION: Funding Slope ETH -- DD reduction with WF preservation")
    print(f"Train: {train_df.index[0].date()} to {train_df.index[-1].date()} | Test: {test_df.index[0].date()} to {test_df.index[-1].date()}")
    print("=" * 110)

    configs = [
        # Risk sweep (primary DD lever)
        {'name': 'BASELINE slope r=1.5%', 'RISK_PCT': 0.015, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% fund_exit', 'RISK_PCT': 0.010, 'USE_FUNDING_EXIT': True},
        {'name': 'r=0.8% fund_exit', 'RISK_PCT': 0.008, 'USE_FUNDING_EXIT': True},
        {'name': 'r=0.6% fund_exit', 'RISK_PCT': 0.006, 'USE_FUNDING_EXIT': True},
        # Trail-only (higher return, higher DD)
        {'name': 'r=1.0% trail_only', 'RISK_PCT': 0.010, 'USE_FUNDING_EXIT': False},
        {'name': 'r=0.8% trail_only', 'RISK_PCT': 0.008, 'USE_FUNDING_EXIT': False},
        # Stop sweep
        {'name': 'r=1.0% stop=2.0', 'RISK_PCT': 0.010, 'ATR_STOP_MULT': 2.0, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% stop=3.0', 'RISK_PCT': 0.010, 'ATR_STOP_MULT': 3.0, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% stop=1.5', 'RISK_PCT': 0.010, 'ATR_STOP_MULT': 1.5, 'USE_FUNDING_EXIT': True},
        # BE sweep
        {'name': 'r=1.0% BE=0.5', 'RISK_PCT': 0.010, 'BE_THRESHOLD_R': 0.5, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% BE=1.0', 'RISK_PCT': 0.010, 'BE_THRESHOLD_R': 1.0, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% BE=1.5', 'RISK_PCT': 0.010, 'BE_THRESHOLD_R': 1.5, 'USE_FUNDING_EXIT': True},
        # Partials
        {'name': 'r=1.0% +partials', 'RISK_PCT': 0.010, 'USE_PARTIALS': True, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% +partials trail_only', 'RISK_PCT': 0.010, 'USE_PARTIALS': True, 'USE_FUNDING_EXIT': False},
        # Loser cuts
        {'name': 'r=1.0% +DLB5', 'RISK_PCT': 0.010, 'DEEP_LOSER_BAR': 5, 'DEEP_LOSER_R': -0.5, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% +DLB8 MLB15', 'RISK_PCT': 0.010, 'DEEP_LOSER_BAR': 8, 'DEEP_LOSER_R': -0.8, 'MOD_LOSER_BAR': 15, 'MOD_LOSER_R': 0.0, 'USE_FUNDING_EXIT': True},
        # Max hold
        {'name': 'r=1.0% hold=12', 'RISK_PCT': 0.010, 'MAX_HOLD': 12, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% hold=15', 'RISK_PCT': 0.010, 'MAX_HOLD': 15, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% hold=25', 'RISK_PCT': 0.010, 'MAX_HOLD': 25, 'USE_FUNDING_EXIT': True},
        # Trail variants
        {'name': 'r=1.0% tight trail 1.0/1.5/2.0', 'RISK_PCT': 0.010, 'TRAIL_HIGH_MULT': 1.0, 'TRAIL_MID_MULT': 1.5, 'TRAIL_LOW_MULT': 2.0, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% wide trail 2.0/2.5/3.0', 'RISK_PCT': 0.010, 'TRAIL_HIGH_MULT': 2.0, 'TRAIL_MID_MULT': 2.5, 'TRAIL_LOW_MULT': 3.0, 'USE_FUNDING_EXIT': True},
        # Slope threshold
        {'name': 'r=1.0% slope>0.00005', 'RISK_PCT': 0.010, 'SLOPE_THRESHOLD': 0.00005, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% slope>0.0001', 'RISK_PCT': 0.010, 'SLOPE_THRESHOLD': 0.0001, 'USE_FUNDING_EXIT': True},
        # Slope exit
        {'name': 'r=1.0% slope_exit', 'RISK_PCT': 0.010, 'USE_FUNDING_EXIT': False, 'USE_SLOPE_EXIT': True},
        {'name': 'r=1.0% both exits', 'RISK_PCT': 0.010, 'USE_FUNDING_EXIT': True, 'USE_SLOPE_EXIT': True},
        # Combined best
        {'name': 'r=0.8% stop=2.0 partials BE=0.5', 'RISK_PCT': 0.008, 'ATR_STOP_MULT': 2.0, 'USE_PARTIALS': True, 'BE_THRESHOLD_R': 0.5, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% stop=2.0 partials BE=0.5', 'RISK_PCT': 0.010, 'ATR_STOP_MULT': 2.0, 'USE_PARTIALS': True, 'BE_THRESHOLD_R': 0.5, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% stop=2.0 partials fund_exit', 'RISK_PCT': 0.010, 'ATR_STOP_MULT': 2.0, 'USE_PARTIALS': True, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% stop=2.0 DLB5 fund_exit', 'RISK_PCT': 0.010, 'ATR_STOP_MULT': 2.0, 'DEEP_LOSER_BAR': 5, 'DEEP_LOSER_R': -0.5, 'USE_FUNDING_EXIT': True},
        {'name': 'r=1.0% partials slope_exit', 'RISK_PCT': 0.010, 'USE_PARTIALS': True, 'USE_FUNDING_EXIT': False, 'USE_SLOPE_EXIT': True},
    ]

    print(f"\n  {'Config':<42} {'| FULL':>6} {'S':>7} {'Ret%':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5} {'| TRAIN':>7} {'S':>7} {'| TEST':>6} {'S':>7} {'WF%':>5}")
    print(f"  {'-'*42} {'-'*6} {'-'*7} {'-'*7} {'-'*7} {'-'*4} {'-'*5} {'-'*7} {'-'*7} {'-'*6} {'-'*7} {'-'*5}")

    for cfg in configs:
        params = {k: v for k, v in cfg.items() if k != 'name'}

        # Full sample
        bt = Backtest(df, FundingSlopeOptimized, cash=200_000, commission=0.0006,
                      exclusive_orders=True, trade_on_close=True)
        stats = bt.run(**params)
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        comp = compute_composite(ret, sharpe, dd, wr)

        # Train
        bt_tr = Backtest(train_df, FundingSlopeOptimized, cash=200_000, commission=0.0006,
                         exclusive_orders=True, trade_on_close=True)
        stats_tr = bt_tr.run(**params)
        s_tr = stats_tr['Sharpe Ratio']

        # Test
        bt_te = Backtest(test_df, FundingSlopeOptimized, cash=200_000, commission=0.0006,
                         exclusive_orders=True, trade_on_close=True)
        stats_te = bt_te.run(**params)
        s_te = stats_te['Sharpe Ratio']
        dd_te = stats_te['Max. Drawdown [%]']
        ret_te = stats_te['Return [%]']
        tr_te = stats_te['# Trades']

        wf = (s_te / s_tr * 100) if s_tr > 0 and s_te == s_te else 0

        dd_flag = " DD!" if abs(dd) > 10 else "    "
        wf_flag = " WF!" if wf > 100 else "    "

        print(f"  {cfg['name']:<42} |{comp:>5.1f} {sharpe:>7.3f} {ret:>7.1f} {dd:>7.2f} {trades:>4} {wr:>5.1f} |{' ':>1}{s_tr:>6.3f} |{' ':>1}{s_te:>6.3f} {wf:>5.0f}%{dd_flag}{wf_flag}")

    print(f"\n{'='*110}")
    print("DONE")


if __name__ == "__main__":
    run_optimization()
