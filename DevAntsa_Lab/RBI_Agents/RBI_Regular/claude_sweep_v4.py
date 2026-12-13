"""
SweepShiftPyramid v4 - State-based Sweep + MSS
Hand-coded by Claude Opus 4.6 (no API cost)

v2/v3 finding: sweep reversal bar works on BTC/SOL but only 20-30 trades.
v4 approach: TWO entry paths to double signals while keeping quality.
  Path A: Sweep reversal bar (single-bar, same as v3 best)
  Path B: Sweep then MSS (sweep anywhere in last 5 bars, then close > sweep high)
Both paths share: dual gate + RSI<45 + near EMA50.
State-based tracking in next() avoids all ffill/vectorization issues.
"""
import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest
import os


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

def calc_rsi(close, period=14):
    c = pd.Series(close)
    delta = c.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.clip(lower=0.0001)
    return 100 - (100 / (1 + rs))

def calc_rolling_low(low, period=20):
    """Rolling minimum of previous bars (shift 1 to exclude current)."""
    return pd.Series(low).shift(1).rolling(period).min()


class SweepShiftV4(Strategy):
    SWEEP_LOOKBACK = 15     # from Set K winner
    ADX_CEILING = 28        # from Set K winner
    ATR_STOP_MULT = 3.5
    EMA_PROXIMITY = 2.5
    RSI_THRESH = 45
    VOL_MULT = 1.3
    CLOSE_PCT_THRESH = 0.6  # for path A (sweep reversal bar)
    MSS_WINDOW = 5          # bars after sweep to trigger MSS (path B)
    MAX_UNITS = 3
    MAX_HOLD = 200
    TRAIL_BASE = 3.0

    def init(self):
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.rsi = self.I(calc_rsi, self.data.Close)
        self.swing_low = self.I(calc_rolling_low, self.data.Low, self.SWEEP_LOOKBACK)

        # Position state
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

        # Sweep tracking state (for path B - MSS after sweep)
        self.sweep_bar_high = None   # high of the sweep candle
        self.sweep_bars_ago = 999    # bars since last sweep

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # --- SWEEP DETECTION (every bar) ---
        swing_low = self.swing_low[-1]
        if swing_low is None or swing_low != swing_low:
            self.sweep_bars_ago += 1
            self._handle_exit(atr)
            return

        current_low = self.data.Low[-1]
        current_close = self.data.Close[-1]
        current_high = self.data.High[-1]
        current_open = self.data.Open[-1]

        # Check if current bar is a sweep (wick below swing low, close above it)
        is_sweep = (current_low < swing_low) and (current_close > swing_low)

        if is_sweep:
            self.sweep_bar_high = current_high
            self.sweep_bars_ago = 0
        else:
            self.sweep_bars_ago += 1

        # --- SHARED GATES ---
        bear_guard = current_close > self.sma200[-1]
        sideways_gate = self.adx[-1] < self.ADX_CEILING
        ema_dist = abs(current_close - self.ema50[-1])
        near_mean = ema_dist < self.EMA_PROXIMITY * atr
        rsi_ok = self.rsi[-1] < self.RSI_THRESH
        bullish = current_close > current_open

        gates_pass = bear_guard and sideways_gate and near_mean and rsi_ok and bullish

        # --- ENTRY LOGIC (two paths) ---
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter and gates_pass:
            signal = False

            # PATH A: Sweep reversal bar (current bar is sweep + strong close)
            if is_sweep:
                bar_range = current_high - current_low
                if bar_range > 0:
                    close_pct = (current_close - current_low) / bar_range
                    if close_pct > self.CLOSE_PCT_THRESH:
                        signal = True

            # PATH B: MSS after recent sweep (close > sweep bar high, within window)
            if not signal and self.sweep_bar_high is not None:
                if 1 <= self.sweep_bars_ago <= self.MSS_WINDOW:
                    if current_close > self.sweep_bar_high:
                        signal = True

            if signal:
                # Volume check (on the signal bar)
                vol_ok = self.data.Volume[-1] > self.VOL_MULT * self.vol_avg[-1]
                if vol_ok:
                    entry_price = current_close
                    stop_dist = self.ATR_STOP_MULT * atr
                    raw_size = 0.01 / (stop_dist / entry_price)
                    size = max(0.01, min(0.5, raw_size))
                    if 0 < size < 1:
                        self.buy(size=size)
                        self.units += 1
                        if self.units == 1:
                            self.entry_price = entry_price
                            self.trailing_stop = entry_price - stop_dist
                            self.highest_since_entry = current_high
                            self.bars_held = 0
                        # Clear sweep state after entry to avoid re-entry on same sweep
                        self.sweep_bar_high = None
                        self.sweep_bars_ago = 999

        # --- EXIT ---
        self._handle_exit(atr)

    def _handle_exit(self, atr):
        if not self.position or not self.entry_price:
            return

        self.bars_held += 1
        if self.data.High[-1] > self.highest_since_entry:
            self.highest_since_entry = self.data.High[-1]

        profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
        initial_risk_pct = self.ATR_STOP_MULT * atr / self.entry_price
        risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

        if risk_multiples >= 4.0:
            trail_mult = max(1.5, self.TRAIL_BASE - 1.5)
        elif risk_multiples >= 2.0:
            trail_mult = max(2.0, self.TRAIL_BASE - 1.0)
        else:
            trail_mult = self.TRAIL_BASE

        new_trail = self.highest_since_entry - trail_mult * atr
        if new_trail > self.trailing_stop:
            self.trailing_stop = new_trail

        if self.data.Low[-1] <= self.trailing_stop:
            self.position.close()
            self._reset_state()
        elif self.bars_held >= self.MAX_HOLD:
            self.position.close()
            self._reset_state()

    def _reset_state(self):
        self.entry_price = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.units = 0
        self.bars_held = 0


