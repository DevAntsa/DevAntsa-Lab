"""BB34 Test 2: XGBoost walk-forward ML veto gate on bull entries (SOL + BTC)."""
import pandas as pd, numpy as np, os, importlib.util, warnings
warnings.filterwarnings('ignore')
from backtesting import Backtest, Strategy
from xgboost import XGBClassifier

STRAT_DIR = r'C:\Users\user\MoneyGlich\DevAntsa-Lab\DevAntsa_Lab\RBI_Agents\RBI_Regular\Claude_RBI_results_bull\strategies'
DATA_DIR = r'C:\Users\user\MoneyGlich\moon-dev-ai-agents\DevAntsa_Lab\RBI_Agents\RBI_FullData\rbi_full_data'


def build_features(df):
    """Build OHLCV features for ML model."""
    f = pd.DataFrame(index=df.index)
    c, h, l, v = df['Close'], df['High'], df['Low'], df['Volume']

    # Returns
    for p in [1, 2, 4, 6, 12, 24]:
        f[f'ret_{p}'] = c.pct_change(p)

    # Volatility
    f['atr_14'] = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1).rolling(14).mean() / c
    f['atr_50'] = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1).rolling(50).mean() / c
    f['atr_ratio'] = f['atr_14'] / f['atr_50'].clip(lower=1e-10)

    # Volume
    f['vol_sma20'] = v.rolling(20).mean()
    f['vol_ratio'] = v / f['vol_sma20'].clip(lower=1)
    f['vol_ratio_5'] = v.rolling(5).mean() / f['vol_sma20'].clip(lower=1)

    # Price position
    sma200 = c.rolling(200).mean()
    sma50 = c.rolling(50).mean()
    f['price_vs_sma200'] = (c - sma200) / sma200.clip(lower=1e-10)
    f['price_vs_sma50'] = (c - sma50) / sma50.clip(lower=1e-10)
    f['sma50_vs_sma200'] = (sma50 - sma200) / sma200.clip(lower=1e-10)

    # Momentum
    f['rsi_14'] = _calc_rsi(c, 14)
    f['mom_12'] = c / c.shift(12) - 1
    f['mom_24'] = c / c.shift(24) - 1

    # Candle features
    body = (c - df['Open']).abs()
    wick_upper = h - pd.concat([c, df['Open']], axis=1).max(axis=1)
    wick_lower = pd.concat([c, df['Open']], axis=1).min(axis=1) - l
    f['body_ratio'] = body / (h - l).clip(lower=1e-10)
    f['upper_wick'] = wick_upper / (h - l).clip(lower=1e-10)
    f['lower_wick'] = wick_lower / (h - l).clip(lower=1e-10)

    # Rolling stats
    f['roll_std_20'] = c.pct_change().rolling(20).std()
    f['roll_skew_20'] = c.pct_change().rolling(20).skew()

    # Donchian position
    hh20 = h.rolling(20).max()
    ll20 = l.rolling(20).min()
    f['donchian_pos'] = (c - ll20) / (hh20 - ll20).clip(lower=1e-10)

    return f


def _calc_rsi(close, period=14):
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
    rs = gain / loss.clip(lower=1e-10)
    return 100 - 100 / (1 + rs)


def build_target(df, horizon=6):
    """Target: is the close higher in `horizon` bars? (binary classification)"""
    future_ret = df['Close'].shift(-horizon) / df['Close'] - 1
    return (future_ret > 0).astype(int)


