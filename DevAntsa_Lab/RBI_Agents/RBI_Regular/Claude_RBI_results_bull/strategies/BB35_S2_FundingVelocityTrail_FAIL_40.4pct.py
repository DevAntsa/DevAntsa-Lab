"""
BB35_S2_FundingVelocityTrail (Cat A #3 - Profit Retention)
Base: BB_ALT1_S3 FundingMomentumLong (ETH 4h, S=1.32, +42.4%, WF 86%).
Innovation: RSI velocity-decay trail — tighten trailing stop aggressively when
RSI velocity (RSI delta over 3 bars) drops below 70% of peak-velocity since entry.

Rationale: Live CFT Trade #1 (Apr 6-7) FundingMomentumLong captured 0% of a
+2.73% ETH move because the slow adaptive trail left stop at breakeven while
ETH retraced. Trade #8 (Apr 15) similarly captured only 30%. The common signature:
RSI momentum STALLED before price reversed. A velocity-aware trail can detect
the stall and tighten the stop BEFORE the retrace arrives.
"""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy

OHLCV_DIR = r"C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data"
ALT_DIR = r"C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data"

ASSETS = {
    "SOL": ("SOL-USD-4h.csv", "SOLUSDT"),
    "BTC": ("BTC-USD-4h.csv", "BTCUSDT"),
    "ETH": ("ETH-USD-4h.csv", "ETHUSDT"),
}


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


class FundingVelocityTrail(Strategy):
    # Base params (from BB_ALT1_S3)
    EMA_PERIOD = 100
    SMA_PERIOD = 200
    RSI_PERIOD = 14
    RSI_THRESHOLD = 50
    ATR_PERIOD = 14
    ATR_STOP_MULT = 2.5
    RISK_PCT = 0.015
    MAX_HOLD = 20
    BE_R = 0.8
    TRAIL_HIGH = 1.5   # at 4R+
    TRAIL_MID = 2.0    # at 2R+
    TRAIL_LOW = 2.5    # below 2R

    # NEW: Velocity-decay trail tightening
    VELOCITY_WINDOW = 3             # bars over which RSI velocity is measured
    VELOCITY_DECAY_THRESH = 0.20    # STRICT: tighten only on severe decay
    VELOCITY_TIGHT_MULT = 2.0       # modest tighten (2.5 -> 2.0)
    MIN_BARS_BEFORE_DECAY = 2       # don't activate decay in first N bars
    VERBOSE = False

    def init(self):
        close = pd.Series(self.data.Close)
        high = pd.Series(self.data.High)
        low = pd.Series(self.data.Low)

        self.sma200 = self.I(lambda: close.rolling(self.SMA_PERIOD).mean())
        self.ema = self.I(lambda: close.ewm(span=self.EMA_PERIOD).mean())

        delta = close.diff()
        gain = delta.where(delta > 0, 0.0).rolling(self.RSI_PERIOD).mean()
        loss = (-delta.where(delta < 0, 0.0)).rolling(self.RSI_PERIOD).mean()
        rs = gain / loss
        self.rsi = self.I(lambda: 100 - (100 / (1 + rs)))

        prev_close = close.shift(1)
        tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
        self.atr = self.I(lambda: tr.rolling(self.ATR_PERIOD).mean())

        funding = pd.Series(self.data.fundingRate)
        self.funding = self.I(lambda: funding)
        self.funding_prev = self.I(lambda: funding.shift(1))

        self.entry_bar = 0
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.highest_since_entry = 0.0
        self.initial_risk = 0.0
        # NEW: RSI velocity tracking
        self.peak_rsi_velocity = 0.0
        self.rsi_at_entry = 0.0

        # Diagnostics
        self.velocity_tight_cnt = 0

    def _rsi_velocity(self):
        """RSI delta over VELOCITY_WINDOW bars, clamped to >= 0."""
        if len(self.data) < self.VELOCITY_WINDOW + 1:
            return 0.0
        curr = self.rsi[-1]
        prev = self.rsi[-self.VELOCITY_WINDOW - 1]
        if curr != curr or prev != prev:
            return 0.0
        return max(curr - prev, 0.0)

    def next(self):
        price = self.data.Close[-1]
        atr = self.atr[-1]
        funding = self.funding[-1]
        funding_prev = self.funding_prev[-1]

        if atr != atr or funding != funding or funding_prev != funding_prev or atr <= 0:
            return

        if self.position:
            bars_held = len(self.data) - self.entry_bar

            if bars_held >= self.MAX_HOLD:
                self.position.close()
                return

            # Funding reversal exit (kept from base)
            if funding < 0:
                self.position.close()
                return

            if price > self.highest_since_entry:
                self.highest_since_entry = price

            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0

            # Break-even
            if r_mult >= self.BE_R:
                be_stop = self.entry_price + 0.001 * self.entry_price
                if be_stop > self.stop_price:
                    self.stop_price = be_stop

            # R-based adaptive trail (baseline)
            if r_mult >= 4:
                trail_mult = self.TRAIL_HIGH
            elif r_mult >= 2:
                trail_mult = self.TRAIL_MID
            else:
                trail_mult = self.TRAIL_LOW

            # === VELOCITY-DECAY OVERRIDE ===
            # After MIN_BARS_BEFORE_DECAY, track peak RSI velocity since entry.
            # If current velocity drops below threshold * peak, tighten trail.
            if bars_held >= self.MIN_BARS_BEFORE_DECAY and r_mult > 1.5:
                curr_vel = self._rsi_velocity()
                if curr_vel > self.peak_rsi_velocity:
                    self.peak_rsi_velocity = curr_vel
                if (self.peak_rsi_velocity > 5.0 and
                        curr_vel < self.peak_rsi_velocity * self.VELOCITY_DECAY_THRESH):
                    if self.VELOCITY_TIGHT_MULT < trail_mult:
                        trail_mult = self.VELOCITY_TIGHT_MULT
                        self.velocity_tight_cnt += 1

            trail_stop = self.highest_since_entry - trail_mult * atr
            if trail_stop > self.stop_price:
                self.stop_price = trail_stop

            if self.data.Low[-1] <= self.stop_price:
                self.position.close()
                return

            return

        # ENTRY
        if not (funding_prev < 0 and funding >= 0):
            return
        if self.rsi[-1] != self.rsi[-1] or self.rsi[-1] <= self.RSI_THRESHOLD:
            return
        if price <= self.ema[-1]:
            return
        if price <= self.sma200[-1]:
            return

        stop_dist = self.ATR_STOP_MULT * atr
        stop = price - stop_dist
        risk_per_unit = price - stop

        if risk_per_unit <= 0:
            return

        equity = self.equity if hasattr(self, 'equity') else 1_000_000
        position_size = (equity * self.RISK_PCT) / risk_per_unit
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
        self.peak_rsi_velocity = 0.0
        self.rsi_at_entry = self.rsi[-1]


