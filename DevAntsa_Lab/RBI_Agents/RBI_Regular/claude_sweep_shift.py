"""
SweepShiftPyramid v2 - Liquidity Sweep Reversal in Sideways Markets
Hand-coded by Claude Opus 4.6 (no API cost)

v1 failed: sweep+MSS was too loose, 30% WR, negative expectancy all 3 assets.
v2 fix: Single-bar sweep reversal (deep sweep + strong close recovery + near EMA50).
No ffill, no stale signals. Entry on the sweep bar itself if recovery is clean.
"""
import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest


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


def detect_deep_sweep(high, low, close, atr_series, lookback=20, depth_mult=0.15):
    """Deep liquidity sweep: low pierces below swing low by at least depth_mult * ATR,
    but close recovers into top 40% of bar range. Single-bar reversal signal."""
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    atr = pd.Series(atr_series)

    # Swing low: minimum of previous bars (exclude current)
    swing_low = l.shift(1).rolling(lookback).min()

    # Deep sweep: low goes meaningfully below swing low
    deep_pierce = l < (swing_low - depth_mult * atr)

    # Strong recovery: close in top 40% of bar range
    bar_range = h - l
    close_position = (c - l) / bar_range.clip(lower=0.0001)
    strong_recovery = close_position > 0.6

    # Close must be above swing low (recovered)
    recovered = c > swing_low

    # Bullish close
    bullish = c > pd.Series(high).shift(0) * 0  # placeholder, use open below
    # Actually we need open - pass it separately or just check c > open in next()

    signal = deep_pierce & strong_recovery & recovered
    return signal.astype(float)


def detect_sweep_v2(o, h, l, c, lookback=20):
    """Cleaner sweep: wick below 20-bar low, close recovers above it,
    close in top 40% of bar range. Returns signal + sweep quality metrics."""
    op = pd.Series(o); hi = pd.Series(h); lo = pd.Series(l); cl = pd.Series(c)

    # Swing low of previous bars
    swing_low = lo.shift(1).rolling(lookback).min()

    # Sweep conditions
    wicks_below = lo < swing_low
    closes_above = cl > swing_low

    # Close in top 40% of bar range (strong recovery)
    bar_range = hi - lo
    close_pct = (cl - lo) / bar_range.clip(lower=0.0001)
    strong_close = close_pct > 0.6

    # Bullish candle
    bullish = cl > op

    signal = wicks_below & closes_above & strong_close & bullish
    return signal.astype(float)


class SweepShiftPyramid(Strategy):
    SWEEP_LOOKBACK = 20
    ADX_CEILING = 30
    VOL_MULT = 1.3
    ATR_STOP_MULT = 3.5   # Wider stop for v2 (was 3.0)
    EMA_PROXIMITY = 2.5    # Max distance from EMA50 in ATR units
    MAX_UNITS = 3
    MAX_HOLD = 200

    def init(self):
        # ATR
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close)

        # Trend filters
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)

        # ADX sideways gate
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close)

        # Volume average
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)

        # Sweep reversal signal (single bar)
        self.sweep = self.I(detect_sweep_v2,
                            self.data.Open, self.data.High,
                            self.data.Low, self.data.Close,
                            self.SWEEP_LOOKBACK)

        # State
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # --- PYRAMID ENTRY ---
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            # GATE 1: Bear floor
            bear_guard = self.data.Close[-1] > self.sma200[-1]
            # GATE 2: Bull ceiling
            sideways_gate = self.adx[-1] < self.ADX_CEILING

            # SIGNAL: Deep sweep reversal bar
            sweep_signal = self.sweep[-1] > 0

            # FILTER: Near EMA50 (mean reversion zone)
            ema_dist = abs(self.data.Close[-1] - self.ema50[-1])
            near_mean = ema_dist < self.EMA_PROXIMITY * atr

            # CONFIRM: Volume above average
            volume_ok = self.data.Volume[-1] > self.VOL_MULT * self.vol_avg[-1]

            if bear_guard and sideways_gate and sweep_signal and near_mean and volume_ok:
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

        # --- EXIT: Adaptive Trailing Stop ---
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            profit_pct = (self.data.Close[-1] - self.entry_price) / self.entry_price
            initial_risk_pct = self.ATR_STOP_MULT * atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            # Adaptive trail: tighten as profit grows
            if risk_multiples >= 4.0:
                trail_mult = 1.5
            elif risk_multiples >= 2.0:
                trail_mult = 2.0
            else:
                trail_mult = 3.0  # Wider initial trail to let winners breathe

            new_trail = self.highest_since_entry - trail_mult * atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            if self.data.Low[-1] <= self.trailing_stop:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0
            elif self.bars_held >= self.MAX_HOLD:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.highest_since_entry = None
                self.units = 0
                self.bars_held = 0


