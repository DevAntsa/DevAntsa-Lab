"""
ALT7 MACRO EDGES: Funding Slope ETH + macro-level signals
Using existing data to compute:
1. ETH/BTC ratio rising (ETH outperforming = alt rotation)
2. BTC above SMA (macro bull proxy for total market cap)
3. BTC momentum positive (market-level momentum)
4. Combined: funding slope + macro confirmation

All from existing BTC + ETH OHLCV data — no external API needed.
"""
import pandas as pd
import numpy as np
import os
import warnings
warnings.filterwarnings("ignore")
from backtesting import Backtest, Strategy

DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
ALT_DATA_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_AltData\data'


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

def compute_composite(ret, sharpe, dd, wr):
    sv = sharpe if sharpe == sharpe else 0
    wv = wr if wr == wr else 0
    return (0.40*min(max(sv,0),3)/3 + 0.30*min(max(ret,0),200)/200 + 0.20*(1-min(abs(dd),50)/50) + 0.10*min(max(wv,0),100)/100)*100

def calc_sortino(equity):
    r = equity.pct_change().dropna()
    if len(r)<2: return float('nan')
    d = r[r<0]
    if len(d)==0: return float('inf')
    ds = d.std()
    if ds==0: return float('inf')
    return (r.mean()/ds)*np.sqrt(2190)


def load_eth_with_macro():
    """Load ETH OHLCV + funding + BTC-derived macro signals."""
    eth = pd.read_csv(os.path.join(DATA_DIR, 'ETH-USD-4h.csv'))
    eth = eth.rename(columns={'datetime': 'Date'})
    eth['Date'] = pd.to_datetime(eth['Date'])
    eth = eth.set_index('Date')

    btc = pd.read_csv(os.path.join(DATA_DIR, 'BTC-USD-4h.csv'))
    btc = btc.rename(columns={'datetime': 'Date'})
    btc['Date'] = pd.to_datetime(btc['Date'])
    btc = btc.set_index('Date')

    # Funding
    funding = pd.read_csv(os.path.join(ALT_DATA_DIR, 'funding_ETHUSDT.csv'))
    funding['timestamp'] = pd.to_datetime(funding['timestamp']).dt.tz_localize(None)
    funding = funding.set_index('timestamp')[['fundingRate']].sort_index()

    m = eth.copy()
    m['funding'] = funding['fundingRate'].reindex(m.index, method='ffill').fillna(0)
    m['funding_slope'] = m['funding'].rolling(3).apply(
        lambda x: np.polyfit(range(len(x)), x, 1)[0] if len(x)==3 else 0, raw=False)

    # BTC price on ETH index
    m['btc_close'] = btc['Close'].reindex(m.index, method='ffill')

    # MACRO SIGNALS:
    # 1. ETH/BTC ratio
    m['eth_btc'] = m['Close'] / m['btc_close'].replace(0, 1e-10)
    m['eth_btc_sma20'] = m['eth_btc'].rolling(20*6).mean()  # 20-day SMA
    m['eth_btc_sma50'] = m['eth_btc'].rolling(50*6).mean()  # 50-day SMA
    m['eth_btc_rising'] = (m['eth_btc'] > m['eth_btc'].shift(6*7)).astype(float)  # 7d momentum

    # 2. BTC above its own SMA (market-level bull)
    m['btc_sma50'] = m['btc_close'].rolling(50*6).mean()   # BTC 50-day SMA
    m['btc_sma100'] = m['btc_close'].rolling(100*6).mean()  # BTC 100-day SMA
    m['btc_sma200'] = m['btc_close'].rolling(200).mean()    # BTC 200-bar SMA
    m['btc_bull_50'] = (m['btc_close'] > m['btc_sma50']).astype(float)
    m['btc_bull_100'] = (m['btc_close'] > m['btc_sma100']).astype(float)

    # 3. BTC momentum (14d return positive)
    m['btc_mom_14d'] = m['btc_close'].pct_change(14*6)
    m['btc_mom_pos'] = (m['btc_mom_14d'] > 0).astype(float)

    # 4. Combined total market proxy momentum
    m['total_proxy'] = m['Close'] + m['btc_close']  # simple sum as proxy
    m['total_proxy_sma'] = m['total_proxy'].rolling(50*6).mean()
    m['total_bull'] = (m['total_proxy'] > m['total_proxy_sma']).astype(float)

    return m


