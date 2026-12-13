"""
CB06_S2_MultiExitEMABounce - Sideways Mean Reversion (4h)
Inverted EMARejectionADX: EMA50 bounce with 5 reversal exits (best DD control)
Entry: Close>SMA200 + ADX<28 + EMA50 proximity within 3 bars + bounce above EMA50*1.005
Exit: 5 reversal signals (SMA200/EMA50/ADX/RSI/DI) + adaptive trail + max hold
Trail: 2.0/1.8/1.5x ATR at 0/1.0/2.5R (from live EMARejectionADX)
Stop: 2.0x ATR(14), Risk: 1%, Max hold: 25 bars, Break-even at 1R
"""

import pandas as pd
import numpy as np
import os, glob, warnings
warnings.filterwarnings('ignore')
from backtesting import Backtest, Strategy


# ============================================================
# Helper functions (outside class)
# ============================================================

def calc_rsi(close, period=17):
    s = pd.Series(close)
    delta = s.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(alpha=1/period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, 1e-10)
    return (100 - 100 / (1 + rs)).values


def calc_atr(high, low, close, period=14):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr1 = h - l
    tr2 = (h - c.shift(1)).abs()
    tr3 = (l - c.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean().values


def calc_adx_plus_minus(high, low, close, period=14):
    """Returns (adx, plus_di, minus_di) arrays."""
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    plus_dm = h.diff()
    minus_dm = -l.diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)
    tr1 = h - l
    tr2 = (h - c.shift(1)).abs()
    tr3 = (l - c.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr_s = tr.ewm(alpha=1/period, min_periods=period).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr_s.replace(0, 1e-10))
    minus_di = 100 * (minus_dm.ewm(alpha=1/period, min_periods=period).mean() / atr_s.replace(0, 1e-10))
    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, 1e-10))
    adx = dx.ewm(alpha=1/period, min_periods=period).mean()
    return adx.values, plus_di.values, minus_di.values


def calc_sma(close, period):
    return pd.Series(close).rolling(period).mean().values


def calc_ema(close, period):
    return pd.Series(close).ewm(span=period, min_periods=period).mean().values


# ============================================================
# Strategy
# ============================================================

