# Liquidation-Based RBI Agent Implementation Plan v2.0
## For Sideways Market Trading with Liquidity Data (PRODUCTION-GRADE)

**Created:** January 11, 2026
**Revised:** January 11, 2026 (Post-Reality-Check)
**Author:** Moon Dev AI System
**Status:** Planning Phase (NO CODE WRITTEN YET)
**Validation:** Anti-Phantom-Alpha Rules Integrated

---

## Table of Contents
1. [Executive Summary](#executive-summary)
2. [Anti-Phantom-Alpha Rules](#anti-phantom-alpha-rules)
3. [Current System Analysis](#current-system-analysis)
4. [New System Architecture](#new-system-architecture)
5. [Data Sources & Collection](#data-sources--collection)
6. [RBI Agent Modifications](#rbi-agent-modifications)
7. [Ideas Log Structure](#ideas-log-structure)
8. [Backtesting Framework](#backtesting-framework)
9. [Implementation Phases](#implementation-phases)
10. [Technical Requirements](#technical-requirements)
11. [Risk Considerations](#risk-considerations)

---

## Executive Summary

### Vision
Create a production-grade RBI (Research-Based Inference) agent that combines:
- **Traditional OHLCV candlestick data** (existing system)
- **Liquidation order flow data** (NEW - raw events + engineered features)
- **Hard alpha features** (absorption, exhaustion, directional pressure)
- **Realistic execution modeling** (slippage, spreads, regime transitions)
- **Rigorous validation** (walk-forward, conditional uplift, stability metrics)

### Core Objective
Test and discover **robust, evidence-based** trading strategies for sideways crypto markets by analyzing liquidation microstructure patterns that survive realistic execution costs.

### Key Innovations
1. **Multi-Resolution Data**: Raw events (5m) → Features (15m) → Trading (1h)
2. **Hard Alpha Features**: Absorption, exhaustion timing, directional pressure
3. **Conditional Uplift Validation**: Prove liquidation signals add real edge
4. **Execution Realism**: Slippage affects fills, not just returns
5. **Walk-Forward Testing**: No overfitting, stability required

### Critical Reality Checks Built In
**What This System CAN Do:**
- Detect executed liquidation events in real-time
- Identify liquidation exhaustion and absorption patterns
- Validate if liquidation signals improve mean reversion timing

**What This System CANNOT Do:**
- Predict future liquidation levels (no "liquidation heatmap")
- See limit order book beyond top-of-book (unless we add L2 data later)
- Front-run liquidations (we see executions, not pending liquidations)

**Honest Acknowledgment:**
We're trading liquidation **prints** (executed events), not predictive liquidation maps. Any "where will liquidations happen" features are derived estimates, not ground truth.

---

## Anti-Phantom-Alpha Rules

These rules prevent building strategies that work in backtest but die live:

### Rule 1: No Time Travel (Lookahead Prevention)
**Problem:** Feature rollups can accidentally use future data
**Fix:**
```python
# WRONG: Can lookahead
df_1h['liq_spike'] = df_15m['liq_zscore'].rolling(4).max()

# CORRECT: Explicit resampling with proper labels
df_15m_features = calculate_liq_features(df_15m)  # Features on 15m bars
df_1h_features = df_15m_features.resample(
    '1H',
    label='right',      # Label by end of period
    closed='right'      # Include bars up to end time
).agg({
    'liq_zscore': 'max',
    'liq_impact': 'mean',
    'liq_total': 'sum'
})

# Merge into 1h OHLCV with same label convention
df_1h = df_1h_ohlcv.merge(df_1h_features, left_index=True, right_index=True, how='left')
```

### Rule 2: No Regime Pre-Filtering (Time Continuity)
**Problem:** Filtering to sideways periods breaks time continuity
**Fix:**
```python
# WRONG: Teleports through risky periods
df_sideways = df[df['IS_SIDEWAYS']]
bt = Backtest(df_sideways, Strategy, ...)

# CORRECT: Full dataset, regime-aware entries
class Strategy(Strategy):
    def next(self):
        # Only ENTER during sideways regime
        if not self.position and self.data.IS_SIDEWAYS[-1]:
            # Entry logic...
            pass

        # Exit if regime flips while in position
        if self.position and not self.data.IS_SIDEWAYS[-1]:
            self.position.close()  # Force exit on regime change
```

### Rule 3: Execution Realism Affects Fills (Not Just Returns)
**Problem:** Post-processing slippage doesn't affect stops/targets
**Fix:**
```python
# WRONG: Slippage after the fact
stats = bt.run()
stats['Return'] -= slippage_cost

# CORRECT: Slippage affects entry/exit prices
class RealisticStrategy(Strategy):
    def next(self):
        if signal_to_buy:
            # Calculate slippage before entering
            atr = self.atr[-1]
            slippage = atr * 0.15  # 15% of ATR

            # Adjust entry price (worse fill)
            entry_price = self.data.Close[-1] * (1 + slippage / self.data.Close[-1])

            # Adjust stop (account for slippage on exit too)
            stop_price = entry_price - (2.5 * atr) - slippage

            # Only enter if edge > costs
            expected_move = abs(self.target_price - entry_price)
            total_cost = 0.004 + (slippage * 2)  # Commission + round-trip slippage

            if expected_move > total_cost + 0.015:  # Need >1.5% net edge
                self.buy(limit=entry_price, sl=stop_price)
```

### Rule 4: Validate with Evidence, Not Correlation
**Problem:** `np.corrcoef(entries, liq_at_entries)` is mathematically broken
**Fix:**
```python
# WRONG: Meaningless correlation
liq_correlation = np.corrcoef(entry_times, liq_values)[0, 1]

# CORRECT: Conditional uplift metrics
def validate_liquidation_edge(trades_df, market_df):
    # Did trades during liq spikes perform better?
    trades_df['had_liq_spike'] = trades_df['EntryTime'].isin(
        market_df[market_df['liq_zscore'] > 1.5].index
    )

    expectancy_with_liq = trades_df[trades_df['had_liq_spike']]['PnL'].mean()
    expectancy_without_liq = trades_df[~trades_df['had_liq_spike']]['PnL'].mean()

    conditional_uplift = expectancy_with_liq - expectancy_without_liq

    # MUST be >0.5% improvement to matter
    return conditional_uplift > 0.005
```

### Rule 5: Walk-Forward with Constrained Optimization
**Problem:** Grid searching every window overfits to noise
**Fix:**
```python
# WRONG: Reoptimize every window (hyperparameter overfitting)
for window in walk_forward_windows:
    stats = bt.optimize(param1=range(10, 50), param2=range(5, 20))

# CORRECT: Calibrate once, validate forward
# Option A: Single calibration
params = bt.optimize(train_data, param1=range(10, 50, 5), param2=range(5, 20, 3))
for test_window in windows:
    test_stats = bt.run(test_window, **params)  # Same params, new data

# Option B: Anchored windows (not rolling)
# Train on Jan-Jun, test Jul
# Train on Jan-Sep, test Oct
# (Expanding window, not sliding)
```

### Rule 6: Return Calculations Must Compound
**Problem:** Summing pct_change() distorts returns
**Fix:**
```python
# WRONG: Sum of pct changes
future_return = df['close'].pct_change().iloc[i:i+3].sum()

# CORRECT: Compound return
future_return = (df['close'].iloc[i+3] / df['close'].iloc[i]) - 1
```

### Rule 7: Min Edge Must Be Dynamic
**Problem:** Fixed 1.5% edge threshold doesn't scale
**Fix:**
```python
# WRONG: Same threshold for all assets
min_edge_required = 0.015

# CORRECT: Asset-specific based on ATR
atr_pct = self.atr[-1] / self.data.Close[-1]
min_edge_required = max(0.008, min(0.025, 0.6 * atr_pct))
# BTC: ~0.8-1.2%
# SOL: ~1.5-2.5%
```

### Rule 8: Track Trade Count + Hold Time (Not Just Sharpe)
**Problem:** Sharpe alone can be gamed
**Fix:**
```python
# Tier qualification requires ALL of:
- Sharpe > threshold
- Trade count > minimum (statistical validity)
- Avg hold time < maximum (not slow trend capture)
- Max DD < threshold (downside control)
- Conditional uplift > threshold (real edge)
```

### Rule 9: Slippage Scales with Market Conditions
**Problem:** Fixed slippage doesn't reflect reality
**Fix:**
```python
# Slippage should be WORSE during liquidation spikes
base_slippage = 0.001  # 0.1% normal conditions
if self.data.liq_zscore[-1] > 2.0:
    slippage = base_slippage * 2.5  # 0.25% during cascades
else:
    slippage = base_slippage
```

### Rule 10: Be Honest About What You Can't See
**Documentation Requirement:**
- Explicitly state: "We see executed liquidations, not future liquidation levels"
- Any "liquidation map" features are derived estimates
- Cross-validate with multiple venues when possible
- Flag when data quality degrades (exchange downtime, gaps)

---

## Current System Analysis

### Existing RBI Agent Structure
Based on `rbi_agent_pp_multi_devantsa_sideways.py`:

**Core Components:**
```
1. Ideas Log Reader (ideas_sideways.txt)
   - Reads trading strategy ideas in structured format
   - Parses meta-sections (guidance) vs strategy blocks ([NEW_IDEA])

2. Multi-threaded Parallel Processing (18 threads)
   - Each thread: Research → Backtest → Debug → Optimize
   - Thread-safe file operations with unique IDs

3. AI Strategy Generator (via ModelFactory)
   - Uses DeepSeek/Claude/GPT to generate backtesting.py code
   - Generates complete Python strategies from text descriptions

4. Backtesting Engine (backtesting.py library)
   - Uses pandas_ta/talib for indicators
   - Single data source: OHLCV CSV files
   - Output: Sharpe, returns, drawdown, trade count

5. Multi-Asset Validation (25+ data sources)
   - Tests strategies across BTC, ETH, SOL, BNB, etc.
   - Tier system: GOLD/SILVER/BRONZE based on robustness

6. Winner Storage System
   - DevAntsa_Best_Sideways folder for top strategies
   - CSV tracking: backtest_stats_crypto.csv
```

**Key Files:**
- `src/agents/rbi_agent_pp_multi_devantsa_sideways.py` - Main agent (2000+ lines)
- `src/data/rbi_devantsa/ideas_sideways.txt` - Strategy ideas log
- `src/data/multi_data_sideways/*.csv` - OHLCV data files (4h timeframe)

**What We're Keeping:**
✅ Ideas log system (proven pattern)
✅ 18-thread parallel processing (efficient)
✅ AI strategy generation (core innovation)
✅ Multi-asset validation (prevents overfitting)
✅ Tier system (quality gates)

**What We're Changing:**
❌ 4h timeframe → 1h trading with 15m features
❌ Single OHLCV data source → Multi-resolution with liquidations
❌ No execution modeling → Realistic slippage/costs
❌ No validation metrics → Conditional uplift required
❌ No walk-forward → Mandatory out-of-sample testing

---

## New System Architecture

### High-Level Flow (Multi-Resolution Pipeline)
```
┌─────────────────────────────────────────────────────────────────┐
│                 LIQUIDATION RBI AGENT v2.0                      │
│              (Production-Grade, Anti-Phantom-Alpha)             │
└─────────────────────────────────────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│  LAYER 1: RAW DATA COLLECTION                                   │
│  ┌──────────────────┐        ┌──────────────────────┐          │
│  │ Binance WebSocket│        │ OHLCV Download       │          │
│  │ ForceOrder Stream│        │ (Binance/Tardis)     │          │
│  │ Real-time Events │        │ 1h bars              │          │
│  └──────────────────┘        └──────────────────────┘          │
│           │                            │                        │
│           ▼                            │                        │
│  ┌──────────────────────────────────────────────┐              │
│  │ liquidation_events/                          │              │
│  │   BTC-USDT-EVENTS.parquet                    │              │
│  │   (timestamp, side, price, qty, usd_notional)│              │
│  └──────────────────────────────────────────────┘              │
└─────────────────────────────────────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│  LAYER 2: FEATURE ENGINEERING (15m resolution)                  │
│  ┌────────────────────────────────────────────┐                │
│  │ Aggregate events to 15m bars               │                │
│  │ Calculate hard alpha features:             │                │
│  │  - liq_total (USD volume)                  │                │
│  │  - liq_zscore (spike detection)            │                │
│  │  - liq_impact (absorption = low Δprice/liq)│                │
│  │  - liq_dominance (long vs short pressure)  │                │
│  │  - liq_decel (exhaustion = velocity drop)  │                │
│  │  - liq_burstiness (event clustering)       │                │
│  └────────────────────────────────────────────┘                │
│           │                                                     │
│           ▼                                                     │
│  ┌────────────────────────────────────────────┐                │
│  │ features_15m/                              │                │
│  │   BTC-USD-15m-LIQ-FEATURES.csv             │                │
│  └────────────────────────────────────────────┘                │
└─────────────────────────────────────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│  LAYER 3: TRADING DATASET (1h resolution)                       │
│  ┌────────────────────────────────────────────┐                │
│  │ Resample 15m features to 1h:               │                │
│  │  - liq_spike_max (max zscore in 1h)        │                │
│  │  - liq_impact_mean (avg absorption)        │                │
│  │  - liq_total_1h (sum of USD volume)        │                │
│  │  - liq_dominance_mean (avg pressure)       │                │
│  │  - liq_burst_max (peak clustering)         │                │
│  │                                            │                │
│  │ Merge with 1h OHLCV                        │                │
│  │ Add regime indicators (IS_SIDEWAYS)        │                │
│  └────────────────────────────────────────────┘                │
│           │                                                     │
│           ▼                                                     │
│  ┌────────────────────────────────────────────┐                │
│  │ merged_1h/                                 │                │
│  │   BTC-USD-1h-MERGED.csv                    │                │
│  │   (OHLCV + liq features + regime flags)    │                │
│  └────────────────────────────────────────────┘                │
└─────────────────────────────────────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│  LAYER 4: STRATEGY GENERATION                                   │
│  ┌────────────────────────────────────────────┐                │
│  │ Ideas Log (ideas_liquidation.txt)          │                │
│  │  - Absorption patterns                     │                │
│  │  - Exhaustion timing                       │                │
│  │  - Directional pressure                    │                │
│  └────────────────────────────────────────────┘                │
│           │                                                     │
│           ▼                                                     │
│  ┌────────────────────────────────────────────┐                │
│  │ AI Strategy Generator                      │                │
│  │  (Enhanced prompts with hard alpha)        │                │
│  │  - Generates backtesting.py code           │                │
│  │  - Includes execution realism              │                │
│  │  - Regime-aware entry/exit                 │                │
│  └────────────────────────────────────────────┘                │
└─────────────────────────────────────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│  LAYER 5: BACKTESTING & VALIDATION                              │
│  ┌────────────────────────────────────────────┐                │
│  │ Realistic Backtest Execution:              │                │
│  │  - Slippage affects fills                  │                │
│  │  - Dynamic min edge requirement            │                │
│  │  - Regime transitions handled              │                │
│  │  - Maker/taker fee modeling                │                │
│  └────────────────────────────────────────────┘                │
│           │                                                     │
│           ▼                                                     │
│  ┌────────────────────────────────────────────┐                │
│  │ Walk-Forward Validation:                   │                │
│  │  - 3-month train, 1-month test (rolling)   │                │
│  │  - Constrained optimization                │                │
│  │  - Stability metrics                       │                │
│  └────────────────────────────────────────────┘                │
│           │                                                     │
│           ▼                                                     │
│  ┌────────────────────────────────────────────┐                │
│  │ Conditional Uplift Metrics:                │                │
│  │  - Entry-in-spike rate (40-75%)            │                │
│  │  - Conditional expectancy (>0.5% uplift)   │                │
│  │  - Reversion hit rate (>60%)               │                │
│  │  - MAE improvement                         │                │
│  └────────────────────────────────────────────┘                │
└─────────────────────────────────────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│  LAYER 6: TIER QUALIFICATION & STORAGE                          │
│  ┌────────────────────────────────────────────┐                │
│  │ GOLD Strategies:                           │                │
│  │  - Test Sharpe >1.5                        │                │
│  │  - Conditional uplift >0.8%                │                │
│  │  - 70%+ test windows profitable            │                │
│  │  - Works on 4+ assets                      │                │
│  └────────────────────────────────────────────┘                │
│  ┌────────────────────────────────────────────┐                │
│  │ SILVER/BRONZE (lower thresholds)           │                │
│  └────────────────────────────────────────────┘                │
│           │                                                     │
│           ▼                                                     │
│  ┌────────────────────────────────────────────┐                │
│  │ DevAntsa_Best_Liquidation/                 │                │
│  │   strategies_gold/                         │                │
│  │   strategies_silver/                       │                │
│  │   strategies_bronze/                       │                │
│  └────────────────────────────────────────────┘                │
└─────────────────────────────────────────────────────────────────┘
```

### Critical Architecture Decisions

**1. Multi-Resolution Design (CHANGED FROM 4h TO 1h/15m/5m)**

**Rationale:**
- Liquidations are event-driven (seconds/minutes), not 4h aggregates
- 4h smoothing destroys cascade timing edge
- 1h trading with 15m features preserves microstructure while remaining tradeable

**Data Flow:**
```
Raw events (sub-second)
  → 5m aggregation (storage)
    → 15m feature engineering (hard alpha)
      → 1h resampling (trading timeframe)
```

**2. Feature Resampling (Anti-Lookahead)**

**WRONG Way (Lookahead Risk):**
```python
df_1h['liq_spike'] = df_15m['liq_zscore'].rolling(4).max()  # Which 4 bars?
```

**CORRECT Way (Explicit Labels):**
```python
# Calculate features on 15m bars
df_15m['liq_zscore'] = (liq_total - liq_total.rolling(40).mean()) / liq_total.rolling(40).std()
df_15m['liq_impact'] = abs(df_15m['close'] - df_15m['open']) / (liq_total + 1e-9)

# Resample to 1h with proper alignment
df_1h_liq = df_15m.resample('1H', label='right', closed='right').agg({
    'liq_zscore': 'max',        # Peak spike in this hour
    'liq_impact': 'mean',       # Average absorption
    'liq_total': 'sum',         # Total liquidation volume
    'liq_dominance': 'mean',    # Average directional pressure
    'liq_burstiness': 'max'     # Peak event clustering
})

# Merge into 1h OHLCV (both using same timestamp convention)
df_1h = pd.merge(df_1h_ohlcv, df_1h_liq, left_index=True, right_index=True, how='left')
```

**3. Regime Handling (NO PRE-FILTERING)**

**WRONG:**
```python
df_sideways = df[df['IS_SIDEWAYS']]  # Breaks time continuity
bt = Backtest(df_sideways, Strategy, ...)
```

**CORRECT:**
```python
# Keep full dataset, handle regime in strategy
df['IS_SIDEWAYS'] = calculate_sideways_regime(df)  # Boolean column

class LiquidationStrategy(Strategy):
    def next(self):
        # Only ENTER during sideways
        if not self.position:
            if self.data.IS_SIDEWAYS[-1] and self.entry_signal():
                self.buy(...)

        # Force exit if regime flips
        elif self.position:
            if not self.data.IS_SIDEWAYS[-1]:
                self.position.close()  # Exit on regime break
```

**4. Directory Structure (Updated)**
```
src/data/rbi_liquidation/
├── ideas_liquidation.txt               # Strategy ideas log
├── liquidation_events/                 # Raw tick storage
│   ├── BTC-USDT-EVENTS.parquet         # Compressed tick data
│   ├── ETH-USDT-EVENTS.parquet
│   └── SOL-USDT-EVENTS.parquet
├── features_15m/                       # Engineered features
│   ├── BTC-USD-15m-LIQ-FEATURES.csv
│   ├── ETH-USD-15m-LIQ-FEATURES.csv
│   └── SOL-USD-15m-LIQ-FEATURES.csv
├── merged_1h/                          # Trading datasets
│   ├── BTC-USD-1h-MERGED.csv           # OHLCV + liq features + regime
│   ├── ETH-USD-1h-MERGED.csv
│   └── SOL-USD-1h-MERGED.csv
└── backtest_stats_liquidation.csv      # Results tracking

DevAntsa_Best_Liquidation/
├── strategies_gold/
├── strategies_silver/
├── strategies_bronze/
└── validation_reports/                 # Walk-forward results
```

---

## Data Sources & Collection

### Primary Data Source: Binance Futures

**WebSocket Liquidation Stream (Real-Time)**
- **Endpoint:** `wss://fstream.binance.com/ws/!forceOrder@arr` (all markets)
- **Symbol-Specific:** `wss://fstream.binance.com/ws/btcusdt@forceOrder`
- **Update Frequency:** Real-time with 1000ms snapshot
- **Data Fields:**
  - `symbol` - Trading pair (BTCUSDT, ETHUSDT, etc.)
  - `side` - BUY or SELL (liquidated position type)
    - **SELL** = Long position liquidated (forced sell)
    - **BUY** = Short position liquidated (forced buy)
  - `order_type` - LIMIT
  - `time_in_force` - IOC or GTC
  - `quantity` - Contract size
  - `price` - Liquidation price
  - `average_price` - Actual fill price
  - `order_status` - FILLED
  - `time` - Event timestamp (milliseconds)

**Historical Data: Tardis.dev (Recommended)**
- **Coverage:** Binance, Bybit, OKX, Deribit
- **Granularity:** Tick-level (sub-second)
- **Format:** CSV or Parquet download
- **Cost:** ~$100-300/month subscription OR one-time purchase per dataset
- **API:** REST API for bulk download, WebSocket for streaming
- **Quality:** Battle-tested, used by professional quant funds

**Alternative: Binance Public Data (Free, Limited)**
- **Endpoint:** `https://data.binance.vision/`
- **Available:** Klines, trades, aggTrades, metrics
- **Limitation:** Liquidations NOT directly available
  - Can infer from large trades + price spikes (noisy)
  - Not recommended for precision work

**Recommended Approach:**
1. **Phase 1:** Purchase Tardis.dev historical data (12 months, BTC + ETH)
2. **Phase 2:** Set up WebSocket collector for ongoing updates
3. **Phase 3:** Expand to SOL, BNB if strategies validate

### Data Collection Scripts

**File 1: `binance_liq_websocket.py` (Real-Time Collector)**
```python
import websocket
import json
import pandas as pd
from datetime import datetime

def on_message(ws, message):
    """Process liquidation event"""
    data = json.loads(message)

    if data['e'] == 'forceOrder':
        order = data['o']

        # Extract liquidation details
        event = {
            'timestamp': pd.to_datetime(order['T'], unit='ms'),
            'symbol': order['s'],
            'side': order['S'],  # BUY or SELL
            'price': float(order['p']),
            'quantity': float(order['q']),
            'usd_notional': float(order['p']) * float(order['q'])
        }

        # Append to parquet file (efficient append)
        append_to_parquet(event, f"liquidation_events/{order['s']}-EVENTS.parquet")

def append_to_parquet(event, filepath):
    """Append single event to parquet file"""
    import fastparquet as fp

    df = pd.DataFrame([event])

    if Path(filepath).exists():
        # Append to existing file
        fp.write(filepath, df, append=True)
    else:
        # Create new file
        fp.write(filepath, df)

# Connect to WebSocket
ws = websocket.WebSocketApp(
    "wss://fstream.binance.com/ws/!forceOrder@arr",
    on_message=on_message
)
ws.run_forever()
```

**File 2: `tardis_historical_downloader.py` (Backfill Script)**
```python
import requests
import pandas as pd
from datetime import datetime, timedelta

def download_tardis_liquidations(symbol, start_date, end_date, api_key):
    """
    Download historical liquidation data from Tardis.dev

    Args:
        symbol: e.g., 'BTCUSDT'
        start_date: '2024-01-01'
        end_date: '2025-01-01'
        api_key: Tardis.dev API key
    """
    url = f"https://api.tardis.dev/v1/data-feeds/binance-futures"

    params = {
        'symbols': symbol,
        'from': start_date,
        'to': end_date,
        'dataTypes': 'liquidations',
        'format': 'csv'
    }

    headers = {'Authorization': f'Bearer {api_key}'}

    response = requests.get(url, params=params, headers=headers, stream=True)

    # Stream to file
    output_path = f"liquidation_events/{symbol}-EVENTS-HISTORICAL.csv"
    with open(output_path, 'wb') as f:
        for chunk in response.iter_content(chunk_size=8192):
            f.write(chunk)

    print(f"Downloaded {symbol} liquidations: {start_date} to {end_date}")
    return output_path

# Download 12 months for BTC
download_tardis_liquidations(
    symbol='BTCUSDT',
    start_date='2024-01-01',
    end_date='2025-01-01',
    api_key=os.getenv('TARDIS_API_KEY')
)
```

**File 3: `liq_feature_builder.py` (Feature Engineering)**
```python
import pandas as pd
import numpy as np

def build_15m_features(events_df):
    """
    Aggregate raw liquidation events to 15m bars with hard alpha features

    Input: Raw events (tick-level)
    Output: 15m bars with engineered features
    """
    # Resample events to 15m bars
    df_15m = events_df.set_index('timestamp').resample('15T', label='right', closed='right').agg({
        'usd_notional': 'sum',
        'quantity': 'sum',
        'price': 'mean'
    }).rename(columns={'usd_notional': 'liq_total'})

    # Separate long vs short liquidations
    liq_long = events_df[events_df['side'] == 'SELL'].set_index('timestamp').resample('15T').agg({
        'usd_notional': 'sum',
        'quantity': 'count'
    }).rename(columns={'usd_notional': 'liq_long_usd', 'quantity': 'liq_long_count'})

    liq_short = events_df[events_df['side'] == 'BUY'].set_index('timestamp').resample('15T').agg({
        'usd_notional': 'sum',
        'quantity': 'count'
    }).rename(columns={'usd_notional': 'liq_short_usd', 'quantity': 'liq_short_count'})

    # Merge
    df_15m = df_15m.join(liq_long, how='left').join(liq_short, how='left').fillna(0)

    # === HARD ALPHA FEATURES ===

    # 1. Liquidation Z-Score (spike detection)
    liq_mean = df_15m['liq_total'].rolling(40).mean()
    liq_std = df_15m['liq_total'].rolling(40).std()
    df_15m['liq_zscore'] = (df_15m['liq_total'] - liq_mean) / (liq_std + 1e-9)

    # 2. Directional Dominance (long vs short pressure)
    df_15m['liq_dominance'] = (
        (df_15m['liq_long_usd'] - df_15m['liq_short_usd']) /
        (df_15m['liq_total'] + 1e-9)
    )

    # 3. Liquidation Impact (absorption detection)
    # Load OHLCV for price movement calculation
    ohlcv_15m = load_ohlcv_15m()  # Assume this loads matching 15m OHLCV
    df_15m = df_15m.join(ohlcv_15m[['open', 'close']], how='left')

    price_move = abs(df_15m['close'] - df_15m['open'])
    df_15m['liq_impact'] = price_move / (df_15m['liq_total'] + 1e-9)
    # Low liq_impact + high liq_total = absorption zone

    # 4. Liquidation Deceleration (exhaustion timing)
    liq_velocity = df_15m['liq_total'].diff()
    df_15m['liq_decel'] = liq_velocity.diff()
    # Negative liq_decel = liquidations slowing down = exhaustion

    # 5. Burstiness (event clustering)
    df_15m['liq_event_count'] = df_15m['liq_long_count'] + df_15m['liq_short_count']
    df_15m['liq_avg_size'] = df_15m['liq_total'] / (df_15m['liq_event_count'] + 1e-9)

    # Burstiness = concentration of volume
    # High burstiness = few large events (cascade)
    # Low burstiness = many small events (steady drain)
    df_15m['liq_burstiness'] = df_15m['liq_avg_size'] / (df_15m['liq_total'].rolling(20).mean() + 1e-9)

    return df_15m

def resample_to_1h(df_15m):
    """
    Roll up 15m features to 1h trading bars

    Anti-lookahead: Use label='right', closed='right'
    """
    df_1h = df_15m.resample('1H', label='right', closed='right').agg({
        'liq_total': 'sum',              # Total liquidation volume in 1h
        'liq_zscore': 'max',             # Peak spike in this hour
        'liq_impact': 'mean',            # Average absorption
        'liq_dominance': 'mean',         # Average directional pressure
        'liq_decel': 'last',             # Latest exhaustion signal
        'liq_burstiness': 'max',         # Peak clustering
        'liq_long_usd': 'sum',
        'liq_short_usd': 'sum',
        'liq_long_count': 'sum',
        'liq_short_count': 'sum'
    })

    return df_1h

# Usage
events = pd.read_parquet('liquidation_events/BTC-USDT-EVENTS.parquet')
features_15m = build_15m_features(events)
features_1h = resample_to_1h(features_15m)

# Save
features_15m.to_csv('features_15m/BTC-USD-15m-LIQ-FEATURES.csv')
features_1h.to_csv('features_1h/BTC-USD-1h-LIQ-FEATURES.csv')
```

**File 4: `merge_ohlcv_liq.py` (Final Dataset Assembly)**
```python
def merge_ohlcv_with_liquidations(ohlcv_path, liq_features_path):
    """
    Merge 1h OHLCV with 1h liquidation features
    Add regime indicators

    Output: Ready-to-backtest dataset
    """
    # Load data
    ohlcv = pd.read_csv(ohlcv_path, parse_dates=['timestamp'], index_col='timestamp')
    liq = pd.read_csv(liq_features_path, parse_dates=['timestamp'], index_col='timestamp')

    # Merge (left join to keep all OHLCV bars even if no liquidations)
    df = ohlcv.join(liq, how='left')

    # Fill missing liquidation values with 0
    liq_cols = [col for col in df.columns if 'liq_' in col]
    df[liq_cols] = df[liq_cols].fillna(0)

    # === ADD REGIME INDICATORS ===
    df = calculate_sideways_regime(df)

    # === FINAL VALIDATION ===
    # Check for gaps
    expected_bars = (df.index[-1] - df.index[0]) / pd.Timedelta(hours=1)
    actual_bars = len(df)
    if actual_bars < expected_bars * 0.95:
        print(f"WARNING: Data has gaps ({actual_bars} vs {expected_bars} expected)")

    # Check feature distributions
    print("\nFeature Statistics:")
    print(df[liq_cols].describe())

    # Save
    output_path = 'merged_1h/BTC-USD-1h-MERGED.csv'
    df.to_csv(output_path)
    print(f"\nSaved merged dataset: {output_path}")

    return df

def calculate_sideways_regime(df, lookback=100):
    """
    Identify true sideways regime (TIGHTER than ±20% buy-hold)

    Criteria:
    1. Low ADX (no trend)
    2. Low realized volatility (range-bound)
    3. Price near moving average (not trending away)
    4. Stable range (not expanding)
    """
    import pandas_ta as ta

    # 1. ADX filter (no trend)
    adx = ta.adx(df['high'], df['low'], df['close'], length=14)
    df['regime_low_adx'] = adx['ADX_14'] < 25

    # 2. Realized volatility filter
    df['returns'] = df['close'].pct_change()
    df['realized_vol_30d'] = df['returns'].rolling(30*24).std() * np.sqrt(365*24)  # Annualized
    df['vol_percentile'] = df['realized_vol_30d'].rolling(200).rank(pct=True)
    df['regime_low_vol'] = df['vol_percentile'] < 0.40  # Bottom 40% of volatility

    # 3. Distance to MA filter
    df['sma_100'] = df['close'].rolling(100).mean()
    df['dist_to_ma'] = abs(df['close'] - df['sma_100']) / df['sma_100']
    df['regime_near_ma'] = df['dist_to_ma'] < 0.10  # Within 10% of 100-bar MA

    # 4. Range stability (not expanding)
    df['range_pct'] = (df['high'] - df['low']) / df['close']
    df['range_20'] = df['range_pct'].rolling(20).mean()
    df['range_100'] = df['range_pct'].rolling(100).mean()
    df['range_expansion'] = df['range_20'] / (df['range_100'] + 1e-9)
    df['regime_stable_range'] = df['range_expansion'] < 1.30  # Not expanding >30%

    # Combined regime gate
    df['IS_SIDEWAYS'] = (
        df['regime_low_adx'] &
        df['regime_low_vol'] &
        df['regime_near_ma'] &
        df['regime_stable_range']
    )

    # Statistics
    sideways_pct = df['IS_SIDEWAYS'].sum() / len(df) * 100
    print(f"\nSideways Regime: {sideways_pct:.1f}% of bars ({df['IS_SIDEWAYS'].sum()} / {len(df)})")

    return df

# Usage
merged_df = merge_ohlcv_with_liquidations(
    ohlcv_path='ohlcv_data/BTC-USD-1h.csv',
    liq_features_path='features_1h/BTC-USD-1h-LIQ-FEATURES.csv'
)
```

---

## RBI Agent Modifications

### New Agent File: `rbi_agent_liquidation.py`

**Based on:** `rbi_agent_pp_multi_devantsa_sideways.py`

### Configuration Changes

```python
# ============================================
#  LIQUIDATION RBI AGENT CONFIG v2.0
# ============================================

# Regime and data paths
CURRENT_REGIME = "LIQUIDATION_SIDEWAYS"
IDEAS_FILE = "ideas_liquidation.txt"
DATA_DIR = Path("src/data/rbi_liquidation")
MERGED_DATA_DIR = DATA_DIR / "merged_1h"
FEATURES_15M_DIR = DATA_DIR / "features_15m"
EVENTS_DIR = DATA_DIR / "liquidation_events"

# Liquidation feature columns
LIQUIDATION_FEATURES = [
    'liq_total',           # Total liquidation USD
    'liq_spike_max',       # Peak Z-score (spike detection)
    'liq_impact_mean',     # Absorption (low impact = strong absorption)
    'liq_dominance',       # Directional pressure (long vs short)
    'liq_decel',           # Exhaustion (negative = slowing down)
    'liq_burstiness',      # Event clustering (cascade detection)
    'liq_long_usd',        # Long liquidation volume
    'liq_short_usd',       # Short liquidation volume
    'liq_long_count',      # Number of long liquidation events
    'liq_short_count'      # Number of short liquidation events
]

# Assets (1h merged datasets)
CRYPTO_ASSETS = [
    "BTC-USD-1h-MERGED.csv",
    "ETH-USD-1h-MERGED.csv",
    "SOL-USD-1h-MERGED.csv",
    "BNB-USD-1h-MERGED.csv",
]

# Execution realism parameters
BASE_COMMISSION = 0.004  # 0.4% Binance taker fee
BASE_SLIPPAGE_ATR_PCT = 0.15  # 15% of ATR as base slippage
SLIPPAGE_MULTIPLIER_SPIKE = 2.5  # 2.5x slippage during liquidation spikes

# Validation thresholds (EVIDENCE-BASED)
LIQUIDATION_GOLD_THRESHOLD = {
    # Traditional metrics
    'min_test_sharpe': 1.5,           # Test period Sharpe (not train)
    'min_test_return': 5.0,           # Test period return %
    'max_avg_drawdown': -10.0,        # Max DD across all periods
    'min_trades': 25,                 # Statistical validity
    'max_avg_hold_hours': 48,         # Mean reversion should be fast (1h bars)

    # NEW: Conditional uplift metrics (prove liquidation edge)
    'min_conditional_uplift': 0.008,  # >0.8% avg improvement per trade
    'min_reversion_hit_rate': 0.60,   # >60% mean reversion success
    'min_entry_in_spike_pct': 0.40,   # At least 40% entries use liq signal
    'max_entry_in_spike_pct': 0.75,   # Not overfitted (>75% = suspicious)

    # NEW: Walk-forward stability
    'min_test_windows_positive': 0.70,  # 70% of test windows must be profitable
    'max_degradation': 0.30,            # Train Sharpe 1.8 → Test Sharpe 1.5 OK

    # Multi-asset robustness
    'min_positive_assets': 3,         # Must work on 3+ assets
    'must_pass_btc': True,            # BTC is most liquid, must work there
}

LIQUIDATION_SILVER_THRESHOLD = {
    'min_test_sharpe': 1.2,
    'min_test_return': 3.0,
    'max_avg_drawdown': -15.0,
    'min_trades': 20,
    'max_avg_hold_hours': 60,
    'min_conditional_uplift': 0.005,
    'min_reversion_hit_rate': 0.55,
    'min_entry_in_spike_pct': 0.35,
    'max_entry_in_spike_pct': 0.80,
    'min_test_windows_positive': 0.60,
    'max_degradation': 0.40,
    'min_positive_assets': 2,
    'must_pass_major': True,  # Must pass BTC or ETH
}

LIQUIDATION_BRONZE_THRESHOLD = {
    'min_test_sharpe': 1.0,
    'min_test_return': 2.0,
    'max_avg_drawdown': -20.0,
    'min_trades': 15,
    'max_avg_hold_hours': 72,
    'min_conditional_uplift': 0.003,
    'min_reversion_hit_rate': 0.52,
    'min_entry_in_spike_pct': 0.30,
    'max_entry_in_spike_pct': 0.85,
    'min_test_windows_positive': 0.50,
    'max_degradation': 0.50,
    'min_positive_assets': 2,
    'must_pass_major': True,
}
```

### Enhanced AI Prompts

**Research Prompt Template:**
```python
RESEARCH_PROMPT_LIQUIDATION = """
You are a quantitative researcher specializing in liquidation-based market microstructure.

=== AVAILABLE DATA ===

OHLCV (1h bars):
- df['open'], df['high'], df['low'], df['close'], df['volume']

LIQUIDATION FEATURES (engineered from 15m events, rolled to 1h):
- df['liq_total']: Total USD liquidated in this 1h bar
- df['liq_spike_max']: Peak Z-score of liquidation spike (spike detection)
- df['liq_impact_mean']: Average price move / liquidation volume (absorption)
  → LOW impact + HIGH liq_total = strong absorption = reversal edge
- df['liq_dominance']: (long_liq - short_liq) / total (directional pressure)
  → HIGH dominance (>0.6) = one-sided liquidations = exhaustion signal
- df['liq_decel']: Change in liquidation velocity (exhaustion timing)
  → NEGATIVE decel = liquidations slowing down = exhaustion confirmed
- df['liq_burstiness']: Event clustering metric (cascade detection)
  → HIGH burstiness = few large events = cascade pattern

REGIME INDICATOR:
- df['IS_SIDEWAYS']: Boolean flag (ADX low, vol low, price near MA, stable range)
  → ONLY enter trades when IS_SIDEWAYS == True

=== STRATEGY IDEA ===
{strategy_idea}

=== YOUR TASK ===

Research how to exploit this liquidation pattern for mean reversion in sideways markets.

HARD ALPHA PATTERNS TO CONSIDER:

1. ABSORPTION ZONES (liq_impact_mean < 0.002 AND liq_total > 75th percentile)
   - High liquidations but price stable = strong hands absorbing
   - Entry: After absorption confirmed, on oversold signal
   - Exit: Mean reversion target (BB_mid, KC_mid, Z-score neutral)

2. EXHAUSTION TIMING (liq_spike_max > 2.0 AND liq_decel < 0)
   - Spike decelerating = panic subsiding
   - Entry: NOT at peak panic, but AFTER deceleration starts
   - Exit: When liquidations normalize (liq_zscore < 0.5)

3. DIRECTIONAL PRESSURE (liq_dominance > 0.65)
   - Extreme one-sided liquidations = overshoot likely
   - If long dominance (>0.65): Long liquidations exhausted, buyers can push up
   - Exit: When dominance returns to neutral (<0.30)

CRITICAL CONSTRAINTS:

- Mean reversion ONLY (sideways market)
- Long-only (crypto upside bias)
- Entry requires: Liquidation signal + traditional oversold (RSI/BB/Stoch)
- Exit at mean (BB_mid, KC_mid, RSI 50-55, Z-score > -0.3)
- Stop: 2.0-2.5 ATR (tight for mean reversion)
- Max hold: 48h on 1h bars (mean reversion should happen fast)

OUTPUT FORMAT:

Provide a detailed research report including:
1. Key liquidation pattern to exploit
2. Entry logic (liquidation feature + traditional TA)
3. Exit logic (mean reversion target)
4. Risk management (stops, position sizing)
5. Expected performance (Sharpe, return, trades, DD)

Focus on CONDITIONAL UPLIFT: How does the liquidation signal improve performance
compared to traditional TA alone?
"""
```

**Backtest Generation Prompt:**
```python
BACKTEST_PROMPT_LIQUIDATION = """
Generate a complete backtesting.py strategy with REALISTIC EXECUTION.

=== RESEARCH SUMMARY ===
{research_summary}

=== DATA AVAILABLE ===

DataFrame columns:
- OHLCV: 'open', 'high', 'low', 'close', 'volume'
- Liquidation: 'liq_total', 'liq_spike_max', 'liq_impact_mean', 'liq_dominance', 'liq_decel', 'liq_burstiness'
- Regime: 'IS_SIDEWAYS' (boolean)

=== HARD ALPHA FEATURES (Pre-Calculated) ===

These features are ALREADY in df, ready to use:

```python
# Spike detection (already calculated)
self.liq_spike = self.I(lambda: self.data.liq_spike_max)  # Z-score

# Absorption (already calculated)
self.liq_impact = self.I(lambda: self.data.liq_impact_mean)

# Directional pressure (already calculated)
self.liq_dominance = self.I(lambda: self.data.liq_dominance)

# Exhaustion timing (already calculated)
self.liq_decel = self.I(lambda: self.data.liq_decel)
```

=== EXAMPLE PATTERNS ===

Pattern 1: Absorption + Oversold
```python
# Detect absorption zone
liq_total = pd.Series(self.data.liq_total)
liq_75th = liq_total.rolling(100).quantile(0.75)
absorption = (liq_total > liq_75th) & (self.liq_impact[-1] < 0.002)

# Oversold confirmation
oversold = (self.rsi[-1] < 35) & (self.data.Close[-1] < self.bb_lower[-1])

# Entry signal
if absorption and oversold and self.data.IS_SIDEWAYS[-1]:
    # Calculate edge vs cost...
```

Pattern 2: Exhaustion Timing
```python
# Spike decelerating (exhaustion)
exhaustion = (self.liq_spike[-1] > 2.0) & (self.liq_decel[-1] < 0)

# Enter AFTER deceleration, not at peak
if exhaustion and self.rsi[-1] < 38:
    # Entry...
```

Pattern 3: Directional Pressure
```python
# One-sided liquidations (long exhaustion)
long_exhaustion = self.liq_dominance[-1] > 0.65

# Price holding despite liquidations
price_stable = self.data.Close[-1] > self.data.Low[-3]

if long_exhaustion and price_stable and self.data.IS_SIDEWAYS[-1]:
    # Entry...
```

=== EXECUTION REALISM (REQUIRED) ===

You MUST include realistic execution costs:

```python
def next(self):
    if not self.position:
        # Check sideways regime FIRST
        if not self.data.IS_SIDEWAYS[-1]:
            return  # Don't enter if not sideways

        # Entry signal logic...
        if entry_signal:
            # Calculate costs
            atr = self.atr[-1]
            atr_pct = atr / self.data.Close[-1]

            # Dynamic min edge (asset-specific)
            min_edge = max(0.008, min(0.025, 0.6 * atr_pct))

            # Slippage (worse during liquidation spikes)
            if self.liq_spike[-1] > 2.0:
                slippage_pct = BASE_SLIPPAGE_ATR_PCT * 2.5 * atr_pct
            else:
                slippage_pct = BASE_SLIPPAGE_ATR_PCT * atr_pct

            # Total cost
            commission = 0.004  # 0.4% taker
            total_cost = commission + (slippage_pct * 2)  # Round-trip

            # Expected move (to mean reversion target)
            target_price = self.bb_mid[-1]  # Example
            expected_move = abs(target_price - self.data.Close[-1]) / self.data.Close[-1]

            # Only enter if edge > cost + buffer
            if expected_move > total_cost + min_edge:
                # Adjust entry price for slippage
                entry_price = self.data.Close[-1] * (1 + slippage_pct)

                # Set stop (account for slippage on exit)
                stop_price = entry_price - (2.5 * atr) - (slippage_pct * entry_price)

                self.buy(size=0.95, sl=stop_price)

    # Exit logic
    else:
        # Force exit if regime flips
        if not self.data.IS_SIDEWAYS[-1]:
            self.position.close()
            return

        # Mean reversion target hit
        if self.data.Close[-1] >= self.bb_mid[-1]:
            self.position.close()

        # Max hold time (48h = 48 bars on 1h)
        if len(self.data) - self.trades[-1].entry_bar > 48:
            self.position.close()
```

=== REQUIREMENTS ===

1. Use liquidation features (at least ONE of: liq_spike, liq_impact, liq_dominance, liq_decel)
2. Combine with traditional TA (RSI, Bollinger Bands, etc.)
3. Only enter when IS_SIDEWAYS == True
4. Exit if regime flips (force close)
5. Include execution realism (dynamic min edge, slippage, costs)
6. Mean reversion targets (BB_mid, KC_mid, RSI 50-55, Z-score neutral)
7. Stop loss: 2.0-2.5 ATR
8. Max hold: 48 bars
9. Position size: 0.95

OUTPUT FORMAT:

Complete backtesting.py code, ready to execute.
Include all imports, class definition, init(), next(), and execution block.
"""
```

### Validation Functions (NEW - Evidence-Based)

```python
def validate_liquidation_strategy(backtest_stats, df_market, strategy_name):
    """
    Validate if liquidation signals actually provide edge

    Returns dict with conditional uplift metrics + PASS/FAIL
    """
    # Extract trade-level data
    trades = backtest_stats['_trades']

    if len(trades) == 0:
        return {'PASSES': False, 'reason': 'No trades executed'}

    # === 1. Entry-in-Spike Rate ===
    # What % of trades entered during liquidation spikes?

    # Define "spike" as liq_spike_max > 1.5 (1.5 std above mean)
    spike_bars = df_market[df_market['liq_spike_max'] > 1.5].index

    trades['EntryTime'] = pd.to_datetime(trades['EntryTime'])
    trades['had_liq_spike'] = trades['EntryTime'].isin(spike_bars)

    entry_in_spike_pct = trades['had_liq_spike'].sum() / len(trades)

    # Should be 40-75% (too low = not using signal, too high = overfitted)

    # === 2. Conditional Expectancy (KEY METRIC) ===
    # Do trades during spikes perform BETTER than non-spike trades?

    expectancy_with_liq = trades[trades['had_liq_spike']]['PnL'].mean()
    expectancy_without_liq = trades[~trades['had_liq_spike']]['PnL'].mean()

    conditional_uplift = expectancy_with_liq - expectancy_without_liq
    # MUST be >0.5% to matter (>0.8% for Gold tier)

    # === 3. Post-Spike Reversion Hit Rate ===
    # After liquidation spikes, how often does mean reversion happen?

    reversions = []
    for spike_time in spike_bars[-100:]:  # Check last 100 spikes
        if spike_time not in df_market.index:
            continue

        try:
            # Look 3h forward (3 bars on 1h)
            future_idx = df_market.index.get_loc(spike_time)
            if future_idx + 3 >= len(df_market):
                continue

            spike_close = df_market.iloc[future_idx]['close']
            future_close = df_market.iloc[future_idx + 3]['close']

            # Compound return (not sum of pct_change)
            future_return = (future_close / spike_close) - 1

            # Reversion = price moved >1% back toward mean
            reversions.append(future_return > 0.01)
        except:
            continue

    reversion_hit_rate = sum(reversions) / len(reversions) if reversions else 0

    # === 4. MAE Improvement ===
    # Do liquidation signals reduce max adverse excursion?

    if 'MAE' in trades.columns:
        mae_with_liq = trades[trades['had_liq_spike']]['MAE'].mean()
        mae_without_liq = trades[~trades['had_liq_spike']]['MAE'].mean()
        mae_improvement = mae_without_liq - mae_with_liq  # Positive = improvement
    else:
        mae_improvement = 0

    # === PASS/FAIL CRITERIA ===

    passes_bronze = (
        0.30 <= entry_in_spike_pct <= 0.85 and
        conditional_uplift > 0.003 and
        reversion_hit_rate > 0.52
    )

    passes_silver = (
        0.35 <= entry_in_spike_pct <= 0.80 and
        conditional_uplift > 0.005 and
        reversion_hit_rate > 0.55
    )

    passes_gold = (
        0.40 <= entry_in_spike_pct <= 0.75 and
        conditional_uplift > 0.008 and
        reversion_hit_rate > 0.60
    )

    return {
        'entry_in_spike_pct': entry_in_spike_pct,
        'conditional_uplift': conditional_uplift,
        'reversion_hit_rate': reversion_hit_rate,
        'mae_improvement': mae_improvement,
        'expectancy_with_liq': expectancy_with_liq,
        'expectancy_without_liq': expectancy_without_liq,
        'PASSES_BRONZE': passes_bronze,
        'PASSES_SILVER': passes_silver,
        'PASSES_GOLD': passes_gold,
    }

def walk_forward_validation(strategy_code, df, strategy_name, thread_id):
    """
    Walk-forward test with constrained optimization

    Returns:
    - test_sharpes: List of Sharpe ratios on test windows
    - degradation: Average (train_sharpe - test_sharpe)
    - test_windows_positive: % of test windows with positive Sharpe
    """
    from backtesting import Backtest

    results = []

    # Define windows (3-month train, 1-month test, rolling monthly)
    window_size_train = pd.DateOffset(months=3)
    window_size_test = pd.DateOffset(months=1)

    start_date = df.index[0]
    end_date = df.index[-1]

    current_date = start_date

    while current_date + window_size_train + window_size_test <= end_date:
        # Train window
        train_start = current_date
        train_end = current_date + window_size_train

        # Test window (immediately after train)
        test_start = train_end
        test_end = test_start + window_size_test

        # Split data
        df_train = df[train_start:train_end]
        df_test = df[test_start:test_end]

        # Skip if too few bars
        if len(df_train) < 500 or len(df_test) < 100:
            current_date += pd.DateOffset(months=1)
            continue

        try:
            # Load strategy class from generated code
            strategy_class = load_strategy_class(strategy_code)

            # Train: CONSTRAINED optimization (narrow ranges)
            bt_train = Backtest(df_train, strategy_class, cash=10000, commission=0.004)

            # Only optimize 2-3 key parameters (not full grid)
            stats_train = bt_train.optimize(
                rsi_threshold=range(32, 42, 3),      # Only 4 values
                liq_spike_threshold=[1.5, 2.0, 2.5], # Only 3 values
                maximize='Sharpe Ratio',
                constraint=lambda p: p.trades > 10   # Minimum trade count
            )

            # Extract best params
            best_params = stats_train._strategy

            # Test: Apply same params to test window
            bt_test = Backtest(df_test, strategy_class, cash=10000, commission=0.004)
            stats_test = bt_test.run(**best_params)

            results.append({
                'train_period': f"{train_start.date()} to {train_end.date()}",
                'test_period': f"{test_start.date()} to {test_end.date()}",
                'train_sharpe': stats_train['Sharpe Ratio'],
                'test_sharpe': stats_test['Sharpe Ratio'],
                'train_return': stats_train['Return [%]'],
                'test_return': stats_test['Return [%]'],
                'test_trades': stats_test['# Trades'],
                'degradation': stats_train['Sharpe Ratio'] - stats_test['Sharpe Ratio']
            })

        except Exception as e:
            thread_print(f"Walk-forward window failed: {e}", thread_id, color='red')

        # Slide window forward by 1 month
        current_date += pd.DateOffset(months=1)

    if not results:
        return None

    # Calculate summary statistics
    results_df = pd.DataFrame(results)

    test_sharpes = results_df['test_sharpe'].tolist()
    avg_degradation = results_df['degradation'].mean()
    test_windows_positive = (results_df['test_sharpe'] > 0).sum() / len(results_df)
    test_windows_profitable = (results_df['test_sharpe'] > 1.0).sum() / len(results_df)

    # Save walk-forward report
    report_path = VALIDATION_REPORTS_DIR / f"{strategy_name}_walkforward.csv"
    results_df.to_csv(report_path, index=False)

    return {
        'test_sharpes': test_sharpes,
        'avg_test_sharpe': np.mean(test_sharpes),
        'avg_degradation': avg_degradation,
        'test_windows_positive_pct': test_windows_positive,
        'test_windows_sharpe_gt_1_pct': test_windows_profitable,
        'num_windows': len(results_df),
        'walk_forward_report': str(report_path)
    }
```

---

## Backtesting Framework

### Strategy Template (Production-Grade)

```python
from backtesting import Strategy, Backtest
import pandas as pd
import pandas_ta as ta
import numpy as np

class LiquidationAbsorptionStrategy(Strategy):
    """
    Production-grade liquidation-based mean reversion strategy

    PATTERN: Buy when high liquidations are absorbed (low price impact)

    ENTRY:
    - Liquidation volume > 75th percentile (high stress)
    - Liquidation impact < 0.002 (price stable despite stress = absorption)
    - RSI < 35 (oversold confirmation)
    - Close < BB_lower (price breach)
    - IS_SIDEWAYS regime active

    EXIT:
    - Close >= BB_mid (mean reversion target)
    - OR RSI > 55 (neutral zone)
    - OR regime flips (force exit)
    - OR max hold 48h

    EXECUTION REALISM:
    - Dynamic min edge requirement (0.8-2.5% based on ATR)
    - Slippage scales with liquidation spikes
    - Commission: 0.4% taker
    - Only enter if edge > costs + buffer

    DATA REQUIREMENTS:
    - OHLCV: open, high, low, close, volume
    - Liquidation: liq_total, liq_spike_max, liq_impact_mean, liq_dominance
    - Regime: IS_SIDEWAYS
    """

    # === PARAMETERS (Optimizable within narrow ranges) ===
    rsi_period = 14
    rsi_threshold = 35
    bb_period = 20
    bb_std = 2.0
    atr_period = 14
    stop_atr_multiplier = 2.5
    liq_percentile_threshold = 0.75
    liq_impact_threshold = 0.002
    position_size = 0.95
    max_hold_bars = 48

    # Execution parameters
    base_commission = 0.004
    base_slippage_atr_pct = 0.15
    slippage_multiplier_spike = 2.5
    min_edge_atr_multiplier = 0.6
    min_edge_floor = 0.008
    min_edge_cap = 0.025

    def init(self):
        # === TRADITIONAL INDICATORS ===
        close_series = pd.Series(self.data.Close, index=self.data.index)
        high_series = pd.Series(self.data.High, index=self.data.index)
        low_series = pd.Series(self.data.Low, index=self.data.index)

        # RSI
        rsi = ta.rsi(close_series, length=self.rsi_period)
        self.rsi = self.I(lambda: rsi.values)

        # Bollinger Bands
        bb = ta.bbands(close_series, length=self.bb_period, std=self.bb_std)
        self.bb_lower = self.I(lambda: bb[f'BBL_{self.bb_period}_{self.bb_std}'].values)
        self.bb_mid = self.I(lambda: bb[f'BBM_{self.bb_period}_{self.bb_std}'].values)
        self.bb_upper = self.I(lambda: bb[f'BBU_{self.bb_period}_{self.bb_std}'].values)

        # ATR
        atr = ta.atr(high_series, low_series, close_series, length=self.atr_period)
        self.atr = self.I(lambda: atr.values)

        # === LIQUIDATION FEATURES (Pre-calculated in dataset) ===
        self.liq_total = self.I(lambda: self.data.liq_total)
        self.liq_spike = self.I(lambda: self.data.liq_spike_max)
        self.liq_impact = self.I(lambda: self.data.liq_impact_mean)
        self.liq_dominance = self.I(lambda: self.data.liq_dominance)

        # === REGIME INDICATOR ===
        self.is_sideways = self.I(lambda: self.data.IS_SIDEWAYS)

        # === DYNAMIC THRESHOLDS ===
        # Calculate liquidation percentile threshold
        liq_total_series = pd.Series(self.data.liq_total, index=self.data.index)
        liq_threshold = liq_total_series.rolling(100).quantile(self.liq_percentile_threshold)
        self.liq_threshold = self.I(lambda: liq_threshold.values)

    def next(self):
        # === REGIME CHECK (Don't enter if not sideways) ===
        if not self.is_sideways[-1]:
            # Force exit if regime flips while in position
            if self.position:
                self.position.close()
            return

        # === ENTRY LOGIC ===
        if not self.position:
            # 1. Liquidation absorption detected
            liq_absorption = (
                self.liq_total[-1] > self.liq_threshold[-1] and  # High liquidations
                self.liq_impact[-1] < self.liq_impact_threshold   # Low price impact
            )

            # 2. Traditional oversold confirmation
            oversold_rsi = self.rsi[-1] < self.rsi_threshold
            oversold_bb = self.data.Close[-1] < self.bb_lower[-1]

            # Combined entry signal
            entry_signal = liq_absorption and oversold_rsi and oversold_bb

            if entry_signal:
                # === EXECUTION REALISM ===

                # Calculate dynamic min edge
                atr = self.atr[-1]
                atr_pct = atr / self.data.Close[-1]
                min_edge = max(
                    self.min_edge_floor,
                    min(self.min_edge_cap, self.min_edge_atr_multiplier * atr_pct)
                )

                # Calculate slippage (worse during liquidation spikes)
                if self.liq_spike[-1] > 2.0:
                    slippage_pct = self.base_slippage_atr_pct * self.slippage_multiplier_spike * atr_pct
                else:
                    slippage_pct = self.base_slippage_atr_pct * atr_pct

                # Total cost (commission + round-trip slippage)
                total_cost = self.base_commission + (slippage_pct * 2)

                # Expected move to target (BB_mid = mean reversion)
                target_price = self.bb_mid[-1]
                expected_move = abs(target_price - self.data.Close[-1]) / self.data.Close[-1]

                # Only enter if edge > cost + buffer
                if expected_move > total_cost + min_edge:
                    # Adjust entry price for slippage (worse fill)
                    entry_price = self.data.Close[-1] * (1 + slippage_pct)

                    # Set stop (account for slippage on exit)
                    stop_price = entry_price - (self.stop_atr_multiplier * atr) - (slippage_pct * entry_price)

                    # Enter position
                    self.buy(size=self.position_size, sl=stop_price)

        # === EXIT LOGIC ===
        else:
            # Force exit if regime flips
            if not self.is_sideways[-1]:
                self.position.close()
                return

            # Mean reversion target hit (price >= BB_mid)
            if self.data.Close[-1] >= self.bb_mid[-1]:
                self.position.close()
                return

            # RSI neutralized
            if self.rsi[-1] > 55:
                self.position.close()
                return

            # Max hold time exceeded
            if len(self.data) - self.trades[-1].entry_bar > self.max_hold_bars:
                self.position.close()
                return


# === BACKTEST EXECUTION ===
if __name__ == "__main__":
    # Load merged dataset (1h OHLCV + liquidation features + regime)
    df = pd.read_csv("merged_1h/BTC-USD-1h-MERGED.csv", parse_dates=['timestamp'])
    df = df.set_index('timestamp')

    # Rename columns for backtesting.py compatibility
    df = df.rename(columns={
        'open': 'Open',
        'high': 'High',
        'low': 'Low',
        'close': 'Close',
        'volume': 'Volume'
        # Liquidation columns stay lowercase (accessed via self.data.liq_*)
    })

    # === FULL DATASET BACKTEST (with regime handling) ===
    bt = Backtest(df, LiquidationAbsorptionStrategy, cash=10000, commission=0.004)
    stats = bt.run()

    print("=" * 60)
    print("FULL DATASET BACKTEST RESULTS")
    print("=" * 60)
    print(stats)
    print(f"\nReturn: {stats['Return [%]']:.2f}%")
    print(f"Sharpe: {stats['Sharpe Ratio']:.2f}")
    print(f"Max DD: {stats['Max. Drawdown [%]']:.2f}%")
    print(f"Trades: {stats['# Trades']}")

    # === WALK-FORWARD VALIDATION ===
    print("\n" + "=" * 60)
    print("WALK-FORWARD VALIDATION (3mo train, 1mo test)")
    print("=" * 60)

    wf_results = walk_forward_validation(
        strategy_code=LiquidationAbsorptionStrategy,
        df=df,
        strategy_name="LiquidationAbsorption",
        thread_id=0
    )

    if wf_results:
        print(f"\nAvg Test Sharpe: {wf_results['avg_test_sharpe']:.2f}")
        print(f"Avg Degradation: {wf_results['avg_degradation']:.2f}")
        print(f"Test Windows Positive: {wf_results['test_windows_positive_pct']:.1%}")
        print(f"Test Windows Sharpe>1.0: {wf_results['test_windows_sharpe_gt_1_pct']:.1%}")
        print(f"Number of Windows: {wf_results['num_windows']}")

    # === CONDITIONAL UPLIFT VALIDATION ===
    print("\n" + "=" * 60)
    print("CONDITIONAL UPLIFT METRICS")
    print("=" * 60)

    validation = validate_liquidation_strategy(stats, df, "LiquidationAbsorption")

    print(f"\nEntry-in-Spike Rate: {validation['entry_in_spike_pct']:.1%}")
    print(f"  (Target: 40-75%, actual: {validation['entry_in_spike_pct']:.1%})")

    print(f"\nConditional Uplift: {validation['conditional_uplift']:.3%}")
    print(f"  Expectancy with liq: {validation['expectancy_with_liq']:.3%}")
    print(f"  Expectancy without liq: {validation['expectancy_without_liq']:.3%}")
    print(f"  (Target: >0.8% for Gold)")

    print(f"\nReversion Hit Rate: {validation['reversion_hit_rate']:.1%}")
    print(f"  (Target: >60% for Gold)")

    print(f"\nMAE Improvement: {validation['mae_improvement']:.3%}")

    print("\n" + "=" * 60)
    print("TIER QUALIFICATION")
    print("=" * 60)
    print(f"GOLD:   {'✓' if validation['PASSES_GOLD'] else '✗'}")
    print(f"SILVER: {'✓' if validation['PASSES_SILVER'] else '✗'}")
    print(f"BRONZE: {'✓' if validation['PASSES_BRONZE'] else '✗'}")
```

---

## Implementation Phases (UPDATED)

### Phase 0: Data Infrastructure (Week 1-2) - CRITICAL

**Goal:** Build multi-resolution data pipeline

**Tasks:**

1. **Set up data sources:**
   - Create Tardis.dev account (1-month trial)
   - OR set up Binance WebSocket for live collection

2. **Download historical data (12 months):**
   - BTCUSDT liquidations: Jan 2024 - Jan 2025
   - ETHUSDT liquidations: Jan 2024 - Jan 2025
   - Download OHLCV 1h data (Binance or existing sources)

3. **Build data processing pipeline:**
   - `binance_liq_websocket.py` - Real-time collector
   - `tardis_historical_downloader.py` - Backfill script
   - `liq_feature_builder.py` - 15m feature engineering
   - `merge_ohlcv_liq.py` - Final 1h dataset assembly

4. **Generate first datasets:**
   - `liquidation_events/BTC-USDT-EVENTS.parquet` (raw ticks)
   - `features_15m/BTC-USD-15m-LIQ-FEATURES.csv` (engineered features)
   - `merged_1h/BTC-USD-1h-MERGED.csv` (trading dataset)

5. **Data quality validation:**
   - Check timestamp alignment (no lookahead)
   - Verify feature distributions (not all zeros)
   - Spot-check 5 major liquidation events
   - Confirm regime indicator works (sideways % reasonable)

**Deliverables:**
- [ ] 2 merged 1h CSV files (BTC, ETH)
- [ ] Data quality report (gaps, distributions, spot-checks)
- [ ] Processing scripts committed to repo

**Success Criteria:**
- Zero timestamp misalignment
- Sideways regime = 30-50% of bars (reasonable)
- Feature distributions look realistic (not degenerate)

---

### Phase 1: Core RBI Agent (Week 2-3)

**Goal:** Build liquidation RBI agent with validation

**Tasks:**

1. **Copy and modify agent:**
   - Copy `rbi_agent_pp_multi_devantsa_sideways.py` → `rbi_agent_liquidation.py`
   - Update config (paths, thresholds, features)
   - Keep 18-thread parallel processing

2. **Update AI prompts:**
   - Add hard alpha features to research prompt
   - Add execution realism to backtest prompt
   - Include conditional uplift validation
   - Add regime handling examples

3. **Implement validation functions:**
   - `validate_liquidation_strategy()` - Conditional uplift metrics
   - `walk_forward_validation()` - Out-of-sample testing
   - Update tier qualification logic

4. **Create initial ideas log:**
   - `ideas_liquidation.txt` with 10 manually curated ideas
   - Include meta-sections (pattern archetypes, feature examples)
   - Add execution realism guidance

5. **Test single-threaded:**
   - Run 1 strategy idea end-to-end
   - Verify backtest generation includes:
     - Liquidation features
     - Execution realism
     - Regime handling
   - Check validation metrics calculate correctly

**Deliverables:**
- [ ] `rbi_agent_liquidation.py` (functional, single-thread)
- [ ] `ideas_liquidation.txt` (10 ideas)
- [ ] 1 successful validated backtest

**Success Criteria:**
- AI generates valid liquidation strategies
- Validation metrics work (conditional uplift, walk-forward)
- At least 1 strategy shows positive uplift (>0.3%)

---

### Phase 2: Ideas Log Development (Week 3-4)

**Goal:** Build comprehensive strategy library

**Tasks:**

1. **Research liquidation patterns:**
   - Academic papers (arXiv, SSRN)
   - TradingView scripts
   - Crypto trading communities (Reddit, Discord)
   - Historical event analysis

2. **Generate 50+ strategy ideas:**
   - 15 absorption patterns
   - 15 exhaustion timing variations
   - 15 directional pressure strategies
   - 5+ burstiness/cascade detection

3. **Add meta-sections:**
   - Pattern archetypes
   - Feature calculation examples
   - Entry/exit parameter guidance
   - Anti-phantom-alpha rules

4. **Test diversity:**
   - Run 10 random ideas
   - Verify strategies are distinct (not duplicates)
   - Check variety in features used

**Deliverables:**
- [ ] `ideas_liquidation.txt` (50+ ideas)
- [ ] Pattern analysis document
- [ ] 10 sample backtests from diverse ideas

**Success Criteria:**
- 50 unique ideas covering 3+ pattern types
- AI generates diverse strategies (not repetitive)
- Clear differentiation between absorption/exhaustion/pressure patterns

---

### Phase 3: Parallel Processing & Walk-Forward (Week 4-5)

**Goal:** Enable 18-thread processing with validation

**Tasks:**

1. **Enable multi-threading:**
   - Test thread safety (18 ideas simultaneously)
   - Verify file conflicts don't occur
   - Check rate limiting works

2. **Implement walk-forward:**
   - Add walk_forward_validation() to agent
   - Run 3mo train / 1mo test windows
   - Store validation reports

3. **Add validation gates:**
   - Require walk-forward before tier qualification
   - Implement conditional uplift checks
   - Add stability metrics (degradation, window success rate)

4. **Run first full batch:**
   - Process all 50 ideas
   - Collect walk-forward results
   - Analyze patterns in successful strategies

**Deliverables:**
- [ ] Fully functional parallel RBI agent
- [ ] 50 backtest results with walk-forward validation
- [ ] Performance analysis report

**Success Criteria:**
- All 18 threads run without errors
- Walk-forward validation completes for all strategies
- At least 5 strategies reach Bronze tier with validation

---

### Phase 4: Multi-Asset Validation (Week 5-6)

**Goal:** Test strategies across assets

**Tasks:**

1. **Expand datasets:**
   - BTC, ETH, SOL, BNB (1h merged)
   - Verify data quality for all assets

2. **Multi-asset testing:**
   - Run qualified strategies on all assets
   - Track performance per asset
   - Identify universal vs asset-specific

3. **Update tier system:**
   - GOLD: Works on 3+ assets
   - SILVER: Works on 2+ assets
   - BRONZE: Works on BTC or ETH

4. **Asset performance analysis:**
   - Which assets favor absorption patterns?
   - Which favor exhaustion timing?
   - Document findings

**Deliverables:**
- [ ] Multi-asset test results
- [ ] Asset performance matrix
- [ ] 3+ strategies qualify for multi-asset tiers

**Success Criteria:**
- At least 3 strategies work on 3+ assets (Gold tier)
- Clear asset patterns identified
- Documentation of asset-specific considerations

---

### Phase 5: Live Data Collection (Week 6-7)

**Goal:** Set up ongoing data pipeline

**Tasks:**

1. **Build WebSocket collector:**
   - `binance_liq_websocket.py` (production-ready)
   - Auto-reconnect logic
   - Database storage (SQLite or Parquet append)

2. **Create aggregation cron job:**
   - Run every 1h: aggregate events to 15m bars
   - Update 1h merged datasets
   - Append to historical data

3. **Set up monitoring:**
   - Alert on WebSocket disconnect
   - Verify data quality (no gaps)
   - Track collection uptime

4. **Backfill validation:**
   - Ensure smooth transition historical → live
   - No gaps at cutover point

**Deliverables:**
- [ ] Production WebSocket collector
- [ ] Cron job setup + documentation
- [ ] Monitoring dashboard

**Success Criteria:**
- 7 days continuous collection
- Zero data gaps
- Live data matches historical format

---

### Phase 6: Advanced Features (Week 7-8+)

**Goal:** Enhance with additional data sources

**Tasks:**

1. **Add order book depth:**
   - Collect bid/ask imbalance
   - Calculate depth at key levels
   - Merge into datasets

2. **Add funding rate data:**
   - Download historical funding rates
   - Detect overleveraged positions
   - Correlate with liquidations

3. **Enhance strategy generation:**
   - Update prompts with new features
   - Generate multi-signal strategies

4. **Advanced analysis:**
   - Liquidation heatmaps
   - Cascade pattern visualization
   - Stop hunt identification

**Deliverables:**
- [ ] Order book + funding rate integration
- [ ] Enhanced strategy templates
- [ ] Performance comparison report

**Success Criteria:**
- Strategies using order book show improvement
- Funding rate adds predictive value
- Document uplift from additional features

---

## Technical Requirements

### Software Dependencies (Updated)

```bash
# Existing dependencies
backtesting==0.3.3
pandas>=2.0.0
pandas-ta>=0.3.14b
TA-Lib>=0.4.28
numpy>=1.24.0
anthropic>=0.25.0
openai>=1.12.0

# NEW dependencies for liquidation agent
websockets>=12.0           # Binance WebSocket client
aiohttp>=3.9.0             # Async HTTP for Tardis.dev
fastparquet>=2023.10.0     # Efficient parquet storage
pyarrow>=14.0.0            # Parquet backend
sqlalchemy>=2.0.0          # Optional: database storage
psutil>=5.9.0              # System monitoring
scipy>=1.11.0              # Statistical functions
```

### Hardware Requirements

**Minimum:**
- CPU: 4 cores (for parallel processing)
- RAM: 8 GB
- Storage: 30 GB (historical data)
- Network: Stable internet (WebSocket)

**Recommended:**
- CPU: 8+ cores (for 18-thread processing)
- RAM: 16 GB
- Storage: 100 GB (expansion room)
- Network: 10+ Mbps upload/download

### API Accounts

1. **Binance API (Free)**
   - Purpose: WebSocket liquidation stream
   - Credentials: API key + secret (read-only)
   - Endpoint: `wss://fstream.binance.com/ws/!forceOrder@arr`

2. **Tardis.dev (Paid - Recommended)**
   - Purpose: Historical liquidation backfill
   - Cost: $100-300/month OR one-time purchase
   - Alternative: Self-collect for 3-6 months

3. **Anthropic/OpenAI (Existing)**
   - Purpose: AI strategy generation
   - Cost: ~$0.027 per backtest (existing)

### Environment Variables (Add to .env)

```bash
# Existing
ANTHROPIC_KEY=sk-...
OPENAI_KEY=sk-...

# NEW for liquidation agent
BINANCE_API_KEY=your_binance_api_key
BINANCE_SECRET_KEY=your_binance_secret
TARDIS_API_KEY=your_tardis_api_key  # Optional

# Data source priority
LIQ_DATA_SOURCE=tardis  # Options: tardis, binance, self-collect
```

---

## Risk Considerations

### Data Quality Risks

**Issue:** Liquidation data gaps or errors
**Mitigation:**
- Cross-validate with multiple sources
- Implement gap detection (alert if >5min missing)
- Flag suspicious values (e.g., liq_total > $100M in 1h on altcoin)
- Use redundant data sources (Tardis.dev + self-collection)

### Overfitting Risks

**Issue:** Strategies overfit to liquidation patterns
**Mitigation:**
- Require minimum 15+ trades for qualification
- Walk-forward validation (test Sharpe > 1.0 in 70%+ windows)
- Conditional uplift > 0.5% (prove real edge)
- Multi-asset validation (must work on 2-3+ assets)
- Limit optimization (constrained parameter ranges)

### Infrastructure Risks

**Issue:** WebSocket disconnections cause gaps
**Mitigation:**
- Auto-reconnect logic
- Store events with timestamps (detect gaps)
- Backfill gaps using Binance historical API
- Alert on >5min data gap

### Strategy Risks

**Issue:** Liquidation strategies may not work in all conditions
**Mitigation:**
- Focus on sideways regime only (regime gate)
- Paper trade before live deployment
- Conservative position sizing (0.50-0.65 equity)
- Kill switch if 3+ consecutive losses

### Cost Risks

**Issue:** Data costs exceed budget
**Mitigation:**
- Start with free Binance WebSocket (live data)
- Use Tardis.dev trial for historical backfill
- Only purchase additional history if strategies validate
- Self-collection as long-term solution

---

## Success Metrics

### Phase 0 Success Criteria
- [ ] 2 merged 1h CSV files created (BTC, ETH)
- [ ] Data quality validated (no lookahead, no gaps)
- [ ] Feature distributions look realistic

### Phase 1 Success Criteria
- [ ] 1 successful backtest using liquidation data
- [ ] AI generates valid liquidation indicators
- [ ] Validation metrics calculate correctly

### Phase 2 Success Criteria
- [ ] 50+ unique strategy ideas
- [ ] AI generates diverse strategies (not repetitive)
- [ ] 10% of strategies show positive conditional uplift (>0.3%)

### Phase 3 Success Criteria
- [ ] 18-thread parallel processing works
- [ ] Walk-forward validation completes
- [ ] 5+ strategies reach Bronze tier with validation

### Phase 4 Success Criteria
- [ ] Multi-asset testing shows robustness
- [ ] 3+ strategies work on 3+ assets (Gold tier)
- [ ] Asset performance patterns documented

### Phase 5 Success Criteria
- [ ] 7+ days continuous live data collection
- [ ] Zero data gaps
- [ ] Live data matches historical format

### Overall Success (3 months)
- [ ] 20+ Bronze tier strategies (validated)
- [ ] 10+ Silver tier strategies (multi-asset)
- [ ] 3+ Gold tier strategies (robust, high Sharpe)
- [ ] 1+ strategy ready for paper trading
- [ ] Documented liquidation trading playbook

---

## Appendix: Decision Points for User

Before implementation, please confirm:

### 1. Data Source
- [ ] **Option A:** Tardis.dev subscription ($100-300/month)
- [ ] **Option B:** Self-collect via WebSocket (free, 3-6 month delay)
- [ ] **Option C (Recommended):** Hybrid (Tardis for historical, WebSocket for ongoing)

### 2. Asset Scope
- [ ] **Option A:** BTC only (simplest validation)
- [ ] **Option B (Recommended):** BTC + ETH (2 major assets)
- [ ] **Option C:** BTC + ETH + SOL + BNB (full crypto suite)

### 3. Ideas Generation
- [ ] **Option A:** Manually curate 50 ideas (highest quality)
- [ ] **Option B (Recommended):** 20 manual + 30 AI-generated
- [ ] **Option C:** 50 AI-generated (fastest)

### 4. Timeline
- [ ] **Aggressive:** 4 weeks to Phase 3 (full-time)
- [ ] **Moderate (Recommended):** 6-8 weeks to Phase 3 (part-time)
- [ ] **Relaxed:** 3 months to Phase 5 (exploratory)

### 5. Success Definition
- [ ] **Aggressive:** Find 1 Gold tier strategy
- [ ] **Moderate (Recommended):** Find 5 Silver tier strategies
- [ ] **Exploratory:** Validate liquidation data has edge (any Bronze tier)

---

## Changelog

**v2.0 (Jan 11, 2026) - Post-Reality-Check Revision:**
- Changed timeframe: 4h → 1h trading with 15m features
- Fixed lookahead bugs (proper resampling)
- Fixed return calculation (compound, not sum)
- Replaced correlation with conditional uplift metrics
- Added execution realism (slippage affects fills)
- Added regime handling (no pre-filtering)
- Added walk-forward validation
- Added anti-phantom-alpha rules section
- Fixed slippage to scale with market conditions
- Added burstiness feature
- Updated all code examples

**v1.0 (Jan 11, 2026) - Initial Draft:**
- Original plan structure
- 4h timeframe (later revised)
- Basic validation (later enhanced)

---

**END OF PLAN v2.0**

This plan is now production-grade and ready for implementation. No code will be written until this plan is reviewed and approved by the user.

---

## Questions for User

Review the plan and let me know:

1. **Data source preference:**
   - Tardis.dev (paid) vs self-collect (free delay) vs hybrid?

2. **Asset scope:**
   - BTC only vs BTC+ETH vs all 4 assets?

3. **Timeline:**
   - 4 weeks aggressive vs 6-8 weeks moderate?

4. **Any sections unclear or need expansion?**

5. **Ready to start Phase 0 (data infrastructure)?**

The plan now incorporates all reality checks and anti-phantom-alpha rules. It's ready for clean execution.
