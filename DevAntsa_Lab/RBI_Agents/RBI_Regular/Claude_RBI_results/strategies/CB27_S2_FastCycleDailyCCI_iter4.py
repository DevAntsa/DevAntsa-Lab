"""
CB27_S2_FastCycleDailyCCI
CCI(10) on daily for 2-week cycles (vs CCI(20) = 4-week cycles in S1).
Faster oscillation -> more trade opportunities, closer to 4h "feel".
CCI-only entry (2% risk, no WR/ROC) for clean CCI period test.
Incorporates S1 findings: ADX<25, no slow CCI, shallower oversold.
CCI(20) slow filter instead of CCI(40) (proportionally faster).
Max hold 8/10 bars (2-week cycle = shorter recovery).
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
    # CCI-only entry (no WR/ROC for clean CCI period test)
    CCI_RISK = 0.02
    CCI_PERIOD = 10            # FAST: 2-week cycles (vs 20 = 4-week)

    MAX_UNITS = 2
    STOP_MULT = 1.5
    ADX_CEIL = 25              # Tighter (S1 finding)
    CCI_LOOKBACK = 5

    ATR_PCTILE_THRESH = 40

    # SMA TREND FILTER
    SMA_PERIOD = 50

    # CCI entry thresholds (shallower for daily, S1 finding)
    CCI_OVERSOLD_QUIET = -45
    CCI_RECOVERY_QUIET = -10
    CCI_OVERSOLD_VOL = -65
    CCI_RECOVERY_VOL = -15
    CCI_VELOCITY = 40          # CCI(10) moves faster, lower threshold
    CCI_VEL_BARS = 2

    # SLOW TREND FILTER (CCI(20) as slow for CCI(10) main)
    SLOW_CCI_PERIOD = 20
    SLOW_CCI_FLOOR = -999      # Disabled (S1 finding: slow CCI doesn't help on daily)

    # TIME-DECAY TRAILING STOP (shorter for 2-week cycles)
    QUIET_TRAIL_START = 2.0
    QUIET_TRAIL_END = 0.5
    QUIET_MAX_HOLD = 10
    VOL_TRAIL_START = 2.5
    VOL_TRAIL_END = 0.7
    VOL_MAX_HOLD = 12

    # HYBRID CCI+RSI EXITS (same normalized thresholds)
    QUIET_CCI_EXIT = 190
    QUIET_RSI_EXIT = 68
    VOL_CCI_EXIT = 260
    VOL_RSI_EXIT = 75

    BREAKEVEN_R = 0.8

    # ATR PROFIT TARGETS
    QUIET_ATR_TARGET = 1.5
    VOL_ATR_TARGET = 2.5

    # DYNAMIC MAX HOLD (winners)
    WINNER_EXTEND_QUIET = 15
    WINNER_EXTEND_VOL = 18
    WINNER_R_THRESH = 0.3

    # GRANULAR LOSER CUT (scaled for shorter hold)
    DEEP_LOSER_BAR = 4
    DEEP_LOSER_R = -0.9
    MOD_LOSER_BAR = 6
    MOD_LOSER_R = 0.0
    TREAD_LOSER_BAR = 99
    TREAD_LOSER_R = 0.3

    # THREE-STAGE PARTIAL PROFIT CASCADE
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

        # ---- EXIT LOGIC ----
        if self.position.is_long:
            self.bars_held += 1

            if self.entry_regime == "QUIET":
                trail_start = self.QUIET_TRAIL_START
                trail_end = self.QUIET_TRAIL_END
                base_max_hold = self.QUIET_MAX_HOLD
                cci_exit = self.QUIET_CCI_EXIT
                rsi_exit = self.QUIET_RSI_EXIT
                winner_extend = self.WINNER_EXTEND_QUIET
                atr_target = self.QUIET_ATR_TARGET
            else:
                trail_start = self.VOL_TRAIL_START
                trail_end = self.VOL_TRAIL_END
                base_max_hold = self.VOL_MAX_HOLD
                cci_exit = self.VOL_CCI_EXIT
                rsi_exit = self.VOL_RSI_EXIT
                winner_extend = self.WINNER_EXTEND_VOL
                atr_target = self.VOL_ATR_TARGET

            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0

            # DYNAMIC MAX HOLD (winners)
            if r_multiple > self.WINNER_R_THRESH:
                effective_max_hold = winner_extend
            else:
                effective_max_hold = base_max_hold
            if self.partial_stage > 0:
                effective_max_hold += self.PARTIAL_EXTEND_BARS

            # Time-decay trail
            decay_frac = min(self.bars_held / max(base_max_hold, 1), 1.0)
            trail_mult = trail_start - (trail_start - trail_end) * decay_frac
            new_trail = price - trail_mult * self.atr[-1]

            # Break-even
            if self.partial_stage > 0 or r_multiple >= self.BREAKEVEN_R:
                new_trail = max(new_trail, self.entry_price)
            self.trail_stop = max(self.trail_stop, new_trail)

            # ATR profit target
            current_atr = self.atr[-1]
            profit_in_atr = (price - self.entry_price) / max(current_atr, 0.001) if current_atr > 0 else 0

            # THREE-STAGE PARTIAL: stage 1
            if self.partial_stage == 0 and r_multiple >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
                self.trail_stop = max(self.trail_stop, self.entry_price)
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  PARTIAL_S1 {self.STAGE1_PORTION:.0%} | PL: {pl_pct:+.2f}% | R: {r_multiple:.2f} | Bars: {self.bars_held}")
                return

            # THREE-STAGE PARTIAL: stage 2
            if self.partial_stage == 1 and r_multiple >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  PARTIAL_S2 {self.STAGE2_PORTION:.0%}rem | PL: {pl_pct:+.2f}% | R: {r_multiple:.2f} | Bars: {self.bars_held}")
                return

            # THREE-STAGE PARTIAL: stage 3
            if self.partial_stage == 2 and r_multiple >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  PARTIAL_S3 {self.STAGE3_PORTION:.0%}rem | PL: {pl_pct:+.2f}% | R: {r_multiple:.2f} | Bars: {self.bars_held}")
                return

            # Full exit conditions
            exit_reason = None
            if price <= self.stop_price:
                exit_reason = "STOP"
            elif price <= self.trail_stop:
                exit_reason = "TRAIL"
            elif profit_in_atr >= atr_target:
                exit_reason = f"ATR_TARGET({atr_target:.1f}x)"
            elif self.cci[-1] > cci_exit:
                exit_reason = f"CCI>{cci_exit}"
            elif self.rsi[-1] > rsi_exit:
                exit_reason = f"RSI>{rsi_exit}"
            elif price < self.sma_trend[-1]:
                exit_reason = "SMA_TREND"
            # GRANULAR LOSER CUT
            elif self.bars_held >= self.DEEP_LOSER_BAR and r_multiple <= self.DEEP_LOSER_R:
                exit_reason = f"DEEP_CUT(bar{self.bars_held},R={r_multiple:.2f})"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_multiple <= self.MOD_LOSER_R:
                exit_reason = f"MOD_CUT(bar{self.bars_held},R={r_multiple:.2f})"
            elif self.bars_held >= effective_max_hold:
                exit_reason = f"MAX_HOLD({effective_max_hold})"

            if exit_reason:
                self.position.close()
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                stage_tag = f" [stage{self.partial_stage}]" if self.partial_stage > 0 else ""
                print(f"  EXIT {exit_reason}{stage_tag} | PL: {pl_pct:+.2f}% | Bars: {self.bars_held} | R: {r_multiple:.2f}")
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trail_stop = 0.0
                self.bars_held = 0
                self.units_filled = 0
                self.entry_atr = 0.0
                self.entry_regime = "QUIET"
                self.partial_stage = 0
            return

        # ---- ENTRY LOGIC (CCI-only) ----
        if self.units_filled >= self.MAX_UNITS:
            return
        if price <= self.sma_trend[-1]:
            return
        if self.adx[-1] >= self.ADX_CEIL:
            return
        atr_pct = self.atr_pctile[-1]
        if atr_pct < self.ATR_PCTILE_THRESH:
            regime = "QUIET"
        else:
            regime = "VOL"

        if self.slow_cci[-1] < self.SLOW_CCI_FLOOR:
            return

        # Check CCI signal
        signal = None
        if regime == "QUIET":
            cci_os, cci_rec = self.CCI_OVERSOLD_QUIET, self.CCI_RECOVERY_QUIET
        else:
            cci_os, cci_rec = self.CCI_OVERSOLD_VOL, self.CCI_RECOVERY_VOL
        if (self.cci_min5[-1] < cci_os and self.cci[-1] > cci_rec and
                (self.cci[-1] - self.cci_prev[-1]) >= self.CCI_VELOCITY):
            signal = "CCI"

        if signal is None:
            return

        atr_val = self.atr[-1]
        stop_dist = self.STOP_MULT * atr_val
        if stop_dist <= 0:
            return

        raw_size = self.CCI_RISK / (stop_dist / price)
        size = max(0.01, min(0.5, raw_size))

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
            print(f"  ENTRY [CCI({self.CCI_PERIOD})] | Price: {price:.2f} | Stop: {self.stop_price:.2f} | Risk: {self.CCI_RISK:.1%} | Regime: {regime}")


# ========== EXECUTION ==========
if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    RESULTS_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results'

    files = sorted(glob.glob(os.path.join(DATA_DIR, '*4h*.csv')))
    all_results = []

    for fpath in files:
        fname = os.path.basename(fpath)
        asset = fname.replace('.csv', '').replace('-4h', '')
        print(f"\n{'='*60}")
        print(f"  BACKTESTING: CB27_S2_FastCycleDailyCCI on {asset} (DAILY)")
        print(f"{'='*60}")

        # Load 4h data and resample to daily
        df_4h = pd.read_csv(fpath, parse_dates=['datetime'])
        df_4h = df_4h.rename(columns={
            'datetime': 'Date', 'open': 'Open', 'high': 'High',
            'low': 'Low', 'close': 'Close', 'volume': 'Volume'
        })
        df_4h = df_4h.set_index('Date')
        df_4h = df_4h[['Open', 'High', 'Low', 'Close', 'Volume']]

        # Resample 4h -> daily OHLCV
        df = df_4h.resample('D').agg({
            'Open': 'first',
            'High': 'max',
            'Low': 'min',
            'Close': 'last',
            'Volume': 'sum'
        }).dropna()

        print(f"  Resampled: {len(df_4h)} 4h bars -> {len(df)} daily bars")

        bt = Backtest(df, FastCycleDailyCCI, cash=1_000_000, commission=0.001, exclusive_orders=False)
        stats = bt.run()
        print(stats)

        all_results.append({
            'Strategy': 'CB27_S2_FastCycleDailyCCI',
            'Batch': 27,
            'Asset': asset + '-Daily',
            'Return%': round(stats['Return [%]'], 2),
            'Sharpe': round(stats['Sharpe Ratio'], 4) if pd.notna(stats['Sharpe Ratio']) else 0,
            'MaxDD%': round(stats['Max. Drawdown [%]'], 2),
            'Trades': stats['# Trades'],
            'WinRate%': round(stats['Win Rate [%]'], 2) if pd.notna(stats['Win Rate [%]']) else 0,
            'Expectancy%': round(stats['Expectancy [%]'], 2) if pd.notna(stats['Expectancy [%]']) else 0,
        })

    results_df = pd.DataFrame(all_results)
    csv_path = os.path.join(RESULTS_DIR, 'backtest_stats.csv')
    if os.path.exists(csv_path):
        results_df.to_csv(csv_path, mode='a', header=False, index=False)
    else:
        results_df.to_csv(csv_path, index=False)

    print("\n\n=== SUMMARY (DAILY CCI(10) FAST CYCLE) ===")
    for r in all_results:
        print(f"  {r['Asset']}: Ret={r['Return%']:.1f}%, S={r['Sharpe']:.2f}, DD={r['MaxDD%']:.1f}%, Trades={r['Trades']}, WR={r['WinRate%']:.1f}%")
