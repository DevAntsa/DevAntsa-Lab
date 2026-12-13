"""
Monte Carlo Simulation + Correlation Analysis for Bull Portfolio v10
====================================================================
Runs the 6 DEPLOYED bull portfolio strategies on their deployed assets,
then performs:
1. Individual strategy stats (sanity check)
2. Portfolio equity curve (historical DD)
3. Strategy correlation matrix (concurrent drawdown risk)
4. Monte Carlo: shuffle trade P&Ls 5000x, measure worst-case DD
5. Prop firm risk assessment (CFT 5-6% DD limit)
6. Per-strategy risk contribution
"""

import sys
import os
import importlib.util
import numpy as np
import pandas as pd
from backtesting import Backtest

# --- CONFIG ---
PORTFOLIO_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(PORTFOLIO_DIR, '..', 'RBI_FullData', 'rbi_full_data')
BULL_DIR = os.path.join(PORTFOLIO_DIR, 'portfolio', 'bull')
CASH = 1_000_000
COMMISSION = 0.001
N_SIMULATIONS = 5000
np.random.seed(42)

# Strategy definitions: (filename, class_name, deployed_asset)
# Portfolio v10: 6 DEPLOYED strategies, 6 unique signal families
STRATEGIES = [
    ('B16_SteepeningSlopeBreakout_SOL4h_Sharpe1.48_DD-3.3pct.py',    'B16_SteepeningSlopeBreakout','SOL-USD-4h.csv'),
    ('T10_DualROCAlignment_BTC1h_Sharpe1.21_DD-6.7pct.py',           'T10_DualROCAlignment',       'BTC-USD-1h.csv'),
    ('T09_DirectionalIgnition_BTC4h_Sharpe1.23_DD-2.7pct.py',        'T09_DirectionalIgnition',    'BTC-USD-4h.csv'),
    ('T07_ATRExpansionBreakout_BTC4h_Sharpe1.22_DD-3.5pct.py',       'T07ATRExpansionBreakout',    'BTC-USD-4h.csv'),
    ('B14_DIBreakoutPyramid_BTC4h_Sharpe1.23_DD-6.7pct.py',          'B14_DIBreakoutPyramid',      'BTC-USD-4h.csv'),
    ('B17_TripleMomentum_SOL4h_Sharpe1.14_DD-1.4pct.py',             'B17_TripleMomentum',         'SOL-USD-4h.csv'),
]

SHORT_NAMES = [
    'SteepenSlope', 'DualROCAlignment', 'DirectionalIgnition',
    'ATRExpansionBreak', 'DIBreakoutPyramid', 'TripleMomentum'
]

def load_data(asset_file):
    path = os.path.join(DATA_DIR, asset_file)
    df = pd.read_csv(path, parse_dates=['datetime'])
    df.set_index('datetime', inplace=True)
    df.columns = [c.capitalize() for c in df.columns]
    for col in ['Open', 'High', 'Low', 'Close', 'Volume']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')
    df.dropna(subset=['Open', 'High', 'Low', 'Close'], inplace=True)
    return df

def load_strategy_class(filename, classname):
    filepath = os.path.join(BULL_DIR, filename)
    spec = importlib.util.spec_from_file_location(filename.replace('.py', ''), filepath)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, classname)

def max_drawdown_pct(equity_series):
    peak = np.maximum.accumulate(equity_series)
    dd = (equity_series - peak) / peak
    return dd.min()

def max_drawdown_dollar(equity_series):
    peak = np.maximum.accumulate(equity_series)
    dd = equity_series - peak
    return dd.min()

# ============================================================
# PART 1: Run all strategies, collect equity curves and trades
# ============================================================
print("=" * 80)
print("BULL PORTFOLIO v10 MONTE CARLO SIMULATION (6 DEPLOYED)")
print("=" * 80)
print(f"\nRunning {len(STRATEGIES)} strategies on deployed assets...")
print(f"Monte Carlo simulations: {N_SIMULATIONS}")
print()