if __name__ == "__main__":
    data_dir = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    csv_files = sorted([f for f in os.listdir(data_dir) if f.endswith('.csv') and '1h' in f])

    datasets = {}
    for csv_file in csv_files:
        data = pd.read_csv(os.path.join(data_dir, csv_file))
        data['datetime'] = pd.to_datetime(data['datetime'])
        data = data.set_index('datetime')
        data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']
        datasets[csv_file] = data

    # Grid: focused around best v3 params + MSS window variations
    param_sets = [
        # A) v3 Set K equivalent (baseline with MSS path added)
        {'SWEEP_LOOKBACK': 15, 'ADX_CEILING': 28, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.5,
         'RSI_THRESH': 45, 'VOL_MULT': 1.3, 'CLOSE_PCT_THRESH': 0.6, 'MSS_WINDOW': 5, 'TRAIL_BASE': 3.0},
        # B) Wider MSS window (7 bars)
        {'SWEEP_LOOKBACK': 15, 'ADX_CEILING': 28, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.5,
         'RSI_THRESH': 45, 'VOL_MULT': 1.3, 'CLOSE_PCT_THRESH': 0.6, 'MSS_WINDOW': 7, 'TRAIL_BASE': 3.0},
        # C) Relax close_pct for path A, keep MSS tight
        {'SWEEP_LOOKBACK': 15, 'ADX_CEILING': 28, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.5,
         'RSI_THRESH': 45, 'VOL_MULT': 1.3, 'CLOSE_PCT_THRESH': 0.5, 'MSS_WINDOW': 5, 'TRAIL_BASE': 3.0},
        # D) Wider ADX + wider EMA + wider MSS
        {'SWEEP_LOOKBACK': 15, 'ADX_CEILING': 30, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 3.0,
         'RSI_THRESH': 45, 'VOL_MULT': 1.3, 'CLOSE_PCT_THRESH': 0.55, 'MSS_WINDOW': 5, 'TRAIL_BASE': 3.0},
        # E) Lower vol requirement
        {'SWEEP_LOOKBACK': 15, 'ADX_CEILING': 28, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.5,
         'RSI_THRESH': 45, 'VOL_MULT': 1.0, 'CLOSE_PCT_THRESH': 0.6, 'MSS_WINDOW': 5, 'TRAIL_BASE': 3.0},
        # F) Wider RSI (50) + wider MSS
        {'SWEEP_LOOKBACK': 15, 'ADX_CEILING': 28, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.5,
         'RSI_THRESH': 50, 'VOL_MULT': 1.3, 'CLOSE_PCT_THRESH': 0.6, 'MSS_WINDOW': 7, 'TRAIL_BASE': 3.0},
        # G) LB20 + ADX30 + wider everything (max trades)
        {'SWEEP_LOOKBACK': 20, 'ADX_CEILING': 30, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 3.0,
         'RSI_THRESH': 50, 'VOL_MULT': 1.0, 'CLOSE_PCT_THRESH': 0.5, 'MSS_WINDOW': 7, 'TRAIL_BASE': 3.0},
        # H) LB15 + ADX30 + vol=1.0 + RSI=50 (balanced)
        {'SWEEP_LOOKBACK': 15, 'ADX_CEILING': 30, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.5,
         'RSI_THRESH': 50, 'VOL_MULT': 1.0, 'CLOSE_PCT_THRESH': 0.55, 'MSS_WINDOW': 5, 'TRAIL_BASE': 3.0},
        # I) Wider trail to hold winners longer
        {'SWEEP_LOOKBACK': 15, 'ADX_CEILING': 28, 'ATR_STOP_MULT': 4.0, 'EMA_PROXIMITY': 2.5,
         'RSI_THRESH': 45, 'VOL_MULT': 1.3, 'CLOSE_PCT_THRESH': 0.6, 'MSS_WINDOW': 5, 'TRAIL_BASE': 3.5},
        # J) Max coverage: LB=10, ADX=30, no vol, RSI=50, MSS=7
        {'SWEEP_LOOKBACK': 10, 'ADX_CEILING': 30, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 3.0,
         'RSI_THRESH': 50, 'VOL_MULT': 1.0, 'CLOSE_PCT_THRESH': 0.5, 'MSS_WINDOW': 7, 'TRAIL_BASE': 3.0},
    ]

    labels = ['A:base', 'B:MSS7', 'C:CP50', 'D:wide', 'E:noVol', 'F:RSI50+MSS7',
              'G:maxTrades', 'H:balanced', 'I:wideTrail', 'J:maxCoverage']

    print("=" * 110)
    print("SweepShiftV4 - Dual Path (Sweep Reversal + MSS) Grid Search")
    print("=" * 110)

    all_scores = []
    for i, (params, label) in enumerate(zip(param_sets, labels)):
        iter_results = []
        for csv_file, data in datasets.items():
            bt = Backtest(data, SweepShiftV4, cash=1_000_000, commission=0.002)
            stats = bt.run(**params)
            sharpe = float(stats['Sharpe Ratio']) if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else 0.0
            ret = float(stats['Return [%]'])
            dd = float(stats['Max. Drawdown [%]'])
            trades = int(stats['# Trades'])
            wr = float(stats['Win Rate [%]']) if stats['Win Rate [%]'] == stats['Win Rate [%]'] else 0.0
            exp = float(stats['Expectancy [%]']) if stats['Expectancy [%]'] == stats['Expectancy [%]'] else 0.0
            iter_results.append({'asset': csv_file, 'ret': ret, 'sharpe': sharpe,
                                 'dd': dd, 'trades': trades, 'wr': wr, 'exp': exp})

        avg_s = np.mean([r['sharpe'] for r in iter_results])
        avg_r = np.mean([r['ret'] for r in iter_results])
        avg_d = np.mean([r['dd'] for r in iter_results])
        avg_t = np.mean([r['trades'] for r in iter_results])
        min_t = min(r['trades'] for r in iter_results)
        avg_wr = np.mean([r['wr'] for r in iter_results])
        pos = sum(1 for r in iter_results if r['ret'] > 0)

        sharpe_norm = max(0, (avg_s + 1) / 2)
        ret_norm = max(0, (avg_r + 20) / 40)
        dd_norm = max(0, (avg_d + 25) / 25)
        wr_norm = avg_wr / 100
        composite = 0.45 * sharpe_norm + 0.25 * ret_norm + 0.20 * dd_norm + 0.10 * wr_norm

        all_scores.append((composite, i, label, params, iter_results, avg_r, avg_s, avg_d, avg_t, pos, min_t))

        tags = []
        if pos == 3: tags.append("ALL+")
        elif pos >= 2: tags.append("2/3+")
        if min_t >= 50: tags.append("50+")
        elif min_t >= 40: tags.append("40+")
        tag_str = f" {'  '.join(tags)}" if tags else ""

        print(f"\n  {label:15s} | Score={composite:.3f} | Ret={avg_r:+6.2f}% | Sharpe={avg_s:+.2f} | "
              f"DD={avg_d:+6.1f}% | AvgT={avg_t:4.0f} | MinT={min_t:3d} | Pos={pos}/3 | WR={avg_wr:.1f}%{tag_str}")
        for r in iter_results:
            print(f"    {r['asset']:20s} Ret={r['ret']:+7.2f}%  Sharpe={r['sharpe']:+.2f}  "
                  f"DD={r['dd']:+7.2f}%  T={r['trades']:3d}  WR={r['wr']:.1f}%  Exp={r['exp']:+.2f}%")

    all_scores.sort(key=lambda x: x[0], reverse=True)
    print(f"\n{'='*110}")
    print("TOP 5 (by composite)")
    print(f"{'='*110}")
    for rank, (score, idx, label, params, results, ar, as_, ad, at, pos, mt) in enumerate(all_scores[:5], 1):
        print(f"\n  #{rank} {label} | Score={score:.3f} | Ret={ar:+.2f}% | Sharpe={as_:+.2f} | DD={ad:.1f}% | AvgT={at:.0f} | MinT={mt} | Pos={pos}/3")
        for r in results:
            print(f"    {r['asset']:20s} Ret={r['ret']:+7.2f}% Sharpe={r['sharpe']:+.2f} DD={r['dd']:+7.2f}% T={r['trades']:3d} WR={r['wr']:.1f}%")

    # Check if any qualify
    print(f"\n{'='*110}")
    print("QUALIFICATION CHECK")
    print(f"{'='*110}")
    any_qual = False
    for score, idx, label, params, results, ar, as_, ad, at, pos, mt in all_scores:
        for r in results:
            if r['ret'] > 0 and r['sharpe'] > 0.8 and r['dd'] > -8 and r['trades'] >= 50:
                print(f"  QUALIFIED: {label} on {r['asset']} - Ret={r['ret']:+.2f}% Sharpe={r['sharpe']:.2f} DD={r['dd']:.2f}% T={r['trades']}")
                any_qual = True
    if not any_qual:
        print("  No individual asset qualifies yet (need Sharpe>0.8 + 50+ trades)")
        print("  Best per-asset Sharpe seen:")
        best_per_asset = {}
        for score, idx, label, params, results, ar, as_, ad, at, pos, mt in all_scores:
            for r in results:
                key = r['asset']
                if key not in best_per_asset or r['sharpe'] > best_per_asset[key]['sharpe']:
                    best_per_asset[key] = {**r, 'label': label}
        for asset, r in best_per_asset.items():
            print(f"    {asset}: Sharpe={r['sharpe']:.2f}, Ret={r['ret']:+.2f}%, T={r['trades']}, Set={r['label']}")
