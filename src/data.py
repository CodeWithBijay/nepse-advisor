"""Load and clean NEPSE daily history.

Source: one CSV per company (columns published_date, open, high, low, close,
per_change, traded_quantity, traded_amount). `per_change` is the exchange's own
daily % change, which already accounts for bonus/right-share price adjustments,
so we build an adjusted price index from it instead of from raw closes.
"""
import glob
import os

import numpy as np
import pandas as pd

MAX_DAILY_MOVE = 10.5   # NEPSE circuit limit is 10%; anything bigger is bad data


def load_panel(folder):
    """Return dict of wide tables (dates x symbols): ret, px, vol, turn."""
    frames = []
    for f in sorted(glob.glob(os.path.join(folder, "*.csv"))):
        d = pd.read_csv(f, parse_dates=["published_date"])
        d["sym"] = os.path.basename(f)[:-4]
        frames.append(d)
    d = pd.concat(frames, ignore_index=True)
    d = d.drop_duplicates(["sym", "published_date"])
    d["per_change"] = pd.to_numeric(d["per_change"], errors="coerce")
    d.loc[~np.isfinite(d["per_change"]) | (d["per_change"].abs() > MAX_DAILY_MOVE), "per_change"] = np.nan
    d = d[d["published_date"] >= "2012-01-01"]
    ret = d.pivot(index="published_date", columns="sym", values="per_change") / 100.0
    vol = d.pivot(index="published_date", columns="sym", values="traded_quantity")
    turn = d.pivot(index="published_date", columns="sym", values="traded_amount")
    close = d.pivot(index="published_date", columns="sym", values="close")
    ret = ret.sort_index()
    px = (1 + ret.fillna(0)).cumprod()
    px = px.where(ret.notna() | px.shift(1).notna())  # keep NaN before first trade
    return {"ret": ret, "px": px, "vol": vol.reindex(ret.index), "turn": turn.reindex(ret.index),
            "close": close.reindex(ret.index)}


def freshness(panel, today, max_age_days=5):
    """Stop the daily job if the newest row is older than max_age_days."""
    last = panel["ret"].index.max()
    age = (pd.Timestamp(today) - last).days
    return last, age, age <= max_age_days
