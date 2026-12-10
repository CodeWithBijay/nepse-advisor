"""Walk-forward test of the price/volume model, net of costs and tax.

Design (kept deliberately simple, so it is hard to fool ourselves):
- Target: each stock's return over the next HOLD trading days.
- Models compared: market (equal weight of liquid stocks), momentum rule,
  the app's default hand-set weights, and weights learned by ridge regression.
- Learned model is refit every REFIT days using only rows whose outcome was
  already known at the time (purge gap = HOLD days).
- Portfolio: every HOLD days buy the top N liquid stocks by score, sell after
  HOLD days. Costs: ROUND_TRIP of the traded value. Tax: 7.5% of net gain per trade.
"""
import numpy as np
import pandas as pd

from features import DEFAULT_W, FACTORS, factor_readings, rules_score

HOLD = 10
REFIT = 63
TOP_N = 10
ROUND_TRIP = 0.008      # ~0.4% broker+fees each way (editable, conservative)
CGT = 0.075
MIN_TURNOVER = 1_000_000  # Rs, median daily over last 60 days


def build(panel):
    px, vol, turn = panel["px"], panel["vol"], panel["turn"]
    f = factor_readings(px, vol)
    liquid = turn.rolling(60, min_periods=40).median() >= MIN_TURNOVER
    fwd = px.shift(-HOLD) / px - 1
    mom20 = px.pct_change(20)
    return f, liquid, fwd, mom20


def _rank_scale(df):
    r = df.rank(axis=1, pct=True)
    return (r - 0.5) * 2


def net_return(gross):
    """Apply costs and tax to a gross per-trade return array."""
    r = gross - ROUND_TRIP
    return np.where(r > 0, r * (1 - CGT), r)


def run(panel, start="2016-01-01", seed_noise=None, planted=None, shuffle=False, rng=None):
    f, liquid, fwd, mom20 = build(panel)
    if planted is not None:           # synthetic planted edge: leak a share of the future into the 'trend' reading
        f = dict(f)
        f["trend"] = (f["trend"] + planted * _rank_scale(fwd).fillna(0)).clip(-3, 3)
    if shuffle:                       # synthetic null: destroy any link to the future
        rng = rng or np.random.default_rng(0)
        fwd = fwd.apply(lambda row: pd.Series(rng.permutation(row.values), index=row.index), axis=1)
    dates = fwd.index
    X = {k: _rank_scale(f[k].where(liquid)) for k in FACTORS}
    y = _rank_scale(fwd.where(liquid))
    _, default_score = rules_score({k: X[k] for k in FACTORS})
    test_dates = [d for d in dates if d >= pd.Timestamp(start)]
    rows, ics, w = [], [], None
    last_fit = None
    for i, d in enumerate(test_dates):
        pos = dates.get_loc(d)
        if last_fit is None or pos - last_fit >= REFIT:
            hi = pos - HOLD  # purge: only outcomes known by now
            lo = max(0, hi - 5 * 252)
            idx = dates[lo:hi:3]
            xs = np.concatenate([np.column_stack([X[k].loc[idx].values.ravel() for k in FACTORS])], axis=0)
            ys = y.loc[idx].values.ravel()
            ok = np.isfinite(xs).all(axis=1) & np.isfinite(ys)
            A, b = xs[ok], ys[ok]
            lam = 0.1 * len(b)
            w = np.linalg.solve(A.T @ A + lam * np.eye(len(FACTORS)), A.T @ b)
            last_fit = pos
        if i % HOLD != 0 or pos + HOLD >= len(dates):
            continue
        row_ok = liquid.loc[d] & fwd.loc[d].notna()
        if row_ok.sum() < 30:
            continue
        xr = np.column_stack([X[k].loc[d].fillna(0).values for k in FACTORS])
        learned = pd.Series(xr @ w, index=px_cols(panel))
        scores = {
            "learned": learned,
            "default": default_score.loc[d],
            "momentum": mom20.loc[d],
        }
        res = {"date": d, "market": float(fwd.loc[d][row_ok].mean())}
        for name, sc in scores.items():
            s = sc[row_ok].dropna()
            top = s.nlargest(TOP_N).index
            res[name] = float(fwd.loc[d, top].mean())
            res[name + "_net"] = float(net_return(fwd.loc[d, top].values).mean())
            ic = pd.concat([s, fwd.loc[d][row_ok]], axis=1).dropna().corr(method="spearman").iloc[0, 1]
            res[name + "_ic"] = ic
        res["market_net"] = float(net_return(fwd.loc[d][row_ok].values).mean())
        rows.append(res)
    return pd.DataFrame(rows).set_index("date")


def px_cols(panel):
    return panel["px"].columns


def summarize(res):
    """Per-period stats vs the market, plus a plain verdict."""
    out = {}
    n = len(res)
    for m in ["learned", "default", "momentum"]:
        ex = res[m + "_net"] - res["market_net"]
        t = ex.mean() / (ex.std(ddof=1) / np.sqrt(n)) if n > 2 and ex.std() > 0 else float("nan")
        out[m] = {
            "periods": n,
            "avg_net_per_period": res[m + "_net"].mean(),
            "avg_market_net": res["market_net"].mean(),
            "avg_excess": ex.mean(),
            "t_stat": t,
            "hit_rate": float((ex > 0).mean()),
            "mean_ic": res[m + "_ic"].mean(),
        }
    return out


def verdict(stats, min_periods=60):
    """edge / weak edge / no reliable edge / not enough data."""
    s = stats["learned"]
    if s["periods"] < min_periods:
        return "not enough data"
    better_than_baselines = s["avg_excess"] > 0 and s["avg_excess"] > stats["momentum"]["avg_excess"]
    if better_than_baselines and s["t_stat"] >= 2.5:
        return "edge"
    if better_than_baselines and s["t_stat"] >= 1.5:
        return "weak edge"
    return "no reliable edge"
