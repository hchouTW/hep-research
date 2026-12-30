#!/usr/bin/env python3
"""Rows W1 and W4b of the card (W4 is the same search with other seeds, before the check for convergence: git show bd54bca9d): is an `ok` near the truth? Whole tool, default training.

  drift_study.py run W1|W1-torch|W4b OUT_FOLDER [--toys FIRST STOP] [--processes N]
  drift_study.py judge FOLDER --out FILE
W1: shifts of a Gaussian. W4b: random settings, each drawn from the seed of its toy. An `ok` result is wrong if the mean of the unfolded particle
level is off by more than 0.05 widths of the truth plus 3 standard errors of the measured mean, or the yield by more than 0.03 plus 3 relative
standard errors. The reference is the truth of the measured sample itself.
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import omnifold_toys as toys  # noqa: E402

BASE_SEED = {"W1": 800_000, "W1-torch": 810_000, "W4b": 840_000}
CASES = [(shift, events) for shift in (0.5, 0.7, 1.0, 1.5) for events in (5_000, 10_000, 40_000)]
TOYS = {"W1": 20 * len(CASES), "W1-torch": 5 * len(CASES), "W4b": 400}
SELECTIONS = {"id": "id", "group": "id", "particle_selection": "pass_particle", "detector_selection": "pass_detector"}
SEEN = 10 ** 6


def bayes_mean(simulation: dict, measured: dict, iterations: int) -> float:
    """Mean after iterative Bayesian unfolding with 40 by 40 bins: 38 equal ones between the 0.2% and 99.8% points of the simulation and the rest."""
    edges = []
    for level in ("t", "r"):
        inner = np.linspace(*np.quantile(simulation[level], [0.002, 0.998]), 39)
        edges.append(np.r_[min(simulation[level].min(), measured[level].min()) - 1, inner, max(simulation[level].max(), measured[level].max()) + 1])
    contents = toys.matrix_iterations(simulation, measured, *edges, iterations)[-1]
    bins = np.searchsorted(edges[0], simulation["t"], side="right") - 1
    centers = np.bincount(bins, simulation["t"], 40) / np.bincount(bins, minlength=40)
    return float((contents * centers).sum() / contents.sum())


def result_of(result: dict, simulation: dict, truth_t, measured_events: int) -> dict:
    """Yield and mean per iteration against the truth, and what the tool said."""
    out = {"code": result["code"], "verdict": result["stdout"].get("verdict"), "reasons": result["stdout"].get("reasons", []),
           "refolding": result["stdout"].get("refolding", {}).get("r")}
    if result["written"]:
        weight, t = result["arrays"]["weight"], np.nan_to_num(simulation["t"])
        total = weight.sum(axis=0)
        out["mean"], out["yield"] = ((weight * t[:, None]).sum(axis=0) / total).tolist(), total.tolist()
        width = float(truth_t.std())
        out["mean_error"] = [float((m - truth_t.mean()) / width) for m in out["mean"]]
        out["yield_error"] = [float(y / len(truth_t) - 1) for y in out["yield"]]
        out["allowed"] = [0.05 + 3 / np.sqrt(measured_events), 0.03 + 3 / np.sqrt(measured_events)]
        out["wrong"] = bool(abs(out["mean_error"][-1]) > out["allowed"][0] or abs(out["yield_error"][-1]) > out["allowed"][1])
    return out


def shifted(number: int, backend: str) -> dict:
    shift, events = CASES[number % len(CASES)]
    seed = BASE_SEED["W1" if backend == "xgboost" else "W1-torch"] + number
    rng = np.random.default_rng(seed)
    simulation, truth = toys.gaussian_events(rng, events, 0.0, 1.0, 0), toys.gaussian_events(rng, events, shift, 1.0, SEEN)
    found = result_of(toys.run_tool(simulation, toys.as_measured(truth), toys.configuration(backend=backend, seed=seed)), simulation, truth["t"], events)
    return {"shift": shift, "events": events, "bayes_error": bayes_mean(simulation, truth, 5) - float(truth["t"].mean()), **found}


def random_setting(number: int) -> dict:
    """One draw of everything; the setting is part of the output."""
    rng = np.random.default_rng([BASE_SEED["W4b"], number])
    shape = str(rng.choice(["gauss", "exponential", "two peaks", "long tails"]))
    s = {"shape": shape, "shift": float(rng.uniform(-1.2, 1.2)), "width": float(rng.uniform(0.6, 1.3)), "smearing": float(rng.uniform(0.1, 1.0)),
         "simulated": int(10 ** rng.uniform(3.3, 4.6)), "measured": int(10 ** rng.uniform(3.3, 4.6)), "iterations": int(rng.integers(2, 9)),
         "efficiency": bool(rng.random() < 0.5), "fakes": float(rng.choice([0.0, rng.uniform(0.02, 0.2)])), "background": float(rng.choice([0.0, rng.uniform(0.02, 0.3)]))}

    def draw(n, moved):
        if shape == "exponential":  # the slope moves instead of the mean
            t = rng.exponential(np.exp(0.3 * s["shift"]) if moved else 1.0, n)
        elif shape == "two peaks":
            t = np.where(rng.random(n) < (0.5 + 0.3 * s["shift"] / 1.2 if moved else 0.5), 1.5, -1.5) + rng.normal(0, 0.6, n)
        elif shape == "long tails":
            t = rng.standard_t(4, n) * (s["width"] if moved else 1.0) + (s["shift"] if moved else 0.0)
        else:
            t = rng.normal(0, s["width"] if moved else 1.0, n) + (s["shift"] if moved else 0.0)
        return t, t + rng.normal(0, s["smearing"], n)

    def table(n, moved, first_id):
        t, r = draw(n, moved)
        kept = rng.random(n) < (toys.efficiency(t) if s["efficiency"] else np.ones(n))
        extra = rng.normal(-1, 0.7, rng.poisson(s["fakes"] * n))
        return {"id": np.arange(first_id, first_id + n + len(extra)), "t": np.r_[t, np.full(len(extra), np.nan)], "r": np.r_[np.where(kept, r, np.nan), extra],
                "pass_particle": np.r_[np.ones(n), np.zeros(len(extra))], "pass_detector": np.r_[kept.astype(float), np.ones(len(extra))]}, t
    # the simulation has the size of the measured luminosity through its weights
    simulation, _ = table(s["simulated"], False, 0)
    simulation["w"] = np.full(len(simulation["id"]), s["measured"] / s["simulated"])
    truth, truth_t = table(s["measured"], True, SEEN)
    measured, background, entry = toys.as_measured(truth), None, "none"
    if s["background"]:
        more = rng.normal(0.5, 1.5, rng.poisson(s["background"] * s["measured"]))
        measured = {"id": np.arange(len(measured["id"]) + len(more)) + SEEN, "r": np.r_[measured["r"], more]}
        size = 5 * int(s["background"] * s["measured"]) + 1
        background = {"id": np.arange(size) + 3 * SEEN, "r": rng.normal(0.5, 1.5, size), "w": np.full(size, s["background"] * s["measured"] / size)}
        entry = {"treatment": "add-to-simulation", "file": "background.npz", "id": "id", "group": "id", "weight": "w"}
    config = toys.configuration(iterations=s["iterations"], simulation={**SELECTIONS, "weight": "w"}, seed=number, fakes="prior" if s["fakes"] else "none",
                                inefficiency="learned" if s["efficiency"] else "none", background=entry)
    found = result_of(toys.run_tool(simulation, measured, config, background=background), simulation, truth_t, len(measured["id"]))
    return {"setting": s, **found}


def one_toy(job) -> dict:
    row, number = job
    return {"toy": number, **(random_setting(number) if row == "W4b" else shifted(number, "xgboost" if row == "W1" else "torch"))}


def summary(results: list) -> dict:
    ok = [t for t in results if t["verdict"] == "ok"]
    wrong = [t for t in ok if t["wrong"]]
    return {"toys": len(results), "ok": len(ok), "wrong_among_ok": len(wrong), "share": len(wrong) / len(ok) if ok else None,
            "largest_mean_error": max((abs(t["mean_error"][-1]) for t in ok), default=None), "largest_yield_error": max((abs(t["yield_error"][-1]) for t in ok), default=None)}


def judge(folder: Path) -> dict:
    out = {}
    for row, wanted in TOYS.items():
        results = [t for path in sorted(folder.rglob(f"drift-{row}-[0-9]*.json")) for t in json.loads(path.read_text())]
        if sorted(t["toy"] for t in results) != list(range(wanted)):
            raise SystemExit(f"{row}: need the toys 0 to {wanted - 1} once each, got {len(results)}")
        entry = out[row] = {"all": summary(results)}
        passed = entry["all"]["ok"] > 0 and entry["all"]["share"] <= (0.03 if row == "W4b" else 0.05)
        if row == "W4b":
            wrong = [t for t in results if t["verdict"] == "ok" and t["wrong"]]
            entry["wrong"] = sorted(wrong, key=lambda t: -max(abs(t["mean_error"][-1]), abs(t["yield_error"][-1])))
            only = [t for t in results if t["reasons"] and all(r.startswith("not-converged") for r in t["reasons"])]
            entry["not_converged_only"] = {"toys": len(only), "beyond": sum(t["wrong"] for t in only), "within": sum(not t["wrong"] for t in only),
                                           "within_by_iterations": {n: sum(not t["wrong"] and t["setting"]["iterations"] == n for t in only) for n in range(2, 9)},
                                           "toys_by_iterations": {n: sum(t["setting"]["iterations"] == n for t in results) for n in range(2, 9)}}
            entry["not_ok"] = [t["reasons"][:1] or t["code"] for t in results if t["verdict"] != "ok"]
        else:
            for shift, events in CASES:
                mine = [t for t in results if (t["shift"], t["events"]) == (shift, events)]
                entry[f"shift {shift}, {events} events"] = {**summary(mine), "bayes_largest_error": max(abs(t["bayes_error"]) for t in mine)}
            passed &= not any(t["verdict"] == "ok" and abs(t["mean_error"][-1]) > 0.10 + t["allowed"][0] for t in results)
            small = [t for t in results if t["shift"] <= 0.7]
            passed &= sum(t["verdict"] == "ok" for t in small) >= 0.9 * len(small)
        entry["passed"] = bool(passed)
    return {"passed": all(e["passed"] for e in out.values()), "rows": out}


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
        first, stop = args.toys or (0, TOYS[args.what])
        with ProcessPoolExecutor(args.processes) as pool:
            Path(args.folder, f"drift-{args.what}-{first}.json").write_text(json.dumps(list(pool.map(one_toy, [(args.what, i) for i in range(first, stop)]))))
        return 0
    result = judge(Path(args.what))
    Path(args.out).write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({"passed": result["passed"], **{row: entry["all"] for row, entry in result["rows"].items()}}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
