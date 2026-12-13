"""
FULL SWEEP: ALT7 (Funding Slope ETH) + ALT8 (BTC Funding Rising gate on SOL)
Output: Sharpe, Max DD, Trades, WR, Sortino, Return%, Annual P&L, WF
"""
import pandas as pd
import numpy as np
import os
import warnings
warnings.filterwarnings("ignore")
from backtesting import Backtest, Strategy

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
ALT_DATA_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data'

# ============================================================
# Helpers
# ============================================================
def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()
def calc_ema(data, period):
    return pd.Series(data).ewm(span=period, adjust=False).mean()
def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()
def calc_rsi(close, period=14):
    c = pd.Series(close)
    delta = c.diff()
    gain = delta.where(delta > 0, 0.0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(period).mean()
    rs = gain / loss.replace(0, 1e-10)
    return 100.0 - (100.0 / (1.0 + rs))
def calc_stoch_k(high, low, close, period=14):
    h = pd.Series(high).rolling(period).max()
    l = pd.Series(low).rolling(period).min()
    c = pd.Series(close)
    return ((c - l) / (h - l).replace(0, 1e-10)) * 100
def calc_prev(data):
    return pd.Series(data).shift(1)
def calc_keltner_upper(close, high, low, ema_period=20, atr_period=14, mult=1.5):
    ema = pd.Series(close).ewm(span=ema_period, adjust=False).mean()
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period).mean()
    return ema + mult * atr

def compute_composite(ret, sharpe, dd, wr):
    sv = sharpe if sharpe == sharpe else 0
    wv = wr if wr == wr else 0
    return (0.40*min(max(sv,0),3)/3 + 0.30*min(max(ret,0),200)/200 + 0.20*(1-min(abs(dd),50)/50) + 0.10*min(max(wv,0),100)/100)*100

def calc_sortino(equity_curve):
    """Calculate Sortino ratio from equity curve."""
    returns = equity_curve.pct_change().dropna()
    if len(returns) < 2:
        return float('nan')
    mean_ret = returns.mean()
    downside = returns[returns < 0]
    if len(downside) == 0:
        return float('inf')
    downside_std = downside.std()
    if downside_std == 0:
        return float('inf')
    # Annualize: 4h bars, ~2190 bars/year
    return (mean_ret / downside_std) * np.sqrt(2190)

def get_yearly_pnl(equity_curve, cash=200_000):
    """Get yearly P&L from equity curve."""
    yearly = {}
    for year in range(2021, 2027):
        year_data = equity_curve[equity_curve.index.year == year]
        if len(year_data) < 2:
            continue
        start = year_data.iloc[0]
        end = year_data.iloc[-1]
        pnl = end - start
        pnl_pct = (end / start - 1) * 100
        yearly[year] = {'pnl': pnl, 'pnl_pct': pnl_pct}
    return yearly

def full_report(stats, cash=200_000):
    """Extract all metrics from backtest stats."""
    equity = stats['_equity_curve']['Equity']
    ret = stats['Return [%]']
    sharpe = stats['Sharpe Ratio']
    dd = stats['Max. Drawdown [%]']
    trades = stats['# Trades']
    wr = stats['Win Rate [%]']
    sortino = calc_sortino(equity)
    yearly = get_yearly_pnl(equity, cash)
    comp = compute_composite(ret, sharpe, dd, wr)
    return {
        'ret': ret, 'sharpe': sharpe, 'dd': dd, 'trades': trades,
        'wr': wr, 'sortino': sortino, 'comp': comp, 'yearly': yearly,
        'equity': equity
    }

