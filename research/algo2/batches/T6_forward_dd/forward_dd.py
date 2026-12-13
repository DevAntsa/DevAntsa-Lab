"""Forward drawdown from the CURRENT state at nominal 0.40 vs 0.30 vs 0.22.
Model: per-trade account % from the full-history core trade log (scale 0.85, DD-Mod off), rescaled by
(nominal/0.85) x DD-Mod(dd), DD-Mod = max(0.10, 1-(dd/0.12)^2) vs starting equity. Kill at dd >= 10%.
Paths: bootstrap of whole calendar months of trades (block = 2 consecutive months), 20,000 paths.
"""
import numpy as np, pandas as pd, sys
T="/Users/user/trading/DevAntsa-Lab/DevAntsa_Lab/live_trading/data/portfolio_trades_v12_h085off.csv"
t=pd.read_csv(T,parse_dates=["entry_time","exit_time"]).sort_values("exit_time")
t["m"]=t.exit_time.dt.tz_localize(None).dt.to_period("M")
ddmod=lambda dd: max(0.10,1-(dd/0.12)**2)
def walk(rets,s,dd0,drag=1.0,kill=0.10):
    eq=1-dd0; worst=dd0; killed=False
    for r in rets:
        x=r/100*(s/0.85)*ddmod(max(0.0,1-eq))
        if x<0: x*=drag
        eq+=x                      # additive vs starting equity, as DD is measured vs start
        worst=max(worst,1-eq)
        if 1-eq>=kill: killed=True; break
    return 1-eq,worst,killed
# --- validation against the CB145 harness (10 core, from zero, 2026-04-06 on) ---
v=t[t.exit_time>="2026-04-06"]
print("VALIDATION vs CB145 harness (worst vs start: 0.22 -4.3, 0.30 -5.7, 0.40 -7.2)")
for s in (0.22,0.30,0.40):
    e,w,k=walk(v.pnl_pct.values,s,0.0); print(f"  model s={s:.2f}: end {-e*100:+.1f}%  worst {-w*100:+.1f}%")
# --- forecast: live book = core minus the two paused slots ---
live=t[~t.strategy.isin(["EhlersInstantTrend","VolumeWeightedTSMOM"])]
months=sorted(live.m.unique()); bym={m:g.pnl_pct.values for m,g in live.groupby("m")}
rng=np.random.default_rng(7)
def paths(pool,n_months,n=20000):
    out=[]
    for _ in range(n):
        seq=[]
        while len(seq)<n_months:
            i=rng.integers(len(pool)); seq+= [pool[i]] + ([pool[i+1]] if i+1<len(pool) else [])
        out.append(np.concatenate([bym.get(m,np.array([])) for m in seq[:n_months]]))
    return out
def run(label,pool,dd0,drag):
    print(f"\n{label}  start DD {dd0*100:.2f}%  loss drag x{drag}")
    print("  scale  horizon  P(kill)  P(back above -8%)  median end DD  5% worst end DD")
    for n_m,h in ((3,"3 mo"),(6,"6 mo")):
        P=paths(pool,n_m)
        for s in (0.22,0.30,0.40):
            res=[walk(p,s,dd0,drag) for p in P]
            end=np.array([r[0] for r in res]); kill=np.mean([r[2] for r in res])
            print(f"  {s:.2f}   {h}    {kill*100:5.1f}%     {np.mean(end<0.08)*100:5.1f}%          {-np.median(end)*100:+.2f}%        {-np.percentile(end,95)*100:+.2f}%")
dd0=float(sys.argv[1])
run("ALL HISTORY 2021-2026, 8 live core slots",months,dd0,1.0)
run("ALL HISTORY, losses x1.4 (non-core drag seen live)",months,dd0,1.4)
bad=[m for m in months if str(m)>="2026-01"]
run("2026 MONTHS ONLY (worst regime on record)",bad,dd0,1.0)
run("2026 MONTHS ONLY, losses x1.4",bad,dd0,1.4)
