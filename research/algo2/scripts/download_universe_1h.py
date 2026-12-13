"""Mirror Binance USDT-M perp monthly 1h klines + fundingRate for EVERY listed symbol (delisted included).
Stdlib only. Re-runnable (skips files already on disk). Hard cap on total bytes so it cannot fill the disk.
usage: python -I download_universe_1h.py <klines_out> <funding_out> [cap_gb]
"""
import urllib.request, re, os, sys, io, zipfile, threading
from concurrent.futures import ThreadPoolExecutor
KOUT, FOUT = sys.argv[1], sys.argv[2]
CAP = float(sys.argv[3]) * 1e9 if len(sys.argv) > 3 else 3e9
S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
WEB = "https://data.binance.vision/"
def listing(prefix, delim="/"):
    out, marker = [], ""
    while True:
        u = f"{S3}?delimiter={delim}&prefix={prefix}" + (f"&marker={marker}" if marker else "")
        x = urllib.request.urlopen(u, timeout=60).read().decode()
        out += re.findall(r"<Prefix>([^<]+)</Prefix>", x)[1:] if delim else []
        keys = re.findall(r"<Key>([^<]+)</Key>", x)
        out += keys
        if "<IsTruncated>true</IsTruncated>" not in x: break
        marker = (re.findall(r"<NextMarker>([^<]+)</NextMarker>", x) or keys[-1:])[0]
    return out
syms = sorted({p.rstrip("/").split("/")[-1] for p in listing("data/futures/um/monthly/klines/") if p.endswith("/")})
syms = [s for s in syms if s.endswith("USDT")]
print("symbols:", len(syms), flush=True)
total = [sum(os.path.getsize(os.path.join(d, f)) for d in (KOUT, FOUT) for f in os.listdir(d))]
lock = threading.Lock(); stats = {"new": 0, "skip": 0, "fail": 0}
def grab(key, out):
    path = os.path.join(out, os.path.basename(key))
    if os.path.exists(path):
        with lock: stats["skip"] += 1
        return
    with lock:
        if total[0] > CAP: return
    try:
        data = urllib.request.urlopen(WEB + key, timeout=120).read()
        if zipfile.ZipFile(io.BytesIO(data)).testzip() is not None: raise ValueError("bad zip")
        open(path, "wb").write(data)
        with lock: stats["new"] += 1; total[0] += len(data)
    except Exception as e:
        with lock: stats["fail"] += 1
        print("FAIL", key, repr(e)[:80], flush=True)
def per_symbol(s):
    for prefix, out in ((f"data/futures/um/monthly/klines/{s}/1h/", KOUT), (f"data/futures/um/monthly/fundingRate/{s}/", FOUT)):
        try: keys = [k for k in listing(prefix, "") if k.endswith(".zip")]
        except Exception as e: print("LISTFAIL", s, repr(e)[:80], flush=True); continue
        for k in keys: grab(k, out)
with ThreadPoolExecutor(8) as ex:
    for i, _ in enumerate(ex.map(per_symbol, syms), 1):
        if i % 50 == 0: print(f"{i}/{len(syms)} symbols  new={stats['new']} skip={stats['skip']} fail={stats['fail']}  {total[0]/1e9:.2f} GB", flush=True)
print(f"DONE new={stats['new']} skip={stats['skip']} fail={stats['fail']} total={total[0]/1e9:.2f} GB capped={total[0]>CAP}")
