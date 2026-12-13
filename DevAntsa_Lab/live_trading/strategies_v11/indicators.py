"""
Shared indicator functions for Portfolio v11 strategies.
All functions use raw pandas/numpy for exact backtest equivalence.
Each function matches its backtesting.py source exactly.
"""

from __future__ import annotations
import pandas as pd
import numpy as np


# -- Core indicators (used by most strategies) --------------------------------

def calculate_sma(close: pd.Series, period: int) -> pd.Series:
    return close.rolling(period).mean()


def calculate_ema(close: pd.Series, period: int) -> pd.Series:
    return close.ewm(span=period, adjust=False).mean()


def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    h, l, c = df["High"], df["Low"], df["Close"]
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def calculate_atr_percentile(df: pd.DataFrame, atr_period: int = 14, lookback: int = 100) -> pd.Series:
    atr = calculate_atr(df, atr_period)
    return atr.rolling(lookback).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1])


def calculate_rsi_rolling(close: pd.Series, period: int = 14) -> pd.Series:
    """RSI using simple rolling mean (used by sideways CCI strategies)."""
    delta = close.diff()
    gain = delta.where(delta > 0, 0.0).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))


def calculate_rsi_ewm(close: pd.Series, period: int = 14) -> pd.Series:
    """RSI using EWM (Wilder's smoothing, used by bear/bull strategies)."""
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def calculate_adx_rolling(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """ADX using simple rolling mean (used by sideways CCI strategies)."""
    h, l, c = df["High"], df["Low"], df["Close"]
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    plus_dm = ((h - h.shift(1)).clip(lower=0)).where((h - h.shift(1)) > (l.shift(1) - l), 0)
    minus_dm = ((l.shift(1) - l).clip(lower=0)).where((l.shift(1) - l) > (h - h.shift(1)), 0)
    atr = tr.rolling(period).mean()
    plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    return dx.rolling(period).mean()


def calculate_adx_ewm(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """ADX using Wilder's EWM smoothing (used by bear strategies)."""
    h, l, c = df["High"], df["Low"], df["Close"]
    plus_dm = h.diff().clip(lower=0)
    minus_dm = (-l.diff()).clip(lower=0)
    plus_dm = plus_dm.where(plus_dm > minus_dm, 0)
    minus_dm = minus_dm.where(minus_dm > plus_dm, 0)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / period, min_periods=period).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1 / period, min_periods=period).mean() / atr)
    minus_di = 100 * (minus_dm.ewm(alpha=1 / period, min_periods=period).mean() / atr)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return dx.ewm(alpha=1 / period, min_periods=period).mean()


def calculate_adx_di_ewm(df: pd.DataFrame, period: int = 14):
    """ADX + DI+/DI- using Wilder's EWM. Returns (adx, plus_di, minus_di)."""
    h, l, c = df["High"], df["Low"], df["Close"]
    plus_dm = h.diff().clip(lower=0)
    minus_dm = (-l.diff()).clip(lower=0)
    plus_dm = plus_dm.where(plus_dm > minus_dm, 0)
    minus_dm = minus_dm.where(minus_dm > plus_dm, 0)
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / period, min_periods=period).mean()
    plus_di = 100 * (plus_dm.ewm(alpha=1 / period, min_periods=period).mean() / atr)
    minus_di = 100 * (minus_dm.ewm(alpha=1 / period, min_periods=period).mean() / atr)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = dx.ewm(alpha=1 / period, min_periods=period).mean()
    return adx, plus_di, minus_di


# -- Oscillators ---------------------------------------------------------------

def calculate_cci(df: pd.DataFrame, period: int = 20) -> pd.Series:
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    sma_tp = tp.rolling(period).mean()
    mean_dev = tp.rolling(period).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    return (tp - sma_tp) / (0.015 * mean_dev.clip(lower=0.0001))


def calculate_williams_r(df: pd.DataFrame, period: int = 14) -> pd.Series:
    hh = df["High"].rolling(period).max()
    ll = df["Low"].rolling(period).min()
    return -100 * (hh - df["Close"]) / (hh - ll).clip(lower=0.0001)


def calculate_roc(close: pd.Series, period: int = 10) -> pd.Series:
    return ((close - close.shift(period)) / close.shift(period).clip(lower=0.0001)) * 100


def calculate_roc_percentile(close: pd.Series, roc_period: int = 10, lookback: int = 100) -> pd.Series:
    roc = calculate_roc(close, roc_period)
    return roc.rolling(lookback).apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100, raw=False)


def calculate_stochastic_k(df: pd.DataFrame, period: int = 14) -> pd.Series:
    hh = df["High"].rolling(period).max()
    ll = df["Low"].rolling(period).min()
    denom = (hh - ll).replace(0, 1e-10)
    return ((df["Close"] - ll) / denom) * 100


def calculate_mfi(df: pd.DataFrame, period: int = 14) -> pd.Series:
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    mf = tp * df["Volume"]
    tp_diff = tp.diff()
    pos_mf = mf.where(tp_diff > 0, 0).rolling(period).sum()
    neg_mf = mf.where(tp_diff < 0, 0).rolling(period).sum()
    mr = pos_mf / neg_mf.replace(0, np.nan)
    return 100 - (100 / (1 + mr))


def calculate_tsi(close: pd.Series, r: int = 25, s: int = 13) -> pd.Series:
    diff = close.diff()
    smooth1 = diff.ewm(span=r, min_periods=r, adjust=False).mean()
    smooth2 = smooth1.ewm(span=s, min_periods=s, adjust=False).mean()
    abs_smooth1 = diff.abs().ewm(span=r, min_periods=r, adjust=False).mean()
    abs_smooth2 = abs_smooth1.ewm(span=s, min_periods=s, adjust=False).mean()
    return 100 * (smooth2 / abs_smooth2.replace(0, np.nan))


# -- Channel / band indicators ------------------------------------------------

def calculate_donchian_high(high: pd.Series, period: int = 20) -> pd.Series:
    """Previous bar's rolling max high (for breakout detection)."""
    return high.shift(1).rolling(period).max()


def calculate_keltner_upper(df: pd.DataFrame, ema_period: int = 20,
                            atr_period: int = 14, mult: float = 1.5) -> pd.Series:
    ema = df["Close"].ewm(span=ema_period, adjust=False).mean()
    atr = calculate_atr(df, atr_period)
    return ema + mult * atr


# -- Volume indicators --------------------------------------------------------

def calculate_volume_ratio(volume: pd.Series, lookback: int) -> pd.Series:
    avg = volume.rolling(lookback).mean()
    return volume / avg.replace(0, np.nan)
