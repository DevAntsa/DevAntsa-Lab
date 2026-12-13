"""
Analyze bear portfolio trade timing distribution.
Question: Do trades cluster in major crashes or spread across smaller bear periods?
"""
import os
import importlib.util
import numpy as np
import pandas as pd
from backtesting import Backtest

PORTFOLIO_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(PORTFOLIO_DIR, '..', 'RBI_FullData', 'rbi_full_data')
BEAR_DIR = os.path.join(PORTFOLIO_DIR, 'portfolio', 'bear')
CASH = 1_000_000
COMMISSION = 0.001

# 9-strategy portfolio
STRATEGIES = [
    ('bear_structural_fade.py',      'T04StructuralFade',              'ETH-USD-4h.csv'),
    ('bear_bearish_lower_high.py',   'T17_BearishLowerHigh',           'ETH-USD-4h.csv'),
    ('bear_accel_breakdown.py',      'AcceleratingBreakdownStrategy',  'ETH-USD-4h.csv'),
    ('bear_ema_rejection_adx.py',    'T08EMARejectionADX',             'ETH-USD-4h.csv'),
    ('bear_mfi_distribution.py',     'MFIDistribution',                'ETH-USD-4h.csv'),
    ('bear_panic_acceleration.py',   'T10_PanicAcceleration',          'BTC-USD-4h.csv'),
    ('bear_expansion_breakdown.py',  'ExpansionBreakdown',             'BTC-USD-4h.csv'),
    ('bear_worsening_momentum.py',   'WorseningMomentum',              'SOL-USD-4h.csv'),
    ('B12_ExpandingBodyBear_SOL4h_Sharpe1.07_DD-2.9pct.py', 'ExpandingBodyBear', 'SOL-USD-4h.csv'),
]

SHORT_NAMES = [
    'StructuralFade', 'BearishLowerHigh', 'AccelBreakdown',
    'EMARejectionADX', 'MFIDistribution', 'PanicAcceleration',
    'ExpansionBreakdown', 'WorseningMomentum', 'ExpandingBodyBear'
]

# Known market periods
MARKET_PERIODS = [
    ('2021-01', '2021-04', 'BULL RUN (BTC 30K->64K)'),
    ('2021-05', '2021-07', 'MINI CRASH (BTC 64K->29K)'),
    ('2021-08', '2021-10', 'RECOVERY (BTC 29K->67K)'),
    ('2021-11', '2022-01', 'TOP + DECLINE (BTC 67K->35K)'),
    ('2022-02', '2022-05', 'SLOW BLEED (BTC 44K->29K)'),
    ('2022-06', '2022-08', 'LUNA/3AC CRASH (BTC 29K->20K)'),
    ('2022-09', '2022-11', 'FTX CRASH (BTC 20K->16K)'),
    ('2022-12', '2023-03', 'BOTTOM + RECOVERY (BTC 16K->28K)'),
    ('2023-04', '2023-09', 'SIDEWAYS (BTC 26K->27K)'),
    ('2023-10', '2023-12', 'BULL START (BTC 27K->42K)'),
    ('2024-01', '2024-03', 'ETF RALLY (BTC 42K->73K)'),
    ('2024-04', '2024-06', 'CONSOLIDATION (BTC 73K->62K)'),
    ('2024-07', '2024-09', 'SUMMER CHOP (BTC 55K->65K)'),
    ('2024-10', '2024-12', 'TRUMP RALLY (BTC 65K->96K)'),
    ('2025-01', '2025-06', 'ATH + CORRECTION (BTC 96K->varied)'),
    ('2025-07', '2025-12', 'LATE 2025'),
    ('2026-01', '2026-02', 'EARLY 2026'),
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
    filepath = os.path.join(BEAR_DIR, filename)
    spec = importlib.util.spec_from_file_location(filename.replace('.py', ''), filepath)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, classname)

# Run all strategies, collect trades
data_cache = {}
all_trades_list = []

print("=" * 90)
print("BEAR PORTFOLIO TRADE TIMING ANALYSIS")
print("=" * 90)

