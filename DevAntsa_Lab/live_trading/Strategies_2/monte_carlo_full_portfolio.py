"""
Monte Carlo Simulation -- Full 3-Regime Portfolio (8 strategies)
================================================================
Tests the complete RBI portfolio: Bull (2) + Sideways (3) + Bear (3).

Analysis:
1. Run each strategy on its deployed asset, collect equity curves + trades
2. Per-regime portfolio equity + DD
3. Cross-regime correlation matrix (are regimes truly independent?)
4. Monte Carlo: 5000 sims per regime + combined worst-case
5. CFT prop firm risk assessment (10% total DD, 5% daily DD)
6. Per-strategy risk contribution + redundancy analysis
7. "Wrong regime" stress test: what happens if we run bull strats in bear market?
"""

import sys
import os
import importlib.util
import numpy as np
import pandas as pd
from backtesting import Backtest
import warnings
warnings.filterwarnings('ignore')

# --- CONFIG ---
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
CASH = 1_000_000
COMMISSION = 0.0005  # Bybit taker fee
N_SIMULATIONS = 5000
np.random.seed(42)

# Strategy definitions: (filename, class_name, deployed_asset, regime, short_name)
STRATEGIES = [
    # BULL (2 strategies)
    ('bull/BULL_SOL_ElasticMultiSignal.py', 'ElasticMultiSignalPortfolio', 'SOL-USD-4h.csv', 'BULL', 'Bull_SOL_Elastic'),
    ('bull/BULL_BTC_DonchianModern.py',    'BTCDonchianModern',           'BTC-USD-4h.csv', 'BULL', 'Bull_BTC_Donchian'),
    # SIDEWAYS (3 strategies)
    ('sideways/SIDE_SOL4h_MultiSignalTieredCCI.py', 'MultiSignalTieredCCI', 'SOL-USD-4h.csv', 'SIDEWAYS', 'Side_SOL4h_CCI'),
    ('sideways/SIDE_SOLDaily_CCI8Sweep.py',         'FastCycleDailyCCI',    'SOL-USD-4h.csv', 'SIDEWAYS', 'Side_SOLDay_CCI'),  # needs resample to daily
    ('sideways/SIDE_ETH_EMABounce.py',              'MultiExitEMABounce',   'ETH-USD-4h.csv', 'SIDEWAYS', 'Side_ETH_EMA'),
    # BEAR (3 strategies)
    ('bear/BEAR_ETH_ExitMicroTune.py', 'ExitMicroTune',  'ETH-USD-4h.csv', 'BEAR', 'Bear_ETH_Micro'),
    ('bear/BEAR_SOL_BCDExitTune.py',   'BCDExitTune',    'SOL-USD-4h.csv', 'BEAR', 'Bear_SOL_BCD'),
    ('bear/BEAR_BTC_PanicSweepOpt.py', 'PanicSweepOpt',  'BTC-USD-4h.csv', 'BEAR', 'Bear_BTC_Panic'),
]


