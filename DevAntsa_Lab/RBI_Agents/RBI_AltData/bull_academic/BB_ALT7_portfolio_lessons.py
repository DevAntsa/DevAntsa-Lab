"""
ALT7 PORTFOLIO LESSONS: Apply proven patterns from every portfolio strategy.

FROM ELASTIC MULTI-SIGNAL:
1. Quality-scaled risk by funding slope MAGNITUDE (steeper slope = higher risk)
2. Multi-signal: add FundingMomentumLong crossover as 2nd signal at lower risk tier

FROM EHLERS IT:
3. Earlier partials (1.0/2.0/3.0R instead of 1.5/2.5/3.5R)
4. Delayed BE at 1.5R (more room for trades to develop)
5. Tighter trail (1.5/2.0/2.5 from Ehlers) — ALREADY using this

FROM SIDEWAYS CCI:
6. Time-decay trail (reduce trail mult by X% per bar) — good for short holds
7. BTC funding panic signal: BTC funding crashes negative → ETH entry (cross-asset)

All tested on top compound base: SOL gate + candle 1.3/0.7 + OI 1.3/0.8 + Vol 1.2/0.9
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
    ef=lf('ETHUSDT'); bf=lf('BTCUSDT')
    oi=pd.read_csv(os.path.join(ALT_DATA_DIR,'oi_ETHUSDT.csv'))
    oi['timestamp']=pd.to_datetime(oi['timestamp']).dt.tz_localize(None)
    oi=oi.set_index('timestamp')[['openInterest']].sort_index()

    m=eth.copy()
    m['funding']=ef['fundingRate'].reindex(m.index,method='ffill').fillna(0)
    m['funding_prev']=m['funding'].shift(1)
    m['funding_slope']=m['funding'].rolling(3).apply(lambda x:np.polyfit(range(len(x)),x,1)[0] if len(x)==3 else 0,raw=False)
    m['funding_slope_prev']=m['funding_slope'].shift(1)

    # Slope magnitude percentile (for quality-scaled risk)
    m['slope_abs']=m['funding_slope'].abs()
    m['slope_pctile']=m['slope_abs'].rolling(500).rank(pct=True)

    # BTC funding (for cross-asset panic signal)
    m['btc_funding']=bf['fundingRate'].reindex(m.index,method='ffill').fillna(0)
    m['btc_funding_prev']=m['btc_funding'].shift(1)
    m['btc_funding_prev2']=m['btc_funding'].shift(2)
    # BTC funding panic: drops below -0.01% from positive
    m['btc_fund_panic']=((m['btc_funding_prev2']>0)&(m['btc_funding']<-0.0001)).astype(float)
    # BTC funding recovery: was negative, now rising
    m['btc_fund_recovery']=((m['btc_funding_prev']<0)&(m['btc_funding']>m['btc_funding_prev'])).astype(float)

    # Funding crossover signal (for multi-signal)
    m['fund_crossover']=((m['funding_prev']<0)&(m['funding']>=0)).astype(float)

    # OI
    m['oi']=oi['openInterest'].reindex(m.index,method='ffill')
    m['oi_pct']=m['oi'].pct_change(6)
    m['oi_rising']=(m['oi_pct']>0.02).astype(float)

    # SOL/BTC
    m['sol_close']=sol['Close'].reindex(m.index,method='ffill')
    m['sol_sma50']=m['sol_close'].rolling(50).mean()
    m['sol_trending']=(m['sol_close']>m['sol_sma50']).astype(float)
    m['btc_close']=btc['Close'].reindex(m.index,method='ffill')

    # Candle/volume
    m['vol_sma20']=m['Volume'].rolling(20).mean()
    m['vol_spike']=(m['Volume']>m['vol_sma20']*1.5).astype(float)
    m['bullish_candle']=(m['Close']>m['Open']).astype(float)

    return m


class PortfolioLessons(Strategy):
    RISK_PCT=0.010; ATR_STOP_MULT=2.5; ATR_PERIOD=14; POS_CAP=0.7
    SMA_TREND=200; EMA_PERIOD=100; RSI_PERIOD=14; RSI_MIN=50
    BE_THRESHOLD_R=0.8; MAX_HOLD=20
    # Trail
    TRAIL_HIGH_R=4.0;TRAIL_HIGH_MULT=1.5;TRAIL_MID_R=2.0;TRAIL_MID_MULT=2.0;TRAIL_LOW_MULT=2.5
    # Time-decay trail: reduce trail mult by DECAY_PCT per bar (0=disabled)
    TRAIL_DECAY_PCT=0.0
    # Partials
    USE_PARTIALS=True
    STAGE1_R=1.5;STAGE1_PORTION=0.20;STAGE2_R=2.5;STAGE2_PORTION=0.25;STAGE3_R=3.5;STAGE3_PORTION=0.35
    # Loser cuts (disabled by default)
    DEEP_LOSER_BAR=99;DEEP_LOSER_R=-0.8;MOD_LOSER_BAR=99;MOD_LOSER_R=0.0
    # Gates
    GATE_SOL_TREND=True  # best gate from prior sweep
    # Risk scalers (best compound from prior sweep)
    CANDLE_UP=1.3;CANDLE_DOWN=0.7
    OI_UP=1.3;OI_DOWN=0.8
    VOL_UP=1.2;VOL_DOWN=0.9
    # Portfolio lesson modes:
    # 0 = best compound baseline (SOL+candle+OI+vol)
    # 1 = quality-scaled risk by slope magnitude
    # 2 = multi-signal: add funding crossover at 0.5x risk
    # 3 = earlier partials (Ehlers style: 1.0/2.0/3.0R)
    # 4 = delayed BE 1.5R (Ehlers style)
    # 5 = time-decay trail 1%/bar
    # 6 = time-decay trail 2%/bar
    # 7 = BTC funding panic as extra entry signal
    # 8 = BTC funding recovery as risk boost
    # 9 = DLB5 loser cuts
    # 10 = compound: earlier partials + delayed BE
    # 11 = compound: quality risk + earlier partials + delayed BE
    # 12 = compound: quality risk + BTC recovery boost
    # 13 = compound: earlier partials + DLB5
    # 14 = compound: quality risk + earlier partials + delayed BE + DLB5
    LESSON_MODE=0

    def init(self):
        self.sma_trend=self.I(calc_sma,self.data.Close,self.SMA_TREND)
        self.ema=self.I(calc_ema,self.data.Close,self.EMA_PERIOD)
        self.atr=self.I(calc_atr,self.data.High,self.data.Low,self.data.Close,self.ATR_PERIOD)
        self.rsi=self.I(calc_rsi,self.data.Close,self.RSI_PERIOD)
        for c in ['funding','funding_prev','funding_slope','slope_pctile',
                   'oi_rising','sol_trending','vol_spike','bullish_candle',
                   'fund_crossover','btc_fund_panic','btc_fund_recovery']:
            setattr(self,f's_{c}',self.I(lambda col=c:pd.Series(self.data.df[col].values)))
        self.entry_price=0;self.stop_price=0;self.trailing_stop=0
        self.bars_held=0;self.initial_risk=0;self.partial_stage=0;self.signal_type=0

    def _g(self,n): return getattr(self,f's_{n}')[-1]

    def next(self):
        if any(v!=v for v in [self.sma_trend[-1],self.ema[-1],self.atr[-1],self.rsi[-1]]):
            return
        p=self.data.Close[-1];atr=self.atr[-1]
        if atr<=0: return
        slope=self._g('funding_slope')
        mode=self.LESSON_MODE

        # Determine partial thresholds based on mode
        s1r=self.STAGE1_R;s2r=self.STAGE2_R;s3r=self.STAGE3_R
        be_r=self.BE_THRESHOLD_R
        dlb=self.DEEP_LOSER_BAR;dlr=self.DEEP_LOSER_R
        mlb=self.MOD_LOSER_BAR

        if mode in [3,10,11,13,14]: s1r=1.0;s2r=2.0;s3r=3.0  # earlier partials
        if mode in [4,10,11,14]: be_r=1.5  # delayed BE
        if mode in [9,13,14]: dlb=5;dlr=-0.5  # DLB5

        if self.position:
            self.bars_held+=1
            r=(p-self.entry_price)/self.initial_risk if self.initial_risk>0 else 0
            if r>=be_r and self.stop_price<self.entry_price:
                self.stop_price=self.entry_price
            if self.USE_PARTIALS:
                if self.partial_stage<1 and r>=s1r:
                    self.position.close(portion=self.STAGE1_PORTION);self.partial_stage=1
                elif self.partial_stage<2 and r>=s2r:
                    self.position.close(portion=self.STAGE2_PORTION);self.partial_stage=2
                elif self.partial_stage<3 and r>=s3r:
                    self.position.close(portion=self.STAGE3_PORTION);self.partial_stage=3

            # Trail with optional time-decay
            if r>=self.TRAIL_HIGH_R: td_mult=self.TRAIL_HIGH_MULT
            elif r>=self.TRAIL_MID_R: td_mult=self.TRAIL_MID_MULT
            else: td_mult=self.TRAIL_LOW_MULT

            decay = self.TRAIL_DECAY_PCT
            if mode in [5]: decay=0.01
            elif mode in [6]: decay=0.02
            if decay>0 and self.bars_held>1:
                td_mult = td_mult * (1.0 - decay * (self.bars_held-1))
                td_mult = max(td_mult, 0.5)  # floor at 0.5x ATR

            td=td_mult*atr
            nt=p-td
            if nt>self.trailing_stop: self.trailing_stop=nt
            es=max(self.stop_price,self.trailing_stop)
            ex=None
            if self.bars_held>=dlb and r<dlr: ex="dl"
            elif self.bars_held>=mlb and r<=self.MOD_LOSER_R: ex="ml"
            elif p<=es: ex="s"
            elif self.bars_held>=self.MAX_HOLD: ex="m"
            if ex:
                self.position.close();self.entry_price=0;self.stop_price=0
                self.trailing_stop=0;self.bars_held=0;self.initial_risk=0;self.partial_stage=0;self.signal_type=0
        else:
            if p<=self.sma_trend[-1]: return
            if p<=self.ema[-1]: return
            if self.rsi[-1]<=self.RSI_MIN: return

            # SOL gate
            if self.GATE_SOL_TREND and self._g('sol_trending')!=1.0: return

            entry_signal = False
            risk = self.RISK_PCT
            sig_type = 0

            # PRIMARY: funding slope > 0
            if slope==slope and slope>0:
                entry_signal = True
                sig_type = 1

                # Quality-scaled risk by slope magnitude
                if mode in [1,11,12,14]:
                    sp = self._g('slope_pctile')
                    if sp==sp:
                        if sp > 0.75: risk *= 1.3    # top quartile slope = high conviction
                        elif sp > 0.50: risk *= 1.0  # normal
                        else: risk *= 0.7             # weak slope = lower risk

            # SECONDARY: funding crossover (multi-signal from FundingMomentumLong)
            if mode in [2] and not entry_signal:
                if self._g('fund_crossover')==1.0:
                    entry_signal = True
                    risk = self.RISK_PCT * 0.5  # lower risk tier
                    sig_type = 2

            # EXTRA SIGNAL: BTC funding panic recovery
            if mode in [7] and not entry_signal:
                if self._g('btc_fund_panic')==1.0:
                    entry_signal = True
                    risk = self.RISK_PCT * 0.7
                    sig_type = 3

            # BTC recovery as risk BOOST (not separate entry)
            if mode in [8,12] and sig_type==1:
                if self._g('btc_fund_recovery')==1.0:
                    risk *= 1.3  # boost when BTC also recovering

            if not entry_signal: return

            # Apply compound risk scalers
            if self._g('bullish_candle')==1.0: risk*=self.CANDLE_UP
            else: risk*=self.CANDLE_DOWN
            if self._g('oi_rising')==1.0: risk*=self.OI_UP
            else: risk*=self.OI_DOWN
            if self._g('vol_spike')==1.0: risk*=self.VOL_UP
            else: risk*=self.VOL_DOWN

            sd=self.ATR_STOP_MULT*atr
            if sd<=0: return
            sz=max(0.01,min(self.POS_CAP,risk/(sd/p)))
            if 0<sz<1:
                self.buy(size=sz);self.entry_price=p;self.stop_price=p-sd
                self.trailing_stop=p-self.TRAIL_LOW_MULT*atr;self.bars_held=0
                self.initial_risk=sd;self.partial_stage=0;self.signal_type=sig_type


def run_bt(data,params,cash=200_000):
    bt=Backtest(data,PortfolioLessons,cash=cash,commission=0.0006,exclusive_orders=True,trade_on_close=True)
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
    print("ALT7 PORTFOLIO LESSONS: Edges from ElasticMulti, Ehlers IT, Sideways CCI, FundingMomentumLong")
    print(f"Base: SOL gate + candle 1.3/0.7 + OI 1.3/0.8 + Vol 1.2/0.9 (comp=55.6)")
    print(f"Train: {train.index[0].date()} to {train.index[-1].date()} | Test: {test.index[0].date()} to {test.index[-1].date()}")
    print("="*125)

    configs = [
        (0,  'BEST COMPOUND BASELINE'),
        (1,  'ELASTIC: Quality-scaled risk by slope magnitude'),
        (2,  'ELASTIC: Multi-signal + funding crossover 0.5x'),
        (3,  'EHLERS: Earlier partials 1.0/2.0/3.0R'),
        (4,  'EHLERS: Delayed BE 1.5R'),
        (5,  'CCI: Time-decay trail 1%/bar'),
        (6,  'CCI: Time-decay trail 2%/bar'),
        (7,  'CCI CROSS: BTC funding panic as entry'),
        (8,  'CCI CROSS: BTC funding recovery risk boost'),
        (9,  'BULL: DLB5 loser cuts'),
        (10, 'COMPOUND: earlier partials + delayed BE'),
        (11, 'COMPOUND: quality risk + earlier partials + delayed BE'),
        (12, 'COMPOUND: quality risk + BTC recovery boost'),
        (13, 'COMPOUND: earlier partials + DLB5'),
        (14, 'COMPOUND: quality + earlier partials + delayed BE + DLB5'),
    ]

    print(f"\n  {'#':>3} {'Config':<55} {'S':>6} {'Sort':>6} {'Ret%':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5} {'Comp':>5} {'TrS':>6} {'TeS':>6} {'WF%':>5}")
    print(f"  {'-'*3} {'-'*55} {'-'*6} {'-'*6} {'-'*7} {'-'*7} {'-'*4} {'-'*5} {'-'*5} {'-'*6} {'-'*6} {'-'*5}")

    results=[]
    for mode,name in configs:
        p={'LESSON_MODE':mode}
        f=run_bt(df,p);tr=run_bt(train,p);te=run_bt(test,p)
        wf=(te['sharpe']/tr['sharpe']*100) if tr['sharpe']>0 else 0
        results.append((mode,name,f,tr,te,wf))
        flag=""
        if f['comp']>55.6 and abs(f['dd'])<=10 and wf>90: flag=" ***"
        elif f['comp']>55.6 and abs(f['dd'])<=10: flag=" *"
        print(f"  {mode:>3} {name:<55} {f['sharpe']:>6.3f} {f['sortino']:>6.2f} {f['ret']:>7.1f} {f['dd']:>7.2f} {f['trades']:>4} {f['wr']:>5.1f} {f['comp']:>5.1f} {tr['sharpe']:>6.3f} {te['sharpe']:>6.3f} {wf:>5.0f}%{flag}")

    # Top 3 yearly
    results.sort(key=lambda x: x[2]['comp'], reverse=True)
    print(f"\n{'='*125}")
    print("TOP 3 WITH YEARLY P&L")
    print("="*125)
    for mode,name,f,tr,te,wf in results[:3]:
        print(f"\n  #{mode} {name}")
        print(f"  S={f['sharpe']:.3f} Sort={f['sortino']:.2f} Ret={f['ret']:+.1f}% DD={f['dd']:.2f}% Tr={f['trades']} WR={f['wr']:.1f}% Comp={f['comp']:.1f}")
        print(f"  Train: S={tr['sharpe']:.3f} Sort={tr['sortino']:.2f} | Test: S={te['sharpe']:.3f} Sort={te['sortino']:.2f} | WF={wf:.0f}%")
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