data_cache = {}
all_equity_curves = {}
all_trades = {}
individual_stats = []

N_STRATS = len(STRATEGIES)

for i, (fname, cname, asset) in enumerate(STRATEGIES):
    name = SHORT_NAMES[i]

    if asset not in data_cache:
        data_cache[asset] = load_data(asset)
    df = data_cache[asset]

    StratClass = load_strategy_class(fname, cname)
    bt = Backtest(df, StratClass, cash=CASH, commission=COMMISSION)
    stats = bt.run()

    eq = stats['_equity_curve']['Equity']
    all_equity_curves[name] = eq

    trades = stats['_trades']
    all_trades[name] = trades

    ret = (eq.iloc[-1] / eq.iloc[0] - 1) * 100
    sharpe = stats.get('Sharpe Ratio', 0)
    dd = stats.get('Max. Drawdown [%]', 0)
    n_trades = len(trades)

    individual_stats.append({
        'Strategy': name,
        'Asset': asset.replace('-USD-4h.csv', '').replace('-USD-1h.csv', ''),
        'Return%': ret,
        'Sharpe': sharpe if sharpe == sharpe else 0,
        'MaxDD%': dd,
        'Trades': n_trades,
    })

    print(f"  [{i+1:2d}/{N_STRATS}] {name:25s} {asset[:3]:>3s}  R={ret:+6.1f}%  S={sharpe:5.2f}  DD={dd:6.2f}%  T={n_trades}")

print()

# ============================================================
# PART 2: Portfolio Equity Curve (Historical)
# ============================================================
print("=" * 80)
print("PART 2: PORTFOLIO EQUITY CURVE (HISTORICAL)")
print("=" * 80)

# For strategies on different timeframes (1h vs 4h), resample 1h to 4h for alignment
# Use 4h timestamps as the common grid since 5/6 strategies are 4h
eq_4h = {n: eq for n, eq in all_equity_curves.items() if n != 'DualROCAlignment'}
common_idx = None
for name, eq in eq_4h.items():
    if common_idx is None:
        common_idx = eq.index
    else:
        common_idx = common_idx.intersection(eq.index)

# For DualROCAlignment (1h), resample to 4h by taking every 4th bar
roc_eq = all_equity_curves['DualROCAlignment']
roc_eq_4h = roc_eq.reindex(common_idx, method='ffill')

alloc_per_strat = CASH / N_STRATS

portfolio_equity = pd.Series(0.0, index=common_idx)
for name, eq in all_equity_curves.items():
    if name == 'DualROCAlignment':
        eq_aligned = roc_eq_4h
    else:
        eq_aligned = eq.reindex(common_idx)
    normalized = eq_aligned / eq_aligned.iloc[0] * alloc_per_strat
    portfolio_equity += normalized

port_ret = (portfolio_equity.iloc[-1] / portfolio_equity.iloc[0] - 1) * 100
port_dd = max_drawdown_pct(portfolio_equity.values) * 100
port_peak = np.maximum.accumulate(portfolio_equity.values)
port_dd_dollar = max_drawdown_dollar(portfolio_equity.values)

print(f"\nPortfolio Starting Equity: ${CASH:,.0f} (${alloc_per_strat:,.0f} x {N_STRATS})")
print(f"Portfolio Final Equity:    ${portfolio_equity.iloc[-1]:,.0f}")
print(f"Portfolio Return:          {port_ret:+.2f}%")
print(f"Portfolio Max Drawdown:    {port_dd:.2f}% (${port_dd_dollar:,.0f})")

dd_series = (portfolio_equity.values - port_peak) / port_peak * 100
worst_idx = np.argmin(dd_series)
print(f"Worst DD Date:             {common_idx[worst_idx]}")

# ============================================================
# PART 3: STRATEGY CORRELATION MATRIX
# ============================================================
print()
print("=" * 80)
print("PART 3: STRATEGY CORRELATION MATRIX (BAR-BY-BAR RETURNS)")
print("=" * 80)

