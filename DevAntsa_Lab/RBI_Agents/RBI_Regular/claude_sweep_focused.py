"""
SweepShiftPyramid - Focused optimization around Set 9 (the winner).
Goal: Keep high win rate (>45%) but push trade count toward 50+.
Relax filters one at a time to find the best quality/quantity balance.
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

def detect_sweep(o, h, l, c, lookback=20, close_pct_thresh=0.5):
    op = pd.Series(o); hi = pd.Series(h); lo = pd.Series(l); cl = pd.Series(c)
    swing_low = lo.shift(1).rolling(lookback).min()
    wicks_below = lo < swing_low
    closes_above = cl > swing_low
    bar_range = hi - lo
    close_pct = (cl - lo) / bar_range.clip(lower=0.0001)
    strong_close = close_pct > close_pct_thresh
    bullish = cl > op
    signal = wicks_below & closes_above & strong_close & bullish
    return signal.astype(float)

def calc_rsi(close, period=14):
    c = pd.Series(close)
    delta = c.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.clip(lower=0.0001)
    return 100 - (100 / (1 + rs))


class SweepReversalV3(Strategy):
    SWEEP_LOOKBACK = 20
    CLOSE_PCT = 0.7
    ADX_CEILING = 25
    VOL_MULT = 1.5
    ATR_STOP_MULT = 3.5
    EMA_PROXIMITY = 2.0
    USE_RSI = 1
    RSI_THRESH = 45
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
        self.sweep = self.I(detect_sweep,
                            self.data.Open, self.data.High,
                            self.data.Low, self.data.Close,
                            self.SWEEP_LOOKBACK, self.CLOSE_PCT)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            bear_guard = self.data.Close[-1] > self.sma200[-1]
            sideways_gate = self.adx[-1] < self.ADX_CEILING
            sweep_signal = self.sweep[-1] > 0
            ema_dist = abs(self.data.Close[-1] - self.ema50[-1])
            near_mean = ema_dist < self.EMA_PROXIMITY * atr

            vol_ok = True
            if self.VOL_MULT > 1.0:
                vol_ok = self.data.Volume[-1] > self.VOL_MULT * self.vol_avg[-1]

            rsi_ok = True
            if self.USE_RSI > 0:
                rsi_ok = self.rsi[-1] < self.RSI_THRESH

            if bear_guard and sideways_gate and sweep_signal and near_mean and vol_ok and rsi_ok:
                entry_price = self.data.Close[-1]
                stop_dist = self.ATR_STOP_MULT * atr
                raw_size = 0.01 / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price - stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0

        if self.position and self.entry_price:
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
                self.entry_price = None; self.trailing_stop = None
                self.highest_since_entry = None; self.units = 0; self.bars_held = 0
            elif self.bars_held >= self.MAX_HOLD:
                self.position.close()
                self.entry_price = None; self.trailing_stop = None
                self.highest_since_entry = None; self.units = 0; self.bars_held = 0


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

    # Focused grid around Set 9 winner: relax ONE filter at a time
    param_sets = [
        # A) Set 9 exact (baseline: 21 trades, 57% WR)
        {'SWEEP_LOOKBACK': 20, 'CLOSE_PCT': 0.7, 'ADX_CEILING': 25, 'VOL_MULT': 1.5,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.0, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # B) Relax ADX to 28
        {'SWEEP_LOOKBACK': 20, 'CLOSE_PCT': 0.7, 'ADX_CEILING': 28, 'VOL_MULT': 1.5,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.0, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # C) Relax close pct to 0.6
        {'SWEEP_LOOKBACK': 20, 'CLOSE_PCT': 0.6, 'ADX_CEILING': 25, 'VOL_MULT': 1.5,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.0, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # D) Relax volume to 1.3
        {'SWEEP_LOOKBACK': 20, 'CLOSE_PCT': 0.7, 'ADX_CEILING': 25, 'VOL_MULT': 1.3,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.0, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # E) Relax EMA proximity to 2.5
        {'SWEEP_LOOKBACK': 20, 'CLOSE_PCT': 0.7, 'ADX_CEILING': 25, 'VOL_MULT': 1.5,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.5, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # F) Relax RSI to 50
        {'SWEEP_LOOKBACK': 20, 'CLOSE_PCT': 0.7, 'ADX_CEILING': 25, 'VOL_MULT': 1.5,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.0, 'USE_RSI': 1, 'RSI_THRESH': 50, 'TRAIL_BASE': 3.0},
        # G) Shorter lookback (15) = more sweep signals
        {'SWEEP_LOOKBACK': 15, 'CLOSE_PCT': 0.7, 'ADX_CEILING': 25, 'VOL_MULT': 1.5,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.0, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # H) Relax ADX + close_pct (two relaxations)
        {'SWEEP_LOOKBACK': 20, 'CLOSE_PCT': 0.6, 'ADX_CEILING': 28, 'VOL_MULT': 1.5,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.0, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # I) Relax ADX + volume (two relaxations)
        {'SWEEP_LOOKBACK': 20, 'CLOSE_PCT': 0.7, 'ADX_CEILING': 28, 'VOL_MULT': 1.3,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.0, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # J) Relax ADX + EMA proximity
        {'SWEEP_LOOKBACK': 20, 'CLOSE_PCT': 0.7, 'ADX_CEILING': 28, 'VOL_MULT': 1.5,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.5, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # K) Shorter lookback + relax ADX
        {'SWEEP_LOOKBACK': 15, 'CLOSE_PCT': 0.7, 'ADX_CEILING': 28, 'VOL_MULT': 1.5,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.0, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # L) Relax 3: ADX=28 + vol=1.3 + EMA=2.5
        {'SWEEP_LOOKBACK': 20, 'CLOSE_PCT': 0.7, 'ADX_CEILING': 28, 'VOL_MULT': 1.3,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.5, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # M) LB=15 + ADX=28 + vol=1.3 (triple relax for trade count)
        {'SWEEP_LOOKBACK': 15, 'CLOSE_PCT': 0.7, 'ADX_CEILING': 28, 'VOL_MULT': 1.3,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.0, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # N) LB=15 + ADX=30 + vol=1.3 + EMA=2.5 (more trades)
        {'SWEEP_LOOKBACK': 15, 'CLOSE_PCT': 0.65, 'ADX_CEILING': 30, 'VOL_MULT': 1.3,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.5, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
        # O) Same but wider trail to hold winners
        {'SWEEP_LOOKBACK': 15, 'CLOSE_PCT': 0.65, 'ADX_CEILING': 30, 'VOL_MULT': 1.3,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.5, 'USE_RSI': 1, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.5},
        # P) Drop RSI, keep everything else tight
        {'SWEEP_LOOKBACK': 20, 'CLOSE_PCT': 0.7, 'ADX_CEILING': 28, 'VOL_MULT': 1.5,
         'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.0, 'USE_RSI': 0, 'RSI_THRESH': 45, 'TRAIL_BASE': 3.0},
    ]

    labels = ['A:base', 'B:ADX28', 'C:CP60', 'D:Vol1.3', 'E:EMA2.5', 'F:RSI50',
              'G:LB15', 'H:ADX+CP', 'I:ADX+Vol', 'J:ADX+EMA', 'K:LB15+ADX',
              'L:3relax', 'M:LB+ADX+Vol', 'N:wide', 'O:wide+trail', 'P:noRSI']

    print("=" * 110)
    print("FOCUSED OPTIMIZATION - Relaxing Set 9 filters to find trade count sweet spot")
    print("=" * 110)

    all_scores = []
    for i, (params, label) in enumerate(zip(param_sets, labels)):
        iter_results = []
        for csv_file, data in datasets.items():
            bt = Backtest(data, SweepReversalV3, cash=1_000_000, commission=0.002)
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

        # Score with trade count bonus
        sharpe_norm = max(0, (avg_s + 1) / 2)
        ret_norm = max(0, (avg_r + 20) / 40)
        dd_norm = max(0, (avg_d + 25) / 25)
        wr_norm = avg_wr / 100
        composite = 0.45 * sharpe_norm + 0.25 * ret_norm + 0.20 * dd_norm + 0.10 * wr_norm

        # Qualify check
        qual_count = 0
        for r in iter_results:
            if r['ret'] > 0 and r['sharpe'] > 0.8 and r['dd'] > -8 and r['trades'] >= 50:
                qual_count += 1

        all_scores.append((composite, i, label, params, iter_results, avg_r, avg_s, avg_d, avg_t, pos, qual_count))

        tags = []
        if pos == 3: tags.append("ALL+")
        elif pos >= 2: tags.append("2/3+")
        if min_t >= 50: tags.append("50+trades")
        if qual_count > 0: tags.append(f"QUAL={qual_count}")
        tag_str = f" {'  '.join(tags)}" if tags else ""

        print(f"\n  {label:15s} | Score={composite:.3f} | Ret={avg_r:+6.2f}% | Sharpe={avg_s:+.2f} | "
              f"DD={avg_d:+6.1f}% | AvgT={avg_t:4.0f} | MinT={min_t:3d} | Pos={pos}/3 | WR={avg_wr:.1f}%{tag_str}")
        for r in iter_results:
            q = "Q" if (r['ret'] > 0 and r['sharpe'] > 0.8 and r['dd'] > -8 and r['trades'] >= 50) else " "
            print(f"    {q} {r['asset']:20s} Ret={r['ret']:+7.2f}%  Sharpe={r['sharpe']:+.2f}  "
                  f"DD={r['dd']:+7.2f}%  T={r['trades']:3d}  WR={r['wr']:.1f}%  Exp={r['exp']:+.2f}%")

    all_scores.sort(key=lambda x: x[0], reverse=True)
    print(f"\n{'='*110}")
    print("TOP 5 (sorted by composite)")
    print(f"{'='*110}")
    for rank, (score, idx, label, params, results, ar, as_, ad, at, pos, qc) in enumerate(all_scores[:5], 1):
        print(f"\n  #{rank} {label} | Score={score:.3f} | Ret={ar:+.2f}% | Sharpe={as_:+.2f} | DD={ad:.1f}% | Trades={at:.0f} | Pos={pos}/3")
        for r in results:
            print(f"    {r['asset']:20s} Ret={r['ret']:+7.2f}% Sharpe={r['sharpe']:+.2f} DD={r['dd']:+7.2f}% T={r['trades']:3d} WR={r['wr']:.1f}%")

    # Find best set with min 30+ trades (partial qualification path)
    trade_viable = [s for s in all_scores if s[8] >= 30]  # avg trades >= 30
    if trade_viable:
        best_tv = trade_viable[0]
        print(f"\n{'='*110}")
        print(f"BEST WITH 30+ AVG TRADES: {best_tv[2]} (Score={best_tv[0]:.3f}, AvgTrades={best_tv[8]:.0f})")
        print(f"{'='*110}")
        for r in best_tv[4]:
            print(f"    {r['asset']:20s} Ret={r['ret']:+7.2f}% Sharpe={r['sharpe']:+.2f} DD={r['dd']:+7.2f}% T={r['trades']:3d} WR={r['wr']:.1f}%")
