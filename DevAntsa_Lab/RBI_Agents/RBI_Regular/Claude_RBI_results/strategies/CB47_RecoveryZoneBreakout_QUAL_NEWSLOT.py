"""
CB47 — Recovery Zone Breakout (Batch A)
NEW STRATEGY SLOT CANDIDATE. Standalone macro-triggered LONG strategy.

Thesis: Macro analysis (1,028 trades) showed every strategy performs 3-10x
better when total crypto MC is -5% to +10% from its SMA200 (the "recovery
zone"). Rather than layer this as a risk scaler on existing strategies (B44
already tested that), build a STANDALONE strategy whose entry signal IS the
macro regime.

Target: Fill a portfolio gap (no current strategy triggers on macro-regime
alignment). Low correlation with the 10 existing strategies.

S1: MC recovery-zone ENTRY — enter LONG when MC transitions from below
    recovery zone into the zone (crosses up through -5% from SMA200).
S2: BTC close-to-SMA200 ENTRY — enter LONG when BTC closes in 0-10% above
    SMA200 range after a period below (simpler single-factor version).
S3: Multi-factor composite — MC recovery zone + BTC volume > 1.2x 50d avg +
    FNG in 40-70 zone. Requires all 3 to fire simultaneously.
"""
import pandas as pd
import numpy as np
import os
import glob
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
    """Build MC proxy + BTC volume regime + FNG on 4h BTC grid."""
    btc_fp = os.path.join(DATA_DIR, 'BTC-USD-4h.csv')
    btc = pd.read_csv(btc_fp, parse_dates=['datetime']).rename(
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

    btc_sma200 = btc['Close'].rolling(1200).mean()  # 200 daily bars ≈ 1200 4h bars
    btc_dist_sma200 = (btc['Close'] - btc_sma200) / btc_sma200

    btc_vol_day = btc['Volume'].resample('1D').sum()
    btc_vol_sma50 = btc_vol_day.rolling(50).mean()
    btc_vol_ratio_4h = pd.Series(
        (btc_vol_day / btc_vol_sma50).reindex(daily_idx).values, index=idx).ffill()

    # FNG
    fng = pd.read_csv(FNG_PATH, parse_dates=['date']).set_index('date').sort_index()
    fng_4h = pd.Series(fng['fng'].reindex(daily_idx).values, index=idx).ffill()

    macro = pd.DataFrame({
        'MC_DIST': mc_dist.values,
        'BTC_DIST_SMA200': btc_dist_sma200.values,
        'BTC_VOL_RATIO': btc_vol_ratio_4h.values,
        'FNG': fng_4h.values,
    }, index=idx)
    return macro


def build_asset_df(asset_key, macro_df):
    fp = os.path.join(DATA_DIR, f"{asset_key}-USD-4h.csv")
    df = pd.read_csv(fp, parse_dates=['datetime']).rename(
        columns={'datetime': 'Date', 'open': 'Open', 'high': 'High',
                 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}
    ).set_index('Date')
    df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()
    df = df.join(macro_df, how='left').ffill()
    return df


# ===== BASE STRATEGY CLASSES =====

class RecoveryBase(Strategy):
    """Shared exit architecture for all 3 variants. Entry is overridden."""
    ATR_PERIOD = 14
    STOP_MULT = 2.0
    TRAIL_MULT = 2.0
    RISK_PCT = 0.015
    MAX_HOLD = 30  # 5 days on 4h
    BE_R = 0.8
    POS_CAP = 0.5

    def init(self):
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.highest = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.cooldown = 0

    def _should_enter(self):
        raise NotImplementedError

    def next(self):
        atr = self.atr[-1]
        if atr != atr or atr <= 0:
            return
        if self.sma200[-1] != self.sma200[-1]:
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
            if self.bars_held >= self.MAX_HOLD or self.data.Low[-1] <= self.stop_price:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.highest = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.cooldown = 6  # 24h cooldown to avoid back-to-back re-entries
            return

        if self.cooldown > 0:
            return
        if price <= self.sma200[-1]:  # bull floor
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


class MCRecoveryEntry(RecoveryBase):
    """S1: MC transitions UP through -5% from SMA200 (entering recovery zone)."""
    RECOVERY_LOW = -0.05
    RECOVERY_HIGH = 0.10

    def _should_enter(self):
        d_curr = self.data.MC_DIST[-1]
        d_prev = self.data.MC_DIST[-2] if len(self.data) >= 2 else d_curr
        if d_curr != d_curr or d_prev != d_prev:
            return False
        # Currently in recovery zone AND previously below
        in_zone = (self.RECOVERY_LOW <= d_curr <= self.RECOVERY_HIGH)
        was_below = (d_prev < self.RECOVERY_LOW)
        return in_zone and was_below


class BTCCloseAboveSMA200(RecoveryBase):
    """S2: BTC dist from SMA200 transitions UP into 0-10% recovery band."""
    BAND_LOW = 0.00
    BAND_HIGH = 0.10

    def _should_enter(self):
        d_curr = self.data.BTC_DIST_SMA200[-1]
        d_prev = self.data.BTC_DIST_SMA200[-2] if len(self.data) >= 2 else d_curr
        if d_curr != d_curr or d_prev != d_prev:
            return False
        in_zone = (self.BAND_LOW <= d_curr <= self.BAND_HIGH)
        was_below = (d_prev < self.BAND_LOW)
        return in_zone and was_below


class MultiMacroComposite(RecoveryBase):
    """S3: MC in recovery + BTC volume > 1.2x 50d avg + FNG 40-70 all at entry bar."""
    RECOVERY_LOW = -0.05
    RECOVERY_HIGH = 0.10
    VOL_MIN = 1.20
    FNG_LOW = 40
    FNG_HIGH = 70

    def _should_enter(self):
        d = self.data.MC_DIST[-1]
        v = self.data.BTC_VOL_RATIO[-1]
        f = self.data.FNG[-1]
        if any(x != x for x in [d, v, f]):
            return False
        in_mc = (self.RECOVERY_LOW <= d <= self.RECOVERY_HIGH)
        vol_ok = (v >= self.VOL_MIN)
        fng_ok = (self.FNG_LOW <= f <= self.FNG_HIGH)
        return in_mc and vol_ok and fng_ok


if __name__ == "__main__":
    print("=" * 70)
    print("  CB47 Recovery Zone Breakout -- 3 variants on BTC/ETH/SOL 4h")
    print("=" * 70)

    print("\nBuilding macro dataframe...")
    macro = build_macro_df()
    print(f"  Macro shape: {macro.shape}, date range: {macro.index.min()} -> {macro.index.max()}")
    print(f"  MC_DIST coverage: {macro['MC_DIST'].notna().sum()}/{len(macro)}")
    print(f"  FNG coverage: {macro['FNG'].notna().sum()}/{len(macro)}")

    strategies = [
        ('S1_MCRecoveryEntry', MCRecoveryEntry),
        ('S2_BTCCloseAboveSMA200', BTCCloseAboveSMA200),
        ('S3_MultiMacroComposite', MultiMacroComposite),
    ]
    assets = ['BTC', 'ETH', 'SOL']

    all_results = []
    for name, cls in strategies:
        print(f"\n{'='*70}\n  {name}\n{'='*70}")
        for a in assets:
            df = build_asset_df(a, macro)
            df = df.dropna(subset=['MC_DIST', 'BTC_DIST_SMA200', 'BTC_VOL_RATIO', 'FNG'])
            if len(df) < 200:
                continue
            bt = Backtest(df, cls, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats = bt.run()
            ret = stats['Return [%]']
            sh = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
            dd = stats['Max. Drawdown [%]']
            trades = stats['# Trades']
            wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
            print(f"  {a}-4h: Ret={ret:+.2f}%, S={sh:.3f}, DD={dd:.1f}%, T={trades}, WR={wr:.1f}%")
            all_results.append({'strategy': name, 'asset': a, 'return': ret,
                               'sharpe': sh, 'dd': dd, 'trades': trades, 'wr': wr})

    print("\n\n=== ALL RESULTS (sorted by Sharpe, trades>=10) ===")
    keepers = [r for r in all_results if r['trades'] >= 10]
    keepers.sort(key=lambda r: r['sharpe'], reverse=True)
    print(f"{'Strategy':<28} {'Asset':<6} {'Return':<10} {'Sharpe':<8} {'DD':<8} {'T':<6} {'WR':<6}")
    for r in keepers:
        print(f"{r['strategy']:<28} {r['asset']:<6} {r['return']:+.1f}%{'':<4} {r['sharpe']:<8.3f} {r['dd']:<8.1f} {r['trades']:<6} {r['wr']:<6.1f}")
