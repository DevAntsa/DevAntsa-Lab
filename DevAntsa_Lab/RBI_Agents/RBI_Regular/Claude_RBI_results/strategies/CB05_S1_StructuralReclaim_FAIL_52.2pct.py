"""
CB05_S1_StructuralReclaim - Inverted StructuralFade (ETH-4h S=1.46, DD=-1.2%)
Batch 5 Strategy 1/3

Bear original: RSI(17) fades below 50 (was >=50 within 2-3 bars) + Close < 18-bar low + Vol>2x
Sideways LONG inversion: RSI(17) recovers above 50 (was <50 within 2-3 bars) + Close > 18-bar HIGH + Vol>2x

Entry: Close > SMA200 + ADX < 28 + RSI(17) recovery fade + Close > 18-bar shifted high
Exit: Adaptive trail (1.5/1.8/2.0x ATR at 2.5R/0.8R/0R from live config) + RSI>70 + SMA200 break + max hold 25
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


def calc_atr(high, low, close, period=17):
    """ATR with period=17 matching live StructuralFade."""
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h - l, abs(h - c.shift(1)), abs(l - c.shift(1))], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def RSI(close, period=17):
    """RSI with period=17 matching live StructuralFade."""
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))


def calc_shifted_high(high, lookback=18):
    """Shifted N-bar high. Inverted from live bear's shifted_low_18."""
    h = pd.Series(high)
    return h.rolling(lookback).max().shift(1)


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


def calc_vol_avg(volume, period=24):
    """Volume average matching live StructuralFade vol_avg_24."""
    return pd.Series(volume).rolling(period).mean()


class StructuralReclaim(Strategy):
    # --- TUNABLE PARAMETERS (from live StructuralFade config) ---
    ADX_CEILING = 28        # Proven on 4h (B4)
    VOL_MULT = 2.0          # Exact match: live StructuralFade vol_mult
    ATR_STOP_MULT = 2.5     # Wider stop (B4 proven, larger 4h candles)
    MAX_UNITS = 2
    MAX_HOLD = 25           # 4h bars
    RSI_EXIT = 70           # THE Sharpe driver on 4h (B4 finding)
    RISK_PCT = 0.02         # 2% risk per unit (max safe)
    # Trail config from B4 proven (starts wider, tightens at high R):
    TRAIL_TIGHT_R = 4.0     # R-threshold for tight trail
    TRAIL_MID_R = 2.0       # R-threshold for mid trail
    TRAIL_TIGHT_MULT = 2.0  # ATR mult at tight
    TRAIL_MID_MULT = 2.5    # ATR mult at mid
    TRAIL_WIDE_MULT = 3.0   # ATR mult at wide (default)

    def init(self):
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 17)
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close)
        self.rsi17 = self.I(RSI, self.data.Close, 17)
        self.shifted_high_18 = self.I(calc_shifted_high, self.data.High, 18)
        self.vol_avg = self.I(calc_vol_avg, self.data.Volume, 24)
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

        # NaN checks
        if any(v != v for v in [self.sma200[-1], self.adx[-1], self.rsi17[-1],
                                 self.shifted_high_18[-1], self.vol_avg[-1]]):
            return

        # Need RSI from 2 and 3 bars ago for state detection
        if len(self.rsi17) < 4:
            return
        rsi_2ago = self.rsi17[-3]  # 2 bars ago (matching live: df.iloc[-3])
        rsi_3ago = self.rsi17[-4]  # 3 bars ago (matching live: df.iloc[-4])
        if rsi_2ago != rsi_2ago or rsi_3ago != rsi_3ago:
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

            # SIGNAL: RSI(17) recovery fade (INVERTED from bear -- exact match)
            # Bear: RSI < 50 AND (RSI[-3] >= 50 OR RSI[-4] >= 50)
            # Long: RSI > 50 AND (RSI[-3] < 50 OR RSI[-4] < 50)
            rsi_now = self.rsi17[-1]
            rsi_recovery = rsi_now > 50 and (rsi_2ago < 50 or rsi_3ago < 50)

            # CONFIRM: Close > shifted 18-bar high (structural breakout in range)
            structural_break = close > self.shifted_high_18[-1]

            # Volume conviction (same as live: > 2.0x avg)
            vol_ok = self.data.Volume[-1] > self.VOL_MULT * self.vol_avg[-1]

            if bear_guard and sideways_gate and rsi_recovery and structural_break and vol_ok:
                entry_price = close
                stop_dist = self.ATR_STOP_MULT * atr
                raw_size = self.RISK_PCT / max(stop_dist / entry_price, 0.001)
                size = max(0.01, min(0.5, raw_size))

                if 0 < size < 1:
                    self.buy(size=size)
                    self.units += 1
                    print(f"Devantsa: ENTRY unit {self.units} at {entry_price:.2f}, RSI={rsi_now:.1f}")
                    if self.units == 1:
                        self.entry_price = entry_price
                        self.stop_price = entry_price - stop_dist
                        self.initial_stop_dist = stop_dist
                        self.trail_price = self.stop_price
                        self.bars_held = 0

        # --- ADAPTIVE TRAIL + SIGNAL EXITS (live portfolio style) ---
        if self.position and self.entry_price:
            self.bars_held += 1

            # R-multiple (same calc as live portfolio)
            risk_r = self.initial_stop_dist if self.initial_stop_dist else self.ATR_STOP_MULT * atr
            r_mult = (close - self.entry_price) / max(risk_r, 0.001)

            # Adaptive trail from live StructuralFade config
            if r_mult >= self.TRAIL_TIGHT_R:
                trail_mult = self.TRAIL_TIGHT_MULT
            elif r_mult >= self.TRAIL_MID_R:
                trail_mult = self.TRAIL_MID_MULT
            else:
                trail_mult = self.TRAIL_WIDE_MULT

            # LONG trail: close - mult * atr (inverted from bear's lowest + mult * atr)
            new_trail = close - trail_mult * atr
            if new_trail > self.trail_price:
                self.trail_price = new_trail

            # Break-even at 1R (standard on live portfolio)
            if r_mult >= 1.0 and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price

            # Signal exit: RSI overbought (THE Sharpe driver)
            rsi_val = self.rsi17[-1]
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
    print("CB05_S1_StructuralReclaim - Primary Backtest")
    print("=" * 80)
    data = pd.read_csv(os.path.join(data_dir, 'BTC-USD-4h.csv'))
    data['datetime'] = pd.to_datetime(data['datetime'])
    data = data.set_index('datetime')
    data.columns = ['Open', 'High', 'Low', 'Close', 'Volume']

    bt = Backtest(data, StructuralReclaim, cash=1_000_000, commission=0.001)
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

            bt_test = Backtest(test_data, StructuralReclaim, cash=1_000_000, commission=0.001)
            test_stats = bt_test.run()

            sharpe_val = float(test_stats['Sharpe Ratio'])
            if sharpe_val != sharpe_val: sharpe_val = 0.0
            wr_val = float(test_stats['Win Rate [%]'])
            if wr_val != wr_val: wr_val = 0.0
            exp_val = float(test_stats['Expectancy [%]'])
            if exp_val != exp_val: exp_val = 0.0

            row = {
                'Strategy': 'CB05_S1_StructuralReclaim',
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
