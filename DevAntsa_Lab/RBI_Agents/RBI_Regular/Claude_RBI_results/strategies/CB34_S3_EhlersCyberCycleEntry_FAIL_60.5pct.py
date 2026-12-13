"""
CB34_S3_EhlersCyberCycleEntry
Ehlers Cyber Cycle as standalone entry signal.
Cyber Cycle is a bandpass filter that extracts the dominant cycle from price.
Entry: cycle crosses from negative to positive (trough turning up).
Same exit architecture as record CB29_S2.
CRITICAL: exclusive_orders=False for partial close support.
"""
import pandas as pd
import numpy as np
import os
import glob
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
    return (tp - sma_tp) / (0.015 * mean_dev.clip(lower=0.0001))

def calc_atr_percentile(high, low, close, atr_period=14, pctile_window=100):
    atr = calc_atr(high, low, close, atr_period)
    return atr.rolling(pctile_window).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False)

def calc_sma(close, period=200):
    return pd.Series(close).rolling(period).mean()

def calc_cyber_cycle(close, alpha_period=20):
    """Ehlers Cyber Cycle indicator.
    Bandpass filter that extracts the dominant cycle component from price.
    Output oscillates around zero; crosses from - to + indicate cycle trough."""
    c = pd.Series(close, dtype=float)
    alpha = 2.0 / (alpha_period + 1)

    # 4-bar smoothing (Ehlers standard)
    smooth = (c + 2*c.shift(1) + 2*c.shift(2) + c.shift(3)) / 6.0

    cycle = np.zeros(len(c))
    for i in range(6, len(c)):
        s0 = smooth.iloc[i]
        s1 = smooth.iloc[i-1]
        s2 = smooth.iloc[i-2]
        if pd.isna(s0) or pd.isna(s1) or pd.isna(s2):
            cycle[i] = np.nan
            continue
        cycle[i] = ((1 - 0.5*alpha)**2 * (s0 - 2*s1 + s2) +
                    2*(1 - alpha) * cycle[i-1] -
                    (1 - alpha)**2 * cycle[i-2])
    return pd.Series(cycle, index=c.index)

def calc_cyber_cycle_shifted(close, alpha_period=20, shift=1):
    """Shifted Cyber Cycle for crossover detection."""
    cc = calc_cyber_cycle(close, alpha_period)
    return cc.shift(shift)


# ========== STRATEGY ==========

