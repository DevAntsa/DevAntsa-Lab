"""
BB_ALT5: Directional Change (DC) Framework
Based on Razmi & Barak (Nov 2024) -- event-driven entries based on price structure, not time.

Core concept: Define a threshold (e.g., 2%). Track running high/low.
- Bullish DC: price rises >= threshold% from running low → new uptrend detected
- Bearish DC: price drops >= threshold% from running high → exit signal

This is fundamentally different from ALL our existing strategies which use fixed-period
indicators (EMA, Donchian, CCI, etc.) computed on time bars.

DC entries fire when PRICE STRUCTURE changes, regardless of how many bars it takes.

S1: DC threshold 1.5% on SOL + standard exits + SMA200 gate
S2: DC threshold 2.0% on SOL
S3: DC threshold sweep (1.0-4.0%) on BTC/SOL/ETH

We approximate DC on 4h bars by tracking bar-by-bar extremes.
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

def calc_sma50(data):
    return pd.Series(data).rolling(50).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def precompute_dc_events(high_arr, low_arr, close_arr, threshold_pct):
    """Pre-compute directional change events on bar data.

    Returns array of DC signals:
      +1 = bullish DC just occurred (price rose threshold% from running low)
      -1 = bearish DC just occurred (price dropped threshold% from running high)
       0 = no DC event

    State machine:
    - In DOWNTREND: track running_low. When close rises >= threshold% from running_low → bullish DC, switch to UPTREND.
    - In UPTREND: track running_high. When close drops >= threshold% from running_high → bearish DC, switch to DOWNTREND.
    """
    n = len(close_arr)
    dc_signal = np.zeros(n)
    th = threshold_pct / 100.0  # convert 2.0 → 0.02

    # Initialize state
    state = 0  # 0=unknown, 1=uptrend, -1=downtrend
    running_high = close_arr[0]
    running_low = close_arr[0]

    for i in range(1, n):
        c = close_arr[i]
        h = high_arr[i]
        l = low_arr[i]

        if state == 0:
            # Initialize: determine first trend direction
            if c >= running_low * (1 + th):
                state = 1  # bullish DC
                dc_signal[i] = 1
                running_high = h
            elif c <= running_high * (1 - th):
                state = -1  # bearish DC
                dc_signal[i] = -1
                running_low = l
            else:
                running_high = max(running_high, h)
                running_low = min(running_low, l)

        elif state == 1:  # uptrend: track high, look for bearish DC
            running_high = max(running_high, h)
            if c <= running_high * (1 - th):
                # Bearish DC
                state = -1
                dc_signal[i] = -1
                running_low = l

        elif state == -1:  # downtrend: track low, look for bullish DC
            running_low = min(running_low, l)
            if c >= running_low * (1 + th):
                # Bullish DC
                state = 1
                dc_signal[i] = 1
                running_high = h

    return dc_signal


def calc_dc_signal(high, low, close, threshold=2.0):
    """Wrapper for self.I() -- precompute DC events."""
    h = np.array(high, dtype=float)
    l = np.array(low, dtype=float)
    c = np.array(close, dtype=float)
    return pd.Series(precompute_dc_events(h, l, c, threshold))


def compute_composite(ret, sharpe, dd, wr):
    sv = sharpe if sharpe == sharpe else 0
    wv = wr if wr == wr else 0
    sn = min(max(sv, 0), 3.0) / 3.0
    rn = min(max(ret, 0), 200.0) / 200.0
    dn = 1.0 - min(abs(dd), 50.0) / 50.0
    wn = min(max(wv, 0), 100.0) / 100.0
    return (0.40*sn + 0.30*rn + 0.20*dn + 0.10*wn) * 100


class DirectionalChangeBull(Strategy):
    # DC params
    DC_THRESHOLD = 2.0  # percent
    # Trend gate
    SMA_TREND = 200
    USE_SMA50_GATE = True
    # Risk / position
    RISK_PCT = 0.015
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    # Exit architecture (standard bull exits)
    BE_THRESHOLD_R = 1.0
    MAX_HOLD = 200
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 2.0
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.5
    TRAIL_LOW_MULT = 3.0
    # Partials
    STAGE1_R = 1.5
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.5
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.5
    STAGE3_PORTION = 0.35
    # DC exit: close on bearish DC?
    USE_DC_EXIT = False

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma50, self.data.Close)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.dc = self.I(calc_dc_signal, self.data.High, self.data.Low, self.data.Close, self.DC_THRESHOLD)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.atr[-1], self.dc[-1]]):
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

            # Partials
            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3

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
            # DC exit: bearish DC while in position
            if self.USE_DC_EXIT and self.dc[-1] == -1:
                exit_reason = "bearish_dc"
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
            # Gate: price > SMA200
            if price <= self.sma_trend[-1]:
                return
            # Optional SMA50 gate
            if self.USE_SMA50_GATE and self.sma_fast[-1] <= self.sma_trend[-1]:
                return

            # ENTRY: Bullish DC event
            if self.dc[-1] == 1:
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
        if any(a in fname for a in ['BTC', 'ETH', 'SOL']):
            fpath = os.path.join(DATA_DIR, fname)
            df = pd.read_csv(fpath)
            df = df.rename(columns={'datetime': 'Date'})
            df['Date'] = pd.to_datetime(df['Date'])
            df = df.set_index('Date')
            asset = fname.replace('.csv', '')
            data[asset] = df

    thresholds = [0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0]
    risks = [0.011, 0.015, 0.020]

    print("=" * 100)
    print("BB_ALT5: DIRECTIONAL CHANGE (DC) FRAMEWORK SWEEP")
    print("=" * 100)

    # First: threshold sweep at 1.5% risk with SMA50 gate
    for target in ['SOL-USD-4h', 'BTC-USD-4h', 'ETH-USD-4h']:
        df = data[target]
        print(f"\n{'='*100}")
        print(f"  {target} — Threshold sweep (risk=1.5%, SMA50 gate)")
        print(f"{'='*100}")
        print(f"  {'Threshold':>10} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
        print(f"  {'-'*10} {'-'*8} {'-'*8} {'-'*8} {'-'*7} {'-'*6} {'-'*6}")

        best_comp = 0
        best_th = None

        for th in thresholds:
            bt = Backtest(df, DirectionalChangeBull, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run(DC_THRESHOLD=th, RISK_PCT=0.015, USE_SMA50_GATE=True, USE_DC_EXIT=False)
            ret = stats['Return [%]']
            sharpe = stats['Sharpe Ratio']
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]']
            comp = compute_composite(ret, sharpe, dd, wr)

            marker = ""
            if comp > best_comp:
                best_comp = comp
                best_th = th
                marker = " <-- BEST"
            print(f"  {th:>10.2f}% {sharpe:>8.3f} {ret:>8.1f} {dd:>8.2f} {trades:>7} {wr:>6.1f} {comp:>6.1f}{marker}")

        print(f"\n  BEST threshold: {best_th}% (comp={best_comp:.1f})")

    # Second: best threshold per asset with risk sweep + DC exit + SMA50 gate variants
    print(f"\n\n{'='*100}")
    print("OPTIMIZATION: Best thresholds with risk/exit/gate variants on SOL")
    print(f"{'='*100}")

    df = data['SOL-USD-4h']
    print(f"  {'Config':<50} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
    print(f"  {'-'*50} {'-'*8} {'-'*8} {'-'*8} {'-'*7} {'-'*6} {'-'*6}")

    best_comp = 0
    best_cfg = None

    configs = []
    for th in [0.5, 0.75, 1.0, 1.5, 2.0]:
        for risk in [0.011, 0.015, 0.020]:
            for sma50 in [True, False]:
                for dc_exit in [False, True]:
                    configs.append({
                        'name': f'th={th}% r={risk} sma50={sma50} dc_exit={dc_exit}',
                        'DC_THRESHOLD': th, 'RISK_PCT': risk,
                        'USE_SMA50_GATE': sma50, 'USE_DC_EXIT': dc_exit
                    })

    for cfg in configs:
        bt = Backtest(df, DirectionalChangeBull, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run(
            DC_THRESHOLD=cfg['DC_THRESHOLD'],
            RISK_PCT=cfg['RISK_PCT'],
            USE_SMA50_GATE=cfg['USE_SMA50_GATE'],
            USE_DC_EXIT=cfg['USE_DC_EXIT'],
        )
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        comp = compute_composite(ret, sharpe, dd, wr)

        marker = ""
        if comp > best_comp:
            best_comp = comp
            best_cfg = cfg['name']
            marker = " <-- BEST"

        # Only print interesting results (comp > 40)
        if comp > 40 or marker:
            print(f"  {cfg['name']:<50} {sharpe:>8.3f} {ret:>8.1f} {dd:>8.2f} {trades:>7} {wr:>6.1f} {comp:>6.1f}{marker}")

    print(f"\n  BEST: {best_cfg} (comp={best_comp:.1f})")

    # Third: Walk-forward on best SOL config
    print(f"\n\n{'='*100}")
    print("WALK-FORWARD: Best SOL config vs ElasticMultiSignal baseline")
    print(f"{'='*100}")

    n = len(df)
    split = int(n * 0.7)
    train_df = df.iloc[:split]
    test_df = df.iloc[split:]
    print(f"Train: {train_df.index[0].date()} to {train_df.index[-1].date()} ({split} bars)")
    print(f"Test:  {test_df.index[0].date()} to {test_df.index[-1].date()} ({n-split} bars)\n")

    # Parse best config
    # Run top 3 configs
    wf_configs = [
        ('th=1.0% r=0.020 sma50=True', {'DC_THRESHOLD': 1.0, 'RISK_PCT': 0.020, 'USE_SMA50_GATE': True, 'USE_DC_EXIT': False}),
        ('th=1.5% r=0.020 sma50=True', {'DC_THRESHOLD': 1.5, 'RISK_PCT': 0.020, 'USE_SMA50_GATE': True, 'USE_DC_EXIT': False}),
        ('th=0.75% r=0.020 sma50=True', {'DC_THRESHOLD': 0.75, 'RISK_PCT': 0.020, 'USE_SMA50_GATE': True, 'USE_DC_EXIT': False}),
        ('th=1.0% r=0.015 sma50=True', {'DC_THRESHOLD': 1.0, 'RISK_PCT': 0.015, 'USE_SMA50_GATE': True, 'USE_DC_EXIT': False}),
        ('th=1.5% r=0.015 sma50=True', {'DC_THRESHOLD': 1.5, 'RISK_PCT': 0.015, 'USE_SMA50_GATE': True, 'USE_DC_EXIT': False}),
        ('th=1.0% r=0.015 sma50=False', {'DC_THRESHOLD': 1.0, 'RISK_PCT': 0.015, 'USE_SMA50_GATE': False, 'USE_DC_EXIT': False}),
        ('th=1.0% r=0.015 dc_exit=True', {'DC_THRESHOLD': 1.0, 'RISK_PCT': 0.015, 'USE_SMA50_GATE': True, 'USE_DC_EXIT': True}),
    ]

    for label, params in wf_configs:
        print(f"  --- {label} ---")
        for split_name, split_df in [("TRAIN", train_df), ("TEST", test_df)]:
            bt = Backtest(split_df, DirectionalChangeBull, cash=1_000_000, commission=0.0005, exclusive_orders=False)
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