class FundingSlopeMacro(Strategy):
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
    TRAIL_HIGH_R = 4.0; TRAIL_HIGH_MULT = 1.5
    TRAIL_MID_R = 2.0; TRAIL_MID_MULT = 2.0
    TRAIL_LOW_MULT = 2.5
    USE_PARTIALS = True
    STAGE1_R = 1.5; STAGE1_PORTION = 0.20
    STAGE2_R = 2.5; STAGE2_PORTION = 0.25
    STAGE3_R = 3.5; STAGE3_PORTION = 0.35
    USE_FUNDING_EXIT = False  # trail_only was best
    # Macro gate mode:
    # 0 = none (baseline: slope>0 + partials + trail_only)
    # 1 = require ETH/BTC rising (7d)
    # 2 = require BTC > SMA50 (market bull)
    # 3 = require BTC > SMA100
    # 4 = require BTC 14d momentum positive
    # 5 = require ETH/BTC > its 20d SMA
    # 6 = require ETH/BTC > its 50d SMA
    # 7 = require total proxy > 50d SMA
    # 8 = BTC bull + ETH/BTC rising (double macro)
    # 9 = BTC bull + ETH/BTC > 50d SMA
    # 10 = risk scaler: 1.5x when BTC bull, 0.5x when not
    # 11 = risk scaler: 1.3x when ETH/BTC rising, 0.7x when not
    MACRO_MODE = 0

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.rsi = self.I(calc_rsi, self.data.Close, self.RSI_PERIOD)
        self.funding_slope = self.I(lambda: pd.Series(self.data.df['funding_slope'].values))
        self.eth_btc_rising = self.I(lambda: pd.Series(self.data.df['eth_btc_rising'].values))
        self.btc_bull_50 = self.I(lambda: pd.Series(self.data.df['btc_bull_50'].values))
        self.btc_bull_100 = self.I(lambda: pd.Series(self.data.df['btc_bull_100'].values))
        self.btc_mom_pos = self.I(lambda: pd.Series(self.data.df['btc_mom_pos'].values))
        self.eth_btc = self.I(lambda: pd.Series(self.data.df['eth_btc'].values))
        self.eth_btc_sma20 = self.I(lambda: pd.Series(self.data.df['eth_btc_sma20'].values))
        self.eth_btc_sma50 = self.I(lambda: pd.Series(self.data.df['eth_btc_sma50'].values))
        self.total_bull = self.I(lambda: pd.Series(self.data.df['total_bull'].values))
        self.funding = self.I(lambda: pd.Series(self.data.df['funding'].values))
        self.entry_price=0;self.stop_price=0;self.trailing_stop=0
        self.bars_held=0;self.initial_risk=0;self.partial_stage=0

    def next(self):
        if any(v!=v for v in [self.sma_trend[-1],self.ema[-1],self.atr[-1],self.rsi[-1]]):
            return
        price=self.data.Close[-1]; atr=self.atr[-1]
        if atr<=0: return
        slope=self.funding_slope[-1]; funding=self.funding[-1]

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

            # MACRO GATE
            mode=self.MACRO_MODE
            risk=self.RISK_PCT

            if mode==1 and self.eth_btc_rising[-1]!=1.0: return
            elif mode==2 and self.btc_bull_50[-1]!=1.0: return
            elif mode==3 and self.btc_bull_100[-1]!=1.0: return
            elif mode==4 and self.btc_mom_pos[-1]!=1.0: return
            elif mode==5:
                eb=self.eth_btc[-1]; sma=self.eth_btc_sma20[-1]
                if eb!=eb or sma!=sma or eb<=sma: return
            elif mode==6:
                eb=self.eth_btc[-1]; sma=self.eth_btc_sma50[-1]
                if eb!=eb or sma!=sma or eb<=sma: return
            elif mode==7 and self.total_bull[-1]!=1.0: return
            elif mode==8:
                if self.btc_bull_50[-1]!=1.0: return
                if self.eth_btc_rising[-1]!=1.0: return
            elif mode==9:
                if self.btc_bull_50[-1]!=1.0: return
                eb=self.eth_btc[-1]; sma=self.eth_btc_sma50[-1]
                if eb!=eb or sma!=sma or eb<=sma: return
            elif mode==10:
                risk = risk * (1.5 if self.btc_bull_50[-1]==1.0 else 0.5)
            elif mode==11:
                risk = risk * (1.3 if self.eth_btc_rising[-1]==1.0 else 0.7)

            sd=self.ATR_STOP_MULT*atr
            if sd<=0: return
            sz=max(0.01,min(self.POS_CAP,risk/(sd/price)))
            if 0<sz<1:
                self.buy(size=sz);self.entry_price=price;self.stop_price=price-sd
                self.trailing_stop=price-self.TRAIL_LOW_MULT*atr;self.bars_held=0
                self.initial_risk=sd;self.partial_stage=0