returns_df = pd.DataFrame()
for name, eq in all_equity_curves.items():
    if name == 'DualROCAlignment':
        eq_aligned = roc_eq_4h
    else:
        eq_aligned = eq.reindex(common_idx)
    returns_df[name] = eq_aligned.pct_change().fillna(0)

corr_matrix = returns_df.corr()

print("\nCorrelation Matrix (bar-by-bar equity returns):")
print("-" * 120)

# Abbreviated names for display
abbrevs = ['Stp_Sl', 'ROC_Al', 'Dir_Ig', 'ATR_Ex', 'DI_Brk', 'Tri_Mo']
header = "                     " + "  ".join([f"{a:>6s}" for a in abbrevs])
print(header)
for i, name_i in enumerate(SHORT_NAMES):
    row = f"{name_i[:20]:20s} "
    for j, name_j in enumerate(SHORT_NAMES):
        val = corr_matrix.loc[name_i, name_j]
        if i == j:
            row += "  1.00"
        else:
            row += f"  {val:5.2f}"
        row += " "
    print(row)

print("\nMost correlated strategy pairs (risk of concurrent DD):")
pairs = []
for i in range(len(SHORT_NAMES)):
    for j in range(i+1, len(SHORT_NAMES)):
        pairs.append((SHORT_NAMES[i], SHORT_NAMES[j], corr_matrix.iloc[i, j]))
pairs.sort(key=lambda x: abs(x[2]), reverse=True)
for a, b, c in pairs[:8]:
    risk = "HIGH" if abs(c) > 0.5 else "MODERATE" if abs(c) > 0.3 else "LOW"
    print(f"  {a:25s} <-> {b:25s}  r={c:+.3f}  [{risk}]")

print("\nAsset concentration:")
asset_counts = {}
for s in individual_stats:
    a = s['Asset']
    asset_counts[a] = asset_counts.get(a, 0) + 1
for a, c in sorted(asset_counts.items(), key=lambda x: -x[1]):
    print(f"  {a}: {c}/{N_STRATS} strategies ({c/N_STRATS*100:.0f}%)")

# ============================================================
# PART 4: MONTE CARLO SIMULATION
# ============================================================
print()
print("=" * 80)
print("PART 4: MONTE CARLO SIMULATION (TRADE-LEVEL SHUFFLING)")
print("=" * 80)

all_trade_pnls = []
for name in SHORT_NAMES:
    trades = all_trades[name]
    for _, trade in trades.iterrows():
        pnl = trade['PnL']
        pnl_pct = pnl / CASH
        all_trade_pnls.append(pnl_pct)

all_trade_pnls = np.array(all_trade_pnls)
total_trades = len(all_trade_pnls)

print(f"\nTotal trades across all {N_STRATS} strategies: {total_trades}")
print(f"Mean trade P&L: {all_trade_pnls.mean()*100:.4f}% of portfolio")
print(f"Median trade P&L: {np.median(all_trade_pnls)*100:.4f}%")
print(f"Worst single trade: {all_trade_pnls.min()*100:.4f}%")
print(f"Best single trade: {all_trade_pnls.max()*100:.4f}%")
print(f"Win rate: {(all_trade_pnls > 0).sum() / total_trades * 100:.1f}%")

# Historical sequential DD
all_trade_records = []
for name in SHORT_NAMES:
    trades = all_trades[name]
    for _, trade in trades.iterrows():
        pnl_pct = trade['PnL'] / CASH
        exit_time = trade['ExitTime'] if 'ExitTime' in trade.index else trade.get('ExitBar', 0)
        all_trade_records.append((exit_time, pnl_pct))

all_trade_records.sort(key=lambda x: x[0])
historical_pnls = np.array([r[1] for r in all_trade_records])

hist_equity = np.ones(total_trades + 1)
for i, pnl in enumerate(historical_pnls):
    hist_equity[i + 1] = hist_equity[i] + pnl
