"""
CB43 - Alternative Data Sideways Strategies
Uses funding rate, open interest, and long/short ratio as PRIMARY entry signals.
OHLCV indicators (ADX, BB, RSI) are REGIME FILTERS only, not entry signals.
3 strategies: FundingMeanReversion, OIRangeAccumulation, CrowdedShortFade
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy

# ========== DATA DIRECTORIES ==========
OHLCV_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
ALTDATA_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data'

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

def calc_bb_mid(close, period=20):
    return pd.Series(close).rolling(period).mean()

def calc_bb_lower(close, period=20, std_mult=2.0):
    c = pd.Series(close)
    mid = c.rolling(period).mean()
    std = c.rolling(period).std()
    return mid - std_mult * std

def calc_ema(close, period):
    return pd.Series(close).ewm(span=period, adjust=False).mean()

def calc_sma(close, period=200):
    return pd.Series(close).rolling(period).mean()


# ========== DATA PREPARATION ==========

def prepare_merged_data(asset_symbol, bybit_symbol):
    """Merge OHLCV 4h data with funding (8h->4h), OI (4h), and L/S ratio (4h)."""

    # Load OHLCV
    ohlcv_path = os.path.join(OHLCV_DIR, f'{asset_symbol}-4h.csv')
    ohlcv = pd.read_csv(ohlcv_path, parse_dates=['datetime'])
    ohlcv = ohlcv.rename(columns={
        'datetime': 'Date', 'open': 'Open', 'high': 'High',
        'low': 'Low', 'close': 'Close', 'volume': 'Volume'
    })
    ohlcv = ohlcv.set_index('Date')
    ohlcv.index = ohlcv.index.tz_localize('UTC')

    # Load funding rates (8h intervals)
    funding = pd.read_csv(os.path.join(ALTDATA_DIR, f'{bybit_symbol}_funding.csv'))
    funding['Date'] = pd.to_datetime(funding['datetime'], utc=True)
    funding = funding.set_index('Date')[['funding_rate']]

    # Load OI (4h intervals)
    oi = pd.read_csv(os.path.join(ALTDATA_DIR, f'{bybit_symbol}_oi.csv'))
    oi['Date'] = pd.to_datetime(oi['datetime'], utc=True)
    oi = oi.set_index('Date')[['open_interest']]

    # Load L/S ratio (4h intervals)
    ls = pd.read_csv(os.path.join(ALTDATA_DIR, f'{bybit_symbol}_lsratio.csv'))
    ls['Date'] = pd.to_datetime(ls['datetime'], utc=True)
    ls['ls_ratio'] = ls['buy_ratio'] / ls['sell_ratio']
    ls = ls.set_index('Date')[['buy_ratio', 'sell_ratio', 'ls_ratio']]

    # Merge: reindex alt data to OHLCV timestamps, forward-fill funding (8h->4h)
    merged = ohlcv[['Open', 'High', 'Low', 'Close', 'Volume']].copy()
    merged = merged.join(funding, how='left')
    merged['funding_rate'] = merged['funding_rate'].ffill()

    merged = merged.join(oi, how='left')
    merged['open_interest'] = merged['open_interest'].ffill()

    merged = merged.join(ls, how='left')
    merged['ls_ratio'] = merged['ls_ratio'].ffill()
    merged['buy_ratio'] = merged['buy_ratio'].ffill()
    merged['sell_ratio'] = merged['sell_ratio'].ffill()

    # Drop rows where alt data is NaN (before alt data starts)
    merged = merged.dropna(subset=['funding_rate', 'open_interest', 'ls_ratio'])

    # Remove timezone for backtesting.py compatibility
    merged.index = merged.index.tz_localize(None)

    print(f"  Merged data: {len(merged)} bars, {merged.index[0]} to {merged.index[-1]}")
    print(f"  Funding NaN: {merged['funding_rate'].isna().sum()}, OI NaN: {merged['open_interest'].isna().sum()}, LS NaN: {merged['ls_ratio'].isna().sum()}")

    return merged


# ========== STRATEGY 1: FundingMeanReversion ==========

class FundingMeanReversion(Strategy):
    """
    PRIMARY SIGNAL: Negative funding rate (shorts overextended in range).
    REGIME FILTER: ADX < 25 + price > SMA200.
    ENTRY: funding_rate < threshold + price near BB lower band.
    EXIT: funding normalizes OR price hits BB mid OR trailing stop.
    """
    RISK_PCT = 0.015
    STOP_MULT = 1.5
    ADX_CEIL = 28
    FUNDING_THRESHOLD = -0.0001  # -0.01% (relaxed from -0.02%)
    TRAIL_START = 2.0
    TRAIL_END = 0.5
    MAX_HOLD = 18

    def init(self):
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.bb_mid = self.I(calc_bb_mid, self.data.Close, 20)
        self.funding = self.I(lambda x: pd.Series(x), self.data.funding_rate)

        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trail_stop = 0.0
        self.bars_held = 0
        self.entry_atr = 0.0

    def next(self):
        if (self.atr[-1] != self.atr[-1] or self.adx[-1] != self.adx[-1] or
            self.sma200[-1] != self.sma200[-1] or self.funding[-1] != self.funding[-1] or
            self.bb_mid[-1] != self.bb_mid[-1]):
            return

        price = self.data.Close[-1]

        # EXIT
        if self.position.is_long:
            self.bars_held += 1
            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0

            # Time-decay trail
            decay_frac = min(self.bars_held / max(self.MAX_HOLD, 1), 1.0)
            trail_mult = self.TRAIL_START - (self.TRAIL_START - self.TRAIL_END) * decay_frac
            new_trail = price - trail_mult * self.atr[-1]
            if r_multiple >= 0.8:
                new_trail = max(new_trail, self.entry_price)
            self.trail_stop = max(self.trail_stop, new_trail)

            exit_reason = None
            if price <= self.stop_price:
                exit_reason = "STOP"
            elif price <= self.trail_stop:
                exit_reason = "TRAIL"
            elif self.funding[-1] >= 0.0001:  # funding normalized to positive
                exit_reason = "FUNDING_NORM"
            elif price >= self.bb_mid[-1]:
                exit_reason = "BB_MID"
            elif self.rsi[-1] > 70:
                exit_reason = "RSI_EXIT"
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = "MAX_HOLD"

            if exit_reason:
                self.position.close()
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  EXIT {exit_reason} | PL: {pl_pct:+.2f}% | Bars: {self.bars_held} | R: {r_multiple:.2f}")
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trail_stop = 0.0
                self.bars_held = 0
                self.entry_atr = 0.0
            return

        # ENTRY
        if self.position:
            return
        if price <= self.sma200[-1]:
            return
        if self.adx[-1] >= self.ADX_CEIL:
            return

        # PRIMARY SIGNAL: negative funding rate (shorts overextended) + RSI<50 (not overbought)
        if self.funding[-1] < self.FUNDING_THRESHOLD and self.rsi[-1] < 50:
            atr_val = self.atr[-1]
            stop_dist = self.STOP_MULT * atr_val
            if stop_dist <= 0:
                return
            size = max(0.01, min(0.5, self.RISK_PCT / (stop_dist / price)))
            self.buy(size=size)
            self.entry_price = price
            self.entry_atr = atr_val
            self.stop_price = price - stop_dist
            self.trail_stop = price - self.TRAIL_START * atr_val
            self.bars_held = 0
            print(f"  ENTRY [FUNDING] | Price: {price:.2f} | Funding: {self.funding[-1]:.6f} | ADX: {self.adx[-1]:.1f}")


# ========== STRATEGY 2: OIRangeAccumulation ==========

class OIRangeAccumulation(Strategy):
    """
    PRIMARY SIGNAL: OI rising 3 consecutive bars at range support.
    REGIME FILTER: ADX < 25 + price > SMA200.
    ENTRY: 3 consecutive OI increases + price within 2% of 20-bar low + RSI < 40.
    EXIT: price at 20-bar high OR OI drops >5% OR trailing stop.
    """
    RISK_PCT = 0.015
    STOP_MULT = 1.5
    ADX_CEIL = 28
    OI_CONSEC = 2  # relaxed from 3
    PRICE_RANGE_PCT = 0.05  # relaxed from 2% to 5% of 20-bar low
    RSI_ENTRY = 50  # relaxed from 40
    OI_DROP_EXIT = 0.05  # 5% OI drop = exit
    LOOKBACK = 20
    TRAIL_START = 2.0
    TRAIL_END = 0.5
    MAX_HOLD = 18

    def init(self):
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.oi = self.I(lambda x: pd.Series(x), self.data.open_interest)

        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trail_stop = 0.0
        self.bars_held = 0
        self.entry_atr = 0.0
        self.entry_oi = 0.0

    def next(self):
        if (self.atr[-1] != self.atr[-1] or self.adx[-1] != self.adx[-1] or
            self.sma200[-1] != self.sma200[-1] or self.oi[-1] != self.oi[-1] or
            self.rsi[-1] != self.rsi[-1]):
            return
        if len(self.data) < self.LOOKBACK + 5:
            return

        price = self.data.Close[-1]

        # EXIT
        if self.position.is_long:
            self.bars_held += 1
            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0

            decay_frac = min(self.bars_held / max(self.MAX_HOLD, 1), 1.0)
            trail_mult = self.TRAIL_START - (self.TRAIL_START - self.TRAIL_END) * decay_frac
            new_trail = price - trail_mult * self.atr[-1]
            if r_multiple >= 0.8:
                new_trail = max(new_trail, self.entry_price)
            self.trail_stop = max(self.trail_stop, new_trail)

            # 20-bar high (range resistance)
            range_high = max(self.data.High[-self.LOOKBACK:])

            # OI drop check
            oi_drop = (self.oi[-1] - self.entry_oi) / max(self.entry_oi, 1) if self.entry_oi > 0 else 0

            exit_reason = None
            if price <= self.stop_price:
                exit_reason = "STOP"
            elif price <= self.trail_stop:
                exit_reason = "TRAIL"
            elif price >= range_high:
                exit_reason = "RANGE_HIGH"
            elif oi_drop < -self.OI_DROP_EXIT:
                exit_reason = f"OI_DROP({oi_drop:.1%})"
            elif self.rsi[-1] > 70:
                exit_reason = "RSI_EXIT"
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = "MAX_HOLD"

            if exit_reason:
                self.position.close()
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  EXIT {exit_reason} | PL: {pl_pct:+.2f}% | Bars: {self.bars_held} | R: {r_multiple:.2f}")
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trail_stop = 0.0
                self.bars_held = 0
                self.entry_atr = 0.0
                self.entry_oi = 0.0
            return

        # ENTRY
        if self.position:
            return
        if price <= self.sma200[-1]:
            return
        if self.adx[-1] >= self.ADX_CEIL:
            return
        if self.rsi[-1] >= self.RSI_ENTRY:
            return

        # Check 3 consecutive OI increases
        oi_rising = True
        for i in range(1, self.OI_CONSEC + 1):
            if self.oi[-i] <= self.oi[-i-1]:
                oi_rising = False
                break

        if not oi_rising:
            return

        # Price near 20-bar low (within 2%)
        range_low = min(self.data.Low[-self.LOOKBACK:])
        if price > range_low * (1 + self.PRICE_RANGE_PCT):
            return

        atr_val = self.atr[-1]
        stop_dist = self.STOP_MULT * atr_val
        if stop_dist <= 0:
            return
        size = max(0.01, min(0.5, self.RISK_PCT / (stop_dist / price)))
        self.buy(size=size)
        self.entry_price = price
        self.entry_atr = atr_val
        self.stop_price = price - stop_dist
        self.trail_stop = price - self.TRAIL_START * atr_val
        self.bars_held = 0
        self.entry_oi = self.oi[-1]
        print(f"  ENTRY [OI_ACCUM] | Price: {price:.2f} | OI: {self.oi[-1]:.0f} | RSI: {self.rsi[-1]:.1f} | ADX: {self.adx[-1]:.1f}")


# ========== STRATEGY 3: CrowdedShortFade ==========

class CrowdedShortFade(Strategy):
    """
    PRIMARY SIGNAL: L/S ratio drops to extreme low (percentile-based).
    REGIME FILTER: ADX < 28 + price > EMA50 + CCI > -100.
    ENTRY: ls_ratio rolling percentile < 10th (more shorts than usual).
    EXIT: ls_ratio normalizes above 50th pctile OR trailing stop.
    """
    RISK_PCT = 0.01
    STOP_MULT = 1.5
    ADX_CEIL = 28
    LS_PCTILE_THRESH = 10  # entry when LS ratio in bottom 10th percentile
    LS_NORM_PCTILE = 50  # exit when LS ratio recovers above 50th pctile
    LS_WINDOW = 200  # rolling window for percentile calc
    CCI_FLOOR = -100
    TRAIL_START = 2.0
    TRAIL_END = 0.5
    MAX_HOLD = 18

    def init(self):
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.ema50 = self.I(calc_ema, self.data.Close, 50)
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, 20)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.ls_ratio = self.I(lambda x: pd.Series(x), self.data.ls_ratio)

        # Pre-compute LS ratio rolling percentile
        ls = pd.Series(self.data.ls_ratio)
        self.ls_pctile = self.I(
            lambda x: pd.Series(x).rolling(self.LS_WINDOW).apply(
                lambda w: pd.Series(w).rank(pct=True).iloc[-1] * 100, raw=False
            ),
            self.data.ls_ratio
        )

        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trail_stop = 0.0
        self.bars_held = 0
        self.entry_atr = 0.0

    def next(self):
        if (self.atr[-1] != self.atr[-1] or self.adx[-1] != self.adx[-1] or
            self.ema50[-1] != self.ema50[-1] or self.cci[-1] != self.cci[-1] or
            self.ls_ratio[-1] != self.ls_ratio[-1] or self.ls_pctile[-1] != self.ls_pctile[-1] or
            self.sma200[-1] != self.sma200[-1]):
            return

        price = self.data.Close[-1]

        # EXIT
        if self.position.is_long:
            self.bars_held += 1
            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0

            decay_frac = min(self.bars_held / max(self.MAX_HOLD, 1), 1.0)
            trail_mult = self.TRAIL_START - (self.TRAIL_START - self.TRAIL_END) * decay_frac
            new_trail = price - trail_mult * self.atr[-1]
            if r_multiple >= 0.8:
                new_trail = max(new_trail, self.entry_price)
            self.trail_stop = max(self.trail_stop, new_trail)

            exit_reason = None
            if price <= self.stop_price:
                exit_reason = "STOP"
            elif price <= self.trail_stop:
                exit_reason = "TRAIL"
            elif self.ls_pctile[-1] >= self.LS_NORM_PCTILE:
                exit_reason = "LS_NORMALIZED"
            elif self.rsi[-1] > 70:
                exit_reason = "RSI_EXIT"
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = "MAX_HOLD"

            if exit_reason:
                self.position.close()
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                print(f"  EXIT {exit_reason} | PL: {pl_pct:+.2f}% | Bars: {self.bars_held} | R: {r_multiple:.2f}")
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trail_stop = 0.0
                self.bars_held = 0
                self.entry_atr = 0.0
            return

        # ENTRY
        if self.position:
            return
        if price <= self.sma200[-1]:
            return
        if self.adx[-1] >= self.ADX_CEIL:
            return
        if price <= self.ema50[-1]:
            return
        if self.cci[-1] <= self.CCI_FLOOR:
            return

        # PRIMARY SIGNAL: LS ratio in bottom 10th percentile (crowded shorts relative to history)
        if self.ls_pctile[-1] < self.LS_PCTILE_THRESH:
            atr_val = self.atr[-1]
            stop_dist = self.STOP_MULT * atr_val
            if stop_dist <= 0:
                return
            size = max(0.01, min(0.5, self.RISK_PCT / (stop_dist / price)))
            self.buy(size=size)
            self.entry_price = price
            self.entry_atr = atr_val
            self.stop_price = price - stop_dist
            self.trail_stop = price - self.TRAIL_START * atr_val
            self.bars_held = 0
            print(f"  ENTRY [LS_CROWD] | Price: {price:.2f} | LS: {self.ls_ratio[-1]:.2f} | LS_pctile: {self.ls_pctile[-1]:.1f} | ADX: {self.adx[-1]:.1f}")


# ========== EXECUTION ==========

if __name__ == "__main__":
    ASSETS = [
        ('SOL-USD', 'SOLUSDT'),
        ('BTC-USD', 'BTCUSDT'),
        ('ETH-USD', 'ETHUSDT'),
    ]

    STRATEGIES = [
        ('S1_FundingMeanReversion', FundingMeanReversion),
        ('S2_OIRangeAccumulation', OIRangeAccumulation),
        ('S3_CrowdedShortFade', CrowdedShortFade),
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
            sqn = stats['SQN'] if pd.notna(stats['SQN']) else 0

            result = {
                'Strategy': strat_name,
                'Asset': asset_sym,
                'Sharpe': round(s, 4),
                'Return%': round(r, 2),
                'MaxDD%': round(dd, 2),
                'Trades': t,
                'WR%': round(wr, 1),
                'PF': round(pf, 2),
                'SQN': round(sqn, 2),
            }
            all_results.append(result)
            print(f"  >> S={s:.4f}, Ret={r:.1f}%, DD={dd:.2f}%, Trades={t}, WR={wr:.1f}%, PF={pf:.2f}")

    print(f"\n\n{'='*70}")
    print("  SUMMARY - ALL STRATEGIES")
    print(f"{'='*70}")
    for r in all_results:
        q = "PASS" if r['Sharpe'] > 0.8 and r['MaxDD%'] > -8 and r['WR%'] > 60 and r['Trades'] > 40 and r['PF'] > 1.3 else "FAIL"
        print(f"  [{q}] {r['Strategy']:30s} {r['Asset']:10s} S={r['Sharpe']:6.2f} Ret={r['Return%']:+7.1f}% DD={r['MaxDD%']:6.2f}% T={r['Trades']:4d} WR={r['WR%']:5.1f}% PF={r['PF']:5.2f}")
