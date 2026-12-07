"""INF-2 study block_coverage: coverage of the moving-block percentile interval of core/stats/resample.py for the
mean of AR(1) series, and the undercoverage of the i.i.d. bootstrap as the negative test (task spec Part B section
6.2 INF-2, last acceptance bullet). Development record (source repository only).

Configurations, the 8 tests and the recorded cells are in block_coverage.prereg.json. Each toy draws a stationary AR(1)
series of length n from random.Random(toy_ensemble.toy_seed(seed + k, j)) (configuration k, toy j), then B moving-block
resamples (block length resample.default_block_length(n)) with the same generator, then, where iid_control is set, B
i.i.d. resamples; it counts whether each percentile interval covers the true mean 0.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (the merge file
                                              of batch_campaign.py, or its "merged" counts alone; login node)
All inputs SYNTHETIC.
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

from core.stats import resample as rs  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

METHODS = ("block", "iid")


def series(rho: float, n: int, rng: random.Random) -> list[float]:
    prev = rng.gauss(0.0, 1.0 / math.sqrt(1.0 - rho * rho))
    x = []
    for _ in range(n):
        prev = rho * prev + rng.gauss(0.0, 1.0)
        x.append(prev)
    return x


def locate(prereg: dict, i: int) -> tuple[int, int]:
    start = 0
    for k, conf in enumerate(prereg["configurations"]):
        if i < start + conf["toys"]:
            return k, i - start
        start += conf["toys"]
    raise IndexError(i)


def key(name: str, method: str, cl: float) -> str:
    return f"{name}_{method}_cl{round(cl * 100)}_covered"


def run(prereg: dict, start: int, stop: int) -> dict:
    stat = rs.statistic("mean")
    b = prereg["resamples_per_toy"]
    out = {}
    for conf in prereg["configurations"]:
        out[f"{conf['name']}_toys"] = 0
        for method in METHODS:
            for cl in prereg["cls"]:
                out[key(conf["name"], method, cl)] = 0
    for i in range(start, stop):
        k, j = locate(prereg, i)
        conf = prereg["configurations"][k]
        rng = random.Random(toy_seed(prereg["seed"] + k, j))
        x = series(conf["rho"], conf["n"], rng)
        length = rs.default_block_length(conf["n"])
        reps = {"block": rs.block_replicates(x, stat, b, length, "moving", rng)}
        if conf["iid_control"]:
            reps["iid"] = rs.bootstrap_replicates(x, stat, b, rng)
        out[f"{conf['name']}_toys"] += 1
        for method, values in reps.items():
            for cl in prereg["cls"]:
                low, high = rs.percentile_interval(values, cl)
                out[key(conf["name"], method, cl)] += int(low <= 0.0 <= high)
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    confs = {c["name"]: c for c in prereg["configurations"]}
    cells, inconclusive = {}, False
    for name, conf in confs.items():
        n = merged[f"{name}_toys"]
        if n != conf["toys"]:
            inconclusive = True
        for method in METHODS:
            if method == "iid" and not conf["iid_control"]:
                continue
            for cl in prereg["cls"]:
                c_hat = merged[key(name, method, cl)] / n if n else float("nan")
                cells[(name, method, cl)] = {"configuration": name, "rho": conf["rho"], "n": conf["n"],
                                             "method": method, "cl": cl, "toys": n, "coverage": c_hat,
                                             "binomial_error": math.sqrt(c_hat * (1 - c_hat) / n) if n else None}
    tests, ok = [], True
    for t in prereg["tests"]:
        method = "block" if t["method"] == "moving-block" else "iid"
        cell = cells[(t["config"], method, t["cl"])]
        line = t["cl"] - 0.03
        passed = cell["coverage"] < line if method == "iid" else cell["coverage"] >= line
        ok &= passed
        tests.append(dict(t, coverage=cell["coverage"], binomial_error=cell["binomial_error"], line=line, passed=passed))
    return {"study": prereg["study"], "tests": tests, "cells": list(cells.values()),
            "verdict": "inconclusive" if inconclusive else ("pass" if ok else "fail")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    args = ap.parse_args(argv)
    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    if args.command == "run":
        if not 0 <= args.start < args.stop <= prereg["items"]:
            print(f"range [{args.start}, {args.stop}) outside the {prereg['items']} items", file=sys.stderr)
            return 2
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    merged = json.loads(Path(args.merged).read_text(encoding="utf-8"))
    merged = merged.get("results") or merged.get("merged") or merged  # batch_campaign merge nests the counts
    res = verdict(prereg, merged)
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
