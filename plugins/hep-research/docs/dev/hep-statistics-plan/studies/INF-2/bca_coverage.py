"""INF-2 study bca_coverage: coverage of the BCa interval of core/stats/resample.py for the mean (task spec Part B
section 6.2 INF-2, first acceptance bullets). Development record (source repository only).

Configurations and rules are in bca_coverage.prereg.json: Gaussian n = 100 and exponential n = 200 are tested at 68%
and 95% CL (|C_hat - C| <= 0.02, 4 separate tests); lognormal n = 100 and Gaussian n = 20 are recorded. Each toy draws
its sample and its resamples from random.Random(toy_ensemble.toy_seed(seed + k, j)) (configuration k, toy j), takes
B bootstrap replicates of the mean with resample.bootstrap_replicates and the BCa interval with resample.bca_interval
(jackknife acceleration), and counts whether each interval covers the true mean.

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


def configurations(prereg: dict) -> list[dict]:
    return prereg["tested"] + prereg["recorded"]


def draw(conf: dict, rng: random.Random) -> list[float]:
    par, n = conf["params"], conf["n"]
    if conf["parent"] == "gaussian":
        return [rng.gauss(par["mu"], par["sigma"]) for _ in range(n)]
    if conf["parent"] == "exponential":
        return [rng.expovariate(1.0 / par["scale"]) for _ in range(n)]
    return [math.exp(rng.gauss(par["mu"], par["sigma"])) for _ in range(n)]


def key(conf: dict, cl: float, what: str) -> str:
    return f"{conf['name']}_cl{round(cl * 100)}_{what}"


def run(prereg: dict, start: int, stop: int) -> dict:
    confs, per = configurations(prereg), prereg["toys_per_configuration"]
    stat = rs.statistic(prereg["statistic"])
    out = {}
    for conf in confs:
        out[f"{conf['name']}_toys"] = 0
        out[f"{conf['name']}_undefined"] = 0
        for cl in prereg["cls"]:
            out[key(conf, cl, "covered")] = 0
    for i in range(start, stop):
        k, j = divmod(i, per)
        conf = confs[k]
        rng = random.Random(toy_seed(prereg["seed"] + k, j))
        x = draw(conf, rng)
        reps = rs.bootstrap_replicates(x, stat, prereg["resamples_per_toy"], rng)
        jack = rs.jackknife_values(x, stat)
        theta = stat(x)
        out[f"{conf['name']}_toys"] += 1
        undefined = False
        for cl in prereg["cls"]:
            res = rs.bca_interval(reps, theta, jack, cl)
            if not (math.isfinite(res["low"]) and math.isfinite(res["high"])):
                undefined = True
                continue
            out[key(conf, cl, "covered")] += int(res["low"] <= conf["true_value"] <= res["high"])
        out[f"{conf['name']}_undefined"] += int(undefined)
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    per, tol = prereg["toys_per_configuration"], prereg["tolerance"]
    rows, ok, inconclusive = [], True, False
    tested = {c["name"] for c in prereg["tested"]}
    for conf in configurations(prereg):
        n = merged[f"{conf['name']}_toys"]
        und = merged[f"{conf['name']}_undefined"]
        if n != per:
            inconclusive = True
        for cl in prereg["cls"]:
            c_hat = merged[key(conf, cl, "covered")] / n if n else float("nan")
            err = math.sqrt(c_hat * (1 - c_hat) / n) if n else float("nan")
            row = {"configuration": conf["name"], "cl": cl, "toys": n, "coverage": c_hat, "binomial_error": err,
                   "undefined": und, "role": "tested" if conf["name"] in tested else "recorded"}
            if conf["name"] in tested:
                row["pass"] = abs(c_hat - cl) <= tol
                ok &= row["pass"]
                if und / max(n, 1) > prereg["max_undefined_fraction"]:
                    inconclusive = True
            rows.append(row)
    return {"study": prereg["study"], "rows": rows,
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
