"""
Yearly P&L breakdown for Batch 12 strategies.
Verifies if they are genuine sideways strategies or bull-biased.
Tracks: trades per year, P&L per year, entry dates, ADX at entry, regime.
Also computes yearly B&H for comparison.
"""
import pandas as pd
import numpy as np
import os
import glob
from backtesting import Backtest, Strategy

# ========== HELPER FUNCTIONS ==========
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

def calc_cci(high, low, close, period=20):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tp = (h + l + c) / 3
    sma_tp = tp.rolling(period).mean()
    mean_dev = tp.rolling(period).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    return (tp - sma_tp) / (0.015 * mean_dev.clip(lower=0.0001))

def calc_cci_min(high, low, close, period=20, lookback=5):
    return calc_cci(high, low, close, period).rolling(lookback).min()

def calc_cci_shift(high, low, close, period=20, shift=2):
    return calc_cci(high, low, close, period).shift(shift)

def calc_atr_percentile(high, low, close, atr_period=14, pctile_window=100):
    atr = calc_atr(high, low, close, atr_period)
    return atr.rolling(pctile_window).apply(
        lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False
    )

def calc_sma(close, period=200):
    return pd.Series(close).rolling(period).mean()


class TimedDecayCCI_Yearly(Strategy):
    """Same as record TimedDecayCCI but logs trades with dates for yearly analysis."""
    RISK_PCT = 0.02
    MAX_UNITS = 2
    STOP_MULT = 1.5
    ADX_CEIL = 28
    CCI_LOOKBACK = 5
    ATR_PCTILE_THRESH = 40
    CCI_OVERSOLD_QUIET = -60
    CCI_RECOVERY_QUIET = -10
    CCI_OVERSOLD_VOL = -80
    CCI_RECOVERY_VOL = -15
    CCI_VELOCITY = 70
    CCI_VEL_BARS = 2
    QUIET_TRAIL_START = 2.0
    QUIET_TRAIL_END = 0.5
    QUIET_MAX_HOLD = 12
    VOL_TRAIL_START = 2.5
    VOL_TRAIL_END = 0.7
    VOL_MAX_HOLD = 13
    QUIET_CCI_EXIT = 190
    QUIET_RSI_EXIT = 68
    VOL_CCI_EXIT = 260
    VOL_RSI_EXIT = 75
    BREAKEVEN_R = 0.8

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, 20)
        self.cci_min5 = self.I(calc_cci_min, self.data.High, self.data.Low, self.data.Close, 20, self.CCI_LOOKBACK)
        self.cci_prev = self.I(calc_cci_shift, self.data.High, self.data.Low, self.data.Close, 20, self.CCI_VEL_BARS)
        self.atr_pctile = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, 14, 100)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trail_stop = 0.0
        self.bars_held = 0
        self.units_filled = 0
        self.entry_atr = 0.0
        self.entry_regime = "QUIET"
        self.entry_date = None
        self.trade_log = []

    def next(self):
        if (self.atr[-1] is None or self.atr[-1] != self.atr[-1] or self.atr[-1] <= 0 or
            self.adx[-1] != self.adx[-1] or self.sma200[-1] != self.sma200[-1] or
            self.cci[-1] != self.cci[-1] or self.cci_min5[-1] != self.cci_min5[-1] or
            self.rsi[-1] != self.rsi[-1] or
            self.atr_pctile[-1] != self.atr_pctile[-1] or
            self.cci_prev[-1] != self.cci_prev[-1]):
            return
        price = self.data.Close[-1]
        current_date = self.data.index[-1]

        if self.position.is_long:
            self.bars_held += 1
            if self.entry_regime == "QUIET":
                trail_start = self.QUIET_TRAIL_START
                trail_end = self.QUIET_TRAIL_END
                max_hold = self.QUIET_MAX_HOLD
                cci_exit = self.QUIET_CCI_EXIT
                rsi_exit = self.QUIET_RSI_EXIT
            else:
                trail_start = self.VOL_TRAIL_START
                trail_end = self.VOL_TRAIL_END
                max_hold = self.VOL_MAX_HOLD
                cci_exit = self.VOL_CCI_EXIT
                rsi_exit = self.VOL_RSI_EXIT
            decay_frac = min(self.bars_held / max(max_hold, 1), 1.0)
            trail_mult = trail_start - (trail_start - trail_end) * decay_frac
            new_trail = price - trail_mult * self.atr[-1]
            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0
            if r_multiple >= self.BREAKEVEN_R:
                new_trail = max(new_trail, self.entry_price)
            self.trail_stop = max(self.trail_stop, new_trail)

            exit_reason = None
            if price <= self.stop_price:
                exit_reason = "STOP"
            elif price <= self.trail_stop:
                exit_reason = "TRAIL"
            elif self.cci[-1] > cci_exit:
                exit_reason = f"CCI>{cci_exit}"
            elif self.rsi[-1] > rsi_exit:
                exit_reason = f"RSI>{rsi_exit}"
            elif price < self.sma200[-1]:
                exit_reason = "SMA200"
            elif self.bars_held >= max_hold:
                exit_reason = "MAX_HOLD"

            if exit_reason:
                pl_pct = (price - self.entry_price) / self.entry_price * 100 if self.entry_price > 0 else 0
                self.trade_log.append({
                    'entry_date': self.entry_date,
                    'exit_date': current_date,
                    'entry_year': self.entry_date.year if self.entry_date else 0,
                    'exit_year': current_date.year,
                    'entry_price': self.entry_price,
                    'exit_price': price,
                    'pl_pct': pl_pct,
                    'regime': self.entry_regime,
                    'adx_at_entry': self.adx[-1],
                    'bars_held': self.bars_held,
                    'exit_reason': exit_reason,
                    'sma200_at_entry': self.sma200[-1],
                })
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trail_stop = 0.0
                self.bars_held = 0
                self.units_filled = 0
                self.entry_atr = 0.0
                self.entry_regime = "QUIET"
                self.entry_date = None
            return

        if self.units_filled >= self.MAX_UNITS:
            return
        if price <= self.sma200[-1]:
            return
        if self.adx[-1] >= self.ADX_CEIL:
            return
        atr_pct = self.atr_pctile[-1]
        if atr_pct < self.ATR_PCTILE_THRESH:
            cci_oversold = self.CCI_OVERSOLD_QUIET
            cci_recovery = self.CCI_RECOVERY_QUIET
            regime = "QUIET"
        else:
            cci_oversold = self.CCI_OVERSOLD_VOL
            cci_recovery = self.CCI_RECOVERY_VOL
            regime = "VOL"
        if self.cci_min5[-1] >= cci_oversold:
            return
        if self.cci[-1] <= cci_recovery:
            return
        cci_delta = self.cci[-1] - self.cci_prev[-1]
        if cci_delta < self.CCI_VELOCITY:
            return
        atr_val = self.atr[-1]
        stop_dist = self.STOP_MULT * atr_val
        if stop_dist <= 0:
            return
        raw_size = self.RISK_PCT / (stop_dist / price)
        size = max(0.01, min(0.5, raw_size))
        if 0 < size < 1:
            self.buy(size=size)
            self.entry_price = price
            self.entry_atr = atr_val
            self.stop_price = price - stop_dist
            if regime == "QUIET":
                self.trail_stop = price - self.QUIET_TRAIL_START * atr_val
            else:
                self.trail_stop = price - self.VOL_TRAIL_START * atr_val
            self.bars_held = 0
            self.units_filled += 1
            self.entry_regime = regime
            self.entry_date = current_date


