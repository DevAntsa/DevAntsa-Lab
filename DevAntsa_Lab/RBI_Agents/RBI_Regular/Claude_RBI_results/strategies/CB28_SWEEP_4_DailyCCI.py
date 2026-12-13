"""
CB28_SWEEP_4_DailyCCI
Grid sweep over CCI_PERIOD, ADX_CEIL, CCI_OVERSOLD_QUIET, QUIET_MAX_HOLD
Source: CB27_S2_FastCycleDailyCCI (baseline: S=1.22, +36%)
Fix: POSITION_CAP parameterized (was hardcoded 0.5)
CCI_OVERSOLD_VOL auto-set to CCI_OVERSOLD_QUIET - 20
Total: 5x4x3x4 = 240 combos (daily is fast)
"""
import pandas as pd
import numpy as np
import os
import itertools
import time
from backtesting import Backtest, Strategy

# ========== HELPER FUNCTIONS ==========

def calc_adx(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, abs(h-c.shift(1)), abs(l-c.shift(1))], axis=1).max(axis=1)
    plus_dm = ((h - h.shift(1)).clip(lower=0)).where((h - h.shift(1)) > (l.shift(1) - l), 0)
    minus_dm = ((l.shift(1) - l).clip(lower=0)).where((l.shift(1) - l) > (h - h.shift(1)), 0)
    atr = tr.rolling(period).mean()
    plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    return dx.rolling(period).mean()

def calc_atr(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, abs(h-c.shift(1)), abs(l-c.shift(1))], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def calc_cci(high, low, close, period=20):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tp = (h + l + c) / 3
    sma_tp = tp.rolling(period).mean()
    mean_dev = tp.rolling(period).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    cci = (tp - sma_tp) / (0.015 * mean_dev.clip(lower=0.0001))
    return cci

def calc_cci_min(high, low, close, period=20, lookback=5):
    cci = calc_cci(high, low, close, period)
    return cci.rolling(lookback).min()

def calc_cci_shift(high, low, close, period=20, shift=2):
    cci = calc_cci(high, low, close, period)
    return cci.shift(shift)

def calc_atr_percentile(high, low, close, atr_period=14, pctile_window=100):
    atr = calc_atr(high, low, close, atr_period)
    pctile = atr.rolling(pctile_window).apply(
        lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False
    )
    return pctile

def calc_sma(close, period=50):
    return pd.Series(close).rolling(period).mean()


# ========== STRATEGY ==========

