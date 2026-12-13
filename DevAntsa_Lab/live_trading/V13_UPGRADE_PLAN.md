# v13 Portfolio Upgrade Plan

## 5 Changes to Deploy (from B35, B36, B37, CB44)

All changes are parameter-level or small logic additions. No architectural changes.

---

### Change 1: CrossAssetBTCSignal → MacroBTCVolumeGate (CB44_S1)
**File:** `strategies_v11/sideways_cross_asset.py`
**What:** Add BTC daily volume gate to check_entry()
**Logic:**
```python
# New class constant
VOL_GATE_FRAC = 0.30  # skip entries when BTC daily vol < 30% of 50-day avg

# In check_entry(), before existing entry logic:
# Fetch BTC daily volume and 50-day rolling avg
# If btc_daily_volume < VOL_GATE_FRAC * btc_vol_50day_avg: return None
```
**Data dependency:** BTC daily volume — available via Bybit V5 klines (public, no key)
**Impact:** S 1.97→1.99, WR 81.1%→82.3%, blocks 6 bad trades over 5yr

---

### Change 2: EhlersInstantTrend POST_BE trail tightening (B35_S3)
**File:** `strategies_v11/bull_ehlers_it.py`
**What:** Change post-breakeven trail multiplier
**Current:** `TRAIL_LOW_MULT = 2.5` (used when below BE_THRESHOLD_R)
**New:** Add post-BE trail override
```python
# New class constants
POST_BE_MULT = 2.0  # tighter trail after breakeven reached
# In calculate_trail(), when position is past BE and R > 0:
# Use POST_BE_MULT instead of TRAIL_LOW_MULT
```
**Impact:** S 1.55→1.69, DD -9.8%→-7.3%

---

### Change 3: DonchianModern POST_BE trail tightening (B36_S1)
**File:** `strategies_v11/bull_donchian_modern.py`
**What:** Same post-BE trail change as Ehlers
**Current:** `TRAIL_LOW_MULT = 3.0`
**New:**
```python
POST_BE_MULT = 2.0  # tighter trail after breakeven
```
**Impact:** S 1.29→1.47, DD essentially same

---

### Change 4: VolumeWeightedTSMOM POST_BE trail tightening (B36_S2)
**File:** `strategies_v11/bull_vw_tsmom.py`
**What:** Same post-BE trail change
**Current:** `TRAIL_LOW_MULT = 3.0`
**New:**
```python
POST_BE_MULT = 2.0  # tighter trail after breakeven
```
**Impact:** S 1.65→1.76, DD -8.1%→-7.7%

---

### Change 5: DonchianModern chop filter (B37_S2)
**File:** `strategies_v11/bull_donchian_modern.py` (stacks on Change 3)
**What:** Add channel-width chop filter to check_entry()
**Logic:**
```python
# New class constant
WIDTH_THRESH = 1.00  # require current channel width > 50-bar avg width

# In compute_indicators():
df["donchian_low"] = df["Low"].rolling(DONCHIAN_PERIOD).min()
df["channel_width"] = df["donchian_high"] - df["donchian_low"]
df["width_avg50"] = df["channel_width"].rolling(50).mean()

# In check_entry(), add gate:
if last["channel_width"] <= WIDTH_THRESH * last["width_avg50"]:
    return None  # chop — channel is compressed
```
**Impact:** DD -5.8%→-4.3%, WR +2.4pp, removes 23 chop trades

---

## Implementation Order

1. Changes 2-4 (POST_BE_MULT on all 3 bull strategies) — same pattern, apply together
2. Change 5 (chop filter on DonchianModern) — stacks on Change 3
3. Change 1 (volume gate on CrossAssetBTCSignal) — independent, needs data_fetcher access for BTC volume

## Testing Plan

1. Apply all 5 changes to strategy files
2. Run portfolio_backtest_v12.py (becomes v13) with all changes active
3. Compare: Sharpe, return, DD, per-strategy P&L, worst day, yearly breakdown
4. Run Monte Carlo on v13 equity curve
5. If v13 passes validation → deploy to Hetzner

## Expected v13 Portfolio Results (projected from component improvements)
- Sharpe: 2.23 → ~2.4+
- Max DD: -12.56% → ~-11.3%
- Returns: similar or slightly higher
- Same 10 strategies, same risk management, tighter execution
