"""Does the number of terms in the fit sample tell when a map is not determined? (review 2, Q2-R2-1)
Usage: fit_sample_terms.py PLUGIN_ROOT OUT.json TOYS [SHARE OF]

Calibrated scores as in coverage_toys.py, positive weights. The error of a map is the factor by which it changes the odds of an
event at the mean of the signal, where the true factor is 1. No evaluation sample enters.
"""
import importlib.util
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("calibration", Path(sys.argv[1]) / "skills/hep-ml/assets/calibration.py")
cal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cal)
np.seterr(over="ignore")
rows = []
share, of = map(int, sys.argv[4:6] or (0, 1))
cases = [*itertools.product((1.2, 2, 3, 4, 5, 6), (0.5, 1e-2, 1e-3, 1e-5), (10000,)), (1.2, 0.5, 300), (3, 0.5, 300)]
for number, (separation, prior, signals) in list(enumerate(cases))[share::of]:
    middle = separation ** 2 / 2 + math.log(prior / (1 - prior))
    found = {"platt": [], "temperature": [], "offset_alone": []}
    refused = 0
    for toy in range(int(sys.argv[3])):
        rng = np.random.default_rng([20270202, number, toy])
        y = np.r_[np.ones(rng.poisson(signals)), np.zeros(rng.poisson(10000))].astype(int)
        z = separation * (rng.normal(size=y.size) + separation * y) - separation ** 2 / 2 + math.log(prior / (1 - prior))
        w = np.where(y == 1, prior / signals, (1 - prior) / 10000)
        try:
            line, value = cal.fit_platt(z, y, w), cal.fit_temperature(z, y, w)["temperature"]
        except ValueError:
            refused += 1
            continue
        shift = cal.log_odds_offset(z, y, w)[0]
        for method, a, b in (("platt", line["a"], line["b"]), ("temperature", 1 / value, 0.0), ("offset_alone", 1.0, -shift)):
            terms = cal.fit_sample_terms((z, a * z + b), y, w)
            found[method].append(({"platt": min(terms.values()), "temperature": terms["slope"], "offset_alone": terms["offset"]}[method], abs(a * middle + b - middle)))
    row = {"separation": separation, "prior": prior, "signals": signals, "fit_refused": refused}
    for method, pairs in found.items():
        terms, errors = np.array(pairs).T
        row[method] = {"terms_10_50_90": np.quantile(terms, (0.1, 0.5, 0.9)).tolist(), "warned": float(np.mean(terms < cal.MIN_ENTRIES)),
                       "odds_error_50_90": np.exp(np.minimum(np.quantile(errors, (0.5, 0.9)), 700)).tolist()}
    rows.append(row)
    print(separation, prior, signals, *(f"{m}: terms {row[m]['terms_10_50_90'][1]:.3g} warned {row[m]['warned']:.2f} odds error "
                                        "{:.3g} {:.3g}".format(*row[m]["odds_error_50_90"]) for m in found), flush=True)
Path(sys.argv[2]).write_text(json.dumps({"limit": cal.MIN_ENTRIES, "toys": int(sys.argv[3]), "rows": rows}, indent=1))
