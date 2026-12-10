import sys, json
sys.path.insert(0, "src")
import numpy as np
from data import load_panel
from backtest import run, summarize, verdict

folder = sys.argv[1]
panel = load_panel(folder)
print("symbols", panel["ret"].shape[1], "dates", len(panel["ret"]), panel["ret"].index.max().date())
res = run(panel)
st = summarize(res)
print(json.dumps(st, indent=1, default=float))
print("VERDICT:", verdict(st))
res.to_csv("data/backtest_periods.csv")