def print_full_report(name, r, train_r=None, test_r=None):
    """Print comprehensive report."""
    print(f"\n  === {name} ===")
    print(f"  Sharpe:    {r['sharpe']:.4f}")
    print(f"  Sortino:   {r['sortino']:.4f}")
    print(f"  Return:    {r['ret']:+.2f}%")
    print(f"  Max DD:    {r['dd']:.2f}%")
    print(f"  Trades:    {r['trades']}")
    print(f"  Win Rate:  {r['wr']:.1f}%")
    print(f"  Composite: {r['comp']:.1f}")
    print(f"  Yearly P&L:")
    for year, data in sorted(r['yearly'].items()):
        print(f"    {year}: ${data['pnl']:+,.0f} ({data['pnl_pct']:+.1f}%)")
    if train_r and test_r:
        wf = (test_r['sharpe'] / train_r['sharpe'] * 100) if train_r['sharpe'] > 0 else 0
        print(f"  Walk-Forward:")
        print(f"    Train: S={train_r['sharpe']:.3f}, Ret={train_r['ret']:+.1f}%, DD={train_r['dd']:.2f}%, Trades={train_r['trades']}, WR={train_r['wr']:.1f}%, Sortino={train_r['sortino']:.2f}")
        print(f"    Test:  S={test_r['sharpe']:.3f}, Ret={test_r['ret']:+.1f}%, DD={test_r['dd']:.2f}%, Trades={test_r['trades']}, WR={test_r['wr']:.1f}%, Sortino={test_r['sortino']:.2f}")
        print(f"    WF Ratio: {wf:.0f}% {'ROBUST' if wf >= 70 else 'WEAK'}")


# ============================================================
# Data loaders
# ============================================================
def load_eth_funding_slope():
    ohlcv = pd.read_csv(os.path.join(DATA_DIR, 'ETH-USD-4h.csv'))
    ohlcv = ohlcv.rename(columns={'datetime': 'Date'})
    ohlcv['Date'] = pd.to_datetime(ohlcv['Date'])
    ohlcv = ohlcv.set_index('Date')
    funding = pd.read_csv(os.path.join(ALT_DATA_DIR, 'funding_ETHUSDT.csv'))
    funding['timestamp'] = pd.to_datetime(funding['timestamp']).dt.tz_localize(None)
    funding = funding.set_index('timestamp')[['fundingRate']].sort_index()
    m = ohlcv.copy()
    m['funding'] = funding['fundingRate'].reindex(m.index, method='ffill').fillna(0)
    m['funding_prev'] = m['funding'].shift(1)
    m['funding_slope'] = m['funding'].rolling(3).apply(
        lambda x: np.polyfit(range(len(x)), x, 1)[0] if len(x)==3 else 0, raw=False)
    return m

def load_sol_btc_funding():
    ohlcv = pd.read_csv(os.path.join(DATA_DIR, 'SOL-USD-4h.csv'))
    ohlcv = ohlcv.rename(columns={'datetime': 'Date'})
    ohlcv['Date'] = pd.to_datetime(ohlcv['Date'])
    ohlcv = ohlcv.set_index('Date')
    funding = pd.read_csv(os.path.join(ALT_DATA_DIR, 'funding_BTCUSDT.csv'))
    funding['timestamp'] = pd.to_datetime(funding['timestamp']).dt.tz_localize(None)
    funding = funding.set_index('timestamp')[['fundingRate']].sort_index()
    m = ohlcv.copy()
    m['funding'] = funding['fundingRate'].reindex(m.index, method='ffill').fillna(0)
    m['funding_prev'] = m['funding'].shift(1)
    return m


