"""Public trend engine with a point-in-time top-N liquidity cut. usage: run_trend_topn.py N [N ...]"""
import sys, os, dataclasses, json
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "external", "crypto-trend-following"))
from engine import Config, prepare_inputs, simulate, performance_summary, variant
PANEL = os.path.join(ROOT, "runs", "trend_rep", "data", "panel")
panels = {n: pd.read_parquet(os.path.join(PANEL, f"{n}.parquet")) for n in ("open","close","high","low","quote_volume","hours","funding")}
cfg = variant(Config(), end="2026-10-31")
inp = prepare_inputs(panels, cfg, speeds=cfg.speeds)
qv = panels["quote_volume"]
med = qv.rolling(cfg.volume_lookback, min_periods=cfg.volume_lookback // 2).median().shift(1).reindex(inp.tradeable.index)[inp.tradeable.columns]
out = os.path.join(ROOT, "runs", "trend_rep", "ours"); os.makedirs(out, exist_ok=True)
for N in map(int, sys.argv[1:]):
    rank = med.where(inp.tradeable).rank(axis=1, ascending=False, method="first")
    tr = inp.tradeable & (rank <= N)
    i2 = dataclasses.replace(inp, tradeable=tr)
    res = simulate(opens=i2.opens, closes=i2.closes, signal=i2.signal, annual_vol=i2.annual_vol, tradeable=i2.tradeable,
                   funding=i2.funding, log_returns=i2.log_returns, config=cfg)
    res.daily.to_csv(os.path.join(out, f"top{N}_daily.csv"))
    s = performance_summary(res.daily, f"top{N}")
    print(N, json.dumps({k: round(float(s[k]), 3) for k in ("sharpe_net","total_return","max_drawdown") if k in s}), flush=True)
