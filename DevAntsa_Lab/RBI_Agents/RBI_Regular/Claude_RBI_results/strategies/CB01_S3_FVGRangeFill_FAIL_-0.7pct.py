"""
CB01_S3_FVGRangeFill - Sideways Market Strategy
Fair Value Gap fill detection with bullish confirmation + adaptive trail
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


def detect_imbalance_fill(open_arr, high, low, close, atr_arr, max_age=25):
    """Detect when price retests a bullish imbalance zone (crypto-adapted FVG).

    Bullish imbalance: bar[1] is a strong bullish candle where:
    - bar[1] body > 0.4x ATR (meaningful move)
    - overlap between bar[0].high and bar[2].low < 60% of bar[1] range

    Entry when price pulls back into this zone with a bullish close.
    Returns 1.0 on signal bars, 0.0 otherwise.
    """
    op = pd.Series(open_arr)
    hi = pd.Series(high)
    lo = pd.Series(low)
    cl = pd.Series(close)
    atr = pd.Series(atr_arr)

    signal = pd.Series(0.0, index=cl.index)

    for i in range(max_age + 2, len(cl)):
        # Current bar must be bullish (close > open)
        if cl.iloc[i] <= op.iloc[i]:
            continue

        cur_atr = atr.iloc[i]
        if cur_atr != cur_atr or cur_atr <= 0:
            continue

        # Look for unfilled imbalance zones in the recent past
        for lookback in range(3, max_age + 2):
            mid_idx = i - lookback  # The impulse candle
            bar0_idx = mid_idx - 1  # Bar before impulse
            bar2_idx = mid_idx + 1  # Bar after impulse

            if bar0_idx < 0 or bar2_idx >= len(cl):
                continue

            # Middle bar must be bullish
            if cl.iloc[mid_idx] <= op.iloc[mid_idx]:
                continue

            # Middle bar must be a meaningful move (body > 0.4x ATR)
            mid_body = cl.iloc[mid_idx] - op.iloc[mid_idx]
            mid_atr = atr.iloc[mid_idx]
            if mid_atr != mid_atr or mid_atr <= 0:
                continue
            if mid_body < 0.4 * mid_atr:
                continue

            # Imbalance zone boundaries
            zone_bottom = hi.iloc[bar0_idx]
            zone_top = lo.iloc[bar2_idx]

            mid_range = hi.iloc[mid_idx] - lo.iloc[mid_idx]
            if mid_range <= 0:
                continue

            overlap = zone_bottom - zone_top
            if overlap > 0.6 * mid_range:
                continue  # Too much overlap

            # Effective zone
            if overlap > 0:
                eff_top = zone_bottom
                eff_bottom = zone_top
            else:
                eff_top = zone_top
                eff_bottom = zone_bottom

            zone_size = eff_top - eff_bottom
            if zone_size < 0.002 * cl.iloc[i]:
                continue

            # Check if zone has been filled (low penetrated midpoint of zone)
            zone_mid = (eff_top + eff_bottom) / 2
            already_filled = False
            for check in range(bar2_idx + 1, i):
                if lo.iloc[check] <= zone_mid:
                    already_filled = True
                    break

            if already_filled:
                continue

            # Current bar enters the zone (low dips into it, close above bottom)
            if lo.iloc[i] <= eff_top and cl.iloc[i] > eff_bottom:
                signal.iloc[i] = 1.0
                break

    return signal


class FVGRangeFill(Strategy):
    # --- TUNABLE PARAMETERS ---
    ADX_CEILING = 30
    RSI_QUALITY = 45          # RSI must be < this (not already overbought)
    VOL_MULT = 1.2            # Volume confirmation
    VOL_PERIOD = 20
    ATR_STOP_MULT = 3.5       # Initial stop distance
    MAX_UNITS = 3
    MAX_HOLD = 200
    RISK_PCT = 0.01           # 1% risk per unit
    FVG_MAX_AGE = 25          # Max bars to look back for imbalances

    # Signal exits
    RSI_EXIT_HIGH = 65        # RSI overbought exit (proven in S1)
    ADX_EXIT = 35             # Trend starting exit

    def init(self):
        # Core indicators
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(calc_rsi, self.data.Close, 14)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(self.VOL_PERIOD).mean(), self.data.Volume)

        # Imbalance signal detector (needs ATR for body threshold)
        self.fvg_signal = self.I(detect_imbalance_fill, self.data.Open, self.data.High,
                                  self.data.Low, self.data.Close,
                                  calc_atr(self.data.High, self.data.Low, self.data.Close, 14),
                                  self.FVG_MAX_AGE)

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

        # NaN guard
        if sma200 != sma200 or ema50 != ema50 or adx != adx or rsi != rsi:
            return

        # --- POSITION MANAGEMENT ---
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            # --- SIGNAL EXITS ---
            signal_exit = False
            exit_reason = ""

            # Exit 1: SMA200 break
            if close < sma200:
                signal_exit = True
                exit_reason = "SMA200 break"

            # Exit 2: ADX breakout
            elif adx > self.ADX_EXIT:
                signal_exit = True
                exit_reason = "ADX breakout"

            # Exit 3: RSI overbought (profit taking - proven in S1)
            elif rsi > self.RSI_EXIT_HIGH:
                signal_exit = True
                exit_reason = "RSI overbought"

            # Exit 4: EMA50 lost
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

                # Adaptive trail (wider for sideways)
                if risk_multiples >= 4.0:
                    trail_mult = 2.5
                elif risk_multiples >= 2.0:
                    trail_mult = 3.0
                else:
                    trail_mult = 3.5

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

            # SIGNAL: FVG fill detected
            fvg_fill = self.fvg_signal[-1] > 0

            # CONFIRM 1: RSI not overbought
            rsi_ok = rsi < self.RSI_QUALITY

            # CONFIRM 2: Volume above average
            vol_avg = self.vol_avg[-1]
            if vol_avg is None or vol_avg != vol_avg or vol_avg <= 0:
                return
            volume_ok = self.data.Volume[-1] > self.VOL_MULT * vol_avg

            if bear_guard and sideways_gate and fvg_fill and rsi_ok and volume_ok:
                entry_price = close
                stop_dist = self.ATR_STOP_MULT * atr
                raw_size = self.RISK_PCT / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))

                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}, RSI={rsi:.1f}, ADX={adx:.1f}")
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
    print(f"MULTI-DATA BACKTEST - FVGRangeFill - Testing on {len(csv_files)} 1h sources")
    print(f"{'='*80}")

    results = []
    for csv_file in csv_files:
        try:
            data = pd.read_csv(os.path.join(data_dir, csv_file))
            data['datetime'] = pd.to_datetime(data['datetime'])
            data = data.set_index('datetime')
            data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

            bt = Backtest(data, FVGRangeFill, cash=1_000_000, commission=0.001)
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
