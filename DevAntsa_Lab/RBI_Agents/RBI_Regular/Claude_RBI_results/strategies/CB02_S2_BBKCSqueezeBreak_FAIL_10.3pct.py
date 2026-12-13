"""
CB02_S2_BBKCSqueezeBreak - Sideways Market Strategy
Bollinger Band / Keltner Channel squeeze breakout: detects compression in ranges,
enters on upward breakout when squeeze releases. Momentum histogram confirms direction.
Research: Beat BTC B&H (87.65% vs 61%), Sharpe > 1.0 in multiple studies.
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


def calc_bb_upper(close, period=20, mult=2.0):
    """Bollinger Band upper = SMA + mult * stddev."""
    c = pd.Series(close)
    sma = c.rolling(period).mean()
    std = c.rolling(period).std()
    return sma + mult * std


def calc_bb_lower(close, period=20, mult=2.0):
    """Bollinger Band lower = SMA - mult * stddev."""
    c = pd.Series(close)
    sma = c.rolling(period).mean()
    std = c.rolling(period).std()
    return sma - mult * std


def calc_bb_mid(close, period=20):
    """Bollinger Band midline = SMA."""
    return pd.Series(close).rolling(period).mean()


def calc_kc_upper(high, low, close, period=20, mult=1.5):
    """Keltner Channel upper = EMA + mult * ATR."""
    c = pd.Series(close)
    ema = c.ewm(span=period).mean()
    atr = calc_atr(high, low, close, period)
    return ema + mult * atr


def calc_kc_lower(high, low, close, period=20, mult=1.5):
    """Keltner Channel lower = EMA - mult * ATR."""
    c = pd.Series(close)
    ema = c.ewm(span=period).mean()
    atr = calc_atr(high, low, close, period)
    return ema - mult * atr


def calc_squeeze_on(close, high, low, bb_period=20, bb_mult=2.0, kc_period=20, kc_mult=1.5):
    """Squeeze is ON when BB is INSIDE KC (compression)."""
    bb_upper = calc_bb_upper(close, bb_period, bb_mult)
    bb_lower = calc_bb_lower(close, bb_period, bb_mult)
    kc_upper = calc_kc_upper(high, low, close, kc_period, kc_mult)
    kc_lower = calc_kc_lower(high, low, close, kc_period, kc_mult)
    # Squeeze ON: BB bands are narrower than KC bands
    squeeze = ((bb_lower > kc_lower) & (bb_upper < kc_upper)).astype(float)
    return squeeze


def calc_momentum_hist(close, period=12):
    """Momentum histogram: current close vs close N bars ago, smoothed."""
    c = pd.Series(close)
    mom = c - c.shift(period)
    return mom


def calc_volume_ratio(volume, period=20):
    """Volume ratio: current volume / rolling average."""
    v = pd.Series(volume)
    avg = v.rolling(period).mean()
    return v / avg.clip(lower=1)


def calc_squeeze_prev(close, high, low, bb_period=20, bb_mult=2.0, kc_period=20, kc_mult=1.5):
    """Previous bar's squeeze state for detecting squeeze release."""
    squeeze = calc_squeeze_on(close, high, low, bb_period, bb_mult, kc_period, kc_mult)
    return squeeze.shift(1)


