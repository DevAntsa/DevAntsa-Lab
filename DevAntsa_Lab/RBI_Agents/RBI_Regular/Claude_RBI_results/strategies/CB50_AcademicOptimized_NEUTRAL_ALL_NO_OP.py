"""
CB50 — CB49_v14 AcademicOptimized
Applies 2024 academic findings to CB49_v14 RegimeRiderPyramid:

S1 Duration-dependent regime exit (Zakamulin & Giner 2024):
    Regime-exit threshold shrinks linearly from 3% at day 0 to 0% at day 60+
    of regime age (bars_in_regime). Tightens exit as regime ages.

S2 Academic pyramid spacing (Shi & Lian 2025, Concretum):
    Pyramid adds only on crossing NEW 2R thresholds (+2R, +4R, +6R), not
    every bar above 1R. Standard: "2x initial risk increment between adds."

S3 Combined S1 + S2: stack both improvements.

Baseline v14: BTC +57%, ETH +31%, SOL +123% (Sharpe 1.29 / 0.68 / 1.19, SOL DD -10.9%).
Target: Sharpe +, same-or-higher return, SOL DD -> ~-7% (CFT-deployable).
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
FNG_PATH = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\fng_history.csv'

BTC_SUPPLY = 19_700_000
ETH_SUPPLY = 120_000_000
SOL_SUPPLY = 575_000_000


def calc_atr(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, (h-c.shift(1)).abs(), (l-c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()


def build_macro_df():
    btc = pd.read_csv(os.path.join(DATA_DIR, 'BTC-USD-4h.csv'), parse_dates=['datetime']).rename(
        columns={'datetime': 'Date', 'close': 'Close', 'volume': 'Volume'}).set_index('Date').sort_index()
    eth = pd.read_csv(os.path.join(DATA_DIR, 'ETH-USD-4h.csv'), parse_dates=['datetime']).rename(
        columns={'datetime': 'Date', 'close': 'Close'}).set_index('Date').sort_index()
    sol = pd.read_csv(os.path.join(DATA_DIR, 'SOL-USD-4h.csv'), parse_dates=['datetime']).rename(
        columns={'datetime': 'Date', 'close': 'Close'}).set_index('Date').sort_index()

    idx = btc.index
    mc = (btc['Close'].reindex(idx).ffill() * BTC_SUPPLY
          + eth['Close'].reindex(idx).ffill() * ETH_SUPPLY
          + sol['Close'].reindex(idx).ffill() * SOL_SUPPLY)
    mc_daily = mc.resample('1D').last()
    mc_sma200_daily = mc_daily.rolling(200).mean()
    daily_idx = idx.floor('D')
    mc_sma200_4h = pd.Series(mc_sma200_daily.reindex(daily_idx).values, index=idx).ffill()
    mc_dist = (mc - mc_sma200_4h) / mc_sma200_4h

    btc_vol_day = btc['Volume'].resample('1D').sum()
    btc_vol_sma50 = btc_vol_day.rolling(50).mean()
    btc_vol_ratio = pd.Series((btc_vol_day / btc_vol_sma50).reindex(daily_idx).values, index=idx).ffill()

    fng = pd.read_csv(FNG_PATH, parse_dates=['date']).set_index('date').sort_index()
    fng_4h = pd.Series(fng['fng'].reindex(daily_idx).values, index=idx).ffill()

    return pd.DataFrame({
        'MC_DIST': mc_dist.values,
        'BTC_VOL_RATIO': btc_vol_ratio.values,
        'FNG': fng_4h.values,
    }, index=idx)


def build_asset_df(asset_key, macro_df):
    df = pd.read_csv(os.path.join(DATA_DIR, f"{asset_key}-USD-4h.csv"), parse_dates=['datetime']).rename(
        columns={'datetime': 'Date', 'open': 'Open', 'high': 'High',
                 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}).set_index('Date')
    df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()
    df = df.join(macro_df, how='left').ffill()
    return df.dropna(subset=['MC_DIST', 'BTC_VOL_RATIO', 'FNG'])


class CB50Optimized(Strategy):
    # Macro gates (unchanged from CB49_v14)
    MC_LOW = -0.05
    MC_HIGH = 0.10
    VOL_MIN = 1.20
    FNG_LOW = 40
    FNG_HIGH = 70

    # v14 base params
    RISK_PCT = 0.025
    MAX_UNITS = 3
    POS_CAP = 0.5
    STOP_MULT = 2.5
    TRAIL_MULT = 3.5
    MAX_HOLD = 500
    BE_R = 0.8
    COOLDOWN_BARS = 0
    CONTINUOUS_ENTRY = True

    # S1: Duration-dependent regime exit
    DURATION_DEPENDENT_EXIT = False      # toggle
    REGIME_EXIT_MAX_THRESH = 0.03        # at regime age 0 days
    REGIME_EXIT_MIN_THRESH = 0.005       # at regime age >= 60 days
    REGIME_MAX_AGE_DAYS = 60
    STATIC_EXIT_THRESH = 0.03            # used when DURATION_DEPENDENT_EXIT=False

    # S2: Pyramid at 2R increments
    PYRAMID_2R_MODE = False              # toggle: True = +2R/+4R/+6R, False = every bar > 1R

    def init(self):
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.highest = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.cooldown = 0
        self.units_filled = 0
        self.next_pyramid_r = 2.0  # for S2 academic pyramid spacing
        # Regime tracking (reset when MC leaves recovery zone)
        self.bars_in_regime = 0

    def _macro_gates_ok(self):
        d = self.data.MC_DIST[-1]
        v = self.data.BTC_VOL_RATIO[-1]
        f = self.data.FNG[-1]
        if any(x != x for x in [d, v, f]):
            return False
        return (self.MC_LOW <= d <= self.MC_HIGH
                and v >= self.VOL_MIN
                and self.FNG_LOW <= f <= self.FNG_HIGH)

    def _in_mc_recovery_zone(self):
        d = self.data.MC_DIST[-1]
        if d != d:
            return False
        return (self.MC_LOW <= d <= self.MC_HIGH)

    def _should_enter(self):
        if not self._macro_gates_ok():
            return False
        return self.CONTINUOUS_ENTRY

    def _regime_exit_threshold(self):
        """Duration-dependent threshold. Shrinks from MAX at age 0 to MIN at age>=MAX_AGE."""
        if not self.DURATION_DEPENDENT_EXIT:
            return self.STATIC_EXIT_THRESH
        days_in_regime = self.bars_in_regime / 6.0  # 6 bars/day on 4h
        frac = min(days_in_regime / self.REGIME_MAX_AGE_DAYS, 1.0)
        return self.REGIME_EXIT_MAX_THRESH - (self.REGIME_EXIT_MAX_THRESH - self.REGIME_EXIT_MIN_THRESH) * frac

    def next(self):
        atr = self.atr[-1]
        if atr != atr or atr <= 0 or self.sma200[-1] != self.sma200[-1]:
            return
        price = self.data.Close[-1]

        # Track regime age
        if self._in_mc_recovery_zone():
            self.bars_in_regime += 1
        else:
            self.bars_in_regime = 0

        if self.cooldown > 0:
            self.cooldown -= 1

        if self.position:
            self.bars_held += 1
            if price > self.highest:
                self.highest = price
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
            if r_mult >= self.BE_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            trail = self.highest - self.TRAIL_MULT * atr
            if trail > self.stop_price:
                self.stop_price = trail

            # Pyramid logic
            if self.PYRAMID_2R_MODE:
                # S2: add only when r_mult CROSSES a new 2R threshold
                if (self.units_filled < self.MAX_UNITS
                        and r_mult >= self.next_pyramid_r
                        and self._macro_gates_ok()):
                    stop_dist = self.STOP_MULT * atr
                    raw_size = self.RISK_PCT / (stop_dist / price)
                    size = max(0.01, min(self.POS_CAP * 0.5, raw_size * 0.5))
                    if 0 < size < 1:
                        self.buy(size=size)
                        self.units_filled += 1
                        self.next_pyramid_r += 2.0
            else:
                # v14 baseline: add every bar while r_mult > 1.0 and gates ok
                if (self.units_filled < self.MAX_UNITS and r_mult > 1.0
                        and self._macro_gates_ok()):
                    stop_dist = self.STOP_MULT * atr
                    raw_size = self.RISK_PCT / (stop_dist / price)
                    size = max(0.01, min(self.POS_CAP * 0.5, raw_size * 0.5))
                    if 0 < size < 1:
                        self.buy(size=size)
                        self.units_filled += 1

            # Regime-exit check (with duration-dependent threshold if S1 enabled)
            d = self.data.MC_DIST[-1]
            exit_thresh = self._regime_exit_threshold()
            regime_exit = (d == d and d < self.MC_LOW - exit_thresh)

            if self.bars_held >= self.MAX_HOLD or self.data.Low[-1] <= self.stop_price or regime_exit:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.highest = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.cooldown = self.COOLDOWN_BARS
                self.units_filled = 0
                self.next_pyramid_r = 2.0
            return

        if self.cooldown > 0:
            return
        if price <= self.sma200[-1]:
            return
        if not self._should_enter():
            return

        stop_dist = self.STOP_MULT * atr
        if stop_dist <= 0:
            return
        raw_size = self.RISK_PCT / (stop_dist / price)
        size = max(0.01, min(self.POS_CAP, raw_size))
        if 0 < size < 1:
            self.buy(size=size)
            self.entry_price = price
            self.stop_price = price - stop_dist
            self.highest = price
            self.bars_held = 0
            self.initial_risk = stop_dist
            self.units_filled = 1
            self.next_pyramid_r = 2.0


if __name__ == "__main__":
    print("=" * 70)
    print("  CB50 Academic-Optimized -- 3 variants on CB49_v14 base")
    print("=" * 70)

    macro = build_macro_df()
    data = {a: build_asset_df(a, macro) for a in ['BTC', 'ETH', 'SOL']}

    # baseline = v14 as-is; S1 = duration-dependent exit; S2 = 2R pyramid; S3 = both
    configs = [
        ('v14 baseline',        False, False),
        ('S1 duration-exit',    True,  False),
        ('S2 pyramid-2R',       False, True),
        ('S3 S1+S2 combined',   True,  True),
        ('S4 aggressive-S1 (shrink to -3% by day 30)', True, False),
    ]

    results = []
    for label, dur_exit, pyr_2r in configs:
        CB50Optimized.DURATION_DEPENDENT_EXIT = dur_exit
        CB50Optimized.PYRAMID_2R_MODE = pyr_2r
        # Default tuning
        CB50Optimized.REGIME_EXIT_MAX_THRESH = 0.03
        CB50Optimized.REGIME_EXIT_MIN_THRESH = 0.005
        CB50Optimized.REGIME_MAX_AGE_DAYS = 60
        if 'S4' in label:
            # Aggressive variant: shrink to NEGATIVE threshold (exit while still in band)
            CB50Optimized.REGIME_EXIT_MAX_THRESH = 0.03
            CB50Optimized.REGIME_EXIT_MIN_THRESH = -0.03  # exits 3% INSIDE band
            CB50Optimized.REGIME_MAX_AGE_DAYS = 30
        print(f"\n{'='*70}\n  {label}  (dur_exit={dur_exit}, pyr_2r={pyr_2r})\n{'='*70}")
        for a in ['BTC', 'ETH', 'SOL']:
            bt = Backtest(data[a], CB50Optimized, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run()
            ret = stats['Return [%]']
            sh = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
            print(f"  {a}: Ret={ret:+.1f}%, S={sh:.2f}, DD={dd:.1f}%, T={trades}, WR={wr:.1f}%")
            results.append({'config': label, 'asset': a, 'return': ret, 'sharpe': sh,
                           'dd': dd, 'trades': trades, 'wr': wr})

    # DELTA vs v14 baseline
    print(f"\n\n=== DELTAS vs v14 baseline ===")
    base_map = {r['asset']: r for r in results if r['config'] == 'v14 baseline'}
    for cfg in ['S1 duration-exit', 'S2 pyramid-2R', 'S3 S1+S2 combined', 'S4 aggressive-S1 (shrink to -3% by day 30)']:
        print(f"\n  {cfg}:")
        for a in ['BTC', 'ETH', 'SOL']:
            new = next(r for r in results if r['config'] == cfg and r['asset'] == a)
            base = base_map[a]
            d_ret = new['return'] - base['return']
            d_sh = new['sharpe'] - base['sharpe']
            d_dd = new['dd'] - base['dd']
            d_t = new['trades'] - base['trades']
            print(f"    {a}: Ret {base['return']:+.1f}% -> {new['return']:+.1f}% ({d_ret:+.1f}),  "
                  f"S {base['sharpe']:.2f} -> {new['sharpe']:.2f} ({d_sh:+.2f}),  "
                  f"DD {base['dd']:.1f}% -> {new['dd']:.1f}% ({d_dd:+.1f}pp),  "
                  f"T {base['trades']} -> {new['trades']} ({d_t:+d})")