for i, (fname, cname, asset) in enumerate(STRATEGIES):
    name = SHORT_NAMES[i]
    if asset not in data_cache:
        data_cache[asset] = load_data(asset)
    df = data_cache[asset]
    StratClass = load_strategy_class(fname, cname)
    bt = Backtest(df, StratClass, cash=CASH, commission=COMMISSION)
    stats = bt.run()
    trades = stats['_trades']
    for _, t in trades.iterrows():
        entry_time = t['EntryTime'] if 'EntryTime' in t.index else t.get('EntryBar', None)
        exit_time = t['ExitTime'] if 'ExitTime' in t.index else t.get('ExitBar', None)
        pnl = t['PnL']
        all_trades_list.append({
            'strategy': name,
            'asset': asset[:3],
            'entry': entry_time,
            'exit': exit_time,
            'pnl': pnl,
            'pnl_pct': pnl / CASH * 100,
            'win': pnl > 0,
        })

trades_df = pd.DataFrame(all_trades_list)
trades_df['exit'] = pd.to_datetime(trades_df['exit'])
trades_df['entry'] = pd.to_datetime(trades_df['entry'])
trades_df['year'] = trades_df['exit'].dt.year
trades_df['quarter'] = trades_df['exit'].dt.to_period('Q').astype(str)
trades_df['month'] = trades_df['exit'].dt.to_period('M').astype(str)

total_trades = len(trades_df)
total_pnl = trades_df['pnl_pct'].sum()

# ============================================================
# 1. TRADES BY YEAR
# ============================================================
print("\n" + "=" * 90)
print("1. TRADES BY YEAR")
print("=" * 90)
yearly = trades_df.groupby('year').agg(
    trades=('pnl', 'count'),
    wins=('win', 'sum'),
    total_pnl=('pnl_pct', 'sum'),
    avg_pnl=('pnl_pct', 'mean'),
    max_win=('pnl_pct', 'max'),
    max_loss=('pnl_pct', 'min'),
).reset_index()

for _, row in yearly.iterrows():
    wr = row['wins'] / row['trades'] * 100 if row['trades'] > 0 else 0
    pct_of_total = row['trades'] / total_trades * 100
    pnl_pct_of_total = row['total_pnl'] / total_pnl * 100 if total_pnl != 0 else 0
    print(f"  {int(row['year'])}: {int(row['trades']):3d} trades ({pct_of_total:4.1f}%)  "
          f"WR={wr:4.0f}%  PnL={row['total_pnl']:+6.2f}% ({pnl_pct_of_total:4.1f}% of total)  "
          f"avgPnL={row['avg_pnl']:+5.3f}%  best={row['max_win']:+5.2f}%  worst={row['max_loss']:+5.2f}%")

# ============================================================
# 2. TRADES BY QUARTER
# ============================================================
print("\n" + "=" * 90)
print("2. TRADES BY QUARTER (concentration check)")
print("=" * 90)
quarterly = trades_df.groupby('quarter').agg(
    trades=('pnl', 'count'),
    wins=('win', 'sum'),
    total_pnl=('pnl_pct', 'sum'),
).reset_index()

for _, row in quarterly.iterrows():
    wr = row['wins'] / row['trades'] * 100 if row['trades'] > 0 else 0
    bar = '#' * int(row['trades'] / 2)
    pct = row['trades'] / total_trades * 100
    print(f"  {row['quarter']}: {int(row['trades']):3d} trades ({pct:4.1f}%)  WR={wr:4.0f}%  PnL={row['total_pnl']:+6.2f}%  {bar}")

# ============================================================
# 3. TRADES BY MARKET PERIOD
# ============================================================
print("\n" + "=" * 90)
print("3. TRADES BY MARKET PERIOD")
print("=" * 90)

