"""
BE_ALTDATA_BATCH1 -- Bear SHORT strategies using funding rate + open interest data.

3 strategies:
  S1: LiquidationCascadeShort -- OI drop >8% in 12h + funding still positive
  S2: FundingOverextensionShort -- Funding >+0.05% for 3 periods + RSI>60 bounce
  S3: OIDeflationShort -- OI peaks and drops >5% while price flat/up

All require price < SMA200 (bear regime gate).
Uses backtesting.py framework with merged OHLCV + funding + OI data.
"""

import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os
import warnings
warnings.filterwarnings('ignore')


# ============================================================================
# DATA LOADING & MERGING
# ============================================================================

OHLCV_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
ALTDATA_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data'

# Map OHLCV filenames to Bybit symbols
ASSET_MAP = {
    'BTC': ('BTC-USD-4h.csv', 'BTCUSDT'),
    'ETH': ('ETH-USD-4h.csv', 'ETHUSDT'),
    'SOL': ('SOL-USD-4h.csv', 'SOLUSDT'),
}


def load_merged_data(asset_key):
    """Load OHLCV + funding + OI, merge on 4h timestamps."""
    ohlcv_file, bybit_sym = ASSET_MAP[asset_key]

    # OHLCV
    df = pd.read_csv(os.path.join(OHLCV_DIR, ohlcv_file))
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'], utc=True)
    df = df.set_index('Date').sort_index()

    # Funding (8h) -- forward-fill to 4h
    funding = pd.read_csv(os.path.join(ALTDATA_DIR, f'funding_{bybit_sym}.csv'),
                          parse_dates=['timestamp'])
    funding = funding.rename(columns={'timestamp': 'Date'})
    funding = funding.set_index('Date').sort_index()
    funding = funding[['fundingRate']].resample('4h').ffill()

    # OI (4h)
    oi = pd.read_csv(os.path.join(ALTDATA_DIR, f'oi_{bybit_sym}.csv'),
                     parse_dates=['timestamp'])
    oi = oi.rename(columns={'timestamp': 'Date'})
    oi = oi.set_index('Date').sort_index()
    oi = oi[['openInterest']].resample('4h').last().ffill()

    # Merge
    df = df.join(funding, how='left')
    df = df.join(oi, how='left')
    df['fundingRate'] = df['fundingRate'].ffill()
    df['openInterest'] = df['openInterest'].ffill()

    # Drop rows with no alt data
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
    """Percentage change in OI over lookback bars."""
    s = pd.Series(oi_data)
    prev = s.shift(lookback)
    return ((s - prev) / prev.replace(0, np.nan)) * 100

def calc_oi_rolling_max(oi_data, lookback):
    """Rolling max OI over lookback bars."""
    return pd.Series(oi_data).rolling(lookback, min_periods=lookback).max()

def calc_funding_rolling_min(funding_data, lookback):
    """Rolling min funding rate over lookback bars."""
    return pd.Series(funding_data).rolling(lookback, min_periods=lookback).min()

def calc_price_change_pct(close_data, lookback):
    """Price % change over lookback bars."""
    s = pd.Series(close_data)
    prev = s.shift(lookback)
    return ((s - prev) / prev.replace(0, np.nan)) * 100


# ============================================================================
# S1: LiquidationCascadeShort
# ============================================================================

