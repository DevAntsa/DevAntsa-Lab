"""
BB_ALT1_S3: Funding Momentum Long
===================================
ENTRY: Funding rate crosses from negative to positive (shorts capitulating)
       + RSI(14) > 50 (momentum confirmation)
       + Price > EMA(50) (trend filter)
       → Funding sign change = sentiment shift from bearish to bullish

EXIT:  Funding goes negative again (sentiment reversal)
       OR trailing stop OR max hold 20 bars (80h)
RISK:  1.0% per trade, ATR(14)-based stop at 2.0x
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
RSI_PERIOD = 14
RSI_THRESHOLD = 50
EMA_PERIOD = 50
SMA_PERIOD = 200
ATR_PERIOD = 14
ATR_STOP_MULT = 2.0
RISK_PCT = 0.010
MAX_HOLD = 20
TRAIL_MULT_HIGH = 1.5
TRAIL_MULT_MID = 2.0
TRAIL_MULT_LOW = 2.5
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


class FundingMomentumLong(Strategy):
    rsi_period = RSI_PERIOD
    rsi_threshold = RSI_THRESHOLD
    ema_period = EMA_PERIOD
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
        self.ema50 = self.I(lambda: close.ewm(span=self.ema_period).mean())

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

        # Funding
        funding = pd.Series(self.data.fundingRate)
        self.funding = self.I(lambda: funding)
        self.funding_prev = self.I(lambda: funding.shift(1))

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

        # == EXIT LOGIC ==
        if self.position:
            bars_held = len(self.data) - self.entry_bar

            if bars_held >= self.max_hold:
                self.position.close()
                return

            # Funding reversal exit (sentiment shifted back to bearish)
            if funding < 0:
                self.position.close()
                return

            # Trail stop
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
        # 1. Funding crossover: negative -> positive (shorts capitulating)
        if not (funding_prev < 0 and funding >= 0):
            return

        # 2. RSI > 50 (momentum confirmation)
        if np.isnan(self.rsi[-1]) or self.rsi[-1] <= self.rsi_threshold:
            return

        # 3. Price > EMA50 (trend filter)
        if price <= self.ema50[-1]:
            return

        # 4. Bull regime: price > SMA200
        if price <= self.sma200[-1]:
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
    print("BB_ALT1_S3: FundingMomentumLong")
    print("=" * 70)

    for asset_key in ["SOL", "BTC", "ETH"]:
        print(f"\n{'='*50}")
        print(f"  {asset_key}")
        print(f"{'='*50}")

        try:
            df = load_merged_data(asset_key)
            bt_df = df[["Open", "High", "Low", "Close", "Volume", "fundingRate", "openInterest"]].copy()

            bt = Backtest(bt_df, FundingMomentumLong,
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
