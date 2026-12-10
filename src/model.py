"""Learned models for NEPSE. Cross-sectional: each day, rank stocks by predicted 10-day return.

Features are ranked across stocks each day (so a feature means 'higher or lower than other stocks today'),
which removes market-wide swings and keeps the model simple and stable."""
import numpy as np
import pandas as pd

from features import factor_readings

HOLD = 10
BASE = ["trend", "rsi", "macd", "volume", "range"]
EXTRA = ["mom5", "mom20", "mom60", "vol20", "surge", "dist_high", "rev1"]


def liquid_mask(turn, min_turnover=1_000_000):
    return turn.rolling(60, min_periods=40).median() >= min_turnover


def rank_scale(df):
    return (df.rank(axis=1, pct=True) - 0.5) * 2


def build_features(panel):
    px, vol, turn, ret = panel["px"], panel["vol"], panel["turn"], panel["ret"]
    f = dict(factor_readings(px, vol))
    f["mom5"] = px.pct_change(5)
    f["mom20"] = px.pct_change(20)
    f["mom60"] = px.pct_change(60)
    f["vol20"] = ret.rolling(20, min_periods=15).std()
    f["surge"] = np.log((turn.rolling(20, min_periods=15).mean() / turn.rolling(60, min_periods=40).mean()).replace(0, np.nan))
    f["dist_high"] = px / px.rolling(250, min_periods=120).max() - 1
    f["rev1"] = ret
    return f


def tensor(f, names, liquid):
    X = np.stack([rank_scale(f[k].where(liquid)).values for k in names], axis=2)
    return X   # dates x stocks x features (NaN where unknown)


def target(px, liquid):
    fwd = px.shift(-HOLD) / px - 1
    return fwd, rank_scale(fwd.where(liquid)).values


def fit_ridge(A, b, lam_frac=0.1):
    lam = lam_frac * len(b)
    w = np.linalg.solve(A.T @ A + lam * np.eye(A.shape[1]), A.T @ b)
    return lambda X: np.nan_to_num(X, nan=0.0) @ w, w


def fit_gbm(A, b):
    from sklearn.ensemble import HistGradientBoostingRegressor
    m = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=120, min_samples_leaf=400,
                                      l2_regularization=10.0, random_state=0)
    m.fit(A, b)
    return lambda X: m.predict(np.nan_to_num(X, nan=0.0).reshape(-1, X.shape[-1])).reshape(X.shape[:-1]), None


def train_rows(X, Y, lo, hi, step=3):
    idx = np.arange(lo, hi, step)
    A = X[idx].reshape(-1, X.shape[2]); b = Y[idx].reshape(-1)
    ok = np.isfinite(A).all(axis=1) & np.isfinite(b)
    return np.nan_to_num(A[ok]), b[ok]