class EhlersCyberCycleEntry(Strategy):
    RISK_PCT = 0.02
    MAX_UNITS = 2
    STOP_MULT = 1.3
    ADX_CEIL = 28
    CYCLE_PERIOD = 20

    ATR_PCTILE_THRESH = 40

    # SLOW TREND FILTER
    SLOW_CCI_PERIOD = 60
    SLOW_CCI_FLOOR = -20

    # TIME-DECAY TRAILING STOP
    QUIET_TRAIL_START = 2.0
    QUIET_TRAIL_END = 0.5
    QUIET_MAX_HOLD = 12
    VOL_TRAIL_START = 2.5
    VOL_TRAIL_END = 0.7
    VOL_MAX_HOLD = 13

    # HYBRID CCI+RSI EXITS
    QUIET_CCI_EXIT = 190
    QUIET_RSI_EXIT = 68
    VOL_CCI_EXIT = 260
    VOL_RSI_EXIT = 75

    BREAKEVEN_R = 0.8
    QUIET_ATR_TARGET = 1.5
    VOL_ATR_TARGET = 2.5

    WINNER_EXTEND_QUIET = 18
    WINNER_EXTEND_VOL = 20
    WINNER_R_THRESH = 0.3

    DEEP_LOSER_BAR = 7
    DEEP_LOSER_R = -0.9
    MOD_LOSER_BAR = 10
    MOD_LOSER_R = 0.0

    STAGE1_R = 1.5
    STAGE1_PORTION = 0.35
    STAGE2_R = 2.5
    STAGE2_PORTION = 0.40
    STAGE3_R = 3.5
    STAGE3_PORTION = 0.50
    PARTIAL_EXTEND_BARS = 4

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, 20)
        self.atr_pctile = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, 14, 100)
        self.slow_cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, self.SLOW_CCI_PERIOD)

        # Cyber Cycle indicators
        self.cyber = self.I(calc_cyber_cycle, self.data.Close, self.CYCLE_PERIOD)
        self.cyber_prev = self.I(calc_cyber_cycle_shifted, self.data.Close, self.CYCLE_PERIOD, 1)

        self.entry_price = 0.0; self.stop_price = 0.0; self.trail_stop = 0.0
        self.bars_held = 0; self.units_filled = 0; self.entry_atr = 0.0
        self.entry_regime = "QUIET"; self.partial_stage = 0

    def next(self):
        if (self.atr[-1] is None or self.atr[-1] != self.atr[-1] or self.atr[-1] <= 0 or
            self.adx[-1] != self.adx[-1] or self.sma200[-1] != self.sma200[-1] or
            self.cci[-1] != self.cci[-1] or self.rsi[-1] != self.rsi[-1] or
            self.atr_pctile[-1] != self.atr_pctile[-1] or
            self.slow_cci[-1] != self.slow_cci[-1] or
            self.cyber[-1] != self.cyber[-1] or
            self.cyber_prev[-1] != self.cyber_prev[-1]):
            return

        price = self.data.Close[-1]

        # ---- EXIT LOGIC ---- (identical to record)
        if self.position.is_long:
            self.bars_held += 1
            if self.entry_regime == "QUIET":
                trail_start, trail_end, base_max_hold = self.QUIET_TRAIL_START, self.QUIET_TRAIL_END, self.QUIET_MAX_HOLD
                cci_exit, rsi_exit = self.QUIET_CCI_EXIT, self.QUIET_RSI_EXIT
                winner_extend, atr_target = self.WINNER_EXTEND_QUIET, self.QUIET_ATR_TARGET
            else:
                trail_start, trail_end, base_max_hold = self.VOL_TRAIL_START, self.VOL_TRAIL_END, self.VOL_MAX_HOLD
                cci_exit, rsi_exit = self.VOL_CCI_EXIT, self.VOL_RSI_EXIT
                winner_extend, atr_target = self.WINNER_EXTEND_VOL, self.VOL_ATR_TARGET

            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0
            effective_max_hold = winner_extend if r_multiple > self.WINNER_R_THRESH else base_max_hold
            if self.partial_stage > 0: effective_max_hold += self.PARTIAL_EXTEND_BARS

            decay_frac = min(self.bars_held / max(base_max_hold, 1), 1.0)
            trail_mult = trail_start - (trail_start - trail_end) * decay_frac
            new_trail = price - trail_mult * self.atr[-1]
            if self.partial_stage > 0 or r_multiple >= self.BREAKEVEN_R:
                new_trail = max(new_trail, self.entry_price)
            self.trail_stop = max(self.trail_stop, new_trail)

            profit_in_atr = (price - self.entry_price) / max(self.atr[-1], 0.001) if self.atr[-1] > 0 else 0

            if self.partial_stage == 0 and r_multiple >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION); self.partial_stage = 1
                self.trail_stop = max(self.trail_stop, self.entry_price)
                print(f"  PARTIAL_S1 | R: {r_multiple:.2f} | Bars: {self.bars_held}"); return
            if self.partial_stage == 1 and r_multiple >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION); self.partial_stage = 2
                print(f"  PARTIAL_S2 | R: {r_multiple:.2f} | Bars: {self.bars_held}"); return
            if self.partial_stage == 2 and r_multiple >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION); self.partial_stage = 3
                print(f"  PARTIAL_S3 | R: {r_multiple:.2f} | Bars: {self.bars_held}"); return

            exit_reason = None
            if price <= self.stop_price: exit_reason = "STOP"
            elif price <= self.trail_stop: exit_reason = "TRAIL"
            elif profit_in_atr >= atr_target: exit_reason = "ATR_TARGET"
            elif self.cci[-1] > cci_exit: exit_reason = "CCI_EXIT"
            elif self.rsi[-1] > rsi_exit: exit_reason = "RSI_EXIT"
            elif price < self.sma200[-1]: exit_reason = "SMA200"
            elif self.bars_held >= self.DEEP_LOSER_BAR and r_multiple <= self.DEEP_LOSER_R: exit_reason = "DEEP_CUT"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_multiple <= self.MOD_LOSER_R: exit_reason = "MOD_CUT"
            elif self.bars_held >= effective_max_hold: exit_reason = "MAX_HOLD"

            if exit_reason:
                self.position.close()
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  EXIT {exit_reason} | PL: {pl_pct:+.2f}% | Bars: {self.bars_held} | R: {r_multiple:.2f}")
                self.entry_price = 0.0; self.stop_price = 0.0; self.trail_stop = 0.0
                self.bars_held = 0; self.units_filled = 0; self.entry_atr = 0.0
                self.entry_regime = "QUIET"; self.partial_stage = 0
            return

        # ---- ENTRY: CYBER CYCLE CROSSOVER ----
        if self.units_filled >= self.MAX_UNITS: return
        if price <= self.sma200[-1]: return
        if self.adx[-1] >= self.ADX_CEIL: return
        if self.slow_cci[-1] < self.SLOW_CCI_FLOOR: return

        atr_pct = self.atr_pctile[-1]
        regime = "QUIET" if atr_pct < self.ATR_PCTILE_THRESH else "VOL"

        # Cyber Cycle crossover: was negative, now positive (trough turn)
        if self.cyber_prev[-1] < 0 and self.cyber[-1] > 0:
            atr_val = self.atr[-1]
            stop_dist = self.STOP_MULT * atr_val
            if stop_dist <= 0: return

            raw_size = self.RISK_PCT / (stop_dist / price)
            size = max(0.01, min(0.5, raw_size))

            if 0 < size < 1:
                self.buy(size=size)
                self.entry_price = price; self.entry_atr = atr_val
                self.stop_price = price - stop_dist
                self.trail_stop = price - (self.QUIET_TRAIL_START if regime == "QUIET" else self.VOL_TRAIL_START) * atr_val
                self.bars_held = 0; self.units_filled += 1
                self.entry_regime = regime; self.partial_stage = 0
                print(f"  ENTRY [CYBER] | Price: {price:.2f} | Cycle: {self.cyber[-1]:.4f} | PrevCycle: {self.cyber_prev[-1]:.4f} | Regime: {regime}")


