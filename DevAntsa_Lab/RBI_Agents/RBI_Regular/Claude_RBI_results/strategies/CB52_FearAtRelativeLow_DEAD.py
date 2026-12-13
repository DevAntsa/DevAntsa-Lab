"""
CB52 — Fear At Relative Low
Enter LONG only when the Fear & Greed Index hits a new 2-month ROLLING low
(not an absolute threshold). Adapts automatically to regime: in a mild-bear
year where FNG never breaks 20, a relative-low trigger still fires; in a
euphoric year where FNG stays >60, the trigger doesn't mis-fire.

Different axis from CB47_S3 (absolute FNG 40-70 sweet zone). Complementary:
CB47 trades DURING recovery regimes, CB52 trades AT THE CAPITULATION MOMENT.

S1: Pure relative-low + SMA(200) trend floor
S2: Add absolute FNG cap (<=35) — require true extreme fear, not just local low
S3: Long-hold regime-recovery exit (exit when FNG crosses back above 55)
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
FNG_PATH = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\fng_history.csv'


def calc_atr(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()


def build_asset_df(asset_key, lookback_days=60):
    """Load 4h OHLCV, merge FNG + FNG rolling min + FNG rolling max."""
    df = pd.read_csv(os.path.join(DATA_DIR, f'{asset_key}-USD-4h.csv'), parse_dates=['datetime']).rename(
        columns={'datetime': 'Date', 'open': 'Open', 'high': 'High',
                 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}).set_index('Date')
    df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()

    fng = pd.read_csv(FNG_PATH, parse_dates=['date']).set_index('date').sort_index()
    # Compute FNG rolling min/max on daily grid, then forward-fill to 4h
    fng_daily_min = fng['fng'].rolling(f"{lookback_days}D", min_periods=10).min()
    fng_daily_max = fng['fng'].rolling(f"{lookback_days}D", min_periods=10).max()

    daily_idx = df.index.floor('D')
    df['FNG'] = pd.Series(fng['fng'].reindex(daily_idx).values, index=df.index).ffill()
    df['FNG_MIN_60D'] = pd.Series(fng_daily_min.reindex(daily_idx).values, index=df.index).ffill()
    df['FNG_MAX_60D'] = pd.Series(fng_daily_max.reindex(daily_idx).values, index=df.index).ffill()
    # Distance above the 60d min: 0 = at the low, positive = above it
    df['FNG_ABOVE_MIN'] = df['FNG'] - df['FNG_MIN_60D']
    return df.dropna(subset=['FNG', 'FNG_MIN_60D'])


class FearReboundBase(Strategy):
    """Shared architecture. Subclasses override _should_enter / _should_exit."""
    # Entry
    MIN_PROXIMITY = 3          # fire when FNG within 3 points of 60d low
    ABSOLUTE_FNG_CAP = 100     # no cap by default (S1)
    RECOVERY_FNG_EXIT = 0      # 0 = disabled (S1/S2)
    COOLDOWN_BARS = 24         # 4 days on 4h
    REQUIRE_BOTTOM_CONFIRMATION = False  # True = require FNG rising off its low
    REQUIRE_SMA200_TREND = True         # False = trade regardless of trend

    # Risk / exit
    RISK_PCT = 0.015
    STOP_MULT = 2.0
    TRAIL_MULT = 2.5
    MAX_HOLD = 30
    BE_R = 0.8
    POS_CAP = 0.5

    def init(self):
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.highest = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.cooldown = 0

    def _should_enter(self):
        prox = self.data.FNG_ABOVE_MIN[-1]
        fng = self.data.FNG[-1]
        if prox != prox or fng != fng:
            return False
        at_relative_low = prox <= self.MIN_PROXIMITY
        absolute_ok = fng <= self.ABSOLUTE_FNG_CAP
        # Optional bottom confirmation: require FNG to have risen at least 1pt from its floor
        if self.REQUIRE_BOTTOM_CONFIRMATION and prox < 1:
            return False
        return at_relative_low and absolute_ok

    def _recovery_exit(self):
        if self.RECOVERY_FNG_EXIT <= 0:
            return False
        fng = self.data.FNG[-1]
        return fng == fng and fng >= self.RECOVERY_FNG_EXIT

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

            exit_reason = None
            if self._recovery_exit():
                exit_reason = 'recovery'
            elif self.data.Low[-1] <= self.stop_price:
                exit_reason = 'stop'
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = 'max_hold'

            if exit_reason:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.highest = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.cooldown = self.COOLDOWN_BARS
            return

        if self.cooldown > 0:
            return
        if self.REQUIRE_SMA200_TREND and price <= self.sma200[-1]:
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


class S1_RelativeFearLow(FearReboundBase):
    """Relative low only. No absolute filter, no long-hold exit."""
    ABSOLUTE_FNG_CAP = 100
    RECOVERY_FNG_EXIT = 0


class S2_RelativeLowExtremeFear(FearReboundBase):
    """Relative low AND absolute FNG <= 35. Filters out 'local lows' during greed regimes."""
    ABSOLUTE_FNG_CAP = 35
    RECOVERY_FNG_EXIT = 0


class S3_RelativeLowRecoveryHold(FearReboundBase):
    """S2 + long-hold exit on FNG >= 55. Rides the fear-to-neutral recovery."""
    ABSOLUTE_FNG_CAP = 35
    RECOVERY_FNG_EXIT = 55
    MAX_HOLD = 60              # 10 days — longer than S1/S2
    TRAIL_MULT = 3.0           # looser trail to survive normal chop during recovery
    RISK_PCT = 0.010           # smaller per user's DD concern on long-hold


if __name__ == "__main__":
    print("=" * 70)
    print("  CB52 Fear-At-Relative-Low -- 3 variants on BTC/ETH/SOL")
    print("=" * 70)

    data = {a: build_asset_df(a) for a in ['BTC', 'ETH', 'SOL']}
    for a, df in data.items():
        print(f"  {a}: {len(df)} bars, FNG range {df['FNG'].min():.0f}-{df['FNG'].max():.0f}, "
              f"min distance seen from 60d low (non-zero) "
              f"= {df[df['FNG_ABOVE_MIN'] > 0]['FNG_ABOVE_MIN'].min():.1f} pts")

    class S4_NoTrendFilter(FearReboundBase):
        """S2 but drops the SMA200 gate — fear lows are deepest in bear regimes."""
        ABSOLUTE_FNG_CAP = 35
        RECOVERY_FNG_EXIT = 0
        REQUIRE_SMA200_TREND = False

    class S5_BottomConfirmed(FearReboundBase):
        """S4 + bottom confirmation: require FNG to be rising off its low (prox >= 1)."""
        ABSOLUTE_FNG_CAP = 35
        RECOVERY_FNG_EXIT = 0
        REQUIRE_SMA200_TREND = False
        REQUIRE_BOTTOM_CONFIRMATION = True
        MIN_PROXIMITY = 5       # wider window since now requires rise off low
        RECOVERY_FNG_EXIT = 55  # and ride it up
        MAX_HOLD = 60
        TRAIL_MULT = 3.0
        RISK_PCT = 0.010

    configs = [('S1 relative-low only', S1_RelativeFearLow),
               ('S2 relative+extreme<=35', S2_RelativeLowExtremeFear),
               ('S3 +recovery-hold exit 55', S3_RelativeLowRecoveryHold),
               ('S4 drop SMA200 filter', S4_NoTrendFilter),
               ('S5 bottom-confirmed+recovery', S5_BottomConfirmed)]

    all_results = []
    for label, cls in configs:
        print(f"\n{'='*70}\n  {label}\n{'='*70}")
        for a in ['BTC', 'ETH', 'SOL']:
            bt = Backtest(data[a], cls, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run()
            ret = stats['Return [%]']
            sh = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
            bh = stats.get('Buy & Hold Return [%]', 0)
            print(f"  {a}: Ret={ret:+.1f}%, S={sh:.2f}, DD={dd:.1f}%, T={trades}, WR={wr:.1f}%, B&H={bh:+.0f}%")
            all_results.append({'cfg': label, 'asset': a, 'return': ret, 'sharpe': sh,
                               'dd': dd, 'trades': trades, 'wr': wr})

    print(f"\n\n=== VIABLE (trades>=15, Sharpe>=0.8, DD>=-8%) ===")
    keep = [r for r in all_results if r['trades'] >= 15 and r['sharpe'] >= 0.8 and r['dd'] >= -8]
    keep.sort(key=lambda r: r['sharpe'], reverse=True)
    if not keep:
        print("  none — check loose filters")
    for r in keep:
        print(f"  {r['cfg']:<28} {r['asset']:<5} Ret={r['return']:+.1f}%, S={r['sharpe']:.2f}, DD={r['dd']:.1f}%, T={r['trades']}, WR={r['wr']:.1f}%")
