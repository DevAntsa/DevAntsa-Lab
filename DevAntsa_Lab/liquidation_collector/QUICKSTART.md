# Liquidation Collector - Quick Start

## 1. Start Collecting (Right Now - 30 seconds)

```bash
cd liquidation_collector
python collector.py
```

**What you should see:**
```
============================================================
BINANCE LIQUIDATION COLLECTOR STARTING
============================================================
Symbols: BTCUSDT, ETHUSDT, SOLUSDT
...
WebSocket connected for BTCUSDT
WebSocket connected for ETHUSDT
WebSocket connected for SOLUSDT
All WebSocket connections initiated
Collecting data... (Press Ctrl+C to stop)
```

**Leave this running.** Minimize the window. Check it tomorrow.

---

## 2. Check Status (2 minutes from now)

Open a **NEW** terminal (keep collector running):

```bash
cd liquidation_collector
python monitor.py
```

**What you should see:**
```
Status: ✓ RUNNING
Last activity: 15 seconds ago

DATA COLLECTED TODAY:
  BTCUSDT   :     45 events (  0.06 MB)
  ETHUSDT   :     28 events (  0.04 MB)
  SOLUSDT   :     12 events (  0.02 MB)
```

If you see events → **Working perfectly!**

If you see 0 events → Normal during low volatility. Check again in 1 hour.

---

## 3. Daily Routine (5 minutes per day)

**Morning check:**
```bash
python monitor.py
```

Look for:
- ✓ Status: RUNNING
- ✓ Events collected today > 0
- ✓ No errors in logs

**That's it.** If all three are true, you're good.

---

## 4. What If Something Goes Wrong?

### Collector crashed
```bash
# Just restart it
python collector.py
```

Data is saved to disk immediately. No data loss.

### Not collecting data

**Check internet:**
```bash
ping fstream.binance.com
```

**Check logs:**
```bash
# Windows
type logs\collector_*.log

# Mac/Linux
tail -f logs/collector_*.log
```

**Still broken? Force restart:**
```bash
# Stop collector (Ctrl+C)
# Start again
python collector.py
```

---

## 5. Timeline to Usable Data

| Today | Start collecting |
| Week 1 | Verify daily (make sure it's running) |
| Month 1 | Check weekly (30 days collected) |
| Month 3 | **Ready to backtest** (90 days minimum) |
| Month 6 | Full validation (180 days ideal) |

---

## 6. Run 24/7 Without Thinking About It

### Windows: Task Scheduler

1. Open Task Scheduler
2. Create Basic Task → Name: "Liquidation Collector"
3. Trigger: "When computer starts"
4. Action: Start a program
   - Program: `python`
   - Arguments: `C:\Users\anton\MoneyGlich\moon-dev-ai-agents\liquidation_collector\collector.py`
   - Start in: `C:\Users\anton\MoneyGlich\moon-dev-ai-agents\liquidation_collector`
5. Settings: ✓ Restart if fails

Now it starts automatically on boot. Check `python monitor.py` once per week.

### VPS: Screen Session

```bash
# On VPS
screen -S liquidation
cd liquidation_collector
python3 collector.py

# Detach: Ctrl+A then D
# Reattach later: screen -r liquidation
```

---

## 7. Expected Results

### After 1 day:
- 2,000-20,000 total events
- 2-12 MB data
- data/BTCUSDT/2026-01-12.csv exists

### After 1 week:
- 14,000-140,000 total events
- 14-84 MB data
- 7 CSV files per symbol (21 total)

### After 1 month:
- 60,000-600,000 total events
- 60-360 MB data
- 30 CSV files per symbol (90 total)

### After 3 months (READY FOR BACKTESTING):
- 180,000-1,800,000 total events
- 180 MB - 1.1 GB data
- 90 CSV files per symbol (270 total)

---

## 8. Next Steps After Meeting Tomorrow

### If Moon Dev has 6+ months historical:
1. Download Moon Dev data
2. Keep this collector running (for live trading later)
3. Start Phase 0 immediately

### If Moon Dev doesn't have historical:
1. Keep this collector running
2. Wait 3 months minimum
3. Start Phase 0 in Month 3

**Either way: Keep this collector running starting today.**

---

## One-Line Commands (Copy-Paste)

**Start collector:**
```bash
cd C:\Users\anton\MoneyGlich\moon-dev-ai-agents\liquidation_collector && python collector.py
```

**Check status:**
```bash
cd C:\Users\anton\MoneyGlich\moon-dev-ai-agents\liquidation_collector && python monitor.py
```

**View data:**
```bash
cd C:\Users\anton\MoneyGlich\moon-dev-ai-agents\liquidation_collector\data\BTCUSDT && type 2026-01-12.csv
```

---

## Questions for Moon Dev Tomorrow

1. "Do you have 6+ months of Binance liquidation data (tick-level events)?"
2. "Can I download it in CSV format like this collector produces?"
3. "If not, when will you? I'm collecting it now and can share in 3-6 months."

Show him: `python monitor.py` output

---

## Troubleshooting

**No data after 1 hour:**
- Check if collector is running: Look at terminal
- Check logs: `type logs\collector_*.log`
- Liquidations happen during volatility. Check during US market hours.

**Errors in logs:**
- Network errors → Normal, auto-reconnects
- Validation errors → Normal, filters bad data
- Critical errors → Restart collector

**Disk full:**
- Check disk space: `dir data`
- Should be <1 GB after 3 months
- Delete old compressed files if needed

---

**Start collecting NOW. Check tomorrow morning. That's it.**