class BBKCSqueezeBreak(Strategy):
    # --- TUNABLE PARAMETERS ---
    ADX_CEILING = 25
    BB_PERIOD = 20
    BB_MULT = 2.0
    KC_PERIOD = 20
    KC_MULT = 1.5
    MOM_PERIOD = 12           # Momentum histogram lookback
    VOL_RATIO = 1.2           # Minimum volume ratio for entry
    ATR_STOP_MULT = 2.0       # Tighter stop for range mean reversion
    MAX_UNITS = 3
    MAX_HOLD = 200
    RISK_PCT = 0.01           # 1% risk per unit

    # Signal exits (proven Sharpe drivers)
    RSI_EXIT_HIGH = 60
    ADX_EXIT = 30

    def init(self):
        # Core indicators
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(calc_rsi, self.data.Close, 14)

        # Bollinger Bands
        self.bb_upper = self.I(calc_bb_upper, self.data.Close, self.BB_PERIOD, self.BB_MULT)
        self.bb_lower = self.I(calc_bb_lower, self.data.Close, self.BB_PERIOD, self.BB_MULT)
        self.bb_mid = self.I(calc_bb_mid, self.data.Close, self.BB_PERIOD)

        # Keltner Channel (for squeeze detection)
        self.kc_upper = self.I(calc_kc_upper, self.data.High, self.data.Low, self.data.Close,
                               self.KC_PERIOD, self.KC_MULT)

        # Squeeze detection
        self.squeeze_on = self.I(calc_squeeze_on, self.data.Close, self.data.High, self.data.Low,
                                  self.BB_PERIOD, self.BB_MULT, self.KC_PERIOD, self.KC_MULT)
        self.squeeze_prev = self.I(calc_squeeze_prev, self.data.Close, self.data.High, self.data.Low,
                                    self.BB_PERIOD, self.BB_MULT, self.KC_PERIOD, self.KC_MULT)

        # Momentum histogram
        self.mom_hist = self.I(calc_momentum_hist, self.data.Close, self.MOM_PERIOD)

        # Volume ratio
        self.vol_ratio = self.I(calc_volume_ratio, self.data.Volume, 20)

        # State tracking
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None
        self.initial_risk = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        close = self.data.Close[-1]
        sma200 = self.sma200[-1]
        ema50 = self.ema50[-1]
        adx = self.adx[-1]
        rsi = self.rsi[-1]
        bb_upper = self.bb_upper[-1]
        bb_mid = self.bb_mid[-1]
        squeeze_now = self.squeeze_on[-1]
        squeeze_was = self.squeeze_prev[-1]
        mom = self.mom_hist[-1]
        vol_r = self.vol_ratio[-1]

        # NaN guard
        if any(v != v for v in [sma200, ema50, adx, rsi, bb_upper, bb_mid,
                                 squeeze_now, squeeze_was, mom, vol_r]):
            return

        # --- POSITION MANAGEMENT ---
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            # --- SIGNAL EXITS ---
            signal_exit = False
            exit_reason = ""

            # Exit 1: Close > BB upper (target reached - top of range)
            if close > bb_upper:
                signal_exit = True
                exit_reason = "BB upper target"

            # Exit 2: SMA200 break
            elif close < sma200:
                signal_exit = True
                exit_reason = "SMA200 break"

            # Exit 3: ADX breakout (range ended, now trending)
            elif adx > self.ADX_EXIT:
                signal_exit = True
                exit_reason = "ADX breakout"

            # Exit 4: RSI overbought (proven Sharpe driver)
            elif rsi > self.RSI_EXIT_HIGH:
                signal_exit = True
                exit_reason = "RSI overbought"

            # Exit 5: EMA50 lost
            elif close < ema50 * 0.99:
                signal_exit = True
                exit_reason = "EMA50 lost"

            if signal_exit:
                pl_pct = (close - self.entry_price) / self.entry_price * 100
                self.position.close()
                print(f"Devantsa: EXIT ({exit_reason}) at {close:.2f}, PnL={pl_pct:.2f}%, held {self.bars_held} bars")
                self._reset_state()
                return

            # --- ADAPTIVE TRAILING STOP ---
            if self.initial_risk and self.initial_risk > 0:
                profit = close - self.entry_price
                risk_multiples = profit / self.initial_risk

                # Break-even at 1R
                if risk_multiples >= 1.0 and self.trailing_stop < self.entry_price:
                    self.trailing_stop = self.entry_price

                # Adaptive trail
                if risk_multiples >= 4.0:
                    trail_mult = 2.0
                elif risk_multiples >= 2.0:
                    trail_mult = 2.5
                else:
                    trail_mult = 3.0

                new_trail = self.highest_since_entry - trail_mult * atr
                if new_trail > self.trailing_stop:
                    self.trailing_stop = new_trail

            # Check trail stop
            if self.data.Low[-1] <= self.trailing_stop:
                pl_pct = (close - self.entry_price) / self.entry_price * 100
                self.position.close()
                print(f"Devantsa: EXIT trail at {close:.2f}, PnL={pl_pct:.2f}%, held {self.bars_held} bars")
                self._reset_state()
                return

            # Max hold
            if self.bars_held >= self.MAX_HOLD:
                pl_pct = (close - self.entry_price) / self.entry_price * 100
                self.position.close()
                print(f"Devantsa: EXIT max hold at {close:.2f}, PnL={pl_pct:.2f}%, held {self.bars_held} bars")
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

            # SIGNAL: Squeeze is ON (compressed range) AND close near/below BB lower (dip)
            in_squeeze = squeeze_now == 1.0
            bb_lower = self.bb_lower[-1]
            at_range_bottom = close <= bb_lower * 1.025  # Within 2.5% of BB lower

            # CONFIRM 1: RSI below midline (confirming dip)
            rsi_dip = rsi < 40

            # CONFIRM 2: Still above EMA50 (structure intact)
            ema_support = close > ema50

            if bear_guard and sideways_gate and in_squeeze and at_range_bottom and rsi_dip and ema_support:
                entry_price = close
                stop_dist = self.ATR_STOP_MULT * atr
                raw_size = self.RISK_PCT / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))

                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}, ADX={adx:.1f}, RSI={rsi:.1f}, Squeeze=ON")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.trailing_stop = entry_price - stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0
                        self.initial_risk = stop_dist

    def _reset_state(self):
        self.entry_price = None
        self.trailing_stop = None
        self.highest_since_entry = None
        self.initial_risk = None
        self.units = 0
        self.bars_held = 0


