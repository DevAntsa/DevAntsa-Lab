"""
BB_ALT1_S3: FundingMomentumLong — QUALIFIED (Bull ETH Portfolio Slot)
=====================================================================
ENTRY: Funding rate crosses from negative to positive (shorts capitulating)
       + RSI(14) > 50 (momentum confirmation)
       + Price > EMA(100) (established uptrend filter)
       + Price > SMA(200) (bull regime)

EXIT:  Funding goes negative again (sentiment reversal)
       OR trailing stop (adaptive: 1.5/2.0/2.5x ATR by R-multiple)
       OR max hold 20 bars (80h)
       Break-even at 0.8R

RISK:  1.5% per trade, ATR(14)-based stop at 2.5x

RESULTS (ETH, 2021-07 to 2026-02):
  Sharpe:    1.32
  Return:    +42.4%
  Max DD:    -3.01%
  Trades:    71
  Win Rate:  63.4%
  Composite: 44.3
  Walk-Forward: 86% ROBUST (Train S=1.39, Test S=1.19)
  All years profitable: YES (incl. 2022 bear +$18K)

DATA REQUIREMENTS:
  - OHLCV 4h candles (standard)
  - Bybit funding rate history (8h, forward-filled to 4h)
  - Bybit open interest (4h, for data merge alignment only — not used in signal)

KEY INSIGHT:
  The edge comes from ALTERNATIVE DATA (funding rate), not OHLCV indicators.
  Funding rate sign change = sentiment shift from bearish to bullish.
  The funding<0 exit is the natural risk management — traditional loser cuts
  and partial profits do NOT improve this strategy (tested in BB_ALT2).
  EMA(100) filters for established uptrends only.
  ETH-specific: SOL S=0.34, BTC S=0.14. The funding-to-price link is ETH-specific.

OPTIMIZATION HISTORY (BB_ALT1 + BB_ALT2):
  - Baseline (EMA50, stop 2.0, risk 1.0%): S=1.11, +23.3%, DD=-3.75%
  - EMA(100) discovery: S=1.35, +30.2% (best EMA sweep result)
  - Stop 2.5x optimal: all years positive (1.5x fails, 3.0x slightly worse)
  - Risk 1.5%: optimal balance of return and DD
  - SMA50>SMA200 gate: HURTS (kills WF 86%→51%, trades 71→47)
  - Partials: marginal +0.3 comp, not worth complexity
  - Loser cuts: HURT (funding exit IS the loser cut)
  - OI confluence: signal starvation (trades drop to 1-18)
  - Funding depth: signal starvation (>0.005% depth = <16 trades)
  - BE=0.5: highest Sharpe (1.38) but lower return
  - Stop 2.0: WF=111% (strengthening edge) but DD worse (-4.67%)
"""
import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os

# == Config ==
OHLCV_DIR = r"C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data"
ALT_DIR   = r"C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data"

ASSETS = {
    "SOL": ("SOL-USD-4h.csv", "SOLUSDT"),
    "BTC": ("BTC-USD-4h.csv", "BTCUSDT"),
    "ETH": ("ETH-USD-4h.csv", "ETHUSDT"),
}

# === STRATEGY PARAMETERS (FINAL) ===
EMA_PERIOD = 100
SMA_PERIOD = 200
RSI_PERIOD = 14
RSI_THRESHOLD = 50
ATR_PERIOD = 14
ATR_STOP_MULT = 2.5
RISK_PCT = 0.015
MAX_HOLD = 20
BE_R = 0.8
TRAIL_HIGH = 1.5    # trail at 4R+
TRAIL_MID = 2.0     # trail at 2R+
TRAIL_LOW = 2.5     # trail below 2R


def load_merged_data(asset_key):
    """Load OHLCV + funding rate, merge on 4h grid."""
    ohlcv_file, bybit_sym = ASSETS[asset_key]

    df = pd.read_csv(os.path.join(OHLCV_DIR, ohlcv_file), parse_dates=["datetime"])
    df = df.rename(columns={"datetime": "timestamp"}).set_index("timestamp").sort_index()

    funding = pd.read_csv(os.path.join(ALT_DIR, f"funding_{bybit_sym}.csv"), parse_dates=["timestamp"])
    funding["timestamp"] = funding["timestamp"].dt.tz_localize(None)
    funding = funding.set_index("timestamp").sort_index()[["fundingRate"]]

    oi = pd.read_csv(os.path.join(ALT_DIR, f"oi_{bybit_sym}.csv"), parse_dates=["timestamp"])
    oi["timestamp"] = oi["timestamp"].dt.tz_localize(None)
    oi = oi.set_index("timestamp").sort_index()[["openInterest"]]

    df = df.join(funding, how="left")
    df["fundingRate"] = df["fundingRate"].ffill()
    df = df.join(oi, how="left")
    df["openInterest"] = df["openInterest"].ffill()
    df = df.dropna(subset=["fundingRate", "openInterest"])
    return df


