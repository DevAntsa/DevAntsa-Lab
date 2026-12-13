"""
CB46 — Liquidation Cascade Proximity (Batch B from user plan)
Cat I #3 — Unique proprietary data advantage. NEW STRATEGY SLOT CANDIDATE.

Thesis: After a major LONG liquidation cascade (>$X in 1h of SELL-side liqs),
weak hands are flushed. 4-8h later, the rebound is the highest-conviction mean
reversion entry. Enters LONG on SOL/ETH/BTC.

Data source: 82 days of Bybit liquidation data (2026-01-11 to 2026-04-03) from
liquidation_collector on Hetzner, synced to G:\\liquidation_data\\.

Limitation: Only 2.7 months of data. This is a PROTOTYPE to prove the signal
exists. If positive, extend with Bybit/public historical liq feeds.

S1: Cascade threshold sweep (varies $25M to $200M in 1h)
S2: Re-entry delay sweep (4h to 24h after cascade)
S3: Asset sweep (BTC vs ETH vs SOL response)
"""
import pandas as pd
import numpy as np
import os
import glob
from backtesting import Backtest, Strategy

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
LIQ_DIR = r'G:\liquidation_data'


def load_liquidations(symbol):
    """Load all daily CSVs for a symbol, aggregate to 1h buckets."""
    pattern = os.path.join(LIQ_DIR, symbol, '*.csv')
    files = sorted(glob.glob(pattern))
    if not files:
        return pd.DataFrame()
    dfs = []
    for fp in files:
        if fp.endswith('.gz'):
            continue  # skip gzipped, use uncompressed
        try:
            df = pd.read_csv(fp)
            dfs.append(df)
        except Exception as e:
            print(f"Skip {fp}: {e}")
    if not dfs:
        return pd.DataFrame()
    liqs = pd.concat(dfs, ignore_index=True)
    liqs['ts'] = pd.to_datetime(liqs['timestamp_utc'])
    return liqs


def aggregate_cascades(liqs, bucket='1h'):
    """Aggregate liquidations into time buckets by side. Returns long_liq_usd
    and short_liq_usd per bucket (LONG liqs = SELL side on perpetuals)."""
    liqs = liqs.set_index('ts')
    long_liqs = liqs[liqs['side'] == 'SELL']['value_usd'].resample(bucket).sum()
    short_liqs = liqs[liqs['side'] == 'BUY']['value_usd'].resample(bucket).sum()
    out = pd.DataFrame({'long_liq_usd': long_liqs, 'short_liq_usd': short_liqs})
    return out.fillna(0)