def load_data(asset_file):
    path = os.path.join(DATA_DIR, asset_file)
    df = pd.read_csv(path)
    # Handle different column name conventions
    if 'datetime' in df.columns:
        df = df.rename(columns={'datetime': 'Date'})
    if 'date' in df.columns:
        df = df.rename(columns={'date': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')
    # Capitalize column names for backtesting.py
    col_map = {}
    for c in df.columns:
        cl = c.lower()
        if cl == 'open': col_map[c] = 'Open'
        elif cl == 'high': col_map[c] = 'High'
        elif cl == 'low': col_map[c] = 'Low'
        elif cl == 'close': col_map[c] = 'Close'
        elif cl == 'volume': col_map[c] = 'Volume'
    df = df.rename(columns=col_map)
    for col in ['Open', 'High', 'Low', 'Close', 'Volume']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')
    df = df.dropna(subset=['Open', 'High', 'Low', 'Close'])
    return df


def load_strategy_class(filepath, classname):
    """Load strategy class from file. If classname is None, auto-detect first Strategy subclass."""
    full_path = os.path.join(SCRIPT_DIR, filepath)
    mod_name = os.path.basename(filepath).replace('.py', '')
    spec = importlib.util.spec_from_file_location(mod_name, full_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if classname:
        return getattr(mod, classname)
    # Auto-detect: find first class that inherits from Strategy
    from backtesting import Strategy as BtStrategy
    for attr_name in dir(mod):
        attr = getattr(mod, attr_name)
        if isinstance(attr, type) and issubclass(attr, BtStrategy) and attr is not BtStrategy:
            return attr
    raise ValueError(f"No Strategy subclass found in {filepath}")


def max_drawdown_pct(equity_series):
    peak = np.maximum.accumulate(equity_series)
    dd = (equity_series - peak) / peak
    return dd.min()


def max_drawdown_dollar(equity_series):
    peak = np.maximum.accumulate(equity_series)
    return (equity_series - peak).min()


def run_monte_carlo(trade_pnls, n_sims=N_SIMULATIONS):
    """Run MC simulation: shuffle trade P&Ls, measure DD distribution."""
    n_trades = len(trade_pnls)
    mc_dds = np.zeros(n_sims)
    for sim in range(n_sims):
        shuffled = np.random.permutation(trade_pnls)
        equity = np.ones(n_trades + 1)
        for i, pnl in enumerate(shuffled):
            equity[i + 1] = equity[i] + pnl
        mc_dds[sim] = max_drawdown_pct(equity) * 100
    return mc_dds


def print_mc_results(mc_dds, label):
    """Print MC DD distribution and CFT risk assessment."""
    print(f"\n  Monte Carlo DD Distribution ({label}, {len(mc_dds)} sims):")
    print(f"    Best case (min |DD|): {mc_dds.max():.2f}%")
    print(f"    Median:               {np.percentile(mc_dds, 50):.2f}%")
    print(f"    Mean:                 {mc_dds.mean():.2f}%")
    print(f"    75th worst-case:      {np.percentile(mc_dds, 25):.2f}%  (25% of sims worse)")
    print(f"    90th worst-case:      {np.percentile(mc_dds, 10):.2f}%  (10% of sims worse)")
    print(f"    95th worst-case:      {np.percentile(mc_dds, 5):.2f}%   (5% of sims worse)")
    print(f"    99th worst-case:      {np.percentile(mc_dds, 1):.2f}%   (1% of sims worse)")
    print(f"    Absolute worst:       {mc_dds.min():.2f}%")

    p95 = np.percentile(mc_dds, 5)
    pct_5 = (mc_dds < -5).sum() / len(mc_dds) * 100
    pct_8 = (mc_dds < -8).sum() / len(mc_dds) * 100
    pct_10 = (mc_dds < -10).sum() / len(mc_dds) * 100

    print(f"\n  CFT Risk ({label}):")
    print(f"    P(DD < -5%):  {pct_5:5.1f}%  {'DANGER' if pct_5 > 20 else 'CAUTION' if pct_5 > 5 else 'SAFE'}")
    print(f"    P(DD < -8%):  {pct_8:5.1f}%  {'DANGER' if pct_8 > 5 else 'CAUTION' if pct_8 > 1 else 'SAFE'}")
    print(f"    P(DD < -10%): {pct_10:5.1f}%  {'DANGER' if pct_10 > 2 else 'CAUTION' if pct_10 > 0.5 else 'SAFE'}")
    print(f"    95th worst-case DD: {p95:.2f}%")

    if p95 > -5:
        print(f"    VERDICT: SAFE for CFT")
    elif p95 > -8:
        print(f"    VERDICT: MARGINAL -- monitor closely")
    elif p95 > -10:
        print(f"    VERDICT: RISKY -- consider reducing size")
        safe_scale = 8.0 / abs(p95)
        print(f"    Scale to {safe_scale*100:.0f}% to guarantee <8% DD at 95th")
    else:
        print(f"    VERDICT: DANGEROUS -- restructure needed")
        safe_scale = 10.0 / abs(p95)
        print(f"    Scale to {safe_scale*100:.0f}% to stay within 10% DD at 95th")
    return p95


# ============================================================
# PART 1: Run all strategies
# ============================================================
print("=" * 80)
print("FULL 3-REGIME PORTFOLIO MONTE CARLO SIMULATION")
print("8 strategies: 2 Bull + 3 Sideways + 3 Bear")
print("=" * 80)
print(f"\nData: {DATA_DIR}")
print(f"Cash: ${CASH:,}  |  Commission: {COMMISSION*100:.2f}%  |  MC Sims: {N_SIMULATIONS}")
print()

data_cache = {}
all_equity = {}
all_trades = {}
individual_stats = []
regime_trades = {'BULL': [], 'SIDEWAYS': [], 'BEAR': []}

N_STRATS = len(STRATEGIES)

for i, (fname, cname, asset, regime, short_name) in enumerate(STRATEGIES):
    # Load data (daily CCI needs resampled data)
    is_daily = 'Daily' in short_name or 'Day' in short_name
    cache_key = asset + ('_daily' if is_daily else '')
    if cache_key not in data_cache:
        raw_df = load_data(asset)
        if is_daily:
            # Resample 4h -> daily
            daily_df = raw_df.resample('D').agg({
                'Open': 'first', 'High': 'max', 'Low': 'min',
                'Close': 'last', 'Volume': 'sum'
            }).dropna()
            data_cache[cache_key] = daily_df
            print(f"    (Resampled {len(raw_df)} 4h bars -> {len(daily_df)} daily bars)")
        else:
            data_cache[cache_key] = raw_df
    df = data_cache[cache_key]

    # Load and run strategy
    try:
        StratClass = load_strategy_class(fname, cname)
        bt = Backtest(df, StratClass, cash=CASH, commission=COMMISSION, exclusive_orders=False)
        stats = bt.run()
    except Exception as e:
        print(f"  [{i+1}/{N_STRATS}] {short_name:20s} FAILED: {e}")
        continue

    # Extract results
    eq = stats['_equity_curve']['Equity']
    trades = stats['_trades']
    all_equity[short_name] = eq
    all_trades[short_name] = trades

    ret = (eq.iloc[-1] / eq.iloc[0] - 1) * 100
    sharpe = stats.get('Sharpe Ratio', 0)
    if sharpe != sharpe:
        sharpe = 0
    dd = stats.get('Max. Drawdown [%]', 0)
    wr = stats.get('Win Rate [%]', 0)
    if wr != wr:
        wr = 0
    n_trades = len(trades)

    individual_stats.append({
        'Strategy': short_name, 'Regime': regime,
        'Asset': asset.replace('-USD-4h.csv', '').replace('.csv', ''),
        'Return%': ret, 'Sharpe': sharpe, 'MaxDD%': dd,
        'Trades': n_trades, 'WinRate%': wr,
    })

    # Collect trade P&Ls per regime
    for _, trade in trades.iterrows():
        pnl_pct = trade['PnL'] / CASH
        regime_trades[regime].append(pnl_pct)

    print(f"  [{i+1}/{N_STRATS}] {short_name:22s} [{regime:8s}] {asset[:3]:>3s}  "
          f"R={ret:+7.1f}%  S={sharpe:5.2f}  DD={dd:6.2f}%  WR={wr:4.0f}%  T={n_trades}")

print()

# ============================================================
# PART 2: Per-Regime Portfolio Equity
# ============================================================
print("=" * 80)
print("PART 2: PER-REGIME PORTFOLIO EQUITY (HISTORICAL)")
print("=" * 80)

for regime in ['BULL', 'SIDEWAYS', 'BEAR']:
    regime_strats = [s for s in individual_stats if s['Regime'] == regime]
    regime_names = [s['Strategy'] for s in regime_strats]
    n_r = len(regime_names)

    if n_r == 0:
        print(f"\n  {regime}: No strategies loaded")
        continue

    # Align equity curves
    common_idx = None
    for name in regime_names:
        if name in all_equity:
            eq = all_equity[name]
            if common_idx is None:
                common_idx = eq.index
            else:
                common_idx = common_idx.intersection(eq.index)

    if common_idx is None or len(common_idx) == 0:
        print(f"\n  {regime}: Could not align equity curves")
        continue

    alloc = CASH / n_r
    port_eq = pd.Series(0.0, index=common_idx)
    for name in regime_names:
        if name in all_equity:
            eq_a = all_equity[name].reindex(common_idx)
            port_eq += eq_a / eq_a.iloc[0] * alloc

    port_ret = (port_eq.iloc[-1] / port_eq.iloc[0] - 1) * 100
    port_dd = max_drawdown_pct(port_eq.values) * 100

    print(f"\n  {regime} ({n_r} strategies, ${alloc:,.0f} each):")
    print(f"    Return: {port_ret:+.2f}%  |  Max DD: {port_dd:.2f}%")

    # Worst DD date
    peak = np.maximum.accumulate(port_eq.values)
    dd_series = (port_eq.values - peak) / peak * 100
    worst_idx = np.argmin(dd_series)
    print(f"    Worst DD date: {common_idx[worst_idx]}")

# ============================================================
# PART 3: Cross-Regime Correlation Matrix
# ============================================================
print()
print("=" * 80)
print("PART 3: CROSS-REGIME CORRELATION MATRIX")
print("=" * 80)

# Align all equity curves to common index
all_names = [s['Strategy'] for s in individual_stats if s['Strategy'] in all_equity]
common_idx = None
for name in all_names:
    eq = all_equity[name]
    if common_idx is None:
        common_idx = eq.index
    else:
        common_idx = common_idx.intersection(eq.index)

returns_df = pd.DataFrame()
for name in all_names:
    eq_a = all_equity[name].reindex(common_idx)
    returns_df[name] = eq_a.pct_change().fillna(0)

corr_matrix = returns_df.corr()

# Print abbreviated
abbrevs = [n[:12] for n in all_names]
print(f"\n{'':15s}", end='')
for a in abbrevs:
    print(f" {a:>12s}", end='')
print()

for i, ni in enumerate(all_names):
    print(f"{abbrevs[i]:15s}", end='')
    for j, nj in enumerate(all_names):
        val = corr_matrix.loc[ni, nj]
        if i == j:
            print("         1.00", end='')
        else:
            print(f"        {val:5.2f}", end='')
    print()

# Most correlated pairs
print("\n  Most correlated pairs (risk of concurrent DD):")
pairs = []
for i in range(len(all_names)):
    for j in range(i+1, len(all_names)):
        ri = next(s['Regime'] for s in individual_stats if s['Strategy'] == all_names[i])
        rj = next(s['Regime'] for s in individual_stats if s['Strategy'] == all_names[j])
        pairs.append((all_names[i], all_names[j], corr_matrix.iloc[i, j], ri, rj))
pairs.sort(key=lambda x: abs(x[2]), reverse=True)
for a, b, c, ra, rb in pairs[:8]:
    cross = "CROSS" if ra != rb else "SAME"
    risk = "HIGH" if abs(c) > 0.5 else "MOD" if abs(c) > 0.3 else "LOW"
    print(f"    {a:22s} <-> {b:22s}  r={c:+.3f}  [{risk}] [{cross}: {ra}/{rb}]")

# ============================================================
# PART 4: MONTE CARLO PER REGIME
# ============================================================
print()
print("=" * 80)
print("PART 4: MONTE CARLO SIMULATION (PER REGIME)")
print("=" * 80)

regime_p95 = {}
for regime in ['BULL', 'SIDEWAYS', 'BEAR']:
    pnls = np.array(regime_trades[regime])
    if len(pnls) == 0:
        print(f"\n  {regime}: No trades")
        continue
    n_t = len(pnls)
    print(f"\n  --- {regime} REGIME ({n_t} trades) ---")
    print(f"    Mean P&L: {pnls.mean()*100:.4f}%  |  WR: {(pnls>0).sum()/n_t*100:.1f}%  |  "
          f"Worst trade: {pnls.min()*100:.4f}%  |  Best: {pnls.max()*100:.4f}%")

    mc_dds = run_monte_carlo(pnls)
    p95 = print_mc_results(mc_dds, regime)
    regime_p95[regime] = p95

# ============================================================
# PART 5: COMBINED PORTFOLIO MONTE CARLO
# ============================================================
print()
print("=" * 80)
print("PART 5: COMBINED PORTFOLIO MONTE CARLO (ALL 8 STRATEGIES)")
print("=" * 80)
print("\nThis tests: what if ALL strategies ran simultaneously")
print("(worst-case: regime detector fails and everything fires)")

all_pnls = []
all_trade_records = []
for name in all_names:
    trades = all_trades[name]
    for _, trade in trades.iterrows():
        pnl_pct = trade['PnL'] / CASH
        all_pnls.append(pnl_pct)
        exit_time = trade.get('ExitTime', trade.get('ExitBar', 0))
        all_trade_records.append((exit_time, pnl_pct, name))

all_pnls = np.array(all_pnls)
total_trades = len(all_pnls)

print(f"\n  Total trades: {total_trades}")
print(f"  Mean P&L: {all_pnls.mean()*100:.4f}%  |  WR: {(all_pnls>0).sum()/total_trades*100:.1f}%")
print(f"  Worst trade: {all_pnls.min()*100:.4f}%  |  Best: {all_pnls.max()*100:.4f}%")

# Historical sequential DD
all_trade_records.sort(key=lambda x: x[0])
hist_pnls = np.array([r[1] for r in all_trade_records])
hist_eq = np.ones(total_trades + 1)
for i, pnl in enumerate(hist_pnls):
    hist_eq[i + 1] = hist_eq[i] + pnl
hist_dd = max_drawdown_pct(hist_eq) * 100
print(f"  Historical sequential DD: {hist_dd:.2f}%")

# Full MC
mc_dds_all = run_monte_carlo(all_pnls)
p95_all = print_mc_results(mc_dds_all, "ALL COMBINED")

# ============================================================
# PART 6: PER-STRATEGY RISK CONTRIBUTION
# ============================================================
print()
print("=" * 80)
print("PART 6: PER-STRATEGY RISK CONTRIBUTION")
print("=" * 80)

print(f"\n  {'Strategy':22s} {'Regime':>8s} {'Asset':>4s} {'Trades':>6s} "
      f"{'WR':>5s} {'AvgW':>7s} {'AvgL':>7s} {'WorstT':>8s} {'MaxCons':>7s}")
print("  " + "-" * 85)

for stat in individual_stats:
    name = stat['Strategy']
    if name not in all_trades:
        continue
    trades = all_trades[name]
    pnls = np.array([t['PnL'] for _, t in trades.iterrows()])
    n = len(pnls)
    if n == 0:
        continue
    wins = pnls[pnls > 0]
    losses = pnls[pnls <= 0]
    wr = len(wins) / n * 100
    avg_win = wins.mean() / CASH * 100 if len(wins) > 0 else 0
    avg_loss = losses.mean() / CASH * 100 if len(losses) > 0 else 0
    worst = pnls.min() / CASH * 100

    max_consec = 0
    curr = 0
    for p in pnls:
        if p <= 0:
            curr += 1
            max_consec = max(max_consec, curr)
        else:
            curr = 0

    print(f"  {name:22s} {stat['Regime']:>8s} {stat['Asset']:>4s} {n:6d} "
          f"{wr:4.0f}% {avg_win:+6.3f}% {avg_loss:+6.3f}% {worst:+7.3f}% {max_consec:7d}")

# ============================================================
# PART 7: REDUNDANCY ANALYSIS
# ============================================================
print()
print("=" * 80)
print("PART 7: REDUNDANCY ANALYSIS (DROP-ONE TEST)")
print("=" * 80)
print("\n  Drop each strategy, re-run MC (1000 sims), measure impact on 95th DD.\n")

N_QUICK = 1000
baseline_p95 = np.percentile(mc_dds_all, 5)

for drop_name in all_names:
    remaining = []
    for name in all_names:
        if name == drop_name:
            continue
        trades = all_trades[name]
        for _, trade in trades.iterrows():
            remaining.append(trade['PnL'] / CASH)
    remaining = np.array(remaining)

    mc_dd_drop = np.zeros(N_QUICK)
    for sim in range(N_QUICK):
        shuffled = np.random.permutation(remaining)
        eq = np.ones(len(remaining) + 1)
        for k, pnl in enumerate(shuffled):
            eq[k + 1] = eq[k] + pnl
        mc_dd_drop[sim] = max_drawdown_pct(eq) * 100

    p95_drop = np.percentile(mc_dd_drop, 5)
    delta = p95_drop - baseline_p95
    regime = next(s['Regime'] for s in individual_stats if s['Strategy'] == drop_name)
    marker = " ** MOST REDUNDANT" if delta > 0.1 else (" ** MOST VALUABLE" if delta < -0.2 else "")
    print(f"    Drop {drop_name:22s} [{regime:8s}]: 95th DD = {p95_drop:.2f}%  (delta = {delta:+.2f}%){marker}")

# ============================================================
# PART 8: WORST-CASE DAILY DD ESTIMATION
# ============================================================
print()
print("=" * 80)
print("PART 8: DAILY DD STRESS TEST (CFT 5% daily limit)")
print("=" * 80)

# Estimate worst daily DD from trade data
# Group trades by strategy, use largest single-trade losses
worst_daily_trades = []
for name in all_names:
    trades = all_trades[name]
    pnls = np.array([t['PnL'] for _, t in trades.iterrows()])
    if len(pnls) > 0:
        worst_daily_trades.append(pnls.min() / CASH * 100)

print(f"\n  Worst single-trade loss per strategy:")
for stat in individual_stats:
    name = stat['Strategy']
    if name not in all_trades:
        continue
    trades = all_trades[name]
    pnls = np.array([t['PnL'] for _, t in trades.iterrows()])
    if len(pnls) > 0:
        worst = pnls.min() / CASH * 100
        print(f"    {name:22s}: {worst:+.3f}% of portfolio")

# Worst case: 2-3 strategies lose on same day (within one regime)
for regime in ['BULL', 'SIDEWAYS', 'BEAR']:
    regime_names = [s['Strategy'] for s in individual_stats if s['Regime'] == regime]
    worst_sum = 0
    for name in regime_names:
        if name not in all_trades:
            continue
        trades = all_trades[name]
        pnls = np.array([t['PnL'] for _, t in trades.iterrows()])
        if len(pnls) > 0:
            worst_sum += pnls.min() / CASH * 100
    print(f"\n  {regime}: Simultaneous worst-trade scenario = {worst_sum:.2f}% (all strats lose max on same bar)")
    if abs(worst_sum) > 5:
        print(f"    WARNING: Exceeds CFT 5% daily DD limit!")
    else:
        print(f"    SAFE: Within CFT 5% daily DD limit")

# ============================================================
# FINAL SUMMARY
# ============================================================
print()
print("=" * 80)
print("FINAL SUMMARY")
print("=" * 80)

print(f"\n  Portfolio: {N_STRATS} strategies across 3 regimes")
print(f"  Total backtest trades: {total_trades}")
print()
print(f"  Per-Regime 95th Worst-Case DD:")
for regime, p95 in regime_p95.items():
    verdict = "SAFE" if p95 > -5 else ("MARGINAL" if p95 > -8 else "RISKY")
    print(f"    {regime:8s}: {p95:.2f}%  [{verdict}]")

print(f"\n  Combined (all-strats) 95th Worst-Case DD: {np.percentile(mc_dds_all, 5):.2f}%")
print(f"  Combined Historical Sequential DD: {hist_dd:.2f}%")

overall_p95 = np.percentile(mc_dds_all, 5)
if overall_p95 > -5:
    print(f"\n  OVERALL VERDICT: SAFE for Crypto Fund Trader evaluation")
    print(f"  Even with all strategies running simultaneously, 95th DD stays within 5%")
elif overall_p95 > -8:
    print(f"\n  OVERALL VERDICT: SAFE per-regime, MARGINAL if regime detector fails")
    print(f"  Regime isolation is CRITICAL for risk management")
elif overall_p95 > -10:
    print(f"\n  OVERALL VERDICT: RISKY without regime isolation")
    scale = 8.0 / abs(overall_p95)
    print(f"  Regime isolation required. Or scale to {scale*100:.0f}% for safety margin")
else:
    print(f"\n  OVERALL VERDICT: DANGEROUS without regime isolation")
    scale = 10.0 / abs(overall_p95)
    print(f"  MUST use regime isolation. Max scale: {scale*100:.0f}% of full size")

print()
print("=" * 80)
print("SIMULATION COMPLETE")
print("=" * 80)
