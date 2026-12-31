#!/usr/bin/env python3
"""Row D1-torch of the card: the toys of row D1 of lane H with the network.

  acceptance_torch.py time                       seconds of one toy that is not part of the row; its numbers are not printed
  acceptance_torch.py run --out FILE --processes N   the five toys and the verdict
  acceptance_torch.py check                      no toy: the verdict on the integration itself and on wrong treatments
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

STUDIES = Path(__file__).resolve().parents[2] / "h" / "studies"
sys.path.insert(0, str(STUDIES))
import omnifold_study as study  # noqa: E402
from omnifold_toys import density_iterations  # noqa: E402

TOYS, BASE_SEED, TIMING_SEED = 5, 455_000, 455_900
ALLOWANCE, LEFT_OUT_YIELD, CLOSED = 0.02, 0.08, (0.03, 0.04)  # CLOSED: yield and mean against the truth, "learned" inefficiency, iteration 5


def integral(kind: str, inefficiency: str, treated: str | None = None) -> np.ndarray:
    """Yield and mean per iteration. treated: another treatment of the fakes than the one of the data."""
    left = inefficiency == "left out"
    return np.array(density_iterations(study.PRIOR, study.TRUTH_UNMATCHED, 5, "none" if left else treated or kind, "none" if left else inefficiency, kind)).T


def limits() -> dict:
    """Allowance + 3.5 standard errors of five toys, from the errors that the 20 toys of row D1 gave."""
    cases = json.loads((STUDIES / "result.json").read_text())["rows"]["D1"]["cases"]
    return {name: ALLOWANCE + 3.5 * np.sqrt(20 / TOYS) * np.array(entry["difference_and_error"][1]) for name, entry in cases.items()}


def judge(toys: list) -> dict:
    found = {}
    for name, limit in limits().items():
        kind, inefficiency = name.removeprefix("fakes ").split(", inefficiency ")
        values = np.array([toy[name] for toy in toys])
        difference = values.mean(axis=0) - integral(kind, inefficiency)
        last = values.mean(axis=0)[:, 4] - np.array([1.0, study.TRUTH_UNMATCHED[0]])
        parts = {"integration": bool((np.abs(difference) <= limit).all())}
        if inefficiency == "left out":
            parts["biased when left out"] = bool(abs(last[0]) >= LEFT_OUT_YIELD)
        elif inefficiency == "learned":
            parts["closes when declared"] = bool(abs(last[0]) <= CLOSED[0] and abs(last[1]) <= CLOSED[1])
        found[name] = {"passed": all(parts.values()), "conditions": parts, "bias_of_yield_and_mean_at_5": last.tolist(), "difference": difference.tolist(), "limit": limit.tolist(),
                       "error_from_these_toys": (values.std(axis=0, ddof=1) / np.sqrt(len(values))).tolist() if len(values) > 1 else None}
    return found


def one(seed: int) -> dict:
    study.INCONCLUSIVE.clear()
    start = time.time()
    found = study.unmatched(seed, "torch")
    return {"seed": seed, **found, "inconclusive": list(study.INCONCLUSIVE), "seconds": time.time() - start}


def check() -> int:
    """The integration must pass; exchanged treatments must not."""
    names = [name.removeprefix("fakes ").split(", inefficiency ") for name in limits()]
    right = {f"fakes {k}, inefficiency {i}": integral(k, i) for k, i in names}
    other = {"learned": "prior", "prior": "learned"}
    wrong = {"fakes exchanged": lambda k, i: integral(k, i, other[k]), "inefficiency exchanged": lambda k, i: integral(k, other.get(i, i)),
             "effects left out everywhere": lambda k, i: integral(k, "left out")}
    result = {"right": all(e["passed"] for e in judge([right]).values())}
    for label, function in wrong.items():
        cases = judge([{f"fakes {k}, inefficiency {i}": function(k, i) for k, i in names}])
        result[label] = {name: e["passed"] for name, e in cases.items() if not name.endswith("left out")}
    print(json.dumps(result, indent=1))
    return 0 if result["right"] and not any(v for r in list(result.values())[1:] for v in r.values()) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("time", "run", "check"))
    parser.add_argument("--processes", type=int, default=1)
    parser.add_argument("--out")
    args = parser.parse_args()
    if args.action == "check":
        return check()
    if args.action == "time":
        print(json.dumps({"seconds": round(one(TIMING_SEED)["seconds"], 1)}))
        return 0
    with ProcessPoolExecutor(args.processes) as pool:
        toys = list(pool.map(one, [BASE_SEED + number for number in range(TOYS)]))
    Path(args.out).with_suffix(".toys.json").write_text(json.dumps(toys))
    cases = judge(toys)
    result = {"row": "D1-torch", "passed": all(e["passed"] for e in cases.values()), "toys": TOYS, "base_seed": BASE_SEED, "cases": cases,
              "runs_not_ok": {"runs": sum(len(t["inconclusive"]) for t in toys), "of": 6 * TOYS, "reasons": [r for t in toys for r in t["inconclusive"]]}, "each_toy": toys}
    Path(args.out).write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({"passed": result["passed"], "not_met": [n for n, e in cases.items() if not e["passed"]]}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
