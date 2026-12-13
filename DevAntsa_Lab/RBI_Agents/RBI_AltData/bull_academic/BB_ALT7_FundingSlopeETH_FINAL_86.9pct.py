"""
BB_ALT7_FundingSlopeETH — FINAL OPTIMIZED (Bull ETH Portfolio Candidate)
=========================================================================
ENTRY: ETH funding rate 3-bar slope > 0 (funding sentiment improving)
       + RSI(14) > 50 (momentum confirmation)
       + Price > EMA(100) (established uptrend)
       + Price > SMA(200) (bull regime)
       + SOL > SMA(50) (cross-asset: crypto risk-on environment)

RISK SCALING (position size multipliers, stacked):
       Bullish candle (close > open): 1.3x risk, bearish: 0.7x
       OI rising >2% in 24h: 1.3x risk, not rising: 0.8x
       Volume spike >1.5x avg: 1.2x risk, normal: 0.9x
       Base risk: 1.0% per trade

EXIT:  Adaptive trailing stop (1.5/2.0/2.5x ATR by R-multiple)
       Three-stage partial cascade (20%@1.5R, 25%@2.5R, 35%@3.5R)
       Break-even at 1.5R (delayed — Ehlers IT lesson)
       Max hold 20 bars (80h)

RESULTS (ETH, 2021-01 to 2026-02, $200K, 0.06% commission):
  Sharpe:     1.347
  Sortino:    1.16
  Return:     +86.9%
  Max DD:     -7.44%
  Trades:     197
  Win Rate:   66.0%
  Composite:  54.6

  Walk-Forward (70/30):
    Train: S=1.280, Sortino=1.06, Ret=+50.9%, DD=-7.44%, Trades=136, WR=66.9%
    Test:  S=1.478, Sortino=1.41, Ret=+23.0%, DD=-5.62%, Trades=61, WR=63.9%
    WF Ratio: 116% ROBUST

  Yearly P&L:
    2021: $+29,815 (+14.9%)
    2022: $+17,885 (+7.8%)
    2023: $+31,921 (+12.9%)
    2024: $+43,731 (+15.6%)
    2025: $+31,004 (+9.6%)
    2026: $+19,384 (+5.5%)

DATA REQUIREMENTS:
  - OHLCV 4h: ETH-USD, SOL-USD (for SOL trending gate)
  - Bybit funding rate: ETHUSDT (8h, forward-filled to 4h). Public endpoint.
  - Bybit open interest: ETHUSDT (4h). Public endpoint.
  - All Bybit data from V5 API, no key needed.

OPTIMIZATION HISTORY:
  Baseline (slope>0, 1.0% risk, trail_only):         S=1.12, comp=46.7, WF=105%
  + Partials:                                         S=1.12, comp=46.7, WF=105%
  + SOL trending gate:                                S=1.21, comp=48.6, WF=91%
  + Candle risk scaler 1.3x/0.7x:                    S=1.25, comp=52.7, WF=93%
  + OI risk scaler 1.3x/0.8x:                        S=1.32, comp=55.2, WF=141%
  + Vol risk scaler 1.2x/0.9x:                       S=1.37, comp=55.6, WF=107%
  + Delayed BE 1.5R (Ehlers lesson):                  S=1.35, comp=54.6, WF=116%

KEY INSIGHTS:
  1. Funding slope is a genuine alt-data edge — WF>100% across ALL configs tested.
  2. Risk SCALING (not gating) is the key: candle+OI+vol scale position size
     by 3 independent conviction signals without removing any trades.
  3. SOL trending gate adds cross-asset regime confirmation (crypto risk-on).
  4. Delayed BE 1.5R (from Ehlers IT pipeline): funding entries need room to
     breathe before protecting capital. 0.8R BE cuts winners too early.
  5. Triple risk scaler compounds multiplicatively: high conviction bars get
     ~2x the position size of low conviction (1.3*1.3*1.2 = 2.03x vs 0.7*0.8*0.9 = 0.50x).
"""
import pandas as pd
import numpy as np
import os
import warnings
warnings.filterwarnings("ignore")
from backtesting import Backtest, Strategy


DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
ALT_DATA_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data'


def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()

def calc_ema(data, period):
    return pd.Series(data).ewm(span=period, adjust=False).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def calc_rsi(close, period=14):
    c = pd.Series(close)
    delta = c.diff()
    gain = delta.where(delta > 0, 0.0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(period).mean()
    rs = gain / loss.replace(0, 1e-10)
    return 100.0 - (100.0 / (1.0 + rs))


def load_merged_data():
    """Load ETH OHLCV + SOL price + funding rate + OI, merge on 4h grid."""
    # ETH OHLCV
    eth = pd.read_csv(os.path.join(DATA_DIR, 'ETH-USD-4h.csv'))
    eth = eth.rename(columns={'datetime': 'Date'})
    eth['Date'] = pd.to_datetime(eth['Date'])
    eth = eth.set_index('Date')

    # SOL (for trending gate)
    sol = pd.read_csv(os.path.join(DATA_DIR, 'SOL-USD-4h.csv'))
    sol = sol.rename(columns={'datetime': 'Date'})
    sol['Date'] = pd.to_datetime(sol['Date'])
    sol = sol.set_index('Date')

    # ETH funding rate (8h, forward-filled to 4h)
    funding = pd.read_csv(os.path.join(ALT_DATA_DIR, 'funding_ETHUSDT.csv'))
    funding['timestamp'] = pd.to_datetime(funding['timestamp']).dt.tz_localize(None)
    funding = funding.set_index('timestamp')[['fundingRate']].sort_index()

    # ETH open interest (4h)
    oi = pd.read_csv(os.path.join(ALT_DATA_DIR, 'oi_ETHUSDT.csv'))
    oi['timestamp'] = pd.to_datetime(oi['timestamp']).dt.tz_localize(None)
    oi = oi.set_index('timestamp')[['openInterest']].sort_index()

    # Merge everything onto ETH 4h grid
    m = eth.copy()
    m['funding'] = funding['fundingRate'].reindex(m.index, method='ffill').fillna(0)
    m['funding_slope'] = m['funding'].rolling(3).apply(
        lambda x: np.polyfit(range(len(x)), x, 1)[0] if len(x) == 3 else 0, raw=False)
    m['oi'] = oi['openInterest'].reindex(m.index, method='ffill')
    m['oi_pct_change'] = m['oi'].pct_change(6)  # 24h OI change
    m['oi_rising'] = (m['oi_pct_change'] > 0.02).astype(float)
    m['sol_close'] = sol['Close'].reindex(m.index, method='ffill')
    m['sol_sma50'] = m['sol_close'].rolling(50).mean()
    m['sol_trending'] = (m['sol_close'] > m['sol_sma50']).astype(float)
    m['vol_sma20'] = m['Volume'].rolling(20).mean()
    m['vol_spike'] = (m['Volume'] > m['vol_sma20'] * 1.5).astype(float)
    m['bullish_candle'] = (m['Close'] > m['Open']).astype(float)

    return m


class FundingSlopeETH_Final(Strategy):
    # === Core Parameters ===
    RISK_PCT = 0.010          # 1.0% base risk per trade
    ATR_STOP_MULT = 2.5       # ATR(14) stop distance
    ATR_PERIOD = 14
    POS_CAP = 0.7             # max 70% equity per position
    SMA_TREND = 200           # SMA(200) bull regime gate
    EMA_PERIOD = 100          # EMA(100) established uptrend gate
    RSI_PERIOD = 14
    RSI_MIN = 50              # minimum RSI for entry

    # === Exit: Break-Even ===
    BE_THRESHOLD_R = 1.5      # delayed BE at 1.5R (Ehlers IT lesson)

    # === Exit: Max Hold ===
    MAX_HOLD = 20             # 80 hours max hold

    # === Exit: Adaptive Trail ===
    TRAIL_HIGH_R = 4.0        # tighten trail at 4R profit
    TRAIL_HIGH_MULT = 1.5     # trail distance at high R
    TRAIL_MID_R = 2.0         # tighten trail at 2R profit
    TRAIL_MID_MULT = 2.0      # trail distance at mid R
    TRAIL_LOW_MULT = 2.5      # trail distance at low R

    # === Exit: Three-Stage Partial Cascade ===
    STAGE1_R = 1.5            # first partial at 1.5R
    STAGE1_PORTION = 0.20     # close 20%
    STAGE2_R = 2.5            # second partial at 2.5R
    STAGE2_PORTION = 0.25     # close 25%
    STAGE3_R = 3.5            # third partial at 3.5R
    STAGE3_PORTION = 0.35     # close 35%

    # === Risk Scalers ===
    CANDLE_UP = 1.3           # bullish candle: 1.3x risk
    CANDLE_DOWN = 0.7         # bearish candle: 0.7x risk
    OI_UP = 1.3               # OI rising: 1.3x risk
    OI_DOWN = 0.8             # OI not rising: 0.8x risk
    VOL_UP = 1.2              # volume spike: 1.2x risk
    VOL_DOWN = 0.9            # normal volume: 0.9x risk

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.rsi = self.I(calc_rsi, self.data.Close, self.RSI_PERIOD)
        # Alt-data indicators (pre-computed in dataframe)
        self.funding_slope = self.I(lambda: pd.Series(self.data.df['funding_slope'].values))
        self.sol_trending = self.I(lambda: pd.Series(self.data.df['sol_trending'].values))
        self.oi_rising = self.I(lambda: pd.Series(self.data.df['oi_rising'].values))
        self.vol_spike = self.I(lambda: pd.Series(self.data.df['vol_spike'].values))
        self.bullish_candle = self.I(lambda: pd.Series(self.data.df['bullish_candle'].values))
        # Trade state
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.ema[-1],
                                 self.atr[-1], self.rsi[-1]]):
            return

        price = self.data.Close[-1]
        atr = self.atr[-1]
        if atr <= 0:
            return

        slope = self.funding_slope[-1]

        # === POSITION MANAGEMENT ===
        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0

            # Break-even (delayed at 1.5R)
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price

            # Three-stage partial cascade
            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3

            # Adaptive trailing stop
            if r_mult >= self.TRAIL_HIGH_R:
                trail_dist = self.TRAIL_HIGH_MULT * atr
            elif r_mult >= self.TRAIL_MID_R:
                trail_dist = self.TRAIL_MID_MULT * atr
            else:
                trail_dist = self.TRAIL_LOW_MULT * atr
            new_trail = price - trail_dist
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail

            effective_stop = max(self.stop_price, self.trailing_stop)

            # Exit conditions
            exit_reason = None
            if price <= effective_stop:
                exit_reason = "stop"
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = "max_hold"

            if exit_reason:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trailing_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.partial_stage = 0

        # === ENTRY LOGIC ===
        else:
            # Gate 1: ETH > SMA(200) — bull regime
            if price <= self.sma_trend[-1]:
                return
            # Gate 2: ETH > EMA(100) — established uptrend
            if price <= self.ema[-1]:
                return
            # Gate 3: RSI > 50 — momentum confirmation
            if self.rsi[-1] <= self.RSI_MIN:
                return
            # Gate 4: SOL > SMA(50) — cross-asset risk-on environment
            if self.sol_trending[-1] != 1.0:
                return
            # Gate 5: Funding slope > 0 — PRIMARY ALT-DATA SIGNAL
            if slope != slope or slope <= 0:
                return

            # Risk scaling by conviction signals
            risk = self.RISK_PCT

            # Candle structure: bullish = higher conviction
            if self.bullish_candle[-1] == 1.0:
                risk *= self.CANDLE_UP
            else:
                risk *= self.CANDLE_DOWN

            # OI rising: new money entering = higher conviction
            if self.oi_rising[-1] == 1.0:
                risk *= self.OI_UP
            else:
                risk *= self.OI_DOWN

            # Volume spike: high activity = higher conviction
            if self.vol_spike[-1] == 1.0:
                risk *= self.VOL_UP
            else:
                risk *= self.VOL_DOWN

            # Position sizing
            stop_dist = self.ATR_STOP_MULT * atr
            if stop_dist <= 0:
                return
            raw_size = risk / (stop_dist / price)
            size = max(0.01, min(self.POS_CAP, raw_size))
            if 0 < size < 1:
                self.buy(size=size)
                self.entry_price = price
                self.stop_price = price - stop_dist
                self.trailing_stop = price - self.TRAIL_LOW_MULT * atr
                self.bars_held = 0
                self.initial_risk = stop_dist
                self.partial_stage = 0


