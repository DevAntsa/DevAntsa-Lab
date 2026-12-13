import sys, numpy as np, pandas as pd
T="/Users/user/trading/DevAntsa-Lab/DevAntsa_Lab/live_trading/data/portfolio_trades_v12_h085off.csv"
F="/Users/user/trading/rbi_data/semivar_4h/%s_semivar_4h.csv"
tr=pd.read_csv(T,parse_dates=["entry_time","exit_time"])
feat={}
for a in tr.asset.unique():
    f=pd.read_csv(F%a,parse_dates=["datetime"]).set_index("datetime"); f.index=f.index.tz_localize("UTC")
    for N in (6,18):
        m=f.rsj.rolling(N,min_periods=N).mean()
        f[f"A{N}"]=m
        f[f"q33L{N}"]=m.rolling(2190,min_periods=540).quantile(1/3); f[f"q67L{N}"]=m.rolling(2190,min_periods=540).quantile(2/3)
        f[f"q33S{N}"]=(-m).rolling(2190,min_periods=540).quantile(1/3); f[f"q67S{N}"]=(-m).rolling(2190,min_periods=540).quantile(2/3)
    feat[a]=f
def tag(row,N):
    f=feat[row.asset]; t=row.entry_time-pd.Timedelta(hours=4)
    if t not in f.index: return np.nan
    r=f.loc[t]; s=1 if row.direction=="LONG" else -1
    A=s*r[f"A{N}"]; lo=r[f"q33{'L' if s==1 else 'S'}{N}"]; hi=r[f"q67{'L' if s==1 else 'S'}{N}"]
    if np.isnan(A) or np.isnan(lo): return np.nan
    return "LOW" if A<lo else ("HIGH" if A>hi else "MID")
def mdd(x):
    c=x.cumsum(); return (c-c.cummax()).min()
def report(d,name,N):
    d=d.copy(); d["b"]=d.apply(lambda r:tag(r,N),axis=1); d=d.dropna(subset=["b"]).sort_values("exit_time")
    g=d.groupby("b").pnl_pct.agg(["count","mean","sum"]); hi=d[d.b=="HIGH"].pnl_pct; lo=d[d.b=="LOW"].pnl_pct
    diff=hi.mean()-lo.mean(); se=np.sqrt(hi.var()/len(hi)+lo.var()/len(lo)); t=diff/se
    print(f"\n=== {name}  RSJ{N}  n={len(d)} ===")
    print(g.round(3).to_string())
    print(f"HIGH-LOW mean = {diff:+.3f} pct/trade   t = {t:+.2f}")
    yrs=[]
    for y,gy in d.groupby(d.entry_time.dt.year):
        h=gy[gy.b=="HIGH"].pnl_pct; l=gy[gy.b=="LOW"].pnl_pct
        if len(h)>=3 and len(l)>=3: yrs.append((y,h.mean()-l.mean(),len(h),len(l)))
    print("by year (HIGH-LOW, nH, nL):"," ".join(f"{y}:{v:+.2f}({a},{b})" for y,v,a,b in yrs), f"| positive {sum(v>0 for _,v,_,_ in yrs)}/{len(yrs)}")
    base=d.pnl_pct; vl=d[d.b!="LOW"].pnl_pct; vh=d[d.b!="HIGH"].pnl_pct
    for nm,x in (("baseline",base),("veto LOW",vl),("veto HIGH (inverse)",vh)):
        print(f"  {nm:22s} trades {len(x):4d}  total {x.sum():+8.1f}  maxDD {mdd(x):+7.1f}  total/|DD| {x.sum()/abs(mdd(x)):.2f}")
TREND=["DonchianModern","EhlersInstantTrend","VolumeWeightedTSMOM"]; BEAR=["ExitMicroTune","BCDExitTune","PanicSweepOpt"]
report(tr[tr.strategy.isin(TREND)],"PRIMARY bull trend slots",6)
report(tr,"secondary all 10 slots",6)
report(tr[tr.strategy.isin(BEAR)],"secondary bear slots",6)
report(tr[tr.strategy.isin(TREND)],"robustness bull trend",18)
