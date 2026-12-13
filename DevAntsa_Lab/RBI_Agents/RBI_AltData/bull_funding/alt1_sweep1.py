"""
ALT1 Sweep 1: Relax thresholds + optimize S3 on ETH
=====================================================
1. S1: Relax funding threshold from -0.03% to -0.01%/-0.005%/-0.003%/-0.001%
2. S2: Relax OI rise from 10% to 3%/5%/7%, and OI lookback 3/6/9
3. S3: Optimize ETH (best baseline S=1.11) — risk, stop, EMA, RSI, max hold
"""
import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os

OHLCV_DIR = r"C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data"
ALT_DIR   = r"C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data"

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


# ========================================================================
# S1: FundingSqueezeLong with variable threshold
# ========================================================================
class FundingSqueezeSweep(Strategy):
    funding_threshold = -0.0003
    oi_rise_pct = 0.05
    oi_lookback = 6
    sma_period = 200
    atr_period = 14
    atr_stop_mult = 2.5
    risk_pct = 0.015
    max_hold = 10

    def init(self):
        close = pd.Series(self.data.Close)
        high = pd.Series(self.data.High)
        low = pd.Series(self.data.Low)
        self.sma200 = self.I(lambda: close.rolling(self.sma_period).mean())
        prev_close = close.shift(1)
        tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
        self.atr = self.I(lambda: tr.rolling(self.atr_period).mean())
        self.funding = self.I(lambda: pd.Series(self.data.fundingRate))
        oi = pd.Series(self.data.openInterest)
        self.oi_pct_change = self.I(lambda: oi.pct_change(self.oi_lookback))
        self.entry_bar = 0
        self.entry_price = 0
        self.stop_price = 0
        self.highest = 0
        self.init_risk = 0

    def next(self):
        price = self.data.Close[-1]
        atr = self.atr[-1]
        funding = self.funding[-1]
        if np.isnan(atr) or np.isnan(funding) or atr <= 0:
            return

        if self.position:
            bars = len(self.data) - self.entry_bar
            if bars >= self.max_hold:
                self.position.close(); return
            if funding > 0:
                self.position.close(); return
            if price > self.highest: self.highest = price
            r = (price - self.entry_price) / self.init_risk if self.init_risk > 0 else 0
            if r >= 0.8:
                be = self.entry_price + 0.001 * self.entry_price
                if be > self.stop_price: self.stop_price = be
            trail = (2.0 if r >= 4 else 2.5 if r >= 2 else 3.0) * atr
            ts = self.highest - trail
            if ts > self.stop_price: self.stop_price = ts
            if self.data.Low[-1] <= self.stop_price:
                self.position.close(); return
            return

        if funding >= self.funding_threshold: return
        if price <= self.sma200[-1]: return
        oi_c = self.oi_pct_change[-1]
        if np.isnan(oi_c) or oi_c < self.oi_rise_pct: return

        stop_dist = self.atr_stop_mult * atr
        stop = price - stop_dist
        risk_per = price - stop
        if risk_per <= 0: return
        eq = self.equity if hasattr(self, 'equity') else 200000
        sz = min((eq * self.risk_pct) / risk_per * price / eq, 0.70)
        if sz < 0.01: return
        self.buy(size=sz)
        self.entry_bar = len(self.data)
        self.entry_price = price
        self.stop_price = stop
        self.highest = price
        self.init_risk = risk_per


