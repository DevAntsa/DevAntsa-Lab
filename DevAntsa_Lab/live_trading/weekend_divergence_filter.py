"""
Weekend Divergence Filter Analysis
Tests: Skip Monday 00:00 entries that follow a weekend fakeout against the weekly trend.
"""
import pandas as pd
import numpy as np
import os

DATA_DIR = os.path.join(
    os.path.expanduser("~"), "MoneyGlich", "moon-dev-ai-agents",
    "DevAntsa_Lab", "RBI_Agents", "RBI_FullData", "rbi_full_data",
)

# Load BTC daily
btc = pd.read_csv(os.path.join(DATA_DIR, "BTC-USD-4h.csv"), parse_dates=["datetime"])
btc_daily = btc.set_index("datetime").resample("1D").agg(
    {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
).dropna().reset_index()
btc_daily["date"] = btc_daily["datetime"].dt.date
btc_daily["dow"] = btc_daily["datetime"].dt.dayofweek

# Build weekly regime + weekend drift profiles
weeks = []
for i in range(len(btc_daily)):
    row = btc_daily.iloc[i]
    if row["dow"] != 0:
        continue
    prev_days = btc_daily.iloc[max(0, i - 7):i]
    fri = prev_days[prev_days["dow"] == 4]
    sun = prev_days[prev_days["dow"] == 6]
    prev_mon = prev_days[prev_days["dow"] == 0]
    if len(fri) == 0 or len(prev_mon) == 0:
        continue
    week_start = prev_mon.iloc[-1]["Open"]
    fri_close = fri.iloc[-1]["Close"]
    sun_close = sun.iloc[-1]["Close"] if len(sun) > 0 else fri_close
    week_return = (fri_close - week_start) / week_start * 100
    weekend_return = (sun_close - fri_close) / fri_close * 100
    week_bullish = week_return > 1.0
    week_bearish = week_return < -1.0
    weekend_opposite = False
    if week_bullish and weekend_return < -0.5:
        weekend_opposite = True
    elif week_bearish and weekend_return > 0.5:
        weekend_opposite = True
    weeks.append({
        "monday_date": row["date"],
        "week_return": week_return,
        "weekend_return": weekend_return,
        "week_bullish": week_bullish,
        "week_bearish": week_bearish,
        "weekend_opposite": weekend_opposite,
    })

weeks_df = pd.DataFrame(weeks)
print(f"Built {len(weeks_df)} week profiles")
print(f"Weeks with weekend divergence: {weeks_df['weekend_opposite'].sum()} ({weeks_df['weekend_opposite'].mean() * 100:.0f}%)")

# Load trades
trades = pd.read_csv(
    os.path.join(os.path.dirname(__file__), "data", "portfolio_trades_v12.csv"),
    parse_dates=["entry_time", "exit_time"],
)
trades["entry_date"] = trades["entry_time"].dt.date
trades["entry_hour"] = trades["entry_time"].dt.hour
trades["dow"] = trades["entry_time"].dt.dayofweek

def should_filter(row):
    if pd.isna(row.get("weekend_opposite")) or not row["weekend_opposite"]:
        return False
    if row["week_bullish"] and row["direction"] == "SHORT":
        return True
    if row["week_bearish"] and row["direction"] == "LONG":
        return True
    return False

# Monday 00:00 analysis
mon_midnight = trades[(trades["dow"] == 0) & (trades["entry_hour"] == 0)].copy()
mon_midnight = mon_midnight.merge(weeks_df, left_on="entry_date", right_on="monday_date", how="left")

normal = mon_midnight[mon_midnight["weekend_opposite"] == False]
diverge = mon_midnight[mon_midnight["weekend_opposite"] == True]

print(f"\nMonday 00:00 UTC trades: {len(mon_midnight)}")
print(f"\n  Normal weeks: {len(normal)} trades")
if len(normal) > 0:
    wr = (normal["pnl"] > 0).sum() / len(normal) * 100
    print(f"    WR: {wr:.1f}%  Avg: ${normal['pnl'].mean():+,.0f}  Total: ${normal['pnl'].sum():+,.0f}")

print(f"\n  Divergence weeks: {len(diverge)} trades")
if len(diverge) > 0:
    wr = (diverge["pnl"] > 0).sum() / len(diverge) * 100
    print(f"    WR: {wr:.1f}%  Avg: ${diverge['pnl'].mean():+,.0f}  Total: ${diverge['pnl'].sum():+,.0f}")
    print(f"\n  Details:")
    for _, t in diverge.iterrows():
        print(f"    {t['entry_date']} {t['strategy']:25s} {t['direction']:5s} {t['asset']:10s} P&L: ${t['pnl']:+10,.0f} | Week: {t['week_return']:+.1f}% | WE: {t['weekend_return']:+.1f}%")

# Apply complex filter
print(f"\n{'=' * 75}")
print("COMPLEX FILTER: Skip Mon 00:00 entries against weekly regime during divergence")
print(f"{'=' * 75}")

mon_midnight["would_filter"] = mon_midnight.apply(should_filter, axis=1)
filtered_out = mon_midnight[mon_midnight["would_filter"] == True]
kept = mon_midnight[mon_midnight["would_filter"] == False]

print(f"\nWould filter: {len(filtered_out)} trades")
print(f"Would keep: {len(kept)} trades")

if len(filtered_out) > 0:
    print(f"\nFiltered trades (would be skipped):")
    for _, t in filtered_out.iterrows():
        print(f"  {t['entry_date']} {t['strategy']:25s} {t['direction']:5s} {t['asset']:10s} P&L: ${t['pnl']:+10,.0f} | Week: {t['week_return']:+.1f}% WE: {t['weekend_return']:+.1f}%")
    total_filtered_pnl = filtered_out["pnl"].sum()
    print(f"\n  Total P&L of filtered trades: ${total_filtered_pnl:+,.0f}")
    if total_filtered_pnl < 0:
        print(f"  WOULD HAVE SAVED ${abs(total_filtered_pnl):,.0f}")
    else:
        print(f"  WOULD HAVE COST ${total_filtered_pnl:,.0f}")

# Broader: ALL Monday entries during divergence
print(f"\n{'=' * 75}")
print("BROADER: All Monday entries during divergence weeks (all hours)")
print(f"{'=' * 75}")

all_mon = trades[trades["dow"] == 0].copy()
all_mon = all_mon.merge(weeks_df, left_on="entry_date", right_on="monday_date", how="left")
all_mon["would_filter"] = all_mon.apply(should_filter, axis=1)
all_filtered = all_mon[all_mon["would_filter"] == True]

if len(all_filtered) > 0:
    print(f"Monday trades during divergence: {len(all_mon[all_mon['weekend_opposite'] == True])}")
    print(f"Would filter (against-regime): {len(all_filtered)}")
    print(f"P&L of filtered: ${all_filtered['pnl'].sum():+,.0f}")
    if all_filtered["pnl"].sum() < 0:
        print(f"WOULD HAVE SAVED ${abs(all_filtered['pnl'].sum()):,.0f}")
    else:
        print(f"WOULD HAVE COST ${all_filtered['pnl'].sum():,.0f}")
    print(f"\nDetails:")
    for _, t in all_filtered.iterrows():
        print(f"  {t['entry_date']} {t['entry_hour']:02d}:00 {t['strategy']:25s} {t['direction']:5s} P&L: ${t['pnl']:+10,.0f}")

# Portfolio impact
print(f"\n{'=' * 75}")
print("PORTFOLIO IMPACT")
print(f"{'=' * 75}")
total_pnl = trades["pnl"].sum()
after_filter = total_pnl - (all_filtered["pnl"].sum() if len(all_filtered) > 0 else 0)
print(f"  Baseline P&L: ${total_pnl:+,.0f}")
print(f"  After filter: ${after_filter:+,.0f}")
print(f"  Delta: ${after_filter - total_pnl:+,.0f}")
print(f"  Trades removed: {len(all_filtered)} of {len(trades)} ({len(all_filtered) / len(trades) * 100:.1f}%)")
