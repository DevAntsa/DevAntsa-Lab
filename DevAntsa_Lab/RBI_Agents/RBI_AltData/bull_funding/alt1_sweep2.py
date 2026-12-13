"""
ALT1 Sweep 2: Compound optimization for S3 FundingMomentum on ETH
==================================================================
Best from sweep 1: EMA(100) + stop 2.5x + RSI>50 + max_hold 20
Now sweep risk + compound parameters at these optimal settings.
Also test S2 OIBreakout ETH (OI=7%/LB=6) with compound optimization.
"""
import pandas as pd
import numpy as np
from backtesting import Backtest, Strategy
import os, warnings
warnings.filterwarnings("ignore", message=".*Broker canceled.*")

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


class FundingMomentumCompound(Strategy):
    rsi_period = 14
    rsi_threshold = 50
    ema_period = 100
    sma_period = 200
    atr_period = 14
    atr_stop_mult = 2.5
    risk_pct = 0.015
    max_hold = 20
    be_r = 0.8
    trail_high = 1.5
    trail_mid = 2.0
    trail_low = 2.5
    use_funding_exit = 1  # 1=yes, 0=no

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
            if self.use_funding_exit and funding < 0:
                self.position.close(); return
            if price > self.highest: self.highest = price
            r = (price - self.entry_price) / self.init_risk if self.init_risk > 0 else 0
            if r >= self.be_r:
                be = self.entry_price + 0.001 * self.entry_price
                if be > self.stop_price: self.stop_price = be
            trail = (self.trail_high if r >= 4 else self.trail_mid if r >= 2 else self.trail_low) * atr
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
    pf = stats.get("Profit Factor", 0) or 0
    return {
        "ret": stats["Return [%]"],
        "sharpe": stats["Sharpe Ratio"],
        "dd": stats["Max. Drawdown [%]"],
        "trades": stats["# Trades"],
        "wr": stats["Win Rate [%]"],
        "pf": pf,
        "yearly": yearly,
        "all_years_pos": all_years_pos,
    }


