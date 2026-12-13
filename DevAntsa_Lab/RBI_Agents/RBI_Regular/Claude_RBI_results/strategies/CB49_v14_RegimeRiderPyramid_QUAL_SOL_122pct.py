"""
CB49 — Recovery Zone Breakout AMPLIFIED
Builds on CB47_S3 (MultiMacroComposite) — same signal, higher-throughput mechanics.

CB47 baseline (per asset over 5yr):
- BTC: +24%, S=1.15, 24 trades, DD=-3.6%
- ETH: +20%, S=1.09, 18 trades, DD=-2.3%
- SOL: +27%, S=0.97, 23 trades, DD=-4.6%

Low trade count (4-5/yr/asset). 1.5% risk. The regime persists for weeks but
CB47 only enters on the TRANSITION INTO the zone, then waits for next transition.

Amplification levers:
1. **Continuous re-entry:** fire on every bar where all 3 macro gates hold AND
   no position is open AND cooldown expired. Multiplies trade count.
2. **Risk scaling:** 1.5% -> 2.5% / 3.5% / 5.0%. Direct return multiplier up to
   the 0.5 position-size clamp.
3. **Longer max hold:** 30 -> 50 / 80 bars. Let winners run longer in strong
   regimes.
4. **Pyramiding:** allow 2 units max during zone, half-size each.

Grid sweep to find configs that 5-10x return at acceptable DD/Sharpe cost.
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


class RecoveryAmplified(Strategy):
    # Macro gates
    MC_LOW = -0.05
    MC_HIGH = 0.10
    VOL_MIN = 1.20
    FNG_LOW = 40
    FNG_HIGH = 70

    # Sizing / risk
    RISK_PCT = 0.025              # up from 1.5%
    MAX_UNITS = 1                 # pyramiding
    POS_CAP = 0.5
    STOP_MULT = 2.0
    TRAIL_MULT = 2.0

    # Hold / re-entry
    MAX_HOLD = 50
    BE_R = 0.8
    COOLDOWN_BARS = 2             # short: re-enter quickly while regime holds
    CONTINUOUS_ENTRY = True       # if True, enter while-in-zone (not just transition)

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

    def _macro_gates_ok(self):
        d = self.data.MC_DIST[-1]
        v = self.data.BTC_VOL_RATIO[-1]
        f = self.data.FNG[-1]
        if any(x != x for x in [d, v, f]):
            return False
        return (self.MC_LOW <= d <= self.MC_HIGH
                and v >= self.VOL_MIN
                and self.FNG_LOW <= f <= self.FNG_HIGH)

    def _should_enter(self):
        if not self._macro_gates_ok():
            return False
        if self.CONTINUOUS_ENTRY:
            return True
        # Transition-in mode
        d_prev = self.data.MC_DIST[-2]
        if d_prev != d_prev:
            return False
        return d_prev < self.MC_LOW

    def next(self):
        atr = self.atr[-1]
        if atr != atr or atr <= 0 or self.sma200[-1] != self.sma200[-1]:
            return
        price = self.data.Close[-1]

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

            # Pyramid: add unit if still in zone and r_mult > 1 (riding winner)
            if (self.units_filled < self.MAX_UNITS and r_mult > 1.0
                    and self._macro_gates_ok()):
                stop_dist = self.STOP_MULT * atr
                raw_size = self.RISK_PCT / (stop_dist / price)
                size = max(0.01, min(self.POS_CAP * 0.5, raw_size * 0.5))  # half size for pyramid
                if 0 < size < 1:
                    self.buy(size=size)
                    self.units_filled += 1

            # Regime-exit: close if MC drops below recovery band (regime ended)
            d = self.data.MC_DIST[-1]
            regime_exit = (d == d and d < self.MC_LOW - 0.03)

            if self.bars_held >= self.MAX_HOLD or self.data.Low[-1] <= self.stop_price or regime_exit:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.highest = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.cooldown = self.COOLDOWN_BARS
                self.units_filled = 0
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


if __name__ == "__main__":
    print("=" * 70)
    print("  CB49 Recovery Zone AMPLIFIED -- 5-10x return target")
    print("=" * 70)

    macro = build_macro_df()
    data = {a: build_asset_df(a, macro) for a in ['BTC', 'ETH', 'SOL']}

    # REGIME-RIDER approach: macro regimes persist for weeks. Hold for weeks.
    # Wider trail, longer max hold, and exit only when macro exits OR trail hit.
    configs = [
        # (label, risk, max_hold, cooldown, continuous, max_units, MC_LOW, MC_HIGH, VOL_MIN, FNG_LOW, FNG_HIGH, stop_mult, trail_mult)
        ('v0 baseline (CB47_S3)', 0.015, 30, 6, False, 1, -0.05, 0.10, 1.20, 40, 70, 2.0, 2.0),
        ('v7 regime-rider 100h',  0.020, 100, 4, True, 1, -0.05, 0.10, 1.20, 40, 70, 2.5, 3.0),
        ('v8 regime-rider 200h',  0.020, 200, 4, True, 1, -0.05, 0.10, 1.20, 40, 70, 2.5, 3.0),
        ('v9 regime-rider 300h',  0.020, 300, 4, True, 1, -0.05, 0.10, 1.20, 40, 70, 2.5, 3.0),
        ('v10 rider + wider',     0.020, 200, 4, True, 1, -0.08, 0.15, 1.00, 35, 75, 2.5, 3.0),
        ('v11 rider 200h + 3%',   0.030, 200, 4, True, 1, -0.05, 0.10, 1.20, 40, 70, 2.5, 3.0),
        ('v12 rider 200h + pyr',  0.020, 200, 4, True, 3, -0.05, 0.10, 1.20, 40, 70, 2.5, 3.0),
        ('v13 regime-exit-driven', 0.025, 500, 0, True, 1, -0.05, 0.10, 1.20, 40, 70, 2.5, 3.5),
        ('v14 v13 + pyramid-3',   0.025, 500, 0, True, 3, -0.05, 0.10, 1.20, 40, 70, 2.5, 3.5),
        ('v15 v13 + 3% risk',     0.035, 500, 0, True, 1, -0.05, 0.10, 1.20, 40, 70, 2.5, 3.5),
        ('v16 v14 + 3% + wider',  0.035, 500, 0, True, 3, -0.08, 0.15, 1.00, 35, 75, 2.5, 3.5),
        ('v17 max-aggressive',    0.040, 500, 0, True, 4, -0.08, 0.15, 1.00, 35, 75, 2.5, 4.0),
    ]

    all_results = []
    for cfg in configs:
        label, risk, mh, cd, cont, units, ml, mh_up, vm, fl, fh, sm, tm = cfg
        RecoveryAmplified.RISK_PCT = risk
        RecoveryAmplified.MAX_HOLD = mh
        RecoveryAmplified.COOLDOWN_BARS = cd
        RecoveryAmplified.CONTINUOUS_ENTRY = cont
        RecoveryAmplified.MAX_UNITS = units
        RecoveryAmplified.MC_LOW = ml
        RecoveryAmplified.MC_HIGH = mh_up
        RecoveryAmplified.VOL_MIN = vm
        RecoveryAmplified.FNG_LOW = fl
        RecoveryAmplified.FNG_HIGH = fh
        RecoveryAmplified.STOP_MULT = sm
        RecoveryAmplified.TRAIL_MULT = tm

        print(f"\n{'='*70}\n  {label}\n{'='*70}")
        for a in ['BTC', 'ETH', 'SOL']:
            bt = Backtest(data[a], RecoveryAmplified, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run()
            ret = stats['Return [%]']
            sh = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
            print(f"  {a}: Ret={ret:+.1f}%, S={sh:.2f}, DD={dd:.1f}%, T={trades}, WR={wr:.1f}%")
            all_results.append({'config': label, 'asset': a, 'return': ret,
                               'sharpe': sh, 'dd': dd, 'trades': trades, 'wr': wr})

    # Find 5-10x-return configs with Sharpe >= 0.8 and DD >= -10%
    print(f"\n\n=== VIABLE 5-10x CONFIGS (trades>=30, Sharpe>=0.8, DD>=-10%) ===")
    keeper = [r for r in all_results if r['trades'] >= 30 and r['sharpe'] >= 0.8 and r['dd'] >= -10]
    keeper.sort(key=lambda r: r['return'], reverse=True)
    print(f"{'Config':<45} {'Asset':<5} {'Return':<10} {'Sharpe':<8} {'DD':<8} {'T':<5} {'WR':<6}")
    for r in keeper[:20]:
        print(f"{r['config']:<45} {r['asset']:<5} {r['return']:+.1f}%{'':<3} {r['sharpe']:<8.2f} {r['dd']:<8.1f} {r['trades']:<5} {r['wr']:<6.1f}")
