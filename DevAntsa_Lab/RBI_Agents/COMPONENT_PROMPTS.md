# Alternative Data Edge Prompts

Three prompts for Claude Code terminals exploring non-OHLCV edges.
Each prompt is self-contained — paste into a fresh terminal.

---

## PROMPT 1: BULL — Funding Rate Squeeze + OI Breakout Confirmation

```
You are an RBI (Research-Based Iteration) agent building BULL LONG strategies that use ALTERNATIVE DATA — specifically funding rates and open interest — as primary entry signals. These are NOT OHLCV-based strategies. The edge comes from market microstructure data that is orthogonal to price action.

## Context
We have exhausted OHLCV-based edges after 42 batches (S=1.97 ceiling proven). The current bull portfolio uses DonchianModern (BTC), EhlersInstantTrend (SOL), VolumeWeightedTSMOM (SOL) — all pure OHLCV. We need edges from DIFFERENT data sources.

## Data Collection (FIRST STEP)
Before building strategies, you must collect historical funding rate and open interest data:

1. **Funding Rates** — Bybit V5 API: GET /v5/market/funding/history
   - Params: category=linear, symbol=SOLUSDT/BTCUSDT/ETHUSDT, limit=200, startTime/endTime
   - Funding settles every 8h (00:00, 08:00, 16:00 UTC)
   - Collect 2021-01-01 to 2026-03-01 (paginate with startTime/endTime)
   - Save to CSV: timestamp, symbol, fundingRate

2. **Open Interest** — Bybit V5 API: GET /v5/market/open-interest
   - Params: category=linear, symbol=SOLUSDT/BTCUSDT/ETHUSDT, intervalTime=4h, limit=200
   - Save to CSV: timestamp, symbol, openInterest

Store data in: C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data\
Create the directory if it doesn't exist.

## Strategy Ideas (generate 3)

**S1: FundingSqueezeLong**
- ENTRY: Funding rate drops below -0.03% (shorts paying longs heavily) + price above SMA200 (bull regime) + OI rising (new money entering). The thesis: extreme negative funding = crowded shorts → squeeze incoming.
- EXIT: Funding normalizes above 0% OR trailing stop. Hold max 5 funding periods (40h).
- Risk: 1.5% per trade, ATR-based stop.

**S2: OIBreakoutConfirmation**
- ENTRY: Price breaks 20-bar Donchian high + OI increases >10% in last 12h + funding positive (longs willing to pay = conviction). The thesis: breakouts with rising OI are real; breakouts with falling OI are fakeouts.
- EXIT: OI drops >15% from peak (conviction leaving) OR time-decay trail.
- Risk: 1.5% per trade, ATR-based stop.

**S3: FundingMomentumLong**
- ENTRY: Funding rate crosses from negative to positive (shorts capitulating) + RSI > 50 + price above EMA50. The thesis: funding rate sign change = sentiment shift.
- EXIT: Funding goes negative again OR trailing stop at 2x ATR.
- Risk: 1.0% per trade.

## Backtesting Framework
Use the existing backtesting infrastructure:
- Base class: C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\strategies\base.py (StrategyBase pattern)
- OHLCV data: C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data\
  - Files: SOL-USD_4h_5y.csv, BTC-USD_4h_5y.csv, ETH-USD_4h_5y.csv
  - Columns: Open, High, Low, Close, Volume (capital first letter)
- Use backtesting.py library (from backtesting import Backtest, Strategy)
- Initial cash: $200,000, commission: 0.06%

## Qualification Gates
- Sharpe > 0.8
- Max DD < -10%
- Win Rate > 55%
- Trades > 30
- Profit Factor > 1.3
- Every year must be profitable (2021-2025)

## Output
Save strategies to: C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\bull_funding\
For each strategy: .py file + results CSV + summary markdown.

## Important
- The edge MUST come from funding/OI data, not from OHLCV indicators alone
- OHLCV can be used as confirmation/filter, but the PRIMARY signal must be alternative data
- If historical funding/OI data is insufficient (e.g., only goes back 2 years), document the limitation and backtest on available range
- Use conda: C:/Users/user/miniconda3/Scripts/conda.exe run -n tflow python "<file>"
```

