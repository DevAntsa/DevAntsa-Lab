"""
One-time fetch of historical Fear & Greed index from alternative.me.
Caches to fng_history.csv for use by macro-scaler RBI strategies (B44 S3).
"""
import urllib.request
import json
import csv
import os
from datetime import datetime

OUT_PATH = os.path.join(os.path.dirname(__file__), 'fng_history.csv')
URL = 'https://api.alternative.me/fng/?limit=0&format=json'

def fetch():
    req = urllib.request.Request(URL, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode('utf-8'))
    rows = payload.get('data', [])
    print(f"Fetched {len(rows)} FNG rows from {URL}")
    parsed = []
    for r in rows:
        ts = int(r['timestamp'])
        dt = datetime.utcfromtimestamp(ts)
        parsed.append((dt.strftime('%Y-%m-%d'), int(r['value']), r.get('value_classification', '')))
    parsed.sort(key=lambda x: x[0])
    with open(OUT_PATH, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['date', 'fng', 'classification'])
        w.writerows(parsed)
    print(f"Wrote {len(parsed)} rows to {OUT_PATH}")
    print(f"Date range: {parsed[0][0]} to {parsed[-1][0]}")

if __name__ == '__main__':
    fetch()