# ============================================================
# ALT7: Funding Slope ETH
# ============================================================
class FundingSlopeETH(Strategy):
    RISK_PCT = 0.010
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    SMA_TREND = 200
    EMA_PERIOD = 100
    RSI_PERIOD = 14
    RSI_MIN = 50
    BE_THRESHOLD_R = 0.8
    MAX_HOLD = 20
    DEEP_LOSER_BAR = 99
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 99
    MOD_LOSER_R = 0.0
    TRAIL_HIGH_R = 4.0
    TRAIL_HIGH_MULT = 1.5
    TRAIL_MID_R = 2.0
    TRAIL_MID_MULT = 2.0
    TRAIL_LOW_MULT = 2.5
    USE_PARTIALS = False
    STAGE1_R = 1.5; STAGE1_PORTION = 0.20
    STAGE2_R = 2.5; STAGE2_PORTION = 0.25
    STAGE3_R = 3.5; STAGE3_PORTION = 0.35
    USE_FUNDING_EXIT = True
    USE_SLOPE_EXIT = False
    SLOPE_THRESHOLD = 0.0

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.rsi = self.I(calc_rsi, self.data.Close, self.RSI_PERIOD)
        self.funding = self.I(lambda: pd.Series(self.data.df['funding'].values))
        self.funding_slope = self.I(lambda: pd.Series(self.data.df['funding_slope'].values))
        self.entry_price = 0.0; self.stop_price = 0.0; self.trailing_stop = 0.0
        self.bars_held = 0; self.initial_risk = 0.0; self.partial_stage = 0

    def next(self):
        if any(v!=v for v in [self.sma_trend[-1],self.ema[-1],self.atr[-1],self.rsi[-1]]):
            return
        price = self.data.Close[-1]; atr = self.atr[-1]
        if atr <= 0: return
        funding = self.funding[-1]; slope = self.funding_slope[-1]
        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price)/self.initial_risk if self.initial_risk > 0 else 0
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            if self.USE_PARTIALS:
                if self.partial_stage<1 and r_mult>=self.STAGE1_R:
                    self.position.close(portion=self.STAGE1_PORTION); self.partial_stage=1
                elif self.partial_stage<2 and r_mult>=self.STAGE2_R:
                    self.position.close(portion=self.STAGE2_PORTION); self.partial_stage=2
                elif self.partial_stage<3 and r_mult>=self.STAGE3_R:
                    self.position.close(portion=self.STAGE3_PORTION); self.partial_stage=3
            if r_mult>=self.TRAIL_HIGH_R: td=self.TRAIL_HIGH_MULT*atr
            elif r_mult>=self.TRAIL_MID_R: td=self.TRAIL_MID_MULT*atr
            else: td=self.TRAIL_LOW_MULT*atr
            nt=price-td
            if nt>self.trailing_stop: self.trailing_stop=nt
            es=max(self.stop_price,self.trailing_stop)
            ex=None
            if self.USE_FUNDING_EXIT and funding<0: ex="fund"
            elif self.USE_SLOPE_EXIT and slope==slope and slope<0: ex="slope"
            elif self.bars_held>=self.DEEP_LOSER_BAR and r_mult<self.DEEP_LOSER_R: ex="dl"
            elif self.bars_held>=self.MOD_LOSER_BAR and r_mult<=self.MOD_LOSER_R: ex="ml"
            elif price<=es: ex="stop"
            elif self.bars_held>=self.MAX_HOLD: ex="mh"
            if ex:
                self.position.close(); self.entry_price=0; self.stop_price=0
                self.trailing_stop=0; self.bars_held=0; self.initial_risk=0; self.partial_stage=0
        else:
            if price<=self.sma_trend[-1]: return
            if price<=self.ema[-1]: return
            if self.rsi[-1]<=self.RSI_MIN: return
            if slope!=slope or slope<=self.SLOPE_THRESHOLD: return
            sd=self.ATR_STOP_MULT*atr
            if sd<=0: return
            sz=max(0.01,min(self.POS_CAP,self.RISK_PCT/(sd/price)))
            if 0<sz<1:
                self.buy(size=sz); self.entry_price=price; self.stop_price=price-sd
                self.trailing_stop=price-self.TRAIL_LOW_MULT*atr; self.bars_held=0
                self.initial_risk=sd; self.partial_stage=0


