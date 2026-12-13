"""
CB40_S1_MLEntrySignal
Record 4-signal portfolio (CCI+WR+ROC+BTC_CROSS) + XGBoost ML as 5th entry signal.
Walk-forward expanding-window training on 27 OHLCV-derived features.
Labels: path-dependent trade simulation (1R target, 1.5R stop, 15-bar max hold).
ML signal fires at 0.5% risk when OOS probability > threshold.
CRITICAL: exclusive_orders=False for partial close support.
"""
import pandas as pd
import numpy as np
import os
import glob
from backtesting import Backtest, Strategy

try:
    import xgboost as xgb
    HAS_ML = True
except ImportError:
    HAS_ML = False
    print("WARNING: xgboost not installed, ML disabled")

# ========== HELPER FUNCTIONS ==========

def calc_adx(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, abs(h-c.shift(1)), abs(l-c.shift(1))], axis=1).max(axis=1)
    plus_dm = ((h - h.shift(1)).clip(lower=0)).where((h - h.shift(1)) > (l.shift(1) - l), 0)
    minus_dm = ((l.shift(1) - l).clip(lower=0)).where((l.shift(1) - l) > (h - h.shift(1)), 0)
    atr = tr.rolling(period).mean()
    plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    return dx.rolling(period).mean()

def calc_atr(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tr = pd.concat([h-l, abs(h-c.shift(1)), abs(l-c.shift(1))], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def RSI(close, period=14):
    delta = pd.Series(close).diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def calc_cci(high, low, close, period=20):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    tp = (h + l + c) / 3
    sma_tp = tp.rolling(period).mean()
    mean_dev = tp.rolling(period).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    return (tp - sma_tp) / (0.015 * mean_dev.clip(lower=0.0001))

def calc_cci_min(high, low, close, period=20, lookback=5):
    return calc_cci(high, low, close, period).rolling(lookback).min()

def calc_cci_shift(high, low, close, period=20, shift=2):
    return calc_cci(high, low, close, period).shift(shift)

def calc_atr_percentile(high, low, close, atr_period=14, pctile_window=100):
    atr = calc_atr(high, low, close, atr_period)
    return atr.rolling(pctile_window).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False)

def calc_sma(close, period=200):
    return pd.Series(close).rolling(period).mean()

def calc_williams_r(high, low, close, period=14):
    h = pd.Series(high); l = pd.Series(low); c = pd.Series(close)
    hh = h.rolling(period).max(); ll = l.rolling(period).min()
    return -100 * (hh - c) / (hh - ll).clip(lower=0.0001)

def calc_wr_min(high, low, close, wr_period=14, lookback=5):
    return calc_williams_r(high, low, close, wr_period).rolling(lookback).min()

def calc_roc(close, period=10):
    c = pd.Series(close)
    return ((c - c.shift(period)) / c.shift(period).clip(lower=0.0001)) * 100

def calc_roc_percentile(close, roc_period=10, pctile_window=100):
    roc = calc_roc(close, roc_period)
    return roc.rolling(pctile_window).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False)

def calc_roc_pctile_min(close, roc_period=10, pctile_window=100, lookback=5):
    return calc_roc_percentile(close, roc_period, pctile_window).rolling(lookback).min()


# ========== ML PIPELINE ==========

