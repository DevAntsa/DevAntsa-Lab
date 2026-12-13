"""
ALT2 Sweep 2: Test innovations WITHOUT SMA50 gate
===================================================
SMA50 gate killed WF from 86% to 51-62%. Re-run all innovations
without it to see if any help the simple baseline.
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


class FundingMomentumV2(Strategy):
    ema_period = 100
    sma_period = 200
    rsi_period = 14
    rsi_threshold = 50
    atr_period = 14
    atr_stop_mult = 2.5
    risk_pct = 0.015
    max_hold = 20
    be_r = 0.8
    trail_high = 1.5
    trail_mid = 2.0
    trail_low = 2.5
    use_partials = 0
    stage1_r = 1.5
    stage1_pct = 0.25
    stage2_r = 2.5
    stage2_pct = 0.30
    stage3_r = 3.5
    stage3_pct = 0.35
    deep_loser_bar = 99
    deep_loser_r = -99
    mod_loser_bar = 99
    mod_loser_r = -99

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
        self.partial_stage = 0
        self.remaining_pct = 1.0

    def next(self):
        price = self.data.Close[-1]
        atr = self.atr[-1]
        funding = self.funding[-1]
        funding_prev = self.funding_prev[-1]
        if np.isnan(atr) or np.isnan(funding) or np.isnan(funding_prev) or atr <= 0: return

        if self.position:
            bars = len(self.data) - self.entry_bar
            r = (price - self.entry_price) / self.init_risk if self.init_risk > 0 else 0

            if bars >= self.max_hold:
                self.position.close(); return
            if funding < 0:
                self.position.close(); return
            if bars >= self.deep_loser_bar and r <= self.deep_loser_r:
                self.position.close(); return
            if bars >= self.mod_loser_bar and r <= self.mod_loser_r:
                self.position.close(); return

            if self.use_partials:
                if self.partial_stage == 0 and r >= self.stage1_r:
                    self.position.close(self.stage1_pct)
                    self.remaining_pct *= (1 - self.stage1_pct)
                    self.partial_stage = 1
                elif self.partial_stage == 1 and r >= self.stage2_r:
                    cp = min(self.stage2_pct / self.remaining_pct, 0.95) if self.remaining_pct > 0 else 0.3
                    self.position.close(cp)
                    self.remaining_pct *= (1 - cp)
                    self.partial_stage = 2
                elif self.partial_stage == 2 and r >= self.stage3_r:
                    cp = min(self.stage3_pct / self.remaining_pct, 0.95) if self.remaining_pct > 0 else 0.35
                    self.position.close(cp)
                    self.remaining_pct *= (1 - cp)
                    self.partial_stage = 3

            if price > self.highest: self.highest = price
            if r >= self.be_r:
                be = self.entry_price + 0.001 * self.entry_price
                if be > self.stop_price: self.stop_price = be
            trail = (self.trail_high if r >= 4 else self.trail_mid if r >= 2 else self.trail_low) * atr
            ts = self.highest - trail
            if ts > self.stop_price: self.stop_price = ts
            if self.data.Low[-1] <= self.stop_price:
                self.position.close(); return
            return

        # ENTRY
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
        self.partial_stage = 0
        self.remaining_pct = 1.0


def run_bt(strat_class, df, **params):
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
    ret_capped = min(stats["Return [%]"], 200) / 200
    sharpe_capped = min(max(stats["Sharpe Ratio"], 0), 3.0) / 3.0
    dd_score = (10 - abs(stats["Max. Drawdown [%]"])) / 10 if abs(stats["Max. Drawdown [%]"]) < 10 else 0
    wr_score = stats["Win Rate [%]"] / 100 if stats["# Trades"] > 0 else 0
    comp = (0.40 * sharpe_capped + 0.30 * ret_capped + 0.20 * dd_score + 0.10 * wr_score) * 100
    return {
        "ret": stats["Return [%]"], "sharpe": stats["Sharpe Ratio"],
        "dd": stats["Max. Drawdown [%]"], "trades": stats["# Trades"],
        "wr": stats["Win Rate [%]"], "yearly": yearly,
        "all_years_pos": all_years_pos, "comp": comp,
    }


def walk_forward(strat_class, df, **params):
    n = len(df)
    split = int(n * 0.70)
    r_train = run_bt(strat_class, df.iloc[:split], **params)
    r_test = run_bt(strat_class, df.iloc[split:], **params)
    wf = r_test['sharpe'] / r_train['sharpe'] * 100 if r_train['sharpe'] > 0 else -999
    return r_train, r_test, wf


def main():
    df_eth = load_merged_data("ETH")

    print("=" * 70)
    print("ALL CONFIGS WITHOUT SMA50 GATE — ETH")
    print("=" * 70)

    configs = [
        ("SIMPLE baseline (no partials, no loser cuts)", {}),
        ("+ partials 1.5/2.5/3.5", {"use_partials": 1}),
        ("+ partials 2.0/3.0/4.0", {"use_partials": 1, "stage1_r": 2.0, "stage2_r": 3.0, "stage3_r": 4.0}),
        ("+ loser 5/-0.5/8/0 (tight)", {"deep_loser_bar": 5, "deep_loser_r": -0.5, "mod_loser_bar": 8, "mod_loser_r": 0.0}),
        ("+ loser 4/-0.6/10/0 (aggressive)", {"deep_loser_bar": 4, "deep_loser_r": -0.6, "mod_loser_bar": 10, "mod_loser_r": 0.0}),
        ("+ partials + loser", {"use_partials": 1, "deep_loser_bar": 5, "deep_loser_r": -0.5, "mod_loser_bar": 8, "mod_loser_r": 0.0}),
        ("+ risk 2.0%", {"risk_pct": 0.020}),
        ("+ risk 2.0% + partials", {"risk_pct": 0.020, "use_partials": 1}),
        ("+ risk 2.0% + partials + loser", {"risk_pct": 0.020, "use_partials": 1, "deep_loser_bar": 5, "deep_loser_r": -0.5, "mod_loser_bar": 8, "mod_loser_r": 0.0}),
        ("+ EMA(80)", {"ema_period": 80}),
        ("+ EMA(120)", {"ema_period": 120}),
        ("+ stop 2.0", {"atr_stop_mult": 2.0}),
        ("+ stop 3.0", {"atr_stop_mult": 3.0}),
        ("+ hold 15", {"max_hold": 15}),
        ("+ hold 25", {"max_hold": 25}),
        ("+ BE 0.5", {"be_r": 0.5}),
        ("+ BE 1.0", {"be_r": 1.0}),
        ("+ RSI 45", {"rsi_threshold": 45}),
        ("+ RSI 55", {"rsi_threshold": 55}),
        ("+ tight trail 1.2/1.8/2.2", {"trail_high": 1.2, "trail_mid": 1.8, "trail_low": 2.2}),
        ("+ wide trail 2.0/2.5/3.0", {"trail_high": 2.0, "trail_mid": 2.5, "trail_low": 3.0}),
    ]

    print(f"\n  {'Label':<45} {'S':>6} {'Ret%':>8} {'DD%':>8} {'Tr':>4} {'WR%':>6} {'Comp':>6} {'YP':>3}")
    for label, params in configs:
        r = run_bt(FundingMomentumV2, df_eth, **params)
        yp = "Y" if r["all_years_pos"] else "N"
        print(f"  {label:<45} {r['sharpe']:>6.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>4} {r['wr']:>6.1f} {r['comp']:>6.1f} {yp:>3}")

    # ====================================================================
    # WALK-FORWARD: Key configs
    # ====================================================================
    print(f"\n{'='*70}")
    print("WALK-FORWARD VALIDATION (70/30) — NO SMA50 GATE")
    print(f"{'='*70}")

    wf_configs = [
        ("SIMPLE baseline", {}),
        ("+ partials", {"use_partials": 1}),
        ("+ loser tight", {"deep_loser_bar": 5, "deep_loser_r": -0.5, "mod_loser_bar": 8, "mod_loser_r": 0.0}),
        ("+ partials+loser", {"use_partials": 1, "deep_loser_bar": 5, "deep_loser_r": -0.5, "mod_loser_bar": 8, "mod_loser_r": 0.0}),
        ("+ risk 2.0%", {"risk_pct": 0.020}),
        ("+ r2.0%+partials+loser", {"risk_pct": 0.020, "use_partials": 1, "deep_loser_bar": 5, "deep_loser_r": -0.5, "mod_loser_bar": 8, "mod_loser_r": 0.0}),
        ("+ BE 0.5", {"be_r": 0.5}),
        ("+ stop 2.0", {"atr_stop_mult": 2.0}),
        ("+ EMA(80)", {"ema_period": 80}),
    ]

    for label, params in wf_configs:
        r_train, r_test, wf = walk_forward(FundingMomentumV2, df_eth, **params)
        robust = "ROBUST" if wf >= 70 else "WEAK"
        print(f"\n  {label}:")
        print(f"    Train: S={r_train['sharpe']:.2f}, Ret={r_train['ret']:+.1f}%, DD={r_train['dd']:.2f}%, Tr={r_train['trades']}, WR={r_train['wr']:.1f}%")
        print(f"    Test:  S={r_test['sharpe']:.2f}, Ret={r_test['ret']:+.1f}%, DD={r_test['dd']:.2f}%, Tr={r_test['trades']}, WR={r_test['wr']:.1f}%")
        print(f"    WF: {wf:.0f}% — {robust}")

    # ====================================================================
    # BEST ON ALL ASSETS
    # ====================================================================
    print(f"\n{'='*70}")
    print("SIMPLE BASELINE — ALL ASSETS (confirmation)")
    print(f"{'='*70}")

    for asset in ["SOL", "BTC", "ETH"]:
        df = load_merged_data(asset)
        r = run_bt(FundingMomentumV2, df)
        yp = "Y" if r["all_years_pos"] else "N"
        print(f"\n  {asset}: S={r['sharpe']:.2f}, Ret={r['ret']:+.1f}%, DD={r['dd']:.2f}%, Trades={r['trades']}, WR={r['wr']:.1f}%, comp={r['comp']:.1f}, YrPos={yp}")
        if r['yearly']:
            for y in sorted(r['yearly'].keys()):
                print(f"    {y}: ${r['yearly'][y]:+,.0f}")

    print("\n" + "=" * 70 + "\nDONE")


if __name__ == "__main__":
    main()