def walk_forward_predict(df, min_train=2000, retrain_step=1000):
    """Expanding window walk-forward XGBoost predictions."""
    features = build_features(df)
    target = build_target(df, horizon=6)

    # Align and drop NaNs from features
    combined = pd.concat([features, target.rename('target')], axis=1)
    combined = combined.dropna()

    X = combined.drop('target', axis=1)
    y = combined['target']

    predictions = pd.Series(np.nan, index=df.index, dtype=float)

    n = len(X)
    if n < min_train + retrain_step:
        print(f"    WARNING: Not enough data ({n} rows after NaN drop, need {min_train + retrain_step})")
        return predictions.fillna(0.5)  # neutral

    model = None
    train_end = min_train

    while train_end < n:
        # Train on expanding window
        X_train = X.iloc[:train_end]
        y_train = y.iloc[:train_end]

        model = XGBClassifier(
            n_estimators=100, max_depth=4, learning_rate=0.1,
            subsample=0.8, colsample_bytree=0.8,
            eval_metric='logloss', verbosity=0, random_state=42
        )
        model.fit(X_train, y_train)

        # Predict next chunk
        pred_end = min(train_end + retrain_step, n)
        X_pred = X.iloc[train_end:pred_end]
        probs = model.predict_proba(X_pred)[:, 1]  # probability of class 1 (up)

        # Store predictions at original index positions
        pred_indices = X.index[train_end:pred_end]
        for idx, prob in zip(pred_indices, probs):
            predictions[idx] = prob

        train_end = pred_end

    # Fill NaN with 0.5 (neutral) -- KEY LESSON from sideways B40
    predictions = predictions.fillna(0.5)

    return predictions


# =============================================
# Build ML veto-gated strategy classes
# =============================================

def load_strat(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, name)


def calc_sma(data, period):
    return pd.Series(data).rolling(period).mean()

def calc_ema(data, period):
    return pd.Series(data).ewm(span=period, adjust=False).mean()

def calc_atr(high, low, close, period=14):
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()

def calc_stoch_k(high, low, close, period=14):
    h_max = pd.Series(high).rolling(period).max()
    l_min = pd.Series(low).rolling(period).min()
    c = pd.Series(close)
    denom = (h_max - l_min).replace(0, 1e-10)
    return ((c - l_min) / denom) * 100

def calc_keltner_upper(close, high, low, ema_period=20, atr_period=14, mult=1.5):
    ema = pd.Series(close).ewm(span=ema_period, adjust=False).mean()
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(atr_period).mean()
    return ema + mult * atr

def calc_prev(data):
    return pd.Series(data).shift(1)

def calc_atr_slow(high, low, close, period=50):
    return calc_atr(high, low, close, period)

def calc_prev_highest_high(high, period):
    return pd.Series(high).shift(1).rolling(period).max()


# =============================================
# Main: Run ML predictions, then backtest with veto
# =============================================