def engineer_features(df, btc_cci_data=None):
    """27 OHLCV-derived features for ML model."""
    feat = pd.DataFrame(index=df.index)
    h, l, c, v, o = df['High'], df['Low'], df['Close'], df['Volume'], df['Open']

    # Core oscillators (7)
    cci = calc_cci(h, l, c, 20)
    feat['cci_20'] = cci
    feat['cci_velocity'] = cci - cci.shift(2)
    feat['cci_min5'] = cci.rolling(5).min()
    feat['rsi_14'] = RSI(c, 14)
    feat['adx_14'] = calc_adx(h, l, c, 14)
    feat['wr_14'] = calc_williams_r(h, l, c, 14)
    feat['wr_min5'] = feat['wr_14'].rolling(5).min()

    # Regime/volatility (4)
    feat['atr_pctile'] = calc_atr_percentile(h, l, c, 14, 100)
    atr5 = calc_atr(h, l, c, 5)
    atr20 = calc_atr(h, l, c, 20)
    feat['atr_expansion'] = atr5 / atr20.clip(lower=0.001)
    feat['vol_5'] = c.pct_change().rolling(5).std()
    feat['vol_20'] = c.pct_change().rolling(20).std()

    # Momentum/trend (5)
    feat['roc_10'] = calc_roc(c, 10)
    feat['roc_pctile'] = calc_roc_percentile(c, 10, 100)
    feat['slow_cci'] = calc_cci(h, l, c, 60)
    sma200 = c.rolling(200).mean()
    feat['price_vs_sma200'] = (c - sma200) / sma200.clip(lower=0.001)
    feat['ret_5'] = c.pct_change(5)

    # Price structure (4)
    sma20 = c.rolling(20).mean()
    bb_std = c.rolling(20).std()
    feat['bollinger_pctb'] = (c - (sma20 - 2*bb_std)) / (4*bb_std).clip(lower=0.001)
    feat['close_in_range'] = (c - l) / (h - l).clip(lower=0.001)
    feat['ret_1'] = c.pct_change(1)
    feat['ret_10'] = c.pct_change(10)

    # Volume (2)
    vol_sma20 = v.rolling(20).mean()
    feat['volume_ratio'] = v / vol_sma20.clip(lower=1)
    vol_sma5 = v.rolling(5).mean()
    feat['volume_trend'] = vol_sma5 / vol_sma20.clip(lower=1)

    # Candle structure (2)
    body = (c - o).abs()
    full_range = (h - l).clip(lower=0.001)
    feat['body_ratio'] = body / full_range
    lower_ref = pd.Series(np.minimum(c.values, o.values), index=df.index)
    feat['lower_wick'] = (lower_ref - l) / full_range

    # BTC cross-asset (3)
    if btc_cci_data is not None:
        aligned = btc_cci_data.reindex(df.index)
        feat['btc_cci'] = aligned['BTC_CCI']
        feat['btc_cci_min5'] = aligned['BTC_CCI_min5']
        feat['btc_cci_velocity'] = aligned['BTC_CCI'] - aligned['BTC_CCI_prev']

    return feat


def generate_labels(df, max_hold=15, stop_mult=1.5, target_r=1.0):
    """Path-dependent trade simulation labels. 1=hit 1R target, 0=stopped/expired loss."""
    atr_vals = calc_atr(df['High'].values, df['Low'].values, df['Close'].values, 14).values
    close_v = df['Close'].values
    high_v = df['High'].values
    low_v = df['Low'].values
    n = len(df)
    labels = np.full(n, np.nan)

    for i in range(n - max_hold):
        if np.isnan(atr_vals[i]) or atr_vals[i] <= 0:
            continue
        entry = close_v[i]
        stop = entry - stop_mult * atr_vals[i]
        target = entry + target_r * atr_vals[i]

        result = None
        for k in range(1, max_hold + 1):
            if low_v[i + k] < stop:
                result = 0; break
            if high_v[i + k] > target:
                result = 1; break
        if result is None:
            result = 1 if close_v[i + max_hold] > entry else 0
        labels[i] = result

    return pd.Series(labels, index=df.index)


def walk_forward_predict(features_df, labels_series, min_train=2000, retrain_every=1000):
    """Expanding window walk-forward XGBoost. Returns OOS probability predictions."""
    valid_mask = features_df.notna().all(axis=1) & labels_series.notna()
    feat = features_df[valid_mask].copy()
    lab = labels_series[valid_mask].copy().astype(int)

    predictions = pd.Series(np.nan, index=features_df.index)
    n = len(feat)

    if n < min_train + 100:
        print(f"  Not enough data ({n} valid). Need {min_train + 100}.")
        return predictions, [], None

    train_size = min_train
    log = []
    last_model = None

    while train_size < n:
        test_end = min(train_size + retrain_every, n)

        X_tr = feat.iloc[:train_size]; y_tr = lab.iloc[:train_size]
        X_te = feat.iloc[train_size:test_end]; y_te = lab.iloc[train_size:test_end]

        model = xgb.XGBClassifier(
            n_estimators=100, max_depth=4, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8,
            reg_alpha=1.0, reg_lambda=1.0, min_child_weight=5,
            random_state=42, verbosity=0, eval_metric='logloss'
        )
        model.fit(X_tr, y_tr)

        probs = model.predict_proba(X_te)[:, 1]
        predictions.loc[X_te.index] = probs

        acc = ((probs > 0.5).astype(int) == y_te.values).mean()
        log.append({'window': len(log)+1, 'train': train_size, 'test': test_end-train_size,
                    'acc': round(acc, 3), 'pos_rate': round(y_te.mean(), 3)})

        last_model = model
        train_size = test_end

    return predictions, log, last_model


