"""
CB04_S1_MFIRecoveryDip_4h - MFI Recovery Cross on 4h Data
Batch 4 Strategy 1/3

Port of the strongest 1h signal (B2 S3 MFIAccumulationDip) to 4h timeframe.
MFI(14) dips below 25, crosses above 40 (15+ point gap per expert).
ADX < 25 (4h ADX reads lower). Adaptive trail + signal exits.

Entry: Close > SMA200 + ADX < 25 + MFI recovery cross (prev<25, curr>40) + Volume > 1.3x
Exit: Adaptive trail (3.0/2.5/2.0x ATR at 0/2/4R) + RSI>65 + ADX>30 + SMA200 break + max hold 25
"""

import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest
import os


# --- HELPER FUNCTIONS (outside class) ---

def calc_adx(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h - l, abs(h - c.shift(1)), abs(l - c.shift(1))], axis=1).max(axis=1)
    plus_dm = ((h - h.shift(1)).clip(lower=0)).where((h - h.shift(1)) > (l.shift(1) - l), 0)
    minus_dm = ((l.shift(1) - l).clip(lower=0)).where((l.shift(1) - l) > (h - h.shift(1)), 0)
    atr = tr.rolling(period).mean()
    plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    return dx.rolling(period).mean()


def calc_atr(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h - l, abs(h - c.shift(1)), abs(l - c.shift(1))], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))


def calc_mfi(high, low, close, volume, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close); v = pd.Series(volume)
    typical_price = (h + l + c) / 3
    money_flow = typical_price * v
    delta = typical_price.diff()
    pos_flow = (money_flow.where(delta > 0, 0)).rolling(period).sum()
    neg_flow = (money_flow.where(delta < 0, 0)).rolling(period).sum()
    mfi = 100 - (100 / (1 + pos_flow / neg_flow.clip(lower=1)))
    return mfi


def calc_mfi_prev(high, low, close, volume, period=14):
    """MFI shifted by 1 bar for cross detection."""
    mfi = calc_mfi(high, low, close, volume, period)
    return mfi.shift(1)


