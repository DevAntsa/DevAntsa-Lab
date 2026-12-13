"""
BB_ALT2: Optimize FundingMomentum for Bull ETH Portfolio Slot
==============================================================
Baseline: S=1.32, +42.4%, DD=-3.01%, 71 trades, WR=63.4%, WF=86% ROBUST
Config:   EMA(100), stop=2.5x, risk=1.5%, hold=20, funding exit ON, BE=0.8R

S1: FundingMomentumPartials — Add three-stage partial profits (proven in bull pipeline)
S2: FundingOIConfluence — Add OI rising as entry confirmation
S3: FundingDepthEntry — Require funding from deeper negative before crossover

Then: sweep compound combos and walk-forward validate.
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


# ========================================================================
# S1: FundingMomentumPartials — three-stage partial cascade
# ========================================================================
class FundingMomentumPartials(Strategy):
    ema_period = 100
    sma_period = 200
    sma50_gate = 1         # require SMA50 > SMA200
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
    # Partial profits
    use_partials = 1
    stage1_r = 1.5
    stage1_pct = 0.25
    stage2_r = 2.5
    stage2_pct = 0.30
    stage3_r = 3.5
    stage3_pct = 0.35
    # Loser cuts
    deep_loser_bar = 6
    deep_loser_r = -0.8
    mod_loser_bar = 12
    mod_loser_r = 0.0
    # Funding depth
    funding_depth = 0.0    # min negative funding before crossover (0 = any negative)

    def init(self):
        close = pd.Series(self.data.Close)
        high = pd.Series(self.data.High)
        low = pd.Series(self.data.Low)
        self.sma200 = self.I(lambda: close.rolling(self.sma_period).mean())
        self.sma50 = self.I(lambda: close.rolling(50).mean())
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
        oi = pd.Series(self.data.openInterest)
        self.oi_pct_change = self.I(lambda: oi.pct_change(6))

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
        if np.isnan(atr) or np.isnan(funding) or np.isnan(funding_prev) or atr <= 0:
            return

        # == EXIT LOGIC ==
        if self.position:
            bars = len(self.data) - self.entry_bar
            r = (price - self.entry_price) / self.init_risk if self.init_risk > 0 else 0

            # Max hold
            if bars >= self.max_hold:
                self.position.close(); return

            # Funding reversal exit
            if funding < 0:
                self.position.close(); return

            # Deep loser cut
            if bars >= self.deep_loser_bar and r <= self.deep_loser_r:
                self.position.close(); return

            # Moderate loser cut
            if bars >= self.mod_loser_bar and r <= self.mod_loser_r:
                self.position.close(); return

            # Partial profits
            if self.use_partials:
                if self.partial_stage == 0 and r >= self.stage1_r:
                    close_pct = self.stage1_pct
                    self.position.close(close_pct)
                    self.remaining_pct *= (1 - close_pct)
                    self.partial_stage = 1
                elif self.partial_stage == 1 and r >= self.stage2_r:
                    close_pct = self.stage2_pct / self.remaining_pct if self.remaining_pct > 0 else 0.3
                    close_pct = min(close_pct, 0.95)
                    self.position.close(close_pct)
                    self.remaining_pct *= (1 - close_pct)
                    self.partial_stage = 2
                elif self.partial_stage == 2 and r >= self.stage3_r:
                    close_pct = self.stage3_pct / self.remaining_pct if self.remaining_pct > 0 else 0.35
                    close_pct = min(close_pct, 0.95)
                    self.position.close(close_pct)
                    self.remaining_pct *= (1 - close_pct)
                    self.partial_stage = 3

            # Trail stop
            if price > self.highest:
                self.highest = price

            if r >= self.be_r:
                be = self.entry_price + 0.001 * self.entry_price
                if be > self.stop_price:
                    self.stop_price = be

            trail = (self.trail_high if r >= 4 else self.trail_mid if r >= 2 else self.trail_low) * atr
            ts = self.highest - trail
            if ts > self.stop_price:
                self.stop_price = ts

            if self.data.Low[-1] <= self.stop_price:
                self.position.close(); return
            return

        # == ENTRY LOGIC ==
        # Funding crossover: negative -> positive
        if self.funding_depth > 0:
            if not (funding_prev <= -self.funding_depth and funding >= 0):
                return
        else:
            if not (funding_prev < 0 and funding >= 0):
                return

        # RSI confirmation
        if np.isnan(self.rsi[-1]) or self.rsi[-1] <= self.rsi_threshold:
            return

        # EMA trend filter
        if price <= self.ema[-1]:
            return

        # SMA200 bull regime
        if price <= self.sma200[-1]:
            return

        # SMA50 > SMA200 gate
        if self.sma50_gate and self.sma50[-1] <= self.sma200[-1]:
            return

        # Entry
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

    # Composite score
    ret_capped = min(stats["Return [%]"], 200) / 200
    sharpe_capped = min(max(stats["Sharpe Ratio"], 0), 3.0) / 3.0
    dd_score = (10 - abs(stats["Max. Drawdown [%]"])) / 10 if abs(stats["Max. Drawdown [%]"]) < 10 else 0
    wr_score = stats["Win Rate [%]"] / 100 if stats["# Trades"] > 0 else 0
    comp = (0.40 * sharpe_capped + 0.30 * ret_capped + 0.20 * dd_score + 0.10 * wr_score) * 100

    return {
        "ret": stats["Return [%]"],
        "sharpe": stats["Sharpe Ratio"],
        "dd": stats["Max. Drawdown [%]"],
        "trades": stats["# Trades"],
        "wr": stats["Win Rate [%]"],
        "yearly": yearly,
        "all_years_pos": all_years_pos,
        "comp": comp,
    }


def print_result(label, r):
    yp = "Y" if r["all_years_pos"] else "N"
    print(f"  {label}: S={r['sharpe']:.2f}, Ret={r['ret']:+.1f}%, DD={r['dd']:.2f}%, "
          f"Trades={r['trades']}, WR={r['wr']:.1f}%, comp={r['comp']:.1f}, YrPos={yp}")
    if r['yearly']:
        for y in sorted(r['yearly'].keys()):
            print(f"    {y}: ${r['yearly'][y]:+,.0f}")


def walk_forward(strat_class, df, **params):
    n = len(df)
    split = int(n * 0.70)
    df_train = df.iloc[:split]
    df_test = df.iloc[split:]
    r_train = run_bt(strat_class, df_train, **params)
    r_test = run_bt(strat_class, df_test, **params)
    wf = r_test['sharpe'] / r_train['sharpe'] * 100 if r_train['sharpe'] > 0 else -999
    return r_train, r_test, wf


def main():
    df_eth = load_merged_data("ETH")

    # ====================================================================
    # BASELINE
    # ====================================================================
    print("=" * 70)
    print("BASELINE: EMA(100), stop=2.5, risk=1.5%, hold=20, no partials")
    print("=" * 70)
    baseline = run_bt(FundingMomentumPartials, df_eth, use_partials=0)
    print_result("Baseline", baseline)

    # ====================================================================
    # S1: PARTIAL PROFITS
    # ====================================================================
    print(f"\n{'='*70}")
    print("S1: THREE-STAGE PARTIAL PROFITS")
    print(f"{'='*70}")

    print(f"\n  Stage R-thresholds sweep (25/30/35% portions):")
    print(f"  {'S1_R':>5} {'S2_R':>5} {'S3_R':>5} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
    for s1r, s2r, s3r in [(1.0, 2.0, 3.0), (1.5, 2.5, 3.5), (2.0, 3.0, 4.0), (1.0, 1.5, 2.5), (1.5, 3.0, 5.0)]:
        r = run_bt(FundingMomentumPartials, df_eth, stage1_r=s1r, stage2_r=s2r, stage3_r=s3r)
        print(f"  {s1r:>5.1f} {s2r:>5.1f} {s3r:>5.1f} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f} {r['comp']:>6.1f}")

    print(f"\n  Portion sweep (1.5/2.5/3.5 R-thresholds):")
    print(f"  {'P1%':>5} {'P2%':>5} {'P3%':>5} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
    for p1, p2, p3 in [(0.20, 0.25, 0.30), (0.25, 0.30, 0.35), (0.30, 0.35, 0.40), (0.15, 0.20, 0.25), (0.35, 0.40, 0.50)]:
        r = run_bt(FundingMomentumPartials, df_eth, stage1_pct=p1, stage2_pct=p2, stage3_pct=p3)
        print(f"  {p1*100:>5.0f} {p2*100:>5.0f} {p3*100:>5.0f} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f} {r['comp']:>6.1f}")

    # Best partials + risk push
    print(f"\n  Best partials + risk sweep:")
    print(f"  {'Risk%':>7} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6} {'YrPos':>6}")
    for risk in [0.012, 0.015, 0.018, 0.020, 0.025, 0.030]:
        r = run_bt(FundingMomentumPartials, df_eth, risk_pct=risk)
        yp = "Y" if r["all_years_pos"] else "N"
        print(f"  {risk*100:>7.1f} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f} {r['comp']:>6.1f} {yp:>6}")

    # ====================================================================
    # S2: OI CONFLUENCE
    # ====================================================================
    print(f"\n{'='*70}")
    print("S2: FUNDING + OI RISING CONFLUENCE")
    print(f"{'='*70}")

    print(f"\n  OI rise requirement at funding crossover:")
    print(f"  {'OI%':>6} {'LB':>4} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
    # We'll use the FundingMomentumPartials class but add OI check in entry
    # Actually we need a modified strategy. Let me use a quick approach:
    # Create OI-gated variant by subclassing

    class FundingOIGated(FundingMomentumPartials):
        oi_rise_pct = 0.0
        oi_lookback = 6

        def init(self):
            super().init()
            oi = pd.Series(self.data.openInterest)
            # We need multiple lookback variants; use init-time params
            self.oi_chg = self.I(lambda: oi.pct_change(self.oi_lookback))

        def next(self):
            # Check OI gate before delegating to parent
            if not self.position:
                funding = self.funding[-1]
                funding_prev = self.funding_prev[-1]
                if not np.isnan(funding) and not np.isnan(funding_prev):
                    if funding_prev < 0 and funding >= 0:
                        # Check OI gate
                        oi_c = self.oi_chg[-1]
                        if not np.isnan(oi_c) and oi_c < self.oi_rise_pct:
                            return  # block entry
            super().next()

    for oi_pct in [0.0, 0.02, 0.03, 0.05, 0.07, 0.10]:
        for lb in [3, 6]:
            r = run_bt(FundingOIGated, df_eth, oi_rise_pct=oi_pct, oi_lookback=lb, use_partials=0)
            print(f"  {oi_pct*100:>6.1f} {lb:>4} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f} {r['comp']:>6.1f}")

    # ====================================================================
    # S3: FUNDING DEPTH ENTRY
    # ====================================================================
    print(f"\n{'='*70}")
    print("S3: FUNDING DEPTH ENTRY (deeper negative before crossover)")
    print(f"{'='*70}")

    print(f"\n  Funding depth sweep (require funding_prev <= -depth):")
    print(f"  {'Depth':>8} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
    for depth in [0.0, 0.00005, 0.0001, 0.0002, 0.0003, 0.0005, 0.001]:
        r = run_bt(FundingMomentumPartials, df_eth, funding_depth=depth, use_partials=0)
        print(f"  {depth*100:>8.3f} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f} {r['comp']:>6.1f}")

    # ====================================================================
    # SMA50 GATE
    # ====================================================================
    print(f"\n{'='*70}")
    print("SMA50 > SMA200 GATE")
    print(f"{'='*70}")
    for gate in [0, 1]:
        label = "ON" if gate else "OFF"
        r = run_bt(FundingMomentumPartials, df_eth, sma50_gate=gate, use_partials=0)
        print_result(f"SMA50gate={label}", r)

    # ====================================================================
    # LOSER CUT SWEEP
    # ====================================================================
    print(f"\n{'='*70}")
    print("LOSER CUT SWEEP")
    print(f"{'='*70}")
    print(f"  {'DLB':>4} {'DLR':>6} {'MLB':>4} {'MLR':>6} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Trades':>7} {'WR%':>6} {'Comp':>6}")
    loser_configs = [
        (99, -99, 99, -99, "none"),
        (6, -0.8, 12, 0.0, "standard"),
        (4, -0.6, 10, 0.0, "aggressive"),
        (5, -0.5, 8, 0.0, "tight"),
        (8, -1.0, 15, 0.0, "patient"),
        (6, -0.8, 20, 0.0, "deep+patient_mod"),
    ]
    for dlb, dlr, mlb, mlr, label in loser_configs:
        r = run_bt(FundingMomentumPartials, df_eth, deep_loser_bar=dlb, deep_loser_r=dlr,
                   mod_loser_bar=mlb, mod_loser_r=mlr, use_partials=0)
        print(f"  {dlb:>4} {dlr:>6.1f} {mlb:>4} {mlr:>6.1f} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>7} {r['wr']:>6.1f} {r['comp']:>6.1f}  ({label})")

    # ====================================================================
    # COMPOUND SWEEP: Best of each innovation
    # ====================================================================
    print(f"\n{'='*70}")
    print("COMPOUND SWEEP: Combine best innovations")
    print(f"{'='*70}")

    configs = [
        {"label": "baseline (no partials)", "use_partials": 0},
        {"label": "partials only", "use_partials": 1},
        {"label": "partials+SMA50gate", "use_partials": 1, "sma50_gate": 1},
        {"label": "partials+SMA50gate+loser(6/-0.8/12/0)", "use_partials": 1, "sma50_gate": 1, "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0},
        {"label": "partials+SMA50gate+r2.0%", "use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020},
        {"label": "partials+SMA50gate+r2.5%", "use_partials": 1, "sma50_gate": 1, "risk_pct": 0.025},
        {"label": "partials+SMA50gate+r2.0%+loser", "use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020, "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0},
        {"label": "all+EMA80", "use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020, "ema_period": 80, "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0},
        {"label": "all+stop2.0", "use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020, "atr_stop_mult": 2.0, "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0},
        {"label": "all+stop3.0", "use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020, "atr_stop_mult": 3.0, "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0},
        {"label": "all+hold25", "use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020, "max_hold": 25, "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0},
        {"label": "all+hold30", "use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020, "max_hold": 30, "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0},
        {"label": "all+BE0.5", "use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020, "be_r": 0.5, "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0},
        {"label": "all+BE1.0", "use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020, "be_r": 1.0, "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0},
        {"label": "tight_trail+partials", "use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020, "trail_high": 1.2, "trail_mid": 1.8, "trail_low": 2.2, "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0},
    ]

    print(f"  {'Label':<45} {'Sharpe':>8} {'Ret%':>8} {'DD%':>8} {'Tr':>4} {'WR%':>6} {'Comp':>6} {'YP':>3}")
    for cfg in configs:
        label = cfg.pop("label")
        r = run_bt(FundingMomentumPartials, df_eth, **cfg)
        yp = "Y" if r["all_years_pos"] else "N"
        print(f"  {label:<45} {r['sharpe']:>8.2f} {r['ret']:>+8.1f} {r['dd']:>8.2f} {r['trades']:>4} {r['wr']:>6.1f} {r['comp']:>6.1f} {yp:>3}")

    # ====================================================================
    # WALK-FORWARD: Top 5 configs
    # ====================================================================
    print(f"\n{'='*70}")
    print("WALK-FORWARD VALIDATION (70/30)")
    print(f"{'='*70}")

    wf_configs = [
        ("baseline_no_partials", {"use_partials": 0}),
        ("partials_default", {"use_partials": 1}),
        ("partials+SMA50gate+r2.0%+loser", {"use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020,
         "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0}),
        ("partials+SMA50gate+r2.5%", {"use_partials": 1, "sma50_gate": 1, "risk_pct": 0.025}),
        ("all+EMA80+r2.0%+loser", {"use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020, "ema_period": 80,
         "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0}),
        ("tight_trail+partials+r2.0%+loser", {"use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020,
         "trail_high": 1.2, "trail_mid": 1.8, "trail_low": 2.2,
         "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0}),
    ]

    for label, params in wf_configs:
        r_train, r_test, wf = walk_forward(FundingMomentumPartials, df_eth, **params)
        robust = "ROBUST" if wf >= 70 else "WEAK"
        print(f"\n  {label}:")
        print(f"    Train: S={r_train['sharpe']:.2f}, Ret={r_train['ret']:+.1f}%, DD={r_train['dd']:.2f}%, Tr={r_train['trades']}, comp={r_train['comp']:.1f}")
        print(f"    Test:  S={r_test['sharpe']:.2f}, Ret={r_test['ret']:+.1f}%, DD={r_test['dd']:.2f}%, Tr={r_test['trades']}, comp={r_test['comp']:.1f}")
        print(f"    WF: {wf:.0f}% — {robust}")

    # ====================================================================
    # BEST CONFIG on ALL 3 ASSETS
    # ====================================================================
    print(f"\n{'='*70}")
    print("BEST CONFIG — ALL 3 ASSETS")
    print(f"{'='*70}")

    best_params = {"use_partials": 1, "sma50_gate": 1, "risk_pct": 0.020,
                   "deep_loser_bar": 6, "deep_loser_r": -0.8, "mod_loser_bar": 12, "mod_loser_r": 0.0}

    for asset in ["SOL", "BTC", "ETH"]:
        df = load_merged_data(asset)
        r = run_bt(FundingMomentumPartials, df, **best_params)
        print_result(asset, r)

    print("\n" + "=" * 70 + "\nDONE")


if __name__ == "__main__":
    main()