# ========== STRATEGY ==========

class MLEntrySignal(Strategy):
    CCI_RISK = 0.02; WR_RISK = 0.01; ROC_RISK = 0.005; BTC_CROSS_RISK = 0.005
    ML_RISK = 0.005; ML_THRESHOLD = 0.65

    MAX_UNITS = 2; STOP_MULT = 1.5; ADX_CEIL = 28; CCI_LOOKBACK = 5
    ATR_PCTILE_THRESH = 40

    CCI_OVERSOLD_QUIET = -60; CCI_RECOVERY_QUIET = -10
    CCI_OVERSOLD_VOL = -80; CCI_RECOVERY_VOL = -15
    CCI_VELOCITY = 70; CCI_VEL_BARS = 2

    WR_OVERSOLD_QUIET = -70; WR_RECOVERY_QUIET = -30
    WR_OVERSOLD_VOL = -75; WR_RECOVERY_VOL = -35

    ROC_OVERSOLD_QUIET = 15; ROC_RECOVERY_QUIET = 60
    ROC_OVERSOLD_VOL = 12; ROC_RECOVERY_VOL = 55

    BTC_CCI_OVERSOLD = -100; BTC_CCI_RECOVERY = -10; BTC_CCI_VELOCITY = 120

    SLOW_CCI_PERIOD = 60; SLOW_CCI_FLOOR = -20

    QUIET_TRAIL_START = 2.0; QUIET_TRAIL_END = 0.5; QUIET_MAX_HOLD = 12
    VOL_TRAIL_START = 2.5; VOL_TRAIL_END = 0.7; VOL_MAX_HOLD = 13

    QUIET_CCI_EXIT = 190; QUIET_RSI_EXIT = 68
    VOL_CCI_EXIT = 260; VOL_RSI_EXIT = 75

    BREAKEVEN_R = 0.8; QUIET_ATR_TARGET = 1.5; VOL_ATR_TARGET = 2.5

    WINNER_EXTEND_QUIET = 18; WINNER_EXTEND_VOL = 20; WINNER_R_THRESH = 0.3

    DEEP_LOSER_BAR = 7; DEEP_LOSER_R = -0.9
    MOD_LOSER_BAR = 10; MOD_LOSER_R = 0.0

    STAGE1_R = 1.5; STAGE1_PORTION = 0.35
    STAGE2_R = 2.5; STAGE2_PORTION = 0.40
    STAGE3_R = 3.5; STAGE3_PORTION = 0.50
    PARTIAL_EXTEND_BARS = 4

    def init(self):
        self.sma200 = self.I(calc_sma, self.data.Close, 200)
        self.adx = self.I(calc_adx, self.data.High, self.data.Low, self.data.Close, 14)
        self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, 14)
        self.rsi = self.I(RSI, self.data.Close, 14)
        self.cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, 20)
        self.cci_min5 = self.I(calc_cci_min, self.data.High, self.data.Low, self.data.Close, 20, self.CCI_LOOKBACK)
        self.cci_prev = self.I(calc_cci_shift, self.data.High, self.data.Low, self.data.Close, 20, self.CCI_VEL_BARS)
        self.atr_pctile = self.I(calc_atr_percentile, self.data.High, self.data.Low, self.data.Close, 14, 100)
        self.slow_cci = self.I(calc_cci, self.data.High, self.data.Low, self.data.Close, self.SLOW_CCI_PERIOD)

        self.wr = self.I(calc_williams_r, self.data.High, self.data.Low, self.data.Close, 14)
        self.wr_min5 = self.I(calc_wr_min, self.data.High, self.data.Low, self.data.Close, 14, self.CCI_LOOKBACK)

        self.roc_pctile_ind = self.I(calc_roc_percentile, self.data.Close, 10, 100)
        self.roc_pctile_min = self.I(calc_roc_pctile_min, self.data.Close, 10, 100, self.CCI_LOOKBACK)

        self.has_btc_cross = hasattr(self.data, 'BTC_CCI')
        if self.has_btc_cross:
            self.btc_cci_ind = self.I(lambda x: pd.Series(x), self.data.BTC_CCI)
            self.btc_cci_min5_ind = self.I(lambda x: pd.Series(x), self.data.BTC_CCI_min5)
            self.btc_cci_prev_ind = self.I(lambda x: pd.Series(x), self.data.BTC_CCI_prev)

        self.has_ml = hasattr(self.data, 'ML_prob')
        if self.has_ml:
            self.ml_prob = self.I(lambda x: pd.Series(x), self.data.ML_prob)

        self.entry_price = 0.0; self.stop_price = 0.0; self.trail_stop = 0.0
        self.bars_held = 0; self.units_filled = 0; self.entry_atr = 0.0
        self.entry_regime = "QUIET"; self.partial_stage = 0; self.entry_signal = "CCI"

    def next(self):
        if (self.atr[-1] is None or self.atr[-1] != self.atr[-1] or self.atr[-1] <= 0 or
            self.adx[-1] != self.adx[-1] or self.sma200[-1] != self.sma200[-1] or
            self.cci[-1] != self.cci[-1] or self.cci_min5[-1] != self.cci_min5[-1] or
            self.rsi[-1] != self.rsi[-1] or self.atr_pctile[-1] != self.atr_pctile[-1] or
            self.cci_prev[-1] != self.cci_prev[-1] or self.slow_cci[-1] != self.slow_cci[-1] or
            self.wr[-1] != self.wr[-1] or self.wr_min5[-1] != self.wr_min5[-1] or
            self.roc_pctile_ind[-1] != self.roc_pctile_ind[-1] or
            self.roc_pctile_min[-1] != self.roc_pctile_min[-1]):
            return

        price = self.data.Close[-1]

        # ---- EXIT LOGIC ----
        if self.position.is_long:
            self.bars_held += 1
            if self.entry_regime == "QUIET":
                trail_start, trail_end, base_max_hold = self.QUIET_TRAIL_START, self.QUIET_TRAIL_END, self.QUIET_MAX_HOLD
                cci_exit, rsi_exit = self.QUIET_CCI_EXIT, self.QUIET_RSI_EXIT
                winner_extend, atr_target = self.WINNER_EXTEND_QUIET, self.QUIET_ATR_TARGET
            else:
                trail_start, trail_end, base_max_hold = self.VOL_TRAIL_START, self.VOL_TRAIL_END, self.VOL_MAX_HOLD
                cci_exit, rsi_exit = self.VOL_CCI_EXIT, self.VOL_RSI_EXIT
                winner_extend, atr_target = self.WINNER_EXTEND_VOL, self.VOL_ATR_TARGET

            r_multiple = (price - self.entry_price) / max(self.entry_atr, 0.001) if self.entry_atr > 0 else 0
            effective_max_hold = winner_extend if r_multiple > self.WINNER_R_THRESH else base_max_hold
            if self.partial_stage > 0: effective_max_hold += self.PARTIAL_EXTEND_BARS

            decay_frac = min(self.bars_held / max(base_max_hold, 1), 1.0)
            trail_mult = trail_start - (trail_start - trail_end) * decay_frac
            new_trail = price - trail_mult * self.atr[-1]
            if self.partial_stage > 0 or r_multiple >= self.BREAKEVEN_R:
                new_trail = max(new_trail, self.entry_price)
            self.trail_stop = max(self.trail_stop, new_trail)

            profit_in_atr = (price - self.entry_price) / max(self.atr[-1], 0.001) if self.atr[-1] > 0 else 0

            if self.partial_stage == 0 and r_multiple >= self.STAGE1_R:
                self.position.close(portion=self.STAGE1_PORTION); self.partial_stage = 1
                self.trail_stop = max(self.trail_stop, self.entry_price); return
            if self.partial_stage == 1 and r_multiple >= self.STAGE2_R:
                self.position.close(portion=self.STAGE2_PORTION); self.partial_stage = 2; return
            if self.partial_stage == 2 and r_multiple >= self.STAGE3_R:
                self.position.close(portion=self.STAGE3_PORTION); self.partial_stage = 3; return

            exit_reason = None
            if price <= self.stop_price: exit_reason = "STOP"
            elif price <= self.trail_stop: exit_reason = "TRAIL"
            elif profit_in_atr >= atr_target: exit_reason = "ATR_TARGET"
            elif self.cci[-1] > cci_exit: exit_reason = "CCI_EXIT"
            elif self.rsi[-1] > rsi_exit: exit_reason = "RSI_EXIT"
            elif price < self.sma200[-1]: exit_reason = "SMA200"
            elif self.bars_held >= self.DEEP_LOSER_BAR and r_multiple <= self.DEEP_LOSER_R: exit_reason = "DEEP_CUT"
            elif self.bars_held >= self.MOD_LOSER_BAR and r_multiple <= self.MOD_LOSER_R: exit_reason = "MOD_CUT"
            elif self.bars_held >= effective_max_hold: exit_reason = "MAX_HOLD"

            if exit_reason:
                self.position.close()
                self.entry_price = 0.0; self.stop_price = 0.0; self.trail_stop = 0.0
                self.bars_held = 0; self.units_filled = 0; self.entry_atr = 0.0
                self.entry_regime = "QUIET"; self.partial_stage = 0
            return

        # ---- ENTRY LOGIC (5-signal: CCI > WR > ROC > BTC_CROSS > ML) ----
        if self.units_filled >= self.MAX_UNITS: return
        if price <= self.sma200[-1]: return
        if self.adx[-1] >= self.ADX_CEIL: return
        if self.slow_cci[-1] < self.SLOW_CCI_FLOOR: return

        atr_pct = self.atr_pctile[-1]
        regime = "QUIET" if atr_pct < self.ATR_PCTILE_THRESH else "VOL"

        signal = None; risk_pct = 0

        # Signal 1: CCI (2%)
        if regime == "QUIET": cci_os, cci_rec = self.CCI_OVERSOLD_QUIET, self.CCI_RECOVERY_QUIET
        else: cci_os, cci_rec = self.CCI_OVERSOLD_VOL, self.CCI_RECOVERY_VOL
        if (self.cci_min5[-1] < cci_os and self.cci[-1] > cci_rec and
                (self.cci[-1] - self.cci_prev[-1]) >= self.CCI_VELOCITY):
            signal = "CCI"; risk_pct = self.CCI_RISK

        # Signal 2: Williams %R (1%)
        if signal is None:
            if regime == "QUIET": wr_os, wr_rec = self.WR_OVERSOLD_QUIET, self.WR_RECOVERY_QUIET
            else: wr_os, wr_rec = self.WR_OVERSOLD_VOL, self.WR_RECOVERY_VOL
            if self.wr_min5[-1] < wr_os and self.wr[-1] > wr_rec:
                signal = "WR"; risk_pct = self.WR_RISK

        # Signal 3: ROC percentile (0.5%)
        if signal is None:
            if regime == "QUIET": roc_os, roc_rec = self.ROC_OVERSOLD_QUIET, self.ROC_RECOVERY_QUIET
            else: roc_os, roc_rec = self.ROC_OVERSOLD_VOL, self.ROC_RECOVERY_VOL
            if self.roc_pctile_min[-1] < roc_os and self.roc_pctile_ind[-1] > roc_rec:
                signal = "ROC"; risk_pct = self.ROC_RISK

        # Signal 4: BTC cross-asset (0.5%)
        if signal is None and self.has_btc_cross:
            btc_cci = self.btc_cci_ind[-1]; btc_min = self.btc_cci_min5_ind[-1]; btc_prev = self.btc_cci_prev_ind[-1]
            if (btc_cci == btc_cci and btc_min == btc_min and btc_prev == btc_prev):
                if (btc_min < self.BTC_CCI_OVERSOLD and btc_cci > self.BTC_CCI_RECOVERY and
                    (btc_cci - btc_prev) >= self.BTC_CCI_VELOCITY):
                    signal = "BTC_CROSS"; risk_pct = self.BTC_CROSS_RISK

        # Signal 5: ML (0.5%)
        if signal is None and self.has_ml:
            ml_p = self.ml_prob[-1]
            if ml_p == ml_p and ml_p > self.ML_THRESHOLD:
                signal = "ML"; risk_pct = self.ML_RISK

        if signal is None: return

        atr_val = self.atr[-1]
        stop_dist = self.STOP_MULT * atr_val
        if stop_dist <= 0: return

        raw_size = risk_pct / (stop_dist / price)
        size = max(0.01, min(0.5, raw_size))

        if 0 < size < 1:
            self.buy(size=size)
            self.entry_price = price; self.entry_atr = atr_val
            self.stop_price = price - stop_dist
            self.trail_stop = price - (self.QUIET_TRAIL_START if regime == "QUIET" else self.VOL_TRAIL_START) * atr_val
            self.bars_held = 0; self.units_filled += 1
            self.entry_regime = regime; self.partial_stage = 0; self.entry_signal = signal