hist_dd = max_drawdown_pct(hist_equity) * 100

print(f"\nHistorical sequential DD (trades sorted by exit time): {hist_dd:.2f}%")

# Monte Carlo
print(f"\nRunning {N_SIMULATIONS} Monte Carlo simulations...")
mc_drawdowns = np.zeros(N_SIMULATIONS)

for sim in range(N_SIMULATIONS):
    shuffled = np.random.permutation(all_trade_pnls)
    equity = np.ones(total_trades + 1)
    for i, pnl in enumerate(shuffled):
        equity[i + 1] = equity[i] + pnl
    mc_drawdowns[sim] = max_drawdown_pct(equity) * 100

# Results
print(f"\n{'='*80}")
print("MONTE CARLO RESULTS")
print(f"{'='*80}")
print(f"\nHistorical Portfolio DD (bar-level):  {port_dd:.2f}%")
print(f"Historical Sequential DD (trade-level): {hist_dd:.2f}%")
print(f"\nMonte Carlo DD Distribution ({N_SIMULATIONS} simulations):")
print(f"  Best case (min |DD|): {mc_drawdowns.max():.2f}%")
print(f"  Median:               {np.percentile(mc_drawdowns, 50):.2f}%")
print(f"  Mean:                 {mc_drawdowns.mean():.2f}%")
print(f"  75th worst-case:      {np.percentile(mc_drawdowns, 25):.2f}%  (25% of sims worse)")
print(f"  90th worst-case:      {np.percentile(mc_drawdowns, 10):.2f}%  (10% of sims worse)")
print(f"  95th worst-case:      {np.percentile(mc_drawdowns, 5):.2f}%   (5% of sims worse)")
print(f"  99th worst-case:      {np.percentile(mc_drawdowns, 1):.2f}%   (1% of sims worse)")
print(f"  Absolute worst:       {mc_drawdowns.min():.2f}%")

pct_exceed_5 = (mc_drawdowns < -5).sum() / N_SIMULATIONS * 100
pct_exceed_6 = (mc_drawdowns < -6).sum() / N_SIMULATIONS * 100
pct_exceed_8 = (mc_drawdowns < -8).sum() / N_SIMULATIONS * 100
pct_exceed_10 = (mc_drawdowns < -10).sum() / N_SIMULATIONS * 100

# ============================================================
# PART 5: PROP FIRM RISK ASSESSMENT
# ============================================================
print()
print("=" * 80)
print("PART 5: PROP FIRM RISK ASSESSMENT (Crypto Fund Trader)")
print("=" * 80)
print(f"\n  DD Limit     Probability of Breach   Verdict")
print(f"  ---------    ---------------------   -------")
print(f"  -5% (soft)   {pct_exceed_5:5.1f}%                  {'DANGER' if pct_exceed_5 > 20 else 'CAUTION' if pct_exceed_5 > 5 else 'SAFE'}")
print(f"  -6% (CFT)    {pct_exceed_6:5.1f}%                  {'DANGER' if pct_exceed_6 > 10 else 'CAUTION' if pct_exceed_6 > 2 else 'SAFE'}")
print(f"  -8% (hard)   {pct_exceed_8:5.1f}%                  {'DANGER' if pct_exceed_8 > 5 else 'CAUTION' if pct_exceed_8 > 1 else 'SAFE'}")
print(f"  -10%         {pct_exceed_10:5.1f}%                  {'DANGER' if pct_exceed_10 > 2 else 'CAUTION' if pct_exceed_10 > 0.5 else 'SAFE'}")

p95_worst = np.percentile(mc_drawdowns, 5)
print(f"\n  95th worst-case DD: {p95_worst:.2f}%  (only 5% of sims are worse)")
if p95_worst > -5:
    print("  RECOMMENDATION: SAFE for CFT prop firm eval.")
elif p95_worst > -6:
    print("  RECOMMENDATION: MARGINAL for CFT prop firm eval.")
