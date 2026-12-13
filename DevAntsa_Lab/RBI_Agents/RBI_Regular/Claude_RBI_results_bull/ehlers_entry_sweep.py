"""Entry refinement + fine-tuning around best combo for Ehlers IT."""
import pandas as pd
import numpy as np
import os
from backtesting import Backtest, Strategy


def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def calc_ehlers_it(close):
    c = pd.Series(close).values
    n = len(c)
    it = np.full(n, np.nan)
    if n < 10:
        return pd.Series(it)
    it[0] = c[0]
    it[1] = c[1]
    alpha = 0.035
    for i in range(2, n):
        if np.isnan(c[i]) or np.isnan(c[i-1]) or np.isnan(c[i-2]):
            it[i] = it[i-1] if not np.isnan(it[i-1]) else c[i]
            continue
        it[i] = ((alpha - alpha**2 / 4.0) * c[i]
                 + (alpha**2 / 2.0) * c[i-1]
                 - (alpha - 3.0 * alpha**2 / 4.0) * c[i-2]
                 + 2.0 * (1.0 - alpha) * it[i-1]
                 - (1.0 - alpha)**2 * it[i-2])
    return pd.Series(it)

def calc_prev(data):
    return pd.Series(data).shift(1)

def calc_slope(data, period=3):
    """Slope of indicator over N bars (positive = rising)."""
    s = pd.Series(data)
    return s - s.shift(period)

def calc_rsi(close, period=14):
    c = pd.Series(close)
    delta = c.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
    rs = gain / loss.replace(0, 1e-10)
    return 100 - (100 / (1 + rs))


class EhlersOpt(Strategy):
    SMA_TREND = 200
    SMA_FAST = 50
    ATR_STOP_MULT = 2.5
    ATR_PERIOD = 14
    POS_CAP = 0.7
    MAX_HOLD = 100
    BE_THRESHOLD_R = 1.5
    DEEP_LOSER_BAR = 8
    DEEP_LOSER_R = -0.8
    MOD_LOSER_BAR = 20
    MOD_LOSER_R = 0.0
    TRAIL_HIGH_R = 3.0
    TRAIL_HIGH_MULT = 1.5
    TRAIL_MID_R = 1.5
    TRAIL_MID_MULT = 2.0
    TRAIL_LOW_MULT = 2.5
    STAGE1_R = 1.0
    STAGE1_PORTION = 0.20
    STAGE2_R = 2.0
    STAGE2_PORTION = 0.25
    STAGE3_R = 3.0
    STAGE3_PORTION = 0.35
    RISK_PCT = 0.020
    REQUIRE_IT_SLOPE = False
    IT_SLOPE_PERIOD = 3
    REQUIRE_RSI_ABOVE = 0       # 0 = disabled
    RSI_PERIOD = 14
    MIN_GAP_ATR = 0.0           # min (close - IT) / ATR required
    VERBOSE = True

    def init(self):
        self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
        self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
        self.it_line = self.I(calc_ehlers_it, self.data.Close)
        self.prev_close = self.I(calc_prev, self.data.Close)
        self.prev_it = self.I(calc_prev, self.it_line)
        self.it_slope = self.I(calc_slope, self.it_line, self.IT_SLOPE_PERIOD)
        self.rsi = self.I(calc_rsi, self.data.Close, self.RSI_PERIOD)
        self.entry_price = 0.0
        self.stop_price = 0.0
        self.trailing_stop = 0.0
        self.bars_held = 0
        self.initial_risk = 0.0
        self.partial_stage = 0

    def next(self):
        if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.atr[-1],
                                 self.it_line[-1], self.prev_close[-1], self.prev_it[-1],
                                 self.it_slope[-1], self.rsi[-1]]):
            return
        price = self.data.Close[-1]
        atr = self.atr[-1]
        if atr <= 0:
            return

        if self.position:
            self.bars_held += 1
            r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
            if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                self.stop_price = self.entry_price
            if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION)
                self.partial_stage = 1
            elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION)
                self.partial_stage = 2
            elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION)
                self.partial_stage = 3
            if r_mult >= self.TRAIL_HIGH_R:
                trail_dist = self.TRAIL_HIGH_MULT * atr
            elif r_mult >= self.TRAIL_MID_R:
                trail_dist = self.TRAIL_MID_MULT * atr
            else:
                trail_dist = self.TRAIL_LOW_MULT * atr
            new_trail = price - trail_dist
            if new_trail > self.trailing_stop:
                self.trailing_stop = new_trail
            effective_stop = max(self.stop_price, self.trailing_stop)
            exit_reason = None
            if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R:
                exit_reason = "deep_loser"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R:
                exit_reason = "mod_loser"
            elif price <= effective_stop:
                exit_reason = "stop"
            elif self.bars_held >= self.MAX_HOLD:
                exit_reason = "max_hold"
            if exit_reason:
                self.position.close()
                self.entry_price = 0.0
                self.stop_price = 0.0
                self.trailing_stop = 0.0
                self.bars_held = 0
                self.initial_risk = 0.0
                self.partial_stage = 0
        else:
            if price <= self.sma_trend[-1]:
                return
            if self.sma_fast[-1] <= self.sma_trend[-1]:
                return
            # IT crossover
            if not (self.prev_close[-1] < self.prev_it[-1] and price > self.it_line[-1]):
                return
            # Optional: IT slope gate
            if self.REQUIRE_IT_SLOPE and self.it_slope[-1] <= 0:
                return
            # Optional: RSI gate
            if self.REQUIRE_RSI_ABOVE > 0 and self.rsi[-1] < self.REQUIRE_RSI_ABOVE:
                return
            # Optional: min gap above IT
            if self.MIN_GAP_ATR > 0:
                gap = (price - self.it_line[-1]) / atr
                if gap < self.MIN_GAP_ATR:
                    return

            stop_dist = self.ATR_STOP_MULT * atr
            if stop_dist <= 0:
                return
            raw_size = self.RISK_PCT / (stop_dist / price)
            size = max(0.01, min(self.POS_CAP, raw_size))
            if 0 < size < 1:
                self.buy(size=size)
                self.entry_price = price
                self.stop_price = price - stop_dist
                self.trailing_stop = price - self.TRAIL_LOW_MULT * atr
                self.bars_held = 0
                self.initial_risk = stop_dist
                self.partial_stage = 0


DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'

def run_sol(label, **kwargs):
    df = pd.read_csv(os.path.join(DATA_DIR, 'SOL-USD-4h.csv'))
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')
    bt = Backtest(df, EhlersOpt, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    stats = bt.run(VERBOSE=False, **kwargs)
    ret = stats['Return [%]']
    sharpe = stats['Sharpe Ratio'] if stats['Sharpe Ratio'] == stats['Sharpe Ratio'] else 0
    dd = stats['Max. Drawdown [%]']
    trades = stats['# Trades']
    wr = stats['Win Rate [%]'] if stats['Win Rate [%]'] == stats['Win Rate [%]'] else 0
    sharpe_norm = min(max(sharpe, 0), 3.0) / 3.0
    return_norm = min(max(ret, 0), 200.0) / 200.0
    dd_norm = 1.0 - min(abs(dd), 50.0) / 50.0
    wr_norm = min(max(wr, 0), 100.0) / 100.0
    comp = (0.40 * sharpe_norm + 0.30 * return_norm + 0.20 * dd_norm + 0.10 * wr_norm) * 100
    print(f"  {label:55s} | S={sharpe:5.2f} | Ret={ret:+7.1f}% | DD={dd:6.2f}% | T={trades:3d} | WR={wr:4.1f}% | Comp={comp:5.1f}")
    return comp

print("=" * 120)
print("ENTRY REFINEMENTS + FINE-TUNING (SOL only)")
print("=" * 120)

# COMBO 8 baseline (best from previous sweep)
print("\n--- COMBO 8 BASELINE ---")
run_sol("COMBO 8 baseline (trail+R+stage+hold+BE)")

# ENTRY: IT slope gate
print("\n--- ENTRY: IT SLOPE ---")
run_sol("+ IT slope rising (3-bar)", REQUIRE_IT_SLOPE=True, IT_SLOPE_PERIOD=3)
run_sol("+ IT slope rising (5-bar)", REQUIRE_IT_SLOPE=True, IT_SLOPE_PERIOD=5)
run_sol("+ IT slope rising (1-bar)", REQUIRE_IT_SLOPE=True, IT_SLOPE_PERIOD=1)

# ENTRY: RSI gate
print("\n--- ENTRY: RSI GATE ---")
run_sol("+ RSI > 45", REQUIRE_RSI_ABOVE=45)
run_sol("+ RSI > 50", REQUIRE_RSI_ABOVE=50)
run_sol("+ RSI > 55", REQUIRE_RSI_ABOVE=55)

# ENTRY: Gap above IT
print("\n--- ENTRY: GAP ABOVE IT ---")
run_sol("+ gap > 0.1 ATR", MIN_GAP_ATR=0.1)
run_sol("+ gap > 0.2 ATR", MIN_GAP_ATR=0.2)
run_sol("+ gap > 0.5 ATR", MIN_GAP_ATR=0.5)

# FINE-TUNE: stop distance with best combo
print("\n--- FINE-TUNE: STOP DISTANCE ---")
run_sol("stop 2.0x (with combo 8)", ATR_STOP_MULT=2.0)
run_sol("stop 3.0x (with combo 8)", ATR_STOP_MULT=3.0)

# FINE-TUNE: risk with best combo
print("\n--- FINE-TUNE: RISK ---")
run_sol("risk 2.5% (with combo 8)", RISK_PCT=0.025)
run_sol("risk 1.5% (with combo 8)", RISK_PCT=0.015)

# FINE-TUNE: partial portions
print("\n--- FINE-TUNE: PARTIAL PORTIONS ---")
run_sol("portions 25/30/40 (bigger)", STAGE1_PORTION=0.25, STAGE2_PORTION=0.30, STAGE3_PORTION=0.40)
run_sol("portions 15/20/25 (smaller)", STAGE1_PORTION=0.15, STAGE2_PORTION=0.20, STAGE3_PORTION=0.25)

# BEST combos with IT slope (if slope helps)
print("\n--- COMBO WITH BEST ENTRY ---")
run_sol("slope 3-bar + RSI>50", REQUIRE_IT_SLOPE=True, IT_SLOPE_PERIOD=3, REQUIRE_RSI_ABOVE=50)
run_sol("slope 1-bar + gap>0.1", REQUIRE_IT_SLOPE=True, IT_SLOPE_PERIOD=1, MIN_GAP_ATR=0.1)

print("\n" + "=" * 120)
print("DONE")