if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

    for asset_name in ['SOL-USD-4h', 'BTC-USD-4h', 'ETH-USD-4h']:
        fpath = os.path.join(DATA_DIR, f'{asset_name}.csv')
        if not os.path.exists(fpath):
            print(f"File not found: {fpath}")
            continue

        df = pd.read_csv(fpath, parse_dates=['datetime'])
        df = df.rename(columns={
            'datetime': 'Date', 'open': 'Open', 'high': 'High',
            'low': 'Low', 'close': 'Close', 'volume': 'Volume'
        })
        df = df.set_index('Date')
        df = df[['Open', 'High', 'Low', 'Close', 'Volume']]
        df = df.dropna()

        bt = Backtest(df, TimedDecayCCI_Yearly, cash=1_000_000, commission=0.001, exclusive_orders=True)
        stats = bt.run()

        # Get the strategy instance to access trade_log
        strat = bt._results._strategy
        trade_log = strat.trade_log

        print(f"\n{'='*70}")
        print(f"  {asset_name} - TimedDecayCCI YEARLY BREAKDOWN")
        print(f"  Total: Ret={stats['Return [%]']:.1f}%, S={stats['Sharpe Ratio']:.2f}, Trades={stats['# Trades']}, WR={stats['Win Rate [%]']:.1f}%")
        print(f"{'='*70}")

        if not trade_log:
            print("  NO TRADES")
            continue

        tdf = pd.DataFrame(trade_log)
        tdf['win'] = tdf['pl_pct'] > 0

        # Yearly B&H
        print(f"\n  {'Year':>6} | {'Trades':>6} | {'Wins':>4} | {'WR%':>5} | {'TotalPL%':>9} | {'AvgPL%':>7} | {'Regime':>12} | {'B&H%':>8}")
        print(f"  {'-'*6}-+-{'-'*6}-+-{'-'*4}-+-{'-'*5}-+-{'-'*9}-+-{'-'*7}-+-{'-'*12}-+-{'-'*8}")

        for year in sorted(tdf['entry_year'].unique()):
            yt = tdf[tdf['entry_year'] == year]
            n_trades = len(yt)
            n_wins = yt['win'].sum()
            wr = n_wins / n_trades * 100 if n_trades > 0 else 0
            total_pl = yt['pl_pct'].sum()
            avg_pl = yt['pl_pct'].mean()
            quiet_count = (yt['regime'] == 'QUIET').sum()
            vol_count = (yt['regime'] == 'VOL').sum()
            regime_str = f"Q:{quiet_count}/V:{vol_count}"

            # Yearly B&H
            year_data = df[df.index.year == year]
            if len(year_data) > 1:
                bh = (year_data['Close'].iloc[-1] / year_data['Close'].iloc[0] - 1) * 100
            else:
                bh = 0
            print(f"  {year:>6} | {n_trades:>6} | {n_wins:>4} | {wr:>5.1f} | {total_pl:>+9.2f} | {avg_pl:>+7.2f} | {regime_str:>12} | {bh:>+8.1f}")

        # Exit reason distribution
        print(f"\n  Exit Reasons:")
        for reason, count in tdf['exit_reason'].value_counts().items():
            avg_pl = tdf[tdf['exit_reason'] == reason]['pl_pct'].mean()
            print(f"    {reason}: {count} trades, avg PL: {avg_pl:+.2f}%")

        # Exposure: how many bars were we in position vs total bars?
        total_bars = len(df)
        bars_in_position = tdf['bars_held'].sum()
        exposure_pct = bars_in_position / total_bars * 100
        print(f"\n  Exposure: {bars_in_position} bars / {total_bars} total = {exposure_pct:.1f}%")
        print(f"  Avg hold: {tdf['bars_held'].mean():.1f} bars ({tdf['bars_held'].mean() * 4:.0f} hours)")
