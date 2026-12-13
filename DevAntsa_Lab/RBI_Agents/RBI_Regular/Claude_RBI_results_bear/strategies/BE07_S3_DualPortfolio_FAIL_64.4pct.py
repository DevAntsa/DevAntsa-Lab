"""
BE07_S3_DualPortfolio -- Test running RECORD #5 (multi-signal) alongside
MACDDecay as TWO INDEPENDENT strategies on the SAME data.

Question: Does MACDDecay add diversification value to the bear portfolio?
If it trades on different candles than the 3 existing signals, it provides
uncorrelated returns.

Test approach:
1. Run RECORD #5 (3 signals) on ETH -- get trade-level results
2. Run MACDDecay independently on ETH -- get trade-level results
3. Simulate combined equity curve with separate capital allocation
   (e.g., 60% to Record, 40% to MACD)
4. Measure combined Sharpe, Return, DD

Also: Run MACDDecay standalone with RECORD #5 exit architecture
(it was developed with B3 exits but not the B6 sweep params).
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import importlib.util
import warnings
warnings.filterwarnings('ignore')


# -- Helper functions ----------------------------------------------------------

def calc_sma(data, period):
    s = pd.Series(data)
    return s.rolling(period, min_periods=period).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    return tr.rolling(period, min_periods=period).mean()

def calc_atr_percentile(high, low, close, atr_period=14, lookback=100):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period, min_periods=atr_period).mean()
    pct = atr.rolling(lookback, min_periods=lookback).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1])
    return pct

def calc_roc(data, period=10):
    s = pd.Series(data)
    return ((s - s.shift(period)) / s.shift(period)) * 100

def calc_roc_long(data, period):
    s = pd.Series(data)
    return ((s - s.shift(period)) / s.shift(period)) * 100

def calc_shifted_low(low, shift_bars):
    s = pd.Series(low)
    return s.shift(shift_bars)

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)

def calc_macd_histogram(close, fast=12, slow=26, signal=9):
    c = pd.Series(close)
    ema_fast = c.ewm(span=fast, min_periods=fast).mean()
    ema_slow = c.ewm(span=slow, min_periods=slow).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, min_periods=signal).mean()
    histogram = macd_line - signal_line
    return histogram

def calc_macd_histogram_shifted(close, fast, slow, signal, shift):
    hist = calc_macd_histogram(close, fast, slow, signal)
    return hist.shift(shift)


# -- MACDDecay Strategy (standalone with RECORD #5 exit params) ----------------

class MACDDecayBear(Strategy):
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    POS_CAP = 0.5
    VOL_THRESHOLD = 0.5

    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    # RECORD #5 exit params (sweep-optimized)
    QUIET_MAX_HOLD = 10
    VOL_MAX_HOLD = 9
    QUIET_TRAIL_START = 1.5
    QUIET_TRAIL_END = 0.3
    VOL_TRAIL_START = 2.0
    VOL_TRAIL_END = 0.3
    QUIET_ATR_TARGET = 1.5
    VOL_ATR_TARGET = 2.5
    BE_R = 1.2

    DEEP_LOSER_BAR = 3
    DEEP_LOSER_R = -0.7
    MOD_LOSER_BAR = 6
    MOD_LOSER_R = -0.2
    MILD_LOSER_BAR = 9
    MILD_LOSER_R = 0.0

    PARTIAL1_R = 0.3
    PARTIAL1_PCT = 0.30
    PARTIAL2_R = 1.2
    PARTIAL2_PCT = 0.35
    PARTIAL3_R = 2.0
    PARTIAL3_PCT = 0.45

    # MACD entry params (from B5 S3 best: struct 10, risk 0.015)
    RISK_PCT = 0.012          # Match RECORD #5 risk level
    STOP_MULT = 1.2           # Match RECORD #5 stop
    MACD_FAST = 12
    MACD_SLOW = 26
    MACD_SIGNAL = 9
    STRUCT_SHIFT = 10
    VOL_RATIO = 2.0
    VOL_LB = 20

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.macd_hist = self.I(calc_macd_histogram, self.data.Close, self.MACD_FAST, self.MACD_SLOW, self.MACD_SIGNAL)
        self.macd_hist_prev = self.I(calc_macd_histogram_shifted, self.data.Close, self.MACD_FAST, self.MACD_SLOW, self.MACD_SIGNAL, 1)
        self.struct_low = self.I(calc_shifted_low, self.data.Low, self.STRUCT_SHIFT)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_LB)

        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False

    def _get_regime_scale(self):
        roc_l = self.roc_long[-1]
        if roc_l != roc_l:
            return 1.0
        if roc_l > self.REGIME_BULL_THRESH:
            return self.REGIME_SCALE
        return 1.0

    def next(self):
        price = self.data.Close[-1]
        high = self.data.High[-1]
        atr = self.atr[-1]

        if atr != atr or atr <= 0:
            return
        if self.sma200[-1] != self.sma200[-1]:
            return

        atr_p = self.atr_pct[-1]
        is_volatile = (atr_p == atr_p and atr_p >= self.VOL_THRESHOLD)
        max_hold = self.VOL_MAX_HOLD if is_volatile else self.QUIET_MAX_HOLD
        trail_start = self.VOL_TRAIL_START if is_volatile else self.QUIET_TRAIL_START
        trail_end = self.VOL_TRAIL_END if is_volatile else self.QUIET_TRAIL_END
        atr_target = self.VOL_ATR_TARGET if is_volatile else self.QUIET_ATR_TARGET

        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else (self.initial_stop - self.entry_price)
            if risk <= 0:
                risk = atr * 1.2
            r_mult = (self.entry_price - price) / risk

            if high >= self.trail_stop:
                self.position.close()
                self._reset()
                return

            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                self.position.close()
                self._reset()
                return
            if self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
                self.position.close()
                self._reset()
                return
            if self.bars_held >= self.MILD_LOSER_BAR and r_mult <= self.MILD_LOSER_R:
                self.position.close()
                self._reset()
                return

            if self.bars_held >= max_hold:
                self.position.close()
                self._reset()
                return

            profit_pts = self.entry_price - price
            if profit_pts > atr_target * atr:
                self.position.close()
                self._reset()
                return

            if r_mult >= self.PARTIAL3_R and not self.partial3_done:
                self.position.close(portion=self.PARTIAL3_PCT)
                self.partial3_done = True
            elif r_mult >= self.PARTIAL2_R and not self.partial2_done:
                self.position.close(portion=self.PARTIAL2_PCT)
                self.partial2_done = True
            elif r_mult >= self.PARTIAL1_R and not self.partial1_done:
                self.position.close(portion=self.PARTIAL1_PCT)
                self.partial1_done = True

            if r_mult >= self.BE_R:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (trail_end - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail
            return

        if price >= self.sma200[-1]:
            return

        regime_scale = self._get_regime_scale()

        # MACD histogram declining (momentum deceleration)
        hist = self.macd_hist[-1]
        hist_prev = self.macd_hist_prev[-1]
        if hist != hist or hist_prev != hist_prev:
            return
        if hist >= hist_prev:  # Not declining
            return
        if hist >= 0:          # Must be negative (bearish)
            return

        # Structural breakdown
        struct_ref = self.struct_low[-1]
        if struct_ref != struct_ref or price >= struct_ref:
            return

        # Volume confirmation
        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_RATIO:
            return

        # Open short
        risk_pct = self.RISK_PCT * regime_scale
        stop_dist = atr * self.STOP_MULT
        if stop_dist <= 0:
            return
        raw_size = risk_pct / (stop_dist / price)
        size = max(0.01, min(self.POS_CAP, raw_size))
        self.sell(size=size)
        self.entry_price = price
        self.initial_stop = price + stop_dist
        self.trail_stop = self.initial_stop
        self.risk_per_unit = stop_dist
        self.bars_held = 0
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False

    def _reset(self):
        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False


# -- Execution -----------------------------------------------------------------

def calc_composite(sharpe, ret, dd, wr):
    s_n = min(max(sharpe if sharpe == sharpe else 0, 0), 2.0) / 2.0
    r_n = min(max(ret, 0), 50.0) / 50.0
    d_n = 1.0 - min(abs(dd), 50.0) / 50.0
    w_n = min(max(wr if wr == wr else 0, 0), 100.0) / 100.0
    return (0.45 * s_n + 0.25 * r_n + 0.20 * d_n + 0.10 * w_n) * 100


if __name__ == '__main__':
    data_dir = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    strat_dir = os.path.dirname(os.path.abspath(__file__))

    assets = ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']

    # First: Run MACDDecay standalone with RECORD #5 params on all assets
    print("=" * 70)
    print("PART 1: MACDDecay standalone with RECORD #5 exit params")
    print("=" * 70)

    for asset_file in assets:
        filepath = os.path.join(data_dir, asset_file)
        if not os.path.exists(filepath):
            continue
        df = pd.read_csv(filepath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        bt = Backtest(df, MACDDecayBear, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        exp = stats['Expectancy [%]']

        comp = calc_composite(sharpe, ret, dd, wr)
        print(f"\n{asset_file}: S={sharpe:.4f}" if sharpe == sharpe else f"\n{asset_file}: S=NaN", end="")
        print(f" Ret={ret:.1f}% DD={dd:.1f}% Tr={trades} WR={wr:.1f}% Comp={comp:.1f}")

    # Second: Load RECORD #5 and run it
    print("\n" + "=" * 70)
    print("PART 2: RECORD #5 (SweepRecord) for comparison")
    print("=" * 70)

    record_path = os.path.join(strat_dir, "BE06_S2_SweepRecord_RECORD_67.5pct.py")
    spec = importlib.util.spec_from_file_location("record_mod", record_path)
    record_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(record_mod)
    RecordClass = record_mod.SweepRecord

    for asset_file in assets:
        filepath = os.path.join(data_dir, asset_file)
        if not os.path.exists(filepath):
            continue
        df = pd.read_csv(filepath)
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        bt = Backtest(df, RecordClass, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']

        comp = calc_composite(sharpe, ret, dd, wr)
        print(f"\n{asset_file}: S={sharpe:.4f}" if sharpe == sharpe else f"\n{asset_file}: S=NaN", end="")
        print(f" Ret={ret:.1f}% DD={dd:.1f}% Tr={trades} WR={wr:.1f}% Comp={comp:.1f}")

    # Third: Simulated combined portfolio (60/40 capital split)
    # Run both strategies on ETH, get equity curves, combine
    print("\n" + "=" * 70)
    print("PART 3: Combined portfolio simulation on ETH-4h")
    print("=" * 70)

    filepath = os.path.join(data_dir, 'ETH-USD-4h.csv')
    df = pd.read_csv(filepath)
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    # Record with 60% capital
    bt_rec = Backtest(df, RecordClass, cash=600_000, commission=0.0005, exclusive_orders=False)
    stats_rec = bt_rec.run()

    # MACD with 40% capital
    bt_macd = Backtest(df, MACDDecayBear, cash=400_000, commission=0.0005, exclusive_orders=False)
    stats_macd = bt_macd.run()

    # Get equity curves
    eq_rec = stats_rec['_equity_curve']['Equity']
    eq_macd = stats_macd['_equity_curve']['Equity']

    # Align indices and combine
    combined_eq = eq_rec + eq_macd
    combined_ret = (combined_eq.iloc[-1] / combined_eq.iloc[0] - 1) * 100
    combined_dd = ((combined_eq / combined_eq.cummax()) - 1).min() * 100

    # Combined daily returns for Sharpe calculation
    combined_daily_ret = combined_eq.pct_change().dropna()
    combined_sharpe = (combined_daily_ret.mean() / combined_daily_ret.std()) * np.sqrt(252 * 6)  # 6 4h-bars per day

    combined_trades = stats_rec['# Trades'] + stats_macd['# Trades']

    # Estimate combined WR from weighted trades
    wr_rec = stats_rec['Win Rate [%]'] if stats_rec['Win Rate [%]'] == stats_rec['Win Rate [%]'] else 0
    wr_macd = stats_macd['Win Rate [%]'] if stats_macd['Win Rate [%]'] == stats_macd['Win Rate [%]'] else 0
    tr_rec = stats_rec['# Trades']
    tr_macd = stats_macd['# Trades']
    combined_wr = (wr_rec * tr_rec + wr_macd * tr_macd) / max(combined_trades, 1)

    combined_comp = calc_composite(combined_sharpe, combined_ret, combined_dd, combined_wr)

    print(f"\nRecord (60% cap): S={stats_rec['Sharpe Ratio']:.4f} Ret={stats_rec['Return [%]']:.1f}% DD={stats_rec['Max. Drawdown [%]']:.1f}% Tr={stats_rec['# Trades']}")
    print(f"MACD (40% cap):   S={stats_macd['Sharpe Ratio']:.4f} Ret={stats_macd['Return [%]']:.1f}% DD={stats_macd['Max. Drawdown [%]']:.1f}% Tr={stats_macd['# Trades']}")
    print(f"\nCOMBINED (60/40): S={combined_sharpe:.4f} Ret={combined_ret:.1f}% DD={combined_dd:.1f}% Tr={combined_trades} WR={combined_wr:.1f}% Comp={combined_comp:.1f}")

    # Also test 70/30 and 50/50 splits
    for rec_pct, macd_pct in [(70, 30), (50, 50)]:
        bt_r = Backtest(df, RecordClass, cash=rec_pct * 10_000, commission=0.0005, exclusive_orders=False)
        bt_m = Backtest(df, MACDDecayBear, cash=macd_pct * 10_000, commission=0.0005, exclusive_orders=False)
        s_r = bt_r.run()
        s_m = bt_m.run()
        eq_r = s_r['_equity_curve']['Equity']
        eq_m = s_m['_equity_curve']['Equity']
        ceq = eq_r + eq_m
        cret = (ceq.iloc[-1] / ceq.iloc[0] - 1) * 100
        cdd = ((ceq / ceq.cummax()) - 1).min() * 100
        cdr = ceq.pct_change().dropna()
        cs = (cdr.mean() / cdr.std()) * np.sqrt(252 * 6)
        ctr = s_r['# Trades'] + s_m['# Trades']
        wr_r_val = s_r['Win Rate [%]'] if s_r['Win Rate [%]'] == s_r['Win Rate [%]'] else 0
        wr_m_val = s_m['Win Rate [%]'] if s_m['Win Rate [%]'] == s_m['Win Rate [%]'] else 0
        cwr = (wr_r_val * s_r['# Trades'] + wr_m_val * s_m['# Trades']) / max(ctr, 1)
        cc = calc_composite(cs, cret, cdd, cwr)
        print(f"COMBINED ({rec_pct}/{macd_pct}): S={cs:.4f} Ret={cret:.1f}% DD={cdd:.1f}% Tr={ctr} WR={cwr:.1f}% Comp={cc:.1f}")
