"""
CB01_S2_PercentileCompressionDip - Sideways Market Strategy
Enhanced PercentileRSIReversion: RSI percentile + BB compression + target exits
"""
import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest
import os


# ============================================================
# Helper functions (OUTSIDE class)
# ============================================================

def calc_atr(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h - l, abs(h - c.shift(1)), abs(l - c.shift(1))], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def calc_adx(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h - l, abs(h - c.shift(1)), abs(l - c.shift(1))], axis=1).max(axis=1)
    plus_dm = ((h - h.shift(1)).clip(lower=0)).where((h - h.shift(1)) > (l.shift(1) - l), 0)
    minus_dm = ((l.shift(1) - l).clip(lower=0)).where((l.shift(1) - l) > (h - h.shift(1)), 0)
    atr = tr.rolling(period).mean()
    plus_di = 100 * (plus_dm.rolling(period).mean() / atr.clip(lower=0.001))
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr.clip(lower=0.001))
    sum_di = plus_di + minus_di
    dx = 100 * abs(plus_di - minus_di) / sum_di.clip(lower=0.001)
    return dx.rolling(period).mean()


def calc_rsi(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss.replace(0, 0.001)
    return 100 - (100 / (1 + rs))


def calc_percentile_rank(series, window=60):
    """Percentile rank: what % of recent values is the current value above?"""
    s = pd.Series(series)
    return s.rolling(window).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1], raw=False)


def calc_bb_width(close, period=20, std_mult=2.0):
    """Bollinger Band width as percentage of midline."""
    c = pd.Series(close)
    mid = c.rolling(period).mean()
    std = c.rolling(period).std()
    upper = mid + std_mult * std
    lower = mid - std_mult * std
    width = (upper - lower) / mid.clip(lower=0.001) * 100
    return width


def calc_bb_mid(close, period=20):
    """Bollinger Band midline (SMA)."""
    return pd.Series(close).rolling(period).mean()


