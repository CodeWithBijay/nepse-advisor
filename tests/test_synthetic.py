"""Sanity tests: the test harness must find nothing in noise and find a planted edge."""
import sys
sys.path.insert(0, "src")
import numpy as np
from data import load_panel
from backtest import run, summarize, verdict

def main(folder):
    panel = load_panel(folder)
    null = summarize(run(panel, shuffle=True, rng=np.random.default_rng(1)))
    plant = summarize(run(panel, planted=1.5))
    print("NULL    verdict:", verdict(null), "t=%.2f" % null["learned"]["t_stat"], "IC=%.3f" % null["learned"]["mean_ic"])
    print("PLANTED verdict:", verdict(plant), "t=%.2f" % plant["learned"]["t_stat"], "IC=%.3f" % plant["learned"]["mean_ic"])
    assert verdict(null) in ("no reliable edge", "weak edge") and null["learned"]["t_stat"] < 2.5, "null test found a fake edge"
    assert verdict(plant) in ("edge", "weak edge"), "planted edge was not detected"
    print("PASS")

if __name__ == "__main__":
    main(sys.argv[1])