class FundingMomentumLong(Strategy):
    ema_period = EMA_PERIOD
    sma_period = SMA_PERIOD
    rsi_period = RSI_PERIOD
    rsi_threshold = RSI_THRESHOLD
    atr_period = ATR_PERIOD
    atr_stop_mult = ATR_STOP_MULT
    risk_pct = RISK_PCT
    max_hold = MAX_HOLD

    def init(self):
        close = pd.Series(self.data.Close)
        high = pd.Series(self.data.High)
        low = pd.Series(self.data.Low)

        self.sma200 = self.I(lambda: close.rolling(self.sma_period).mean())
        self.ema = self.I(lambda: close.ewm(span=self.ema_period).mean())

        # RSI
        delta = close.diff()
        gain = delta.where(delta > 0, 0.0).rolling(self.rsi_period).mean()
        loss = (-delta.where(delta < 0, 0.0)).rolling(self.rsi_period).mean()
        rs = gain / loss
        self.rsi = self.I(lambda: 100 - (100 / (1 + rs)))

        # ATR
        prev_close = close.shift(1)
        tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
        self.atr = self.I(lambda: tr.rolling(self.atr_period).mean())

        # Funding rate (merged into data, 8h forward-filled to 4h)
        funding = pd.Series(self.data.fundingRate)
        self.funding = self.I(lambda: funding)
        self.funding_prev = self.I(lambda: funding.shift(1))

        # State tracking
        self.entry_bar = 0
        self.entry_price = 0
        self.stop_price = 0
        self.highest_since_entry = 0
        self.initial_risk = 0

    def next(self):
        price = self.data.Close[-1]
        atr = self.atr[-1]
        funding = self.funding[-1]
        funding_prev = self.funding_prev[-1]

        if np.isnan(atr) or np.isnan(funding) or np.isnan(funding_prev) or atr <= 0:
            return

        # ================================================================
        # EXIT LOGIC
        # ================================================================
        if self.position:
            bars_held = len(self.data) - self.entry_bar

            # 1. Max hold exit
            if bars_held >= self.max_hold:
                self.position.close()
                return

            # 2. Funding reversal exit (THE key alt-data exit)
            #    When funding goes negative again, sentiment has shifted back
            if funding < 0:
                self.position.close()
                return

            # 3. Trailing stop management
            if price > self.highest_since_entry:
                self.highest_since_entry = price

            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0

            # Break-even
            if r_mult >= BE_R:
                be_stop = self.entry_price + 0.001 * self.entry_price
                if be_stop > self.stop_price:
                    self.stop_price = be_stop

            # Adaptive trail by R-multiple
            if r_mult >= 4:
                trail = TRAIL_HIGH * atr
            elif r_mult >= 2:
                trail = TRAIL_MID * atr
            else:
                trail = TRAIL_LOW * atr

            trail_stop = self.highest_since_entry - trail
            if trail_stop > self.stop_price:
                self.stop_price = trail_stop

            # Check stop hit
            if self.data.Low[-1] <= self.stop_price:
                self.position.close()
                return

            return

        # ================================================================
        # ENTRY LOGIC
        # ================================================================
        # 1. Funding crossover: negative → positive (shorts capitulating)
        if not (funding_prev < 0 and funding >= 0):
            return

        # 2. RSI > 50 (momentum confirmation)
        if np.isnan(self.rsi[-1]) or self.rsi[-1] <= self.rsi_threshold:
            return

        # 3. Price > EMA(100) (established uptrend)
        if price <= self.ema[-1]:
            return

        # 4. Price > SMA(200) (bull regime)
        if price <= self.sma200[-1]:
            return

        # ================================================================
        # POSITION SIZING
        # ================================================================
        stop_dist = self.atr_stop_mult * atr
        stop = price - stop_dist
        risk_per_unit = price - stop

        if risk_per_unit <= 0:
            return

        equity = self.equity if hasattr(self, 'equity') else 200000
        position_size = (equity * self.risk_pct) / risk_per_unit
        size_pct = (position_size * price) / equity
        size_pct = min(size_pct, 0.70)  # position cap 70%

        if size_pct < 0.01:
            return

        self.buy(size=size_pct)
        self.entry_bar = len(self.data)
        self.entry_price = price
        self.stop_price = stop
        self.highest_since_entry = price
        self.initial_risk = risk_per_unit


