# StructuralBreakdown - Sweep-Optimized (Feb 19, 2026)
# Batch 8 winner + manual sweep: 309 backtests
# Baseline: ETH S=1.058, avgS=0.639, avgR=15.8%, avgDD=-6.3%
# Optimized: trail_m1 1.8->1.5 (+0.047 avgS, ETH S=1.328!), rsi_entry 48->45 (+0.007)
# Result: avgS=0.692, avgR=18.0%, avgDD=-6.2%
#   BTC: +7.5%, S=0.368, DD=-5.2%
#   ETH: +37.9%, S=1.328, DD=-4.0%
#   SOL: +8.5%, S=0.381, DD=-9.5%
# Entry: SMA200 gate + lower high (vs 5-10 bars ago) + close<18-bar low + RSI(17)<45 + vol>2.0x
# Exit: SMA200 reclaim OR RSI>55 reversal, break-even at 1R, dynamic ATR trail (1.5x at 0.8R), 150-bar max hold

import pandas as pd
from backtesting import Strategy, Backtest

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

class StructuralBreakdownStrategy(Strategy):
    MAX_UNITS = 1
    # SWEEP-OPTIMIZED PARAMETERS
    STOP_MULT = 1.8        # baseline optimal
    RISK_PCT = 0.01        # 1% risk per trade
    RSI_ENTRY = 45         # was 48 -- sweep: avgS +0.007
    VOL_MULT = 2.0         # volume > 2.0x avg
    LOW_LB = 18            # 18-bar low lookback
    RSI_EXIT = 55          # reversal exit RSI threshold
    MAX_HOLD = 150         # max bars in trade
    TRAIL_R1 = 0.8         # R threshold for mid trail
    TRAIL_R2 = 2.5         # R threshold for tight trail
    TRAIL_M1 = 1.5         # was 1.8 -- sweep: ETH S 1.058->1.328 (+0.270!)
    TRAIL_M2 = 1.5         # tight trail multiplier

    def init(self):
        self.sma200 = self.I(lambda x: pd.Series(x).rolling(200).mean(), self.data.Close)
        self.rsi = self.I(RSI, self.data.Close, 17)
        self.atr = self.I(lambda h, l, c: pd.Series(
            pd.concat([pd.Series(h)-pd.Series(l),
                       abs(pd.Series(h)-pd.Series(c).shift(1)),
                       abs(pd.Series(l)-pd.Series(c).shift(1))], axis=1).max(axis=1)
        ).rolling(14).mean(), self.data.High, self.data.Low, self.data.Close)
        self.vol_avg = self.I(lambda x: pd.Series(x).rolling(20).mean(), self.data.Volume)
        self.low_n = self.I(lambda x: pd.Series(x).rolling(self.LOW_LB).min().shift(1), self.data.Low)
        self.entry_price = None
        self.trailing_stop = None
        self.bars_held = 0
        self.units = 0
        self.lowest_since_entry = None

    def next(self):
        atr = self.atr[-1]
        if atr is None or pd.isna(atr) or atr <= 0:
            return

        rsi = self.rsi[-1]

        # REVERSAL EXIT: Close ALL if bear thesis breaks
        if self.position and self.entry_price:
            reversal_exit = self.data.Close[-1] >= self.sma200[-1] or rsi > self.RSI_EXIT
            if reversal_exit:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
                return

        # Entry
        can_enter = self.units < self.MAX_UNITS and not self.position
        if can_enter:
            bear_ok = self.data.Close[-1] < self.sma200[-1]
            try:
                highest_5_10_ago = max(self.data.High[i] for i in range(-11, -5))
            except (IndexError, ValueError):
                highest_5_10_ago = float('inf')
            lower_high = self.data.High[-1] < highest_5_10_ago
            breakdown = self.data.Close[-1] < self.low_n[-1]
            momentum_ok = rsi < self.RSI_ENTRY
            volume_ok = self.data.Volume[-1] > self.VOL_MULT * self.vol_avg[-1]

            entry_signal = bear_ok and lower_high and breakdown and momentum_ok and volume_ok
            if entry_signal:
                entry_price = self.data.Close[-1]
                stop_dist = self.STOP_MULT * atr
                risk_ratio = stop_dist / entry_price
                raw_size = self.RISK_PCT / max(risk_ratio, 0.001)
                size = max(0.01, min(0.5, raw_size))
                if 0 < size < 1:
                    self.sell(size=size)
                    self.units += 1
                    self.entry_price = entry_price
                    self.trailing_stop = entry_price + stop_dist
                    self.lowest_since_entry = self.data.Low[-1]
                    self.bars_held = 0

        # EXIT management - adaptive trailing stop
        if self.position and self.entry_price:
            self.bars_held += 1
            if self.data.Low[-1] < self.lowest_since_entry:
                self.lowest_since_entry = self.data.Low[-1]

            profit_pct = (self.entry_price - self.data.Close[-1]) / self.entry_price
            initial_risk_pct = self.STOP_MULT * atr / self.entry_price
            risk_multiples = profit_pct / max(initial_risk_pct, 0.001)

            # Adaptive trail: tightens as profit grows
            if risk_multiples >= self.TRAIL_R2:
                trail_mult = self.TRAIL_M2
            elif risk_multiples >= self.TRAIL_R1:
                trail_mult = self.TRAIL_M1
            else:
                trail_mult = 2.0

            new_trail = self.lowest_since_entry + trail_mult * self.atr[-1]
            if new_trail < self.trailing_stop:
                self.trailing_stop = new_trail

            # Break-even at 1R
            if risk_multiples >= 1.0:
                self.trailing_stop = min(self.trailing_stop, self.entry_price)

            # Exit on trail
            if self.data.High[-1] >= self.trailing_stop:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
            # Max hold
            elif self.bars_held >= self.MAX_HOLD:
                self.position.close()
                self.entry_price = None
                self.trailing_stop = None
                self.lowest_since_entry = None
                self.units = 0
                self.bars_held = 0