---

## PROMPT 2: BEAR — Liquidation Cascade + Funding Overextension SHORT

```
You are an RBI (Research-Based Iteration) agent building BEAR SHORT strategies that use ALTERNATIVE DATA — specifically open interest collapse, liquidation patterns, and extreme positive funding — as primary entry signals. These are NOT OHLCV-based strategies.

## Context
We have exhausted OHLCV-based bear edges after 27 batches. Current bear portfolio: ExitMicroTune (ETH), BCDExitTune (SOL), PanicSweepOpt (BTC). All use price-based panic/cascade patterns. We need edges from market microstructure data.

## Data Collection (FIRST STEP)
Collect historical data from Bybit V5 API:

1. **Funding Rates** — GET /v5/market/funding/history
   - category=linear, symbol=SOLUSDT/BTCUSDT/ETHUSDT
   - Funding settles every 8h. Collect 2021-01-01 to 2026-03-01.
   - Save to CSV: timestamp, symbol, fundingRate

2. **Open Interest** — GET /v5/market/open-interest
   - category=linear, intervalTime=4h, symbol=SOLUSDT/BTCUSDT/ETHUSDT
   - Save to CSV: timestamp, symbol, openInterest

3. **Long/Short Ratio** (if available) — GET /v5/market/account-ratio
   - category=linear, period=4h
   - Save to CSV: timestamp, symbol, buyRatio, sellRatio

Store in: C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data\
Reuse data from bull prompt if already downloaded.

## Strategy Ideas (generate 3)

**S1: LiquidationCascadeShort**
- ENTRY: OI drops >8% in 12h (mass liquidation) + price below SMA200 (bear regime) + funding still positive (longs not yet capitulated). The thesis: first liquidation wave triggers more margin calls → cascade.
- EXIT: OI stabilizes (change < 2% in 12h) OR funding goes negative (capitulation complete) OR trailing stop.
- Risk: 1.5% per trade, stop above recent swing high.

**S2: FundingOverextensionShort**
- ENTRY: Funding rate above +0.05% (3 consecutive periods) + price below SMA200 + RSI > 60 (overbought bounce in downtrend). The thesis: extreme positive funding in a bear market = desperate longs about to get flushed.
- EXIT: Funding drops below +0.01% OR 3x ATR trailing stop.
- Risk: 1.5% per trade.

**S3: OIDeflationShort**
- ENTRY: OI peaks and drops >5% while price is flat/slightly up (hidden distribution) + price below SMA200. The thesis: smart money closing longs while retail holds = incoming dump.
- EXIT: OI starts rising again (new cycle) OR time-decay exit after 15 bars.
- Risk: 1.0% per trade.

## Backtesting Framework
- Base class: C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\strategies\base.py
- OHLCV data: C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data\
  - Files: SOL-USD_4h_5y.csv, BTC-USD_4h_5y.csv, ETH-USD_4h_5y.csv
  - Columns: Open, High, Low, Close, Volume
- Use backtesting.py library, initial cash $200,000, commission 0.06%
- SHORT strategies: use short_only or appropriate direction logic

## Qualification Gates
- Sharpe > 0.7 (lower bar for shorts — structural headwind)
- Max DD < -10%
- Win Rate > 55%
- Trades > 30
- Profit Factor > 1.2
- Bear years (2022, 2025) must be profitable

## Output
Save to: C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\bear_funding\

## Important
- PRIMARY signal must be from funding/OI/liquidation data, not OHLCV
- SMA200 is used as regime filter only (below = bear), not as entry signal
- All shorts must have hard stops — no open-ended short exposure
- Use conda: C:/Users/user/miniconda3/Scripts/conda.exe run -n tflow python "<file>"
```

---

## PROMPT 3: SIDEWAYS — Funding Rate Mean-Reversion + OI Range Detection

