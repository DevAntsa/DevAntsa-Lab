"""
CB43 Iter3 - Z-Score approach to alt data
Instead of absolute thresholds, use rolling z-scores to detect EXTREME events.
S1: Funding z-score < -1.5 (extreme short crowding relative to recent history)
S2: OI z-score change > 1.5 at support (sudden OI surge = institutional accumulation)
S3: Combined: funding_z < -1 AND oi_change_z > 1 (convergent signal)
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy

OHLCV_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
ALTDATA_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data'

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

def calc_sma(close, period=200):
    return pd.Series(close).rolling(period).mean()

def calc_zscore(series, window=50):
    """Rolling z-score."""
    s = pd.Series(series)
    mean = s.rolling(window).mean()
    std = s.rolling(window).std().clip(lower=1e-10)
    return (s - mean) / std


def prepare_merged_data(asset_symbol, bybit_symbol):
    ohlcv_path = os.path.join(OHLCV_DIR, f'{asset_symbol}-4h.csv')
    ohlcv = pd.read_csv(ohlcv_path, parse_dates=['datetime'])
    ohlcv = ohlcv.rename(columns={'datetime': 'Date', 'open': 'Open', 'high': 'High',
                                   'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
    ohlcv = ohlcv.set_index('Date')
    ohlcv.index = ohlcv.index.tz_localize('UTC')

    funding = pd.read_csv(os.path.join(ALTDATA_DIR, f'{bybit_symbol}_funding.csv'))
    funding['Date'] = pd.to_datetime(funding['datetime'], utc=True)
    funding = funding.set_index('Date')[['funding_rate']]

    oi = pd.read_csv(os.path.join(ALTDATA_DIR, f'{bybit_symbol}_oi.csv'))
    oi['Date'] = pd.to_datetime(oi['datetime'], utc=True)
    oi = oi.set_index('Date')[['open_interest']]

    ls = pd.read_csv(os.path.join(ALTDATA_DIR, f'{bybit_symbol}_lsratio.csv'))
    ls['Date'] = pd.to_datetime(ls['datetime'], utc=True)
    ls['ls_ratio'] = ls['buy_ratio'] / ls['sell_ratio']
    ls = ls.set_index('Date')[['ls_ratio']]

    merged = ohlcv[['Open', 'High', 'Low', 'Close', 'Volume']].copy()
    merged = merged.join(funding, how='left')
    merged['funding_rate'] = merged['funding_rate'].ffill()
    merged = merged.join(oi, how='left')
    merged['open_interest'] = merged['open_interest'].ffill()
    merged = merged.join(ls, how='left')
    merged['ls_ratio'] = merged['ls_ratio'].ffill()

    # Pre-compute z-scores
    merged['funding_z'] = calc_zscore(merged['funding_rate'], 50).values
    merged['oi_change'] = merged['open_interest'].pct_change()
    merged['oi_change_z'] = calc_zscore(merged['oi_change'], 50).values
    merged['ls_z'] = calc_zscore(merged['ls_ratio'], 50).values

    merged = merged.dropna()
    merged.index = merged.index.tz_localize(None)

    print(f"  Merged: {len(merged)} bars, {merged.index[0]} to {merged.index[-1]}")
    return merged


class FundingZScore(Strategy):
    """S1: Extreme negative funding z-score. Shorts heavily overcrowded vs recent history."""
    RISK_PCT = 0.015
    STOP_MULT = 1.5
    ADX_CEIL = 28
    FUNDING_Z_THRESH = -1.5  # below -1.5 std = extreme short crowding
    RSI_CEIL = 55  # not overbought
    TRAIL_START = 2.0
    TRAIL_END = 0.5
    MAX_HOLD = 20

    def init(self):
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.funding_z = self.I(lambda x: pd.Series(x), self.data.funding_z)
        self.entry_price = 0.0; self.stop_price = 0.0; self.trail_stop = 0.0
        self.bars_held = 0; self.entry_atr = 0.0

    def next(self):
        if (self.atr[-1] != self.atr[-1] or self.adx[-1] != self.adx[-1] or
            self.sma200[-1] != self.sma200[-1] or self.funding_z[-1] != self.funding_z[-1]):
            return
        price = self.data.Close[-1]

        if self.position.is_long:
            self.bars_held += 1
            r = (price - self.entry_price) / max(self.entry_atr, 0.001)
            decay = min(self.bars_held / self.MAX_HOLD, 1.0)
            trail_m = self.TRAIL_START - (self.TRAIL_START - self.TRAIL_END) * decay
            nt = price - trail_m * self.atr[-1]
            if r >= 0.8: nt = max(nt, self.entry_price)
            self.trail_stop = max(self.trail_stop, nt)

            ex = None
            if price <= self.stop_price: ex = "STOP"
            elif price <= self.trail_stop: ex = "TRAIL"
            elif self.funding_z[-1] > 1.0: ex = "FUNDING_NORM"
            elif self.rsi[-1] > 72: ex = "RSI"
            elif self.bars_held >= self.MAX_HOLD: ex = "MAX_HOLD"
            if ex:
                self.position.close()
                pl = (price - self.entry_price) / self.entry_price * 100
                print(f"  EXIT {ex} | PL: {pl:+.2f}% | Bars: {self.bars_held} | R: {r:.2f}")
                self.entry_price = 0; self.stop_price = 0; self.trail_stop = 0
                self.bars_held = 0; self.entry_atr = 0
            return

        if self.position: return
        if price <= self.sma200[-1]: return
        if self.adx[-1] >= self.ADX_CEIL: return
        if self.rsi[-1] >= self.RSI_CEIL: return

        if self.funding_z[-1] < self.FUNDING_Z_THRESH:
            atr_val = self.atr[-1]
            sd = self.STOP_MULT * atr_val
            if sd <= 0: return
            sz = max(0.01, min(0.5, self.RISK_PCT / (sd / price)))
            self.buy(size=sz)
            self.entry_price = price; self.entry_atr = atr_val
            self.stop_price = price - sd
            self.trail_stop = price - self.TRAIL_START * atr_val
            self.bars_held = 0
            print(f"  ENTRY [FUND_Z] | Price: {price:.2f} | FZ: {self.funding_z[-1]:.2f} | ADX: {self.adx[-1]:.1f}")


class OISurge(Strategy):
    """S2: Sudden OI surge (z-score) at range support. Institutional accumulation."""
    RISK_PCT = 0.015
    STOP_MULT = 1.5
    ADX_CEIL = 28
    OI_Z_THRESH = 1.5  # OI change z-score > 1.5 = sudden OI spike
    RSI_CEIL = 45  # must be oversold area
    LOOKBACK = 20
    TRAIL_START = 2.0
    TRAIL_END = 0.5
    MAX_HOLD = 20

    def init(self):
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.oi_z = self.I(lambda x: pd.Series(x), self.data.oi_change_z)
        self.entry_price = 0.0; self.stop_price = 0.0; self.trail_stop = 0.0
        self.bars_held = 0; self.entry_atr = 0.0

    def next(self):
        if (self.atr[-1] != self.atr[-1] or self.adx[-1] != self.adx[-1] or
            self.sma200[-1] != self.sma200[-1] or self.oi_z[-1] != self.oi_z[-1]):
            return
        if len(self.data) < self.LOOKBACK + 5: return
        price = self.data.Close[-1]

        if self.position.is_long:
            self.bars_held += 1
            r = (price - self.entry_price) / max(self.entry_atr, 0.001)
            decay = min(self.bars_held / self.MAX_HOLD, 1.0)
            trail_m = self.TRAIL_START - (self.TRAIL_START - self.TRAIL_END) * decay
            nt = price - trail_m * self.atr[-1]
            if r >= 0.8: nt = max(nt, self.entry_price)
            self.trail_stop = max(self.trail_stop, nt)

            ex = None
            if price <= self.stop_price: ex = "STOP"
            elif price <= self.trail_stop: ex = "TRAIL"
            elif self.rsi[-1] > 70: ex = "RSI"
            elif self.bars_held >= self.MAX_HOLD: ex = "MAX_HOLD"
            if ex:
                self.position.close()
                pl = (price - self.entry_price) / self.entry_price * 100
                print(f"  EXIT {ex} | PL: {pl:+.2f}% | Bars: {self.bars_held} | R: {r:.2f}")
                self.entry_price = 0; self.stop_price = 0; self.trail_stop = 0
                self.bars_held = 0; self.entry_atr = 0
            return

        if self.position: return
        if price <= self.sma200[-1]: return
        if self.adx[-1] >= self.ADX_CEIL: return
        if self.rsi[-1] >= self.RSI_CEIL: return

        # Price near 20-bar low
        range_low = min(self.data.Low[-self.LOOKBACK:])
        if price > range_low * 1.05: return

        if self.oi_z[-1] > self.OI_Z_THRESH:
            atr_val = self.atr[-1]
            sd = self.STOP_MULT * atr_val
            if sd <= 0: return
            sz = max(0.01, min(0.5, self.RISK_PCT / (sd / price)))
            self.buy(size=sz)
            self.entry_price = price; self.entry_atr = atr_val
            self.stop_price = price - sd
            self.trail_stop = price - self.TRAIL_START * atr_val
            self.bars_held = 0
            print(f"  ENTRY [OI_SURGE] | Price: {price:.2f} | OI_Z: {self.oi_z[-1]:.2f} | RSI: {self.rsi[-1]:.1f}")


class CombinedAltData(Strategy):
    """S3: Combined - negative funding z + positive OI z + LS drop. Convergent signal."""
    RISK_PCT = 0.02
    STOP_MULT = 1.5
    ADX_CEIL = 28
    FUNDING_Z_THRESH = -1.0
    OI_Z_THRESH = 0.5  # mild OI surge
    LS_Z_THRESH = -0.5  # L/S ratio dropping (more shorts relative to recent)
    RSI_CEIL = 55
    TRAIL_START = 2.0
    TRAIL_END = 0.5
    MAX_HOLD = 20

    def init(self):
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.funding_z = self.I(lambda x: pd.Series(x), self.data.funding_z)
        self.oi_z = self.I(lambda x: pd.Series(x), self.data.oi_change_z)
        self.ls_z = self.I(lambda x: pd.Series(x), self.data.ls_z)
        self.entry_price = 0.0; self.stop_price = 0.0; self.trail_stop = 0.0
        self.bars_held = 0; self.entry_atr = 0.0

    def next(self):
        if (self.atr[-1] != self.atr[-1] or self.adx[-1] != self.adx[-1] or
            self.sma200[-1] != self.sma200[-1] or self.funding_z[-1] != self.funding_z[-1] or
            self.oi_z[-1] != self.oi_z[-1] or self.ls_z[-1] != self.ls_z[-1]):
            return
        price = self.data.Close[-1]

        if self.position.is_long:
            self.bars_held += 1
            r = (price - self.entry_price) / max(self.entry_atr, 0.001)
            decay = min(self.bars_held / self.MAX_HOLD, 1.0)
            trail_m = self.TRAIL_START - (self.TRAIL_START - self.TRAIL_END) * decay
            nt = price - trail_m * self.atr[-1]
            if r >= 0.8: nt = max(nt, self.entry_price)
            self.trail_stop = max(self.trail_stop, nt)

            ex = None
            if price <= self.stop_price: ex = "STOP"
            elif price <= self.trail_stop: ex = "TRAIL"
            elif self.funding_z[-1] > 1.0: ex = "FUND_NORM"
            elif self.rsi[-1] > 72: ex = "RSI"
            elif self.bars_held >= self.MAX_HOLD: ex = "MAX_HOLD"
            if ex:
                self.position.close()
                pl = (price - self.entry_price) / self.entry_price * 100
                print(f"  EXIT {ex} | PL: {pl:+.2f}% | Bars: {self.bars_held} | R: {r:.2f}")
                self.entry_price = 0; self.stop_price = 0; self.trail_stop = 0
                self.bars_held = 0; self.entry_atr = 0
            return

        if self.position: return
        if price <= self.sma200[-1]: return
        if self.adx[-1] >= self.ADX_CEIL: return
        if self.rsi[-1] >= self.RSI_CEIL: return

        # Require convergence: negative funding + OI surge + LS dropping
        signals = 0
        if self.funding_z[-1] < self.FUNDING_Z_THRESH: signals += 1
        if self.oi_z[-1] > self.OI_Z_THRESH: signals += 1
        if self.ls_z[-1] < self.LS_Z_THRESH: signals += 1

        if signals >= 2:  # at least 2 of 3 alt data signals agree
            atr_val = self.atr[-1]
            sd = self.STOP_MULT * atr_val
            if sd <= 0: return
            sz = max(0.01, min(0.5, self.RISK_PCT / (sd / price)))
            self.buy(size=sz)
            self.entry_price = price; self.entry_atr = atr_val
            self.stop_price = price - sd
            self.trail_stop = price - self.TRAIL_START * atr_val
            self.bars_held = 0
            print(f"  ENTRY [COMBO] | Price: {price:.2f} | FZ: {self.funding_z[-1]:.2f} OIZ: {self.oi_z[-1]:.2f} LSZ: {self.ls_z[-1]:.2f} | Signals: {signals}/3")


if __name__ == "__main__":
    ASSETS = [('SOL-USD', 'SOLUSDT'), ('BTC-USD', 'BTCUSDT'), ('ETH-USD', 'ETHUSDT')]
    STRATEGIES = [
        ('S1_FundingZScore', FundingZScore),
        ('S2_OISurge', OISurge),
        ('S3_CombinedAltData', CombinedAltData),
    ]

    all_results = []
    for strat_name, strat_cls in STRATEGIES:
        print(f"\n{'='*70}")
        print(f"  STRATEGY: {strat_name}")
        print(f"{'='*70}")
        for asset_sym, bybit_sym in ASSETS:
            print(f"\n--- {asset_sym} ---")
            df = prepare_merged_data(asset_sym, bybit_sym)
            bt = Backtest(df, strat_cls, cash=1_000_000, commission=0.001, exclusive_orders=True)
            stats = bt.run()
            s = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
            r = stats['Return [%]']
            dd = stats['Max. Drawdown [%]']
            t = stats['# Trades']
            wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
            pf = stats['Profit Factor'] if pd.notna(stats['Profit Factor']) else 0
            result = {'Strategy': strat_name, 'Asset': asset_sym, 'Sharpe': round(s, 4),
                      'Return%': round(r, 2), 'MaxDD%': round(dd, 2), 'Trades': t,
                      'WR%': round(wr, 1), 'PF': round(pf, 2)}
            all_results.append(result)
            print(f"  >> S={s:.4f}, Ret={r:.1f}%, DD={dd:.2f}%, Trades={t}, WR={wr:.1f}%, PF={pf:.2f}")

    print(f"\n{'='*70}")
    print("  SUMMARY")
    print(f"{'='*70}")
    for r in all_results:
        q = "PASS" if r['Sharpe'] > 0.8 and r['MaxDD%'] > -8 and r['WR%'] > 60 and r['Trades'] > 40 and r['PF'] > 1.3 else "FAIL"
        print(f"  [{q}] {r['Strategy']:25s} {r['Asset']:10s} S={r['Sharpe']:6.2f} Ret={r['Return%']:+7.1f}% DD={r['MaxDD%']:6.2f}% T={r['Trades']:4d} WR={r['WR%']:5.1f}% PF={r['PF']:5.2f}")