for start, end, label in MARKET_PERIODS:
    mask = (trades_df['exit'] >= start) & (trades_df['exit'] < pd.Timestamp(end) + pd.offsets.MonthEnd(1))
    period_trades = trades_df[mask]
    n = len(period_trades)
    if n == 0:
        print(f"  {label:45s}  0 trades")
        continue
    wins = period_trades['win'].sum()
    wr = wins / n * 100
    pnl = period_trades['pnl_pct'].sum()
    avg = period_trades['pnl_pct'].mean()
    strats_active = period_trades['strategy'].nunique()
    bar = '#' * int(n / 2)
    regime = "BEAR" if "CRASH" in label or "BLEED" in label or "DECLINE" in label else "BULL" if "BULL" in label or "RALLY" in label or "RECOVERY" in label or "ATH" in label else "MIXED"
    print(f"  {label:45s}  {n:3d} trades  WR={wr:4.0f}%  PnL={pnl:+6.2f}%  avg={avg:+5.3f}%  strats={strats_active}  [{regime}]  {bar}")

# ============================================================
# 4. PER-STRATEGY TEMPORAL SPREAD
# ============================================================
print("\n" + "=" * 90)
print("4. PER-STRATEGY TEMPORAL SPREAD (first trade -> last trade)")
print("=" * 90)

for name in SHORT_NAMES:
    st = trades_df[trades_df['strategy'] == name]
    n = len(st)
    if n == 0:
        print(f"  {name:25s}  NO TRADES")
        continue
    first = st['entry'].min()
    last = st['exit'].max()
    span_days = (last - first).days
    span_years = span_days / 365.25
    trades_per_year = n / span_years if span_years > 0 else 0

    # Count years with at least 1 trade
    years_active = st['year'].nunique()
    total_years = trades_df['year'].nunique()

    # Longest gap between trades
    exits_sorted = st['exit'].sort_values().reset_index(drop=True)
    if len(exits_sorted) > 1:
        gaps = exits_sorted.diff().dropna()
        max_gap_days = gaps.max().days
        avg_gap_days = gaps.mean().days
    else:
        max_gap_days = 0
        avg_gap_days = 0

    pnl = st['pnl_pct'].sum()
    wr = st['win'].sum() / n * 100

    print(f"  {name:25s}  {n:3d} trades  {first.strftime('%Y-%m')} -> {last.strftime('%Y-%m')}  "
          f"span={span_years:.1f}yr  {trades_per_year:.1f}/yr  "
          f"active={years_active}/{total_years}yr  gap_max={max_gap_days:3d}d  gap_avg={avg_gap_days:3d}d  "
          f"WR={wr:.0f}%  PnL={pnl:+.2f}%")

# ============================================================
# 5. CRASH vs NON-CRASH CONCENTRATION
# ============================================================
print("\n" + "=" * 90)
print("5. CRASH vs NON-CRASH PnL CONCENTRATION")
print("=" * 90)

# Define major crash periods
crash_periods = [
    ('2021-05-01', '2021-07-31', 'May 2021 crash'),
    ('2021-11-15', '2022-01-31', 'Nov 2021 top decline'),
    ('2022-02-01', '2022-08-31', 'LUNA/3AC bear'),
    ('2022-09-01', '2022-12-31', 'FTX crash'),
    ('2024-04-01', '2024-06-30', 'Post-ETF correction'),
    ('2025-01-15', '2025-03-31', 'Early 2025 correction'),
]

crash_mask = pd.Series(False, index=trades_df.index)
for start, end, _ in crash_periods:
    crash_mask |= (trades_df['exit'] >= start) & (trades_df['exit'] <= end)

crash_trades = trades_df[crash_mask]
noncrash_trades = trades_df[~crash_mask]

crash_n = len(crash_trades)
noncrash_n = len(noncrash_trades)
crash_pnl = crash_trades['pnl_pct'].sum()
noncrash_pnl = noncrash_trades['pnl_pct'].sum()
crash_wr = crash_trades['win'].sum() / crash_n * 100 if crash_n > 0 else 0
noncrash_wr = noncrash_trades['win'].sum() / noncrash_n * 100 if noncrash_n > 0 else 0

print(f"\n  CRASH periods ({len(crash_periods)} events):")
print(f"    Trades: {crash_n} ({crash_n/total_trades*100:.1f}%)")
print(f"    PnL:    {crash_pnl:+.2f}% ({crash_pnl/total_pnl*100:.1f}% of total profit)")
print(f"    WR:     {crash_wr:.0f}%")
print(f"    Avg:    {crash_trades['pnl_pct'].mean():+.3f}% per trade")