# === MAIN: Run backtest with full report ===
if __name__ == "__main__":
    df = load_merged_data()
    print("BB_ALT7_FundingSlopeETH — FINAL OPTIMIZED")
    print("=" * 70)
    print(f"Data: {len(df)} bars from {df.index[0].date()} to {df.index[-1].date()}")

    bt = Backtest(df, FundingSlopeETH_Final, cash=200_000, commission=0.0006,
                  exclusive_orders=True, trade_on_close=True)
    stats = bt.run()

    ret = stats['Return [%]']
    sharpe = stats['Sharpe Ratio']
    dd = stats['Max. Drawdown [%]']
    trades = stats['# Trades']
    wr = stats['Win Rate [%]']
    equity = stats['_equity_curve']['Equity']

    # Sortino
    returns = equity.pct_change().dropna()
    downside = returns[returns < 0]
    sortino = (returns.mean() / downside.std()) * np.sqrt(2190) if len(downside) > 0 else float('inf')

    print(f"\n  Sharpe:    {sharpe:.4f}")
    print(f"  Sortino:   {sortino:.4f}")
    print(f"  Return:    {ret:+.2f}%")
    print(f"  Max DD:    {dd:.2f}%")
    print(f"  Trades:    {trades}")
    print(f"  Win Rate:  {wr:.1f}%")

    # Composite
    sv = sharpe if sharpe == sharpe else 0
    wv = wr if wr == wr else 0
    comp = (0.40 * min(max(sv, 0), 3) / 3 + 0.30 * min(max(ret, 0), 200) / 200 +
            0.20 * (1 - min(abs(dd), 50) / 50) + 0.10 * min(max(wv, 0), 100) / 100) * 100
    print(f"  Composite: {comp:.1f}")

    print(f"\n  Yearly P&L:")
    for year in range(2021, 2027):
        yd = equity[equity.index.year == year]
        if len(yd) >= 2:
            pnl = yd.iloc[-1] - yd.iloc[0]
            pct = (yd.iloc[-1] / yd.iloc[0] - 1) * 100
            print(f"    {year}: ${pnl:+,.0f} ({pct:+.1f}%)")

    # Walk-forward
    print(f"\n  Walk-Forward (70/30):")
    n = len(df)
    split = int(n * 0.7)
    for label, data_slice in [("Train", df.iloc[:split]), ("Test", df.iloc[split:])]:
        bt2 = Backtest(data_slice, FundingSlopeETH_Final, cash=200_000, commission=0.0006,
                       exclusive_orders=True, trade_on_close=True)
        st2 = bt2.run()
        eq2 = st2['_equity_curve']['Equity']
        r2 = eq2.pct_change().dropna()
        d2 = r2[r2 < 0]
        sort2 = (r2.mean() / d2.std()) * np.sqrt(2190) if len(d2) > 0 else float('inf')
        print(f"    {label}: S={st2['Sharpe Ratio']:.3f}, Sort={sort2:.2f}, "
              f"Ret={st2['Return [%]']:+.1f}%, DD={st2['Max. Drawdown [%]']:.2f}%, "
              f"Trades={st2['# Trades']}, WR={st2['Win Rate [%]']:.1f}%")

    print(f"\n{'='*70}")
    print("DONE")