# ========== EXECUTION ==========
if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    RESULTS_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results'

    files = sorted(glob.glob(os.path.join(DATA_DIR, '*4h*.csv')))
    all_results = []

    for fpath in files:
        fname = os.path.basename(fpath); asset = fname.replace('.csv', '')
        print(f"\n{'='*60}\n  BACKTESTING: EhlersCyberCycleEntry on {asset}\n{'='*60}")

        df = pd.read_csv(fpath, parse_dates=['datetime'])
        df = df.rename(columns={'datetime': 'Date', 'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
        df = df.set_index('Date'); df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()

        bt = Backtest(df, EhlersCyberCycleEntry, cash=1_000_000, commission=0.001, exclusive_orders=False)
        stats = bt.run(); print(stats)
        all_results.append({'Strategy': 'CB34_S3_EhlersCyberCycleEntry', 'Batch': 34, 'Asset': asset,
            'Return%': round(stats['Return [%]'], 2), 'Sharpe': round(stats['Sharpe Ratio'], 4) if pd.notna(stats['Sharpe Ratio']) else 0,
            'MaxDD%': round(stats['Max. Drawdown [%]'], 2), 'Trades': stats['# Trades'],
            'WinRate%': round(stats['Win Rate [%]'], 2) if pd.notna(stats['Win Rate [%]']) else 0,
            'Expectancy%': round(stats['Expectancy [%]'], 2) if pd.notna(stats['Expectancy [%]']) else 0})

    results_df = pd.DataFrame(all_results)
    csv_path = os.path.join(RESULTS_DIR, 'backtest_stats.csv')
    if os.path.exists(csv_path): results_df.to_csv(csv_path, mode='a', header=False, index=False)
    else: results_df.to_csv(csv_path, index=False)
    print("\n\n=== SUMMARY ===")
    for r in all_results:
        print(f"  {r['Asset']}: Ret={r['Return%']:.1f}%, S={r['Sharpe']:.2f}, DD={r['MaxDD%']:.1f}%, Trades={r['Trades']}, WR={r['WinRate%']:.1f}%")