if __name__ == "__main__":
    print("=" * 70)
    print("BB35_S2: FundingVelocityTrail — velocity-decay trail tightening")
    print("=" * 70)

    all_results = []
    for asset_key in ["ETH", "SOL", "BTC"]:
        print(f"\n{'='*50}\n  {asset_key}\n{'='*50}")
        df = load_merged_data(asset_key)
        bt_df = df[["Open", "High", "Low", "Close", "Volume", "fundingRate", "openInterest"]].copy()

        bt = Backtest(bt_df, FundingVelocityTrail, cash=1_000_000, commission=0.001, exclusive_orders=False)
        stats = bt.run()

        ret = stats['Return [%]']
        sharpe = stats['Sharpe Ratio'] if pd.notna(stats['Sharpe Ratio']) else 0
        dd = stats['Max. Drawdown [%]']
        trades = stats['# Trades']
        wr = stats['Win Rate [%]'] if pd.notna(stats['Win Rate [%]']) else 0
        strat = stats['_strategy']

        print(f"  Return: {ret:+.2f}%")
        print(f"  Sharpe: {sharpe:.4f}")
        print(f"  Max DD: {dd:.2f}%")
        print(f"  Trades: {trades}")
        print(f"  Win Rate: {wr:.1f}%")
        print(f"  Velocity-tight events: {strat.velocity_tight_cnt}")

        all_results.append({'Asset': asset_key, 'Return%': ret, 'Sharpe': sharpe,
                           'MaxDD%': dd, 'Trades': trades, 'WR%': wr})

    print("\n=== SUMMARY ===")
    for r in all_results:
        print(f"  {r['Asset']}: Ret={r['Return%']:+.2f}%, S={r['Sharpe']:.2f}, DD={r['MaxDD%']:.2f}%, T={r['Trades']}, WR={r['WR%']:.1f}%")