# ============================================================
# ALT8: ElasticMultiSignal SOL + BTC Funding Rising Gate
# ============================================================
class ElasticMultiSignalBTCFundGate(Strategy):
    SMA_TREND=200; SMA_FAST=50; ATR_STOP_MULT=2.5; ATR_PERIOD=14; POS_CAP=0.7
    MAX_HOLD=200; BE_THRESHOLD_R=1.0
    DEEP_LOSER_BAR=8; DEEP_LOSER_R=-0.8; MOD_LOSER_BAR=20; MOD_LOSER_R=0.0
    TRAIL_HIGH_R=4.0; TRAIL_HIGH_MULT=2.0; TRAIL_MID_R=2.0; TRAIL_MID_MULT=2.5; TRAIL_LOW_MULT=3.0
    STAGE1_R=1.5; STAGE1_PORTION=0.20; STAGE2_R=2.5; STAGE2_PORTION=0.25; STAGE3_R=3.5; STAGE3_PORTION=0.35
    EMA_PERIOD=25
    ELASTIC_RISK=0.019; ELASTIC_RISK_HIGH=0.020; ELASTIC_RISK_LOW=0.013
    QUALITY_HIGH=1.0; QUALITY_LOW=0.5
    STOCH_PERIOD=14; STOCH_OVERSOLD=30; STOCH_RECLAIM=40; STOCH_RISK=0.013
    KELTNER_EMA=20; KELTNER_MULT=1.5; KELTNER_RISK=0.012
    # Funding gate modes: 0=none, 1=fund>=0, 2=fund rising, 3=block deep neg, 4=risk scaler
    FUNDING_MODE = 2
    RISK_SCALE_UP = 1.2; RISK_SCALE_DOWN = 0.8

    def init(self):
        self.sma_trend=self.I(calc_sma,self.data.Close,self.SMA_TREND)
        self.sma_fast=self.I(calc_sma,self.data.Close,self.SMA_FAST)
        self.ema=self.I(calc_ema,self.data.Close,self.EMA_PERIOD)
        self.atr=self.I(calc_atr,self.data.High,self.data.Low,self.data.Close,self.ATR_PERIOD)
        self.prev_low=self.I(calc_prev,self.data.Low)
        self.prev_close=self.I(calc_prev,self.data.Close)
        self.stoch_k=self.I(calc_stoch_k,self.data.High,self.data.Low,self.data.Close,self.STOCH_PERIOD)
        self.prev_stoch=self.I(calc_prev,self.stoch_k)
        self.keltner_upper=self.I(calc_keltner_upper,self.data.Close,self.data.High,self.data.Low,self.KELTNER_EMA,self.ATR_PERIOD,self.KELTNER_MULT)
        self.prev_keltner=self.I(calc_prev,self.keltner_upper)
        self.funding=self.I(lambda:pd.Series(self.data.df['funding'].values))
        self.funding_prev=self.I(lambda:pd.Series(self.data.df['funding_prev'].values))
        self.entry_price=0;self.stop_price=0;self.trailing_stop=0
        self.bars_held=0;self.initial_risk=0;self.partial_stage=0

    def next(self):
        if any(v!=v for v in [self.sma_trend[-1],self.sma_fast[-1],self.ema[-1],self.atr[-1],
                               self.prev_low[-1],self.prev_close[-1],self.stoch_k[-1],
                               self.prev_stoch[-1],self.keltner_upper[-1],self.prev_keltner[-1]]):
            return
        price=self.data.Close[-1]; atr=self.atr[-1]
        if atr<=0: return
        funding=self.funding[-1]; funding_prev=self.funding_prev[-1]
        if self.position:
            self.bars_held+=1
            r_mult=(price-self.entry_price)/self.initial_risk if self.initial_risk>0 else 0
            if r_mult>=self.BE_THRESHOLD_R and self.stop_price<self.entry_price:
                self.stop_price=self.entry_price
            if self.partial_stage<1 and r_mult>=self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION);self.partial_stage=1
            elif self.partial_stage<2 and r_mult>=self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION);self.partial_stage=2
            elif self.partial_stage<3 and r_mult>=self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION);self.partial_stage=3
            if r_mult>=self.TRAIL_HIGH_R: td=self.TRAIL_HIGH_MULT*atr
            elif r_mult>=self.TRAIL_MID_R: td=self.TRAIL_MID_MULT*atr
            else: td=self.TRAIL_LOW_MULT*atr
            nt=price-td
            if nt>self.trailing_stop: self.trailing_stop=nt
            es=max(self.stop_price,self.trailing_stop)
            ex=None
            if self.bars_held>=self.DEEP_LOSER_BAR and r_mult<self.DEEP_LOSER_R: ex="dl"
            elif self.bars_held>=self.MOD_LOSER_BAR and r_mult<=self.MOD_LOSER_R: ex="ml"
            elif price<=es: ex="stop"
            elif self.bars_held>=self.MAX_HOLD: ex="mh"
            if ex:
                self.position.close();self.entry_price=0;self.stop_price=0
                self.trailing_stop=0;self.bars_held=0;self.initial_risk=0;self.partial_stage=0
        else:
            if price<=self.sma_trend[-1]: return
            if self.sma_fast[-1]<=self.sma_trend[-1]: return
            mode=self.FUNDING_MODE
            if mode==1 and funding<0: return
            elif mode==2 and not(funding>funding_prev): return
            elif mode==3 and funding<-0.0001: return
            risk_pct=None
            if self.prev_low[-1]<self.ema[-1] and price>self.prev_close[-1] and price>self.ema[-1]:
                dd=(self.ema[-1]-self.prev_low[-1])/atr
                if dd>=self.QUALITY_HIGH: risk_pct=self.ELASTIC_RISK_HIGH
                elif dd>=self.QUALITY_LOW: risk_pct=self.ELASTIC_RISK
                else: risk_pct=self.ELASTIC_RISK_LOW
            if risk_pct is None and self.prev_stoch[-1]<self.STOCH_OVERSOLD and self.stoch_k[-1]>self.STOCH_RECLAIM:
                risk_pct=self.STOCH_RISK
            if risk_pct is None and self.prev_close[-1]<=self.prev_keltner[-1] and price>self.keltner_upper[-1]:
                risk_pct=self.KELTNER_RISK
            if risk_pct is not None:
                if mode==4:
                    risk_pct=risk_pct*(self.RISK_SCALE_UP if funding>=0 else self.RISK_SCALE_DOWN)
                sd=self.ATR_STOP_MULT*atr
                if sd<=0: return
                sz=max(0.01,min(self.POS_CAP,risk_pct/(sd/price)))
                if 0<sz<1:
                    self.buy(size=sz);self.entry_price=price;self.stop_price=price-sd
                    self.trailing_stop=price-self.TRAIL_LOW_MULT*atr;self.bars_held=0
                    self.initial_risk=sd;self.partial_stage=0


