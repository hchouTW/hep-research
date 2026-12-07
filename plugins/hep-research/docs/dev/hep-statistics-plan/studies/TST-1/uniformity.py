"""TST-1 studies uniformity and power: null size and power of the two-sample, k-sample and goodness-of-fit tests of
core/stats/distribution_tests.py, the engine of skills/hep-statistics/scripts/two_sample.py (task spec Part B section
6.3 TST-1, acceptance). Development record (source repository only).

One script serves both preregistrations (uniformity.prereg.json, power.prereg.json): every item is one toy index j,
and each item evaluates every configuration of the preregistration on its own generator
numpy.random.default_rng(toy_ensemble.toy_seed(seed + c, j)) (configuration c in preregistration order), which draws the
samples first and then the resamples. A configuration counts, per level alpha, the toys with p <= alpha.

Samples (generator names of the preregistration): "gauss" N(0, I_d), optionally with "shift" (added to coordinate 0),
"scale" (coordinate 0 multiplied) or "rho" (coordinates 0 and 1 correlated with coefficient rho, unit marginals);
"mc-weighted" x ~ N(0, 1.5^2 I_d) with weights w = prod_k 1.5 exp(-x_k^2 (1/2 - 1/4.5)) = N(0, I) density / x density,
so the weighted distribution is N(0, I_d) (optionally shifted by "shift" in coordinate 0 of the weighted distribution);
"gof" draws one sample of the declared family.
Methods: "permutation" (dt.permutation_null), "bootstrap" (dt.bootstrap_null), "gof-bootstrap"
(dt.parametric_bootstrap, refit when the parameters are fitted), "gof-reference" (dt.kolmogorov_p, parameters fixed),
"gof-naive-fitted" (dt.kolmogorov_p with parameters fitted to the same sample: the Lilliefors negative control).

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (the merge file of
                                              batch_campaign.py, or its "merged" counts alone; login node)
All inputs SYNTHETIC.
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one CPU per job: no BLAS thread pool
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

from core.stats import distribution_tests as dt  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402


def level_key(alpha: float) -> str:
    return f"a{round(alpha * 1000):03d}"


def draw(spec: dict, n: int, d: int, rng):
    """One sample: (events n x d, weights or None)."""
    import numpy as np
    kind = spec["generator"]
    if kind == "gauss":
        x = rng.normal(size=(n, d))
        if spec.get("rho"):
            r = spec["rho"]
            x[:, 1] = r * x[:, 0] + math.sqrt(1.0 - r * r) * x[:, 1]
        x[:, 0] = x[:, 0] * spec.get("scale", 1.0) + spec.get("shift", 0.0)
        return x, None
    if kind == "mc-weighted":
        x = rng.normal(0.0, 1.5, size=(n, d))
        w = np.prod(1.5 * np.exp(-x ** 2 * (0.5 - 1.0 / 4.5)), axis=1)
        x[:, 0] = x[:, 0] + spec.get("shift", 0.0)
        return x, w
    raise ValueError(f"unknown generator {kind}")


def p_value(conf: dict, rng, resamples: int) -> float:
    method = conf["method"]
    if method.startswith("gof"):
        x = draw_gof(conf, rng)
        fam = conf["family"]
        if method == "gof-reference":
            return dt.kolmogorov_p(float(dt.gof_statistic("ks", fam, conf["parameters"], x)), x.size)
        par = {k: float(v) for k, v in dt.fit_family(fam, x).items()}
        if method == "gof-naive-fitted":
            return dt.kolmogorov_p(float(dt.gof_statistic("ks", fam, par, x)), x.size)
        return dt.parametric_bootstrap(conf["statistic"], fam, par, x, True, resamples, rng)["p_value"]
    events, weights = [], []
    for spec, n in zip(conf["samples"], conf["sizes"]):
        x, w = draw(spec, n, conf["dim"], rng)
        events.append(x)
        weights.append(w)
    pooled = dt.Pooled(events, weights if any(w is not None for w in weights) else None, conf.get("scale", "none"))
    stat = dt.Statistic(conf["statistic"], pooled, bandwidth="median", neighbours=conf.get("neighbours", 5))
    null = dt.permutation_null if method == "permutation" else dt.bootstrap_null
    return null(stat, resamples, rng)["p_value"]


def draw_gof(conf: dict, rng):
    return dt.draw_family(conf["family"], conf["parameters"], conf["n"], rng)


def configurations(prereg: dict) -> list[dict]:
    return prereg["configurations"]


def run(prereg: dict, start: int, stop: int) -> dict:
    import numpy as np
    levels, b = prereg["levels"], prereg["resamples_per_toy"]
    out = {}
    for conf in configurations(prereg):
        out[f"{conf['name']}_toys"] = 0
        for a in levels:
            out[f"{conf['name']}_{level_key(a)}"] = 0
    for j in range(start, stop):
        for c, conf in enumerate(configurations(prereg)):
            rng = np.random.default_rng(toy_seed(prereg["seed"] + c, j))
            p = p_value(conf, rng, b)
            out[f"{conf['name']}_toys"] += 1
            for a in levels:
                out[f"{conf['name']}_{level_key(a)}"] += int(p <= a + 1e-12)
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    levels, n_req = prereg["levels"], prereg["toys_per_configuration"]
    judged = [c for c in configurations(prereg) if c["role"] in ("tested", "negative-control")]
    m = len(judged) * len(levels)
    rows, ok, inconclusive = [], True, False
    z = NormalDist().inv_cdf(1.0 - prereg["family_alpha"] / m) if m else None
    for conf in configurations(prereg):
        n = merged.get(f"{conf['name']}_toys", 0)
        if n != n_req:
            inconclusive = True
        for a in levels:
            k = merged.get(f"{conf['name']}_{level_key(a)}", 0)
            rate = k / n if n else float("nan")
            sigma = math.sqrt(a * (1.0 - a) / n) if n else float("nan")
            row = {"configuration": conf["name"], "role": conf["role"], "level": a, "toys": n, "rejections": k,
                   "rate": rate, "binomial_error": math.sqrt(rate * (1 - rate) / n) if n else float("nan")}
            if conf["role"] == "tested":
                row["rule"] = "two-sided" if conf["continuous"] else "one-sided (discrete statistic)"
                row["bound"] = z * sigma
                row["pass"] = (abs(rate - a) <= z * sigma) if conf["continuous"] else (rate <= a + z * sigma)
                ok &= row["pass"]
            elif conf["role"] == "negative-control":
                row["rule"] = "negative control: rate < alpha - z sigma (the naive reference fails)"
                row["bound"] = z * sigma
                row["pass"] = rate < a - z * sigma
                ok &= row["pass"]
            rows.append(row)
    res = {"study": prereg["study"], "m": m, "z": z, "rows": rows}
    if m:
        res["verdict"] = "inconclusive" if inconclusive else ("pass" if ok else "fail")
    else:
        res["verdict"] = "recorded" if not inconclusive else "inconclusive"
    return res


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
    return 0 if res["verdict"] in ("pass", "recorded") else 1


if __name__ == "__main__":
    sys.exit(main())
