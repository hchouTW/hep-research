#!/usr/bin/env python3
"""Rows X1 to X5 of the card: is an `ok` near the truth with 1 to 5 features? Whole tool, default training except in X5.

  feature_study.py run X1|X1-torch|X2|X3|X4|X5 OUT_FOLDER [--toys FIRST STOP] [--processes N] [--pilot]
  feature_study.py judge FOLDER --out FILE [--pilot]
X1: fixed cases, every feature shifted. X2: random settings, each drawn from the seed of its toy. X3: the measured sample has the density of the
simulation, 1 to 5 features: false alarms. X4: the tests at detector level alone, on two independent samples: rate of false alarms, and how often the stated
smallest shift is found. X5: as X2 with random numbers of trees, depth, leaf limit, rate and folds: does the verdict hold for a bad training? A result is beyond the tolerance if the mean of a
particle-level feature is off by more than 0.05 widths of the truth plus 3 standard errors of the measured mean, or the yield by more than 0.03 plus 3 relative
standard errors; the reference is the truth of the measured sample itself. --pilot: other seeds, never counted.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import omnifold_toys as toys  # noqa: E402

BASE_SEED = {"X1": 900_000, "X1-torch": 910_000, "X2": 920_000, "X3": 930_000, "X4": 935_000, "X5": 940_000}
PILOT_SEED = 50_000_000  # added with --pilot
# features, events, shift with alternating sign, smearing, correlation, iterations
CASES = [(1, 5_000, 1.0, 0.5, 0.0, 5), (1, 10_000, 1.0, 0.5, 0.0, 5), (2, 10_000, 0.7, 0.5, 0.0, 5), (3, 10_000, 0.5, 0.3, 0.0, 5), (3, 40_000, 0.5, 0.5, 0.0, 5),
         (3, 10_000, 0.4, 0.5, 0.6, 5), (4, 10_000, 0.4, 0.5, 0.0, 5), (5, 10_000, 0.3, 0.5, 0.0, 5), (5, 40_000, 0.4, 0.5, 0.0, 5), (5, 5_000, 0.3, 0.5, 0.3, 5)]
CASES_TORCH = [CASES[k] for k in (1, 2, 5, 7)]
CASES_EQUAL = [(d, n, 0.0, 0.5, 0.0, 3) for d in (1, 2, 3, 5) for n in (3_000, 10_000)]
TOYS = {"X1": 20 * len(CASES), "X1-torch": 5 * len(CASES_TORCH), "X2": 400, "X3": 25 * len(CASES_EQUAL), "X4": 6, "X5": 400}
CASES_TESTS = [(d, n) for d in (1, 2, 5) for n in (2_000, 20_000)]  # features, events of each sample
REPEATS = 400
SEEN = 10 ** 6
SHAPES = ("gauss", "exponential", "two peaks", "long tails")


def correlated(rng, events: int, features: int, correlation: float):
    """Standard normal numbers with one common part."""
    common = rng.normal(size=(events, 1))
    return np.sqrt(correlation) * common + np.sqrt(1 - correlation) * rng.normal(size=(events, features))


def shaped(z, shape: str, shift: float, width: float):
    """A feature with the given shape from standard normal numbers, so that a correlation stays."""
    from scipy.stats import norm, t as student
    if shape == "exponential":  # the slope moves instead of the mean
        return -np.log(norm.sf(z)) * np.exp(0.3 * shift)
    if shape == "two peaks":  # the shares of the peaks move
        share = 0.5 + 0.3 * shift / 1.2
        u = norm.cdf(z)
        low = u < 1 - share
        inner = np.where(low, u / (1 - share), (u - (1 - share)) / share)
        return np.where(low, -1.5, 1.5) + 0.6 * norm.ppf(np.clip(inner, 1e-12, 1 - 1e-12))
    if shape == "long tails":
        return student.ppf(norm.cdf(z), 4) * width + shift
    return z * width + shift


def named(prefix: str, X) -> dict:
    return {f"{prefix}{j}": X[:, j] for j in range(X.shape[1])}


def outcome(result: dict, t, truth, measured_events: int, seconds: float) -> dict:
    """Yield, means and widths of the last iteration against the truth, and what the tool said."""
    out = {"code": result["code"], "verdict": result["stdout"].get("verdict"), "reasons": result["stdout"].get("reasons", []), "seconds": round(seconds, 1)}
    if result["written"]:
        weight = result["arrays"]["weight"]
        total, width = weight.sum(axis=0), truth.std(axis=0)
        t = np.nan_to_num(t)
        mean = (weight.T @ t) / total[:, None]
        spread = np.sqrt(np.maximum((weight.T @ t ** 2) / total[:, None] - mean ** 2, 0))
        out["mean_error"] = ((mean - truth.mean(axis=0)) / width).round(5).tolist()  # [iteration, feature]
        out["width_error"] = (spread[-1] / width - 1).round(5).tolist()
        out["yield_error"] = float(total[-1] / len(truth) - 1)
        allowed = [0.05 + 3 / np.sqrt(measured_events), 0.03 + 3 / np.sqrt(measured_events)]
        out["allowed"], out["beyond"] = allowed, bool(np.abs(out["mean_error"][-1]).max() > allowed[0] or abs(out["yield_error"]) > allowed[1])
        checks = result["stdout"]
        out["last_change"] = checks["convergence"]["largest_change"]
        tests = checks["detector_tests"]
        if tests["status"] == "ran":
            out["smallest_shift_found"] = max(tests["smallest_shift_found"].values())
            out["lowest"] = min((r["probability"] / r["limit"], r["test"]) for r in tests["results"])
            out["largest_mean_difference"] = max(abs(r["difference"] / r["error"]) for r in tests["results"] if r["test"].startswith("the mean"))
    return out


def fixed(row: str, number: int, seed: int) -> dict:
    cases = {"X1": CASES, "X1-torch": CASES_TORCH, "X3": CASES_EQUAL}[row]
    d, events, shift, smearing, correlation, iterations = case = cases[number % len(cases)]
    rng = np.random.default_rng(seed)
    moved = shift * np.where(np.arange(d) % 2, -1.0, 1.0)
    t, truth = correlated(rng, events, d, correlation), correlated(rng, events, d, correlation) + moved
    r, seen = (x + rng.normal(0, smearing, x.shape) for x in (t, truth))
    config = toys.configuration(particle_features=list(named("t", t)), detector_features=list(named("r", r)), histograms={}, seed=number, iterations=iterations,
                                backend="torch" if row == "X1-torch" else "xgboost")
    start = time.time()
    result = toys.run_tool({"id": np.arange(events), **named("t", t), **named("r", r)}, {"id": np.arange(events) + SEEN, **named("r", seen)}, config)
    return {"case": case, **outcome(result, t, truth, events, time.time() - start)}


def level_tests(number: int, seed: int) -> dict:
    """The tests at detector level for two samples of one density, and with the first feature shifted by the stated smallest shift. Half of the pairs have
    lognormal weights in the simulation."""
    d, events = CASES_TESTS[number]
    names = [f"r{j}" for j in range(d)]
    config = {"detector_features": names, "particle_features": names, "background": "none", "limits": toys.omnifold_train.LIMITS}
    alarms = found = 0
    for repeat in range(REPEATS):
        rng = np.random.default_rng([seed, repeat])
        X, seen = correlated(rng, events, d, 0.3), correlated(rng, events, d, 0.3)
        weight, passed, groups = rng.lognormal(0, 0.6, events) if repeat % 2 else np.ones(events), np.ones(events, dtype=bool), np.arange(events)
        simulation = toys.omnifold_train.Sample(None, groups, None, weight, passed, passed, X, X)
        for shift in (False, True):
            if shift:
                seen[:, 0] += report["smallest_shift_found"]["r0"] * seen[:, 0].std()
            report, _ = toys.omnifold_train.detector_tests(np, config, simulation, weight, toys.omnifold_train.Sample(None, groups, None, passed.astype(float), X_detector=seen), None)
            if shift:
                found += report["failed"] > 0
            else:
                alarms += report["failed"] > 0
    return {"features": d, "events": events, "pairs": REPEATS, "false_alarms": alarms, "stated_shift_found": found}


def random_setting(number: int, seed: int, any_training: bool = False) -> dict:
    """One draw of everything; the setting is part of the output."""
    rng = np.random.default_rng([seed, 1])
    d = int(rng.integers(1, 6))
    scale = 1 / np.sqrt(d)
    s = {"features": d, "shapes": [str(rng.choice(SHAPES)) for _ in range(d)],
         "shift": [float(rng.uniform(-1.2, 1.2) * scale * (rng.random() < 0.75)) for _ in range(d)], "width": [float(1 + rng.uniform(-0.4, 0.3) * scale) for _ in range(d)],
         "smearing": [float(rng.uniform(0.1, 1.0)) for _ in range(d)], "correlation": float(rng.choice([0.0, rng.uniform(0, 0.8)])),
         "simulated": int(10 ** rng.uniform(3.3, 4.7)), "measured": int(10 ** rng.uniform(3.3, 4.7)), "iterations": int(rng.integers(2, 11)),
         "efficiency": bool(rng.random() < 0.5), "fakes": float(rng.choice([0.0, rng.uniform(0.02, 0.2)])), "background": float(rng.choice([0.0, rng.uniform(0.02, 0.3)])),
         "weights": str(rng.choice(["equal", "equal", "lognormal", "signed"])), "backend": "torch" if rng.random() < 0.1 else "xgboost"}

    def table(n, moved, first_id):
        z = correlated(rng, n, d, s["correlation"])
        t = np.column_stack([shaped(z[:, j], s["shapes"][j], s["shift"][j] if moved else 0.0, s["width"][j] if moved else 1.0) for j in range(d)])
        kept = rng.random(n) < (toys.efficiency(t[:, 0]) if s["efficiency"] else np.ones(n))
        extra = rng.normal(-1, 0.7, (rng.poisson(s["fakes"] * n), d))
        r = np.where(kept[:, None], t + rng.normal(0, s["smearing"], t.shape), np.nan)
        return {"id": np.arange(first_id, first_id + n + len(extra)), "pass_particle": np.r_[np.ones(n), np.zeros(len(extra))],
                "pass_detector": np.r_[kept.astype(float), np.ones(len(extra))]}, np.r_[t, np.full(extra.shape, np.nan)], np.r_[r, extra], t
    # the simulation has the size of the measured luminosity through its weights
    simulation, t, r, _ = table(s["simulated"], False, 0)
    simulation["w"] = np.full(len(t), s["measured"] / s["simulated"])
    if s["weights"] == "lognormal":
        simulation["w"] *= rng.lognormal(-0.5 * 0.6 ** 2, 0.6, len(t))
    elif s["weights"] == "signed":  # 10% with a negative weight, the sum stays
        simulation["w"] *= np.where(rng.random(len(t)) < 0.1, -1.0, 1.0) / 0.8
    measured, _, seen, truth = table(s["measured"], True, SEEN)
    seen = seen[measured["pass_detector"] == 1]
    background, entry = None, "none"
    if s["background"]:
        seen = np.r_[seen, rng.normal(0.5, 1.5, (rng.poisson(s["background"] * s["measured"]), d))]
        size = 5 * int(s["background"] * s["measured"]) + 1
        background = {"id": np.arange(size) + 3 * SEEN, **named("r", rng.normal(0.5, 1.5, (size, d))), "w": np.full(size, s["background"] * s["measured"] / size)}
        entry = {"treatment": "add-to-simulation", "file": "background.npz", "id": "id", "group": "id", "weight": "w"}
    config = toys.configuration(
        particle_features=list(named("t", t)), detector_features=list(named("r", r)), histograms={}, iterations=s["iterations"], seed=number, backend=s["backend"],
        simulation={"id": "id", "group": "id", "particle_selection": "pass_particle", "detector_selection": "pass_detector", "weight": "w"},
        negative_weights="signed" if s["weights"] == "signed" else "none", fakes="prior" if s["fakes"] else "none", inefficiency="learned" if s["efficiency"] else "none",
        background=entry)
    if any_training:
        config["folds"] = s["folds"] = int(rng.integers(2, 11))
        if s["backend"] == "xgboost":
            config["training"] = s["training"] = {
                "rounds": int(10 ** rng.uniform(0.5, 2.5)), "rounds_of_averages": int(10 ** rng.uniform(0.5, 2.5)), "max_depth": int(rng.integers(1, 7)),
                "min_child_weight": float(10 ** rng.uniform(0, 2)), "learning_rate": float(10 ** rng.uniform(-1.5, -0.5))}
    start = time.time()
    result = toys.run_tool({**simulation, **named("t", t), **named("r", r)}, {"id": np.arange(len(seen)) + SEEN, **named("r", seen)}, config, background=background)
    return {"setting": s, **outcome(result, t, truth, len(seen), time.time() - start)}


def one_toy(job) -> dict:
    row, number, pilot = job
    seed = BASE_SEED[row] + number + (PILOT_SEED if pilot else 0)
    return {"toy": number, **(random_setting(number, seed, row == "X5") if row in ("X2", "X5") else level_tests(number, seed) if row == "X4" else fixed(row, number, seed))}


def largest(values) -> float | None:
    return max((float(np.abs(v).max()) for v in values), default=None)


def table_of(results: list) -> dict:
    ok = [t for t in results if t["verdict"] == "ok"]
    beyond, good = [t for t in ok if t["beyond"]], [t for t in results if not t.get("beyond", True)]
    lost = [t for t in good if t["verdict"] != "ok"]
    return {"toys": len(results), "ok": len(ok), "ok_beyond": len(beyond), "share_beyond": len(beyond) / len(ok) if ok else None, "within": len(good),
            "within_but_not_ok": len(lost), "share_of_good_results_lost": len(lost) / len(good) if good else None,
            "largest_mean_error_of_ok": largest(t["mean_error"][-1] for t in ok), "largest_yield_error_of_ok": largest(t["yield_error"] for t in ok),
            "ok_with_width_off_by_more_than_8_percent": sum(largest([t["width_error"]]) > 0.08 for t in ok), "largest_width_error_of_ok": largest(t["width_error"] for t in ok)}


def kind(reason: str) -> str:
    for word, name in (("not-converged", "convergence"), ("does not describe the measured sample", "detector tests"), ("too small to check", "resolution"),
                       ("almost no event", "support"), ("outside the range", "support"), ("moves away", "rise"), ("no closer", "no closer"),
                       ("does not describe the measured", "distance"), ("effective_events", "events"), ("largest_share", "events"), ("effective_fraction", "events")):
        if word in reason:
            return name
    return reason[:60]


def judge(folder: Path) -> dict:
    out = {}
    for row, wanted in TOYS.items():
        results = [t for path in sorted(folder.rglob(f"feature-{row}-[0-9]*.json")) for t in json.loads(path.read_text())]
        if sorted(t["toy"] for t in results) != list(range(wanted)):
            raise SystemExit(f"{row}: need the toys 0 to {wanted - 1} once each, got {len(results)}")
        if row == "X4":
            pairs = sum(t["pairs"] for t in results)
            entry = out[row] = {"cases": sorted(results, key=lambda t: t["toy"]), "all": {
                "false_alarms": sum(t["false_alarms"] for t in results) / pairs, "stated_shift_found": sum(t["stated_shift_found"] for t in results) / pairs}}
            entry["passed"] = all(t["false_alarms"] <= 0.09 * t["pairs"] and t["stated_shift_found"] >= 0.84 * t["pairs"] for t in results)
            continue
        entry = out[row] = {"all": table_of(results), "core_hours": sum(t["seconds"] for t in results) / 3600}
        whole = entry["all"]
        if row in ("X2", "X5"):
            for name, key, values in (("features", "features", range(1, 6)), ("backend", "backend", ("xgboost", "torch")), ("weights", "weights", ("equal", "lognormal", "signed"))):
                entry[f"by_{name}"] = {v: table_of([t for t in results if t["setting"][key] == v]) for v in values}
            entry["by_iterations"] = {f"{a} to {b}": table_of([t for t in results if a <= t["setting"]["iterations"] <= b]) for a, b in ((2, 3), (4, 6), (7, 10))}
            entry["ok_beyond"] = sorted((t for t in results if t["verdict"] == "ok" and t["beyond"]), key=lambda t: -largest([t["mean_error"][-1]]))
            entry["by_sizes"] = {name: table_of([t for t in results if (t["setting"]["simulated"] < t["setting"]["measured"]) == smaller])
                                 for name, smaller in (("simulation at least as large as the data", False), ("simulation smaller", True))}
            sets = [frozenset(kind(r) for r in t["reasons"]) for t in results]
            entry["reasons_of_good_results"] = {name: {"toys": sum(name in s for s in good), "alone": sum(s == {name} for s in good)}
                                                for good in [[s for s, t in zip(sets, results) if not t.get("beyond", True) and t["verdict"] != "ok"]]
                                                for name in sorted(set().union(*good))}
            entry["reasons_of_wrong_results"] = {name: {"toys": sum(name in s for s in bad), "alone": sum(s == {name} for s in bad)}
                                                 for bad in [[s for s, t in zip(sets, results) if t.get("beyond", True) and t["verdict"] != "ok"]]
                                                 for name in sorted(set().union(*bad))}
            late = table_of([t for t in results if t["setting"]["iterations"] >= 4])
            entry["4_iterations_or_more"] = late
            entry["passed"] = whole["ok"] > 0 and whole["share_beyond"] <= (0.03 if row == "X2" else 0.05)
            if row == "X2":
                entry["passed"] = entry["passed"] and whole["share_of_good_results_lost"] <= 0.35 and late["share_of_good_results_lost"] <= 0.2
        else:
            cases = {"X1": CASES, "X1-torch": CASES_TORCH, "X3": CASES_EQUAL}[row]
            entry["cases"] = [{"case": dict(zip(("features", "events", "shift", "smearing", "correlation", "iterations"), case)),
                               **table_of([t for t in results if tuple(t["case"]) == case]),
                               "mean_error_toward_the_simulation": float(np.mean([-np.array(t["mean_error"][-1]) * np.where(np.arange(case[0]) % 2, -1, 1)
                                                                                  for t in results if tuple(t["case"]) == case and "mean_error" in t]))} for case in cases]
            if row == "X3":
                entry["failed_detector_tests"] = sum(t["lowest"][0] < 1 for t in results)
                entry["passed"] = whole["toys"] - whole["ok"] <= 0.05 * whole["toys"]
            else:
                entry["passed"] = whole["ok_beyond"] <= 0.03 * whole["ok"] and all(c["ok"] >= (0.6 if row == "X1-torch" else 0.7) * c["toys"] for c in entry["cases"])
        entry["passed"] = bool(entry["passed"])
    return {"passed": all(e["passed"] for e in out.values()), "rows": out}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("run", "judge"))
    parser.add_argument("what", help="a row, or the folder of the parts")
    parser.add_argument("folder", nargs="?")
    parser.add_argument("--toys", nargs=2, type=int, metavar=("FIRST", "STOP"))
    parser.add_argument("--processes", type=int, default=1)
    parser.add_argument("--pilot", action="store_true", help="other seeds")
    parser.add_argument("--out")
    args = parser.parse_args()
    if args.action == "run":
        first, stop = args.toys or (0, TOYS[args.what])
        with ProcessPoolExecutor(args.processes) as pool:
            found = list(pool.map(one_toy, [(args.what, i, args.pilot) for i in range(first, stop)]))
        Path(args.folder, f"feature-{args.what}-{first}.json").write_text(json.dumps(found))
        return 0
    result = judge(Path(args.what))
    result["seeds"] = "pilot" if args.pilot else "counted"
    Path(args.out).write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({"passed": result["passed"], **{row: {"passed": entry["passed"], **entry["all"]} for row, entry in result["rows"].items()}}, indent=1))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
