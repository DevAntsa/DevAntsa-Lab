"""Manual backtest harness for testing strategy improvements."""
import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest
import warnings
warnings.filterwarnings('ignore')

DATA_DIR = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

def load_data(asset):
    df = pd.read_csv(f'{DATA_DIR}/{asset}-USD-4h.csv')
    df['datetime'] = pd.to_datetime(df['datetime'])
    df = df.set_index('datetime')
    df.columns = ['Open', 'High', 'Low', 'Close', 'Volume']
    return df

BTC = load_data('BTC')
ETH = load_data('ETH')
SOL = load_data('SOL')

def RSI(close, period=14):
    close = pd.Series(close)
    delta = close.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def ATR(high, low, close, period=14):
    high, low, close = pd.Series(high), pd.Series(low), pd.Series(close)
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def ADX_DI(high, low, close, period=14):
    high, low, close = pd.Series(high), pd.Series(low), pd.Series(close)
    plus_dm = high.diff(); minus_dm = -low.diff()
    plus_dm[plus_dm < 0] = 0; minus_dm[minus_dm < 0] = 0
    plus_dm[plus_dm < minus_dm] = 0; minus_dm[minus_dm < plus_dm] = 0
    tr = pd.concat([high-low, abs(high-close.shift(1)), abs(low-close.shift(1))], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    plus_di = 100 * plus_dm.rolling(period).mean() / atr
    minus_di = 100 * minus_dm.rolling(period).mean() / atr
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    adx = dx.rolling(period).mean()
    return adx, plus_di, minus_di

def run_test(strategy_class, data, name=""):
    bt = Backtest(data, strategy_class, cash=1_000_000, commission=0.001)
    stats = bt.run()
    ret = float(stats['Return [%]'])
    sharpe = float(stats['Sharpe Ratio']) if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else 0.0
    sortino = float(stats['Sortino Ratio']) if stats['Sortino Ratio'] == stats['Sortino Ratio'] else 0.0
    dd = float(stats['Max. Drawdown [%]'])
    trades = int(stats['# Trades'])
    wr = float(stats['Win Rate [%]']) if stats['Win Rate [%]'] == stats['Win Rate [%]'] else 0.0
    return {'name': name, 'return': ret, 'sharpe': sharpe, 'sortino': sortino, 'dd': dd, 'trades': trades, 'wr': wr}

def run_all_assets(strategy_class, label):
    results = []
    for asset, data in [('BTC', BTC), ('ETH', ETH), ('SOL', SOL)]:
        r = run_test(strategy_class, data, f"{label} {asset}")
        results.append(r)
    return results

def print_results(results, label=""):
    print(f"\n{'='*80}")
    print(f"  {label}")
    print(f"{'='*80}")
    print(f"  {'Asset':<8} {'Return%':>8} {'Sharpe':>8} {'Sortino':>8} {'MaxDD%':>8} {'Trades':>7} {'WinR%':>7}")
    print(f"  {'-'*54}")
    for r in results:
        asset = r['name'].split()[-1]
        print(f"  {asset:<8} {r['return']:>8.2f} {r['sharpe']:>8.2f} {r['sortino']:>8.2f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>7.1f}")

# ============================================================
# BASELINE: StructuralFade (current portfolio version)
# ============================================================
class StructuralFade_Baseline(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)
        self.low15 = self.I(lambda x: pd.Series(x).rolling(18).min().shift(1), self.data.Low)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0: return
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0
                return
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            rsi_fade = self.rsi[-1] < 50 and (self.rsi[-2] >= 50 or self.rsi[-3] >= 50)
            structural_break = self.data.Close[-1] < self.low15[-1]
            volume_ok = self.data.Volume[-1] > 1.5 * self.vol_avg[-1]
            if bear_ok and rsi_fade and structural_break and volume_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = 2.0 * atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)
            if risk_multiples >= 2.5: trail_mult = 1.5
            elif risk_multiples >= 1.0: trail_mult = 1.8
            else: trail_mult = 2.0
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail
            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0