class PercentileCompressionDip(Strategy):
    # --- TUNABLE PARAMETERS ---
    ADX_CEILING = 25
    RSI_PERIOD = 14
    RSI_PCT_WINDOW = 60       # Percentile rank lookback
    RSI_PCT_ENTRY = 0.10      # Enter when RSI percentile < this (deep dip only)
    BB_WIDTH_PCT_WINDOW = 60  # BB width percentile lookback
    BB_WIDTH_PCT_ENTRY = 0.20 # Enter when BB width percentile < this (tight compression)
    EMA_PROXIMITY_ATR = 1.5   # Close must be within this many ATRs of EMA50
    ATR_STOP_MULT = 2.5       # Stop for mean reversion
    MAX_UNITS = 3
    MAX_HOLD = 25             # Short hold for mean reversion
    RISK_PCT = 0.01           # 1% risk per unit

    # Target exits
    RSI_PCT_EXIT = 0.55       # Exit when RSI percentile recovers above this
    BB_MID_EXIT = True        # Re-enabled with profit target guard
    PROFIT_TARGET_ATR = 1.5   # Minimum profit of 1.5x ATR before target exits

    def init(self):
        # Core indicators
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)

        # RSI and its percentile rank
        self.rsi = self.I(calc_rsi, self.data.Close, self.RSI_PERIOD)

        # For percentile rank we need to compute it on RSI values, not close prices
        # But self.I() needs raw data. Compute RSI percentile as a combined function
        def rsi_percentile(close, rsi_period, pct_window):
            rsi_vals = calc_rsi(close, rsi_period)
            return calc_percentile_rank(rsi_vals, pct_window)

        self.rsi_pct = self.I(rsi_percentile, self.data.Close, self.RSI_PERIOD, self.RSI_PCT_WINDOW)

        # BB width and its percentile rank
        def bb_width_percentile(close, bb_period, std_mult, pct_window):
            width = calc_bb_width(close, bb_period, std_mult)
            return calc_percentile_rank(width, pct_window)

        self.bb_width_pct = self.I(bb_width_percentile, self.data.Close, 20, 2.0, self.BB_WIDTH_PCT_WINDOW)
        self.bb_mid = self.I(calc_bb_mid, self.data.Close, 20)

        # State tracking
        self.entry_price = None
        self.stop_price = None
        self.bars_held = 0
        self.units = 0

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        close = self.data.Close[-1]
        sma200 = self.sma200[-1]
        ema50 = self.ema50[-1]
        adx = self.adx[-1]
        rsi_pct = self.rsi_pct[-1]
        bb_width_pct = self.bb_width_pct[-1]
        bb_mid = self.bb_mid[-1]

        # NaN guard
        if (sma200 != sma200 or ema50 != ema50 or adx != adx or
            rsi_pct != rsi_pct or bb_width_pct != bb_width_pct or bb_mid != bb_mid):
            return

        # --- POSITION MANAGEMENT ---
        if self.position and self.entry_price:
            self.bars_held += 1

            # --- TARGET EXITS (mean reversion targets) ---
            exit_signal = False
            exit_reason = ""
            min_profit_met = (close - self.entry_price) >= self.PROFIT_TARGET_ATR * atr

            # Target 1: Profit target reached (1.5x ATR)
            if min_profit_met:
                # Take profit on RSI recovery OR BB midline
                if rsi_pct > self.RSI_PCT_EXIT:
                    exit_signal = True
                    exit_reason = "RSI pct recovered + profit target"
                elif self.BB_MID_EXIT and close >= bb_mid:
                    exit_signal = True
                    exit_reason = "BB midline + profit target"

            # Safety 1: SMA200 break (regime change)
            elif close < sma200:
                exit_signal = True
                exit_reason = "SMA200 break"

            # Safety 2: ADX breakout (trend starting)
            elif adx > 35:
                exit_signal = True
                exit_reason = "ADX breakout"

            # Safety 3: Max hold
            elif self.bars_held >= self.MAX_HOLD:
                exit_signal = True
                exit_reason = "Max hold"

            if exit_signal:
                pl_pct = (close - self.entry_price) / self.entry_price * 100
                self.position.close()
                print(f"Devantsa: EXIT ({exit_reason}) at {close:.2f}, PnL={pl_pct:.2f}%, held {self.bars_held} bars")
                self._reset_state()
                return

            # --- FIXED STOP (no trailing for mean reversion) ---
            if self.data.Low[-1] <= self.stop_price:
                pl_pct = (close - self.entry_price) / self.entry_price * 100
                self.position.close()
                print(f"Devantsa: EXIT stop at {close:.2f}, PnL={pl_pct:.2f}%, held {self.bars_held} bars")
                self._reset_state()
                return

        # --- PYRAMID ENTRY ---
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            # GATE 1: Bear floor (MANDATORY)
            bear_guard = close > sma200

            # GATE 2: Bull ceiling (MANDATORY)
            sideways_gate = adx < self.ADX_CEILING

            # SIGNAL: RSI percentile rank relatively low (dip in range)
            rsi_dip = rsi_pct < self.RSI_PCT_ENTRY

            # SIGNAL 2: BB width compressed (ranging market)
            bb_compressed = bb_width_pct < self.BB_WIDTH_PCT_ENTRY

            # CONFIRM: Close near EMA50 (mean reversion zone)
            ema_proximity = abs(close - ema50) < self.EMA_PROXIMITY_ATR * atr

            if bear_guard and sideways_gate and rsi_dip and bb_compressed and ema_proximity:
                entry_price = close
                stop_dist = self.ATR_STOP_MULT * atr
                raw_size = self.RISK_PCT / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))

                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}, RSI_pct={rsi_pct:.2f}, BB_w_pct={bb_width_pct:.2f}, ADX={adx:.1f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.stop_price = entry_price - stop_dist
                        self.bars_held = 0

    def _reset_state(self):
        self.entry_price = None
        self.stop_price = None
        self.units = 0
        self.bars_held = 0


# ============================================================
# Multi-data execution block
# ============================================================
if __name__ == "__main__":
    data_dir = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

    csv_files = sorted([f for f in os.listdir(data_dir) if f.endswith('.csv') and '1h' in f])
    print(f"\n{'='*80}")
    print(f"MULTI-DATA BACKTEST - PercentileCompressionDip - Testing on {len(csv_files)} 1h sources")
    print(f"{'='*80}")

    results = []
    for csv_file in csv_files:
        try:
            data = pd.read_csv(os.path.join(data_dir, csv_file))
            data['datetime'] = pd.to_datetime(data['datetime'])
            data = data.set_index('datetime')
            data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

            bt = Backtest(data, PercentileCompressionDip, cash=1_000_000, commission=0.001)
            stats = bt.run()

            sharpe_val = float(stats['Sharpe Ratio']) if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else 0.0
            wr_val = float(stats['Win Rate [%]']) if stats['Win Rate [%]'] == stats['Win Rate [%]'] else 0.0
            exp_val = float(stats['Expectancy [%]']) if stats['Expectancy [%]'] == stats['Expectancy [%]'] else 0.0

            row = {
                'Data_Source': csv_file.replace('.csv', ''),
                'Return_%': float(stats['Return [%]']),
                'Max_DD_%': float(stats['Max. Drawdown [%]']),
                'Sharpe': sharpe_val,
                'Trades': int(stats['# Trades']),
                'Win_Rate_%': wr_val,
                'Expectancy_%': exp_val,
            }
            results.append(row)
            print(f"\n--- {csv_file} ---")
            print(f"  Return={row['Return_%']:.2f}%, Sharpe={row['Sharpe']:.2f}, DD={row['Max_DD_%']:.2f}%, Trades={row['Trades']}, WR={row['Win_Rate_%']:.1f}%, Exp={row['Expectancy_%']:.2f}%")
        except Exception as e:
            print(f"\n--- {csv_file} ---")
            print(f"  ERROR: {str(e)}")

    if results:
        results_df = pd.DataFrame(results)
        print(f"\n{'='*80}")
        print("SUMMARY")
        print(f"{'='*80}")
        for _, r in results_df.iterrows():
            print(f"  {r['Data_Source']}: Ret={r['Return_%']:.2f}% | S={r['Sharpe']:.2f} | DD={r['Max_DD_%']:.2f}% | Tr={r['Trades']} | WR={r['Win_Rate_%']:.1f}%")

        print(f"\n  Avg Return:  {results_df['Return_%'].mean():.2f}%")
        print(f"  Avg Sharpe:  {results_df['Sharpe'].mean():.2f}")
        print(f"  Avg Max DD:  {results_df['Max_DD_%'].mean():.2f}%")
        print(f"  Avg Trades:  {results_df['Trades'].mean():.0f}")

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
            if not trades_ok: flags.append(f"trades={int(r['Trades'])}<50")
            flag_str = f" ({', '.join(flags)})" if flags else ""
            print(f"  {r['Data_Source']}: {status}{flag_str}")