print(f"\n  NON-CRASH periods:")
print(f"    Trades: {noncrash_n} ({noncrash_n/total_trades*100:.1f}%)")
print(f"    PnL:    {noncrash_pnl:+.2f}% ({noncrash_pnl/total_pnl*100:.1f}% of total profit)")
print(f"    WR:     {noncrash_wr:.0f}%")
print(f"    Avg:    {noncrash_trades['pnl_pct'].mean():+.3f}% per trade")

# Per-strategy crash dependence
print(f"\n  Per-strategy crash dependence:")
print(f"  {'Strategy':25s}  {'CrashPnL':>8s}  {'NonCrPnL':>8s}  {'CrashPct':>8s}  {'Verdict':>12s}")
print(f"  {'-'*70}")
for name in SHORT_NAMES:
    st = trades_df[trades_df['strategy'] == name]
    st_crash = st[crash_mask[st.index]]
    st_noncrash = st[~crash_mask[st.index]]
    c_pnl = st_crash['pnl_pct'].sum()
    nc_pnl = st_noncrash['pnl_pct'].sum()
    total_strat_pnl = c_pnl + nc_pnl
    c_pct = c_pnl / total_strat_pnl * 100 if total_strat_pnl != 0 else 0

    if c_pct > 80:
        verdict = "CRASH-ONLY"
    elif c_pct > 60:
        verdict = "CRASH-HEAVY"
    elif c_pct > 40:
        verdict = "BALANCED"
    elif nc_pnl > 0 and c_pnl > 0:
        verdict = "SPREAD"
    elif nc_pnl <= 0:
        verdict = "CRASH-ONLY"
    else:
        verdict = "NON-CRASH"

    print(f"  {name:25s}  {c_pnl:+7.2f}%  {nc_pnl:+7.2f}%  {c_pct:+7.1f}%  {verdict:>12s}")

# ============================================================
# 6. MONTHLY TRADE HEATMAP (compact)
# ============================================================
print("\n" + "=" * 90)
print("6. MONTHLY TRADE COUNT + PnL (are there long dry spells?)")
print("=" * 90)

monthly = trades_df.groupby('month').agg(
    trades=('pnl', 'count'),
    pnl=('pnl_pct', 'sum'),
    wins=('win', 'sum'),
).reset_index()

# Find dry months (0 trades)
all_months = pd.period_range(trades_df['exit'].min(), trades_df['exit'].max(), freq='M')
active_months = set(monthly['month'].values)
dry_months = [str(m) for m in all_months if str(m) not in active_months]

print(f"\n  Total months in data range: {len(all_months)}")
print(f"  Months with trades: {len(active_months)} ({len(active_months)/len(all_months)*100:.0f}%)")
print(f"  Dry months (0 trades): {len(dry_months)} ({len(dry_months)/len(all_months)*100:.0f}%)")

if dry_months:
    # Group consecutive dry months
    print(f"\n  Dry spells:")
    i = 0
    while i < len(dry_months):
        start = dry_months[i]
        j = i
        while j + 1 < len(dry_months):
            curr = pd.Period(dry_months[j], freq='M')
            next_m = pd.Period(dry_months[j+1], freq='M')
            if next_m == curr + 1:
                j += 1
            else:
                break
        end = dry_months[j]
        length = j - i + 1
        if length >= 2:
            print(f"    {start} to {end} ({length} months)")
        else:
            print(f"    {start} (1 month)")
        i = j + 1

# Winning vs losing months
print(f"\n  Monthly P&L distribution:")
winning_months = monthly[monthly['pnl'] > 0]
losing_months = monthly[monthly['pnl'] <= 0]
print(f"    Winning months: {len(winning_months)} ({len(winning_months)/len(monthly)*100:.0f}%)")
print(f"    Losing months:  {len(losing_months)} ({len(losing_months)/len(monthly)*100:.0f}%)")
print(f"    Avg winning month PnL: {winning_months['pnl'].mean():+.3f}%")
print(f"    Avg losing month PnL:  {losing_months['pnl'].mean():+.3f}%")

print("\n" + "=" * 90)
print("ANALYSIS COMPLETE")
print("=" * 90)
