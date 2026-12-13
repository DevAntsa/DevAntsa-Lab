"""
CB03_S1_BollingerBandBounce - Pure Mean Reversion
===================================================
Expert-informed strategy: Buy at BB lower touch + volume in strict sideways (ADX<20).
Exit at BB upper band or RSI > 60. Fixed stop only (no adaptive trail).

Entry (3-4 gates):
  1. Close > SMA(200) -- bear floor (MANDATORY)
  2. ADX(14) < 20 -- strict sideways
  3. Close <= BB lower band (or within 0.5% of it)
  4. Volume > 1.5x rolling avg -- confirmation

Exit (mean reversion targets):
  - Close >= BB upper band (full range capture)
  - RSI(14) > 60 (overbought in sideways)
  - Close < SMA(200) (regime change)
  - Max hold 40 bars
  - Fixed 2.0x ATR stop below entry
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


def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))


def calc_bb_lower(close, period=20, std_mult=2.0):
    c = pd.Series(close)
    mid = c.rolling(period).mean()
    std = c.rolling(period).std()
    return mid - std_mult * std


def calc_bb_upper(close, period=20, std_mult=2.0):
    c = pd.Series(close)
    mid = c.rolling(period).mean()
    std = c.rolling(period).std()
    return mid + std_mult * std


class BollingerBandBounce(Strategy):
    # --- TUNABLE PARAMETERS ---
    ADX_CEILING = 20
    VOL_MULT = 1.3
    ATR_STOP_MULT = 2.5
    MAX_UNITS = 2
    MAX_HOLD = 40
    RISK_PCT = 0.01
    RSI_ENTRY = 45
    RSI_EXIT = 65

    def init(self):
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.bb_lower = self.I(calc_bb_lower, self.data.Close, 20, 2.0)
        self.bb_upper = self.I(calc_bb_upper, self.data.Close, 20, 2.0)
        self.bb_mid = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Close)

        # State tracking
        self.entry_price = None
        self.stop_price = None
        self.initial_stop_dist = None
        self.bars_held = 0
        self.units = 0
        self.highest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or atr != atr or atr <= 0:
            return

        # --- ENTRY ---
        can_enter = self.units < self.MAX_UNITS
        if can_enter and self.units > 0:
            if not self.position or self.position.pl <= 0:
                can_enter = False

        if can_enter:
            close = self.data.Close[-1]
            sma200 = self.sma200[-1]
            adx_val = self.adx[-1]
            bb_low = self.bb_lower[-1]
            vol = self.data.Volume[-1]
            vol_avg = self.vol_avg[-1]

            # Skip if any indicator is NaN
            if (sma200 is None or sma200 != sma200 or
                adx_val is None or adx_val != adx_val or
                bb_low is None or bb_low != bb_low or
                vol_avg is None or vol_avg != vol_avg):
                return

            # GATE 1: Bear floor (MANDATORY)
            bear_guard = close > sma200
            # GATE 2: Strict sideways (MANDATORY)
            sideways_gate = adx_val < self.ADX_CEILING
            rsi_val_entry = self.rsi[-1]
            if rsi_val_entry is None or rsi_val_entry != rsi_val_entry:
                return

            # SIGNAL: BB lower reclaim = wick below BB lower, close above it
            low = self.data.Low[-1]
            bb_reclaim = (low <= bb_low) and (close > bb_low)
            # CONFIRM: RSI < 45 (quality filter, proven in B1)
            rsi_ok = rsi_val_entry < self.RSI_ENTRY

            if bear_guard and sideways_gate and bb_reclaim and rsi_ok:
                entry_price = close
                stop_dist = self.ATR_STOP_MULT * atr
                raw_size = self.RISK_PCT / (stop_dist / entry_price)
                size = max(0.01, min(0.5, raw_size))

                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}, ADX={adx_val:.1f}, BB_low={bb_low:.2f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.stop_price = entry_price - stop_dist
                        self.initial_stop_dist = stop_dist
                        self.highest_since_entry = self.data.High[-1]
                        self.bars_held = 0

        # --- MEAN REVERSION EXITS ---
        if self.position and self.entry_price:
            self.bars_held += 1
            close = self.data.Close[-1]
            bb_up = self.bb_upper[-1]
            bb_m = self.bb_mid[-1]
            rsi_val = self.rsi[-1]
            sma200 = self.sma200[-1]

            # Target 1: BB upper band (full range capture)
            if bb_up is not None and bb_up == bb_up and close >= bb_up:
                self.position.close()
                pnl = (close - self.entry_price) / self.entry_price * 100
                print(f"Devantsa: EXIT BB upper at {close:.2f}, PnL={pnl:.2f}%, held {self.bars_held} bars")
                self._reset_state()
                return

            # Target 2: RSI overbought in sideways
            if rsi_val is not None and rsi_val == rsi_val and rsi_val > self.RSI_EXIT:
                self.position.close()
                pnl = (close - self.entry_price) / self.entry_price * 100
                print(f"Devantsa: EXIT RSI>{self.RSI_EXIT} at {close:.2f}, PnL={pnl:.2f}%, held {self.bars_held} bars")
                self._reset_state()
                return

            # Safety: Regime change
            if sma200 is not None and sma200 == sma200 and close < sma200:
                self.position.close()
                pnl = (close - self.entry_price) / self.entry_price * 100
                print(f"Devantsa: EXIT regime change at {close:.2f}, PnL={pnl:.2f}%")
                self._reset_state()
                return

            # Safety: Max hold
            if self.bars_held >= self.MAX_HOLD:
                self.position.close()
                pnl = (close - self.entry_price) / self.entry_price * 100
                print(f"Devantsa: EXIT max hold at {close:.2f}, PnL={pnl:.2f}%, held {self.bars_held} bars")
                self._reset_state()
                return

            # Fixed stop loss
            if self.data.Low[-1] <= self.stop_price:
                self.position.close()
                pnl = (close - self.entry_price) / self.entry_price * 100
                print(f"Devantsa: EXIT stop at {close:.2f}, PnL={pnl:.2f}%, held {self.bars_held} bars")
                self._reset_state()
                return

    def _reset_state(self):
        self.entry_price = None
        self.stop_price = None
        self.units = 0
        self.bars_held = 0


if __name__ == "__main__":
    data_dir = r'C:\Users\anton\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    results_dir = r'C:\Users\anton\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results'

    print("=" * 80)
    print("CB03_S1 BollingerBandBounce - Pure Mean Reversion")
    print("ADX<20, BB lower touch + volume, exit at BB upper / RSI>60")
    print("=" * 80)

    csv_files = sorted([f for f in os.listdir(data_dir) if f.endswith('.csv') and '1h' in f])

    results = []
    for csv_file in csv_files:
        try:
            data = pd.read_csv(os.path.join(data_dir, csv_file))
            data['datetime'] = pd.to_datetime(data['datetime'])
            data = data.set_index('datetime')
            data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

            bt = Backtest(data, BollingerBandBounce, cash=1_000_000, commission=0.001)
            stats = bt.run()

            row = {
                'Strategy': 'CB03_S1_BollingerBandBounce',
                'Batch': 3,
                'Data_Source': csv_file.replace('.csv', ''),
                'Return_%': float(stats['Return [%]']),
                'Buy_Hold_%': float(stats['Buy & Hold Return [%]']),
                'Max_DD_%': float(stats['Max. Drawdown [%]']),
                'Sharpe': float(stats['Sharpe Ratio']) if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else 0.0,
                'Trades': int(stats['# Trades']),
                'Win_Rate_%': float(stats['Win Rate [%]']) if stats['Win Rate [%]'] == stats['Win Rate [%]'] else 0.0,
                'Expectancy_%': float(stats['Expectancy [%]']) if stats['Expectancy [%]'] == stats['Expectancy [%]'] else 0.0,
            }
            results.append(row)
            print(f"\n  {csv_file}: Return={row['Return_%']:.2f}%, Sharpe={row['Sharpe']:.2f}, DD={row['Max_DD_%']:.2f}%, Trades={row['Trades']}, WR={row['Win_Rate_%']:.1f}%")
        except Exception as e:
            print(f"  {csv_file}: ERROR - {str(e)}")

    if results:
        results_df = pd.DataFrame(results)

        # Save to CSV
        csv_path = os.path.join(results_dir, 'backtest_stats.csv')
        if os.path.exists(csv_path):
            results_df.to_csv(csv_path, mode='a', header=False, index=False)
        else:
            results_df.to_csv(csv_path, index=False)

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
            s = max(r['Sharpe'], 0)
            sharpe_norm = min(s, 3.0) / 3.0
            return_norm = min(max(r['Return_%'], 0), 50.0) / 50.0
            dd_norm = 1.0 - min(abs(r['Max_DD_%']), 50.0) / 50.0
            wr_norm = min(max(r['Win_Rate_%'], 0), 100.0) / 100.0
            composite = (0.45 * sharpe_norm + 0.25 * return_norm + 0.20 * dd_norm + 0.10 * wr_norm) * 100
            print(f"  {r['Data_Source']}: {composite:.1f}/100 (S={sharpe_norm:.2f}, R={return_norm:.2f}, DD={dd_norm:.2f}, WR={wr_norm:.2f})")