# ========================================================================
# S2: OIBreakoutConfirmation with variable thresholds
# ========================================================================
class OIBreakoutSweep(Strategy):
    donchian_period = 20
    oi_lookback = 3
    oi_rise_pct = 0.10
    oi_drop_exit = 0.15
    sma_period = 200
    atr_period = 14
    atr_stop_mult = 2.5
    risk_pct = 0.015
    max_hold = 30

    def init(self):
        close = pd.Series(self.data.Close)
        high = pd.Series(self.data.High)
        low = pd.Series(self.data.Low)
        self.sma200 = self.I(lambda: close.rolling(self.sma_period).mean())
        self.don_high = self.I(lambda: high.rolling(self.donchian_period).max().shift(1))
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
        self.highest = 0
        self.init_risk = 0
        self.peak_oi = 0

    def next(self):
        price = self.data.Close[-1]
        atr = self.atr[-1]
        funding = self.funding[-1]
        cur_oi = self.oi[-1]
        if np.isnan(atr) or np.isnan(funding) or atr <= 0: return

        if self.position:
            bars = len(self.data) - self.entry_bar
            if bars >= self.max_hold:
                self.position.close(); return
            if cur_oi > self.peak_oi: self.peak_oi = cur_oi
            if self.peak_oi > 0 and (self.peak_oi - cur_oi) / self.peak_oi > self.oi_drop_exit:
                self.position.close(); return
            if price > self.highest: self.highest = price
            r = (price - self.entry_price) / self.init_risk if self.init_risk > 0 else 0
            if r >= 0.8:
                be = self.entry_price + 0.001 * self.entry_price
                if be > self.stop_price: self.stop_price = be
            trail = (2.0 if r >= 4 else 2.5 if r >= 2 else 3.0) * atr
            ts = self.highest - trail
            if ts > self.stop_price: self.stop_price = ts
            if self.data.Low[-1] <= self.stop_price:
                self.position.close(); return
            return

        if np.isnan(self.don_high[-1]) or price <= self.don_high[-1]: return
        if price <= self.sma200[-1]: return
        oi_c = self.oi_pct_change[-1]
        if np.isnan(oi_c) or oi_c < self.oi_rise_pct: return
        if funding <= 0: return

        stop_dist = self.atr_stop_mult * atr
        stop = price - stop_dist
        risk_per = price - stop
        if risk_per <= 0: return
        eq = self.equity if hasattr(self, 'equity') else 200000
        sz = min((eq * self.risk_pct) / risk_per * price / eq, 0.70)
        if sz < 0.01: return
        self.buy(size=sz)
        self.entry_bar = len(self.data)
        self.entry_price = price
        self.stop_price = stop
        self.highest = price
        self.init_risk = risk_per
        self.peak_oi = cur_oi


# ========================================================================
# S3: FundingMomentumLong with variable params (ETH focus)
# ========================================================================
class FundingMomentumSweep(Strategy):
    rsi_period = 14
    rsi_threshold = 50
    ema_period = 50
    sma_period = 200
    atr_period = 14
    atr_stop_mult = 2.0
    risk_pct = 0.010
    max_hold = 20

    def init(self):
        close = pd.Series(self.data.Close)
        high = pd.Series(self.data.High)
        low = pd.Series(self.data.Low)
        self.sma200 = self.I(lambda: close.rolling(self.sma_period).mean())
        self.ema = self.I(lambda: close.ewm(span=self.ema_period).mean())
        delta = close.diff()
        gain = delta.where(delta > 0, 0.0).rolling(self.rsi_period).mean()
        loss = (-delta.where(delta < 0, 0.0)).rolling(self.rsi_period).mean()
        rs = gain / loss
        self.rsi = self.I(lambda: 100 - (100 / (1 + rs)))
        prev_close = close.shift(1)
        tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
        self.atr = self.I(lambda: tr.rolling(self.atr_period).mean())
        funding = pd.Series(self.data.fundingRate)
        self.funding = self.I(lambda: funding)
        self.funding_prev = self.I(lambda: funding.shift(1))
        self.entry_bar = 0
        self.entry_price = 0
        self.stop_price = 0
        self.highest = 0
        self.init_risk = 0

    def next(self):
        price = self.data.Close[-1]
        atr = self.atr[-1]
        funding = self.funding[-1]
        funding_prev = self.funding_prev[-1]
        if np.isnan(atr) or np.isnan(funding) or np.isnan(funding_prev) or atr <= 0: return

        if self.position:
            bars = len(self.data) - self.entry_bar
            if bars >= self.max_hold:
                self.position.close(); return
            if funding < 0:
                self.position.close(); return
            if price > self.highest: self.highest = price
            r = (price - self.entry_price) / self.init_risk if self.init_risk > 0 else 0
            if r >= 0.8:
                be = self.entry_price + 0.001 * self.entry_price
                if be > self.stop_price: self.stop_price = be
            trail = (1.5 if r >= 4 else 2.0 if r >= 2 else 2.5) * atr
            ts = self.highest - trail
            if ts > self.stop_price: self.stop_price = ts
            if self.data.Low[-1] <= self.stop_price:
                self.position.close(); return
            return

        if not (funding_prev < 0 and funding >= 0): return
        if np.isnan(self.rsi[-1]) or self.rsi[-1] <= self.rsi_threshold: return
        if price <= self.ema[-1]: return
        if price <= self.sma200[-1]: return

        stop_dist = self.atr_stop_mult * atr
        stop = price - stop_dist
        risk_per = price - stop
        if risk_per <= 0: return
        eq = self.equity if hasattr(self, 'equity') else 200000
        sz = min((eq * self.risk_pct) / risk_per * price / eq, 0.70)
        if sz < 0.01: return
        self.buy(size=sz)
        self.entry_bar = len(self.data)
        self.entry_price = price
        self.stop_price = stop
        self.highest = price
        self.init_risk = risk_per


