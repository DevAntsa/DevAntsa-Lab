"""
BE_ALTDATA_BATCH2 -- Iteration 2: Relaxed + new angles.

S1v2: LiquidationCascade with tighter stop (1.0x ATR), looser OI threshold (-4%)
S2v2: FundingOverextension with FUNDING_THRESH=0.0001, RSI=50, shorter lookback
S3_NEW: FundingMomentumShort -- funding z-score > 1.5 stdev above 30-day mean + bear regime
       (rate of change of funding, not absolute level)
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import warnings
warnings.filterwarnings('ignore')


# ============================================================================
# DATA LOADING (same as batch 1)
# ============================================================================

OHLCV_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
ALTDATA_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data'

ASSET_MAP = {
    'BTC': ('BTC-USD-4h.csv', 'BTCUSDT'),
    'ETH': ('ETH-USD-4h.csv', 'ETHUSDT'),
    'SOL': ('SOL-USD-4h.csv', 'SOLUSDT'),
}


def load_merged_data(asset_key):
    ohlcv_file, bybit_sym = ASSET_MAP[asset_key]
    df = pd.read_csv(os.path.join(OHLCV_DIR, ohlcv_file))
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'], utc=True)
    df = df.set_index('Date').sort_index()

    funding = pd.read_csv(os.path.join(ALTDATA_DIR, f'funding_{bybit_sym}.csv'),
                          parse_dates=['timestamp'])
    funding = funding.rename(columns={'timestamp': 'Date'})
    funding = funding.set_index('Date').sort_index()
    funding = funding[['fundingRate']].resample('4h').ffill()

    oi = pd.read_csv(os.path.join(ALTDATA_DIR, f'oi_{bybit_sym}.csv'),
                     parse_dates=['timestamp'])
    oi = oi.rename(columns={'timestamp': 'Date'})
    oi = oi.set_index('Date').sort_index()
    oi = oi[['openInterest']].resample('4h').last().ffill()

    df = df.join(funding, how='left')
    df = df.join(oi, how='left')
    df['fundingRate'] = df['fundingRate'].ffill()
    df['openInterest'] = df['openInterest'].ffill()
    df = df.dropna(subset=['fundingRate', 'openInterest'])
    return df


# ============================================================================
# INDICATOR HELPERS
# ============================================================================

def calc_sma(data, period):
    return pd.Series(data).rolling(period, min_periods=period).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    return tr.rolling(period, min_periods=period).mean()

def calc_atr_pctile(high, low, close, atr_period=14, lookback=100):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period, min_periods=atr_period).mean()
    pct = atr.rolling(lookback, min_periods=lookback).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1])
    return pct

def calc_rsi(data, period=14):
    s = pd.Series(data)
    delta = s.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.ewm(alpha=1/period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def calc_oi_change_pct(oi_data, lookback):
    s = pd.Series(oi_data)
    prev = s.shift(lookback)
    return ((s - prev) / prev.replace(0, np.nan)) * 100

def calc_funding_rolling_min(funding_data, lookback):
    return pd.Series(funding_data).rolling(lookback, min_periods=lookback).min()

def calc_funding_zscore(funding_data, lookback):
    """Z-score of funding rate vs rolling mean/std."""
    s = pd.Series(funding_data)
    rolling_mean = s.rolling(lookback, min_periods=lookback).mean()
    rolling_std = s.rolling(lookback, min_periods=lookback).std()
    return (s - rolling_mean) / rolling_std.replace(0, np.nan)

def calc_funding_roc(funding_data, lookback):
    """Rate of change of funding rate over lookback bars."""
    s = pd.Series(funding_data)
    prev = s.shift(lookback)
    return s - prev  # absolute change (funding rates are small, pct change is noisy)


# ============================================================================
# S1v2: LiquidationCascadeShort RELAXED
# ============================================================================

class LiquidationCascadeRelaxed(Strategy):
    """
    Relaxed: OI drop >4% (was 8%), tighter stop 1.0x ATR, no funding filter,
    faster exits (max hold 8/6).
    """
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    OI_LOOKBACK = 3
    OI_DROP_THRESH = -4.0   # relaxed from -8%
    RISK_PCT = 0.012
    POS_CAP = 0.4
    STOP_MULT = 1.0         # tighter from 1.5
    MAX_HOLD_Q = 8           # faster from 12
    MAX_HOLD_V = 6           # faster from 10
    VOL_THRESHOLD = 0.5
    TRAIL_QS = 1.5
    TRAIL_VS = 1.8
    TRAIL_END = 0.3
    ATR_Q = 1.2
    ATR_V = 2.0
    BE_R = 0.8
    P1R = 0.2; P1_PCT = 0.50
    P2R = 1.0; P2_PCT = 0.60
    P3R = 1.8; P3_PCT = 0.55
    LOSER_BAR = 3; LOSER_R = -0.5

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_pctile, self.data.High, self.data.Low, self.data.Close)
        self.oi_chg = self.I(calc_oi_change_pct, self.data.df['openInterest'].values, self.OI_LOOKBACK)
        self.entry_price = None; self.trail_stop = None; self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False; self.partial2_done = False; self.partial3_done = False

    def next(self):
        price = self.data.Close[-1]; high = self.data.High[-1]; atr = self.atr[-1]
        if atr != atr or atr <= 0: return
        if self.sma200[-1] != self.sma200[-1]: return
        atr_p = self.atr_pct[-1]
        is_vol = (atr_p == atr_p and atr_p >= self.VOL_THRESHOLD)

        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else atr * self.STOP_MULT
            if risk <= 0: risk = atr * self.STOP_MULT
            r = (self.entry_price - price) / risk
            mh = self.MAX_HOLD_V if is_vol else self.MAX_HOLD_Q
            ts = self.TRAIL_VS if is_vol else self.TRAIL_QS
            at = self.ATR_V if is_vol else self.ATR_Q
            if high >= self.trail_stop: self.position.close(); self._reset(); return
            if self.bars_held >= self.LOSER_BAR and r < self.LOSER_R: self.position.close(); self._reset(); return
            if self.bars_held >= mh: self.position.close(); self._reset(); return
            if (self.entry_price - price) > at * atr: self.position.close(); self._reset(); return
            if r >= self.P3R and not self.partial3_done: self.position.close(portion=self.P3_PCT); self.partial3_done = True
            elif r >= self.P2R and not self.partial2_done: self.position.close(portion=self.P2_PCT); self.partial2_done = True
            elif r >= self.P1R and not self.partial1_done: self.position.close(portion=self.P1_PCT); self.partial1_done = True
            if r >= self.BE_R: self.trail_stop = min(self.trail_stop, self.entry_price)
            hf = min(self.bars_held / mh, 1.0)
            tm = ts + (self.TRAIL_END - ts) * hf
            nt = price + atr * tm
            if nt < self.trail_stop: self.trail_stop = nt
            return

        # ENTRY: OI drop >4% + bear regime (no funding filter)
        if price >= self.sma200[-1]: return
        oi_c = self.oi_chg[-1]
        if oi_c != oi_c or oi_c > self.OI_DROP_THRESH: return

        stop_dist = atr * self.STOP_MULT
        if stop_dist <= 0: return
        size = max(0.01, min(self.POS_CAP, self.RISK_PCT / (stop_dist / price)))
        self.sell(size=size)
        self.entry_price = price; self.trail_stop = price + stop_dist
        self.risk_per_unit = stop_dist; self.bars_held = 0
        self.partial1_done = False; self.partial2_done = False; self.partial3_done = False

    def _reset(self):
        self.entry_price = None; self.trail_stop = None; self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False; self.partial2_done = False; self.partial3_done = False


# ============================================================================
# S2v2: FundingOverextension RELAXED
# ============================================================================

class FundingOverextensionRelaxed(Strategy):
    """
    Relaxed: FUNDING_THRESH=0.0001, RSI=50, lookback=3 bars (just one 8h period above thresh).
    """
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    RSI_PERIOD = 14
    RSI_THRESH = 50           # relaxed from 60
    FUNDING_THRESH = 0.0001   # relaxed from 0.0005 (any clearly positive funding)
    FUNDING_LOOKBACK = 3      # relaxed from 9 (1 period instead of 3)
    RISK_PCT = 0.012
    POS_CAP = 0.4
    STOP_MULT = 1.3
    MAX_HOLD_Q = 10
    MAX_HOLD_V = 8
    VOL_THRESHOLD = 0.5
    TRAIL_QS = 1.5
    TRAIL_VS = 1.8
    TRAIL_END = 0.3
    ATR_Q = 1.5
    ATR_V = 2.5
    BE_R = 1.0
    P1R = 0.2; P1_PCT = 0.45
    P2R = 1.0; P2_PCT = 0.55
    P3R = 1.8; P3_PCT = 0.55
    LOSER_BAR = 4; LOSER_R = -0.5

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_pctile, self.data.High, self.data.Low, self.data.Close)
        self.rsi = self.I(calc_rsi, self.data.Close, self.RSI_PERIOD)
        self.funding_min = self.I(calc_funding_rolling_min,
                                  self.data.df['fundingRate'].values, self.FUNDING_LOOKBACK)
        self.entry_price = None; self.trail_stop = None; self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False; self.partial2_done = False; self.partial3_done = False

    def next(self):
        price = self.data.Close[-1]; high = self.data.High[-1]; atr = self.atr[-1]
        if atr != atr or atr <= 0: return
        if self.sma200[-1] != self.sma200[-1]: return
        atr_p = self.atr_pct[-1]
        is_vol = (atr_p == atr_p and atr_p >= self.VOL_THRESHOLD)

        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else atr * self.STOP_MULT
            if risk <= 0: risk = atr * self.STOP_MULT
            r = (self.entry_price - price) / risk
            mh = self.MAX_HOLD_V if is_vol else self.MAX_HOLD_Q
            ts = self.TRAIL_VS if is_vol else self.TRAIL_QS
            at = self.ATR_V if is_vol else self.ATR_Q
            if high >= self.trail_stop: self.position.close(); self._reset(); return
            if self.bars_held >= self.LOSER_BAR and r < self.LOSER_R: self.position.close(); self._reset(); return
            if self.bars_held >= mh: self.position.close(); self._reset(); return
            if (self.entry_price - price) > at * atr: self.position.close(); self._reset(); return
            if r >= self.P3R and not self.partial3_done: self.position.close(portion=self.P3_PCT); self.partial3_done = True
            elif r >= self.P2R and not self.partial2_done: self.position.close(portion=self.P2_PCT); self.partial2_done = True
            elif r >= self.P1R and not self.partial1_done: self.position.close(portion=self.P1_PCT); self.partial1_done = True
            if r >= self.BE_R: self.trail_stop = min(self.trail_stop, self.entry_price)
            hf = min(self.bars_held / mh, 1.0)
            tm = ts + (self.TRAIL_END - ts) * hf
            nt = price + atr * tm
            if nt < self.trail_stop: self.trail_stop = nt
            return

        # ENTRY
        if price >= self.sma200[-1]: return
        fm = self.funding_min[-1]
        if fm != fm or fm < self.FUNDING_THRESH: return
        rv = self.rsi[-1]
        if rv != rv or rv < self.RSI_THRESH: return

        stop_dist = atr * self.STOP_MULT
        if stop_dist <= 0: return
        size = max(0.01, min(self.POS_CAP, self.RISK_PCT / (stop_dist / price)))
        self.sell(size=size)
        self.entry_price = price; self.trail_stop = price + stop_dist
        self.risk_per_unit = stop_dist; self.bars_held = 0
        self.partial1_done = False; self.partial2_done = False; self.partial3_done = False

    def _reset(self):
        self.entry_price = None; self.trail_stop = None; self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False; self.partial2_done = False; self.partial3_done = False


# ============================================================================
# S3_NEW: FundingMomentumShort (completely new angle)
# ============================================================================

class FundingMomentumShort(Strategy):
    """
    NEW ANGLE: Funding rate z-score > Z_THRESH (crowded longs) + bear regime.
    Thesis: When funding is abnormally high relative to recent history,
    longs are over-crowded and a squeeze/liquidation cascade is likely.
    """
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    Z_LOOKBACK = 180      # 180 bars = 30 days at 4h
    Z_THRESH = 1.5        # 1.5 stdev above recent mean
    RISK_PCT = 0.012
    POS_CAP = 0.4
    STOP_MULT = 1.3
    MAX_HOLD_Q = 10
    MAX_HOLD_V = 8
    VOL_THRESHOLD = 0.5
    TRAIL_QS = 1.5
    TRAIL_VS = 1.8
    TRAIL_END = 0.3
    ATR_Q = 1.5
    ATR_V = 2.0
    BE_R = 1.0
    P1R = 0.2; P1_PCT = 0.50
    P2R = 1.0; P2_PCT = 0.55
    P3R = 1.8; P3_PCT = 0.55
    LOSER_BAR = 3; LOSER_R = -0.5

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_pctile, self.data.High, self.data.Low, self.data.Close)
        self.funding_z = self.I(calc_funding_zscore, self.data.df['fundingRate'].values, self.Z_LOOKBACK)
        self.entry_price = None; self.trail_stop = None; self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False; self.partial2_done = False; self.partial3_done = False

    def next(self):
        price = self.data.Close[-1]; high = self.data.High[-1]; atr = self.atr[-1]
        if atr != atr or atr <= 0: return
        if self.sma200[-1] != self.sma200[-1]: return
        atr_p = self.atr_pct[-1]
        is_vol = (atr_p == atr_p and atr_p >= self.VOL_THRESHOLD)

        if self.position.is_short:
            self.bars_held += 1
            risk = self.risk_per_unit if self.risk_per_unit else atr * self.STOP_MULT
            if risk <= 0: risk = atr * self.STOP_MULT
            r = (self.entry_price - price) / risk
            mh = self.MAX_HOLD_V if is_vol else self.MAX_HOLD_Q
            ts = self.TRAIL_VS if is_vol else self.TRAIL_QS
            at = self.ATR_V if is_vol else self.ATR_Q
            if high >= self.trail_stop: self.position.close(); self._reset(); return
            if self.bars_held >= self.LOSER_BAR and r < self.LOSER_R: self.position.close(); self._reset(); return
            if self.bars_held >= mh: self.position.close(); self._reset(); return
            if (self.entry_price - price) > at * atr: self.position.close(); self._reset(); return
            if r >= self.P3R and not self.partial3_done: self.position.close(portion=self.P3_PCT); self.partial3_done = True
            elif r >= self.P2R and not self.partial2_done: self.position.close(portion=self.P2_PCT); self.partial2_done = True
            elif r >= self.P1R and not self.partial1_done: self.position.close(portion=self.P1_PCT); self.partial1_done = True
            if r >= self.BE_R: self.trail_stop = min(self.trail_stop, self.entry_price)
            hf = min(self.bars_held / mh, 1.0)
            tm = ts + (self.TRAIL_END - ts) * hf
            nt = price + atr * tm
            if nt < self.trail_stop: self.trail_stop = nt
            return

        # ENTRY: Funding z-score extreme + bear regime
        if price >= self.sma200[-1]: return
        fz = self.funding_z[-1]
        if fz != fz or fz < self.Z_THRESH: return

        stop_dist = atr * self.STOP_MULT
        if stop_dist <= 0: return
        size = max(0.01, min(self.POS_CAP, self.RISK_PCT / (stop_dist / price)))
        self.sell(size=size)
        self.entry_price = price; self.trail_stop = price + stop_dist
        self.risk_per_unit = stop_dist; self.bars_held = 0
        self.partial1_done = False; self.partial2_done = False; self.partial3_done = False

    def _reset(self):
        self.entry_price = None; self.trail_stop = None; self.bars_held = 0
        self.risk_per_unit = None
        self.partial1_done = False; self.partial2_done = False; self.partial3_done = False


# ============================================================================
# COMPOSITE & EXECUTION
# ============================================================================

def calc_composite(sharpe, ret, dd, wr):
    s_n = min(max(sharpe if sharpe == sharpe else 0, 0), 2.0) / 2.0
    r_n = min(max(ret, 0), 50.0) / 50.0
    d_n = 1.0 - min(abs(dd), 50.0) / 50.0
    w_n = min(max(wr if wr == wr else 0, 0), 100.0) / 100.0
    return (0.45 * s_n + 0.25 * r_n + 0.20 * d_n + 0.10 * w_n) * 100


def run_strategy(strat_class, strat_name, assets=['ETH', 'BTC', 'SOL']):
    print(f"\n{'='*70}")
    print(f"{strat_name}")
    print(f"{'='*70}")

    for asset in assets:
        try:
            df = load_merged_data(asset)
        except Exception as e:
            print(f"  {asset}: ERROR loading data -- {e}")
            continue

        print(f"\n  {asset} ({len(df)} bars, {df.index[0].date()} to {df.index[-1].date()}):")

        bt = Backtest(df, strat_class, cash=200_000, commission=0.0006, exclusive_orders=False)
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

        qual = True
        reasons = []
        if not (sharpe == sharpe and sharpe > 0.7): qual = False; reasons.append(f"S={s_str}<0.7")
        if dd < -10: qual = False; reasons.append(f"DD={dd:.1f}%<-10%")
        if not (wr == wr and wr > 55): qual = False; reasons.append(f"WR={wr_str}<55%")
        if trades < 30: qual = False; reasons.append(f"Trades={trades}<30")

        status = "QUAL" if qual else f"FAIL ({', '.join(reasons)})"

        print(f"    Ret={ret:+7.2f}%  S={s_str:>7s}  DD={dd:7.2f}%  "
              f"Trades={trades:4d}  WR={wr_str}%  Exp={e_str}%  Comp={comp:.1f}  [{status}]")


if __name__ == '__main__':
    print("=" * 70)
    print("BEAR ALT-DATA BATCH 2: Relaxed + New Angles")
    print("=" * 70)

    run_strategy(LiquidationCascadeRelaxed, "S1v2: LiquidationCascade RELAXED (OI>-4%, stop 1.0x)")
    run_strategy(FundingOverextensionRelaxed, "S2v2: FundingOverextension RELAXED (thresh=0.0001, RSI=50)")
    run_strategy(FundingMomentumShort, "S3_NEW: FundingMomentumShort (z-score > 1.5)")

    print("\n" + "=" * 70)
    print("BATCH 2 COMPLETE")
    print("=" * 70)
