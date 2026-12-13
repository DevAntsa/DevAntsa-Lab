"""
ALT7 NOVEL EDGES: Funding Slope ETH — every creative angle we can test.

New edges to try:
1. OI rising — new money entering longs (not just existing positions shifting)
2. OI acceleration — OI growth rate increasing
3. Multi-asset funding consensus — BTC+SOL funding also rising
4. Consecutive positive slope — require 2+ bars of slope>0 (momentum building)
5. Funding acceleration (2nd derivative) — slope INCREASING, not just positive
6. Volume spike at entry — high relative volume confirms conviction
7. Bullish candle structure — close > open at entry
8. SOL leading indicator — SOL already trending when ETH signal fires
9. BTC>50d SMA (best macro from prior sweep) combined with new edges
10. Compound: BTC macro + OI rising + consecutive slope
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
    if len(d)==0: return float('inf')
    ds=d.std()
    if ds==0: return float('inf')
    return (r.mean()/ds)*np.sqrt(2190)
def comp(ret,s,dd,wr):
    sv=s if s==s else 0; wv=wr if wr==wr else 0
    return (0.40*min(max(sv,0),3)/3+0.30*min(max(ret,0),200)/200+0.20*(1-min(abs(dd),50)/50)+0.10*min(max(wv,0),100)/100)*100


def load_everything():
    """Load ETH OHLCV + funding + OI + BTC/SOL funding + BTC price."""
    eth = pd.read_csv(os.path.join(DATA_DIR,'ETH-USD-4h.csv'))
    eth = eth.rename(columns={'datetime':'Date'})
    eth['Date']=pd.to_datetime(eth['Date']); eth=eth.set_index('Date')

    btc = pd.read_csv(os.path.join(DATA_DIR,'BTC-USD-4h.csv'))
    btc = btc.rename(columns={'datetime':'Date'})
    btc['Date']=pd.to_datetime(btc['Date']); btc=btc.set_index('Date')

    sol = pd.read_csv(os.path.join(DATA_DIR,'SOL-USD-4h.csv'))
    sol = sol.rename(columns={'datetime':'Date'})
    sol['Date']=pd.to_datetime(sol['Date']); sol=sol.set_index('Date')

    def load_fund(sym):
        f=pd.read_csv(os.path.join(ALT_DATA_DIR,f'funding_{sym}.csv'))
        f['timestamp']=pd.to_datetime(f['timestamp']).dt.tz_localize(None)
        return f.set_index('timestamp')[['fundingRate']].sort_index()

    eth_fund = load_fund('ETHUSDT')
    btc_fund = load_fund('BTCUSDT')
    sol_fund = load_fund('SOLUSDT')

    # OI
    oi = pd.read_csv(os.path.join(ALT_DATA_DIR,'oi_ETHUSDT.csv'))
    oi['timestamp']=pd.to_datetime(oi['timestamp']).dt.tz_localize(None)
    oi=oi.set_index('timestamp')[['openInterest']].sort_index()

    m = eth.copy()

    # Funding
    m['funding'] = eth_fund['fundingRate'].reindex(m.index,method='ffill').fillna(0)
    m['funding_slope'] = m['funding'].rolling(3).apply(
        lambda x: np.polyfit(range(len(x)),x,1)[0] if len(x)==3 else 0, raw=False)
    m['funding_slope_prev'] = m['funding_slope'].shift(1)
    m['funding_slope_prev2'] = m['funding_slope'].shift(2)

    # BTC/SOL funding
    m['btc_funding'] = btc_fund['fundingRate'].reindex(m.index,method='ffill').fillna(0)
    m['sol_funding'] = sol_fund['fundingRate'].reindex(m.index,method='ffill').fillna(0)
    m['btc_fund_slope'] = m['btc_funding'].rolling(3).apply(
        lambda x: np.polyfit(range(len(x)),x,1)[0] if len(x)==3 else 0, raw=False)
    m['sol_fund_slope'] = m['sol_funding'].rolling(3).apply(
        lambda x: np.polyfit(range(len(x)),x,1)[0] if len(x)==3 else 0, raw=False)

    # OI
    m['oi'] = oi['openInterest'].reindex(m.index,method='ffill')
    m['oi_pct_change'] = m['oi'].pct_change(6)  # OI change over 24h (6 bars)
    m['oi_rising'] = (m['oi_pct_change'] > 0.02).astype(float)  # >2% OI growth in 24h
    m['oi_accel'] = m['oi_pct_change'] - m['oi_pct_change'].shift(6)

    # BTC macro
    m['btc_close'] = btc['Close'].reindex(m.index,method='ffill')
    m['btc_sma50d'] = m['btc_close'].rolling(50*6).mean()
    m['btc_bull'] = (m['btc_close'] > m['btc_sma50d']).astype(float)

    # SOL leading
    m['sol_close'] = sol['Close'].reindex(m.index,method='ffill')
    m['sol_sma50'] = m['sol_close'].rolling(50).mean()
    m['sol_trending'] = (m['sol_close'] > m['sol_sma50']).astype(float)
    m['sol_mom_7d'] = m['sol_close'].pct_change(6*7)
    m['sol_mom_pos'] = (m['sol_mom_7d'] > 0).astype(float)

    # Volume
    m['vol_sma20'] = m['Volume'].rolling(20).mean()
    m['vol_spike'] = (m['Volume'] > m['vol_sma20'] * 1.5).astype(float)
    m['vol_above_avg'] = (m['Volume'] > m['vol_sma20']).astype(float)

    # Candle
    m['bullish_candle'] = (m['Close'] > m['Open']).astype(float)

    # Consecutive slope
    m['slope_consec2'] = ((m['funding_slope'] > 0) & (m['funding_slope_prev'] > 0)).astype(float)
    m['slope_consec3'] = ((m['funding_slope'] > 0) & (m['funding_slope_prev'] > 0) & (m['funding_slope_prev2'] > 0)).astype(float)

    # Funding acceleration
    m['funding_accel'] = m['funding_slope'] - m['funding_slope_prev']
    m['funding_accel_pos'] = (m['funding_accel'] > 0).astype(float)

    # Multi-asset consensus
    m['all_slopes_pos'] = ((m['funding_slope']>0) & (m['btc_fund_slope']>0) & (m['sol_fund_slope']>0)).astype(float)
    m['two_slopes_pos'] = (((m['funding_slope']>0).astype(int) + (m['btc_fund_slope']>0).astype(int) + (m['sol_fund_slope']>0).astype(int)) >= 2).astype(float)

    return m


class FundingSlopeNovel(Strategy):
    RISK_PCT=0.010; ATR_STOP_MULT=2.5; ATR_PERIOD=14; POS_CAP=0.7
    SMA_TREND=200; EMA_PERIOD=100; RSI_PERIOD=14; RSI_MIN=50
    BE_THRESHOLD_R=0.8; MAX_HOLD=20
    TRAIL_HIGH_R=4.0; TRAIL_HIGH_MULT=1.5; TRAIL_MID_R=2.0; TRAIL_MID_MULT=2.0; TRAIL_LOW_MULT=2.5
    USE_PARTIALS=True
    STAGE1_R=1.5;STAGE1_PORTION=0.20;STAGE2_R=2.5;STAGE2_PORTION=0.25;STAGE3_R=3.5;STAGE3_PORTION=0.35
    USE_FUNDING_EXIT=False
    # Edge mode (see list below)
    EDGE_MODE = 0

    def init(self):
        self.sma_trend=self.I(calc_sma,self.data.Close,self.SMA_TREND)
        self.ema=self.I(calc_ema,self.data.Close,self.EMA_PERIOD)
        self.atr=self.I(calc_atr,self.data.High,self.data.Low,self.data.Close,self.ATR_PERIOD)
        self.rsi=self.I(calc_rsi,self.data.Close,self.RSI_PERIOD)
        # All signals as indicators
        cols = ['funding','funding_slope','oi_rising','oi_pct_change','oi_accel',
                'btc_bull','sol_trending','sol_mom_pos','vol_spike','vol_above_avg',
                'bullish_candle','slope_consec2','slope_consec3','funding_accel_pos',
                'all_slopes_pos','two_slopes_pos','btc_fund_slope','sol_fund_slope']
        for c in cols:
            setattr(self, f'sig_{c}', self.I(lambda col=c: pd.Series(self.data.df[col].values)))
        self.entry_price=0;self.stop_price=0;self.trailing_stop=0
        self.bars_held=0;self.initial_risk=0;self.partial_stage=0

    def _get_sig(self, name):
        return getattr(self, f'sig_{name}')[-1]

    def next(self):
        if any(v!=v for v in [self.sma_trend[-1],self.ema[-1],self.atr[-1],self.rsi[-1]]):
            return
        price=self.data.Close[-1]; atr=self.atr[-1]
        if atr<=0: return
        funding=self._get_sig('funding'); slope=self._get_sig('funding_slope')

        if self.position:
            self.bars_held+=1
            r=(price-self.entry_price)/self.initial_risk if self.initial_risk>0 else 0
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
            nt=price-td
            if nt>self.trailing_stop: self.trailing_stop=nt
            es=max(self.stop_price,self.trailing_stop)
            ex=None
            if self.USE_FUNDING_EXIT and funding<0: ex="f"
            elif price<=es: ex="s"
            elif self.bars_held>=self.MAX_HOLD: ex="m"
            if ex:
                self.position.close();self.entry_price=0;self.stop_price=0
                self.trailing_stop=0;self.bars_held=0;self.initial_risk=0;self.partial_stage=0
        else:
            if price<=self.sma_trend[-1]: return
            if price<=self.ema[-1]: return
            if self.rsi[-1]<=self.RSI_MIN: return
            if slope!=slope or slope<=0: return

            mode=self.EDGE_MODE
            risk=self.RISK_PCT

            # EDGE GATES
            if mode==1 and self._get_sig('oi_rising')!=1.0: return  # OI rising >2% in 24h
            elif mode==2 and self._get_sig('slope_consec2')!=1.0: return  # 2 consecutive slope>0
            elif mode==3 and self._get_sig('slope_consec3')!=1.0: return  # 3 consecutive slope>0
            elif mode==4 and self._get_sig('funding_accel_pos')!=1.0: return  # slope increasing
            elif mode==5 and self._get_sig('all_slopes_pos')!=1.0: return  # ETH+BTC+SOL all positive
            elif mode==6 and self._get_sig('two_slopes_pos')!=1.0: return  # 2/3 assets positive
            elif mode==7 and self._get_sig('vol_above_avg')!=1.0: return  # volume > 20-bar avg
            elif mode==8 and self._get_sig('vol_spike')!=1.0: return  # volume > 1.5x avg
            elif mode==9 and self._get_sig('bullish_candle')!=1.0: return  # close > open
            elif mode==10 and self._get_sig('sol_mom_pos')!=1.0: return  # SOL 7d momentum positive
            elif mode==11 and self._get_sig('sol_trending')!=1.0: return  # SOL > SMA50
            elif mode==12 and self._get_sig('btc_bull')!=1.0: return  # BTC > 50d SMA
            # Compounds
            elif mode==20:  # BTC bull + OI rising
                if self._get_sig('btc_bull')!=1.0: return
                if self._get_sig('oi_rising')!=1.0: return
            elif mode==21:  # BTC bull + consecutive slope
                if self._get_sig('btc_bull')!=1.0: return
                if self._get_sig('slope_consec2')!=1.0: return
            elif mode==22:  # BTC bull + funding accel
                if self._get_sig('btc_bull')!=1.0: return
                if self._get_sig('funding_accel_pos')!=1.0: return
            elif mode==23:  # BTC bull + multi-asset consensus
                if self._get_sig('btc_bull')!=1.0: return
                if self._get_sig('two_slopes_pos')!=1.0: return
            elif mode==24:  # BTC bull + bullish candle
                if self._get_sig('btc_bull')!=1.0: return
                if self._get_sig('bullish_candle')!=1.0: return
            elif mode==25:  # BTC bull + SOL trending
                if self._get_sig('btc_bull')!=1.0: return
                if self._get_sig('sol_trending')!=1.0: return
            elif mode==26:  # Consecutive slope + bullish candle
                if self._get_sig('slope_consec2')!=1.0: return
                if self._get_sig('bullish_candle')!=1.0: return
            elif mode==27:  # Multi-asset + OI rising
                if self._get_sig('two_slopes_pos')!=1.0: return
                if self._get_sig('oi_rising')!=1.0: return
            elif mode==28:  # Triple: BTC bull + consec slope + bullish candle
                if self._get_sig('btc_bull')!=1.0: return
                if self._get_sig('slope_consec2')!=1.0: return
                if self._get_sig('bullish_candle')!=1.0: return
            elif mode==29:  # BTC bull + volume above avg
                if self._get_sig('btc_bull')!=1.0: return
                if self._get_sig('vol_above_avg')!=1.0: return
            # Risk scalers
            elif mode==30:  # 1.5x when OI rising, 0.7x when not
                risk = risk*(1.5 if self._get_sig('oi_rising')==1.0 else 0.7)
            elif mode==31:  # 1.3x when multi-asset consensus, 0.7x when not
                risk = risk*(1.3 if self._get_sig('two_slopes_pos')==1.0 else 0.7)
            elif mode==32:  # 1.4x when bullish candle, 0.6x when not
                risk = risk*(1.4 if self._get_sig('bullish_candle')==1.0 else 0.6)

            sd=self.ATR_STOP_MULT*atr
            if sd<=0: return
            sz=max(0.01,min(self.POS_CAP,risk/(sd/price)))
            if 0<sz<1:
                self.buy(size=sz);self.entry_price=price;self.stop_price=price-sd
                self.trailing_stop=price-self.TRAIL_LOW_MULT*atr;self.bars_held=0
                self.initial_risk=sd;self.partial_stage=0


def main():
    df = load_everything()
    n=len(df); split=int(n*0.7)
    train=df.iloc[:split]; test=df.iloc[split:]

    print("="*120)
    print("ALT7 NOVEL EDGES: Funding Slope ETH — every creative angle")
    print(f"Train: {train.index[0].date()} to {train.index[-1].date()} | Test: {test.index[0].date()} to {test.index[-1].date()}")
    print("="*120)

    edges = [
        (0,  'BASELINE (slope>0 partials trail)'),
        (1,  'OI rising >2% in 24h'),
        (2,  'Consecutive slope 2 bars'),
        (3,  'Consecutive slope 3 bars'),
        (4,  'Funding acceleration positive'),
        (5,  'All 3 asset slopes positive'),
        (6,  '2/3 asset slopes positive'),
        (7,  'Volume > 20-bar avg'),
        (8,  'Volume spike > 1.5x avg'),
        (9,  'Bullish candle (close>open)'),
        (10, 'SOL 7d momentum positive'),
        (11, 'SOL > SMA50 (trending)'),
        (12, 'BTC > 50d SMA (macro)'),
        (20, 'BTC bull + OI rising'),
        (21, 'BTC bull + consec slope 2'),
        (22, 'BTC bull + funding accel'),
        (23, 'BTC bull + 2/3 asset consensus'),
        (24, 'BTC bull + bullish candle'),
        (25, 'BTC bull + SOL trending'),
        (26, 'Consec slope + bullish candle'),
        (27, '2/3 consensus + OI rising'),
        (28, 'BTC bull + consec + bullish candle'),
        (29, 'BTC bull + vol above avg'),
        (30, 'Risk 1.5x/0.7x OI rising'),
        (31, 'Risk 1.3x/0.7x 2/3 consensus'),
        (32, 'Risk 1.4x/0.6x bullish candle'),
    ]

    print(f"\n  {'#':>3} {'Config':<42} {'S':>6} {'Sort':>6} {'Ret%':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5} {'Comp':>5} {'TrS':>6} {'TeS':>6} {'WF%':>5}")
    print(f"  {'-'*3} {'-'*42} {'-'*6} {'-'*6} {'-'*7} {'-'*7} {'-'*4} {'-'*5} {'-'*5} {'-'*6} {'-'*6} {'-'*5}")

    results = []
    for mode, name in edges:
        p = {'EDGE_MODE': mode}
        stats_all = {}
        for label, data_slice in [('full',df),('train',train),('test',test)]:
            bt=Backtest(data_slice,FundingSlopeNovel,cash=200_000,commission=0.0006,exclusive_orders=True,trade_on_close=True)
            st=bt.run(**p)
            eq=st['_equity_curve']['Equity']
            stats_all[label] = {
                'sharpe':st['Sharpe Ratio'],'ret':st['Return [%]'],'dd':st['Max. Drawdown [%]'],
                'trades':st['# Trades'],'wr':st['Win Rate [%]'],'sortino':calc_sortino(eq),
                'comp':comp(st['Return [%]'],st['Sharpe Ratio'],st['Max. Drawdown [%]'],st['Win Rate [%]']),
                'equity':eq
            }
        f=stats_all['full'];tr=stats_all['train'];te=stats_all['test']
        wf=(te['sharpe']/tr['sharpe']*100) if tr['sharpe']>0 else 0
        results.append((mode,name,f,tr,te,wf))

        flag = " ***" if f['comp']>43.7 and abs(f['dd'])<=10 and wf>100 else ""
        print(f"  {mode:>3} {name:<42} {f['sharpe']:>6.3f} {f['sortino']:>6.2f} {f['ret']:>7.1f} {f['dd']:>7.2f} {f['trades']:>4} {f['wr']:>5.1f} {f['comp']:>5.1f} {tr['sharpe']:>6.3f} {te['sharpe']:>6.3f} {wf:>5.0f}%{flag}")

    # Sort by composite and show top 5 with yearly
    results.sort(key=lambda x: x[2]['comp'], reverse=True)
    print(f"\n{'='*120}")
    print("TOP 5 BY COMPOSITE (with yearly P&L)")
    print("="*120)
    for mode,name,f,tr,te,wf in results[:5]:
        print(f"\n  #{mode} {name}: S={f['sharpe']:.3f}, Sort={f['sortino']:.2f}, Ret={f['ret']:+.1f}%, DD={f['dd']:.2f}%, Tr={f['trades']}, WR={f['wr']:.1f}%, Comp={f['comp']:.1f}, WF={wf:.0f}%")
        eq = f['equity']
        for year in range(2021,2027):
            yd=eq[eq.index.year==year]
            if len(yd)>=2:
                pnl=yd.iloc[-1]-yd.iloc[0]; pct=(yd.iloc[-1]/yd.iloc[0]-1)*100
                print(f"    {year}: ${pnl:+,.0f} ({pct:+.1f}%)")

    print(f"\n{'='*120}")
    print("DONE")


if __name__ == "__main__":
    main()
