"""
CB48 — Cross-Timeframe Momentum Divergence (Batch C)
NEW SIGNAL. Enter LONG on 4h when daily HTF trend is bullish AND the 4h LTF
oscillator is oversold/recovering. Divergent TFs = highest-quality mean reversion.

S1: Daily BTC trend (Close>SMA50 daily) + 4h SOL CCI oversold recovery
    (CCI_min5<-80, now>-15). SOL is the LTF entry.
S2: Daily BTC trend + 4h BTC CCI oversold recovery (same-asset cross-TF).
    Tests whether divergence works on BTC itself.
S3: Daily regime (all 3 assets above daily SMA50) + 4h SOL CCI oversold.
    Most restrictive: requires full-regime bull consensus at daily + SOL 4h dip.
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'


def calc_atr(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, (h-c.shift(1)).abs(), (l-c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def calc_cci(high, low, close, period=20):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tp = (h + l + c) / 3
    sma_tp = tp.rolling(period).mean()
    mean_dev = tp.rolling(period).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    return (tp - sma_tp) / (0.015 * mean_dev.clip(lower=0.0001))

def calc_cci_min(high, low, close, period=20, lookback=5):
    return calc_cci(high, low, close, period).rolling(lookback).min()

def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()


def load_asset(asset_key, tf='4h'):
    fp = os.path.join(DATA_DIR, f"{asset_key}-USD-{tf}.csv")
    df = pd.read_csv(fp, parse_dates=['datetime']).rename(
        columns={'datetime': 'Date', 'open': 'Open', 'high': 'High',
                 'low': 'Low', 'close': 'Close', 'volume': 'Volume'}
    ).set_index('Date')
    return df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()


def build_4h_with_daily(sol_4h, btc_4h, eth_4h):
    """Build a combined 4h df for SOL with:
    - Daily BTC / ETH / SOL SMA50 alignment (forward-filled to 4h).
    - HTF trend flags.
    """
    # Resample BTC/ETH/SOL closes to daily, compute SMA50, forward-fill to 4h
    result = sol_4h.copy()
    for name, df4 in [('BTC', btc_4h), ('ETH', eth_4h), ('SOL', sol_4h)]:
        daily_close = df4['Close'].resample('1D').last()
        daily_sma50 = daily_close.rolling(50).mean()
        daily_idx = result.index.floor('D')
        result[f'{name}_DAILY_CLOSE'] = pd.Series(daily_close.reindex(daily_idx).values, index=result.index).ffill()
        result[f'{name}_DAILY_SMA50'] = pd.Series(daily_sma50.reindex(daily_idx).values, index=result.index).ffill()
        result[f'{name}_DAILY_TREND_UP'] = (result[f'{name}_DAILY_CLOSE'] > result[f'{name}_DAILY_SMA50']).astype(int)
    return result


class CrossTFBase(Strategy):
    """Shared exit architecture (same as CB47). Entry varies per subclass."""
    ATR_PERIOD = 14
    STOP_MULT = 1.5
    TRAIL_MULT = 2.0
    RISK_PCT = 0.015
    MAX_HOLD = 20
    BE_R = 0.8
    POS_CAP = 0.5
    CCI_OVERSOLD = -80
    CCI_RECOVERY = -15
    CCI_LOOKBACK = 5

    def init(self):
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, 20)
        self.cci_min5 = self.I(calc_cci_min, self.data.High, self.data.Low, self.data.Close, 20, self.CCI_LOOKBACK)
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
        if any(v != v for v in [self.sma200[-1], self.cci[-1], self.cci_min5[-1]]):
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
            if self.bars_held >= self.MAX_HOLD:
                exit_reason = 'max_hold'
            elif self.data.Low[-1] <= self.stop_price:
                exit_reason = 'stop'
            elif self.cci[-1] > 180:
                exit_reason = 'cci_exit'
            if exit_reason:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.highest = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.cooldown = 4
            return

        if self.cooldown > 0:
            return
        if price <= self.sma200[-1]:
            return
        # Base oscillator signal: CCI oversold recovery on 4h
        if not (self.cci_min5[-1] < self.CCI_OVERSOLD and self.cci[-1] > self.CCI_RECOVERY):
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


class DailyBTCTrend4hSOLCCI(CrossTFBase):
    """S1: Daily BTC > daily SMA50 + 4h SOL CCI oversold recovery."""
    def _should_enter(self):
        return bool(self.data.BTC_DAILY_TREND_UP[-1])


class DailyBTCTrend4hBTCCCI(CrossTFBase):
    """S2: Daily BTC > daily SMA50 + 4h BTC CCI oversold recovery (same asset, cross-TF)."""
    def _should_enter(self):
        return bool(self.data.BTC_DAILY_TREND_UP[-1])


class FullRegimeConsensus(CrossTFBase):
    """S3: BTC+ETH+SOL all daily > SMA50 + 4h CCI oversold recovery on target."""
    def _should_enter(self):
        return bool(self.data.BTC_DAILY_TREND_UP[-1]
                    and self.data.ETH_DAILY_TREND_UP[-1]
                    and self.data.SOL_DAILY_TREND_UP[-1])


if __name__ == "__main__":
    print("=" * 70)
    print("  CB48 Cross-TF Momentum Divergence -- 3 variants")
    print("=" * 70)

    btc_4h = load_asset('BTC', '4h')
    eth_4h = load_asset('ETH', '4h')
    sol_4h = load_asset('SOL', '4h')

    # S1: SOL 4h entry, BTC daily trend
    sol_with_macro = build_4h_with_daily(sol_4h, btc_4h, eth_4h)
    # S2: BTC 4h entry, BTC daily trend
    btc_with_macro = build_4h_with_daily(btc_4h, btc_4h, eth_4h)
    # ETH for S1 variant
    eth_with_macro = build_4h_with_daily(eth_4h, btc_4h, eth_4h)

    # Clean NaN rows
    for df in [sol_with_macro, btc_with_macro, eth_with_macro]:
        df.dropna(subset=['BTC_DAILY_TREND_UP', 'ETH_DAILY_TREND_UP', 'SOL_DAILY_TREND_UP'], inplace=True)

    configs = [
        ('S1_DailyBTCTrend_SOL', DailyBTCTrend4hSOLCCI, sol_with_macro, 'SOL'),
        ('S1_DailyBTCTrend_ETH', DailyBTCTrend4hSOLCCI, eth_with_macro, 'ETH'),
        ('S1_DailyBTCTrend_BTC', DailyBTCTrend4hSOLCCI, btc_with_macro, 'BTC'),
        ('S2_DailyBTC_4hBTC', DailyBTCTrend4hBTCCCI, btc_with_macro, 'BTC'),
        ('S3_FullRegime_SOL', FullRegimeConsensus, sol_with_macro, 'SOL'),
        ('S3_FullRegime_ETH', FullRegimeConsensus, eth_with_macro, 'ETH'),
        ('S3_FullRegime_BTC', FullRegimeConsensus, btc_with_macro, 'BTC'),
    ]

    all_results = []
    for name, cls, df, asset in configs:
        bt = Backtest(df, cls, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()
        ret = stats['Return [%]']
        sh = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
        print(f"  {name:<26} {asset:<4}: Ret={ret:+.2f}%, S={sh:.3f}, DD={dd:.1f}%, T={trades}, WR={wr:.1f}%")
        all_results.append({'name': name, 'asset': asset, 'return': ret,
                           'sharpe': sh, 'dd': dd, 'trades': trades, 'wr': wr})

    print("\n=== SORTED BY SHARPE (trades>=15) ===")
    keep = [r for r in all_results if r['trades'] >= 15]
    keep.sort(key=lambda r: r['sharpe'], reverse=True)
    for r in keep:
        print(f"  {r['name']:<26} {r['asset']:<4} Ret={r['return']:+.1f}%, S={r['sharpe']:.3f}, DD={r['dd']:.1f}%, T={r['trades']}, WR={r['wr']:.1f}%")