def load_ohlcv_with_cascades(asset_key, cascade_df, delay_hours):
    """Load 4h OHLCV, merge cascade flag: cascade_ago[i] = True if a
    cascade occurred between (delay_hours-4) and (delay_hours) hours before bar i."""
    fname = f"{asset_key}-USD-4h.csv"
    fpath = os.path.join(DATA_DIR, fname)
    df = pd.read_csv(fpath, parse_dates=['datetime'])
    df = df.rename(columns={'datetime': 'Date', 'open': 'Open', 'high': 'High',
                             'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
    df = df.set_index('Date')
    df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()

    # Align cascades to 4h bars using the delay window
    # For each bar at time t, check if a cascade occurred in window [t - delay - 4h, t - delay]
    cascade_df = cascade_df.copy()
    cascade_df.index = cascade_df.index.tz_localize(None) if cascade_df.index.tz else cascade_df.index
    # For each 4h bar, sum long_liq_usd in the window
    result = []
    for bar_time in df.index:
        window_end = bar_time - pd.Timedelta(hours=delay_hours)
        window_start = window_end - pd.Timedelta(hours=4)
        mask = (cascade_df.index >= window_start) & (cascade_df.index < window_end)
        long_liq_window = cascade_df.loc[mask, 'long_liq_usd'].sum()
        result.append(long_liq_window)
    df['long_liq_window_usd'] = result
    return df


class LiqCascadeLong(Strategy):
    CASCADE_THRESHOLD_USD = 50_000_000  # $50M of long liquidations in lookback window
    ATR_STOP_MULT = 1.5
    RISK_PCT = 0.015
    MAX_HOLD = 6  # bars (24h on 4h)
    BE_R = 0.8
    TRAIL_LOW = 2.0
    TRAIL_MID = 1.5
    TRAIL_HIGH = 1.0

    def init(self):
        import pandas as _pd
        close = _pd.Series(self.data.Close)
        high = _pd.Series(self.data.High)
        low = _pd.Series(self.data.Low)
        tr = _pd.concat([high - low, (high - close.shift(1)).abs(), (low - close.shift(1)).abs()], axis=1).max(axis=1)
        self.atr = self.I(lambda: tr.rolling(14).mean())
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.highest = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0

    def next(self):
        atr = self.atr[-1]
        if atr != atr or atr <= 0:
            return
        price = self.data.Close[-1]
        liq_window = self.data.long_liq_window_usd[-1]

        if self.position:
            self.bars_held += 1
            if price > self.highest:
                self.highest = price
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0

            # BE
            if r_mult >= self.BE_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price

            # Trail
            if r_mult >= 3:
                trail = self.TRAIL_HIGH * atr
            elif r_mult >= 1.5:
                trail = self.TRAIL_MID * atr
            else:
                trail = self.TRAIL_LOW * atr
            trail_stop = self.highest - trail
            if trail_stop > self.stop_price:
                self.stop_price = trail_stop

            if self.bars_held >= self.MAX_HOLD or self.data.Low[-1] <= self.stop_price:
                self.position.close()
                self.entry_price = 0.0
                self.bars_held = 0
                self.highest = 0.0
                self.stop_price = 0.0
                self.initial_risk = 0.0
            return

        # Entry
        if liq_window < self.CASCADE_THRESHOLD_USD:
            return
        stop_dist = self.ATR_STOP_MULT * atr
        if stop_dist <= 0:
            return
        raw_size = self.RISK_PCT / (stop_dist / price)
        size = max(0.01, min(0.5, raw_size))
        if 0 < size < 1:
            self.buy(size=size)
            self.entry_price = price
            self.stop_price = price - stop_dist
            self.highest = price
            self.bars_held = 0
            self.initial_risk = stop_dist


if __name__ == "__main__":
    # ============ S1+S2+S3 sweep ============
    print("=" * 70)
    print("  CB46 Liquidation Cascade Proximity -- prototype sweep")
    print("  Data: 82 days of Bybit liq data (2026-01-11 to 2026-04-03)")
    print("=" * 70)

    assets = ['BTC', 'ETH', 'SOL']
    cascades_by_asset = {}
    for a in assets:
        print(f"\nLoading {a} liquidations...")
        liqs = load_liquidations(f"{a}USDT")
        if liqs.empty:
            print(f"  NO DATA for {a}")
            cascades_by_asset[a] = None
            continue
        casc = aggregate_cascades(liqs, '1h')
        print(f"  Loaded {len(liqs)} liq events, aggregated to {len(casc)} 1h buckets")
        print(f"  Long liq range: min={casc['long_liq_usd'].min():.0f}, max={casc['long_liq_usd'].max():.0f}, 95th={casc['long_liq_usd'].quantile(0.95):.0f}")
        cascades_by_asset[a] = casc

    # Sweep grid: use PERCENTILE-based threshold (data scale is 10-100x smaller
    # than original $50M hypothesis). Top 1%/5%/10% 1h buckets of each asset.
    percentile_thresholds = [90, 95, 97, 99]
    delays = [4, 8, 12, 24]
    all_results = []

    for a in assets:
        if cascades_by_asset[a] is None:
            continue
        print(f"\n{'='*70}\n  ASSET: {a}\n{'='*70}")
        # Compute absolute thresholds from percentiles for this asset
        nonzero = cascades_by_asset[a]['long_liq_usd'][cascades_by_asset[a]['long_liq_usd'] > 0]
        for pct in percentile_thresholds:
            thresh = nonzero.quantile(pct / 100.0)
            print(f"  p{pct} thresh = ${thresh/1e3:.0f}K")
            for delay in delays:
                try:
                    df = load_ohlcv_with_cascades(a, cascades_by_asset[a], delay)
                    # Restrict to data-available period
                    df = df[df.index >= '2026-01-15']  # allow buffer for first cascade
                    df = df[df.index <= '2026-04-03']
                    if len(df) < 50:
                        continue
                    LiqCascadeLong.CASCADE_THRESHOLD_USD = thresh
                    bt = Backtest(df, LiqCascadeLong, cash=1_000_000, commission=0.0005, exclusive_orders=False)
                    stats = bt.run()
                    ret = stats['Return [%]']
                    sh = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
                    dd = stats['Max. Drawdown [%]']
                    trades = stats['# Trades']
                    wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
                    if trades >= 3:
                        print(f"    p{pct} (${thresh/1e3:.0f}K), delay={delay}h: Ret={ret:+.2f}%, S={sh:.2f}, DD={dd:.1f}%, T={trades}, WR={wr:.1f}%")
                        all_results.append({'asset': a, 'pct': pct, 'thresh_k': thresh/1e3, 'delay_h': delay,
                                           'return': ret, 'sharpe': sh, 'dd': dd, 'trades': trades, 'wr': wr})
                except Exception as e:
                    print(f"    ERROR p{pct}, delay={delay}h: {e}")

    # Summary
    print("\n\n=== PROTOTYPE SUMMARY ===")
    if all_results:
        import operator
        # Sort by Sharpe, filter trades>=5
        meaningful = [r for r in all_results if r['trades'] >= 5]
        if meaningful:
            meaningful.sort(key=lambda r: r['sharpe'], reverse=True)
            print(f"Top 10 configs by Sharpe (trades>=5):")
            print(f"{'Asset':<6} {'p':<4} {'Thresh$K':<10} {'Delay':<7} {'Return':<10} {'Sharpe':<8} {'DD%':<8} {'Trades':<8} {'WR%':<6}")
            for r in meaningful[:12]:
                print(f"{r['asset']:<6} {r['pct']:<4} {r['thresh_k']:<10.0f} {r['delay_h']:<7} {r['return']:+.2f}%{'':<3} {r['sharpe']:<8.2f} {r['dd']:<8.1f} {r['trades']:<8} {r['wr']:<6.1f}")
        else:
            print("No configs with >=5 trades. Signal too rare on 2.7-month window.")
    else:
        print("No valid results.")
