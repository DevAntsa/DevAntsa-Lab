"""
CB05_S2_TSIRecoveryMFI - Inverted WorseningMomentum (SOL-4h S=1.13, DD=-4.7%)
Batch 5 Strategy 2/3

Bear original: TSI(25,13) < -5 AND declining (TSI[-1] < TSI[-3]) + Close < 10-bar low + Vol>2x
Sideways LONG inversion: TSI improving from negative territory + MFI > 50 confirmation

Entry: Close > SMA200 + ADX < 28 + TSI improving (was < -5 recently, now rising) + MFI > 50
Exit: Adaptive trail (3.0/2.5/2.0x ATR at 0/2/4R) + RSI>70 + SMA200 break + max hold 25
"""

import pandas as pd
import numpy as np
from backtesting import Strategy, Backtest
import os


# --- HELPER FUNCTIONS ---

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


def calc_tsi(close, r=25, s=13):
    """TSI: Double-smoothed price change ratio. From live WorseningMomentum (SOL-4h S=1.13).
    Range: -100 to +100. Below -5 = bearish momentum."""
    c = pd.Series(close)
    pc = c.diff()
    smoothed_pc = pc.ewm(span=r).mean().ewm(span=s).mean()
    smoothed_abs_pc = pc.abs().ewm(span=r).mean().ewm(span=s).mean()
    return 100 * (smoothed_pc / smoothed_abs_pc.clip(lower=0.0001))


def calc_mfi(high, low, close, volume, period=14):
    """Money Flow Index: volume-weighted RSI."""
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close); v = pd.Series(volume)
    typical_price = (h + l + c) / 3
    money_flow = typical_price * v
    delta = typical_price.diff()
    pos_flow = (money_flow.where(delta > 0, 0)).rolling(period).sum()
    neg_flow = (money_flow.where(delta < 0, 0)).rolling(period).sum()
    mfi = 100 - (100 / (1 + pos_flow / neg_flow.clip(lower=1)))
    return mfi


class TSIRecoveryMFI(Strategy):
    # --- TUNABLE PARAMETERS ---
    ADX_CEILING = 28        # Proven on 4h (B4)
    TSI_THRESH = -5         # Exact match: live WorseningMomentum tsi_thresh
    TSI_LOOKBACK = 10       # How far back to check if TSI was below threshold
    MFI_CONFIRM = 50        # MFI > 50 = positive money flow
    ATR_STOP_MULT = 2.0     # Tighter stop for more controlled risk
    MAX_UNITS = 2
    MAX_HOLD = 25           # 4h bars
    RSI_EXIT = 70           # THE Sharpe driver on 4h
    RISK_PCT = 0.01         # 1% risk per unit (minimize DD)
    # Flat trail (matching live WorseningMomentum):
    TRAIL_FLAT_MULT = 2.0   # After 1R, flat trail at 2.0x ATR below peak (tighter lock)

    def init(self):
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.tsi = self.I(calc_tsi, self.data.Close, 25, 13)
        self.mfi = self.I(calc_mfi, self.data.High, self.data.Low, self.data.Close, self.data.Volume, 14)

        # State tracking
        self.entry_price = None
        self.stop_price = None
        self.trail_price = None
        self.initial_stop_dist = None
        self.bars_held = 0
        self.units = 0

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        close = self.data.Close[-1]
        tsi_now = self.tsi[-1]
        mfi_now = self.mfi[-1]

        # NaN checks
        if any(v != v for v in [self.sma200[-1], self.adx[-1], tsi_now, mfi_now]):
            return

        # Need TSI from 2 bars ago for improving check (matching live: TSI[-1] < TSI[-3])
        if len(self.tsi) < 4:
            return
        tsi_2ago = self.tsi[-3]  # 2 bars ago (matching live df.iloc[-3])
        if tsi_2ago != tsi_2ago:
            return

        # --- PYRAMID ENTRY ---
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            # GATE 1: Bear floor (MANDATORY)
            bear_guard = close > self.sma200[-1]

            # GATE 2: Sideways (ADX < 28)
            sideways_gate = self.adx[-1] < self.ADX_CEILING

            # SIGNAL: TSI improving from negative territory (INVERTED from bear)
            # Bear: TSI < -5 AND TSI[-1] < TSI[-3] (declining)
            # Long: TSI was < -5 recently AND TSI[-1] > TSI[-3] (improving)
            tsi_was_negative = False
            for i in range(1, min(self.TSI_LOOKBACK + 1, len(self.tsi))):
                val = self.tsi[-i]
                if val == val and val < self.TSI_THRESH:
                    tsi_was_negative = True
                    break
            tsi_improving = tsi_now > tsi_2ago  # Inverted: improving not declining
            tsi_signal = tsi_was_negative and tsi_improving

            # CONFIRM: MFI > 50 (positive money flow)
            mfi_ok = mfi_now > self.MFI_CONFIRM

            if bear_guard and sideways_gate and tsi_signal and mfi_ok:
                entry_price = close
                stop_dist = self.ATR_STOP_MULT * atr
                raw_size = self.RISK_PCT / max(stop_dist / entry_price, 0.001)
                size = max(0.01, min(0.5, raw_size))

                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}, TSI={tsi_now:.1f}, MFI={mfi_now:.1f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.stop_price = entry_price - stop_dist
                        self.initial_stop_dist = stop_dist
                        self.trail_price = self.stop_price
                        self.bars_held = 0

        # --- ADAPTIVE TRAIL + SIGNAL EXITS ---
        if self.position and self.entry_price:
            self.bars_held += 1

            # R-multiple
            risk_r = self.initial_stop_dist if self.initial_stop_dist else self.ATR_STOP_MULT * atr
            r_mult = (close - self.entry_price) / max(risk_r, 0.001)

            # Flat trail after 1R (matching live WorseningMomentum)
            if r_mult >= 1.0:
                new_trail = close - self.TRAIL_FLAT_MULT * atr
                if new_trail > self.trail_price:
                    self.trail_price = new_trail

            # Break-even at 1R
            if r_mult >= 1.0 and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price

            # Signal exit: RSI overbought
            rsi_val = self.rsi[-1]
            if rsi_val == rsi_val and rsi_val > self.RSI_EXIT:
                self.position.close()
                print(f"Devantsa: EXIT RSI>{self.RSI_EXIT} at {close:.2f}, held {self.bars_held} bars, R={r_mult:.1f}")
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
        self.initial_stop_dist = None
        self.units = 0
        self.bars_held = 0


if __name__ == "__main__":
    data_dir = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    results_dir = r'C:\Users\anton\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results'

    print("=" * 80)
    print("CB05_S2_TSIRecoveryMFI - Primary Backtest")
    print("=" * 80)
    data = pd.read_csv(os.path.join(data_dir, 'BTC-USD-4h.csv'))
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, TSIRecoveryMFI, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, TSIRecoveryMFI, cash=1_000_000, commission=0.001)
            test_stats = bt_test.run()

            sharpe_val = float(test_stats['Sharpe Ratio'])
            if sharpe_val != sharpe_val: sharpe_val = 0.0
            wr_val = float(test_stats['Win Rate [%]'])
            if wr_val != wr_val: wr_val = 0.0
            exp_val = float(test_stats['Expectancy [%]'])
            if exp_val != exp_val: exp_val = 0.0

            row = {
                'Strategy': 'CB05_S2_TSIRecoveryMFI',
                'Batch': 5,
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