def run_single(df, strat_cls, params, cash=200_000, comm=0.0006):
    bt = Backtest(df, strat_cls, cash=cash, commission=comm, exclusive_orders=True, trade_on_close=True)
    stats = bt.run(**params)
    return full_report(stats, cash)


def main():
    # ================================================================
    # ALT7: Funding Slope ETH — Full sweep
    # ================================================================
    print("=" * 110)
    print("ALT7: FUNDING SLOPE ETH — COMPREHENSIVE SWEEP")
    print("=" * 110)

    df_eth = load_eth_funding_slope()
    n = len(df_eth)
    split = int(n * 0.7)
    train_eth = df_eth.iloc[:split]
    test_eth = df_eth.iloc[split:]

    alt7_configs = [
        ('BASELINE: slope>0 r=1.5% fund_exit', {'RISK_PCT':0.015, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% fund_exit', {'RISK_PCT':0.010, 'USE_FUNDING_EXIT':True}),
        ('r=0.8% fund_exit', {'RISK_PCT':0.008, 'USE_FUNDING_EXIT':True}),
        ('r=0.6% fund_exit', {'RISK_PCT':0.006, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% trail_only', {'RISK_PCT':0.010, 'USE_FUNDING_EXIT':False}),
        ('r=0.8% trail_only', {'RISK_PCT':0.008, 'USE_FUNDING_EXIT':False}),
        ('r=1.0% +partials fund_exit', {'RISK_PCT':0.010, 'USE_PARTIALS':True, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% +partials trail_only', {'RISK_PCT':0.010, 'USE_PARTIALS':True, 'USE_FUNDING_EXIT':False}),
        ('r=0.8% +partials trail_only', {'RISK_PCT':0.008, 'USE_PARTIALS':True, 'USE_FUNDING_EXIT':False}),
        ('r=1.0% +DLB5 fund_exit', {'RISK_PCT':0.010, 'DEEP_LOSER_BAR':5, 'DEEP_LOSER_R':-0.5, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% +DLB8 MLB15 fund_exit', {'RISK_PCT':0.010, 'DEEP_LOSER_BAR':8, 'DEEP_LOSER_R':-0.8, 'MOD_LOSER_BAR':15, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% stop=2.0 fund_exit', {'RISK_PCT':0.010, 'ATR_STOP_MULT':2.0, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% stop=3.0 fund_exit', {'RISK_PCT':0.010, 'ATR_STOP_MULT':3.0, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% BE=0.5 fund_exit', {'RISK_PCT':0.010, 'BE_THRESHOLD_R':0.5, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% BE=1.5 fund_exit', {'RISK_PCT':0.010, 'BE_THRESHOLD_R':1.5, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% hold=15 fund_exit', {'RISK_PCT':0.010, 'MAX_HOLD':15, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% hold=25 fund_exit', {'RISK_PCT':0.010, 'MAX_HOLD':25, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% slope_exit', {'RISK_PCT':0.010, 'USE_FUNDING_EXIT':False, 'USE_SLOPE_EXIT':True}),
        ('r=1.0% both_exits', {'RISK_PCT':0.010, 'USE_FUNDING_EXIT':True, 'USE_SLOPE_EXIT':True}),
        # Compound configs
        ('r=1.0% stop2.0 partials fund_exit', {'RISK_PCT':0.010, 'ATR_STOP_MULT':2.0, 'USE_PARTIALS':True, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% DLB5 partials fund_exit', {'RISK_PCT':0.010, 'DEEP_LOSER_BAR':5, 'DEEP_LOSER_R':-0.5, 'USE_PARTIALS':True, 'USE_FUNDING_EXIT':True}),
        ('r=0.8% DLB5 partials fund_exit', {'RISK_PCT':0.008, 'DEEP_LOSER_BAR':5, 'DEEP_LOSER_R':-0.5, 'USE_PARTIALS':True, 'USE_FUNDING_EXIT':True}),
        ('r=1.0% DLB5 partials trail_only', {'RISK_PCT':0.010, 'DEEP_LOSER_BAR':5, 'DEEP_LOSER_R':-0.5, 'USE_PARTIALS':True, 'USE_FUNDING_EXIT':False}),
        ('r=1.0% BE1.5 partials trail_only', {'RISK_PCT':0.010, 'BE_THRESHOLD_R':1.5, 'USE_PARTIALS':True, 'USE_FUNDING_EXIT':False}),
        ('r=1.0% BE1.5 DLB5 partials trail', {'RISK_PCT':0.010, 'BE_THRESHOLD_R':1.5, 'DEEP_LOSER_BAR':5, 'DEEP_LOSER_R':-0.5, 'USE_PARTIALS':True, 'USE_FUNDING_EXIT':False}),
    ]

    print(f"\n  {'Config':<42} {'S':>6} {'Sort':>6} {'Ret%':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5} {'Comp':>5} {'TrS':>6} {'TeS':>6} {'WF%':>5}")
    print(f"  {'-'*42} {'-'*6} {'-'*6} {'-'*7} {'-'*7} {'-'*4} {'-'*5} {'-'*5} {'-'*6} {'-'*6} {'-'*5}")

    best_comp = 0; best_name = ""; best_params = {}

    for name, params in alt7_configs:
        r = run_single(df_eth, FundingSlopeETH, params)
        tr = run_single(train_eth, FundingSlopeETH, params)
        te = run_single(test_eth, FundingSlopeETH, params)
        wf = (te['sharpe']/tr['sharpe']*100) if tr['sharpe']>0 else 0

        flag = ""
        if r['comp'] > best_comp and abs(r['dd']) <= 10:
            best_comp = r['comp']; best_name = name; best_params = params
            flag = " ***"

        print(f"  {name:<42} {r['sharpe']:>6.3f} {r['sortino']:>6.2f} {r['ret']:>7.1f} {r['dd']:>7.2f} {r['trades']:>4} {r['wr']:>5.1f} {r['comp']:>5.1f} {tr['sharpe']:>6.3f} {te['sharpe']:>6.3f} {wf:>5.0f}%{flag}")

    # Full report on best
    if best_name:
        print(f"\n  BEST CFT-VIABLE: {best_name}")
        r = run_single(df_eth, FundingSlopeETH, best_params)
        tr = run_single(train_eth, FundingSlopeETH, best_params)
        te = run_single(test_eth, FundingSlopeETH, best_params)
        print_full_report(f"ALT7 BEST: {best_name}", r, tr, te)

    # ================================================================
    # ALT8: BTC Funding Rising Gate on SOL ElasticMultiSignal
    # ================================================================
    print(f"\n\n{'='*110}")
    print("ALT8: BTC FUNDING RISING GATE ON SOL ELASTICMULTISIGNAL — COMPREHENSIVE SWEEP")
    print("=" * 110)

    df_sol = load_sol_btc_funding()
    n2 = len(df_sol)
    split2 = int(n2 * 0.7)
    train_sol = df_sol.iloc[:split2]
    test_sol = df_sol.iloc[split2:]

    alt8_configs = [
        ('BASELINE: no gate', {'FUNDING_MODE': 0}),
        ('Require BTC funding >= 0', {'FUNDING_MODE': 1}),
        ('Require BTC funding rising', {'FUNDING_MODE': 2}),
        ('Block BTC deep neg (<-0.01%)', {'FUNDING_MODE': 3}),
        ('Risk scaler 1.2x/0.8x', {'FUNDING_MODE': 4}),
        ('Risk scaler 1.3x/0.7x', {'FUNDING_MODE': 4, 'RISK_SCALE_UP': 1.3, 'RISK_SCALE_DOWN': 0.7}),
        ('Risk scaler 1.15x/0.85x', {'FUNDING_MODE': 4, 'RISK_SCALE_UP': 1.15, 'RISK_SCALE_DOWN': 0.85}),
        ('Risk scaler 1.5x/0.5x', {'FUNDING_MODE': 4, 'RISK_SCALE_UP': 1.5, 'RISK_SCALE_DOWN': 0.5}),
    ]

    print(f"\n  {'Config':<42} {'S':>6} {'Sort':>6} {'Ret%':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5} {'Comp':>5} {'TrS':>6} {'TeS':>6} {'WF%':>5}")
    print(f"  {'-'*42} {'-'*6} {'-'*6} {'-'*7} {'-'*7} {'-'*4} {'-'*5} {'-'*5} {'-'*6} {'-'*6} {'-'*5}")

    best8_comp = 0; best8_name = ""; best8_params = {}

    for name, params in alt8_configs:
        r = run_single(df_sol, ElasticMultiSignalBTCFundGate, params, cash=1_000_000, comm=0.0005)
        tr = run_single(train_sol, ElasticMultiSignalBTCFundGate, params, cash=1_000_000, comm=0.0005)
        te = run_single(test_sol, ElasticMultiSignalBTCFundGate, params, cash=1_000_000, comm=0.0005)
        wf = (te['sharpe']/tr['sharpe']*100) if tr['sharpe']>0 else 0

        flag = ""
        if r['comp'] > best8_comp and abs(r['dd']) <= 10:
            best8_comp = r['comp']; best8_name = name; best8_params = params
            flag = " ***"

        print(f"  {name:<42} {r['sharpe']:>6.3f} {r['sortino']:>6.2f} {r['ret']:>7.1f} {r['dd']:>7.2f} {r['trades']:>4} {r['wr']:>5.1f} {r['comp']:>5.1f} {tr['sharpe']:>6.3f} {te['sharpe']:>6.3f} {wf:>5.0f}%{flag}")

    # Full report on best
    if best8_name:
        print(f"\n  BEST CFT-VIABLE: {best8_name}")
        r = run_single(df_sol, ElasticMultiSignalBTCFundGate, best8_params, cash=1_000_000, comm=0.0005)
        tr = run_single(train_sol, ElasticMultiSignalBTCFundGate, best8_params, cash=1_000_000, comm=0.0005)
        te = run_single(test_sol, ElasticMultiSignalBTCFundGate, best8_params, cash=1_000_000, comm=0.0005)
        print_full_report(f"ALT8 BEST: {best8_name}", r, tr, te)

    # Also full report on baseline for comparison
    print(f"\n  --- BASELINE (no gate) for comparison ---")
    r = run_single(df_sol, ElasticMultiSignalBTCFundGate, {'FUNDING_MODE': 0}, cash=1_000_000, comm=0.0005)
    tr = run_single(train_sol, ElasticMultiSignalBTCFundGate, {'FUNDING_MODE': 0}, cash=1_000_000, comm=0.0005)
    te = run_single(test_sol, ElasticMultiSignalBTCFundGate, {'FUNDING_MODE': 0}, cash=1_000_000, comm=0.0005)
    print_full_report("ALT8 BASELINE: ElasticMultiSignal (no gate)", r, tr, te)

    print(f"\n{'='*110}")
    print("ALL DONE")


if __name__ == "__main__":
    main()
