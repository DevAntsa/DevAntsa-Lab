# Binance Liquidation Data Collector

Automatically collects real-time liquidation data from Binance Futures WebSocket streams for BTC, ETH, and SOL.

## Features

- ✓ Real-time liquidation data collection via WebSocket
- ✓ Auto-reconnect on disconnect (exponential backoff)
- ✓ Data validation (price/quantity sanity checks)
- ✓ Daily file rotation (new CSV per day)
- ✓ Automatic compression (gzip old files after 1 day)
- ✓ Gap detection (alerts if no data for 5 minutes)
- ✓ Memory efficient (streaming writes)
- ✓ Clean shutdown (saves buffer before exit)
- ✓ Comprehensive logging
- ✓ Real-time monitoring dashboard

## Quick Start

### 1. Install Dependencies

```bash
cd liquidation_collector
pip install -r requirements.txt
```

### 2. Start Collecting Data

```bash
python collector.py
```

You should see:
```
============================================================
BINANCE LIQUIDATION COLLECTOR STARTING
============================================================
Symbols: BTCUSDT, ETHUSDT, SOLUSDT
Data directory: C:\...\liquidation_collector\data
Log directory: C:\...\liquidation_collector\logs
============================================================
2026-01-12 15:23:45,123 [INFO] WebSocket connected for BTCUSDT
2026-01-12 15:23:45,456 [INFO] WebSocket connected for ETHUSDT
2026-01-12 15:23:45,789 [INFO] WebSocket connected for SOLUSDT
2026-01-12 15:23:45,900 [INFO] All WebSocket connections initiated
2026-01-12 15:23:45,901 [INFO] Collecting data... (Press Ctrl+C to stop)
```

### 3. Check Status (While Collector is Running)

Open a new terminal:

```bash
python monitor.py
```

You should see:
```
================================================================================
LIQUIDATION COLLECTOR STATUS
================================================================================
Status: ✓ RUNNING
Last activity: 3 seconds ago

================================================================================
DATA COLLECTED TODAY (2026-01-12)
================================================================================
  BTCUSDT   :    234 events (  0.32 MB)
  ETHUSDT   :    156 events (  0.21 MB)
  SOLUSDT   :     89 events (  0.12 MB)
  TOTAL     :    479 events (  0.65 MB)

================================================================================
TOTAL DATA COLLECTED
================================================================================
  Total events: 479
  Total size: 0.65 MB (0.00 GB)
  Days collected: 1

  By Symbol:
    BTCUSDT   :      234 events,    0.32 MB,   1 days
    ETHUSDT   :      156 events,    0.21 MB,   1 days
    SOLUSDT   :       89 events,    0.12 MB,   1 days
```

### 4. Stop Collector

Press `Ctrl+C` in the collector terminal. You'll see graceful shutdown:

```
============================================================
SHUTTING DOWN GRACEFULLY...
============================================================
2026-01-12 16:30:00,000 [INFO] Closing WebSocket for BTCUSDT
2026-01-12 16:30:00,100 [INFO] Closing WebSocket for ETHUSDT
2026-01-12 16:30:00,200 [INFO] Closing WebSocket for SOLUSDT
2026-01-12 16:30:00,300 [INFO] Closed CSV file for BTCUSDT
2026-01-12 16:30:00,400 [INFO] Closed CSV file for ETHUSDT
2026-01-12 16:30:00,500 [INFO] Closed CSV file for SOLUSDT
============================================================
FINAL STATISTICS:
  Events collected: 1,234
  Reconnects: 2
  Errors: 0
  Gaps detected: 0
============================================================
Collector stopped successfully
```

## Data Structure

### Directory Layout

```
liquidation_collector/
├── data/
│   ├── BTCUSDT/
│   │   ├── 2026-01-12.csv
│   │   ├── 2026-01-13.csv
│   │   ├── 2026-01-11.csv.gz (compressed after 1 day)
│   │   └── ...
│   ├── ETHUSDT/
│   │   └── ...
│   └── SOLUSDT/
│       └── ...
└── logs/
    ├── collector_20260112.log
    └── ...
```

### CSV Format

Each CSV file contains:

| Column | Description | Example |
|--------|-------------|---------|
| `timestamp_ms` | Unix timestamp in milliseconds | 1736697600000 |
| `timestamp_utc` | Human-readable UTC timestamp | 2026-01-12 15:23:45.123456 |
| `symbol` | Trading pair | BTCUSDT |
| `side` | Liquidation side (BUY=long liquidated, SELL=short liquidated) | SELL |
| `price` | Liquidation price | 45234.50000000 |
| `quantity` | Quantity liquidated | 0.12500000 |
| `value_usd` | USD value (price × quantity) | 5654.31 |

### Example CSV Content

```csv
timestamp_ms,timestamp_utc,symbol,side,price,quantity,value_usd
1736697600000,2026-01-12 15:23:45.123456,BTCUSDT,SELL,45234.50000000,0.12500000,5654.31
1736697601500,2026-01-12 15:23:46.500000,ETHUSDT,BUY,2345.60000000,2.50000000,5864.00
1736697603200,2026-01-12 15:23:48.200000,SOLUSDT,SELL,98.45000000,50.00000000,4922.50
```

## Configuration

Edit `config.json` to customize:

