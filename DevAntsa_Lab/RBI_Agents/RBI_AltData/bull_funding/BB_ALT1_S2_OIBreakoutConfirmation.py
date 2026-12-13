"""
BB_ALT1_S2: OI Breakout Confirmation
=====================================
ENTRY: Price breaks 20-bar Donchian high
       + OI increases >10% in last 12h (3 bars on 4h)
       + Funding positive (longs willing to pay = conviction)
       → Real breakouts have rising OI; fakeouts have falling OI

EXIT:  OI drops >15% from peak since entry (conviction leaving)
       OR trailing stop OR max hold 30 bars (120h)
RISK:  1.5% per trade, ATR(14)-based stop at 2.5x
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

# Strategy params
DONCHIAN_PERIOD = 20
OI_LOOKBACK = 3              # 3 x 4h = 12h
OI_RISE_PCT = 0.10           # OI must rise 10% over 12h
OI_DROP_EXIT = 0.15          # exit if OI drops 15% from peak
SMA_PERIOD = 200
ATR_PERIOD = 14
ATR_STOP_MULT = 2.5
RISK_PCT = 0.015
MAX_HOLD = 30
TRAIL_MULT_HIGH = 2.0
TRAIL_MULT_MID = 2.5
TRAIL_MULT_LOW = 3.0
BE_R = 0.8


def load_merged_data(asset_key):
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


class OIBreakoutConfirmation(Strategy):
    donchian_period = DONCHIAN_PERIOD
    oi_lookback = OI_LOOKBACK
    oi_rise_pct = OI_RISE_PCT
    oi_drop_exit = OI_DROP_EXIT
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
        self.donchian_high = self.I(lambda: high.rolling(self.donchian_period).max().shift(1))

        prev_close = close.shift(1)
        tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
        self.atr = self.I(lambda: tr.rolling(self.atr_period).mean())

        self.funding = self.I(lambda: pd.Series(self.data.fundingRate))

        oi = pd.Series(self.data.openInterest)
        self.oi = self.I(lambda: oi)
        self.oi_pct_change = self.I(lambda: oi.pct_change(self.oi_lookback))

        self.entry_bar = 0
        self.entry_price = 0
        self.stop_price = 0
        self.highest_since_entry = 0
        self.initial_risk = 0
        self.peak_oi = 0

    def next(self):
        price = self.data.Close[-1]
        atr = self.atr[-1]
        funding = self.funding[-1]
        current_oi = self.oi[-1]

        if np.isnan(atr) or np.isnan(funding) or atr <= 0:
            return

        # == EXIT LOGIC ==
        if self.position:
            bars_held = len(self.data) - self.entry_bar

            if bars_held >= self.max_hold:
                self.position.close()
                return

            # OI conviction exit: if OI drops >15% from peak, conviction is leaving
            if current_oi > self.peak_oi:
                self.peak_oi = current_oi

            if self.peak_oi > 0:
                oi_drawdown = (self.peak_oi - current_oi) / self.peak_oi
                if oi_drawdown > self.oi_drop_exit:
                    self.position.close()
                    return

            # Trail stop management
            if price > self.highest_since_entry:
                self.highest_since_entry = price

            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0

            if r_mult >= BE_R:
                be_stop = self.entry_price + 0.001 * self.entry_price
                if be_stop > self.stop_price:
                    self.stop_price = be_stop

            if r_mult >= 4:
                trail = TRAIL_MULT_HIGH * atr
            elif r_mult >= 2:
                trail = TRAIL_MULT_MID * atr
            else:
                trail = TRAIL_MULT_LOW * atr

            trail_stop = self.highest_since_entry - trail
            if trail_stop > self.stop_price:
                self.stop_price = trail_stop

            if self.data.Low[-1] <= self.stop_price:
                self.position.close()
                return
            return

        # == ENTRY LOGIC ==
        # 1. Donchian breakout
        if np.isnan(self.donchian_high[-1]):
            return
        if price <= self.donchian_high[-1]:
            return

        # 2. Bull regime
        if price <= self.sma200[-1]:
            return

        # 3. OI rising (conviction entering)
        oi_change = self.oi_pct_change[-1]
        if np.isnan(oi_change) or oi_change < self.oi_rise_pct:
            return

        # 4. Funding positive (longs willing to pay = bullish conviction)
        if funding <= 0:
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
        size_pct = min(size_pct, 0.70)
        if size_pct < 0.01:
            return

        self.buy(size=size_pct)
        self.entry_bar = len(self.data)
        self.entry_price = price
        self.stop_price = stop
        self.highest_since_entry = price
        self.initial_risk = risk_per_unit
        self.peak_oi = current_oi


def calc_yearly(stats):
    trades = stats._trades
    if len(trades) == 0:
        return {}
    yearly = {}
    for _, t in trades.iterrows():
        year = t["EntryTime"].year
        yearly[year] = yearly.get(year, 0) + t["PnL"]
    return yearly


def main():
    print("=" * 70)
    print("BB_ALT1_S2: OIBreakoutConfirmation")
    print("=" * 70)

    for asset_key in ["SOL", "BTC", "ETH"]:
        print(f"\n{'='*50}")
        print(f"  {asset_key}")
        print(f"{'='*50}")

        try:
            df = load_merged_data(asset_key)
            bt_df = df[["Open", "High", "Low", "Close", "Volume", "fundingRate", "openInterest"]].copy()

            bt = Backtest(bt_df, OIBreakoutConfirmation,
                         cash=200000, commission=0.0006,
                         exclusive_orders=True, trade_on_close=True)
            stats = bt.run()
        except Exception as e:
            print(f"  ERROR: {e}")
            import traceback
            traceback.print_exc()
            continue

        print(f"  Return:    {stats['Return [%]']:+.1f}%")
        print(f"  Sharpe:    {stats['Sharpe Ratio']:.2f}")
        print(f"  Max DD:    {stats['Max. Drawdown [%]']:.2f}%")
        print(f"  Trades:    {stats['# Trades']}")
        print(f"  Win Rate:  {stats['Win Rate [%]']:.1f}%")

        if stats["# Trades"] > 0:
            yearly = calc_yearly(stats)
            print(f"  Yearly P&L:")
            for y in sorted(yearly.keys()):
                print(f"    {y}: ${yearly[y]:+,.0f}")

    print("\n" + "=" * 70 + "\nDONE")


if __name__ == "__main__":
    main()
