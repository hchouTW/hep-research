"""Toys for the uncertainties and the verdict of the log-odds table (card, row R3).
Usage: coverage_toys.py PLUGIN_ROOT OUT.json CASE_NUMBER TOYS   |   coverage_toys.py --judge OUT.json RESULT.json...

Events pass a selection, so the raw number of each class is Poisson. x is normal with mean 1.2 (signal) or 0 (background),
hence the true log-odds are 1.2 x - 0.72 + logit(prior). Weights set the prior. Each toy has a fit sample of the same size.
"""
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np

PRIORS, KINDS, SIGNALS = (0.5, 1e-3, 1e-5), ("unit", "spread", "signed"), (100, 1000, 10000)
CASES = [(p, k, n) for p in PRIORS for k in KINDS for n in SIGNALS]
SEED = 20261228


def sample(rng, prior, kind, signals, backgrounds=10000):
    y = np.r_[np.ones(rng.poisson(signals)), np.zeros(rng.poisson(backgrounds))].astype(int)
    z = 1.2 * (rng.normal(size=y.size) + 1.2 * y) - 0.72 + math.log(prior / (1 - prior))
    w = np.where(y == 1, prior / signals, (1 - prior) / backgrounds)
    if kind == "spread":
        w = w * rng.lognormal(-0.125, 0.5, y.size)
    if kind == "signed":
        w = w * np.where(rng.random(y.size) < 0.15, -1, 1) / 0.7
    return z, y, w


def study(cal, number, toys):
    prior, kind, signals = CASES[number]
    offsets, bins, found = [], [], {"biased_when_calibrated": 0, "shift_found": 0, "judged": 0, "improved": 0, "worse": 0,
                                    "inconclusive_outcome": 0, "platt_refused": 0, "compatible": 0}
    detectable = None
    for toy in range(toys):
        rng = np.random.default_rng([SEED, number, toy])
        zf, yf, wf = sample(rng, prior, kind, signals)
        z, y, w = sample(rng, prior, kind, signals)
        entries = [cal.effective_entries(w[y == c]) for c in (1, 0)]
        edges = cal.log_odds_edges(zf, yf, wf, entries)
        table = cal.log_odds_table(z, y, w, edges)
        if table["offset"] is None:
            continue
        found["judged"] += 1
        offsets.append(table["offset"] / table["offset_uncertainty"])
        bins += [r["bias"] / r["uncertainty"] for r in table["bins"] if r["bias"] is not None]
        found["biased_when_calibrated"] += table["verdict"] == "biased"
        found["compatible"] += table["verdict"] == "compatible"
        detectable = detectable or table["detectable_offset"]
        shifted = cal.log_odds_table(z + detectable, y, w, edges + detectable)
        found["shift_found"] += shifted["verdict"] == "biased"
        try:
            line = cal.fit_platt(zf, yf, wf)
        except ValueError:              # signed weights can leave the loss without a minimum
            found["platt_refused"] += 1
            continue
        after = cal.log_odds_table(line["a"] * z + line["b"], y, w,
                                   cal.log_odds_edges(line["a"] * zf + line["b"], yf, wf, entries))
        outcome = cal.log_odds_outcome([table], [after])
        for name in ("improved", "worse"):
            found[name] += outcome == name
        found["inconclusive_outcome"] += outcome == "inconclusive"
    offsets, bins = np.array(offsets), np.array(bins)
    return {"case": number, "prior": prior, "weights": kind, "signals": signals, "toys": toys, "seed": SEED, **found,
            "offset_pull": [offsets.mean(), offsets.std()], "bin_pull": [bins.mean(), bins.std()], "bins_per_toy": len(bins) / toys,
            "detectable_offset": detectable}


def judge(rows):
    for r in rows:
        large = r["signals"] >= 1000
        mean, low, high, alarm = (0.15, 0.9, 1.1, 0.02) if large else (0.25, 0.8, 1.2, 0.03)
        n = r["toys"]
        r["checks"] = {
            "pull_means": max(abs(r["offset_pull"][0]), abs(r["bin_pull"][0])) <= mean,
            "pull_widths": low <= min(r["offset_pull"][1], r["bin_pull"][1]) and max(r["offset_pull"][1], r["bin_pull"][1]) <= high,
            "false_alarms": r["biased_when_calibrated"] / n <= alarm, "shift_found": r["shift_found"] / n >= 0.85,
            "false_outcomes": (r["improved"] + r["worse"]) / n <= 0.05}
        r["ok"] = all(r["checks"].values())
    return rows


if sys.argv[1] == "--judge":
    result = judge([json.loads(Path(p).read_text()) for p in sys.argv[3:]])
    Path(sys.argv[2]).write_text(json.dumps(result, indent=1))
    for r in result:
        print(r["prior"], r["weights"], r["signals"], "ok" if r["ok"] else [k for k, v in r["checks"].items() if not v],
              *(f"{v:.3f}" for v in (*r["offset_pull"], *r["bin_pull"])),
              *(round(r[k] / r["toys"], 4) for k in ("biased_when_calibrated", "shift_found", "improved", "worse", "compatible")))
    sys.exit(not all(r["ok"] for r in result))
spec = importlib.util.spec_from_file_location("calibration", Path(sys.argv[1]) / "skills/hep-ml/assets/calibration.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
Path(sys.argv[2]).write_text(json.dumps(study(module, int(sys.argv[3]), int(sys.argv[4])), indent=1))