def main():
    df = load_eth_with_macro()
    n=len(df); split=int(n*0.7)
    train=df.iloc[:split]; test=df.iloc[split:]

    print("="*115)
    print("ALT7 + MACRO EDGES: Funding Slope ETH with market-level confirmation")
    print(f"Train: {train.index[0].date()} to {train.index[-1].date()} | Test: {test.index[0].date()} to {test.index[-1].date()}")
    print("="*115)

    configs = [
        (0, 'BASELINE: slope>0 partials trail_only'),
        (1, 'ETH/BTC 7d rising'),
        (2, 'BTC > 50d SMA (market bull)'),
        (3, 'BTC > 100d SMA'),
        (4, 'BTC 14d momentum positive'),
        (5, 'ETH/BTC > 20d SMA'),
        (6, 'ETH/BTC > 50d SMA'),
        (7, 'Total proxy > 50d SMA'),
        (8, 'BTC bull + ETH/BTC rising'),
        (9, 'BTC bull + ETH/BTC > 50d SMA'),
        (10, 'Risk 1.5x/0.5x on BTC bull'),
        (11, 'Risk 1.3x/0.7x on ETH/BTC rising'),
    ]

    print(f"\n  {'Config':<42} {'S':>6} {'Sort':>6} {'Ret%':>7} {'DD%':>7} {'Tr':>4} {'WR%':>5} {'Comp':>5} {'TrS':>6} {'TeS':>6} {'WF%':>5}")
    print(f"  {'-'*42} {'-'*6} {'-'*6} {'-'*7} {'-'*7} {'-'*4} {'-'*5} {'-'*5} {'-'*6} {'-'*6} {'-'*5}")

    for mode, name in configs:
        params = {'MACRO_MODE': mode}
        for label, data_slice in [('full', df), ('train', train), ('test', test)]:
            bt = Backtest(data_slice, FundingSlopeMacro, cash=200_000, commission=0.0006,
                          exclusive_orders=True, trade_on_close=True)
            stats = bt.run(**params)
            eq = stats['_equity_curve']['Equity']
            r = {
                'sharpe': stats['Sharpe Ratio'], 'ret': stats['Return [%]'],
                'dd': stats['Max. Drawdown [%]'], 'trades': stats['# Trades'],
                'wr': stats['Win Rate [%]'], 'sortino': calc_sortino(eq),
                'comp': compute_composite(stats['Return [%]'], stats['Sharpe Ratio'],
                                          stats['Max. Drawdown [%]'], stats['Win Rate [%]'])
            }
            if label == 'full':
                full = r
            elif label == 'train':
                tr = r
            else:
                te = r

        wf = (te['sharpe']/tr['sharpe']*100) if tr['sharpe']>0 else 0
        print(f"  {name:<42} {full['sharpe']:>6.3f} {full['sortino']:>6.2f} {full['ret']:>7.1f} {full['dd']:>7.2f} {full['trades']:>4} {full['wr']:>5.1f} {full['comp']:>5.1f} {tr['sharpe']:>6.3f} {te['sharpe']:>6.3f} {wf:>5.0f}%")

    # Detailed yearly for top configs
    print(f"\n{'='*115}")
    print("YEARLY P&L FOR TOP CONFIGS")
    print("="*115)

    top_modes = [(0, 'BASELINE'), (2, 'BTC>50d SMA'), (6, 'ETH/BTC>50d SMA'),
                 (7, 'Total>50d SMA'), (10, 'Risk scale BTC bull'), (4, 'BTC mom pos')]

    for mode, name in top_modes:
        bt = Backtest(df, FundingSlopeMacro, cash=200_000, commission=0.0006,
                      exclusive_orders=True, trade_on_close=True)
        stats = bt.run(MACRO_MODE=mode)
        eq = stats['_equity_curve']['Equity']
        print(f"\n  {name}:")
        for year in range(2021, 2027):
            yd = eq[eq.index.year == year]
            if len(yd) >= 2:
                pnl = yd.iloc[-1] - yd.iloc[0]
                pct = (yd.iloc[-1]/yd.iloc[0]-1)*100
                print(f"    {year}: ${pnl:+,.0f} ({pct:+.1f}%)")

    print(f"\n{'='*115}")
    print("DONE")


if __name__ == "__main__":
    main()
