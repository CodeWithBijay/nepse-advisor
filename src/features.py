"""Price/volume factor readings, each scaled to roughly [-1, 1] (+ = bullish).

Only factors that exist in daily history are here. Order-book demand, news,
sector and events cannot be backtested from history, so they are not part of
the tested model (see README)."""
import numpy as np
import pandas as pd

FACTORS = ["trend", "rsi", "macd", "volume", "range"]
# Default weights from the app design (price/volume part only).
DEFAULT_W = {"trend": 18, "rsi": 12, "macd": 12, "volume": 8, "range": 8}


def _rsi(px, n=14):
    d = px.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def factor_readings(px, vol):
    sma50 = px.rolling(50, min_periods=40).mean()
    trend = ((px / sma50 - 1) * 5).clip(-1, 1)
    rsi = ((50 - _rsi(px)) / 50).clip(-1, 1)          # oversold = bullish (mean reversion reading)
    ema12, ema26 = px.ewm(span=12, adjust=False).mean(), px.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    hist = macd - macd.ewm(span=9, adjust=False).mean()
    macd_f = (hist / px * 50).clip(-1, 1)
    v20, v60 = vol.rolling(20, min_periods=15).mean(), vol.rolling(60, min_periods=40).mean()
    ret1 = px.pct_change(5)
    volume = (np.log((v20 / v60).replace(0, np.nan)) * np.sign(ret1)).clip(-1, 1)
    hi, lo = px.rolling(60, min_periods=40).max(), px.rolling(60, min_periods=40).min()
    rng = (-(2 * (px - lo) / (hi - lo).replace(0, np.nan) - 1)).clip(-1, 1)  # near low = bullish reading
    return {"trend": trend, "rsi": rsi, "macd": macd_f, "volume": volume, "range": rng}


def rules_score(f, weights=DEFAULT_W):
    """Weighted raw score in [-100, 100] then mapped to 1..10 like the app."""
    tw = sum(weights.values())
    raw = sum(weights[k] * f[k].fillna(0) for k in weights) * 100 / tw
    return raw, 1 + 9 * (raw + 100) / 200