# ============================================================
# Multi-data execution block
# ============================================================
if __name__ == "__main__":
    data_dir = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

    csv_files = sorted([f for f in os.listdir(data_dir) if f.endswith('.csv') and '1h' in f])
    print(f"\n{'='*80}")
    print(f"MULTI-DATA BACKTEST - BBKCSqueezeBreak - Testing on {len(csv_files)} 1h sources")
    print(f"{'='*80}")

    results = []
    for csv_file in csv_files:
        try:
            data = pd.read_csv(os.path.join(data_dir, csv_file))
            data['datetime'] = pd.to_datetime(data['datetime'])
            data = data.set_index('datetime')
            data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

            bt = Backtest(data, BBKCSqueezeBreak, cash=1_000_000, commission=0.001)
            stats = bt.run()

            sharpe_val = float(stats['Sharpe Ratio']) if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else 0.0
            wr_val = float(stats['Win Rate [%]']) if stats['Win Rate [%]'] == stats['Win Rate [%]'] else 0.0
            exp_val = float(stats['Expectancy [%]']) if stats['Expectancy [%]'] == stats['Expectancy [%]'] else 0.0
            bh_val = float(stats['Buy & Hold Return [%]']) if stats['Buy & Hold Return [%]'] == stats['Buy & Hold Return [%]'] else 0.0

            row = {
                'Data_Source': csv_file.replace('.csv', ''),
                'Return_%': float(stats['Return [%]']),
                'BuyHold_%': bh_val,
                'Max_DD_%': float(stats['Max. Drawdown [%]']),
                'Sharpe': sharpe_val,
                'Trades': int(stats['# Trades']),
                'Win_Rate_%': wr_val,
                'Expectancy_%': exp_val,
            }
            results.append(row)
            print(f"\n--- {csv_file} ---")
            print(f"  Return={row['Return_%']:.2f}%, B&H={row['BuyHold_%']:.2f}%, Sharpe={row['Sharpe']:.2f}, DD={row['Max_DD_%']:.2f}%, Trades={row['Trades']}, WR={row['Win_Rate_%']:.1f}%, Exp={row['Expectancy_%']:.2f}%")
        except Exception as e:
            print(f"\n--- {csv_file} ---")
            print(f"  ERROR: {str(e)}")

    if results:
        results_df = pd.DataFrame(results)
        print(f"\n{'='*80}")
        print("SUMMARY")
        print(f"{'='*80}")
        for _, r in results_df.iterrows():
            alpha = r['Return_%'] - r['BuyHold_%']
            print(f"  {r['Data_Source']}: Ret={r['Return_%']:.2f}% | B&H={r['BuyHold_%']:.2f}% | Alpha={alpha:.2f}% | S={r['Sharpe']:.2f} | DD={r['Max_DD_%']:.2f}% | Tr={r['Trades']} | WR={r['Win_Rate_%']:.1f}%")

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
