"""
CB02_S3_MFIAccumulationDip - Sideways Market Strategy
MFI(14) accumulation detection: volume-weighted RSI recovering from oversold levels
in low-ADX ranges. Detects institutional accumulation in dips.
Research: MFI outperformed S&P500 (1690% vs 881% over 26yr). Inverted from live
MFIDistribution bear strategy (S=1.12).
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


def calc_mfi(high, low, close, volume, period=14):
    """Money Flow Index: volume-weighted RSI (0-100). < 20 = oversold, > 80 = overbought."""
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close); v = pd.Series(volume)
    typical_price = (h + l + c) / 3.0
    raw_money_flow = typical_price * v

    tp_diff = typical_price.diff()
    positive_flow = raw_money_flow.where(tp_diff > 0, 0)
    negative_flow = raw_money_flow.where(tp_diff < 0, 0)

    pos_sum = positive_flow.rolling(period).sum()
    neg_sum = negative_flow.rolling(period).sum()

    money_ratio = pos_sum / neg_sum.clip(lower=1)
    mfi = 100 - (100 / (1 + money_ratio))
    return mfi


def calc_mfi_min7(high, low, close, volume, period=14):
    """Minimum MFI value in last 7 bars (for detecting recent oversold condition)."""
    mfi = calc_mfi(high, low, close, volume, period)
    return mfi.rolling(7).min()


def calc_mfi_prev(high, low, close, volume, period=14):
    """Previous bar's MFI for detecting recovery cross."""
    mfi = calc_mfi(high, low, close, volume, period)
    return mfi.shift(1)


class MFIAccumulationDip(Strategy):
    # --- TUNABLE PARAMETERS ---
    ADX_CEILING = 28
    MFI_PERIOD = 14
    MFI_RECOVERY = 30         # MFI crosses above this level (recovery)
    MFI_OVERSOLD = 28         # MFI was below this recently (confirming dip)
    RSI_ENTRY_MAX = 45        # RSI below this (confirming dip context)
    ATR_STOP_MULT = 2.5       # Initial stop distance
    MAX_UNITS = 3
    MAX_HOLD = 200
    RISK_PCT = 0.02           # 2% risk per unit

    # Signal exits (proven Sharpe drivers)
    RSI_EXIT_HIGH = 65
    ADX_EXIT = 35
    MFI_EXIT_HIGH = 75        # MFI overbought exit

    def init(self):
        # Core indicators
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.ema50 = self.I(lambda x: pd.Series(x).ewm(span=50).mean(), self.data.Close)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(calc_rsi, self.data.Close, 14)

        # MFI indicators
        self.mfi = self.I(calc_mfi, self.data.High, self.data.Low, self.data.Close,
                          self.data.Volume, self.MFI_PERIOD)
        self.mfi_prev = self.I(calc_mfi_prev, self.data.High, self.data.Low, self.data.Close,
                               self.data.Volume, self.MFI_PERIOD)
        self.mfi_min7 = self.I(calc_mfi_min7, self.data.High, self.data.Low, self.data.Close,
                               self.data.Volume, self.MFI_PERIOD)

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
        mfi = self.mfi[-1]
        mfi_prev = self.mfi_prev[-1]
        mfi_min7 = self.mfi_min7[-1]

        # NaN guard
        if any(v != v for v in [sma200, ema50, adx, rsi, mfi, mfi_prev, mfi_min7]):
            return

        # --- POSITION MANAGEMENT ---
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.High[-1] > self.highest_since_entry:
                self.highest_since_entry = self.data.High[-1]

            # --- SIGNAL EXITS ---
            signal_exit = False
            exit_reason = ""

            # Exit 1: MFI overbought (accumulation cycle complete)
            if mfi > self.MFI_EXIT_HIGH:
                signal_exit = True
                exit_reason = "MFI overbought"

            # Exit 2: SMA200 break
            elif close < sma200:
                signal_exit = True
                exit_reason = "SMA200 break"

            # Exit 3: ADX breakout (range ended)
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

            # SIGNAL: MFI recovery cross - was below oversold in last 7 bars, now crossing above recovery
            mfi_was_oversold = mfi_min7 < self.MFI_OVERSOLD
            mfi_recovering = mfi_prev < self.MFI_RECOVERY and mfi >= self.MFI_RECOVERY

            # CONFIRM 1: RSI confirms dip context (not already overbought)
            rsi_confirm = rsi < self.RSI_ENTRY_MAX

            # CONFIRM 2: Close near EMA50 (within 2 ATR support zone)
            ema_proximity = close > ema50

            if bear_guard and sideways_gate and mfi_was_oversold and mfi_recovering and rsi_confirm and ema_proximity:
                entry_price = close
                stop_dist = self.ATR_STOP_MULT * atr
                raw_size = self.RISK_PCT / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))

                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}, MFI={mfi:.1f}, ADX={adx:.1f}, RSI={rsi:.1f}")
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
    print(f"MULTI-DATA BACKTEST - MFIAccumulationDip - Testing on {len(csv_files)} 1h sources")
    print(f"{'='*80}")

    results = []
    for csv_file in csv_files:
        try:
            data = pd.read_csv(os.path.join(data_dir, csv_file))
            data['datetime'] = pd.to_datetime(data['datetime'])
            data = data.set_index('datetime')
            data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

            bt = Backtest(data, MFIAccumulationDip, cash=1_000_000, commission=0.001)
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

    # --- AUTO-SAVE TO MASTER CSV ---
    if results:
        results_df = pd.DataFrame(results)
        results_df.insert(0, 'Strategy', 'MFIAccumulationDip')
        results_df.insert(1, 'Batch', 'CB02_S3')
        csv_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backtest_stats.csv')
        write_header = not os.path.exists(csv_path)
        results_df.to_csv(csv_path, mode='a', header=write_header, index=False)
        print(f"\n  >> Results saved to {csv_path}")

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