class LiquidationCascadeShort(Strategy):
    """
    ENTRY: OI drops >OI_DROP_THRESH% in OI_LOOKBACK bars (mass liquidation)
           + price < SMA200 (bear regime)
           + funding still positive (longs haven't capitulated)
    EXIT: Trailing stop + max hold + ATR target
    """
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    OI_LOOKBACK = 3       # 3 bars = 12h at 4h candles
    OI_DROP_THRESH = -8.0  # OI must drop more than 8%
    FUNDING_MIN = 0.0      # funding must be positive (longs still in)
    RISK_PCT = 0.015
    POS_CAP = 0.5
    STOP_MULT = 1.5
    MAX_HOLD_Q = 12
    MAX_HOLD_V = 10
    VOL_THRESHOLD = 0.5
    TRAIL_QS = 1.8
    TRAIL_VS = 2.0
    TRAIL_END = 0.3
    ATR_Q = 1.5
    ATR_V = 2.5
    BE_R = 1.2
    P1R = 0.2; P1_PCT = 0.45
    P2R = 1.2; P2_PCT = 0.60
    P3R = 2.0; P3_PCT = 0.55
    LOSER_BAR = 4; LOSER_R = -0.5

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_pctile, self.data.High, self.data.Low, self.data.Close)
        self.oi_chg = self.I(calc_oi_change_pct, self.data.df['openInterest'].values, self.OI_LOOKBACK)
        self.funding = self.I(lambda x: x, self.data.df['fundingRate'].values)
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
        oi_c = self.oi_chg[-1]
        if oi_c != oi_c or oi_c > self.OI_DROP_THRESH: return  # OI must drop >8%
        fr = self.funding[-1]
        if fr != fr or fr < self.FUNDING_MIN: return  # funding must be positive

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
# S2: FundingOverextensionShort
# ============================================================================

class FundingOverextensionShort(Strategy):
    """
    ENTRY: Funding rate > FUNDING_THRESH for CONSEC_PERIODS consecutive 8h periods
           (= funding_rolling_min over lookback > threshold)
           + price < SMA200 (bear regime)
           + RSI > RSI_THRESH (overbought bounce in downtrend)
    EXIT: Trailing stop + max hold + ATR target
    """
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    RSI_PERIOD = 14
    RSI_THRESH = 60
    FUNDING_THRESH = 0.0005    # +0.05% funding rate
    FUNDING_LOOKBACK = 9       # 9 bars of 4h = 3 periods of 8h (3 consecutive fundings)
    RISK_PCT = 0.015
    POS_CAP = 0.5
    STOP_MULT = 1.5
    MAX_HOLD_Q = 12
    MAX_HOLD_V = 10
    VOL_THRESHOLD = 0.5
    TRAIL_QS = 1.8
    TRAIL_VS = 2.0
    TRAIL_END = 0.3
    ATR_Q = 1.5
    ATR_V = 2.5
    BE_R = 1.2
    P1R = 0.2; P1_PCT = 0.45
    P2R = 1.2; P2_PCT = 0.60
    P3R = 2.0; P3_PCT = 0.55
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
        if fm != fm or fm < self.FUNDING_THRESH: return  # all recent fundings must be > thresh
        rv = self.rsi[-1]
        if rv != rv or rv < self.RSI_THRESH: return  # RSI must show overbought bounce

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
# S3: OIDeflationShort
# ============================================================================

