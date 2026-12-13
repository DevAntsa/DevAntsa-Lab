"""
ALT7 FINAL COMPOUND OPTIMIZATION
Best edges discovered:
- #32: Risk 1.4x/0.6x bullish candle (comp=50.8, WF=113%)
- #30: Risk 1.5x/0.7x OI rising (comp=48.2, WF=189%)
- #11: SOL > SMA50 gate (S=1.211, comp=48.6)
- #26: Consec slope + bullish candle (DD=-5.36%, WF=124%)
- #8: Volume spike (WR=67.2%, WF=126%)
- #12: BTC > 50d SMA (WF=144%)
- #22: BTC bull + funding accel (WF=134%)

Now compound them: stack risk scalers + gates + exit innovations.
"""
import pandas as pd
import numpy as np
import os
import warnings
warnings.filterwarnings("ignore")
from backtesting import Backtest, Strategy

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
ALT_DATA_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data'

def calc_sma(d,p): return pd.Series(d).rolling(p).mean()
def calc_ema(d,p): return pd.Series(d).ewm(span=p,adjust=False).mean()
def calc_atr(h,l,c,p=14):
    H,L,C=pd.Series(h),pd.Series(l),pd.Series(c)
    tr=pd.concat([H-L,(H-C.shift(1)).abs(),(L-C.shift(1)).abs()],axis=1).max(axis=1)
    return tr.rolling(p).mean()
def calc_rsi(c,p=14):
    C=pd.Series(c);d=C.diff()
    g=d.where(d>0,0).rolling(p).mean();lo=(-d.where(d<0,0)).rolling(p).mean()
    return 100-100/(1+g/lo.replace(0,1e-10))
def calc_sortino(eq):
    r=eq.pct_change().dropna()
    if len(r)<2: return float('nan')
    d=r[r<0]
    if len(d)==0 or d.std()==0: return float('inf')
    return (r.mean()/d.std())*np.sqrt(2190)
def cc(ret,s,dd,wr):
    sv=s if s==s else 0;wv=wr if wr==wr else 0
    return (0.40*min(max(sv,0),3)/3+0.30*min(max(ret,0),200)/200+0.20*(1-min(abs(dd),50)/50)+0.10*min(max(wv,0),100)/100)*100


def load_everything():
    eth=pd.read_csv(os.path.join(DATA_DIR,'ETH-USD-4h.csv'))
    eth=eth.rename(columns={'datetime':'Date'});eth['Date']=pd.to_datetime(eth['Date']);eth=eth.set_index('Date')
    btc=pd.read_csv(os.path.join(DATA_DIR,'BTC-USD-4h.csv'))
    btc=btc.rename(columns={'datetime':'Date'});btc['Date']=pd.to_datetime(btc['Date']);btc=btc.set_index('Date')
    sol=pd.read_csv(os.path.join(DATA_DIR,'SOL-USD-4h.csv'))
    sol=sol.rename(columns={'datetime':'Date'});sol['Date']=pd.to_datetime(sol['Date']);sol=sol.set_index('Date')
    def lf(sym):
        f=pd.read_csv(os.path.join(ALT_DATA_DIR,f'funding_{sym}.csv'))
        f['timestamp']=pd.to_datetime(f['timestamp']).dt.tz_localize(None)
        return f.set_index('timestamp')[['fundingRate']].sort_index()
    ef=lf('ETHUSDT')
    oi=pd.read_csv(os.path.join(ALT_DATA_DIR,'oi_ETHUSDT.csv'))
    oi['timestamp']=pd.to_datetime(oi['timestamp']).dt.tz_localize(None)
    oi=oi.set_index('timestamp')[['openInterest']].sort_index()
    m=eth.copy()
    m['funding']=ef['fundingRate'].reindex(m.index,method='ffill').fillna(0)
    m['funding_slope']=m['funding'].rolling(3).apply(lambda x:np.polyfit(range(len(x)),x,1)[0] if len(x)==3 else 0,raw=False)
    m['funding_slope_prev']=m['funding_slope'].shift(1)
    m['funding_accel']=(m['funding_slope']-m['funding_slope_prev'])
    m['funding_accel_pos']=(m['funding_accel']>0).astype(float)
    m['slope_consec2']=((m['funding_slope']>0)&(m['funding_slope_prev']>0)).astype(float)
    m['oi']=oi['openInterest'].reindex(m.index,method='ffill')
    m['oi_pct']=m['oi'].pct_change(6)
    m['oi_rising']=(m['oi_pct']>0.02).astype(float)
    m['btc_close']=btc['Close'].reindex(m.index,method='ffill')
    m['btc_sma50d']=m['btc_close'].rolling(50*6).mean()
    m['btc_bull']=(m['btc_close']>m['btc_sma50d']).astype(float)
    m['sol_close']=sol['Close'].reindex(m.index,method='ffill')
    m['sol_sma50']=m['sol_close'].rolling(50).mean()
    m['sol_trending']=(m['sol_close']>m['sol_sma50']).astype(float)
    m['vol_sma20']=m['Volume'].rolling(20).mean()
    m['vol_spike']=(m['Volume']>m['vol_sma20']*1.5).astype(float)
    m['vol_above']=(m['Volume']>m['vol_sma20']).astype(float)
    m['bullish_candle']=(m['Close']>m['Open']).astype(float)
    return m


