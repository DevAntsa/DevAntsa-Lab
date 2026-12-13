"""Turn the downloaded monthly 1h kline zips into the mirror layout the trend repo reads:
  <mirror>/parquet_1h/<SYMBOL>.parquet   (open_time ms, open, high, low, close, volume, quote_volume)
  <mirror>/data/futures/um/monthly/fundingRate/<SYMBOL>/*.zip   (hard links, no extra disk)
usage: python -I build_mirror.py <klines_zip_dir> <funding_zip_dir> <mirror_dir>
"""
import sys, os, glob, io, zipfile, collections
import pandas as pd
KZ, FZ, MIR = sys.argv[1:4]
COLS = ["open_time","open","high","low","close","volume","close_time","quote_volume","count","taker_buy_volume","taker_buy_quote_volume","ignore"]
pq = os.path.join(MIR, "parquet_1h"); os.makedirs(pq, exist_ok=True)
by = collections.defaultdict(list)
for f in sorted(glob.glob(os.path.join(KZ, "*.zip"))):
    by[os.path.basename(f).split("-1h-")[0]].append(f)
n = 0
for sym, files in by.items():
    parts = []
    for f in files:
        try:
            with zipfile.ZipFile(f) as z: raw = z.read(z.namelist()[0])
        except Exception: continue
        hdr = 0 if raw[:9] == b"open_time" else None
        d = pd.read_csv(io.BytesIO(raw), header=hdr, names=None if hdr == 0 else COLS)
        parts.append(d[["open_time","open","high","low","close","volume","quote_volume"]])
    if not parts: continue
    d = pd.concat(parts, ignore_index=True)
    d = d[pd.to_numeric(d.open_time, errors="coerce").notna()].astype({"open_time": "int64"})
    d = d.drop_duplicates("open_time").sort_values("open_time")
    d.to_parquet(os.path.join(pq, sym + ".parquet"), index=False); n += 1
print("parquet symbols:", n)
m = 0
for f in glob.glob(os.path.join(FZ, "*.zip")):
    sym = os.path.basename(f).split("-fundingRate-")[0]
    dd = os.path.join(MIR, "data", "futures", "um", "monthly", "fundingRate", sym); os.makedirs(dd, exist_ok=True)
    t = os.path.join(dd, os.path.basename(f))
    if not os.path.exists(t): os.link(f, t); m += 1
print("funding files linked:", m)
