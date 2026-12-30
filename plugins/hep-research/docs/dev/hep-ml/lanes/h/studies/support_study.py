#!/usr/bin/env python3
"""Rows V1 to V4 of the card: how often the support test of omnifold_train.py speaks, for empty regions and for good simulation.

  support_study.py run ROW OUT_FOLDER [--processes N] [--toys FIRST STOP]
  support_study.py judge FOLDER --out FILE
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import omnifold_toys as toys  # noqa: E402
import omnifold_train as tool  # noqa: E402

BASE_SEED = 700_000


def judged(simulated, measured, weight=None, groups=None) -> dict:
    """The support test on arrays [events, features], as the tool calls it."""
    def sample(X, w, g):
        passed = np.ones(len(X), dtype=bool)
        return tool.Sample(None, np.arange(len(X)) if g is None else g, None, np.ones(len(X)) if w is None else w, passed, passed, None, X.astype(np.float32))
    names = [f"r{j}" for j in range(simulated.shape[1])]
    config = {"limits": tool.LIMITS, "detector_features": names, "seed": 0}
    one, other = sample(simulated, weight, groups), sample(measured, None, groups)
    record, reasons = tool.judge_support(np, config, one, one.weight, other, None)
    return {"found": bool(reasons), "forward": record.get("measured_without_simulation"), "reverse": record.get("simulation_without_measured"), "reasons": reasons}


def pair(rng, n: int, correlation: float = 0.95):
    x = rng.normal(size=n)
    return np.column_stack([x, correlation * x + np.sqrt(1 - correlation ** 2) * rng.normal(size=n)])


def with_noise(rng, X, features: int):
    return np.column_stack([X, rng.normal(size=(len(X), features - X.shape[1]))])


def smallest_share(n: int) -> float:
    limit, per_event = tool.LIMITS["unsupported_share"], tool.SUPPORT_NEIGHBOURS / min(n, tool.SUPPORT_EVENTS)
    return max(1.5 * limit, limit + 1.5 * per_event, 2 * per_event)


def empty_region(rng, n: int, kind: str, features: int, factor: float) -> dict:
    """A compact group with the stated smallest share of the measured events, times factor."""
    inside = rng.random(n) < factor * smallest_share(n)
    if kind == "gap":
        simulated, measured = (np.where(rng.random(n) < 0.5, 0, 20) + rng.normal(0, 1.1, n) for _ in range(2))
        simulated, measured = simulated[:, None], np.where(inside, rng.normal(10, 0.5, n), measured)[:, None]
    else:
        simulated, measured = pair(rng, n), pair(rng, n)
        measured[inside] = rng.normal((1.5, -1.5), 0.2, (int(inside.sum()), 2))
    return judged(with_noise(rng, simulated, features), with_noise(rng, measured, features))


def equal_densities(rng, n: int, features: int, tails: bool) -> dict:
    draw = (lambda: rng.standard_t(3, (n, features))) if tails else (lambda: rng.normal(size=(n, features)))
    return judged(draw(), draw())


def other_shape(rng, kind: str) -> dict:
    n = 20_000
    if kind.startswith("truth"):
        mean, width = {"truth 0.2 0.8": (0.2, 0.8), "truth 0.3 1.2": (0.3, 1.2)}[kind]
        simulated, measured = rng.normal(size=(n, 2)), np.column_stack([rng.normal(mean, width, n), rng.normal(mean, width, n)])
        return judged(simulated + rng.normal(0, 0.5, (n, 2)), measured + rng.normal(0, 0.5, (n, 2)))
    if kind == "exponential":
        return judged(rng.exponential(1.0, (n, 2)), rng.exponential(1.25, (n, 2)))
    if kind == "slices":  # equal numbers of events in 4 slices of an exponential spectrum; the weights bring back its shape
        edges = np.array([0.0, 1.5, 3.0, 5.0, 12.0])
        part = rng.integers(0, 4, n)
        low, high = np.exp(-edges[part]), np.exp(-edges[part + 1])
        x = -np.log(low - rng.random(n) * (low - high))
        return judged(np.column_stack([x, rng.normal(size=n)]), np.column_stack([rng.exponential(1.0, n), rng.normal(size=n)]), weight=low - high)
    if kind == "rounded":  # one decimal in the measured sample only
        return judged(rng.normal(size=(n, 2)), np.round(rng.normal(size=(n, 2)), 1))
    if kind == "counts":  # whole numbers in both
        return judged(rng.poisson(4, (n, 2)).astype(float), rng.poisson(5, (n, 2)).astype(float))
    if kind.startswith("zeros"):  # exact zeros in both, otherwise exponential
        _, percent, features = kind.split()
        return judged(*(np.where(rng.random((n, int(features))) < int(percent) / 100, 0.0, rng.exponential(1.0, (n, int(features)))) for _ in range(2)))
    centers = [np.repeat(rng.normal(size=(n // 5, 2)), 5, axis=0) + rng.normal(0, 0.01, (n, 2)) for _ in range(2)]
    return judged(*centers, groups=np.arange(n) // 5)


def whole_tool(rng, backend: str, kind: str, extra: int, seed: int) -> dict:
    """Default training. gap: the toy of the review; corner: a correlated pair."""
    n = 20_000
    if kind == "gap":
        t = np.where(np.arange(n) < n // 2, 0.0, 20.0) + rng.normal(size=n)
        r = t + rng.normal(0, 0.5, n)
        seen = np.where(np.arange(n) < n // 2, 0.0, 20.0) + rng.normal(size=n) + rng.normal(0, 0.5, n)
        simulated, measured = {"t": t, "r": r}, {"r": np.concatenate([seen, rng.normal(10, 0.5, extra)])}
        features = {"particle_features": ["t"], "detector_features": ["r"]}
    else:
        T, seen = pair(rng, n), pair(rng, n)
        R = T + rng.normal(0, 0.1, (n, 2))
        seen = np.concatenate([seen + rng.normal(0, 0.1, (n, 2)), rng.normal((1.5, -1.5), 0.2, (extra, 2))])
        simulated, measured = {"t": T[:, 0], "u": T[:, 1], "r": R[:, 0], "s": R[:, 1]}, {"r": seen[:, 0], "s": seen[:, 1]}
        features = {"particle_features": ["t", "u"], "detector_features": ["r", "s"]}
    simulated["id"], measured["id"] = np.arange(n), np.arange(len(measured["r"])) + 10 ** 6
    result = toys.run_tool(simulated, measured, toys.configuration(**features, backend=backend, iterations=3, seed=seed))
    reasons = result["stdout"].get("reasons", [])
    return {"found": result["code"] == 3 and any("almost no event" in text for text in reasons), "code": result["code"], "reasons": reasons}


CASES = {"V1": {f"{kind}, {features} feature(s), n {n}": (empty_region, (n, kind, features, 1.0), 20 if n > 100_000 else 100)
                for n in (2_000, 3_000, 4_000, 5_000, 6_000, 7_000, 8_000, 10_000, 14_000, 20_000, 200_000) for kind, features in (("gap", 1), ("corner", 2), ("gap", 5), ("corner", 5))},
         "V2": {f"{features} feature(s), {'long tails' if tails else 'Gaussian'}, n {n}": (equal_densities, (n, features, tails), 20 if n == 100_000 else 100)
                for n in (1_000, 5_000, 20_000, 100_000) for features in (1, 2, 5, 10) for tails in (False, True)},
         "V3": {kind: (other_shape, (kind,), 100) for kind in ("truth 0.2 0.8", "truth 0.3 1.2", "exponential", "slices", "groups", "rounded", "counts", "zeros 5 2", "zeros 30 1", "zeros 30 2")},
         "V4": {f"{backend}, {kind}, {extra} events": (whole_tool, (backend, kind, extra), 5) for backend in ("xgboost", "torch")
                for kind, extra in (("gap", 400), ("gap", 1_000), ("gap", 2_000), ("corner", 600))}}
FOUND_AT_LEAST, FALSE_AT_MOST = 0.95, 0.02


def one_toy(job: tuple) -> dict:
    row, case, number = job
    function, arguments, _ = CASES[row][case]
    seed = BASE_SEED + 1_000 * (100 * list(CASES).index(row) + list(CASES[row]).index(case)) + number
    rng = np.random.default_rng(seed)
    return {"case": case, "toy": number, **(function(rng, *arguments, seed) if function is whole_tool else function(rng, *arguments))}


def judge(folder: Path) -> dict:
    rows = {}
    for row, cases in CASES.items():
        results = [t for path in sorted(folder.rglob(f"support-{row}.json")) for t in json.loads(path.read_text())]
        rows[row] = {"cases": {}}
        for case, (_, _, wanted) in cases.items():
            mine = [t for t in results if t["case"] == case]
            if sorted(t["toy"] for t in mine) != list(range(wanted)):
                raise SystemExit(f"{row}, {case}: need the toys 0 to {wanted - 1} once each, got {len(mine)}")
            share = sum(t["found"] for t in mine) / wanted
            entry = {"toys": wanted, "found": share, "passed": share >= FOUND_AT_LEAST if row in ("V1", "V4") else share <= FALSE_AT_MOST}
            for key in ("forward", "reverse"):
                shares = [t[key]["share"] for t in mine if t.get(key)]
                if shares:
                    entry[f"{key}_share"] = {"mean": float(np.mean(shares)), "largest": max(shares)}
            rows[row]["cases"][case] = entry
        rows[row]["passed"] = all(e["passed"] for e in rows[row]["cases"].values())
    return {"passed": all(r["passed"] for r in rows.values()), "rows": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("run", "judge"))
    parser.add_argument("what", help="a row, or the folder of the parts")
    parser.add_argument("folder", nargs="?")
    parser.add_argument("--toys", nargs=2, type=int, metavar=("FIRST", "STOP"))
    parser.add_argument("--processes", type=int, default=1)
    parser.add_argument("--out")
    args = parser.parse_args()
    if args.action == "run":
        jobs = [(args.what, case, i) for case, (_, _, count) in CASES[args.what].items() for i in range(*(args.toys or (0, count)))]
        with ProcessPoolExecutor(args.processes) as pool:
            Path(args.folder, f"support-{args.what}.json").write_text(json.dumps(list(pool.map(one_toy, jobs))))
        return 0
    result = judge(Path(args.what))
    Path(args.out).write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({"passed": result["passed"], "not_met": [f"{r}: {c}" for r, e in result["rows"].items() for c, v in e["cases"].items() if not v["passed"]]}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