# ============================================================
# TEST A: StructuralFade + Dual Reversal Exit (EMA50)
# ============================================================
class StructuralFade_DualExit(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(24).mean(), self.data.Volume)
        self.low15 = self.I(lambda x: pd.Series(x).rolling(18).min().shift(1), self.data.Low)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0: return
        if self.position and self.entry_price:
            # DUAL REVERSAL EXIT: SMA200 OR EMA50 reclaim
            if self.data.Close[-1] >= self.sma200[-1] or self.data.Close[-1] > self.ema50[-1] * 1.005:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0
                return
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            rsi_fade = self.rsi[-1] < 50 and (self.rsi[-2] >= 50 or self.rsi[-3] >= 50)
            structural_break = self.data.Close[-1] < self.low15[-1]
            volume_ok = self.data.Volume[-1] > 1.5 * self.vol_avg[-1]
            if bear_ok and rsi_fade and structural_break and volume_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = 2.0 * atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)
            if risk_multiples >= 2.5: trail_mult = 1.5
            elif risk_multiples >= 1.0: trail_mult = 1.8
            else: trail_mult = 2.0
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail
            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0

# ============================================================
# TEST B: StructuralFade + ADX gate (replace volume with ADX)
# ============================================================
class StructuralFade_ADX(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.low15 = self.I(lambda x: pd.Series(x).rolling(18).min().shift(1), self.data.Low)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.adx, self.plus_di, self.minus_di = self.I(ADX_DI, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0: return
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0
                return
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            rsi_fade = self.rsi[-1] < 50 and (self.rsi[-2] >= 50 or self.rsi[-3] >= 50)
            structural_break = self.data.Close[-1] < self.low15[-1]
            # ADX instead of volume
            adx_ok = self.adx[-1] > 20 and self.minus_di[-1] > self.plus_di[-1]
            if bear_ok and rsi_fade and structural_break and adx_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = 2.0 * atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)
            if risk_multiples >= 2.5: trail_mult = 1.5
            elif risk_multiples >= 1.0: trail_mult = 1.8
            else: trail_mult = 2.0
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail
            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0

# ============================================================
# TEST AB: StructuralFade + ADX + Dual Exit (combined best)
# ============================================================
class StructuralFade_ADX_DualExit(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.low15 = self.I(lambda x: pd.Series(x).rolling(18).min().shift(1), self.data.Low)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.adx, self.plus_di, self.minus_di = self.I(ADX_DI, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.lowest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0: return
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1] or self.data.Close[-1] > self.ema50[-1] * 1.005:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0
                return
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            rsi_fade = self.rsi[-1] < 50 and (self.rsi[-2] >= 50 or self.rsi[-3] >= 50)
            structural_break = self.data.Close[-1] < self.low15[-1]
            adx_ok = self.adx[-1] > 20 and self.minus_di[-1] > self.plus_di[-1]
            if bear_ok and rsi_fade and structural_break and adx_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = 2.0 * atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)
            if risk_multiples >= 2.5: trail_mult = 1.5
            elif risk_multiples >= 1.0: trail_mult = 1.8
            else: trail_mult = 2.0
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail
            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0

# ============================================================
# EMARejectionADX BASELINE (current portfolio)
# ============================================================
class EMARejectionADX_Baseline(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.adx, self.plus_di, self.minus_di = self.I(ADX_DI, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None

    def next(self):
        if self.atr[-1] is None or np.isnan(self.atr[-1]) or self.atr[-1] <= 0: return
        atr = self.atr[-1]
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None
                return
            primary_reversal = self.data.Close[-1] > self.ema50[-1] * 1.005 or self.adx[-1] < 20
            secondary_reversal = self.rsi[-1] > 52 or self.plus_di[-1] > self.minus_di[-1]
            if primary_reversal or secondary_reversal:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None
                return
        if not self.position:
            proximity = any(abs(self.data.Close[-i] - self.ema50[-i]) / self.ema50[-i] <= 0.005 for i in range(1, 4))
            rejection = self.data.Close[-1] < self.ema50[-1] * (1 - 0.005)
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            adx_strong = self.adx[-1] > 20
            bear_dir = self.minus_di[-1] > self.plus_di[-1]
            rsi_bear = self.rsi[-1] < 48
            if bear_ok and proximity and rejection and adx_strong and bear_dir and rsi_bear:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price; self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]; self.initial_atr = atr; self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry: self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = (2.0 * self.initial_atr) / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)
            if risk_multiples >= 2.5: trail_mult = 1.5
            elif risk_multiples >= 1.0: trail_mult = 1.8
            else: trail_mult = 2.0
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop: self.trailing_stop = new_trail
            if risk_multiples >= 1.0: self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None

# ============================================================
# TEST C: EMARejectionADX - Relax secondary exit (RSI>55)
# ============================================================
class EMARejectionADX_RelaxExit(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.adx, self.plus_di, self.minus_di = self.I(ADX_DI, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None

    def next(self):
        if self.atr[-1] is None or np.isnan(self.atr[-1]) or self.atr[-1] <= 0: return
        atr = self.atr[-1]
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None
                return
            primary_reversal = self.data.Close[-1] > self.ema50[-1] * 1.005 or self.adx[-1] < 20
            secondary_reversal = self.rsi[-1] > 55 or self.plus_di[-1] > self.minus_di[-1]  # RELAXED from 52 to 55
            if primary_reversal or secondary_reversal:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None
                return
        if not self.position:
            proximity = any(abs(self.data.Close[-i] - self.ema50[-i]) / self.ema50[-i] <= 0.005 for i in range(1, 4))
            rejection = self.data.Close[-1] < self.ema50[-1] * (1 - 0.005)
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            adx_strong = self.adx[-1] > 20
            bear_dir = self.minus_di[-1] > self.plus_di[-1]
            rsi_bear = self.rsi[-1] < 48
            if bear_ok and proximity and rejection and adx_strong and bear_dir and rsi_bear:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price; self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]; self.initial_atr = atr; self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry: self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = (2.0 * self.initial_atr) / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)
            if risk_multiples >= 2.5: trail_mult = 1.5
            elif risk_multiples >= 1.0: trail_mult = 1.8
            else: trail_mult = 2.0
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop: self.trailing_stop = new_trail
            if risk_multiples >= 1.0: self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None

# ============================================================
# TEST D: EMARejectionADX - Primary exit only (remove secondary)
# ============================================================
class EMARejectionADX_PrimaryOnly(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.adx, self.plus_di, self.minus_di = self.I(ADX_DI, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None

    def next(self):
        if self.atr[-1] is None or np.isnan(self.atr[-1]) or self.atr[-1] <= 0: return
        atr = self.atr[-1]
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None
                return
            # PRIMARY ONLY: EMA50 reclaim or ADX weakening (NO secondary RSI/DI exit)
            primary_reversal = self.data.Close[-1] > self.ema50[-1] * 1.005 or self.adx[-1] < 20
            if primary_reversal:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None
                return
        if not self.position:
            proximity = any(abs(self.data.Close[-i] - self.ema50[-i]) / self.ema50[-i] <= 0.005 for i in range(1, 4))
            rejection = self.data.Close[-1] < self.ema50[-1] * (1 - 0.005)
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            adx_strong = self.adx[-1] > 20
            bear_dir = self.minus_di[-1] > self.plus_di[-1]
            rsi_bear = self.rsi[-1] < 48
            if bear_ok and proximity and rejection and adx_strong and bear_dir and rsi_bear:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price; self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]; self.initial_atr = atr; self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry: self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = (2.0 * self.initial_atr) / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)
            if risk_multiples >= 2.5: trail_mult = 1.5
            elif risk_multiples >= 1.0: trail_mult = 1.8
            else: trail_mult = 2.0
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop: self.trailing_stop = new_trail
            if risk_multiples >= 1.0: self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None


# ============================================================
# BASELINE: EscalatingPanic (current portfolio version)
# ============================================================
def EMA(close, period=20):
    return pd.Series(close).ewm(span=period).mean()

class EscalatingPanic_Baseline(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(230).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.low15 = self.I(lambda x: pd.Series(x).rolling(18).min().shift(1), self.data.Low)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.vol_ma = self.I(lambda x: pd.Series(x).rolling(10).mean(), self.data.Volume)
        self.momentum = self.I(lambda x: (pd.Series(x) - pd.Series(x).shift(8)) / pd.Series(x).shift(8), self.data.Close)
        self.ema20 = self.I(EMA, self.data.Close, 20)
        self.ema50 = self.I(EMA, self.data.Close, 50)
        self.entry_price = None; self.trailing_stop = None; self.bars_held = 0
        self.lowest_since_entry = None; self.initial_stop = None; self.initial_risk = 0.0

    def next(self):
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_stop = None; self.initial_risk = 0.0; self.bars_held = 0
                return
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            three_red = (self.data.Close[-1] < self.data.Open[-1] and
                         self.data.Close[-2] < self.data.Open[-2] and
                         self.data.Close[-3] < self.data.Open[-3])
            vol_ok = self.data.Volume[-1] > 2.3 * self.vol_ma[-1]
            breakdown = self.data.Close[-1] < self.low15[-1]
            rsi_ok = self.rsi[-1] < 42
            momentum_ok = self.momentum[-1] < 0.0
            ema_ok = self.ema20[-1] < self.ema50[-1]
            if bear_ok and three_red and vol_ok and breakdown and rsi_ok and momentum_ok and ema_ok:
                entry_price = self.data.Close[-1]
                stop_price = entry_price + 2.0 * self.atr[-1]
                stop_dist = stop_price - entry_price
                if stop_dist > 0:
                    raw_size = 0.015 / (stop_dist / entry_price)
                    size = max(0.015, min(0.5, raw_size))
                    if 0 < size < 1:
                        self.sell(size=size)
                        self.entry_price = entry_price; self.trailing_stop = stop_price
                        self.lowest_since_entry = self.data.Low[-1]; self.initial_stop = stop_price
                        self.initial_risk = stop_dist / entry_price; self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry: self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            risk_multiples = profit_pct / max(self.initial_risk, 0.001)
            if risk_multiples >= 1.75: trail_mult = 1.5
            elif risk_multiples >= 0.6: trail_mult = 2.0
            else: trail_mult = 2.5
            # FIXED distance trail (original)
            new_trail = self.lowest_since_entry + trail_mult * (self.initial_stop - self.entry_price)
            if new_trail < self.trailing_stop: self.trailing_stop = new_trail
            if risk_multiples >= 1.0: self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_stop = None; self.initial_risk = 0.0; self.bars_held = 0
            elif self.bars_held >= 120:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_stop = None; self.initial_risk = 0.0; self.bars_held = 0

# ============================================================
# TEST E: EscalatingPanic + Dynamic ATR trail (replace fixed)
# Hypothesis: Dynamic ATR adapts to current volatility. Fixed
# trail uses entry-time ATR which may be stale after 50+ bars.
# ============================================================
class EscalatingPanic_DynATR(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(230).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.low15 = self.I(lambda x: pd.Series(x).rolling(18).min().shift(1), self.data.Low)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.vol_ma = self.I(lambda x: pd.Series(x).rolling(10).mean(), self.data.Volume)
        self.momentum = self.I(lambda x: (pd.Series(x) - pd.Series(x).shift(8)) / pd.Series(x).shift(8), self.data.Close)
        self.ema20 = self.I(EMA, self.data.Close, 20)
        self.ema50 = self.I(EMA, self.data.Close, 50)
        self.entry_price = None; self.trailing_stop = None; self.bars_held = 0
        self.lowest_since_entry = None; self.initial_risk = 0.0

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0: return
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_risk = 0.0; self.bars_held = 0
                return
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            three_red = (self.data.Close[-1] < self.data.Open[-1] and
                         self.data.Close[-2] < self.data.Open[-2] and
                         self.data.Close[-3] < self.data.Open[-3])
            vol_ok = self.data.Volume[-1] > 2.3 * self.vol_ma[-1]
            breakdown = self.data.Close[-1] < self.low15[-1]
            rsi_ok = self.rsi[-1] < 42
            momentum_ok = self.momentum[-1] < 0.0
            ema_ok = self.ema20[-1] < self.ema50[-1]
            if bear_ok and three_red and vol_ok and breakdown and rsi_ok and momentum_ok and ema_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr
                if stop_dist > 0:
                    raw_size = 0.015 / (stop_dist / entry_price)
                    size = max(0.015, min(0.5, raw_size))
                    if 0 < size < 1:
                        self.sell(size=size)
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price + stop_dist
                        self.lowest_since_entry = self.data.Low[-1]
                        self.initial_risk = stop_dist / entry_price; self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry: self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            risk_multiples = profit_pct / max(self.initial_risk, 0.001)
            if risk_multiples >= 1.75: trail_mult = 1.5
            elif risk_multiples >= 0.6: trail_mult = 2.0
            else: trail_mult = 2.5
            # DYNAMIC ATR trail (key change from baseline)
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop: self.trailing_stop = new_trail
            if risk_multiples >= 1.0: self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_risk = 0.0; self.bars_held = 0
            elif self.bars_held >= 120:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_risk = 0.0; self.bars_held = 0

# ============================================================
# TEST F: EscalatingPanic + Dual Reversal Exit (EMA50)
# Hypothesis: EMA50 reclaim = early bear thesis invalidation
# ============================================================
class EscalatingPanic_DualExit(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(230).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.low15 = self.I(lambda x: pd.Series(x).rolling(18).min().shift(1), self.data.Low)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.vol_ma = self.I(lambda x: pd.Series(x).rolling(10).mean(), self.data.Volume)
        self.momentum = self.I(lambda x: (pd.Series(x) - pd.Series(x).shift(8)) / pd.Series(x).shift(8), self.data.Close)
        self.ema20 = self.I(EMA, self.data.Close, 20)
        self.ema50 = self.I(EMA, self.data.Close, 50)
        self.entry_price = None; self.trailing_stop = None; self.bars_held = 0
        self.lowest_since_entry = None; self.initial_stop = None; self.initial_risk = 0.0

    def next(self):
        if self.position and self.entry_price:
            # DUAL REVERSAL: SMA230 OR EMA50 reclaim
            if self.data.Close[-1] >= self.sma200[-1] or self.data.Close[-1] > self.ema50[-1] * 1.005:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_stop = None; self.initial_risk = 0.0; self.bars_held = 0
                return
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            three_red = (self.data.Close[-1] < self.data.Open[-1] and
                         self.data.Close[-2] < self.data.Open[-2] and
                         self.data.Close[-3] < self.data.Open[-3])
            vol_ok = self.data.Volume[-1] > 2.3 * self.vol_ma[-1]
            breakdown = self.data.Close[-1] < self.low15[-1]
            rsi_ok = self.rsi[-1] < 42
            momentum_ok = self.momentum[-1] < 0.0
            ema_ok = self.ema20[-1] < self.ema50[-1]
            if bear_ok and three_red and vol_ok and breakdown and rsi_ok and momentum_ok and ema_ok:
                entry_price = self.data.Close[-1]
                stop_price = entry_price + 2.0 * self.atr[-1]
                stop_dist = stop_price - entry_price
                if stop_dist > 0:
                    raw_size = 0.015 / (stop_dist / entry_price)
                    size = max(0.015, min(0.5, raw_size))
                    if 0 < size < 1:
                        self.sell(size=size)
                        self.entry_price = entry_price; self.trailing_stop = stop_price
                        self.lowest_since_entry = self.data.Low[-1]; self.initial_stop = stop_price
                        self.initial_risk = stop_dist / entry_price; self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry: self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            risk_multiples = profit_pct / max(self.initial_risk, 0.001)
            if risk_multiples >= 1.75: trail_mult = 1.5
            elif risk_multiples >= 0.6: trail_mult = 2.0
            else: trail_mult = 2.5
            new_trail = self.lowest_since_entry + trail_mult * (self.initial_stop - self.entry_price)
            if new_trail < self.trailing_stop: self.trailing_stop = new_trail
            if risk_multiples >= 1.0: self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_stop = None; self.initial_risk = 0.0; self.bars_held = 0
            elif self.bars_held >= 120:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_stop = None; self.initial_risk = 0.0; self.bars_held = 0

# ============================================================
# TEST EF: EscalatingPanic + DynATR + DualExit (combined)
# ============================================================
class EscalatingPanic_DynATR_DualExit(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(230).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.low15 = self.I(lambda x: pd.Series(x).rolling(18).min().shift(1), self.data.Low)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.vol_ma = self.I(lambda x: pd.Series(x).rolling(10).mean(), self.data.Volume)
        self.momentum = self.I(lambda x: (pd.Series(x) - pd.Series(x).shift(8)) / pd.Series(x).shift(8), self.data.Close)
        self.ema20 = self.I(EMA, self.data.Close, 20)
        self.ema50 = self.I(EMA, self.data.Close, 50)
        self.entry_price = None; self.trailing_stop = None; self.bars_held = 0
        self.lowest_since_entry = None; self.initial_risk = 0.0

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0: return
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1] or self.data.Close[-1] > self.ema50[-1] * 1.005:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_risk = 0.0; self.bars_held = 0
                return
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            three_red = (self.data.Close[-1] < self.data.Open[-1] and
                         self.data.Close[-2] < self.data.Open[-2] and
                         self.data.Close[-3] < self.data.Open[-3])
            vol_ok = self.data.Volume[-1] > 2.3 * self.vol_ma[-1]
            breakdown = self.data.Close[-1] < self.low15[-1]
            rsi_ok = self.rsi[-1] < 42
            momentum_ok = self.momentum[-1] < 0.0
            ema_ok = self.ema20[-1] < self.ema50[-1]
            if bear_ok and three_red and vol_ok and breakdown and rsi_ok and momentum_ok and ema_ok:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr
                if stop_dist > 0:
                    raw_size = 0.015 / (stop_dist / entry_price)
                    size = max(0.015, min(0.5, raw_size))
                    if 0 < size < 1:
                        self.sell(size=size)
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price + stop_dist
                        self.lowest_since_entry = self.data.Low[-1]
                        self.initial_risk = stop_dist / entry_price; self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry: self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            risk_multiples = profit_pct / max(self.initial_risk, 0.001)
            if risk_multiples >= 1.75: trail_mult = 1.5
            elif risk_multiples >= 0.6: trail_mult = 2.0
            else: trail_mult = 2.5
            new_trail = self.lowest_since_entry + trail_mult * atr  # DYNAMIC
            if new_trail < self.trailing_stop: self.trailing_stop = new_trail
            if risk_multiples >= 1.0: self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_risk = 0.0; self.bars_held = 0
            elif self.bars_held >= 120:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_risk = 0.0; self.bars_held = 0

# ============================================================
# TEST G: EscalatingPanic + 1% risk (from 1.5%)
# Hypothesis: 1.5% risk with 7 conditions = maybe too aggressive.
# Tighter risk = better Sharpe by reducing DD.
# ============================================================
class EscalatingPanic_1pctRisk(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(230).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.low15 = self.I(lambda x: pd.Series(x).rolling(18).min().shift(1), self.data.Low)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 17)
        self.vol_ma = self.I(lambda x: pd.Series(x).rolling(10).mean(), self.data.Volume)
        self.momentum = self.I(lambda x: (pd.Series(x) - pd.Series(x).shift(8)) / pd.Series(x).shift(8), self.data.Close)
        self.ema20 = self.I(EMA, self.data.Close, 20)
        self.ema50 = self.I(EMA, self.data.Close, 50)
        self.entry_price = None; self.trailing_stop = None; self.bars_held = 0
        self.lowest_since_entry = None; self.initial_stop = None; self.initial_risk = 0.0

    def next(self):
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_stop = None; self.initial_risk = 0.0; self.bars_held = 0
                return
        if not self.position:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            three_red = (self.data.Close[-1] < self.data.Open[-1] and
                         self.data.Close[-2] < self.data.Open[-2] and
                         self.data.Close[-3] < self.data.Open[-3])
            vol_ok = self.data.Volume[-1] > 2.3 * self.vol_ma[-1]
            breakdown = self.data.Close[-1] < self.low15[-1]
            rsi_ok = self.rsi[-1] < 42
            momentum_ok = self.momentum[-1] < 0.0
            ema_ok = self.ema20[-1] < self.ema50[-1]
            if bear_ok and three_red and vol_ok and breakdown and rsi_ok and momentum_ok and ema_ok:
                entry_price = self.data.Close[-1]
                stop_price = entry_price + 2.0 * self.atr[-1]
                stop_dist = stop_price - entry_price
                if stop_dist > 0:
                    raw_size = 0.01 / (stop_dist / entry_price)  # 1% risk (from 1.5%)
                    size = max(0.01, min(0.5, raw_size))
                    if 0 < size < 1:
                        self.sell(size=size)
                        self.entry_price = entry_price; self.trailing_stop = stop_price
                        self.lowest_since_entry = self.data.Low[-1]; self.initial_stop = stop_price
                        self.initial_risk = stop_dist / entry_price; self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry: self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            risk_multiples = profit_pct / max(self.initial_risk, 0.001)
            if risk_multiples >= 1.75: trail_mult = 1.5
            elif risk_multiples >= 0.6: trail_mult = 2.0
            else: trail_mult = 2.5
            new_trail = self.lowest_since_entry + trail_mult * (self.initial_stop - self.entry_price)
            if new_trail < self.trailing_stop: self.trailing_stop = new_trail
            if risk_multiples >= 1.0: self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_stop = None; self.initial_risk = 0.0; self.bars_held = 0
            elif self.bars_held >= 120:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None
                self.initial_stop = None; self.initial_risk = 0.0; self.bars_held = 0

# ============================================================
# TEST H: EMARejectionADX - Primary + DI exit only (compromise)
# Hypothesis: Keep DI reversal exit (structural), drop RSI exit
# (too noisy). Best of both worlds between baseline and Test D.
# ============================================================
class EMARejectionADX_DIOnly(Strategy):
    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, 14)
        self.adx, self.plus_di, self.minus_di = self.I(ADX_DI, self.data.High, self.data.Low, self.data.Close, 14)
        self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None

    def next(self):
        if self.atr[-1] is None or np.isnan(self.atr[-1]) or self.atr[-1] <= 0: return
        atr = self.atr[-1]
        if self.position and self.entry_price:
            if self.data.Close[-1] >= self.sma200[-1]:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None
                return
            # PRIMARY: EMA50 reclaim or ADX weakening
            primary_reversal = self.data.Close[-1] > self.ema50[-1] * 1.005 or self.adx[-1] < 20
            # SECONDARY: DI reversal ONLY (no RSI exit)
            secondary_reversal = self.plus_di[-1] > self.minus_di[-1]
            if primary_reversal or secondary_reversal:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None
                return
        if not self.position:
            proximity = any(abs(self.data.Close[-i] - self.ema50[-i]) / self.ema50[-i] <= 0.005 for i in range(1, 4))
            rejection = self.data.Close[-1] < self.ema50[-1] * (1 - 0.005)
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            adx_strong = self.adx[-1] > 20
            bear_dir = self.minus_di[-1] > self.plus_di[-1]
            rsi_bear = self.rsi[-1] < 48
            if bear_ok and proximity and rejection and adx_strong and bear_dir and rsi_bear:
                entry_price = self.data.Close[-1]
                stop_dist = 2.0 * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.entry_price = entry_price; self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]; self.initial_atr = atr; self.bars_held = 0
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry: self.lowest_since_entry = self.data.Low[-1]
            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = (2.0 * self.initial_atr) / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)
            if risk_multiples >= 2.5: trail_mult = 1.5
            elif risk_multiples >= 1.0: trail_mult = 1.8
            else: trail_mult = 2.0
            new_trail = self.lowest_since_entry + trail_mult * atr
            if new_trail < self.trailing_stop: self.trailing_stop = new_trail
            if risk_multiples >= 1.0: self.trailing_stop = min(self.trailing_stop, self.entry_price)
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None
            elif self.bars_held >= 150:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None; self.lowest_since_entry = None; self.bars_held = 0; self.initial_atr = None

# ============================================================
# RUN ALL TESTS
# ============================================================
if __name__ == "__main__":
    print("=" * 80)
    print("  MANUAL BACKTEST HARNESS - Bear Strategy Improvement Tests")
    print("=" * 80)

    # BASELINES
    r1 = run_all_assets(StructuralFade_Baseline, "StructuralFade BASELINE")
    print_results(r1, "StructuralFade BASELINE (S=1.09 ETH)")

    r2 = run_all_assets(EMARejectionADX_Baseline, "EMARejectionADX BASELINE")
    print_results(r2, "EMARejectionADX BASELINE (S=1.07 ETH)")

    # STRUCTURAL FADE TESTS
    r3 = run_all_assets(StructuralFade_DualExit, "SF+DualExit")
    print_results(r3, "TEST A: StructuralFade + Dual Reversal Exit (EMA50)")

    r4 = run_all_assets(StructuralFade_ADX, "SF+ADX")
    print_results(r4, "TEST B: StructuralFade + ADX gate (replace volume)")

    r5 = run_all_assets(StructuralFade_ADX_DualExit, "SF+ADX+DualExit")
    print_results(r5, "TEST AB: StructuralFade + ADX + Dual Exit (combined)")

    # EMAREJECTION TESTS
    r6 = run_all_assets(EMARejectionADX_RelaxExit, "EMA+RelaxExit")
    print_results(r6, "TEST C: EMARejectionADX - Relax secondary (RSI>55)")

    r7 = run_all_assets(EMARejectionADX_PrimaryOnly, "EMA+PrimaryOnly")
    print_results(r7, "TEST D: EMARejectionADX - Primary exit only")

    # SUMMARY ROUND 1
    print("\n" + "=" * 80)
    print("  SUMMARY ROUND 1 - ETH Sharpe Comparison (primary asset)")
    print("=" * 80)
    all_results_r1 = [
        ("StructuralFade BASELINE", r1),
        ("TEST A: SF + Dual Exit", r3),
        ("TEST B: SF + ADX", r4),
        ("TEST AB: SF + ADX + DualExit", r5),
        ("EMARejectionADX BASELINE", r2),
        ("TEST C: EMA Relax Exit", r6),
        ("TEST D: EMA Primary Only", r7),
    ]
    print(f"  {'Test':<35} {'ETH S':>7} {'ETH Ret':>8} {'ETH DD':>8} {'ETH Tr':>7} | {'BTC S':>7} {'SOL S':>7}")
    print(f"  {'-'*90}")
    for label, results in all_results_r1:
        eth_r = [r for r in results if 'ETH' in r['name']][0]
        btc_r = [r for r in results if 'BTC' in r['name']][0]
        sol_r = [r for r in results if 'SOL' in r['name']][0]
        print(f"  {label:<35} {eth_r['sharpe']:>7.2f} {eth_r['return']:>8.2f} {eth_r['dd']:>8.2f} {eth_r['trades']:>7} | {btc_r['sharpe']:>7.2f} {sol_r['sharpe']:>7.2f}")

    # ========== ROUND 2: ESCALATING PANIC TESTS ==========
    print("\n\n" + "#" * 80)
    print("  ROUND 2: EscalatingPanic Tests + EMARejectionADX Refinement")
    print("#" * 80)

    r8 = run_all_assets(EscalatingPanic_Baseline, "EP BASELINE")
    print_results(r8, "EscalatingPanic BASELINE (S=0.74 BTC)")

    r9 = run_all_assets(EscalatingPanic_DynATR, "EP+DynATR")
    print_results(r9, "TEST E: EscalatingPanic + Dynamic ATR trail")

    r10 = run_all_assets(EscalatingPanic_DualExit, "EP+DualExit")
    print_results(r10, "TEST F: EscalatingPanic + Dual Reversal Exit (EMA50)")

    r11 = run_all_assets(EscalatingPanic_DynATR_DualExit, "EP+DynATR+DualExit")
    print_results(r11, "TEST EF: EscalatingPanic + DynATR + DualExit (combined)")

    r12 = run_all_assets(EscalatingPanic_1pctRisk, "EP+1%Risk")
    print_results(r12, "TEST G: EscalatingPanic + 1% risk (from 1.5%)")

    r13 = run_all_assets(EMARejectionADX_DIOnly, "EMA+DIOnly")
    print_results(r13, "TEST H: EMARejectionADX - Primary + DI exit (no RSI exit)")

    # SUMMARY ROUND 2
    print("\n" + "=" * 80)
    print("  SUMMARY ROUND 2 - BTC Sharpe (EscalatingPanic primary asset)")
    print("=" * 80)
    all_results_r2 = [
        ("EP BASELINE", r8),
        ("TEST E: EP + DynATR", r9),
        ("TEST F: EP + DualExit", r10),
        ("TEST EF: EP + DynATR+DualExit", r11),
        ("TEST G: EP + 1% risk", r12),
    ]
    print(f"  {'Test':<35} {'BTC S':>7} {'BTC Ret':>8} {'BTC DD':>8} {'BTC Tr':>7} | {'ETH S':>7} {'SOL S':>7}")
    print(f"  {'-'*90}")
    for label, results in all_results_r2:
        btc_r = [r for r in results if 'BTC' in r['name']][0]
        eth_r = [r for r in results if 'ETH' in r['name']][0]
        sol_r = [r for r in results if 'SOL' in r['name']][0]
        print(f"  {label:<35} {btc_r['sharpe']:>7.2f} {btc_r['return']:>8.2f} {btc_r['dd']:>8.2f} {btc_r['trades']:>7} | {eth_r['sharpe']:>7.2f} {sol_r['sharpe']:>7.2f}")

    # EMARejectionADX refinement
    print("\n" + "=" * 80)
    print("  EMARejectionADX EXIT REFINEMENT - ETH Sharpe")
    print("=" * 80)
    ema_results = [
        ("BASELINE (5 exits)", r2),
        ("TEST C: Relax RSI>55", r6),
        ("TEST D: Primary only", r7),
        ("TEST H: Primary + DI only", r13),
    ]
    print(f"  {'Test':<35} {'ETH S':>7} {'ETH Ret':>8} {'ETH DD':>8} {'ETH Tr':>7} | {'BTC S':>7} {'SOL S':>7}")
    print(f"  {'-'*90}")
    for label, results in ema_results:
        eth_r = [r for r in results if 'ETH' in r['name']][0]
        btc_r = [r for r in results if 'BTC' in r['name']][0]
        sol_r = [r for r in results if 'SOL' in r['name']][0]
        print(f"  {label:<35} {eth_r['sharpe']:>7.2f} {eth_r['return']:>8.2f} {eth_r['dd']:>8.2f} {eth_r['trades']:>7} | {btc_r['sharpe']:>7.2f} {sol_r['sharpe']:>7.2f}")
