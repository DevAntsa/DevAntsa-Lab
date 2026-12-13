"""Build 4h realized semivariance features from Binance perp 1-minute klines.
Per 4h bar (UTC grid, bar labelled by its OPEN time like the RBI 4h CSVs):
  rv   = sum r^2,  rs_pos = sum r^2 [r>0],  rs_neg = sum r^2 [r<0]   (r = 1-min log return)
  rsj  = (rs_pos - rs_neg) / rv        in [-1, 1]
  n    = number of 1-min returns in the bar,  tbf = taker-buy share of volume
usage: python -I build_semivar_4h.py <zip_dir> <out_dir>
"""
import sys, os, glob, zipfile, io
import numpy as np, pandas as pd
ZD, OUT = sys.argv[1], sys.argv[2]
COLS = ["open_time","open","high","low","close","volume","close_time","quote_volume","count","taker_buy_volume","taker_buy_quote_volume","ignore"]
for sym in ["BTCUSDT","ETHUSDT","SOLUSDT"]:
    parts = []
    for f in sorted(glob.glob(os.path.join(ZD, f"{sym}-1m-*.zip"))):
        with zipfile.ZipFile(f) as z:
            raw = z.read(z.namelist()[0])
        hdr = 0 if raw[:9] == b"open_time" else None
        d = pd.read_csv(io.BytesIO(raw), header=hdr, names=None if hdr == 0 else COLS, usecols=[0,4,5,9])
        d.columns = ["open_time","close","volume","tbv"]
        parts.append(d)
    d = pd.concat(parts).drop_duplicates("open_time").sort_values("open_time")
    d["ts"] = pd.to_datetime(d.open_time, unit="ms", utc=True)
    d = d.set_index("ts")
    r = np.log(d.close).diff()
    gap = d.index.to_series().diff().dt.total_seconds().fillna(60) > 60   # do not carry a return across a data gap
    r[gap] = np.nan
    g = pd.DataFrame({"r2": r**2, "pos": (r**2).where(r > 0, 0.0), "neg": (r**2).where(r < 0, 0.0),
                      "n": r.notna().astype(int), "vol": d.volume, "tbv": d.tbv})
    g.loc[r.isna(), ["r2","pos","neg"]] = 0.0
    b = g.resample("4h", label="left", closed="left").sum()
    out = pd.DataFrame({"rv": b.r2, "rs_pos": b.pos, "rs_neg": b.neg, "n": b.n})
    out["rsj"] = (out.rs_pos - out.rs_neg) / out.rv.replace(0, np.nan)
    out["tbf"] = b.tbv / b.vol.replace(0, np.nan)
    out.index = out.index.strftime("%Y-%m-%d %H:%M:%S"); out.index.name = "datetime"
    out.to_csv(os.path.join(OUT, f"{sym}_semivar_4h.csv"))
    full = (out.n >= 228).mean()
    print(f"{sym}: {len(out)} bars {out.index[0]} -> {out.index[-1]}  bars with >=95% minutes: {full:.1%}  rsj mean {out.rsj.mean():+.4f} sd {out.rsj.std():.4f}", flush=True)
