"""Run the public trend engine (external/crypto-trend-following) on our panel with overrides.
usage: python run_trend.py <label> key=value ...   e.g.  run_trend.py ext end=2026-10-31
Writes runs/trend_rep/ours/<label>_daily.csv
"""
import sys, os, json
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "external", "crypto-trend-following"))
from engine import Config, prepare_inputs, simulate, performance_summary, variant
PANEL = os.path.join(ROOT, "runs", "trend_rep", "data", "panel")
FIELDS = ("open", "close", "high", "low", "quote_volume", "hours", "funding")
def run(label, panels=None, **kw):
    panels = panels or {n: pd.read_parquet(os.path.join(PANEL, f"{n}.parquet")) for n in FIELDS if os.path.exists(os.path.join(PANEL, f"{n}.parquet"))}
    cfg = variant(Config(), **kw)
    inp = prepare_inputs(panels, cfg, speeds=cfg.speeds)
    res = simulate(opens=inp.opens, closes=inp.closes, signal=inp.signal, annual_vol=inp.annual_vol,
                   tradeable=inp.tradeable, funding=inp.funding, log_returns=inp.log_returns, config=cfg)
    out = os.path.join(ROOT, "runs", "trend_rep", "ours"); os.makedirs(out, exist_ok=True)
    res.daily.to_csv(os.path.join(out, f"{label}_daily.csv"))
    s = performance_summary(res.daily, label)
    return res.daily, s
if __name__ == "__main__":
    kw = {}
    for a in sys.argv[2:]:
        k, v = a.split("=", 1)
        try: v = json.loads(v)
        except Exception: pass
        kw[k] = v
    d, s = run(sys.argv[1], **kw)
    print(json.dumps({k: s[k] for k in ("sharpe_net", "total_return", "cagr", "max_drawdown") if k in s}, default=str))
