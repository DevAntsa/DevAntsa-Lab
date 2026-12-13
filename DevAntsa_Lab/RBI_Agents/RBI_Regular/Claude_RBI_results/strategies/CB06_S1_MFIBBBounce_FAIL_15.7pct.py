"""
CB06_S1_MFIBBBounce - Sideways Mean Reversion (4h)
Concept: BB lower band touch + MFI support (>40) in strict sideways
Gates: Close>SMA200 + ADX<28 + Close<=BB lower (or within 0.5%) + MFI>40
Trail: Sweep-optimized from live MFIDistribution (2.2/2.0/1.0x ATR at 0/0.8/2.5R)
Stop: 1.4x ATR(16), Risk: 1%, Max hold: 25 bars, RSI exit: 70
Pivot from MFI recovery (0 SOL trades) to BB dip-buy (expert #1 recommendation)
"""

import pandas as pd
import numpy as np
import os, glob, warnings
warnings.filterwarnings('ignore')
from backtesting import Backtest, Strategy


# ============================================================
# Helper functions (outside class)
# ============================================================

def calc_rsi(close, period=14):
    s = pd.Series(close)
    delta = s.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(alpha=1/period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, 1e-10)
    return (100 - 100 / (1 + rs)).values


def calc_atr(high, low, close, period=16):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    tr1 = h - l
    tr2 = (h - c.shift(1)).abs()
    tr3 = (l - c.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean().values


def calc_adx(high, low, close, period=14):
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
    return adx.values


def calc_sma(close, period):
    return pd.Series(close).rolling(period).mean().values


def calc_mfi(high, low, close, volume, period=17):
    h = pd.Series(high)
    l = pd.Series(low)
    c = pd.Series(close)
    v = pd.Series(volume)
    tp = (h + l + c) / 3.0
    raw_mf = tp * v
    delta = tp.diff()
    pos_mf = raw_mf.where(delta > 0, 0.0)
    neg_mf = raw_mf.where(delta <= 0, 0.0)
    pos_sum = pos_mf.rolling(period).sum()
    neg_sum = neg_mf.rolling(period).sum()
    mfi = 100 - 100 / (1 + pos_sum / neg_sum.replace(0, 1e-10))
    return mfi.values


def calc_bb_lower(close, period=20, num_std=2.0):
    s = pd.Series(close)
    sma = s.rolling(period).mean()
    std = s.rolling(period).std()
    return (sma - num_std * std).values


def calc_bb_upper(close, period=20, num_std=2.0):
    s = pd.Series(close)
    sma = s.rolling(period).mean()
    std = s.rolling(period).std()
    return (sma + num_std * std).values


def calc_vol_avg(volume, period=23):
    return pd.Series(volume).rolling(period).mean().values


# ============================================================
# Strategy
# ============================================================

class MFIBBBounce(Strategy):
    # --- Parameters ---
    SMA_PERIOD = 200
    ADX_PERIOD = 14
    ADX_CEIL = 28
    MFI_PERIOD = 17
    MFI_FLOOR = 40            # MFI above this (not extreme selling)
    BB_PERIOD = 20
    BB_STD = 2.0
    BB_PROXIMITY = 0.005      # within 0.5% of BB lower (iter 4 = best)
    ATR_PERIOD = 16           # from MFIDistribution
    STOP_ATR_MULT = 1.4       # tight stop from MFIDistribution (iter 4 = best)
    TRAIL_MULT_INIT = 2.2     # trail at R < 0.8
    TRAIL_MULT_MID = 2.0      # trail at 0.8 <= R < 2.5
    TRAIL_MULT_TIGHT = 1.0    # trail at R >= 2.5
    RSI_PERIOD = 14
    RSI_EXIT = 70
    RISK_PCT = 0.01           # 1% risk (DD-first)
    MAX_UNITS = 2
    MAX_HOLD = 25             # 25 bars on 4h

    def init(self):
        c = self.data.Close
        h = self.data.High
        l = self.data.Low
        v = self.data.Volume

        self.sma200 = self.I(calc_sma, c, self.SMA_PERIOD)
        self.adx = self.I(calc_adx, h, l, c, self.ADX_PERIOD)
        self.mfi = self.I(calc_mfi, h, l, c, v, self.MFI_PERIOD)
        self.rsi = self.I(calc_rsi, c, self.RSI_PERIOD)
        self.atr = self.I(calc_atr, h, l, c, self.ATR_PERIOD)
        self.bb_lower = self.I(calc_bb_lower, c, self.BB_PERIOD, self.BB_STD)
        self.bb_upper = self.I(calc_bb_upper, c, self.BB_PERIOD, self.BB_STD)
        self.vol_avg = self.I(calc_vol_avg, v, 23)

        # Position tracking
        self.entry_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.units = 0
        self.stop_dist = 0.0

    def _get_trail_mult(self, r_multiple):
        """Sweep-optimized 3-tier trail from live MFIDistribution."""
        if r_multiple < 0.8:
            return self.TRAIL_MULT_INIT
        elif r_multiple < 2.5:
            return self.TRAIL_MULT_MID
        else:
            return self.TRAIL_MULT_TIGHT

    def next(self):
        price = self.data.Close[-1]
        atr = self.atr[-1]
        sma = self.sma200[-1]
        adx = self.adx[-1]
        rsi = self.rsi[-1]
        mfi = self.mfi[-1]
        bb_low = self.bb_lower[-1]
        bb_up = self.bb_upper[-1]

        vol = self.data.Volume[-1]
        vol_avg = self.vol_avg[-1]

        # NaN guard
        if any(v is None or v != v for v in [price, atr, sma, adx, rsi, mfi, bb_low, bb_up, vol_avg]):
            return
        if atr <= 0 or vol_avg <= 0:
            return

        # --- MANAGE OPEN POSITION ---
        if self.position.is_long:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / max(self.stop_dist, 0.001)

            # EXIT 1: RSI overbought
            if rsi > self.RSI_EXIT:
                self.position.close()
                self._reset_position()
                return

            # EXIT 2: Close at/above BB upper (mean reversion target)
            if price >= bb_up:
                self.position.close()
                self._reset_position()
                return

            # EXIT 3: Close below SMA200 (regime change)
            if price < sma:
                self.position.close()
                self._reset_position()
                return

            # EXIT 4: Max hold
            if self.bars_held >= self.MAX_HOLD:
                self.position.close()
                self._reset_position()
                return

            # UPDATE TRAILING STOP (sweep-optimized 3-tier)
            trail_mult = self._get_trail_mult(r_mult)
            new_trail = price - trail_mult * atr
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            # EXIT 5: Trailing stop hit
            if price <= self.trailing_stop and self.trailing_stop > 0:
                self.position.close()
                self._reset_position()
                return

            # PYRAMID: Add unit if still below max
            if self.units < self.MAX_UNITS:
                if self._check_entry(price, sma, adx, mfi, bb_low):
                    stop_d = self.STOP_ATR_MULT * atr
                    raw_size = self.RISK_PCT / (stop_d / price)
                    size = max(0.01, min(0.5, raw_size))
                    if 0 < size < 1:
                        self.buy(size=size)
                        self.units += 1
            return

        # --- ENTRY LOGIC ---
        if self._check_entry(price, sma, adx, mfi, bb_low):
            stop_d = self.STOP_ATR_MULT * atr
            raw_size = self.RISK_PCT / (stop_d / price)
            size = max(0.01, min(0.5, raw_size))
            if 0 < size < 1:
                self.buy(size=size)
                self.entry_price = price
                self.stop_dist = stop_d
                self.trailing_stop = price - self.TRAIL_MULT_INIT * atr
                self.bars_held = 0
                self.units = 1

    def _check_entry(self, price, sma, adx, mfi, bb_low):
        """4-gate entry: SMA200 + ADX<28 + near BB lower + MFI>40."""
        # GATE 1: Bull floor
        if price <= sma:
            return False
        # GATE 2: Sideways isolation
        if adx >= self.ADX_CEIL:
            return False
        # GATE 3: Price near BB lower band (within proximity)
        if price > bb_low * (1 + self.BB_PROXIMITY):
            return False
        # GATE 4: MFI not in extreme selling
        if mfi <= self.MFI_FLOOR:
            return False
        return True

    def _reset_position(self):
        self.entry_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.units = 0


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
            df, MFIBBBounce,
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

        # Qualification check
        qual = ret > 150 and sharpe > 0.8 and dd > -8 and trades >= 50
        tag = "QUALIFIED" if qual else "FAILED"
        print(f"Status: {tag}")

        all_results.append({
            'Strategy': 'CB06_S1_MFIBBBounce',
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
