#!/bin/bash
# devantsa-liq watchdog: restart the collector only if ALL THREE symbols' tape files for today are missing or stale > 2h
# (a real outage hits every stream; a quiet market can leave one symbol silent for 20-60 min).
D=/root/trading/DevAntsa_Lab/liquidation_collector/data
now=$(date +%s); today=$(date -u +%F); stale_all=1; detail=""
for a in BTCUSDT ETHUSDT SOLUSDT; do
  f=$D/$a/$today.csv
  if [ -f "$f" ]; then age=$(( now - $(stat -c %Y "$f") )); detail="$detail $a=${age}s"; [ $age -le 7200 ] && stale_all=0; else detail="$detail $a=missing"; fi
done
if [ $stale_all -eq 1 ]; then
  echo "$(date -u +'%F %T') STALE ALL:$detail -> restarting devantsa-liq" >> $D/../watchdog.log
  systemctl restart devantsa-liq
fi