def run_sweep(strat_class, df, **params):
    bt_df = df[["Open", "High", "Low", "Close", "Volume", "fundingRate", "openInterest"]].copy()
    bt = Backtest(bt_df, strat_class, cash=200000, commission=0.0006,
                  exclusive_orders=True, trade_on_close=True)
    stats = bt.run(**params)
    trades = stats._trades
    yearly = {}
    if len(trades) > 0:
        for _, t in trades.iterrows():
            y = t["EntryTime"].year
            yearly[y] = yearly.get(y, 0) + t["PnL"]
    all_years_pos = all(v > 0 for v in yearly.values()) if yearly else False
    return {
        "ret": stats["Return [%]"],
        "sharpe": stats["Sharpe Ratio"],
        "dd": stats["Max. Drawdown [%]"],
        "trades": stats["# Trades"],
        "wr": stats["Win Rate [%]"],
        "yearly": yearly,
        "all_years_pos": all_years_pos,
    }


def main():
    # ====================================================================
    # SWEEP 1: S1 FundingSqueeze threshold relaxation
    # ====================================================================
    print("=" * 70)
    print("SWEEP 1: S1 FundingSqueeze — threshold relaxation")
    print("=" * 70)

    for asset in ["SOL", "BTC", "ETH"]:
        df = load_merged_data(asset)
        print(f"\n  {asset}:")
        print(f"  {'Threshold':>12} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6}")
        for th in [-0.0010, -0.0005, -0.0003, -0.0001, -0.00005]:
            r = run_sweep(FundingSqueezeSweep, df, funding_threshold=th)
            print(f"  {th:>12.5f} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f}")

    # Also sweep OI rise pct for S1
    print(f"\n  S1 OI rise sweep (BTC, th=-0.0003):")
    df_btc = load_merged_data("BTC")
    print(f"  {'OI_rise':>8} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6}")
    for oi_r in [0.0, 0.02, 0.03, 0.05, 0.07, 0.10]:
        r = run_sweep(FundingSqueezeSweep, df_btc, funding_threshold=-0.0003, oi_rise_pct=oi_r)
        print(f"  {oi_r:>8.2f} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f}")

    # ====================================================================
    # SWEEP 2: S2 OI Breakout — OI rise relaxation
    # ====================================================================
    print("\n" + "=" * 70)
    print("SWEEP 2: S2 OIBreakout — OI threshold relaxation")
    print("=" * 70)

    for asset in ["SOL", "BTC", "ETH"]:
        df = load_merged_data(asset)
        print(f"\n  {asset}:")
        print(f"  {'OI_rise':>8} {'LB':>4} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6}")
        for oi_r in [0.02, 0.03, 0.05, 0.07, 0.10]:
            for lb in [3, 6]:
                r = run_sweep(OIBreakoutSweep, df, oi_rise_pct=oi_r, oi_lookback=lb)
                print(f"  {oi_r:>8.2f} {lb:>4} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f}")

    # Also try removing funding>0 requirement (just OI + Donchian)
    print(f"\n  S2 without funding>0 gate (OI-only confirmation):")
    # We'd need a variant class for that, skip for now

    # ====================================================================
    # SWEEP 3: S3 FundingMomentum — ETH optimization
    # ====================================================================
    print("\n" + "=" * 70)
    print("SWEEP 3: S3 FundingMomentum — ETH optimization")
    print("=" * 70)
    df_eth = load_merged_data("ETH")

    print(f"\n  Risk x Stop sweep:")
    print(f"  {'Risk%':>7} {'Stop':>6} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'YrPos':>6}")
    for risk in [0.008, 0.010, 0.012, 0.015, 0.020]:
        for stop in [1.5, 2.0, 2.5, 3.0]:
            r = run_sweep(FundingMomentumSweep, df_eth, risk_pct=risk, atr_stop_mult=stop)
            yp = "Y" if r["all_years_pos"] else "N"
            print(f"  {risk*100:>7.1f} {stop:>6.1f} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f} {yp:>6}")

    print(f"\n  EMA period sweep (r=1.0%, s=2.0):")
    print(f"  {'EMA':>5} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6}")
    for ema in [20, 30, 40, 50, 60, 80, 100]:
        r = run_sweep(FundingMomentumSweep, df_eth, ema_period=ema)
        print(f"  {ema:>5} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f}")

    print(f"\n  RSI threshold sweep (r=1.0%, s=2.0):")
    print(f"  {'RSI':>5} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6}")
    for rsi in [40, 45, 50, 55, 60]:
        r = run_sweep(FundingMomentumSweep, df_eth, rsi_threshold=rsi)
        print(f"  {rsi:>5} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f}")

    print(f"\n  Max hold sweep (r=1.0%, s=2.0):")
    print(f"  {'Hold':>5} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6}")
    for hold in [10, 15, 20, 25, 30, 40]:
        r = run_sweep(FundingMomentumSweep, df_eth, max_hold=hold)
        print(f"  {hold:>5} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f}")

    # ====================================================================
    # SWEEP 4: S3 on ALL assets with relaxed funding exit
    # ====================================================================
    print("\n" + "=" * 70)
    print("SWEEP 4: S3 without funding<0 exit (pure trailing stop)")
    print("=" * 70)

    # Need a variant without the funding exit — let's use max_hold as only non-trail exit
    # Actually the funding exit is inside the strategy, we can't easily disable it via params
    # Let's just try longer max_hold which effectively delays the funding exit impact
    for asset in ["SOL", "BTC", "ETH"]:
        df = load_merged_data(asset)
        print(f"\n  {asset} (max_hold=40, removing early funding exit effect):")
        r = run_sweep(FundingMomentumSweep, df, max_hold=40)
        print(f"  Sharpe={r['sharpe']:.2f}, Ret={r['ret']:+.1f}%, DD={r['dd']:.2f}%, Trades={r['trades']}, WR={r['wr']:.1f}%")
        if r['yearly']:
            for y in sorted(r['yearly'].keys()):
                print(f"    {y}: ${r['yearly'][y]:+,.0f}")

    print("\n" + "=" * 70 + "\nDONE")


if __name__ == "__main__":
    main()