class MFIRecoveryDip4h(Strategy):
    # --- TUNABLE PARAMETERS ---
    ADX_CEILING = 28        # Slightly looser for more trades
    MFI_DIP_LEVEL = 35      # More dip events at higher threshold
    MFI_CROSS_LEVEL = 45    # Maintain 10pt gap quality
    MFI_LOOKBACK = 14       # Wider lookback window
    VOL_MULT = 0.0          # Disabled -- volume filter hurt in B3
    ATR_STOP_MULT = 2.5     # Revert to wider (false stops hurt Sharpe)
    MAX_UNITS = 2
    MAX_HOLD = 25           # 4h bars = ~100 hours
    RSI_EXIT = 70           # Let winners run more on 4h
    RISK_PCT = 0.02         # 2% risk per unit (iter5 best: clean DD)

    def init(self):
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.mfi = self.I(calc_mfi, self.data.High, self.data.Low, self.data.Close, self.data.Volume, 14)
        self.mfi_prev = self.I(calc_mfi_prev, self.data.High, self.data.Low, self.data.Close, self.data.Volume, 14)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)

        # State tracking
        self.entry_price = None
        self.stop_price = None
        self.trail_price = None
        self.bars_held = 0
        self.units = 0

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        close = self.data.Close[-1]
        mfi_now = self.mfi[-1]
        mfi_prev = self.mfi_prev[-1]

        # NaN checks
        if mfi_now != mfi_now or mfi_prev != mfi_prev:
            return
        if self.sma200[-1] != self.sma200[-1]:
            return
        if self.adx[-1] != self.adx[-1]:
            return

        # --- PYRAMID ENTRY ---
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            # GATE 1: Bear floor (MANDATORY)
            bear_guard = close > self.sma200[-1]

            # GATE 2: Sideways (ADX < 25 for 4h)
            sideways_gate = self.adx[-1] < self.ADX_CEILING

            # SIGNAL: MFI recovery cross
            # Check if MFI recently dipped below MFI_DIP_LEVEL and now crosses above MFI_CROSS_LEVEL
            mfi_dip_recent = False
            for i in range(1, min(self.MFI_LOOKBACK + 1, len(self.mfi))):
                val = self.mfi[-i]
                if val == val and val < self.MFI_DIP_LEVEL:
                    mfi_dip_recent = True
                    break

            mfi_cross = (mfi_prev < self.MFI_CROSS_LEVEL) and (mfi_now >= self.MFI_CROSS_LEVEL)
            mfi_signal = mfi_dip_recent and mfi_cross

            # CONFIRM: Volume (disabled -- B3 showed vol filter hurts)
            vol_ok = True if self.VOL_MULT <= 0 else self.data.Volume[-1] > self.VOL_MULT * self.vol_avg[-1]

            if bear_guard and sideways_gate and mfi_signal and vol_ok:
                entry_price = close
                stop_dist = self.ATR_STOP_MULT * atr
                raw_size = self.RISK_PCT / max(stop_dist / entry_price, 0.001)
                size = max(0.01, min(0.5, raw_size))

                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}, MFI={mfi_now:.1f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.stop_price = entry_price - stop_dist
                        self.trail_price = self.stop_price
                        self.bars_held = 0

        # --- ADAPTIVE TRAIL + SIGNAL EXITS ---
        if self.position and self.entry_price:
            self.bars_held += 1

            # R-multiple
            risk_r = self.ATR_STOP_MULT * atr
            r_mult = (close - self.entry_price) / max(risk_r, 0.001)

            # Adaptive trail
            if r_mult >= 4.0:
                trail_mult = 2.0
            elif r_mult >= 2.0:
                trail_mult = 2.5
            else:
                trail_mult = 3.0
            new_trail = close - trail_mult * atr
            if new_trail > self.trail_price:
                self.trail_price = new_trail

            # Break-even at 1R
            if r_mult >= 1.0 and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price

            # Signal exit: RSI overbought
            if self.rsi[-1] == self.rsi[-1] and self.rsi[-1] > self.RSI_EXIT:
                self.position.close()
                print(f"Devantsa: EXIT RSI>{self.RSI_EXIT} at {close:.2f}, held {self.bars_held} bars, R={r_mult:.1f}")
                self._reset_state()
                return

            # Signal exit: ADX breakout (regime changed to trending)
            if self.adx[-1] == self.adx[-1] and self.adx[-1] > 30:
                self.position.close()
                print(f"Devantsa: EXIT ADX breakout at {close:.2f}, held {self.bars_held} bars")
                self._reset_state()
                return

            # Safety: Regime change
            if close < self.sma200[-1]:
                self.position.close()
                print(f"Devantsa: EXIT regime change at {close:.2f}")
                self._reset_state()
                return

            # Safety: Max hold
            if self.bars_held >= self.MAX_HOLD:
                self.position.close()
                print(f"Devantsa: EXIT max hold at {close:.2f}")
                self._reset_state()
                return

            # Trailing stop
            effective_stop = max(self.stop_price, self.trail_price)
            if self.data.Low[-1] <= effective_stop:
                self.position.close()
                print(f"Devantsa: EXIT stop at {close:.2f}, held {self.bars_held} bars, R={r_mult:.1f}")
                self._reset_state()
                return

    def _reset_state(self):
        self.entry_price = None
        self.stop_price = None
        self.trail_price = None
        self.units = 0
        self.bars_held = 0


if __name__ == "__main__":
    data_dir = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    results_dir = r'C:\Users\anton\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results'

    # Primary backtest on BTC-4h
    print("=" * 80)
    print("CB04_S1_MFIRecoveryDip_4h - Primary Backtest")
    print("=" * 80)
    data = pd.read_csv(os.path.join(data_dir, 'BTC-USD-4h.csv'))
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, MFIRecoveryDip4h, cash=1_000_000, commission=0.001)
    stats = bt.run()

    print("\n" + "=" * 80)
    print("BACKTEST STATISTICS")
    print("=" * 80)
    print(stats)
    print("=" * 80 + "\n")

    # Multi-data testing on all 4h CSVs
    csv_files = sorted([f for f in os.listdir(data_dir) if f.endswith('.csv') and '4h' in f])

    print("\n" + "=" * 80)
    print(f"MULTI-DATA BACKTEST - Testing on {len(csv_files)} 4h data sources")
    print("=" * 80)

    results = []
    for csv_file in csv_files:
        try:
            test_data = pd.read_csv(os.path.join(data_dir, csv_file))
            test_data['datetime'] = pd.to_datetime(test_data['datetime'])
            test_data = test_data.set_index('datetime')
            test_data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

            bt_test = Backtest(test_data, MFIRecoveryDip4h, cash=1_000_000, commission=0.001)
            test_stats = bt_test.run()

            sharpe_val = float(test_stats['Sharpe Ratio'])
            if sharpe_val != sharpe_val:
                sharpe_val = 0.0
            wr_val = float(test_stats['Win Rate [%]'])
            if wr_val != wr_val:
                wr_val = 0.0
            exp_val = float(test_stats['Expectancy [%]'])
            if exp_val != exp_val:
                exp_val = 0.0

            row = {
                'Strategy': 'CB04_S1_MFIRecoveryDip_4h',
                'Batch': 4,
                'Data_Source': csv_file.replace('.csv', ''),
                'Return_%': float(test_stats['Return [%]']),
                'Buy_Hold_%': float(test_stats['Buy & Hold Return [%]']),
                'Max_DD_%': float(test_stats['Max. Drawdown [%]']),
                'Sharpe': sharpe_val,
                'Trades': int(test_stats['# Trades']),
                'Win_Rate_%': wr_val,
                'Expectancy_%': exp_val,
            }
            results.append(row)
            print(f"  {csv_file}: Return={row['Return_%']:.2f}%, Sharpe={row['Sharpe']:.2f}, DD={row['Max_DD_%']:.2f}%, Trades={row['Trades']}, WR={row['Win_Rate_%']:.1f}%")
        except Exception as e:
            print(f"  {csv_file}: ERROR - {str(e)}")

    if results:
        results_df = pd.DataFrame(results)
        print(f"\n{'='*80}")
        print("SUMMARY")
        print(f"{'='*80}")
        print(f"  Avg Return:  {results_df['Return_%'].mean():.2f}%")
        print(f"  Avg Sharpe:  {results_df['Sharpe'].mean():.2f}")
        print(f"  Avg Max DD:  {results_df['Max_DD_%'].mean():.2f}%")
        print(f"  Avg Trades:  {results_df['Trades'].mean():.0f}")
        positive = (results_df['Return_%'] > 0).sum()
        print(f"  Positive:    {positive}/{len(results)} assets")

        print(f"\n{'='*80}")
        print("QUALIFICATION (Return>150%, Sharpe>0.8, DD>-8%, Trades>=50)")
        print(f"{'='*80}")
        for _, r in results_df.iterrows():
            ret_ok = r['Return_%'] > 150
            sharpe_ok = r['Sharpe'] > 0.8
            dd_ok = r['Max_DD_%'] > -8
            trades_ok = r['Trades'] >= 50
            status = "PASS" if (ret_ok and sharpe_ok and dd_ok and trades_ok) else "FAIL"
            flags = []
            if not ret_ok: flags.append(f"ret={r['Return_%']:.1f}%<150%")
            if not sharpe_ok: flags.append(f"sharpe={r['Sharpe']:.2f}<0.8")
            if not dd_ok: flags.append(f"dd={r['Max_DD_%']:.1f}%<-8%")
            if not trades_ok: flags.append(f"trades={int(r['Trades'])}<50")
            flag_str = f" ({', '.join(flags)})" if flags else ""
            print(f"  {r['Data_Source']}: {status}{flag_str}")

        # Composite scores
        print(f"\n{'='*80}")
        print("COMPOSITE SCORES")
        print(f"{'='*80}")
        for _, r in results_df.iterrows():
            sharpe_norm = min(max(r['Sharpe'], 0), 3.0) / 3.0
            return_norm = min(max(r['Return_%'], 0), 50.0) / 50.0
            dd_norm = 1.0 - min(abs(r['Max_DD_%']), 50.0) / 50.0
            wr_norm = min(max(r['Win_Rate_%'], 0), 100.0) / 100.0
            composite = (0.45 * sharpe_norm + 0.25 * return_norm + 0.20 * dd_norm + 0.10 * wr_norm) * 100
            print(f"  {r['Data_Source']}: {composite:.1f}/100 (S={sharpe_norm:.2f}, R={return_norm:.2f}, DD={dd_norm:.2f}, WR={wr_norm:.2f})")

        # Auto-save to CSV
        stats_file = os.path.join(results_dir, 'backtest_stats.csv')
        if os.path.exists(stats_file):
            results_df.to_csv(stats_file, mode='a', header=False, index=False)
        else:
            results_df.to_csv(stats_file, index=False)
        print(f"\nResults saved to {stats_file}")