```json
{
  "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
  "binance_ws_base": "wss://fstream.binance.com",
  "data_dir": "data",
  "log_dir": "logs",
  "compression": {
    "enabled": true,
    "compress_after_days": 1
  },
  "validation": {
    "gap_alert_seconds": 300,
    "min_price_usd": 0.01,
    "max_price_usd": 200000
  },
  "reconnect": {
    "initial_delay_seconds": 1,
    "max_delay_seconds": 60,
    "backoff_multiplier": 2
  }
}
```

## Running 24/7

### Option 1: Windows Task Scheduler

1. Open Task Scheduler
2. Create Basic Task
3. Name: "Liquidation Collector"
4. Trigger: "When the computer starts"
5. Action: "Start a program"
   - Program: `python`
   - Arguments: `C:\path\to\liquidation_collector\collector.py`
   - Start in: `C:\path\to\liquidation_collector`
6. Settings:
   - ✓ Run whether user is logged on or not
   - ✓ Run with highest privileges
   - ✓ If task fails, restart every 1 minute (3 attempts)

### Option 2: Keep Terminal Open

Just leave the terminal running. The collector will:
- Auto-reconnect on disconnects
- Rotate files daily
- Compress old files
- Log everything

Check it once per day with `python monitor.py`

### Option 3: VPS (Recommended for 100% Uptime)

Deploy to a $4/month VPS for uninterrupted collection:

```bash
# On VPS (Ubuntu/Debian)
sudo apt update
sudo apt install python3 python3-pip screen -y
cd liquidation_collector
pip3 install -r requirements.txt

# Run in detached screen
screen -S liquidation
python3 collector.py

# Detach: Press Ctrl+A, then D
# Reattach later: screen -r liquidation
```

## Expected Data Volume

| Asset | Events/Day | Size/Day | Size/Month | Size/Year |
|-------|-----------|----------|------------|-----------|
| BTCUSDT | 1,000-10,000 | 1-5 MB | 30-150 MB | 0.4-1.8 GB |
| ETHUSDT | 800-8,000 | 0.8-4 MB | 24-120 MB | 0.3-1.4 GB |
| SOLUSDT | 500-5,000 | 0.5-3 MB | 15-90 MB | 0.2-1.1 GB |
| **Total (3 assets)** | **2,300-23,000** | **2.3-12 MB** | **69-360 MB** | **0.9-4.3 GB** |

**Recommendation:** 50 GB partition (plenty of buffer for 12+ months)

## Timeline to Usable Data

| Days | Status | What You Can Do |
|------|--------|-----------------|
| 7 | Week 1 | Verify collector stability |
| 30 | Month 1 | Test basic strategies (limited validation) |
| 90 | Month 3 | **Start Phase 0** - Minimum for backtesting |
| 180 | Month 6 | Full walk-forward validation (3mo train, 1mo test) |
| 365 | Month 12 | Gold standard dataset |

## Troubleshooting

### Collector won't start

**Error:** `ModuleNotFoundError: No module named 'websocket'`

**Fix:**
```bash
pip install websocket-client
```

### No data being collected

**Check 1:** Run monitor
```bash
python monitor.py
```

**Check 2:** Check logs
```bash
# Windows
type logs\collector_20260112.log

# Linux/Mac
tail -f logs/collector_20260112.log
```

**Check 3:** Check internet connection
```bash
ping fstream.binance.com
```

### High CPU/Memory usage

**Normal usage:** ~50 MB RAM, <1% CPU

**If higher:**
- Check for millions of events in CSV (should compress daily)
- Check disk space (stops writing if full)
- Restart collector

### WebSocket keeps disconnecting

**Check logs for:**
- Network issues (reconnects every few seconds)
- Binance API issues (check https://www.binance.com/en/support/announcement)

**Fix:** Collector auto-reconnects with exponential backoff (max 60 seconds)

## Advanced Usage

### Adding More Symbols

Edit `config.json`:
```json
{
  "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "ADAUSDT"]
}
```

Restart collector.

### Changing Compression Settings

Don't compress files (more disk space, faster access):
```json
{
  "compression": {
    "enabled": false
  }
}
```

Compress after 7 days instead of 1:
```json
{
  "compression": {
    "enabled": true,
    "compress_after_days": 7
  }
}
```

### Reading Compressed Files

```python
import gzip
import csv

with gzip.open('data/BTCUSDT/2026-01-11.csv.gz', 'rt') as f:
    reader = csv.DictReader(f)
    for row in reader:
        print(row)
```

## Support

**Check monitor:**
```bash
python monitor.py
```

**Check logs:**
```bash
# Windows
type logs\collector_20260112.log | findstr ERROR

# Linux/Mac
tail -100 logs/collector_20260112.log | grep ERROR
```

**Test WebSocket connection:**
```bash
python -c "import websocket; ws = websocket.create_connection('wss://fstream.binance.com/ws/btcusdt@forceOrder'); print('Connected:', ws.connected); ws.close()"
```

## Next Steps

1. **Week 1:** Let collector run, verify data quality daily
2. **Month 1:** Check `python monitor.py` weekly
3. **Month 3:** Run test backtest with 90 days of data
4. **Month 6:** Ready for full Phase 0 implementation

## What to Ask Moon Dev Tomorrow

Show him this collector and ask:

1. "Does your API have 6+ months of this exact data already collected?"
2. "If yes, can I download it to bootstrap this dataset?"
3. "If no, can I contribute this data back to your API once I have 6 months?"

Either way, **keep this collector running** - you'll need real-time data for live trading eventually.