# ========== EXECUTION ==========
if __name__ == "__main__":
    DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'
    RESULTS_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results'

    # Load BTC data for cross-asset features
    btc_path = os.path.join(DATA_DIR, 'BTC-USD-4h.csv')
    btc_df = pd.read_csv(btc_path, parse_dates=['datetime'])
    btc_df = btc_df.rename(columns={'datetime':'Date','open':'Open','high':'High','low':'Low','close':'Close','volume':'Volume'})
    btc_df = btc_df.set_index('Date')
    btc_cci = calc_cci(btc_df['High'].values, btc_df['Low'].values, btc_df['Close'].values, 20)
    btc_cci_min5 = btc_cci.rolling(5).min()
    btc_cci_prev = btc_cci.shift(2)
    btc_indicators = pd.DataFrame({
        'BTC_CCI': btc_cci.values, 'BTC_CCI_min5': btc_cci_min5.values, 'BTC_CCI_prev': btc_cci_prev.values
    }, index=btc_df.index)

    # Load SOL data
    sol_path = os.path.join(DATA_DIR, 'SOL-USD-4h.csv')
    sol_df = pd.read_csv(sol_path, parse_dates=['datetime'])
    sol_df = sol_df.rename(columns={'datetime':'Date','open':'Open','high':'High','low':'Low','close':'Close','volume':'Volume'})
    sol_df = sol_df.set_index('Date')
    sol_df = sol_df[['Open','High','Low','Close','Volume']].dropna()
    sol_df = sol_df.join(btc_indicators, how='left')
    sol_df['BTC_CCI'] = sol_df['BTC_CCI'].fillna(0)
    sol_df['BTC_CCI_min5'] = sol_df['BTC_CCI_min5'].fillna(0)
    sol_df['BTC_CCI_prev'] = sol_df['BTC_CCI_prev'].fillna(0)

    # === ML PIPELINE (SOL only) ===
    if HAS_ML:
        print("\n" + "="*60)
        print("  ML PIPELINE: XGBoost Walk-Forward on SOL-4h")
        print("="*60)

        features = engineer_features(sol_df, btc_cci_data=btc_indicators)
        valid_feat = features.notna().all(axis=1).sum()
        print(f"\n  Features: {features.shape[1]} cols, {valid_feat} valid rows of {len(features)}")

        labels = generate_labels(sol_df)
        valid_lab = labels.notna().sum()
        pos_rate = labels[labels.notna()].mean()
        print(f"  Labels: {int(valid_lab)} valid, positive rate: {pos_rate:.3f}")

        predictions, wf_log, model = walk_forward_predict(features, labels)

        print(f"\n  Walk-forward results:")
        for entry in wf_log:
            print(f"    W{entry['window']}: train={entry['train']}, test={entry['test']}, "
                  f"OOS_acc={entry['acc']:.3f}, pos_rate={entry['pos_rate']:.3f}")

        pred_valid = predictions.notna()
        if pred_valid.sum() > 0:
            both_valid = pred_valid & labels.notna()
            if both_valid.sum() > 0:
                oos_preds = (predictions[both_valid] > 0.5).astype(int)
                oos_labels = labels[both_valid].astype(int)
                oos_acc = (oos_preds == oos_labels).mean()
                print(f"\n  Overall OOS accuracy: {oos_acc:.3f} ({both_valid.sum()} bars)")

            if model is not None:
                imp = pd.Series(model.feature_importances_, index=features.columns).sort_values(ascending=False)
                print(f"\n  Top 10 features (last model):")
                for f, v in imp.head(10).items():
                    print(f"    {f}: {v:.4f}")

            for thresh in [0.55, 0.60, 0.65, 0.70, 0.75]:
                n_fires = (predictions > thresh).sum()
                print(f"  ML fires at >{thresh:.2f}: {n_fires} bars")

        sol_df['ML_prob'] = predictions.fillna(0)  # 0 < threshold, prevents backtesting.py data trimming

    # === BACKTEST ALL ASSETS ===
    files = sorted(glob.glob(os.path.join(DATA_DIR, '*4h*.csv')))
    all_results = []

    for fpath in files:
        fname = os.path.basename(fpath)
        asset = fname.replace('.csv', '')
        is_btc = 'BTC' in asset
        is_sol = 'SOL' in asset

        print(f"\n{'='*60}")
        print(f"  BACKTESTING: MLEntrySignal on {asset}")
        print(f"{'='*60}")

        if is_sol:
            df = sol_df
        else:
            df = pd.read_csv(fpath, parse_dates=['datetime'])
            df = df.rename(columns={'datetime':'Date','open':'Open','high':'High','low':'Low','close':'Close','volume':'Volume'})
            df = df.set_index('Date')
            df = df[['Open','High','Low','Close','Volume']].dropna()
            if not is_btc:
                df = df.join(btc_indicators, how='left')
                df['BTC_CCI'] = df['BTC_CCI'].fillna(0)
                df['BTC_CCI_min5'] = df['BTC_CCI_min5'].fillna(0)
                df['BTC_CCI_prev'] = df['BTC_CCI_prev'].fillna(0)

        bt = Backtest(df, MLEntrySignal, cash=1_000_000, commission=0.001, exclusive_orders=False)
        stats = bt.run()
        print(stats)

        all_results.append({
            'Strategy': 'CB40_S1_MLEntrySignal', 'Batch': 40, 'Asset': asset,
            'Return%': round(stats['Return [%]'], 2),
            'Sharpe': round(stats['Sharpe Ratio'], 4) if pd.notna(stats['Sharpe Ratio']) else 0,
            'MaxDD%': round(stats['Max. Drawdown [%]'], 2),
            'Trades': stats['# Trades'],
            'WinRate%': round(stats['Win Rate [%]'], 2) if pd.notna(stats['Win Rate [%]']) else 0,
            'Expectancy%': round(stats['Expectancy [%]'], 2) if pd.notna(stats['Expectancy [%]']) else 0
        })

    results_df = pd.DataFrame(all_results)
    csv_path = os.path.join(RESULTS_DIR, 'backtest_stats.csv')
    if os.path.exists(csv_path):
        results_df.to_csv(csv_path, mode='a', header=False, index=False)
    else:
        results_df.to_csv(csv_path, index=False)

    print("\n\n=== SUMMARY ===")
    for r in all_results:
        print(f"  {r['Asset']}: Ret={r['Return%']:.1f}%, S={r['Sharpe']:.2f}, DD={r['MaxDD%']:.1f}%, "
              f"Trades={r['Trades']}, WR={r['WinRate%']:.1f}%")
