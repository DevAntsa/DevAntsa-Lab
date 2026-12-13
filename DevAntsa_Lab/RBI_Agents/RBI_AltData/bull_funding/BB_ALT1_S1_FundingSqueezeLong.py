"""
BB_ALT1_S1: Funding Squeeze Long
=================================
ENTRY: Funding rate < -0.03% (shorts paying longs heavily)
       + Price > SMA(200) (bull regime)
       + OI rising over last 3 funding periods (new money entering)
       → Crowded short thesis: extreme negative funding = squeeze incoming

EXIT:  Funding normalizes > 0% OR trailing stop OR max hold 10 bars (40h)
RISK:  1.5% per trade, ATR(14)-based stop at 2.5x

Data: Bybit funding (8h) + OI (4h) merged onto OHLCV 4h bars.
Funding is forward-filled to 4h bars (value changes every 8h).
"""
import pandas as pd
import numpy as np
import sys, os, importlib.util

# == Load backtesting.py ==
from backtesting import Backtest, Strategy

# == Config ==
OHLCV_DIR = r"C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data"
ALT_DIR   = r"C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data"
OUT_DIR   = r"C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\bull_funding"

ASSETS = {
    "SOL": ("SOL-USD-4h.csv", "SOLUSDT"),
    "BTC": ("BTC-USD-4h.csv", "BTCUSDT"),
    "ETH": ("ETH-USD-4h.csv", "ETHUSDT"),
}

# Strategy params
FUNDING_THRESHOLD = -0.0003   # -0.03% (funding is in decimal)
OI_LOOKBACK = 6               # 6 x 4h = 24h OI lookback for "rising" check
OI_RISE_PCT = 0.05            # OI must rise 5% over lookback
SMA_PERIOD = 200
ATR_PERIOD = 14
ATR_STOP_MULT = 2.5
RISK_PCT = 0.015
MAX_HOLD = 10                 # 10 bars = 40h
TRAIL_MULT_HIGH = 2.0         # trail at 4R+
TRAIL_MULT_MID = 2.5          # trail at 2R+
TRAIL_MULT_LOW = 3.0          # trail below 2R
BE_R = 0.8                    # break-even at 0.8R


def load_merged_data(asset_key):
    """Load OHLCV + funding + OI, merge on 4h grid."""
    ohlcv_file, bybit_sym = ASSETS[asset_key]

    # OHLCV
    df = pd.read_csv(os.path.join(OHLCV_DIR, ohlcv_file), parse_dates=["datetime"])
    df = df.rename(columns={"datetime": "timestamp"})
    df = df.set_index("timestamp").sort_index()

    # Funding (8h) — forward-fill to 4h
    funding = pd.read_csv(os.path.join(ALT_DIR, f"funding_{bybit_sym}.csv"), parse_dates=["timestamp"])
    funding["timestamp"] = funding["timestamp"].dt.tz_localize(None)  # strip UTC
    funding = funding.set_index("timestamp").sort_index()
    funding = funding[["fundingRate"]]

    # OI (4h)
    oi = pd.read_csv(os.path.join(ALT_DIR, f"oi_{bybit_sym}.csv"), parse_dates=["timestamp"])
    oi["timestamp"] = oi["timestamp"].dt.tz_localize(None)  # strip UTC
    oi = oi.set_index("timestamp").sort_index()
    oi = oi[["openInterest"]]

    # Merge — reindex funding to 4h grid with forward fill
    df = df.join(funding, how="left")
    df["fundingRate"] = df["fundingRate"].ffill()

    df = df.join(oi, how="left")
    df["openInterest"] = df["openInterest"].ffill()

    # Drop rows before alt data starts
    df = df.dropna(subset=["fundingRate", "openInterest"])

    return df