class FastCycleDailyCCI(Strategy):
    CCI_RISK = 0.02
    CCI_PERIOD = 10
    POSITION_CAP = 0.5  # NEW: parameterized (was hardcoded 0.5)
    MAX_UNITS = 2
    STOP_MULT = 1.5
    ADX_CEIL = 28
    CCI_LOOKBACK = 5
    ATR_PCTILE_THRESH = 40
    SMA_PERIOD = 50
    CCI_OVERSOLD_QUIET = -45
    CCI_RECOVERY_QUIET = -10
    CCI_OVERSOLD_VOL = -65
    CCI_RECOVERY_VOL = -15
    CCI_VELOCITY = 40
    CCI_VEL_BARS = 2
    SLOW_CCI_PERIOD = 20
    SLOW_CCI_FLOOR = -999
    QUIET_TRAIL_START = 2.0
    QUIET_TRAIL_END = 0.5
    QUIET_MAX_HOLD = 8
    VOL_TRAIL_START = 2.5
    VOL_TRAIL_END = 0.7
    VOL_MAX_HOLD = 10
    QUIET_CCI_EXIT = 220
    QUIET_RSI_EXIT = 75
    VOL_CCI_EXIT = 290
    VOL_RSI_EXIT = 80
    BREAKEVEN_R = 0.8
    QUIET_ATR_TARGET = 1.5
    VOL_ATR_TARGET = 2.5
    WINNER_EXTEND_QUIET = 12
    WINNER_EXTEND_VOL = 14
    WINNER_R_THRESH = 0.3
    DEEP_LOSER_BAR = 4
    DEEP_LOSER_R = -0.9
    MOD_LOSER_BAR = 6
    MOD_LOSER_R = 0.0
    TREAD_LOSER_BAR = 99
    TREAD_LOSER_R = 0.3
    STAGE1_R = 1.5
    STAGE1_PORTION = 0.35
    STAGE2_R = 2.5
    STAGE2_PORTION = 0.40
    STAGE3_R = 3.5
    STAGE3_PORTION = 0.50
    PARTIAL_EXTEND_BARS = 3

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, self.CCI_PERIOD)
        self.cci_min5 = self.I(calc_cci_min, self.data.High, self.data.Low, self.data.Close, self.CCI_PERIOD, self.CCI_LOOKBACK)
        self.cci_prev = self.I(calc_cci_shift, self.data.High, self.data.Low, self.data.Close, self.CCI_PERIOD, self.CCI_VEL_BARS)
        self.atr_pctile = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, 14, 100)
        self.slow_cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, self.SLOW_CCI_PERIOD)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trail_stop = 0.0
        self.bars_held = 0
        self.units_filled = 0
        self.entry_atr = 0.0
        self.entry_regime = "QUIET"
        self.partial_stage = 0

    def next(self):
        if (self.atr[-1] is None or self.atr[-1] != self.atr[-1] or self.atr[-1] <= 0 or
            self.adx[-1] != self.adx[-1] or self.sma_trend[-1] != self.sma_trend[-1] or
            self.cci[-1] != self.cci[-1] or self.cci_min5[-1] != self.cci_min5[-1] or
            self.rsi[-1] != self.rsi[-1] or
            self.atr_pctile[-1] != self.atr_pctile[-1] or
            self.cci_prev[-1] != self.cci_prev[-1] or
            self.slow_cci[-1] != self.slow_cci[-1]):
            return

        price = self.data.Close[-1]

        if self.position.is_long:
            self.bars_held += 1
            if self.entry_regime == "QUIET":
                trail_start, trail_end, base_max_hold = self.QUIET_TRAIL_START, self.QUIET_TRAIL_END, self.QUIET_MAX_HOLD
                cci_exit, rsi_exit, winner_extend, atr_target = self.QUIET_CCI_EXIT, self.QUIET_RSI_EXIT, self.WINNER_EXTEND_QUIET, self.QUIET_ATR_TARGET
            else:
                trail_start, trail_end, base_max_hold = self.VOL_TRAIL_START, self.VOL_TRAIL_END, self.VOL_MAX_HOLD
                cci_exit, rsi_exit, winner_extend, atr_target = self.VOL_CCI_EXIT, self.VOL_RSI_EXIT, self.WINNER_EXTEND_VOL, self.VOL_ATR_TARGET

            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0
            effective_max_hold = winner_extend if r_multiple > self.WINNER_R_THRESH else base_max_hold
            if self.partial_stage > 0:
                effective_max_hold += self.PARTIAL_EXTEND_BARS

            decay_frac = min(self.bars_held / max(base_max_hold, 1), 1.0)
            trail_mult = trail_start - (trail_start - trail_end) * decay_frac
            new_trail = price - trail_mult * self.atr[-1]
            if self.partial_stage > 0 or r_multiple >= self.BREAKEVEN_R:
                new_trail = max(new_trail, self.entry_price)
            self.trail_stop = max(self.trail_stop, new_trail)

            current_atr = self.atr[-1]
            profit_in_atr = (price - self.entry_price) / max(current_atr, 0.001) if current_atr > 0 else 0

            if self.partial_stage == 0 and r_multiple >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
                self.trail_stop = max(self.trail_stop, self.entry_price)
                return
            if self.partial_stage == 1 and r_multiple >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
                return
            if self.partial_stage == 2 and r_multiple >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3
                return

            exit_reason = None
            if price <= self.stop_price:
                exit_reason = "STOP"
            elif price <= self.trail_stop:
                exit_reason = "TRAIL"
            elif profit_in_atr >= atr_target:
                exit_reason = "ATR_TARGET"
            elif self.cci[-1] > cci_exit:
                exit_reason = "CCI_EXIT"
            elif self.rsi[-1] > rsi_exit:
                exit_reason = "RSI_EXIT"
            elif price < self.sma_trend[-1]:
                exit_reason = "SMA_TREND"
            elif self.bars_held >= self.DEEP_LOSER_BAR and r_multiple <= self.DEEP_LOSER_R:
                exit_reason = "DEEP_CUT"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_multiple <= self.MOD_LOSER_R:
                exit_reason = "MOD_CUT"
            elif self.bars_held >= effective_max_hold:
                exit_reason = "MAX_HOLD"

            if exit_reason:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trail_stop = 0.0
                self.bars_held = 0
                self.units_filled = 0
                self.entry_atr = 0.0
                self.entry_regime = "QUIET"
                self.partial_stage = 0
            return

        # ---- ENTRY LOGIC ----
        if self.units_filled >= self.MAX_UNITS:
            return
        if price <= self.sma_trend[-1]:
            return
        if self.adx[-1] >= self.ADX_CEIL:
            return
        atr_pct = self.atr_pctile[-1]
        regime = "QUIET" if atr_pct < self.ATR_PCTILE_THRESH else "VOL"
        if self.slow_cci[-1] < self.SLOW_CCI_FLOOR:
            return

        if regime == "QUIET":
            cci_os, cci_rec = self.CCI_OVERSOLD_QUIET, self.CCI_RECOVERY_QUIET
        else:
            cci_os, cci_rec = self.CCI_OVERSOLD_VOL, self.CCI_RECOVERY_VOL
        if not (self.cci_min5[-1] < cci_os and self.cci[-1] > cci_rec and
                (self.cci[-1] - self.cci_prev[-1]) >= self.CCI_VELOCITY):
            return

        atr_val = self.atr[-1]
        stop_dist = self.STOP_MULT * atr_val
        if stop_dist <= 0:
            return
        raw_size = self.CCI_RISK / (stop_dist / price)
        size = max(0.01, min(self.POSITION_CAP, raw_size))  # FIXED: was min(0.5, raw_size)

        if 0 < size < 1:
            self.buy(size=size)
            self.entry_price = price
            self.entry_atr = atr_val
            self.stop_price = price - stop_dist
            if regime == "QUIET":
                self.trail_stop = price - self.QUIET_TRAIL_START * atr_val
            else:
                self.trail_stop = price - self.VOL_TRAIL_START * atr_val
            self.bars_held = 0
            self.units_filled += 1
            self.entry_regime = regime
            self.partial_stage = 0