def run_with_veto(strat_name, strat_cls, asset_file, ml_probs, threshold, **extra_params):
    """Run strategy with ML veto: block entries when ml_prob < threshold."""
    df = pd.read_csv(os.path.join(DATA_DIR, asset_file))
    df = df.rename(columns={'datetime': 'Date'})
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.set_index('Date')

    # Inject ML probabilities as a column the strategy can read
    df['ML_Prob'] = ml_probs.values if hasattr(ml_probs, 'values') else ml_probs

    # We need a custom strategy class that wraps the original + veto gate
    # Since backtesting.py doesn't easily support dynamic injection,
    # we'll create wrapper classes

    if strat_name == 'ElasticMultiSignal':
        class VetoElastic(Strategy):
            SMA_TREND = 200; SMA_FAST = 50; ATR_STOP_MULT = 2.5; ATR_PERIOD = 14
            POS_CAP = 0.7; MAX_HOLD = 200; BE_THRESHOLD_R = 1.0
            DEEP_LOSER_BAR = 8; DEEP_LOSER_R = -0.8; MOD_LOSER_BAR = 20; MOD_LOSER_R = 0.0
            TRAIL_HIGH_R = 4.0; TRAIL_HIGH_MULT = 2.0; TRAIL_MID_R = 2.0
            TRAIL_MID_MULT = 2.5; TRAIL_LOW_MULT = 3.0
            STAGE1_R = 1.5; STAGE1_PORTION = 0.20; STAGE2_R = 2.5
            STAGE2_PORTION = 0.25; STAGE3_R = 3.5; STAGE3_PORTION = 0.35
            EMA_PERIOD = 25; ELASTIC_RISK = 0.019; ELASTIC_RISK_HIGH = 0.020
            ELASTIC_RISK_LOW = 0.013; QUALITY_HIGH = 1.0; QUALITY_LOW = 0.5
            STOCH_PERIOD = 14; STOCH_OVERSOLD = 30; STOCH_RECLAIM = 40; STOCH_RISK = 0.013
            KELTNER_EMA = 20; KELTNER_MULT = 1.5; KELTNER_RISK = 0.012
            ML_THRESHOLD = threshold

            def init(self):
                self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
                self.sma_fast = self.I(calc_sma, self.data.Close, self.SMA_FAST)
                self.ema = self.I(calc_ema, self.data.Close, self.EMA_PERIOD)
                self.atr = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
                self.prev_low = self.I(calc_prev, self.data.Low)
                self.prev_close = self.I(calc_prev, self.data.Close)
                self.stoch_k = self.I(calc_stoch_k, self.data.High, self.data.Low, self.data.Close, self.STOCH_PERIOD)
                self.prev_stoch = self.I(calc_prev, self.stoch_k)
                self.keltner_upper = self.I(calc_keltner_upper, self.data.Close, self.data.High, self.data.Low, self.KELTNER_EMA, self.ATR_PERIOD, self.KELTNER_MULT)
                self.prev_keltner = self.I(calc_prev, self.keltner_upper)
                self.entry_price = 0.0; self.stop_price = 0.0; self.trailing_stop = 0.0
                self.bars_held = 0; self.initial_risk = 0.0; self.partial_stage = 0

            def next(self):
                if any(v != v for v in [self.sma_trend[-1], self.sma_fast[-1], self.ema[-1],
                                         self.atr[-1], self.prev_low[-1], self.prev_close[-1],
                                         self.stoch_k[-1], self.prev_stoch[-1],
                                         self.keltner_upper[-1], self.prev_keltner[-1]]):
                    return
                price = self.data.Close[-1]; atr = self.atr[-1]
                if atr <= 0: return

                if self.position:
                    self.bars_held += 1
                    r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
                    if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                        self.stop_price = self.entry_price
                    if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                        self.position.close(portion=self.STAGE1_PORTION); self.partial_stage = 1
                    elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                        self.position.close(portion=self.STAGE2_PORTION); self.partial_stage = 2
                    elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                        self.position.close(portion=self.STAGE3_PORTION); self.partial_stage = 3
                    if r_mult >= self.TRAIL_HIGH_R: trail_dist = self.TRAIL_HIGH_MULT * atr
                    elif r_mult >= self.TRAIL_MID_R: trail_dist = self.TRAIL_MID_MULT * atr
                    else: trail_dist = self.TRAIL_LOW_MULT * atr
                    new_trail = price - trail_dist
                    if new_trail > self.trailing_stop: self.trailing_stop = new_trail
                    effective_stop = max(self.stop_price, self.trailing_stop)
                    exit_reason = None
                    if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R: exit_reason = "deep_loser"
                    elif self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R: exit_reason = "mod_loser"
                    elif price <= effective_stop: exit_reason = "stop"
                    elif self.bars_held >= self.MAX_HOLD: exit_reason = "max_hold"
                    if exit_reason:
                        self.position.close()
                        self.entry_price = 0.0; self.stop_price = 0.0; self.trailing_stop = 0.0
                        self.bars_held = 0; self.initial_risk = 0.0; self.partial_stage = 0
                else:
                    if price <= self.sma_trend[-1]: return
                    if self.sma_fast[-1] <= self.sma_trend[-1]: return
                    # ML VETO GATE
                    ml_prob = self.data.ML_Prob[-1]
                    if ml_prob != ml_prob: ml_prob = 0.5  # NaN -> neutral
                    if ml_prob < self.ML_THRESHOLD: return

                    risk_pct = None
                    elastic_signal = (self.prev_low[-1] < self.ema[-1] and price > self.prev_close[-1] and price > self.ema[-1])
                    if elastic_signal:
                        dip_depth = (self.ema[-1] - self.prev_low[-1]) / atr
                        if dip_depth >= self.QUALITY_HIGH: risk_pct = self.ELASTIC_RISK_HIGH
                        elif dip_depth >= self.QUALITY_LOW: risk_pct = self.ELASTIC_RISK
                        else: risk_pct = self.ELASTIC_RISK_LOW
                    if risk_pct is None:
                        stoch_signal = (self.prev_stoch[-1] < self.STOCH_OVERSOLD and self.stoch_k[-1] > self.STOCH_RECLAIM)
                        if stoch_signal: risk_pct = self.STOCH_RISK
                    if risk_pct is None:
                        keltner_signal = (self.prev_close[-1] <= self.prev_keltner[-1] and price > self.keltner_upper[-1])
                        if keltner_signal: risk_pct = self.KELTNER_RISK

                    if risk_pct is not None:
                        stop_dist = self.ATR_STOP_MULT * atr
                        if stop_dist <= 0: return
                        raw_size = risk_pct / (stop_dist / price)
                        size = max(0.01, min(self.POS_CAP, raw_size))
                        if 0 < size < 1:
                            self.buy(size=size)
                            self.entry_price = price; self.stop_price = price - stop_dist
                            self.trailing_stop = price - self.TRAIL_LOW_MULT * atr
                            self.bars_held = 0; self.initial_risk = stop_dist; self.partial_stage = 0

        strat_to_use = VetoElastic

    elif strat_name == 'DonchianModern':
        class VetoDonchian(Strategy):
            DONCHIAN_PERIOD = 20; SMA_TREND = 200; ATR_STOP_MULT = 2.5; ATR_PERIOD = 14
            POS_CAP = 0.7; MAX_HOLD = 200; BE_THRESHOLD_R = 1.0
            DEEP_LOSER_BAR = 6; DEEP_LOSER_R = -0.8; MOD_LOSER_BAR = 20; MOD_LOSER_R = 0.0
            TRAIL_HIGH_R = 4.0; TRAIL_HIGH_MULT = 2.0; TRAIL_MID_R = 2.0
            TRAIL_MID_MULT = 2.5; TRAIL_LOW_MULT = 3.0
            STAGE1_R = 1.5; STAGE1_PORTION = 0.20; STAGE2_R = 2.5
            STAGE2_PORTION = 0.25; STAGE3_R = 3.5; STAGE3_PORTION = 0.35
            RISK_PCT = 0.011
            ML_THRESHOLD = threshold

            def init(self):
                self.sma_trend = self.I(calc_sma, self.data.Close, self.SMA_TREND)
                self.atr_fast = self.I(calc_atr, self.data.High, self.data.Low, self.data.Close, self.ATR_PERIOD)
                self.atr_slow = self.I(calc_atr_slow, self.data.High, self.data.Low, self.data.Close, 50)
                self.prev_high = self.I(calc_prev_highest_high, self.data.High, self.DONCHIAN_PERIOD)
                self.entry_price = 0.0; self.stop_price = 0.0; self.trailing_stop = 0.0
                self.bars_held = 0; self.initial_risk = 0.0; self.partial_stage = 0

            def next(self):
                if any(v != v for v in [self.sma_trend[-1], self.atr_fast[-1], self.atr_slow[-1], self.prev_high[-1]]):
                    return
                price = self.data.Close[-1]; high = self.data.High[-1]; atr = self.atr_fast[-1]
                if atr <= 0: return

                if self.position:
                    self.bars_held += 1
                    r_mult = (price - self.entry_price) / self.initial_risk if self.initial_risk > 0 else 0
                    if r_mult >= self.BE_THRESHOLD_R and self.stop_price < self.entry_price:
                        self.stop_price = self.entry_price
                    if self.partial_stage < 1 and r_mult >= self.STAGE1_R:
                        self.position.close(portion=self.STAGE1_PORTION); self.partial_stage = 1
                    elif self.partial_stage < 2 and r_mult >= self.STAGE2_R:
                        self.position.close(portion=self.STAGE2_PORTION); self.partial_stage = 2
                    elif self.partial_stage < 3 and r_mult >= self.STAGE3_R:
                        self.position.close(portion=self.STAGE3_PORTION); self.partial_stage = 3
                    if r_mult >= self.TRAIL_HIGH_R: trail_dist = self.TRAIL_HIGH_MULT * atr
                    elif r_mult >= self.TRAIL_MID_R: trail_dist = self.TRAIL_MID_MULT * atr
                    else: trail_dist = self.TRAIL_LOW_MULT * atr
                    new_trail = price - trail_dist
                    if new_trail > self.trailing_stop: self.trailing_stop = new_trail
                    effective_stop = max(self.stop_price, self.trailing_stop)
                    exit_reason = None
                    if self.bars_held >= self.DEEP_LOSER_BAR and r_mult < self.DEEP_LOSER_R: exit_reason = "deep_loser"
                    elif self.bars_held >= self.MOD_LOSER_BAR and r_mult <= self.MOD_LOSER_R: exit_reason = "mod_loser"
                    elif price <= effective_stop: exit_reason = "stop"
                    elif self.bars_held >= self.MAX_HOLD: exit_reason = "max_hold"
                    if exit_reason:
                        self.position.close()
                        self.entry_price = 0.0; self.stop_price = 0.0; self.trailing_stop = 0.0
                        self.bars_held = 0; self.initial_risk = 0.0; self.partial_stage = 0
                else:
                    if price <= self.sma_trend[-1]: return
                    if high <= self.prev_high[-1]: return
                    if self.atr_fast[-1] <= self.atr_slow[-1]: return
                    # ML VETO GATE
                    ml_prob = self.data.ML_Prob[-1]
                    if ml_prob != ml_prob: ml_prob = 0.5
                    if ml_prob < self.ML_THRESHOLD: return

                    stop_dist = self.ATR_STOP_MULT * atr
                    if stop_dist <= 0: return
                    raw_size = self.RISK_PCT / (stop_dist / price)
                    size = max(0.01, min(self.POS_CAP, raw_size))
                    if 0 < size < 1:
                        self.buy(size=size)
                        self.entry_price = price; self.stop_price = price - stop_dist
                        self.trailing_stop = price - self.TRAIL_LOW_MULT * atr
                        self.bars_held = 0; self.initial_risk = stop_dist; self.partial_stage = 0

        strat_to_use = VetoDonchian
    else:
        raise ValueError(f"Unknown strategy: {strat_name}")

    bt = Backtest(df, strat_to_use, cash=1_000_000, commission=0.0005, exclusive_orders=False)
    s = bt.run()
    ret = s['Return [%]']
    sharpe = s['Sharpe Ratio'] if s['Sharpe Ratio'] == s['Sharpe Ratio'] else 0
    dd = s['Max. Drawdown [%]']
    trades = s['# Trades']
    wr = s['Win Rate [%]'] if s['Win Rate [%]'] == s['Win Rate [%]'] else 0
    sn = min(max(sharpe, 0), 3.0) / 3.0
    rn = min(max(ret, 0), 200.0) / 200.0
    dn = 1.0 - min(abs(dd), 50.0) / 50.0
    wn = min(max(wr, 0), 100.0) / 100.0
    comp = (0.40 * sn + 0.30 * rn + 0.20 * dn + 0.10 * wn) * 100
    return sharpe, ret, dd, trades, wr, comp