def main():
    df_eth = load_merged_data("ETH")

    # ====================================================================
    # COMPOUND 1: S3 EMA(100) + stop 2.5x — risk sweep
    # ====================================================================
    print("=" * 70)
    print("COMPOUND 1: S3 FundingMomentum ETH — EMA(100) + stop 2.5x")
    print("=" * 70)

    print(f"\n  Risk sweep (EMA=100, stop=2.5, hold=20):")
    print(f"  {'Risk%':>7} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'YrPos':>6}")
    for risk in [0.008, 0.010, 0.012, 0.015, 0.018, 0.020, 0.025]:
        r = run_sweep(FundingMomentumCompound, df_eth, risk_pct=risk)
        yp = "Y" if r["all_years_pos"] else "N"
        print(f"  {risk*100:>7.1f} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f} {yp:>6}")

    # ====================================================================
    # COMPOUND 2: EMA(80) vs EMA(100) vs EMA(120) at best risk
    # ====================================================================
    print(f"\n  EMA x Risk compound (stop=2.5, hold=20):")
    print(f"  {'EMA':>5} {'Risk%':>7} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'YrPos':>6}")
    for ema in [60, 80, 100, 120, 150]:
        for risk in [0.012, 0.015, 0.020]:
            r = run_sweep(FundingMomentumCompound, df_eth, ema_period=ema, risk_pct=risk)
            yp = "Y" if r["all_years_pos"] else "N"
            print(f"  {ema:>5} {risk*100:>7.1f} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f} {yp:>6}")

    # ====================================================================
    # COMPOUND 3: Trail tightness sweep
    # ====================================================================
    print(f"\n  Trail sweep (EMA=100, risk=1.5%, stop=2.5, hold=20):")
    print(f"  {'T_hi':>5} {'T_mi':>5} {'T_lo':>5} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'WR%':>6}")
    trails = [
        (1.5, 2.0, 2.5, "standard"),
        (1.0, 1.5, 2.0, "tight"),
        (2.0, 2.5, 3.0, "wide"),
        (1.2, 1.8, 2.2, "moderate"),
    ]
    for th, tm, tl, label in trails:
        r = run_sweep(FundingMomentumCompound, df_eth, trail_high=th, trail_mid=tm, trail_low=tl, risk_pct=0.015)
        print(f"  {th:>5.1f} {tm:>5.1f} {tl:>5.1f} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['wr']:>6.1f}  ({label})")

    # ====================================================================
    # COMPOUND 4: Disable funding exit (pure trail)
    # ====================================================================
    print(f"\n  Funding exit ON vs OFF (EMA=100, risk=1.5%, stop=2.5):")
    for fe in [1, 0]:
        label = "ON" if fe else "OFF"
        r = run_sweep(FundingMomentumCompound, df_eth, use_funding_exit=fe, risk_pct=0.015)
        yp = "Y" if r["all_years_pos"] else "N"
        print(f"  FundExit={label}: S={r['sharpe']:.2f}, Ret={r['ret']:+.1f}%, DD={r['dd']:.2f}%, Trades={r['trades']}, WR={r['wr']:.1f}%, YrPos={yp}")
        if r['yearly']:
            for y in sorted(r['yearly'].keys()):
                print(f"    {y}: ${r['yearly'][y]:+,.0f}")

    # ====================================================================
    # COMPOUND 5: BE threshold sweep
    # ====================================================================
    print(f"\n  BE threshold sweep (EMA=100, risk=1.5%, stop=2.5):")
    print(f"  {'BE_R':>6} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'WR%':>6}")
    for be in [0.5, 0.8, 1.0, 1.2, 1.5]:
        r = run_sweep(FundingMomentumCompound, df_eth, be_r=be, risk_pct=0.015)
        print(f"  {be:>6.1f} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['wr']:>6.1f}")

    # ====================================================================
    # BEST CONFIG on ALL 3 ASSETS
    # ====================================================================
    print(f"\n{'='*70}")
    print("BEST CONFIG: EMA(100), stop=2.5, risk=1.5%, hold=20 — ALL ASSETS")
    print(f"{'='*70}")

    for asset in ["SOL", "BTC", "ETH"]:
        df = load_merged_data(asset)
        r = run_sweep(FundingMomentumCompound, df, risk_pct=0.015)
        yp = "Y" if r["all_years_pos"] else "N"
        print(f"\n  {asset}: S={r['sharpe']:.2f}, Ret={r['ret']:+.1f}%, DD={r['dd']:.2f}%, Trades={r['trades']}, WR={r['wr']:.1f}%, YrPos={yp}")
        if r['yearly']:
            for y in sorted(r['yearly'].keys()):
                print(f"    {y}: ${r['yearly'][y]:+,.0f}")

    # ====================================================================
    # WALK-FORWARD VALIDATION (70/30 split)
    # ====================================================================
    print(f"\n{'='*70}")
    print("WALK-FORWARD: 70/30 split — EMA(100), stop=2.5, risk=1.5%")
    print(f"{'='*70}")

    for asset in ["SOL", "BTC", "ETH"]:
        df = load_merged_data(asset)
        n = len(df)
        split = int(n * 0.70)
        df_train = df.iloc[:split]
        df_test = df.iloc[split:]

        print(f"\n  {asset} (train: {df_train.index[0].strftime('%Y-%m-%d')} to {df_train.index[-1].strftime('%Y-%m-%d')}, "
              f"test: {df_test.index[0].strftime('%Y-%m-%d')} to {df_test.index[-1].strftime('%Y-%m-%d')}):")

        r_train = run_sweep(FundingMomentumCompound, df_train, risk_pct=0.015)
        r_test = run_sweep(FundingMomentumCompound, df_test, risk_pct=0.015)

        wf_ratio = r_test['sharpe'] / r_train['sharpe'] * 100 if r_train['sharpe'] > 0 else -999
        robust = "ROBUST" if wf_ratio >= 70 else "WEAK"

        print(f"    Train: S={r_train['sharpe']:.2f}, Ret={r_train['ret']:+.1f}%, DD={r_train['dd']:.2f}%, Trades={r_train['trades']}, WR={r_train['wr']:.1f}%")
        print(f"    Test:  S={r_test['sharpe']:.2f}, Ret={r_test['ret']:+.1f}%, DD={r_test['dd']:.2f}%, Trades={r_test['trades']}, WR={r_test['wr']:.1f}%")
        print(f"    WF Ratio: {wf_ratio:.0f}% — {robust}")

    print("\n" + "=" * 70 + "\nDONE")


if __name__ == "__main__":
    main()
