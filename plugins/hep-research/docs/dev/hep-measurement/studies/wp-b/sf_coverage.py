#!/usr/bin/env python3
"""Study A of WP-B: tail_extrapolation.py with target sf on toys with a known correction factor (card
docs/dev/hep-measurement/tasks/wp-b.md). Everything is SYNTHETIC.
Run: sf_coverage.py [--toys N] [--seed S] [--out FILE]
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

PLUGIN = Path(__file__).resolve().parents[5]
sys.path[:0] = [str(PLUGIN), str(PLUGIN / "skills" / "hep-statistics" / "scripts")]
import tail_extrapolation as te  # noqa: E402

EDGES = 2.0 ** np.arange(9)
X = np.sqrt(EDGES[:-1] * EDGES[1:])
POINTS = [256.0, 512.0]
MC_EFFICIENCY = 0.85
IN_FAMILY = {"constant": lambda x: 0.98 + 0 * x, "log-linear": lambda x: 1 - 0.008 * np.log(x),
             "log-quadratic": lambda x: 0.99 - 0.002 * np.log(x) - 0.0015 * np.log(x) ** 2}
OUT_OF_FAMILY = {"bend at 20": lambda x: 0.99 - 0.04 * np.maximum(0, np.log(x / 20)),
                 "bend at 40": lambda x: 0.99 - 0.03 * np.maximum(0, np.log(x / 40))}
BANDS = {0.6827: 0.025, 0.95: 0.015}
ERRORS = np.geomspace(0.004, 0.02, 8)  # chi-square form
COVARIANCE = np.outer(ERRORS, ERRORS) * (np.eye(8) + 0.3 * (np.eye(8, k=1) + np.eye(8, k=-1)))


def counts_file(factor, rng) -> dict:
    """The entries of an efficiency_correction_factors.py output that the extrapolation reads."""
    trials = np.rint(60000 * X ** -0.8).astype(int)
    generated = 4 * trials
    passing, passing_mc = rng.binomial(trials, MC_EFFICIENCY * factor(X)), rng.binomial(generated, MC_EFFICIENCY)
    rows = [{"data": {"pass": int(k), "total": int(n), "efficiency": k / n},
             "mc": {"pass": int(m), "total": int(w), "efficiency": m / w}}
            for k, n, m, w in zip(passing, trials, passing_mc, generated)]
    return {"status": "ok", "edges": EDGES.tolist(), "x": X.tolist(), "bins": rows,
            "covariance": {"bins": list(range(8)), "components": {}}}


def settings(models, nominal, cl) -> dict:
    return {"target": "sf", "variable": "SYNTHETIC x", "control_region": [1.0, 256.0], "validation_region": [64.0, 256.0],
            "start": 128.0, "max_range": 512.0, "evaluate_at": POINTS, "models": models, "nominal": nominal,
            "validation_alpha": 0.05, "cl": cl}


def series(factor, models, nominal, toys, rng, folder, form="counts") -> dict:
    covered = {cl: [0, 0] for cl in BANDS}
    rejected, envelope_covers, not_converged = 0, 0, 0
    truth = factor(np.array(POINTS))
    for _ in range(toys):
        if form == "counts":
            (folder / "factors.json").write_text(json.dumps(counts_file(factor, rng)), encoding="utf-8")
            source = {"correction_factors": "factors.json"}
        else:
            source = {"factors": {"edges": EDGES.tolist(), "x": X.tolist(), "covariance": COVARIANCE.tolist(),
                                  "values": rng.multivariate_normal(factor(X), COVARIANCE).tolist()}}
        for cl in BANDS:
            result = te.analyse({**settings(models, nominal, cl), **source}, folder)
            points = result["models"][nominal]["points"]
            if points is not None:
                for i, (low, high) in enumerate(points["interval"]):
                    covered[cl][i] += bool(low <= truth[i] <= high)
        not_converged += points is None
        rejected += result["failed"]
        if not result["failed"]:
            low, high = result["envelope"]["interval"][1]
            envelope_covers += bool(low <= truth[1] <= high)
    kept = toys - rejected
    return {"coverage": {str(cl): [n / toys for n in v] for cl, v in covered.items()}, "rejection_rate": rejected / toys,
            "not_converged": not_converged, "envelope_0.95_coverage_when_kept": envelope_covers / kept if kept else None}


def study(toys: int, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    results, checks = {}, {}
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        cases = [(f"in family: {k}", f, [k], k, "counts") for k, f in IN_FAMILY.items()]
        cases.append(("in family, chi-square: log-linear", IN_FAMILY["log-linear"], ["log-linear"], "log-linear", "factors"))
        cases += [(f"out of family: {k}", f, ["constant", "log-linear"], "log-linear", "counts")
                  for k, f in OUT_OF_FAMILY.items()]
        for case, factor, models, nominal, form in cases:
            results[case] = found = series(factor, models, nominal, toys, rng, folder, form)
            if case.startswith("in family"):
                for cl, band in BANDS.items():
                    checks[f"{case}: coverage at {cl}"] = all(abs(v - cl) <= band for v in found["coverage"][str(cl)])
                checks[f"{case}: rejection rate"] = 0.035 <= found["rejection_rate"] <= 0.065
    checks["out of family: bend at 20 rejected"] = results["out of family: bend at 20"]["rejection_rate"] >= 0.95
    return {"label": "SYNTHETIC", "toys": toys, "seed": seed, "results": results, "checks": checks,
            "passed": all(checks.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--toys", type=int, default=4000)
    parser.add_argument("--seed", type=int, default=20261225)
    parser.add_argument("--out", type=Path)
    options = parser.parse_args()
    outcome = study(options.toys, options.seed)
    text = json.dumps(outcome, indent=1)
    if options.out:
        options.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    sys.exit(0 if outcome["passed"] else 1)