class FundingSqueezeLong(Strategy):
    # Parameters
    funding_threshold = FUNDING_THRESHOLD
    oi_lookback = OI_LOOKBACK
    oi_rise_pct = OI_RISE_PCT
    sma_period = SMA_PERIOD
    atr_period = ATR_PERIOD
    atr_stop_mult = ATR_STOP_MULT
    risk_pct = RISK_PCT
    max_hold = MAX_HOLD

    def init(self):
        close = pd.Series(self.data.Close)
        high = pd.Series(self.data.High)
        low = pd.Series(self.data.Low)

        self.sma200 = self.I(lambda: close.rolling(self.sma_period).mean())

        # ATR
        prev_close = close.shift(1)
        tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
        self.atr = self.I(lambda: tr.rolling(self.atr_period).mean())

        # Funding rate (already merged into data)
        self.funding = self.I(lambda: pd.Series(self.data.fundingRate))

        # OI and OI change
        oi = pd.Series(self.data.openInterest)
        self.oi_pct_change = self.I(lambda: oi.pct_change(self.oi_lookback))

        # Tracking
        self.entry_bar = 0
        self.entry_price = 0
        self.stop_price = 0
        self.highest_since_entry = 0
        self.initial_risk = 0

    def next(self):
        price = self.data.Close[-1]
        atr = self.atr[-1]
        funding = self.funding[-1]

        if np.isnan(atr) or np.isnan(funding) or atr <= 0:
            return

        # == EXIT LOGIC ==
        if self.position:
            bars_held = len(self.data) - self.entry_bar

            # Max hold exit
            if bars_held >= self.max_hold:
                self.position.close()
                return

            # Funding normalization exit (squeeze is done)
            if funding > 0:
                self.position.close()
                return

            # Trail stop management
            if price > self.highest_since_entry:
                self.highest_since_entry = price

            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0

            # Break-even
            if r_mult >= BE_R:
                be_stop = self.entry_price + 0.001 * self.entry_price
                if be_stop > self.stop_price:
                    self.stop_price = be_stop

            # Adaptive trail
            if r_mult >= 4:
                trail = TRAIL_MULT_HIGH * atr
            elif r_mult >= 2:
                trail = TRAIL_MULT_MID * atr
            else:
                trail = TRAIL_MULT_LOW * atr

            trail_stop = self.highest_since_entry - trail
            if trail_stop > self.stop_price:
                self.stop_price = trail_stop

            # Check stop
            if self.data.Low[-1] <= self.stop_price:
                self.position.close()
                return

            return

        # == ENTRY LOGIC ==
        # 1. Funding rate must be extremely negative (shorts paying longs)
        if funding >= self.funding_threshold:
            return

        # 2. Bull regime: price above SMA200
        if price <= self.sma200[-1]:
            return

        # 3. OI rising (new money entering during negative funding = squeeze fuel)
        oi_change = self.oi_pct_change[-1]
        if np.isnan(oi_change) or oi_change < self.oi_rise_pct:
            return

        # ENTRY
        stop_dist = self.atr_stop_mult * atr
        stop = price - stop_dist
        risk_per_unit = price - stop

        if risk_per_unit <= 0:
            return

        equity = self.equity if hasattr(self, 'equity') else 200000
        position_size = (equity * self.risk_pct) / risk_per_unit
        size_pct = (position_size * price) / equity
        size_pct = min(size_pct, 0.70)  # cap at 70%

        if size_pct < 0.01:
            return

        self.buy(size=size_pct)
        self.entry_bar = len(self.data)
        self.entry_price = price
        self.stop_price = stop
        self.highest_since_entry = price
        self.initial_risk = risk_per_unit


def run_backtest(asset_key):
    """Run backtest for a single asset."""
    df = load_merged_data(asset_key)

    # backtesting.py needs datetime index with OHLCV columns
    bt_df = df[["Open", "High", "Low", "Close", "Volume", "fundingRate", "openInterest"]].copy()

    bt = Backtest(
        bt_df,
        FundingSqueezeLong,
        cash=200000,
        commission=0.0006,
        exclusive_orders=True,
        trade_on_close=True,
    )

    stats = bt.run()
    return stats, df


def calc_yearly(stats, df):
    """Calculate yearly P&L."""
    trades = stats._trades
    if len(trades) == 0:
        return {}
    yearly = {}
    for _, t in trades.iterrows():
        year = t["EntryTime"].year
        pnl = t["PnL"]
        yearly[year] = yearly.get(year, 0) + pnl
    return yearly


def main():
    print("=" * 70)
    print("BB_ALT1_S1: FundingSqueezeLong")
    print("=" * 70)

    for asset_key in ["SOL", "BTC", "ETH"]:
        print(f"\n{'='*50}")
        print(f"  {asset_key}")
        print(f"{'='*50}")

        try:
            stats, df = run_backtest(asset_key)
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

        if trades > 0:
            yearly = calc_yearly(stats, df)
            print(f"  Yearly P&L:")
            for y in sorted(yearly.keys()):
                print(f"    {y}: ${yearly[y]:+,.0f}")

        # Funding rate distribution at entry times
        trade_data = stats._trades
        if len(trade_data) > 0:
            print(f"\n  Funding rate stats at entry:")
            # We can't easily get funding at entry from backtesting.py trades
            # but the summary above tells the story

        print()

    print("\n" + "=" * 70)
    print("DONE")


if __name__ == "__main__":
    main()
