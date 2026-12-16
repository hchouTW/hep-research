"""INF-5 study coverage: frequentist coverage of the REML route and prior-predictive coverage of the full Bayesian route
of skills/hep-statistics/scripts/partial_pooling.py (task spec Part B section 6.2 INF-5, "coverage verified with toys";
coverage part of the section 7.1 test set). Development record (source repository only).

Every item is one replicate j. For each REML configuration c (preregistration order) the group parameters theta_g ~
N(mu_true, tau^2) and the estimates y_g ~ N(theta_g, s_g^2) are drawn from numpy.random.default_rng(
toy_ensemble.toy_seed(seed + c, j)) and the tool's operation reml runs end to end (partial_pooling.execute); counted per
level: the mHK interval of mu contains mu_true, the Q-profile interval of tau contains tau, and (recorded, not tested)
the plug-in Wald interval of mu contains mu_true. For the Bayesian configuration (index c = number of REML
configurations) mu and tau are first drawn from the analysis priors, then theta_g and y_g as above, and the operation
bayes runs with seed toy_ensemble.toy_seed(tool_seed, j); counted per level: the equal-tailed credible intervals of mu,
tau and theta of the first group contain their true values. A run whose status is not ok counts as failed and as not
covering.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path
from statistics import NormalDist
from types import SimpleNamespace

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one CPU per job: no BLAS thread pool
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

import numpy as np  # noqa: E402

import partial_pooling as pp  # noqa: E402
from core.stats import applicability as ap  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402


def level_key(cl: float) -> str:
    return f"c{round(cl * 1000):03d}"


def _inside(iv: dict, truth: float) -> bool:
    lo, hi = iv.get("lower"), iv.get("upper")
    return lo is not None and hi is not None and lo <= truth <= hi


def _groups(y, s) -> list:
    return [{"name": f"g{k}", "estimate": float(v), "se": float(e)} for k, (v, e) in enumerate(zip(y, s))]


def _uniform(lohi) -> dict:
    return {"component": "uniform", "params": {"lower": lohi[0], "upper": lohi[1]}}


def run(prereg: dict, start: int, stop: int) -> dict:
    levels = prereg["levels"]
    confs, bay = prereg["reml_configurations"], prereg["bayes"]
    out = {}
    for conf in confs:
        out[f"{conf['name']}_runs"] = 0
        out[f"{conf['name']}_failed"] = 0
        for cl in levels:
            for what in ("mu", "tau", "wald"):
                out[f"{conf['name']}_{what}_cover_{level_key(cl)}"] = 0
    out["bayes_runs"] = 0
    out["bayes_failed"] = 0
    for cl in levels:
        for what in ("mu", "tau", "theta1"):
            out[f"bayes_{what}_cover_{level_key(cl)}"] = 0
    options = ap.read_options(None, pp.PoolingInputError)
    reml_args = SimpleNamespace(command="reml", allow_plugin=False, extension_registry=None, applicability=None)
    bayes_args = SimpleNamespace(command="bayes", allow_plugin=False, extension_registry=None, applicability=None)
    for j in range(start, stop):
        for c, conf in enumerate(confs):
            rng = np.random.default_rng(toy_seed(prereg["seed"] + c, j))
            s = np.asarray(conf["groups_se"], float)
            theta = prereg["mu_true"] + conf["tau"] * rng.standard_normal(len(s))
            y = theta + s * rng.standard_normal(len(s))
            res = pp.execute(reml_args, {"groups": _groups(y, s), "cl": levels}, options, HERE)
            out[f"{conf['name']}_runs"] += 1
            if res.get("status") != "ok":
                out[f"{conf['name']}_failed"] += 1
                continue
            for cl in levels:
                k = pp._key(cl)
                out[f"{conf['name']}_mu_cover_{level_key(cl)}"] += int(_inside(res["mu"]["intervals"][k],
                                                                               prereg["mu_true"]))
                out[f"{conf['name']}_tau_cover_{level_key(cl)}"] += int(_inside(res["tau"]["intervals"][k], conf["tau"]))
                out[f"{conf['name']}_wald_cover_{level_key(cl)}"] += int(_inside(res["mu"]["plugin_intervals"][k],
                                                                                 prereg["mu_true"]))
        c = len(confs)
        rng = np.random.default_rng(toy_seed(prereg["seed"] + c, j))
        s = np.asarray(bay["groups_se"], float)
        mu = float(rng.uniform(*bay["prior_mu"]))
        tau = float(rng.uniform(*bay["prior_tau"]))
        theta = mu + tau * rng.standard_normal(len(s))
        y = theta + s * rng.standard_normal(len(s))
        priors = {"mu": _uniform(bay["prior_mu"]), "tau": _uniform(bay["prior_tau"])}
        doc = {"groups": _groups(y, s), "cl": levels, "priors": priors,
               "sensitivity": {"mu": [priors["mu"]], "tau": [priors["tau"]]},
               "seed": toy_seed(prereg["tool_seed"], j), "draws": bay["draws"], "chains": bay["chains"]}
        res = pp.execute(bayes_args, doc, options, HERE)
        out["bayes_runs"] += 1
        if res.get("status") != "ok":
            out["bayes_failed"] += 1
            continue
        for cl in levels:
            k = pp._key(cl)
            out[f"bayes_mu_cover_{level_key(cl)}"] += int(_inside(res["mu"]["intervals"][k], mu))
            out[f"bayes_tau_cover_{level_key(cl)}"] += int(_inside(res["tau"]["intervals"][k], tau))
            out[f"bayes_theta1_cover_{level_key(cl)}"] += int(_inside(res["groups"][0]["intervals"][k],
                                                                      float(theta[0])))
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    """Section 7.1 coverage rule (CMB-2 pattern): per tested (configuration, quantity, level) the coverage is >= C -
    delta, delta = min(0.03, 0.3 (1 - C)); runs not ok count as not covering. The plug-in Wald coverage is recorded."""
    levels, n_req = prereg["levels"], prereg["items"]
    rows, ok, inconclusive = [], True, False
    tested = [(conf["name"], q) for conf in prereg["reml_configurations"] for q in ("mu", "tau")]
    tested += [("bayes", q) for q in ("mu", "tau", "theta1")]
    for name, q in tested:
        n = merged.get(f"{name}_runs", 0)
        f = merged.get(f"{name}_failed", 0)
        if n != n_req or f > prereg["max_failed_fraction"] * n:
            inconclusive = True
        for cl in levels:
            k = merged.get(f"{name}_{q}_cover_{level_key(cl)}", 0)
            delta = min(0.03, 0.3 * (1.0 - cl))
            cov = k / n if n else float("nan")
            row = {"configuration": name, "quantity": q, "level": cl, "runs": n, "failed": f, "covered": k,
                   "coverage": cov, "line": cl - delta, "delta": delta,
                   "binomial_error": math.sqrt(cov * (1 - cov) / n) if n else float("nan"),
                   "pass": bool(n) and cov >= cl - delta}
            ok &= row["pass"]
            rows.append(row)
    recorded = []
    for conf in prereg["reml_configurations"]:
        n = merged.get(f"{conf['name']}_runs", 0)
        for cl in levels:
            k = merged.get(f"{conf['name']}_wald_cover_{level_key(cl)}", 0)
            recorded.append({"configuration": conf["name"], "quantity": "mu plug-in Wald (recorded, not tested)",
                             "level": cl, "coverage": k / n if n else float("nan")})
    m = len(tested) * len(levels)
    return {"study": prereg["study"], "m": m, "z": NormalDist().inv_cdf(1 - prereg["family_alpha"] / m), "rows": rows,
            "recorded": recorded, "verdict": "inconclusive" if inconclusive else ("pass" if ok else "fail")}


def main(argv=None) -> int:
    ap_ = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap_.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    args = ap_.parse_args(argv)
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