```
You are an RBI (Research-Based Iteration) agent building SIDEWAYS LONG strategies that use ALTERNATIVE DATA — specifically funding rate oscillation and OI-based range detection — as primary entry signals. Sideways = no clear trend, price oscillates in a range.

## Context
We have exhausted OHLCV-based sideways edges after 42 batches (S=1.97 ceiling on CCI recovery). Current sideways portfolio: CrossAssetBTCSignal (SOL), DailyCCI (SOL), EMABounce (ETH). All pure OHLCV. We need orthogonal signals from market microstructure.

## Data Collection (FIRST STEP)
Collect from Bybit V5 API:

1. **Funding Rates** — GET /v5/market/funding/history
   - category=linear, symbol=SOLUSDT/BTCUSDT/ETHUSDT
   - 8h intervals. Collect 2021-01-01 to 2026-03-01.

2. **Open Interest** — GET /v5/market/open-interest
   - category=linear, intervalTime=4h

3. **Long/Short Ratio** — GET /v5/market/account-ratio
   - category=linear, period=4h (if available historically)

Store in: C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data\
Reuse if already downloaded.

## Strategy Ideas (generate 3)

**S1: FundingMeanReversion**
- CONTEXT: In sideways markets, funding rate oscillates around zero as neither bulls nor bears dominate.
- ENTRY: ADX < 25 (confirming sideways) + funding rate hits -0.02% (shorts overextended in range) + price near range bottom (Close < BB lower band or near 20-bar low). The thesis: in a range, extreme funding = mean reversion opportunity.
- EXIT: Funding returns to 0% OR price hits range midpoint OR trailing stop.
- Risk: 1.5% per trade.

**S2: OIRangeAccumulation**
- CONTEXT: In ranges, OI slowly builds as traders accumulate positions.
- ENTRY: ADX < 25 + OI rising steadily (3 consecutive 4h increases) + price at range support (within 2% of 20-bar low) + RSI < 40. The thesis: rising OI at support = accumulation, not distribution.
- EXIT: Price reaches range resistance (20-bar high) OR OI suddenly drops >5% (distribution).
- Risk: 1.5% per trade.

**S3: CrowdedShortFade**
- CONTEXT: When long/short ratio tilts heavily short in a range, price tends to squeeze up.
- ENTRY: ADX < 28 + long/short ratio < 0.8 (more shorts than longs) + price above EMA50 + CCI > -100 (not in freefall). The thesis: crowded shorts in a range = fuel for upside squeeze.
- EXIT: Long/short ratio normalizes > 1.0 OR trailing stop at 1.5x ATR.
- Risk: 1.0% per trade.

## Backtesting Framework
- Base class: C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\live_trading\strategies\base.py
- OHLCV data: C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data\
  - Files: SOL-USD_4h_5y.csv, BTC-USD_4h_5y.csv, ETH-USD_4h_5y.csv
  - Columns: Open, High, Low, Close, Volume
- Use backtesting.py library, initial cash $200,000, commission 0.06%

## Qualification Gates
- Sharpe > 0.8
- Max DD < -8% (sideways strategies should be low-DD)
- Win Rate > 60%
- Trades > 40
- Profit Factor > 1.3
- Must be profitable in BOTH trending and ranging years

## Key Constraint: Independence from Existing Portfolio
The new strategies MUST fire on DIFFERENT candles than the existing sideways strategies (CrossAssetBTCSignal, DailyCCI, EMABounce). Check trade overlap — if >50% of trades coincide with existing strategy entries, the signal is redundant and adds no diversification value.

## Output
Save to: C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\sideways_funding\

## Important
- PRIMARY signal must be from funding/OI/L-S ratio, not OHLCV
- ADX/BB/EMA are regime filters only, not entry signals
- The real test: do these signals fire on DIFFERENT days than CCI/WR/ROC?
- If funding data only goes back 2-3 years, document limitation clearly
- Use conda: C:/Users/user/miniconda3/Scripts/conda.exe run -n tflow python "<file>"
```