class CompoundFinal(Strategy):
    RISK_PCT=0.010; ATR_STOP_MULT=2.5; ATR_PERIOD=14; POS_CAP=0.7
    SMA_TREND=200; EMA_PERIOD=100; RSI_PERIOD=14; RSI_MIN=50
    BE_THRESHOLD_R=0.8; MAX_HOLD=20
    TRAIL_HIGH_R=4.0;TRAIL_HIGH_MULT=1.5;TRAIL_MID_R=2.0;TRAIL_MID_MULT=2.0;TRAIL_LOW_MULT=2.5
    USE_PARTIALS=True
    STAGE1_R=1.5;STAGE1_PORTION=0.20;STAGE2_R=2.5;STAGE2_PORTION=0.25;STAGE3_R=3.5;STAGE3_PORTION=0.35
    # Gates (True/False)
    GATE_BTC_BULL=False
    GATE_SOL_TREND=False
    GATE_CONSEC2=False
    GATE_FUNDING_ACCEL=False
    GATE_VOL_ABOVE=False
    # Risk scalers (multipliers, 1.0 = disabled)
    CANDLE_UP=1.0; CANDLE_DOWN=1.0      # bullish/bearish candle
    OI_UP=1.0; OI_DOWN=1.0              # OI rising/not
    VOL_SPIKE_UP=1.0; VOL_SPIKE_DOWN=1.0  # vol spike/not

    def init(self):
        self.sma_trend=self.I(calc_sma,self.data.Close,self.SMA_TREND)
        self.ema=self.I(calc_ema,self.data.Close,self.EMA_PERIOD)
        self.atr=self.I(calc_atr,self.data.High,self.data.Low,self.data.Close,self.ATR_PERIOD)
        self.rsi=self.I(calc_rsi,self.data.Close,self.RSI_PERIOD)
        for c in ['funding','funding_slope','funding_accel_pos','slope_consec2',
                   'oi_rising','btc_bull','sol_trending','vol_spike','vol_above','bullish_candle']:
            setattr(self,f's_{c}',self.I(lambda col=c:pd.Series(self.data.df[col].values)))
        self.entry_price=0;self.stop_price=0;self.trailing_stop=0
        self.bars_held=0;self.initial_risk=0;self.partial_stage=0

    def _g(self,n): return getattr(self,f's_{n}')[-1]

    def next(self):
        if any(v!=v for v in [self.sma_trend[-1],self.ema[-1],self.atr[-1],self.rsi[-1]]):
            return
        p=self.data.Close[-1];atr=self.atr[-1]
        if atr<=0: return
        slope=self._g('funding_slope')
        if self.position:
            self.bars_held+=1
            r=(p-self.entry_price)/self.initial_risk if self.initial_risk>0 else 0
            if r>=self.BE_THRESHOLD_R and self.stop_price<self.entry_price:
                self.stop_price=self.entry_price
            if self.USE_PARTIALS:
                if self.partial_stage<1 and r>=self.STAGE1_R:
                    self.position.close(portion=self.STAGE1_PORTION);self.partial_stage=1
                elif self.partial_stage<2 and r>=self.STAGE2_R:
                    self.position.close(portion=self.STAGE2_PORTION);self.partial_stage=2
                elif self.partial_stage<3 and r>=self.STAGE3_R:
                    self.position.close(portion=self.STAGE3_PORTION);self.partial_stage=3
            if r>=self.TRAIL_HIGH_R: td=self.TRAIL_HIGH_MULT*atr
            elif r>=self.TRAIL_MID_R: td=self.TRAIL_MID_MULT*atr
            else: td=self.TRAIL_LOW_MULT*atr
            nt=p-td
            if nt>self.trailing_stop: self.trailing_stop=nt
            es=max(self.stop_price,self.trailing_stop)
            ex=None
            if p<=es: ex="s"
            elif self.bars_held>=self.MAX_HOLD: ex="m"
            if ex:
                self.position.close();self.entry_price=0;self.stop_price=0
                self.trailing_stop=0;self.bars_held=0;self.initial_risk=0;self.partial_stage=0
        else:
            if p<=self.sma_trend[-1]: return
            if p<=self.ema[-1]: return
            if self.rsi[-1]<=self.RSI_MIN: return
            if slope!=slope or slope<=0: return
            # GATES
            if self.GATE_BTC_BULL and self._g('btc_bull')!=1.0: return
            if self.GATE_SOL_TREND and self._g('sol_trending')!=1.0: return
            if self.GATE_CONSEC2 and self._g('slope_consec2')!=1.0: return
            if self.GATE_FUNDING_ACCEL and self._g('funding_accel_pos')!=1.0: return
            if self.GATE_VOL_ABOVE and self._g('vol_above')!=1.0: return
            # RISK SCALING
            risk=self.RISK_PCT
            if self._g('bullish_candle')==1.0: risk*=self.CANDLE_UP
            else: risk*=self.CANDLE_DOWN
            if self._g('oi_rising')==1.0: risk*=self.OI_UP
            else: risk*=self.OI_DOWN
            if self._g('vol_spike')==1.0: risk*=self.VOL_SPIKE_UP
            else: risk*=self.VOL_SPIKE_DOWN
            sd=self.ATR_STOP_MULT*atr
            if sd<=0: return
            sz=max(0.01,min(self.POS_CAP,risk/(sd/p)))
            if 0<sz<1:
                self.buy(size=sz);self.entry_price=p;self.stop_price=p-sd
                self.trailing_stop=p-self.TRAIL_LOW_MULT*atr;self.bars_held=0
                self.initial_risk=sd;self.partial_stage=0