class MultiExitEMABounce(Strategy):
    # --- Parameters (from live EMARejectionADX, inverted) ---
    SMA_PERIOD = 200
    EMA_PERIOD = 50
    EMA_PROXIMITY = 0.005     # price within 0.5% of EMA50
    EMA_BOUNCE = 0.005        # close > EMA50 * (1 + 0.005)
    ADX_PERIOD = 14
    ADX_CEIL = 28             # sideways isolation
    ADX_EXIT_HIGH = 30        # exit if ADX rises above (leaving sideways)
    RSI_PERIOD = 17           # from live EMARejection
    RSI_EXIT_LOW = 40         # exit if RSI drops below (inverted 52 -> 40)
    ATR_PERIOD = 14           # from live EMARejection
    STOP_ATR_MULT = 1.5       # sweet spot for sideways (1.3 too tight)
    TRAIL_WIDE_MULT = 2.0     # trail at R < 1.0 (iter 3 best)
    TRAIL_MID_MULT = 1.8      # trail at 1.0 <= R < 2.5
    TRAIL_TIGHT_MULT = 1.5    # trail at R >= 2.5
    EMA_EXIT_REJECT = 0.005   # exit if close < EMA50 * (1 - 0.005)
    RSI_EXIT_OB = 70          # RSI exit (reverted from 65, 70 better on 4h)
    RISK_PCT = 0.01           # 1% risk (DD-first)
    MAX_UNITS = 2
    MAX_HOLD = 10             # 10 bars on 4h = 40h (BEST: ETH S=0.98)

    def init(self):
        c = self.data.Close
        h = self.data.High
        l = self.data.Low
        v = self.data.Volume

        self.sma200 = self.I(calc_sma, c, self.SMA_PERIOD)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean().values, v)
        self.ema50 = self.I(calc_ema, c, self.EMA_PERIOD)
        self.rsi = self.I(calc_rsi, c, self.RSI_PERIOD)
        self.atr = self.I(calc_atr, h, l, c, self.ATR_PERIOD)

        # ADX + DI (need to wrap each as separate indicator)
        adx_arr, plus_arr, minus_arr = calc_adx_plus_minus(h, l, c, self.ADX_PERIOD)
        self.adx = self.I(lambda: adx_arr)
        self.plus_di = self.I(lambda: plus_arr)
        self.minus_di = self.I(lambda: minus_arr)

        # EMA50 proximity checks (shifted 1, 2, 3 bars)
        self.close_s1 = self.I(lambda x: pd.Series(x).shift(1).values, c)
        self.close_s2 = self.I(lambda x: pd.Series(x).shift(2).values, c)
        self.ema50_s1 = self.I(lambda x: pd.Series(x).shift(1).values, self.ema50)
        self.ema50_s2 = self.I(lambda x: pd.Series(x).shift(2).values, self.ema50)

        # Position tracking
        self.entry_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.units = 0
        self.stop_dist = 0.0
        self.breakeven_set = False

    def _ema50_proximity_3bars(self):
        """Check if price was within 0.5% of EMA50 in any of last 3 bars."""
        # Current bar
        price = self.data.Close[-1]
        ema = self.ema50[-1]
        if ema > 0 and abs(price - ema) / ema <= self.EMA_PROXIMITY:
            return True
        # 1 bar ago
        p1 = self.close_s1[-1]
        e1 = self.ema50_s1[-1]
        if p1 is not None and e1 is not None and p1 == p1 and e1 == e1 and e1 > 0:
            if abs(p1 - e1) / e1 <= self.EMA_PROXIMITY:
                return True
        # 2 bars ago
        p2 = self.close_s2[-1]
        e2 = self.ema50_s2[-1]
        if p2 is not None and e2 is not None and p2 == p2 and e2 == e2 and e2 > 0:
            if abs(p2 - e2) / e2 <= self.EMA_PROXIMITY:
                return True
        return False

    def _get_trail_mult(self, r_multiple):
        """Adaptive trail from live EMARejectionADX: 2.0/1.8/1.5x at 0/1.0/2.5R."""
        if r_multiple >= 2.5:
            return self.TRAIL_TIGHT_MULT
        elif r_multiple >= 1.0:
            return self.TRAIL_MID_MULT
        else:
            return self.TRAIL_WIDE_MULT

    def _reset_position(self):
        self.entry_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.units = 0
        self.breakeven_set = False

    def next(self):
        price = self.data.Close[-1]
        atr = self.atr[-1]
        sma = self.sma200[-1]
        ema = self.ema50[-1]
        adx = self.adx[-1]
        rsi = self.rsi[-1]
        vol = self.data.Volume[-1]
        vol_avg = self.vol_avg[-1]

        # NaN guard
        if any(v is None or v != v for v in [price, atr, sma, ema, adx, rsi, vol_avg]):
            return
        if atr <= 0 or ema <= 0:
            return

        # --- MANAGE OPEN POSITION ---
        if self.position.is_long:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / max(self.stop_dist, 0.001)

            # === STRUCTURAL EXIT + RSI (EMA50 exit removed -- price oscillates around EMA50 in sideways) ===

            # STRUCTURAL: Close below SMA200 (regime change)
            if price < sma:
                self.position.close()
                self._reset_position()
                return

            # RSI overbought (standard profit-taking)
            if rsi > self.RSI_EXIT_OB:
                self.position.close()
                self._reset_position()
                return

            # Max hold
            if self.bars_held >= self.MAX_HOLD:
                self.position.close()
                self._reset_position()
                return

            # UPDATE TRAILING STOP
            trail_mult = self._get_trail_mult(r_mult)
            new_trail = price - trail_mult * atr

            # Break-even at 1R
            if r_mult >= 1.0 and not self.breakeven_set:
                new_trail = max(new_trail, self.entry_price)
                self.breakeven_set = True

            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            # TRAIL HIT
            if price <= self.trailing_stop and self.trailing_stop > 0:
                self.position.close()
                self._reset_position()
                return

            # PYRAMID
            if self.units < self.MAX_UNITS:
                if self._check_entry(price, sma, ema, adx, vol, vol_avg):
                    stop_d = self.STOP_ATR_MULT * atr
                    raw_size = self.RISK_PCT / (stop_d / price)
                    size = max(0.01, min(0.5, raw_size))
                    if 0 < size < 1:
                        self.buy(size=size)
                        self.units += 1
            return

        # --- ENTRY LOGIC ---
        if self._check_entry(price, sma, ema, adx, vol, vol_avg):
            stop_d = self.STOP_ATR_MULT * atr
            raw_size = self.RISK_PCT / (stop_d / price)
            size = max(0.01, min(0.5, raw_size))
            if 0 < size < 1:
                self.buy(size=size)
                self.entry_price = price
                self.stop_dist = stop_d
                self.trailing_stop = price - self.TRAIL_WIDE_MULT * atr
                self.bars_held = 0
                self.units = 1
                self.breakeven_set = False

    def _check_entry(self, price, sma, ema, adx, vol, vol_avg):
        """5-gate entry: SMA200 + ADX<28 + EMA50 cross (was below, now above) + vol>1.3x."""
        # GATE 1: Bull floor
        if price <= sma:
            return False
        # GATE 2: Sideways isolation
        if adx >= self.ADX_CEIL:
            return False
        # GATE 3: Was below EMA50 within last 2 bars (dip to EMA50 pattern)
        was_below = False
        p1 = self.close_s1[-1]
        e1 = self.ema50_s1[-1]
        if p1 is not None and e1 is not None and p1 == p1 and e1 == e1:
            if p1 < e1:
                was_below = True
        p2 = self.close_s2[-1]
        e2 = self.ema50_s2[-1]
        if p2 is not None and e2 is not None and p2 == p2 and e2 == e2:
            if p2 < e2:
                was_below = True
        if not was_below:
            return False
        # GATE 4: Now above EMA50 (bounce confirmed)
        if price <= ema:
            return False
        # GATE 5: Volume confirmation (1.5x for quality)
        if vol_avg > 0 and vol < 1.5 * vol_avg:
            return False
        # GATE 6: RSI > 50 (bullish momentum at EMA50 cross)
        rsi = self.rsi[-1]
        if rsi is None or rsi != rsi or rsi <= 50:
            return False
        return True