# ========== SWEEP ==========
if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    SOL_FILE = os.path.join(DATA_DIR, 'SOL-USD-4h.csv')

    CCI_PERIOD_RANGE = [8, 9, 10, 11, 12]
    ADX_CEIL_RANGE = [25, 28, 30, 32]
    CCI_OS_QUIET_RANGE = [-35, -45, -55]
    QUIET_MH_RANGE = [6, 8, 10, 12]

    # Load 4h and resample to daily
    df_4h = pd.read_csv(SOL_FILE, parse_dates=['datetime'])
    df_4h = df_4h.rename(columns={'datetime': 'Date', 'open': 'Open', 'high': 'High',
                                  'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
    df_4h = df_4h.set_index('Date')[['Open', 'High', 'Low', 'Close', 'Volume']]
    df = df_4h.resample('D').agg({
        'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last', 'Volume': 'sum'
    }).dropna()
    print(f"Resampled: {len(df_4h)} 4h bars -> {len(df)} daily bars")

    combos = list(itertools.product(CCI_PERIOD_RANGE, ADX_CEIL_RANGE, CCI_OS_QUIET_RANGE, QUIET_MH_RANGE))
    total = len(combos)
    print(f"SWEEP 4: DailyCCI | {total} combos | SOL-Daily")
    print("="*90)

    results = []
    start = time.time()

    for i, (cci_p, adx_c, os_q, q_mh) in enumerate(combos):
        FastCycleDailyCCI.CCI_PERIOD = cci_p
        FastCycleDailyCCI.ADX_CEIL = adx_c
        FastCycleDailyCCI.CCI_OVERSOLD_QUIET = os_q
        FastCycleDailyCCI.CCI_OVERSOLD_VOL = os_q - 20  # Auto-derive
        FastCycleDailyCCI.QUIET_MAX_HOLD = q_mh

        bt = Backtest(df, FastCycleDailyCCI, cash=1_000_000, commission=0.001, exclusive_orders=False)
        stats = bt.run()

        sharpe = round(stats['Sharpe Ratio'], 4) if pd.notna(stats['Sharpe Ratio']) else 0
        ret = round(stats['Return [%]'], 2)
        dd = round(stats['Max. Drawdown [%]'], 2)
        trades = stats['# Trades']
        wr = round(stats['Win Rate [%]'], 2) if pd.notna(stats['Win Rate [%]']) else 0

        results.append({
            'CCI_PER': cci_p, 'ADX_CEIL': adx_c, 'CCI_OS_Q': os_q, 'QUIET_MH': q_mh,
            'Sharpe': sharpe, 'Return%': ret, 'MaxDD%': dd, 'Trades': trades, 'WinRate%': wr
        })

        if (i+1) % 30 == 0:
            elapsed = time.time() - start
            print(f"  {i+1}/{total} done ({elapsed:.0f}s)")

    elapsed = time.time() - start
    print(f"\nSweep complete: {total} combos in {elapsed:.0f}s\n")

    rdf = pd.DataFrame(results)

    print("="*90)
    print("TOP 10 BY SHARPE")
    print("="*90)
    top_s = rdf.nlargest(10, 'Sharpe')
    for _, r in top_s.iterrows():
        print(f"  CCI_P={r['CCI_PER']:.0f} ADX={r['ADX_CEIL']:.0f} OS_Q={r['CCI_OS_Q']:.0f} QMH={r['QUIET_MH']:.0f} | S={r['Sharpe']:.4f} Ret={r['Return%']:+.1f}% DD={r['MaxDD%']:.1f}% Tr={r['Trades']} WR={r['WinRate%']:.1f}%")

    print("\n" + "="*90)
    print("TOP 10 BY RETURN")
    print("="*90)
    top_r = rdf.nlargest(10, 'Return%')
    for _, r in top_r.iterrows():
        print(f"  CCI_P={r['CCI_PER']:.0f} ADX={r['ADX_CEIL']:.0f} OS_Q={r['CCI_OS_Q']:.0f} QMH={r['QUIET_MH']:.0f} | S={r['Sharpe']:.4f} Ret={r['Return%']:+.1f}% DD={r['MaxDD%']:.1f}% Tr={r['Trades']} WR={r['WinRate%']:.1f}%")

    bl = rdf[(rdf['CCI_PER']==10) & (rdf['ADX_CEIL']==28) & (rdf['CCI_OS_Q']==-45) & (rdf['QUIET_MH']==8)]
    if not bl.empty:
        r = bl.iloc[0]
        print(f"\nBASELINE: CCI_P={r['CCI_PER']:.0f} ADX={r['ADX_CEIL']:.0f} OS_Q={r['CCI_OS_Q']:.0f} QMH={r['QUIET_MH']:.0f} | S={r['Sharpe']:.4f} Ret={r['Return%']:+.1f}% DD={r['MaxDD%']:.1f}% Tr={r['Trades']} WR={r['WinRate%']:.1f}%")

    print("\n" + "="*90)
    print("FULL RESULTS (sorted by Sharpe desc)")
    print("="*90)
    print(rdf.sort_values('Sharpe', ascending=False).to_string(index=False))