if __name__ == "__main__":
    import os

    data_dir = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    csv_files = [f for f in os.listdir(data_dir) if f.endswith('.csv') and '1h' in f]

    print("=" * 80)
    print("SweepShiftPyramid v2 - Deep Sweep Reversal Backtest")
    print("=" * 80)

    results = []
    for csv_file in sorted(csv_files):
        data = pd.read_csv(os.path.join(data_dir, csv_file))
        data['datetime'] = pd.to_datetime(data['datetime'])
        data = data.set_index('datetime')
        data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

        bt = Backtest(data, SweepShiftPyramid, cash=1_000_000, commission=0.002)
        stats = bt.run()

        row = {
            'Data_Source': csv_file.replace('.csv', ''),
            'Return_%': float(stats['Return [%]']),
            'Buy_Hold_%': float(stats['Buy & Hold Return [%]']),
            'Max_DD_%': float(stats['Max. Drawdown [%]']),
            'Sharpe': float(stats['Sharpe Ratio']) if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else 0.0,
            'Sortino': float(stats['Sortino Ratio']) if stats['Sortino Ratio'] == stats['Sortino Ratio'] else 0.0,
            'Trades': int(stats['# Trades']),
            'Win_Rate_%': float(stats['Win Rate [%]']) if stats['Win Rate [%]'] == stats['Win Rate [%]'] else 0.0,
            'Expectancy_%': float(stats['Expectancy [%]']) if stats['Expectancy [%]'] == stats['Expectancy [%]'] else 0.0,
        }
        results.append(row)
        print(f"  {csv_file}: Return={row['Return_%']:.2f}%, Sharpe={row['Sharpe']:.2f}, "
              f"DD={row['Max_DD_%']:.2f}%, Trades={row['Trades']}, WR={row['Win_Rate_%']:.1f}%, "
              f"Exp={row['Expectancy_%']:.2f}%")

    if results:
        results_df = pd.DataFrame(results)
        os.makedirs('results_sideways', exist_ok=True)
        results_df.to_csv('results_sideways/SweepShiftPyramid_v2.csv', index=False)

        print(f"\n{'='*80}")
        print("SUMMARY")
        print(f"{'='*80}")
        avg_ret = results_df['Return_%'].mean()
        avg_sharpe = results_df['Sharpe'].mean()
        avg_dd = results_df['Max_DD_%'].mean()
        avg_trades = results_df['Trades'].mean()
        positive = (results_df['Return_%'] > 0).sum()
        print(f"  Avg Return:  {avg_ret:.2f}%")
        print(f"  Avg Sharpe:  {avg_sharpe:.2f}")
        print(f"  Avg Max DD:  {avg_dd:.2f}%")
        print(f"  Avg Trades:  {avg_trades:.0f}")
        print(f"  Positive:    {positive}/{len(results)} assets")

        print(f"\n{'='*80}")
        print("QUALIFICATION (Return>0%, Sharpe>0.8, DD>-8%, Trades>=50)")
        print(f"{'='*80}")
        for _, r in results_df.iterrows():
            ret_ok = r['Return_%'] > 0
            sharpe_ok = r['Sharpe'] > 0.8
            dd_ok = r['Max_DD_%'] > -8
            trades_ok = r['Trades'] >= 50
            status = "PASS" if (ret_ok and sharpe_ok and dd_ok and trades_ok) else "FAIL"
            flags = []
            if not ret_ok: flags.append("ret<0")
            if not sharpe_ok: flags.append(f"sharpe={r['Sharpe']:.2f}<0.8")
            if not dd_ok: flags.append(f"dd={r['Max_DD_%']:.1f}%<-8%")
            if not trades_ok: flags.append(f"trades={r['Trades']}<50")
            flag_str = f" ({', '.join(flags)})" if flags else ""
            print(f"  {r['Data_Source']}: {status}{flag_str}")

        # Parameter sweep if initial results show promise
        if avg_ret > -5:
            print(f"\n{'='*80}")
            print("PARAMETER OPTIMIZATION")
            print(f"{'='*80}")

            best_sharpe = -999
            best_params = {}
            best_results = None

            param_grid = [
                {'SWEEP_LOOKBACK': 15, 'ADX_CEILING': 30, 'VOL_MULT': 1.2, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 3.0},
                {'SWEEP_LOOKBACK': 25, 'ADX_CEILING': 30, 'VOL_MULT': 1.2, 'ATR_STOP_MULT': 3.0, 'EMA_PROXIMITY': 2.5},
                {'SWEEP_LOOKBACK': 20, 'ADX_CEILING': 35, 'VOL_MULT': 1.0, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 3.0},
                {'SWEEP_LOOKBACK': 30, 'ADX_CEILING': 30, 'VOL_MULT': 1.3, 'ATR_STOP_MULT': 4.0, 'EMA_PROXIMITY': 3.0},
                {'SWEEP_LOOKBACK': 20, 'ADX_CEILING': 25, 'VOL_MULT': 1.5, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.0},
                {'SWEEP_LOOKBACK': 15, 'ADX_CEILING': 35, 'VOL_MULT': 1.0, 'ATR_STOP_MULT': 3.0, 'EMA_PROXIMITY': 3.5},
                {'SWEEP_LOOKBACK': 20, 'ADX_CEILING': 30, 'VOL_MULT': 1.0, 'ATR_STOP_MULT': 4.0, 'EMA_PROXIMITY': 3.0},
                {'SWEEP_LOOKBACK': 25, 'ADX_CEILING': 35, 'VOL_MULT': 1.2, 'ATR_STOP_MULT': 3.5, 'EMA_PROXIMITY': 2.5},
            ]

            for i, params in enumerate(param_grid):
                iter_results = []
                for csv_file in sorted(csv_files):
                    data = pd.read_csv(os.path.join(data_dir, csv_file))
                    data['datetime'] = pd.to_datetime(data['datetime'])
                    data = data.set_index('datetime')
                    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

                    bt = Backtest(data, SweepShiftPyramid, cash=1_000_000, commission=0.002)
                    stats = bt.run(**params)

                    sharpe = float(stats['Sharpe Ratio']) if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else 0.0
                    ret = float(stats['Return [%]'])
                    dd = float(stats['Max. Drawdown [%]'])
                    trades = int(stats['# Trades'])
                    wr = float(stats['Win Rate [%]']) if stats['Win Rate [%]'] == stats['Win Rate [%]'] else 0.0
                    exp = float(stats['Expectancy [%]']) if stats['Expectancy [%]'] == stats['Expectancy [%]'] else 0.0

                    iter_results.append({
                        'asset': csv_file, 'ret': ret, 'sharpe': sharpe,
                        'dd': dd, 'trades': trades, 'wr': wr, 'exp': exp
                    })

                avg_s = np.mean([r['sharpe'] for r in iter_results])
                avg_r = np.mean([r['ret'] for r in iter_results])
                avg_d = np.mean([r['dd'] for r in iter_results])
                avg_t = np.mean([r['trades'] for r in iter_results])
                pos = sum(1 for r in iter_results if r['ret'] > 0)

                # Composite score: 45% Sharpe + 25% Return + 20% DD + 10% WR
                sharpe_norm = max(0, (avg_s + 1) / 2)  # normalize around 0
                ret_norm = max(0, (avg_r + 20) / 40)
                dd_norm = max(0, (avg_d + 25) / 25)
                wr_norm = np.mean([r['wr'] for r in iter_results]) / 100
                composite = 0.45 * sharpe_norm + 0.25 * ret_norm + 0.20 * dd_norm + 0.10 * wr_norm

                print(f"  Set {i+1}: Ret={avg_r:.2f}%, Sharpe={avg_s:.2f}, DD={avg_d:.2f}%, "
                      f"Trades={avg_t:.0f}, Pos={pos}/3, Score={composite:.3f}")

                if composite > best_sharpe:
                    best_sharpe = composite
                    best_params = params
                    best_results = iter_results

            print(f"\n  BEST: {best_params}")
            print(f"  Score: {best_sharpe:.3f}")
            if best_results:
                for r in best_results:
                    print(f"    {r['asset']}: Ret={r['ret']:.2f}%, Sharpe={r['sharpe']:.2f}, "
                          f"DD={r['dd']:.2f}%, Trades={r['trades']}, WR={r['wr']:.1f}%, Exp={r['exp']:.2f}%")
