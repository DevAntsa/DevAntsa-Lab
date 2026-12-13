"""
Analyze historical FNG winters: every time FNG dropped below 35,
how long until it confirmed above 35 (7-day sustained), and how it
recovered.

Definitions:
  WINTER_START: first day after FNG drops below 35 (any single print)
  WINTER_END: first day where FNG has been ≥ 35 for 7 consecutive days
  HARD_WINTER: any segment where FNG sits BELOW 25 (extreme fear)

For each winter:
  - duration (days below 35 until 7d-confirm)
  - depth (lowest FNG print)
  - days in extreme fear (<25)
  - days from low to confirmed-buy
"""
import pandas as pd
from datetime import timedelta

CSV = r"C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results\fng_history.csv"

df = pd.read_csv(CSV, parse_dates=["date"]).sort_values("date").reset_index(drop=True)
df["fng"] = df["fng"].astype(int)

print(f"Data range: {df['date'].iloc[0].date()} to {df['date'].iloc[-1].date()} ({len(df)} days)")
print()

# Mark each day's regime status
below_35 = df["fng"] < 35
below_25 = df["fng"] < 25

# Find FNG winters — segments where FNG dipped below 35
# A winter is bookended by a 7-consecutive-day above-35 confirmation
# Use rolling 7-day min: where the 7-day rolling minimum of FNG is >= 35,
# that day marks the END of the prior winter (i.e. confirmed buy signal)

df["fng_7d_min"] = df["fng"].rolling(7, min_periods=7).min()
df["confirmed_above"] = df["fng_7d_min"] >= 35

# Walk through and identify winter episodes
winters = []
i = 0
while i < len(df):
    if df["fng"].iloc[i] < 35:
        # Winter starts
        start_idx = i
        # Find next confirmed-above-35 (7d sustained)
        end_idx = None
        for j in range(i + 1, len(df)):
            if df["confirmed_above"].iloc[j]:
                # The confirmation marks "buy signal" — winter officially over.
                # But the WINTER ENDED when the 7-day window started, which is j-6.
                end_idx = j
                break
        if end_idx is None:
            # Winter still ongoing
            end_idx = len(df) - 1
            ongoing = True
        else:
            ongoing = False

        segment = df.iloc[start_idx:end_idx + 1]
        winters.append({
            "start": segment["date"].iloc[0].date(),
            "end_confirmed": segment["date"].iloc[-1].date(),
            "duration_days": (segment["date"].iloc[-1] - segment["date"].iloc[0]).days,
            "low_fng": int(segment["fng"].min()),
            "low_date": segment.loc[segment["fng"].idxmin(), "date"].date(),
            "days_extreme_fear": int((segment["fng"] < 25).sum()),
            "days_below_35": int((segment["fng"] < 35).sum()),
            "days_low_to_confirm": (segment["date"].iloc[-1] - segment.loc[segment["fng"].idxmin(), "date"]).days,
            "ongoing": ongoing,
        })
        i = end_idx + 1
    else:
        i += 1

print(f"Found {len(winters)} historical FNG winters since 2018:\n")

# Pretty print each winter
print(f"{'#':>3}  {'Start':<11}  {'Confirmed':<11}  {'Days':>5}  {'Low':>4}  {'LowDate':<11}  {'XF':>3}  {'<35':>4}  {'L→Conf':>7}  Status")
print("-" * 105)
for n, w in enumerate(winters, 1):
    status = "ONGOING" if w["ongoing"] else "ended"
    print(f"{n:>3}  {w['start']!s:<11}  {w['end_confirmed']!s:<11}  {w['duration_days']:>5}  {w['low_fng']:>4}  {w['low_date']!s:<11}  {w['days_extreme_fear']:>3}  {w['days_below_35']:>4}  {w['days_low_to_confirm']:>7}  {status}")

# Stats on completed winters only
completed = [w for w in winters if not w["ongoing"]]
if completed:
    durations = [w["duration_days"] for w in completed]
    extreme_fear_days = [w["days_extreme_fear"] for w in completed]
    low_to_confirm = [w["days_low_to_confirm"] for w in completed]
    lows = [w["low_fng"] for w in completed]

    print(f"\n=== Completed Winter Stats (n={len(completed)}) ===")
    print(f"Winter duration days:")
    print(f"  median: {sorted(durations)[len(durations)//2]}")
    print(f"  mean:   {sum(durations)/len(durations):.1f}")
    print(f"  min:    {min(durations)}")
    print(f"  max:    {max(durations)}")
    print(f"  p25/p75: {sorted(durations)[len(durations)//4]} / {sorted(durations)[3*len(durations)//4]}")

    print(f"\nLow → confirmed-buy (days from FNG bottom to 7d-above-35):")
    print(f"  median: {sorted(low_to_confirm)[len(low_to_confirm)//2]}")
    print(f"  mean:   {sum(low_to_confirm)/len(low_to_confirm):.1f}")
    print(f"  min:    {min(low_to_confirm)}")
    print(f"  max:    {max(low_to_confirm)}")

    print(f"\nFNG low (lowest print of each winter):")
    print(f"  median: {sorted(lows)[len(lows)//2]}")
    print(f"  min:    {min(lows)}")
    print(f"  max:    {max(lows)}")

# Current ongoing
ongoing_w = [w for w in winters if w["ongoing"]]
if ongoing_w:
    ow = ongoing_w[0]
    print(f"\n=== ONGOING WINTER ===")
    print(f"  Started:        {ow['start']}")
    print(f"  Days so far:    {ow['duration_days']}")
    print(f"  Lowest FNG:     {ow['low_fng']} on {ow['low_date']}")
    print(f"  Days extreme fear (<25): {ow['days_extreme_fear']}")
    print(f"  Days below 35:           {ow['days_below_35']}")
    print(f"  Days since FNG low:      {ow['days_low_to_confirm']}")

# Year-by-year context
print(f"\n=== Year-by-year days below 35 ===")
df["year"] = df["date"].dt.year
yearly = df.groupby("year").apply(
    lambda g: pd.Series({
        "total_days": len(g),
        "days_below_35": (g["fng"] < 35).sum(),
        "days_extreme_fear": (g["fng"] < 25).sum(),
        "avg_fng": g["fng"].mean(),
        "min_fng": g["fng"].min(),
    })
)
print(yearly.to_string(float_format=lambda x: f"{x:.1f}"))