def run_bt(data, params, cash=200_000):
    bt=Backtest(data,CompoundFinal,cash=cash,commission=0.0006,exclusive_orders=True,trade_on_close=True)
    st=bt.run(**params)
    eq=st['_equity_curve']['Equity']
    return {'sharpe':st['Sharpe Ratio'],'sortino':calc_sortino(eq),'ret':st['Return [%]'],
            'dd':st['Max. Drawdown [%]'],'trades':st['# Trades'],'wr':st['Win Rate [%]'],
            'comp':cc(st['Return [%]'],st['Sharpe Ratio'],st['Max. Drawdown [%]'],st['Win Rate [%]']),
            'equity':eq}


def main():
    df=load_everything()
    n=len(df);sp=int(n*0.7);train=df.iloc[:sp];test=df.iloc[sp:]
    print("="*125)
    print("ALT7 COMPOUND FINAL: Stack best gates + risk scalers")
    print(f"Train: {train.index[0].date()} to {train.index[-1].date()} | Test: {test.index[0].date()} to {test.index[-1].date()}")
    print("="*125)

    configs = [
        # Baseline
        ('BASELINE: slope+partials+trail', {}),

        # Single risk scalers
        ('Candle 1.4x/0.6x', {'CANDLE_UP':1.4,'CANDLE_DOWN':0.6}),
        ('OI 1.5x/0.7x', {'OI_UP':1.5,'OI_DOWN':0.7}),

        # Single gates
        ('SOL trending gate', {'GATE_SOL_TREND':True}),
        ('BTC bull gate', {'GATE_BTC_BULL':True}),

        # Gate + single scaler
        ('SOL trend + candle 1.4/0.6', {'GATE_SOL_TREND':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6}),
        ('BTC bull + candle 1.4/0.6', {'GATE_BTC_BULL':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6}),
        ('SOL trend + OI 1.5/0.7', {'GATE_SOL_TREND':True,'OI_UP':1.5,'OI_DOWN':0.7}),
        ('BTC bull + OI 1.5/0.7', {'GATE_BTC_BULL':True,'OI_UP':1.5,'OI_DOWN':0.7}),

        # Double risk scalers
        ('Candle 1.4/0.6 + OI 1.5/0.7', {'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'OI_UP':1.5,'OI_DOWN':0.7}),
        ('Candle 1.3/0.7 + OI 1.3/0.8', {'CANDLE_UP':1.3,'CANDLE_DOWN':0.7,'OI_UP':1.3,'OI_DOWN':0.8}),
        ('Candle 1.5/0.5 + OI 1.5/0.7', {'CANDLE_UP':1.5,'CANDLE_DOWN':0.5,'OI_UP':1.5,'OI_DOWN':0.7}),

        # Gate + double scalers
        ('SOL + candle 1.4/0.6 + OI 1.5/0.7', {'GATE_SOL_TREND':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'OI_UP':1.5,'OI_DOWN':0.7}),
        ('BTC + candle 1.4/0.6 + OI 1.5/0.7', {'GATE_BTC_BULL':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'OI_UP':1.5,'OI_DOWN':0.7}),
        ('SOL + BTC + candle 1.4/0.6', {'GATE_SOL_TREND':True,'GATE_BTC_BULL':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6}),

        # Triple scalers
        ('Candle 1.3/0.7 + OI 1.3/0.8 + Vol 1.2/0.9', {'CANDLE_UP':1.3,'CANDLE_DOWN':0.7,'OI_UP':1.3,'OI_DOWN':0.8,'VOL_SPIKE_UP':1.2,'VOL_SPIKE_DOWN':0.9}),

        # Gate + triple scalers
        ('SOL + candle 1.3/0.7 + OI 1.3/0.8 + Vol 1.2/0.9', {'GATE_SOL_TREND':True,'CANDLE_UP':1.3,'CANDLE_DOWN':0.7,'OI_UP':1.3,'OI_DOWN':0.8,'VOL_SPIKE_UP':1.2,'VOL_SPIKE_DOWN':0.9}),
        ('BTC + candle 1.3/0.7 + OI 1.3/0.8 + Vol 1.2/0.9', {'GATE_BTC_BULL':True,'CANDLE_UP':1.3,'CANDLE_DOWN':0.7,'OI_UP':1.3,'OI_DOWN':0.8,'VOL_SPIKE_UP':1.2,'VOL_SPIKE_DOWN':0.9}),

        # Consec slope gate variants
        ('Consec2 + candle 1.4/0.6', {'GATE_CONSEC2':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6}),
        ('Consec2 + candle 1.4/0.6 + OI 1.5/0.7', {'GATE_CONSEC2':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'OI_UP':1.5,'OI_DOWN':0.7}),

        # Funding accel gate variants
        ('Accel + candle 1.4/0.6', {'GATE_FUNDING_ACCEL':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6}),
        ('BTC + accel + candle 1.4/0.6', {'GATE_BTC_BULL':True,'GATE_FUNDING_ACCEL':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6}),

        # Risk level sweep on best compounds
        ('SOL+candle1.4/0.6 r=0.8%', {'GATE_SOL_TREND':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'RISK_PCT':0.008}),
        ('SOL+candle1.4/0.6 r=1.2%', {'GATE_SOL_TREND':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'RISK_PCT':0.012}),
        ('SOL+candle1.4/0.6 r=1.5%', {'GATE_SOL_TREND':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'RISK_PCT':0.015}),

        # Stop sweep on best
        ('SOL+candle1.4/0.6 stop=2.0', {'GATE_SOL_TREND':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'ATR_STOP_MULT':2.0}),
        ('SOL+candle1.4/0.6 stop=3.0', {'GATE_SOL_TREND':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'ATR_STOP_MULT':3.0}),

        # BE sweep
        ('SOL+candle1.4/0.6 BE=0.5', {'GATE_SOL_TREND':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'BE_THRESHOLD_R':0.5}),
        ('SOL+candle1.4/0.6 BE=1.5', {'GATE_SOL_TREND':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'BE_THRESHOLD_R':1.5}),

        # Max hold sweep
        ('SOL+candle1.4/0.6 hold=15', {'GATE_SOL_TREND':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'MAX_HOLD':15}),
        ('SOL+candle1.4/0.6 hold=25', {'GATE_SOL_TREND':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'MAX_HOLD':25}),
        ('SOL+candle1.4/0.6 hold=30', {'GATE_SOL_TREND':True,'CANDLE_UP':1.4,'CANDLE_DOWN':0.6,'MAX_HOLD':30}),
    ]

    print(f"\n  {'Config':<50} {'S':>6} {'Sort':>6} {'Ret%':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5} {'Comp':>5} {'TrS':>6} {'TeS':>6} {'WF%':>5}")
    print(f"  {'-'*50} {'-'*6} {'-'*6} {'-'*7} {'-'*7} {'-'*4} {'-'*5} {'-'*5} {'-'*6} {'-'*6} {'-'*5}")

    results = []
    for name, params in configs:
        f=run_bt(df,params);tr=run_bt(train,params);te=run_bt(test,params)
        wf=(te['sharpe']/tr['sharpe']*100) if tr['sharpe']>0 else 0
        results.append((name,params,f,tr,te,wf))
        flag=""
        if f['comp']>46.7 and abs(f['dd'])<=10 and wf>90: flag=" ***"
        print(f"  {name:<50} {f['sharpe']:>6.3f} {f['sortino']:>6.2f} {f['ret']:>7.1f} {f['dd']:>7.2f} {f['trades']:>4} {f['wr']:>5.1f} {f['comp']:>5.1f} {tr['sharpe']:>6.3f} {te['sharpe']:>6.3f} {wf:>5.0f}%{flag}")

    # Top 5 with yearly
    results.sort(key=lambda x: x[2]['comp'], reverse=True)
    print(f"\n{'='*125}")
    print("TOP 5 COMPOUND CONFIGS (with yearly P&L)")
    print("="*125)
    for name,params,f,tr,te,wf in results[:5]:
        print(f"\n  {name}")
        print(f"  S={f['sharpe']:.3f} Sort={f['sortino']:.2f} Ret={f['ret']:+.1f}% DD={f['dd']:.2f}% Tr={f['trades']} WR={f['wr']:.1f}% Comp={f['comp']:.1f}")
        print(f"  Train: S={tr['sharpe']:.3f} | Test: S={te['sharpe']:.3f} | WF={wf:.0f}%")
        eq=f['equity']
        for year in range(2021,2027):
            yd=eq[eq.index.year==year]
            if len(yd)>=2:
                pnl=yd.iloc[-1]-yd.iloc[0];pct=(yd.iloc[-1]/yd.iloc[0]-1)*100
                print(f"    {year}: ${pnl:+,.0f} ({pct:+.1f}%)")

    print(f"\n{'='*125}")
    print("DONE")

if __name__=="__main__":
    main()