elif p95_worst > -8:
    print("  RECOMMENDATION: RISKY for CFT prop firm eval.")
    print("  95th worst-case DD exceeds -6%. Consider reducing position sizing.")
else:
    print("  RECOMMENDATION: DANGEROUS for CFT prop firm eval.")

if p95_worst < -5:
    safe_scale = 5.0 / abs(p95_worst)
    print(f"\n  To guarantee <5% DD at 95th worst-case: scale allocation to {safe_scale*100:.0f}%")
    safe_scale_6 = 6.0 / abs(p95_worst)
    print(f"  To guarantee <6% DD at 95th worst-case: scale allocation to {safe_scale_6*100:.0f}%")

# ============================================================
# PART 6: PER-STRATEGY RISK CONTRIBUTION
# ============================================================
print()
print("=" * 80)
print("PART 6: PER-STRATEGY RISK CONTRIBUTION")
print("=" * 80)

print(f"\n{'Strategy':25s} {'Asset':>4s} {'Trades':>6s} {'WinR':>5s} {'AvgW':>7s} {'AvgL':>7s} {'WorstT':>8s} {'MaxConsL':>8s}")
print("-" * 80)
for i, name in enumerate(SHORT_NAMES):
    trades = all_trades[name]
    pnls = np.array([t['PnL'] for _, t in trades.iterrows()])
    n = len(pnls)
    wins = pnls[pnls > 0]
    losses = pnls[pnls <= 0]
    wr = len(wins) / max(n, 1) * 100
    avg_win = wins.mean() / CASH * 100 if len(wins) > 0 else 0
    avg_loss = losses.mean() / CASH * 100 if len(losses) > 0 else 0
    worst = pnls.min() / CASH * 100 if n > 0 else 0
    asset_short = individual_stats[i]['Asset']

    max_consec = 0
    curr_consec = 0
    for p in pnls:
        if p <= 0:
            curr_consec += 1
            max_consec = max(max_consec, curr_consec)
        else:
            curr_consec = 0

    print(f"{name:25s} {asset_short:>4s} {n:6d} {wr:4.0f}% {avg_win:+6.2f}% {avg_loss:+6.2f}% {worst:+7.2f}% {max_consec:8d}")

# ============================================================
# PART 7: MOST REDUNDANT STRATEGY ANALYSIS
# ============================================================
print()
print("=" * 80)
print("PART 7: REDUNDANCY ANALYSIS")
print("=" * 80)

print("\nIf we drop the most redundant strategy, how much does portfolio risk change?")
print("(Testing removal of each strategy, re-running Monte Carlo with 1000 sims)\n")

N_QUICK_SIMS = 1000
baseline_p95 = p95_worst

for drop_idx in range(N_STRATS):
    drop_name = SHORT_NAMES[drop_idx]
    remaining_pnls = []
    for j, name in enumerate(SHORT_NAMES):
        if j == drop_idx:
            continue
        trades = all_trades[name]
        for _, trade in trades.iterrows():
            pnl_pct = trade['PnL'] / CASH
            remaining_pnls.append(pnl_pct)
    remaining_pnls = np.array(remaining_pnls)
    n_remaining = len(remaining_pnls)

    mc_dd_drop = np.zeros(N_QUICK_SIMS)
    for sim in range(N_QUICK_SIMS):
        shuffled = np.random.permutation(remaining_pnls)
        equity = np.ones(n_remaining + 1)
        for k, pnl in enumerate(shuffled):
            equity[k + 1] = equity[k] + pnl
        mc_dd_drop[sim] = max_drawdown_pct(equity) * 100

    p95_drop = np.percentile(mc_dd_drop, 5)
    delta = p95_drop - baseline_p95
    marker = " ** MOST REDUNDANT" if delta > 0 else ""
    print(f"  Drop {drop_name:25s}: 95th DD = {p95_drop:.2f}% (delta = {delta:+.2f}%){marker}")

print()
print("=" * 80)
print("SIMULATION COMPLETE")
print("=" * 80)
