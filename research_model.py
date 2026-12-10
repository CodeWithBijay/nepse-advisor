"""Compare candidate models fairly. Candidates are chosen on the DEVELOPMENT period only.
The HOLDOUT period is looked at once, for the chosen model, so we cannot fool ourselves."""
import sys, json
sys.path.insert(0, "src")
import numpy as np, pandas as pd
from data import load_panel
from model import *
from backtest import net_return, TOP_N, REFIT

folder = sys.argv[1]
DEV_START, HOLD_START = "2016-01-01", "2023-01-01"
panel = load_panel(folder)
px = panel["px"]; dates = px.index
liq = liquid_mask(panel["turn"])
f = build_features(panel)
fwd, Y = target(px, liq)
fwdv = fwd.values; liqv = liq.values
sets = {"rules5": BASE, "extended": BASE + EXTRA}
Xs = {k: tensor(f, v, liq) for k, v in sets.items()}

def walk(Xt, fit, start, end=None):
    rows, fn, last = [], None, None
    ds = [i for i, d in enumerate(dates) if d >= pd.Timestamp(start) and (end is None or d < pd.Timestamp(end))]
    for j, i in enumerate(ds):
        if fn is None or i - last >= REFIT:
            A, b = train_rows(Xt, Y, max(0, i - HOLD - 5 * 252), i - HOLD)
            fn, _ = fit(A, b); last = i
        if j % HOLD or i + HOLD >= len(dates): continue
        ok = liqv[i] & np.isfinite(fwdv[i])
        if ok.sum() < 30: continue
        sc = np.where(ok, fn(Xt[i]), -9)
        top = np.argsort(-sc)[:TOP_N]
        mk = net_return(fwdv[i][ok]).mean()
        ic = pd.Series(sc[ok]).corr(pd.Series(fwdv[i][ok]), method="spearman")
        rows.append((dates[i], net_return(fwdv[i][top]).mean() - mk, ic, mk))
    r = pd.DataFrame(rows, columns=["date", "excess", "ic", "market"]).set_index("date")
    return r

def stat(r):
    n = len(r); t = r.excess.mean() / (r.excess.std(ddof=1) / np.sqrt(n)) if n > 2 else float("nan")
    tic = r.ic.mean() / (r.ic.std(ddof=1) / np.sqrt(n)) if n > 2 else float("nan")
    return dict(n=int(n), excess=float(round(r.excess.mean() * 100, 2)), t=float(round(t, 2)), ic=float(round(r.ic.mean(), 3)), ic_t=float(round(tic, 2)), hit=float(round((r.excess > 0).mean(), 2)))

cands = {"ridge_rules5": ("rules5", fit_ridge), "ridge_extended": ("extended", fit_ridge)}
try:
    import sklearn; cands["gbm_extended"] = ("extended", fit_gbm)
except ImportError:
    print("scikit-learn missing: skipping gbm")
print("DEVELOPMENT", DEV_START, "to", HOLD_START, "(excess % per 10 days vs market, after costs/tax)")
dev = {}
for name, (fs, fit) in cands.items():
    dev[name] = walk(Xs[fs], fit, DEV_START, HOLD_START); print(" ", name, stat(dev[name]))
best = max(dev, key=lambda k: dev[k].excess.mean())
print("chosen on development:", best)
fs, fit = cands[best]
h = walk(Xs[fs], fit, HOLD_START)
print("HOLDOUT", HOLD_START, "to now, chosen model only:", stat(h))
print("HOLDOUT baseline ridge_rules5:", stat(walk(Xs["rules5"], fit_ridge, HOLD_START)))
json.dump({"chosen": best, "dev": {k: stat(v) for k, v in dev.items()}, "holdout": stat(h)}, open("data/research.json", "w"), indent=1)

hs = stat(h)
if hs["n"] < 60: verdict = "not enough data"
elif hs["excess"] > 0 and hs["t"] >= 2.5: verdict = "edge"
elif hs["excess"] > 0 and hs["t"] >= 1.5: verdict = "weak edge"
else: verdict = "no reliable edge"
open("data/verdict.txt", "w").write(verdict + "\n")
r = json.load(open("data/research.json")); r["verdict"] = verdict; r["holdout_start"] = HOLD_START
json.dump(r, open("data/research.json", "w"), indent=1)
print("VERDICT (from the untouched holdout):", verdict)