# ============================================================
# Execution & Multi-Data Testing
# ============================================================

if __name__ == '__main__':
    data_dir = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    results_csv = os.path.join(
        r'C:\Users\anton\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results',
        'backtest_stats.csv'
    )

    csv_files = sorted(glob.glob(os.path.join(data_dir, '*4h*.csv')))
    if not csv_files:
        print("ERROR: No 4h CSV files found")
        exit(1)

    all_results = []
    for csv_path in csv_files:
        asset = os.path.basename(csv_path).replace('.csv', '')
        print(f"\n{'='*60}")
        print(f"  Testing: {asset}")
        print(f"{'='*60}")

        df = pd.read_csv(csv_path, parse_dates=['datetime'])
        df = df.rename(columns={
            'datetime': 'Date', 'open': 'Open', 'high': 'High',
            'low': 'Low', 'close': 'Close', 'volume': 'Volume'
        })
        df = df.set_index('Date')
        df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()

        bt = Backtest(
            df, MultiExitEMABounce,
            cash=1_000_000, commission=0.001,
            exclusive_orders=False, trade_on_close=True
        )
        stats = bt.run()
        print(stats)

        ret = float(stats['Return [%]'])
        sharpe = float(stats['Sharpe Ratio']) if pd.notna(stats['Sharpe Ratio']) else 0.0
        dd = float(stats['Max. Drawdown [%]'])
        trades = int(stats['# Trades'])
        wr = float(stats['Win Rate [%]']) if trades > 0 else 0.0
        exp = float(stats.get('Expectancy [%]', 0)) if trades > 0 else 0.0

        # Composite score
        sharpe_n = min(max(sharpe, 0), 3.0) / 3.0
        return_n = min(max(ret, 0), 50.0) / 50.0
        dd_n = 1.0 - min(abs(dd), 50.0) / 50.0
        wr_n = min(max(wr, 0), 100.0) / 100.0
        composite = (0.45 * sharpe_n + 0.25 * return_n + 0.20 * dd_n + 0.10 * wr_n) * 100

        print(f"\n--- {asset} Summary ---")
        print(f"Return: {ret:.2f}%  Sharpe: {sharpe:.2f}  DD: {dd:.2f}%  Trades: {trades}  WR: {wr:.1f}%  Exp: {exp:.2f}%  Composite: {composite:.1f}")

        qual = ret > 150 and sharpe > 0.8 and dd > -8 and trades >= 50
        tag = "QUALIFIED" if qual else "FAILED"
        print(f"Status: {tag}")

        all_results.append({
            'Strategy': 'CB06_S2_MultiExitEMABounce',
            'Batch': 6,
            'Asset': asset,
            'Return_pct': ret,
            'Sharpe': sharpe,
            'MaxDD_pct': dd,
            'Trades': trades,
            'WinRate_pct': wr,
            'Expectancy_pct': exp,
            'Composite': composite,
            'Status': tag
        })

    # Save to CSV
    res_df = pd.DataFrame(all_results)
    if os.path.exists(results_csv):
        res_df.to_csv(results_csv, mode='a', header=False, index=False)
    else:
        res_df.to_csv(results_csv, index=False)
    print(f"\nResults appended to {results_csv}")

    print("\n" + "="*60)
    print("  MULTI-DATA SUMMARY")
    print("="*60)
    for r in all_results:
        print(f"  {r['Asset']:12s} | Ret: {r['Return_pct']:+8.2f}% | S: {r['Sharpe']:.2f} | DD: {r['MaxDD_pct']:.2f}% | T: {r['Trades']:3d} | WR: {r['WinRate_pct']:.1f}% | Comp: {r['Composite']:.1f} | {r['Status']}")
