"""UNC-2 study overlap_correlation: does the event-keyed Poisson bootstrap of core/stats/poisson_bootstrap.py recover the
population correlation of measurements on overlapping samples with known overlap fractions (task spec Part B section
6.5 UNC-2, acceptance "correlation coefficients recovered correctly on synthetic data with known overlap fractions";
section 7.1 part 2)? Development record (source repository only).

Each toy draws a Poisson process of events in three classes (A only, shared, B only) with the means of its
configuration, gives every event the key (run = toy index, event = position) under the namespace of its configuration,
computes the two measurements (sums, weighted means of an exponential value, or ratios of passing events) and their
Poisson-bootstrap correlation from `replicas_per_toy` replicas (poisson_bootstrap.bootstrap_sums, the CLI's code path).
The population correlation is the empirical correlation of the two measurements over the toys. The rule is the R1
agreement rule (two estimates of the same quantity) applied to mean bootstrap correlation minus empirical correlation;
its sigma is the bootstrap over batches of 1000 toys (Part B section 4 R2: "sigma_comb estimated by bootstrap when the
compared quantity is a variance or a ratio"). The negative test resamples bin contents (each count independently).
All configurations, the tests and the toy counts are in overlap_correlation.prereg.json.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive per-batch moment sums only (every key
                                              in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged sums (login node)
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

import numpy as np  # noqa: E402

from core.stats import poisson_bootstrap as pb  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

MOMENTS = ("n", "sx", "sy", "sxx", "syy", "sxy", "sb", "sbb", "sc", "scc")


def locate(prereg: dict, i: int) -> tuple[int, int]:
    start = 0
    for k, conf in enumerate(prereg["configurations"]):
        if i < start + conf["toys"]:
            return k, i - start
        start += conf["toys"]
    raise IndexError(i)


def key(name: str, batch: int, moment: str) -> str:
    return f"{name}_b{batch:03d}_{moment}"


def measurements(kind: str) -> list[dict]:
    if kind == "sum":
        return [{"name": "A", "statistic": "sum", "channel": "A"}, {"name": "B", "statistic": "sum", "channel": "B"}]
    if kind == "mean":
        return [{"name": "A", "statistic": "mean", "channel": "A", "value": "x"},
                {"name": "B", "statistic": "mean", "channel": "B", "value": "x"}]
    return [{"name": "A", "statistic": "ratio", "numerator": "Apass", "denominator": "A"},
            {"name": "B", "statistic": "ratio", "numerator": "Bpass", "denominator": "B"}]


def toy(conf: dict, k: int, j: int, prereg: dict):
    """(T_A, T_B, bootstrap correlation, bin-content correlation or None) of toy j of configuration k."""
    gen = np.random.default_rng(toy_seed(prereg["seed"] + k, j))
    counts = [int(gen.poisson(conf["means"][c])) for c in ("a_only", "shared", "b_only")]
    n = sum(counts)
    in_a = np.array([1.0] * (counts[0] + counts[1]) + [0.0] * counts[2])
    in_b = np.array([0.0] * counts[0] + [1.0] * (counts[1] + counts[2]))
    cols = [in_a, in_b]
    if conf["measurement"] == "mean":
        x = gen.exponential(1.0, n)
        cols += [in_a * x, in_b * x]
    elif conf["measurement"] == "ratio":
        passed = (gen.random(n) < conf["pass_probability"]).astype(float)
        cols += [in_a * passed, in_b * passed]
    a = np.column_stack(cols)
    scheme = pb.normalize_scheme({"scope": "cross-analysis", "kind": "data", "namespace": f"{prereg['namespace']}/{k}",
                                  "fields": {"run": "run", "event": "event"}, "stream_policy": "physical-event"})
    hashes = [pb.event_hash(scheme, [j, e]) for e in range(n)]
    sums = pb.bootstrap_sums(hashes, a, 0, prereg["replicas_per_toy"])
    totals = a.sum(axis=0)
    if conf["measurement"] == "sum":
        t_a, t_b, reps = totals[0], totals[1], sums[:, :2]
    elif conf["measurement"] == "mean":
        t_a, t_b = totals[2] / totals[0], totals[3] / totals[1]
        reps = np.column_stack([sums[:, 2] / sums[:, 0], sums[:, 3] / sums[:, 1]])
    else:
        t_a, t_b = totals[2] / totals[0], totals[3] / totals[1]
        reps = np.column_stack([sums[:, 2] / sums[:, 0], sums[:, 3] / sums[:, 1]])
    if not (np.all(np.isfinite(reps)) and math.isfinite(t_a) and math.isfinite(t_b)):
        return None
    rho_boot = float(np.corrcoef(reps, rowvar=False)[0, 1])
    rho_bin = None
    if conf.get("bin_control"):
        r = prereg["replicas_per_toy"]
        rho_bin = float(np.corrcoef(gen.poisson(t_a, r), gen.poisson(t_b, r))[0, 1])
    return float(t_a), float(t_b), rho_boot, rho_bin


def run(prereg: dict, start: int, stop: int) -> dict:
    out = {}
    for conf in prereg["configurations"]:
        out[f"{conf['name']}_failed"] = 0
        for b in range(conf["toys"] // prereg["batch_size"]):
            for m in MOMENTS:
                out[key(conf["name"], b, m)] = 0.0 if m != "n" else 0
    for i in range(start, stop):
        k, j = locate(prereg, i)
        conf = prereg["configurations"][k]
        res = toy(conf, k, j, prereg)
        if res is None:
            out[f"{conf['name']}_failed"] += 1
            continue
        x, y, b, c = res
        batch = j // prereg["batch_size"]
        add = {"n": 1, "sx": x, "sy": y, "sxx": x * x, "syy": y * y, "sxy": x * y, "sb": b, "sbb": b * b,
               "sc": c or 0.0, "scc": (c or 0.0) ** 2}
        for m, v in add.items():
            out[key(conf["name"], batch, m)] += v
    return out


def _pooled(rows) -> dict:
    tot = {m: math.fsum(r[m] for r in rows) for m in MOMENTS}
    n = tot["n"]
    cxy = tot["sxy"] / n - tot["sx"] * tot["sy"] / n ** 2
    cxx = tot["sxx"] / n - (tot["sx"] / n) ** 2
    cyy = tot["syy"] / n - (tot["sy"] / n) ** 2
    r_emp = cxy / math.sqrt(cxx * cyy)
    return {"n": n, "r_emp": r_emp, "boot": tot["sb"] / n, "bin": tot["sc"] / n}


def verdict(prereg: dict, merged: dict) -> dict:
    z = prereg["z_1_minus_alpha_over_2m"]
    z_beta = prereg["z_1_minus_beta"]
    rng = random.Random(prereg["verdict_bootstrap_seed"])
    cells, inconclusive = {}, False
    for conf in prereg["configurations"]:
        nb = conf["toys"] // prereg["batch_size"]
        rows = [{m: merged[key(conf["name"], b, m)] for m in MOMENTS} for b in range(nb)]
        failed = merged[f"{conf['name']}_failed"]
        whole = _pooled(rows)
        if whole["n"] + failed != conf["toys"]:
            inconclusive = True
        deltas, bins = [], []
        for _ in range(prereg["verdict_bootstrap_resamples"]):
            p = _pooled([rows[rng.randrange(nb)] for _ in range(nb)])
            deltas.append(p["boot"] - p["r_emp"])
            bins.append(p["bin"] - p["r_emp"])
        sd = lambda v: math.sqrt(math.fsum((d - math.fsum(v) / len(v)) ** 2 for d in v) / (len(v) - 1))  # noqa: E731
        cells[conf["name"]] = {"configuration": conf["name"], "toys": whole["n"], "failed": failed,
                               "empirical_correlation": whole["r_emp"], "mean_bootstrap_correlation": whole["boot"],
                               "delta": whole["boot"] - whole["r_emp"], "sigma_comb": sd(deltas),
                               "analytic_correlation": conf.get("analytic_correlation"),
                               "bin_content_delta": (whole["bin"] - whole["r_emp"]) if conf.get("bin_control") else None,
                               "bin_content_sigma": sd(bins) if conf.get("bin_control") else None}
    tests, ok = [], True
    for t in prereg["tests"]:
        c = cells[t["config"]]
        if t["kind"] == "agreement":
            bound = z * c["sigma_comb"]
            passed = abs(c["delta"]) <= bound
            power = (z + z_beta) * c["sigma_comb"] <= prereg["power_tolerance_relative"] * abs(c["empirical_correlation"])
            tests.append(dict(t, delta=c["delta"], bound=bound, passed=passed, power_requirement_held=power))
        else:
            bound = z * c["bin_content_sigma"]
            passed = abs(c["bin_content_delta"]) > bound
            tests.append(dict(t, delta=c["bin_content_delta"], bound=bound, passed=passed))
        ok &= passed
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