class OIDeflationShort(Strategy):
    """
    ENTRY: OI peaked (current OI < rolling max by >OI_PEAK_DROP%)
           + price is flat or up (price change > PRICE_FLOOR% over same window)
           + price < SMA200 (bear regime)
    EXIT: Trailing stop + max hold + ATR target
    Thesis: smart money closing longs while retail holds = incoming dump.
    """
    SMA_PERIOD = 200
    ATR_PERIOD = 14
    OI_PEAK_LOOKBACK = 12   # 12 bars = 48h = look for OI peak in last 48h
    OI_PEAK_DROP = 5.0      # OI must be >5% below its recent peak
    PRICE_FLOOR = -1.0      # price must not have dropped more than 1% (flat/up)
    PRICE_LOOKBACK = 12     # same window as OI
    RISK_PCT = 0.010
    POS_CAP = 0.4
    STOP_MULT = 1.5
    MAX_HOLD_Q = 15
    MAX_HOLD_V = 12
    VOL_THRESHOLD = 0.5
    TRAIL_QS = 1.8
    TRAIL_VS = 2.0
    TRAIL_END = 0.3
    ATR_Q = 1.5
    ATR_V = 2.5
    BE_R = 1.2
    P1R = 0.2; P1_PCT = 0.45
    P2R = 1.2; P2_PCT = 0.60
    P3R = 2.0; P3_PCT = 0.55
    LOSER_BAR = 4; LOSER_R = -0.5

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, self.SMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.atr_pct = self.I(calc_atr_pctile, self.data.High, self.data.Low, self.data.Close)
        self.oi_max = self.I(calc_oi_rolling_max, self.data.df['openInterest'].values, self.OI_PEAK_LOOKBACK)
        self.oi_raw = self.I(lambda x: x, self.data.df['openInterest'].values)
        self.price_chg = self.I(calc_price_change_pct, self.data.Close, self.PRICE_LOOKBACK)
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
        oi_now = self.oi_raw[-1]
        oi_peak = self.oi_max[-1]
        if oi_now != oi_now or oi_peak != oi_peak or oi_peak <= 0: return
        oi_drop_pct = ((oi_now - oi_peak) / oi_peak) * 100
        if oi_drop_pct > -self.OI_PEAK_DROP: return  # OI must have dropped >5% from peak

        pc = self.price_chg[-1]
        if pc != pc or pc < self.PRICE_FLOOR: return  # price must be flat or up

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
    """Run a strategy on all assets, print results."""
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
        pf = stats.get('Profit Factor', float('nan'))

        comp = calc_composite(sharpe if sharpe == sharpe else 0, ret, dd, wr if wr == wr else 0)

        s_str = f"{sharpe:.4f}" if sharpe == sharpe else "NaN"
        wr_str = f"{wr:.1f}" if wr == wr else "NaN"
        e_str = f"{exp:.2f}" if exp == exp else "NaN"

        # Qualification check
        qual = True
        reasons = []
        if not (sharpe == sharpe and sharpe > 0.7): qual = False; reasons.append(f"S={s_str}<0.7")
        if dd < -10: qual = False; reasons.append(f"DD={dd:.1f}%<-10%")
        if not (wr == wr and wr > 55): qual = False; reasons.append(f"WR={wr_str}<55%")
        if trades < 30: qual = False; reasons.append(f"Trades={trades}<30")

        status = "QUAL" if qual else f"FAIL ({', '.join(reasons)})"

        print(f"    Ret={ret:+7.2f}%  S={s_str:>7s}  DD={dd:7.2f}%  "
              f"Trades={trades:4d}  WR={wr_str}%  Exp={e_str}%  Comp={comp:.1f}  [{status}]")

        # Yearly breakdown for best asset
        if qual or (sharpe == sharpe and sharpe > 0.3):
            for year in range(2021, 2027):
                year_data = df[df.index.year == year]
                if len(year_data) < 50:
                    continue
                try:
                    bt_y = Backtest(year_data, strat_class, cash=200_000, commission=0.0006,
                                   exclusive_orders=False)
                    stats_y = bt_y.run()
                    r_y = stats_y['Return [%]']
                    s_y = stats_y['Sharpe Ratio']
                    t_y = stats_y['# Trades']
                    s_y_str = f"{s_y:.2f}" if s_y == s_y else "NaN"
                    print(f"      {year}: Ret={r_y:+6.2f}%  S={s_y_str:>5s}  Trades={t_y}")
                except:
                    pass


if __name__ == '__main__':
    print("=" * 70)
    print("BEAR ALT-DATA BATCH 1: Funding + OI Strategies")
    print("=" * 70)

    run_strategy(LiquidationCascadeShort, "S1: LiquidationCascadeShort")
    run_strategy(FundingOverextensionShort, "S2: FundingOverextensionShort")
    run_strategy(OIDeflationShort, "S3: OIDeflationShort")

    print("\n" + "=" * 70)
    print("BATCH 1 COMPLETE")
    print("=" * 70)
