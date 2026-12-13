"""
BB_ALT7: Funding Rate Prediction (DAR Model)
Based on Inan 2025 (SSRN 5576424) -- DAR models predict next-period funding rate direction.

Instead of waiting for the actual neg→pos crossover (FundingMomentumLong), predict
the next funding rate and enter EARLIER when model predicts positive.

Approaches:
S1: Simple lag prediction -- if funding is rising (current > prev), predict next positive
S2: Autoregressive(1) -- predict sign of next funding from current + lag1
S3: Momentum-of-funding -- rolling slope of funding rate as directional signal

Also test: predicted funding as EARLIER entry vs raw crossover (current FundingMomentumLong).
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


def load_merged_data(asset='ETH'):
    """Load OHLCV + funding rate, merge on 4h grid."""
    ohlcv = pd.read_csv(os.path.join(DATA_DIR, f'{asset}-USD-4h.csv'))
    ohlcv = ohlcv.rename(columns={'datetime': 'Date'})
    ohlcv['Date'] = pd.to_datetime(ohlcv['Date'])
    ohlcv = ohlcv.set_index('Date')

    funding = pd.read_csv(os.path.join(ALT_DATA_DIR, f'funding_{asset}USDT.csv'))
    funding['timestamp'] = pd.to_datetime(funding['timestamp'])
    funding['timestamp'] = funding['timestamp'].dt.tz_localize(None)
    funding = funding.set_index('timestamp')
    funding = funding[['fundingRate']].sort_index()

    # Forward-fill 8h funding to 4h grid
    merged = ohlcv.copy()
    merged['funding'] = funding['fundingRate'].reindex(merged.index, method='ffill')
    merged['funding'] = merged['funding'].fillna(0)

    # Compute funding-derived features
    merged['funding_prev'] = merged['funding'].shift(1)
    merged['funding_prev2'] = merged['funding'].shift(2)
    merged['funding_prev3'] = merged['funding'].shift(3)

    # Funding momentum (slope over last 3 periods = 24h)
    merged['funding_slope'] = merged['funding'].rolling(3).apply(
        lambda x: np.polyfit(range(len(x)), x, 1)[0] if len(x) == 3 else 0, raw=False
    )
    # Funding acceleration
    merged['funding_accel'] = merged['funding_slope'] - merged['funding_slope'].shift(1)

    # Predicted funding (simple AR1): next ≈ current + (current - prev)
    merged['funding_predicted'] = merged['funding'] + (merged['funding'] - merged['funding_prev'])

    # Funding trend: is funding rising?
    merged['funding_rising'] = (merged['funding'] > merged['funding_prev']).astype(float)

    # Rolling mean funding (smoothed signal)
    merged['funding_ma3'] = merged['funding'].rolling(3).mean()
    merged['funding_ma6'] = merged['funding'].rolling(6).mean()

    return merged


# ============================================================
# Strategy: Predicted Funding Entry
# ============================================================
class PredictedFundingEntry(Strategy):
    RISK_PCT = 0.015
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    SMA_TREND = 200
    EMA_PERIOD = 100
    RSI_PERIOD = 14
    RSI_MIN = 50
    BE_THRESHOLD_R = 0.8
    MAX_HOLD = 20
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 1.5
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.0
    TRAIL_LOW_MULT = 2.5
    # Entry mode:
    # 1 = predicted positive (AR1 extrapolation)
    # 2 = funding rising (current > prev, regardless of sign)
    # 3 = funding slope positive (3-period slope > 0)
    # 4 = predicted positive + funding still negative (EARLY entry before crossover)
    # 5 = funding_ma3 crosses above 0 (smoothed crossover)
    # 6 = baseline: raw neg→pos crossover (FundingMomentumLong reference)
    ENTRY_MODE = 1
    # Exit: close when funding goes negative?
    USE_FUNDING_EXIT = True

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.rsi = self.I(calc_rsi, self.data.Close, self.RSI_PERIOD)
        # Funding columns (injected)
        self.funding = self.I(lambda: pd.Series(self.data.df['funding'].values))
        self.funding_prev = self.I(lambda: pd.Series(self.data.df['funding_prev'].values))
        self.funding_predicted = self.I(lambda: pd.Series(self.data.df['funding_predicted'].values))
        self.funding_rising = self.I(lambda: pd.Series(self.data.df['funding_rising'].values))
        self.funding_slope = self.I(lambda: pd.Series(self.data.df['funding_slope'].values))
        self.funding_ma3 = self.I(lambda: pd.Series(self.data.df['funding_ma3'].values))
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.ema[-1], self.atr[-1], self.rsi[-1]]):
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

            # Break-even
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price

            # Trail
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
        else:
            # Common gates
            if price <= self.sma_trend[-1]:
                return
            if price <= self.ema[-1]:
                return
            if self.rsi[-1] <= self.RSI_MIN:
                return

            # Entry signal based on mode
            entry = False
            mode = self.ENTRY_MODE

            if mode == 1:
                # Predicted positive: AR1 extrapolation predicts next funding > 0
                pred = self.funding_predicted[-1]
                entry = (pred == pred and pred > 0)
            elif mode == 2:
                # Funding rising: current > prev (regardless of sign)
                entry = (self.funding_rising[-1] == 1.0)
            elif mode == 3:
                # Funding slope positive over 3 periods
                slope = self.funding_slope[-1]
                entry = (slope == slope and slope > 0)
            elif mode == 4:
                # EARLY entry: predicted positive BUT funding still negative
                # This is the key test: can we enter BEFORE the actual crossover?
                pred = self.funding_predicted[-1]
                entry = (pred == pred and pred > 0 and funding < 0)
            elif mode == 5:
                # Smoothed crossover: funding_ma3 crosses above 0
                ma3 = self.funding_ma3[-1]
                prev_ma3 = self.funding_ma3[-2] if len(self.funding_ma3) > 1 else float('nan')
                entry = (ma3 == ma3 and prev_ma3 == prev_ma3 and
                         prev_ma3 < 0 and ma3 >= 0)
            elif mode == 6:
                # Baseline: raw neg→pos crossover (reference)
                entry = (funding_prev == funding_prev and funding_prev < 0 and funding >= 0)

            if entry:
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


def run_sweep():
    print("=" * 100)
    print("BB_ALT7: FUNDING RATE PREDICTION SWEEP")
    print("=" * 100)

    for asset in ['ETH', 'SOL', 'BTC']:
        print(f"\nLoading {asset} merged data...")
        df = load_merged_data(asset)
        print(f"  {len(df)} bars, funding range: [{df['funding'].min():.6f}, {df['funding'].max():.6f}]")
        print(f"  Neg funding bars: {(df['funding'] < 0).sum()} ({(df['funding'] < 0).mean()*100:.1f}%)")

        print(f"\n{'='*100}")
        print(f"  {asset}-USD-4h — Entry mode sweep")
        print(f"{'='*100}")
        print(f"  {'Mode':<45} {'Risk':>5} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
        print(f"  {'-'*45} {'-'*5} {'-'*8} {'-'*8} {'-'*8} {'-'*7} {'-'*6} {'-'*6}")

        best_comp = 0
        best_cfg = None

        modes = [
            (6, 'Baseline: raw neg→pos crossover'),
            (1, 'AR1 predicted positive'),
            (2, 'Funding rising (curr > prev)'),
            (3, 'Funding slope > 0 (3-period)'),
            (4, 'EARLY: predicted pos + still neg'),
            (5, 'Smoothed MA3 crossover'),
        ]

        for mode, mode_name in modes:
            for risk in [0.015]:
                for fund_exit in [True, False]:
                    bt = Backtest(df, PredictedFundingEntry, cash=200_000, commission=0.0006,
                                  exclusive_orders=True, trade_on_close=True)
                    stats = bt.run(ENTRY_MODE=mode, RISK_PCT=risk, USE_FUNDING_EXIT=fund_exit)
                    ret = stats['Return [%]']
                    sharpe = stats['Sharpe Ratio']
                    dd = stats['Max. Drawdown [%]']
                    trades = stats['# Trades']
                    wr = stats['Win Rate [%]']
                    comp = compute_composite(ret, sharpe, dd, wr)

                    label = f"{mode_name} {'+ fund_exit' if fund_exit else '+ trail_only'}"
                    marker = ""
                    if comp > best_comp:
                        best_comp = comp
                        best_cfg = label
                        marker = " <-- BEST"
                    print(f"  {label:<45} {risk:>5.3f} {sharpe:>8.3f} {ret:>8.1f} {dd:>8.2f} {trades:>7} {wr:>6.1f} {comp:>6.1f}{marker}")

        print(f"\n  BEST: {best_cfg} (comp={best_comp:.1f})")

    # Walk-forward on ETH (our working asset for funding)
    print(f"\n\n{'='*100}")
    print("WALK-FORWARD: ETH best configs vs baseline")
    print(f"{'='*100}")

    df = load_merged_data('ETH')
    n = len(df)
    split = int(n * 0.7)
    train_df = df.iloc[:split]
    test_df = df.iloc[split:]
    print(f"Train: {train_df.index[0].date()} to {train_df.index[-1].date()} ({split} bars)")
    print(f"Test:  {test_df.index[0].date()} to {test_df.index[-1].date()} ({n-split} bars)\n")

    wf_configs = [
        ('Baseline: raw crossover + fund_exit', {'ENTRY_MODE': 6, 'RISK_PCT': 0.015, 'USE_FUNDING_EXIT': True}),
        ('AR1 predicted + fund_exit', {'ENTRY_MODE': 1, 'RISK_PCT': 0.015, 'USE_FUNDING_EXIT': True}),
        ('Funding rising + fund_exit', {'ENTRY_MODE': 2, 'RISK_PCT': 0.015, 'USE_FUNDING_EXIT': True}),
        ('Funding slope>0 + fund_exit', {'ENTRY_MODE': 3, 'RISK_PCT': 0.015, 'USE_FUNDING_EXIT': True}),
        ('EARLY predicted + fund_exit', {'ENTRY_MODE': 4, 'RISK_PCT': 0.015, 'USE_FUNDING_EXIT': True}),
        ('Smoothed MA3 crossover + fund_exit', {'ENTRY_MODE': 5, 'RISK_PCT': 0.015, 'USE_FUNDING_EXIT': True}),
        ('AR1 predicted + trail_only', {'ENTRY_MODE': 1, 'RISK_PCT': 0.015, 'USE_FUNDING_EXIT': False}),
    ]

    for label, params in wf_configs:
        print(f"  --- {label} ---")
        for split_name, split_df in [("TRAIN", train_df), ("TEST", test_df)]:
            bt = Backtest(split_df, PredictedFundingEntry, cash=200_000, commission=0.0006,
                          exclusive_orders=True, trade_on_close=True)
            stats = bt.run(**params)
            ret = stats['Return [%]']
            sharpe = stats['Sharpe Ratio']
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]']
            comp = compute_composite(ret, sharpe, dd, wr)
            print(f"    {split_name}: S={sharpe:.3f}, Ret={ret:+.1f}%, DD={dd:.2f}%, Trades={trades}, WR={wr:.1f}%, Comp={comp:.1f}")
        print()

    print(f"{'='*100}")
    print("DONE")


if __name__ == "__main__":
    run_sweep()