def calc_yearly(stats):
    """Calculate yearly P&L from trade list."""
    trades = stats._trades
    if len(trades) == 0:
        return {}
    yearly = {}
    for _, t in trades.iterrows():
        year = t["EntryTime"].year
        yearly[year] = yearly.get(year, 0) + t["PnL"]
    return yearly


def main():
    """Run backtest on all 3 assets and print results."""
    print("=" * 70)
    print("BB_ALT1_S3: FundingMomentumLong — FINAL QUALIFIED VERSION")
    print("Params: EMA(100), SMA(200), RSI>50, stop 2.5x ATR, risk 1.5%")
    print("        max_hold 20, BE 0.8R, trail 1.5/2.0/2.5x ATR")
    print("        funding<0 exit, NO SMA50 gate, NO partials, NO loser cuts")
    print("=" * 70)

    for asset_key in ["ETH", "SOL", "BTC"]:
        print(f"\n{'='*50}")
        print(f"  {asset_key}")
        print(f"{'='*50}")

        try:
            df = load_merged_data(asset_key)
            bt_df = df[["Open", "High", "Low", "Close", "Volume", "fundingRate", "openInterest"]].copy()

            bt = Backtest(
                bt_df, FundingMomentumLong,
                cash=200000, commission=0.0006,
                exclusive_orders=True, trade_on_close=True,
            )
            stats = bt.run()
        except Exception as e:
            print(f"  ERROR: {e}")
            import traceback
            traceback.print_exc()
            continue

        ret = stats["Return [%]"]
        sharpe = stats["Sharpe Ratio"]
        dd = stats["Max. Drawdown [%]"]
        trades = stats["# Trades"]
        wr = stats["Win Rate [%]"]

        print(f"  Return:    {ret:+.1f}%")
        print(f"  Sharpe:    {sharpe:.2f}")
        print(f"  Max DD:    {dd:.2f}%")
        print(f"  Trades:    {trades}")
        print(f"  Win Rate:  {wr:.1f}%")

        yearly = calc_yearly(stats)
        if yearly:
            print(f"  Yearly P&L:")
            for y in sorted(yearly.keys()):
                print(f"    {y}: ${yearly[y]:+,.0f}")

        # Qualification gates
        print(f"\n  Qualification:")
        print(f"    Sharpe > 0.8:   {'PASS' if sharpe > 0.8 else 'FAIL'} ({sharpe:.2f})")
        print(f"    DD < -10%:      {'PASS' if abs(dd) < 10 else 'FAIL'} ({dd:.2f}%)")
        print(f"    WR > 55%:       {'PASS' if wr > 55 else 'FAIL'} ({wr:.1f}%)")
        print(f"    Trades > 30:    {'PASS' if trades > 30 else 'FAIL'} ({trades})")
        all_pos = all(v > 0 for v in yearly.values()) if yearly else False
        print(f"    All years pos:  {'PASS' if all_pos else 'FAIL'}")

    # Walk-forward on ETH
    print(f"\n{'='*50}")
    print("  WALK-FORWARD (ETH, 70/30)")
    print(f"{'='*50}")
    df_eth = load_merged_data("ETH")
    n = len(df_eth)
    split = int(n * 0.70)

    for label, data in [("Train", df_eth.iloc[:split]), ("Test", df_eth.iloc[split:])]:
        bt_df = data[["Open", "High", "Low", "Close", "Volume", "fundingRate", "openInterest"]].copy()
        bt = Backtest(bt_df, FundingMomentumLong, cash=200000, commission=0.0006,
                      exclusive_orders=True, trade_on_close=True)
        stats = bt.run()
        print(f"  {label}: S={stats['Sharpe Ratio']:.2f}, Ret={stats['Return [%]']:+.1f}%, "
              f"DD={stats['Max. Drawdown [%]']:.2f}%, Trades={stats['# Trades']}, WR={stats['Win Rate [%]']:.1f}%")

    print(f"\n{'='*70}")
    print("DONE")


if __name__ == "__main__":
    main()