# =============================================
# MAIN
# =============================================
if __name__ == "__main__":
    print("=" * 100)
    print("ML VETO GATE -- XGBoost Walk-Forward on Bull Strategies")
    print("=" * 100)

    for asset_file, strat_name in [('SOL-USD-4h.csv', 'ElasticMultiSignal'),
                                    ('BTC-USD-4h.csv', 'DonchianModern')]:
        asset = asset_file.replace('.csv', '')
        print(f"\n{'='*80}")
        print(f"  {asset} -- {strat_name}")
        print(f"{'='*80}")

        # Step 1: Build walk-forward ML predictions
        print(f"  Building walk-forward XGBoost predictions (min_train=2000, retrain=1000)...")
        df = pd.read_csv(os.path.join(DATA_DIR, asset_file))
        df = df.rename(columns={'datetime': 'Date'})
        df['Date'] = pd.to_datetime(df['Date'])
        df = df.set_index('Date')

        ml_probs = walk_forward_predict(df, min_train=2000, retrain_step=1000)

        # Stats on ML predictions
        valid_probs = ml_probs[ml_probs != 0.5]
        print(f"  ML predictions: {len(valid_probs)} valid, {(ml_probs == 0.5).sum()} neutral (0.5)")
        if len(valid_probs) > 0:
            print(f"  ML prob range: [{valid_probs.min():.3f}, {valid_probs.max():.3f}], mean={valid_probs.mean():.3f}")
            # Base rate
            target = build_target(df, horizon=6)
            valid_target = target.dropna()
            base_rate = valid_target.mean()
            print(f"  Base rate (% up in 6 bars): {base_rate*100:.1f}%")
            # OOS accuracy (only on bars with valid predictions)
            oos_mask = ml_probs.notna() & (ml_probs != 0.5) & target.notna()
            if oos_mask.sum() > 0:
                oos_preds = (ml_probs[oos_mask] > 0.5).astype(int)
                oos_actual = target[oos_mask].astype(int)
                accuracy = (oos_preds == oos_actual).mean()
                print(f"  OOS accuracy: {accuracy*100:.1f}% (base rate: {base_rate*100:.1f}%)")

        # Step 2: Sweep thresholds
        print(f"\n  Threshold sweep:")
        print(f"  {'Threshold':>10s} | {'S':>5s} {'Ret':>8s} {'DD':>7s} {'T':>4s} {'WR':>5s} {'Comp':>5s}")
        print(f"  {'-'*55}")

        results = {}
        for th in [0.0, 0.40, 0.42, 0.44, 0.46, 0.48, 0.50, 0.52, 0.54, 0.56, 0.58, 0.60]:
            try:
                s, ret, dd, t, wr, comp = run_with_veto(strat_name, None, asset_file, ml_probs, th)
                results[th] = (s, ret, dd, t, wr, comp)
                flag = " <-- baseline" if th == 0.0 else ""
                print(f"  {th:>10.2f} | {s:5.2f} {ret:+7.1f}% {dd:6.2f}% {t:4d} {wr:4.1f}% {comp:5.1f}{flag}")
            except Exception as e:
                print(f"  {th:>10.2f} | ERROR: {e}")

        # Check for cliffs (>5 comp drop in 0.02 threshold change)
        print(f"\n  Cliff detection (>5 comp drop per 0.02 step):")
        thresholds = sorted(results.keys())
        has_cliff = False
        for i in range(1, len(thresholds)):
            delta_th = thresholds[i] - thresholds[i-1]
            if delta_th <= 0.025:
                comp_drop = results[thresholds[i-1]][5] - results[thresholds[i]][5]
                if comp_drop > 5:
                    print(f"    CLIFF at {thresholds[i-1]:.2f}->{thresholds[i]:.2f}: comp {results[thresholds[i-1]][5]:.1f}->{results[thresholds[i]][5]:.1f} ({comp_drop:+.1f})")
                    has_cliff = True
        if not has_cliff:
            print(f"    No cliffs detected -- smooth degradation")

        # Check robustness: best threshold +/- 0.02
        if results:
            best_th = max(results, key=lambda k: results[k][5] if k > 0 else -999)
            best_comp = results[best_th][5]
            baseline_comp = results.get(0.0, (0,0,0,0,0,0))[5]
            print(f"\n  Best threshold: {best_th:.2f} (comp={best_comp:.1f} vs baseline={baseline_comp:.1f})")
            nearby = [th for th in results if abs(th - best_th) <= 0.02 and th > 0]
            if len(nearby) >= 2:
                nearby_comps = [results[th][5] for th in nearby]
                spread = max(nearby_comps) - min(nearby_comps)
                print(f"  Robustness (±0.02): comps {[f'{c:.1f}' for c in nearby_comps]}, spread={spread:.1f}")
                if spread > 5:
                    print(f"  WARNING: Fragile -- spread > 5 comp in ±0.02 range")
                else:
                    print(f"  OK -- smooth within ±0.02")

    print(f"\n{'='*100}")
    print("DONE")
