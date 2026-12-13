"""
BE27_S2 -- Final validation of comp=86.3 config.
Walk-forward + yearly P&L + multi-asset on the best combo.
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import warnings
warnings.filterwarnings('ignore')

# -- Helpers -------------------------------------------------------------------

def calc_sma(data, period):
    s = pd.Series(data)
    return s.rolling(period, min_periods=period).mean()

def calc_ema(data, period):
    s = pd.Series(data)
    return s.ewm(span=period, min_periods=period, adjust=False).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    return tr.rolling(period, min_periods=period).mean()

def calc_atr_percentile(high, low, close, atr_period=14, lookback=100):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period, min_periods=atr_period).mean()
    pct = atr.rolling(lookback, min_periods=lookback).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1])
    return pct

def calc_roc_long(data, period):
    s = pd.Series(data)
    return ((s - s.shift(period)) / s.shift(period)) * 100

def RSI(data, period=14):
    s = pd.Series(data)
    delta = s.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.ewm(alpha=1/period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def calc_macd_hist(data, fast=12, slow=26, signal=9):
    s = pd.Series(data)
    ema_fast = s.ewm(span=fast, min_periods=fast, adjust=False).mean()
    ema_slow = s.ewm(span=slow, min_periods=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, min_periods=signal, adjust=False).mean()
    return macd_line - signal_line

def calc_adx(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    plus_dm = h.diff()
    minus_dm = -l.diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.ewm(span=period, min_periods=period, adjust=False).mean()
    plus_di = 100 * (plus_dm.ewm(span=period, min_periods=period, adjust=False).mean() / atr.replace(0, np.nan))
    minus_di = 100 * (minus_dm.ewm(span=period, min_periods=period, adjust=False).mean() / atr.replace(0, np.nan))
    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))
    adx = dx.ewm(span=period, min_periods=period, adjust=False).mean()
    return adx

def calc_price_roc(data, period):
    s = pd.Series(data)
    return ((s - s.shift(period)) / s.shift(period)) * 100

def calc_vol_ratio(volume, lookback):
    v = pd.Series(volume)
    avg = v.rolling(lookback, min_periods=lookback).mean()
    return v / avg.replace(0, np.nan)


class EnsembleVotingSweep(Strategy):
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    RSI_PERIOD = 14
    RSI_THRESH = 42
    ADX_THRESH = 15
    EMA_PERIOD = 20
    MOM_PERIOD = 5
    VOTE_THRESH = 5
    VOL_MULT = 2.0
    VOL_PERIOD = 15
    RISK_PCT = 0.010
    POS_CAP = 0.4

    VOL_THRESHOLD = 0.5
    REGIME_ROC_PERIOD = 500
    REGIME_BULL_THRESH = 15.0
    REGIME_SCALE = 0.6

    STOP_MULT = 1.3
    BE_R = 1.2
    HOLD_Q = 11
    HOLD_V = 10
    TRAIL_QS = 1.8
    TRAIL_VS = 2.0
    TRAIL_END = 0.3
    ATR_Q = 1.0
    ATR_V = 1.5
    LOSER_BAR = 4
    LOSER_R = -0.5

    # Ultra-fast partials (A2 production exits)
    P1R = 0.2
    P2R = 1.2
    P3R = 2.0
    P1_PCT = 0.45
    P2_PCT = 0.60
    P3_PCT = 0.55

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD, 100)
        self.roc_long = self.I(calc_roc_long, self.data.Close, self.REGIME_ROC_PERIOD)
        self.rsi = self.I(RSI, self.data.Close, self.RSI_PERIOD)
        self.macd_hist = self.I(calc_macd_hist, self.data.Close)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.ema20 = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.price_roc5 = self.I(calc_price_roc, self.data.Close, self.MOM_PERIOD)
        self.vol_ratio = self.I(calc_vol_ratio, self.data.Volume, self.VOL_PERIOD)
        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False

    def _get_regime_scale(self):
        roc_l = self.roc_long[-1]
        if roc_l != roc_l: return 1.0
        if roc_l > self.REGIME_BULL_THRESH: return self.REGIME_SCALE
        return 1.0

    def next(self):
        price = self.data.Close[-1]
        high = self.data.High[-1]
        atr = self.atr[-1]
        if atr != atr or atr <= 0: return
        if self.sma200[-1] != self.sma200[-1]: return
        atr_p = self.atr_pct[-1]
        is_volatile = (atr_p == atr_p and atr_p >= self.VOL_THRESHOLD)

        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else atr * self.STOP_MULT
            if risk <= 0: risk = atr * self.STOP_MULT
            r_mult = (self.entry_price - price) / risk
            max_hold = self.HOLD_V if is_volatile else self.HOLD_Q
            trail_start = self.TRAIL_VS if is_volatile else self.TRAIL_QS
            atr_target = self.ATR_V if is_volatile else self.ATR_Q

            if high >= self.trail_stop:
                self.position.close(); self._reset(); return
            if self.bars_held >= self.LOSER_BAR and r_mult < self.LOSER_R:
                self.position.close(); self._reset(); return
            if self.bars_held >= max_hold:
                self.position.close(); self._reset(); return
            profit_pts = self.entry_price - price
            if profit_pts > atr_target * atr:
                self.position.close(); self._reset(); return

            if r_mult >= self.P3R and not self.partial3_done:
                self.position.close(portion=self.P3_PCT); self.partial3_done = True
            elif r_mult >= self.P2R and not self.partial2_done:
                self.position.close(portion=self.P2_PCT); self.partial2_done = True
            elif r_mult >= self.P1R and not self.partial1_done:
                self.position.close(portion=self.P1_PCT); self.partial1_done = True

            if r_mult >= self.BE_R:
                self.trail_stop = min(self.trail_stop, self.entry_price)

            hold_frac = min(self.bars_held / max_hold, 1.0)
            trail_mult = trail_start + (self.TRAIL_END - trail_start) * hold_frac
            new_trail = price + atr * trail_mult
            if new_trail < self.trail_stop:
                self.trail_stop = new_trail
            return

        if price >= self.sma200[-1]: return
        votes = 0
        rsi_val = self.rsi[-1]
        if rsi_val == rsi_val and rsi_val < self.RSI_THRESH: votes += 1
        macd_h = self.macd_hist[-1]
        if macd_h == macd_h and macd_h < 0: votes += 1
        ema = self.ema20[-1]
        if ema == ema and price < ema: votes += 1
        adx_val = self.adx[-1]
        if adx_val == adx_val and adx_val > self.ADX_THRESH: votes += 1
        roc5 = self.price_roc5[-1]
        if roc5 == roc5 and roc5 < 0: votes += 1

        if votes < self.VOTE_THRESH: return
        vr = self.vol_ratio[-1]
        if vr != vr or vr < self.VOL_MULT: return

        regime_scale = self._get_regime_scale()
        risk_pct = self.RISK_PCT * regime_scale
        stop_dist = atr * self.STOP_MULT
        if stop_dist <= 0: return
        raw_size = risk_pct / (stop_dist / price)
        size = max(0.01, min(self.POS_CAP, raw_size))

        self.sell(size=size)
        self.entry_price = price
        self.initial_stop = price + stop_dist
        self.trail_stop = self.initial_stop
        self.risk_per_unit = stop_dist
        self.bars_held = 0
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False

    def _reset(self):
        self.entry_price = None
        self.initial_stop = None
        self.trail_stop = None
        self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False
        self.partial2_done = False
        self.partial3_done = False


def calc_composite(sharpe, ret, dd, wr):
    s_n = min(max(sharpe if sharpe == sharpe else 0, 0), 2.0) / 2.0
    r_n = min(max(ret, 0), 50.0) / 50.0
    d_n = 1.0 - min(abs(dd), 50.0) / 50.0
    w_n = min(max(wr if wr == wr else 0, 0), 100.0) / 100.0
    return (0.45 * s_n + 0.25 * r_n + 0.20 * d_n + 0.10 * w_n) * 100


if __name__ == '__main__':
    data_dir = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

    print("="*80)
    print("FINAL VALIDATION: EnsembleVoting OPTIMIZED (comp=86.3)")
    print("Config: RSI=42 ADX=15 VOL=2.0 Risk=0.01 Stop=1.3 ATR=1.0/1.5")
    print("Exits: Ultra-fast partials 0.2/1.2/2.0R, BE=1.2R")
    print("="*80)

    # Multi-asset
    print("\n--- MULTI-ASSET RESULTS ---")
    assets = ['BTC-USD-4h.csv', 'ETH-USD-4h.csv', 'SOL-USD-4h.csv']
    for asset_file in assets:
        fp = os.path.join(data_dir, asset_file)
        if not os.path.exists(fp): continue
        dfa = pd.read_csv(fp)
        dfa = dfa.rename(columns={'datetime': 'Date'})
        dfa['Date'] = pd.to_datetime(dfa['Date'])
        dfa = dfa.set_index('Date')
        bt = Backtest(dfa, EnsembleVotingSweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
        stats = bt.run()
        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio']
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]']
        exp = stats['Expectancy [%]']
        comp = calc_composite(sharpe if sharpe == sharpe else 0, ret, dd, wr if wr == wr else 0)
        s_str = f"{sharpe:.4f}" if sharpe == sharpe else "NaN"
        wr_str = f"{wr:.1f}" if wr == wr else "NaN"
        e_str = f"{exp:.2f}" if exp == exp else "NaN"
        print(f"  {asset_file:20s}  S={s_str:>7s}  Ret={ret:+7.2f}%  DD={dd:7.2f}%  Trades={trades:4d}  WR={wr_str}%  Exp={e_str}%  Comp={comp:.1f}")

    # Walk-forward on all 3 assets
    print("\n--- WALK-FORWARD VALIDATION ---")
    for wf_asset in ['ETH-USD-4h.csv', 'BTC-USD-4h.csv', 'SOL-USD-4h.csv']:
        fp = os.path.join(data_dir, wf_asset)
        if not os.path.exists(fp): continue
        dfa = pd.read_csv(fp)
        dfa = dfa.rename(columns={'datetime': 'Date'})
        dfa['Date'] = pd.to_datetime(dfa['Date'])
        dfa = dfa.set_index('Date')
        total_bars = len(dfa)
        print(f"\n  {wf_asset}:")
        for split_pct in [0.70, 0.60, 0.50]:
            train_end = int(total_bars * split_pct)
            df_train = dfa.iloc[:train_end].copy()
            df_test = dfa.iloc[train_end:].copy()
            bt_tr = Backtest(df_train, EnsembleVotingSweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            bt_te = Backtest(df_test, EnsembleVotingSweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
            stats_tr = bt_tr.run()
            stats_te = bt_te.run()
            s_tr = stats_tr['Sharpe Ratio']
            s_te = stats_te['Sharpe Ratio']
            r_tr = stats_tr['Return [%]']
            r_te = stats_te['Return [%]']
            dd_tr = stats_tr['Max. Drawdown [%]']
            dd_te = stats_te['Max. Drawdown [%]']
            if s_tr == s_tr and s_tr > 0 and s_te == s_te:
                ratio = s_te / s_tr
                print(f"    {int(split_pct*100)}/{int((1-split_pct)*100)}: Train S={s_tr:.4f} Ret={r_tr:+.1f}% DD={dd_tr:.1f}% ({stats_tr['# Trades']}tr) | Test S={s_te:.4f} Ret={r_te:+.1f}% DD={dd_te:.1f}% ({stats_te['# Trades']}tr) | Ratio={ratio:.0%} {'ROBUST' if ratio >= 0.70 else 'WEAK'}")
            else:
                s_tr_s = 'NaN' if s_tr != s_tr else f'{s_tr:.4f}'
                s_te_s = 'NaN' if s_te != s_te else f'{s_te:.4f}'
                print(f"    {int(split_pct*100)}/{int((1-split_pct)*100)}: Train S={s_tr_s}, Test S={s_te_s} -- Cannot compute ratio")

    # Yearly P&L on ETH and BTC
    for yearly_asset in ['ETH-USD-4h.csv', 'BTC-USD-4h.csv']:
        fp = os.path.join(data_dir, yearly_asset)
        dfa = pd.read_csv(fp)
        dfa = dfa.rename(columns={'datetime': 'Date'})
        dfa['Date'] = pd.to_datetime(dfa['Date'])
        dfa = dfa.set_index('Date')
        print(f"\n  --- YEARLY P&L ({yearly_asset}) ---")
        for year in range(2021, 2027):
            year_data = dfa[dfa.index.year == year]
            if len(year_data) < 50: continue
            try:
                bt_y = Backtest(year_data, EnsembleVotingSweep, cash=1_000_000, commission=0.0005, exclusive_orders=False)
                stats_y = bt_y.run()
                ret_y = stats_y['Return [%]']
                s_y = stats_y['Sharpe Ratio']
                dd_y = stats_y['Max. Drawdown [%]']
                t_y = stats_y['# Trades']
                wr_y = stats_y['Win Rate [%]']
                s_str = f"{s_y:.4f}" if s_y == s_y else "NaN"
                wr_str = f"{wr_y:.1f}" if wr_y == wr_y else "NaN"
                print(f"    {year}: Ret={ret_y:+7.2f}%  S={s_str:>7s}  DD={dd_y:7.2f}%  Trades={t_y:3d}  WR={wr_str}%")
            except Exception as e:
                print(f"    {year}: ERROR -- {e}")

    print("\n" + "="*80)
    print("VALIDATION COMPLETE")
    print("="*80)
