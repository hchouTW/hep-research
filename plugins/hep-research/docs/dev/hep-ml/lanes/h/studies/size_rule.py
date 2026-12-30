#!/usr/bin/env python3
"""What the rule on the size of the simulation changes in the rows X1, X1-torch, X2, X3, X5, W1, W1-torch and W4b.

The stored toys hold the verdict but not the effective numbers of events. So the samples are drawn again from their seeds and the tool is stopped
after it has counted them: no training. The verdict with the rule is the stored one, and inconclusive where the simulation has fewer effective events
than the measured sample less background and fakes (no toy of these rows has replicas).
Usage: size_rule.py FOLDER_OF_THE_TOYS --out FILE [--processes 2]"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import drift_study  # noqa: E402
import feature_study  # noqa: E402
import omnifold_toys as toys  # noqa: E402

FEATURE_ROWS, DRIFT_ROWS = ("X1", "X1-torch", "X2", "X3", "X5"), ("W1", "W1-torch", "W4b")


class Counted(BaseException):
    pass


def stop_after_the_count(np, config, simulation, measured, background):
    inputs, _ = COUNT(np, config, simulation, measured, background)
    raise Counted([inputs[k]["effective_events"] for k in ("simulation_with_both_levels", "measured")])


COUNT = toys.omnifold_train.judge_inputs


def sizes(job) -> list:
    row, number = job
    toys.omnifold_train.judge_inputs = stop_after_the_count
    try:
        (feature_study if row in FEATURE_ROWS else drift_study).one_toy((row, number, False) if row in FEATURE_ROWS else (row, number))
    except Counted as found:
        return found.args[0]
    raise SystemExit(f"{row}, toy {number}: the tool did not count")


def table_of(results: list) -> dict:
    wrong = [t.get("beyond", t.get("wrong", True)) for t in results]
    before, after = [t["verdict"] == "ok" for t in results], [t["verdict"] == "ok" and not t["small"] for t in results]

    def numbers(ok):
        return {"ok": sum(ok), "ok_beyond": sum(a and b for a, b in zip(ok, wrong)), "good_but_not_ok": sum(not a and not b for a, b in zip(ok, wrong))}
    return {"toys": len(results), "good": wrong.count(False), "small_simulation": sum(t["small"] for t in results), "without_the_rule": numbers(before), "with_the_rule": numbers(after)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder")
    parser.add_argument("--out", required=True)
    parser.add_argument("--processes", type=int, default=2)
    args = parser.parse_args()
    out = {}
    with ProcessPoolExecutor(args.processes) as pool:
        for row in FEATURE_ROWS + DRIFT_ROWS:
            kind = "feature" if row in FEATURE_ROWS else "drift"
            results = [t for path in sorted(Path(args.folder).glob(f"{kind}-{row}-[0-9]*.json")) for t in json.loads(path.read_text())]
            for t, (simulated, measured) in zip(results, pool.map(sizes, [(row, t["toy"]) for t in results], chunksize=10)):
                t["small"] = simulated < measured
            out[row] = {"all": table_of(results)}
            if "setting" in results[0]:
                out[row]["4_iterations_or_more"] = table_of([t for t in results if t["setting"]["iterations"] >= 4])
            if row in ("X1", "X1-torch"):
                out[row]["cases"] = {str(case): table_of([t for t in results if t["case"] == case]) for case in {str(t["case"]): t["case"] for t in results}.values()}
            print(row, json.dumps(out[row]["all"]), flush=True)
    Path(args.out).write_text(json.dumps(out, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
