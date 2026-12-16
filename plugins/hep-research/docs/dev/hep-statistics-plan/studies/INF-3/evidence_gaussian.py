"""INF-3 study evidence_gaussian: accuracy of the core nested-sampling evidence on Gaussian likelihoods with analytic
ln Z, and its agreement with bridge sampling (task spec Part B section 6.2 INF-3, acceptance and correctness
conditions). Development record (source repository only).

Models, seeds and rules are in evidence_gaussian2.prereg.json (evidence_gaussian.prereg.json is superseded and was
never run: its seed bases overlapped other studies). Item i runs core/stats/evidence.py nested_sampling on
model i % 6 with seed toy_seed(seed, i), samples the posterior with core/stats/mcmc.py sample_chains (seed
toy_seed(seed + 1, i)), checks the INF-3 convergence conditions, and runs bridge_sampling (seed toy_seed(seed + 2, i)).

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

import numpy as np  # noqa: E402

from core.stats import evidence as ev, mcmc  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

FIELDS = ("items", "primary_pass", "secondary_pass", "bridge_not_run", "errors", "sum_dlnz", "sum_dlnz_sq",
          "sum_pull", "sum_pull_sq", "sum_bridge_dlnz", "sum_bridge_pull", "sum_bridge_pull_sq")


def model_arrays(mod: dict):
    d = mod["d"]
    sd = np.asarray(mod["sd"], float)
    cov = np.full((d, d), mod["rho"]) * np.outer(sd, sd)
    np.fill_diagonal(cov, sd * sd)
    lo = np.asarray(mod.get("lo_vec", [mod.get("lo")] * d), float)
    hi = np.asarray(mod.get("hi_vec", [mod.get("hi")] * d), float)
    return np.asarray(mod["mean"], float), cov, lo, hi


def one_item(prereg: dict, i: int) -> dict:
    models = prereg["models"]
    mod = models[i % len(models)]
    mean, cov, lo, hi = model_arrays(mod)
    d = mean.size
    prec, logdet = np.linalg.inv(cov), float(np.linalg.slogdet(cov)[1])
    const = -0.5 * logdet - 0.5 * d * math.log(2 * math.pi)
    log_v = float(np.sum(np.log(hi - lo)))

    def loglike(t):
        r = np.asarray(t) - mean
        return float(-0.5 * r @ prec @ r) + const

    def log_q(t):
        x = np.asarray(t)
        if np.any(x < lo) or np.any(x > hi):
            return -math.inf
        return loglike(t) - log_v
    exact = ev.gaussian_box_log_evidence(mean, cov, lo, hi)["ln_z"]
    z = prereg["z"]
    out = {"model": mod["name"]}
    tr, _ = ev.prior_transform([("uniform", None, (a, b)) for a, b in zip(lo, hi)])
    try:
        ns = ev.nested_sampling(loglike, tr, d, seed=toy_seed(prereg["seed"], i))
    except (mcmc.SamplerError, mcmc.BayesError):
        out["error"] = True
        return out
    out["dlnz"] = ns["ln_z"] - exact
    out["pull"] = out["dlnz"] / ns["ln_z_error"]
    out["primary"] = abs(out["dlnz"]) <= 0.1 + z * ns["ln_z_error"]
    n_draws = prereg["draws_per_chain"]["d <= 2" if d <= 2 else "d >= 5"]
    draws, _ = mcmc.sample_chains(log_q, mean, n_draws, chains=4, seed=toy_seed(prereg["seed"] + 1, i),
                                  scales=np.sqrt(np.diag(cov)))
    summ = mcmc.summarize(draws, [f"x{k}" for k in range(d)], (0.5,))
    ok = all(r.get("rhat", math.inf) <= mcmc.RHAT_MAX and r.get("ess_bulk", 0) >= mcmc.ESS_MIN
             and r.get("ess_tail", 0) >= mcmc.ESS_MIN for r in summ.values())
    if not ok:
        out["bridge_not_run"] = True
        return out
    br = ev.bridge_sampling(log_q, draws, toy_seed(prereg["seed"] + 2, i))
    out["bridge_dlnz"] = br["ln_z"] - exact
    out["bridge_pull"] = out["bridge_dlnz"] / br["ln_z_error"] if br["ln_z_error"] > 0 else math.inf
    out["secondary"] = abs(ns["ln_z"] - br["ln_z"]) <= z * math.hypot(ns["ln_z_error"], br["ln_z_error"])
    return out


def run(prereg: dict, start: int, stop: int) -> dict:
    counts = {f"{m['name']}_{f}": 0 for m in prereg["models"] for f in FIELDS}
    for i in range(start, stop):
        r = one_item(prereg, i)
        k = r["model"] + "_"
        counts[k + "items"] += 1
        if r.get("error"):
            counts[k + "errors"] += 1
            continue
        counts[k + "primary_pass"] += int(r["primary"])
        counts[k + "sum_dlnz"] += r["dlnz"]
        counts[k + "sum_dlnz_sq"] += r["dlnz"] ** 2
        counts[k + "sum_pull"] += r["pull"]
        counts[k + "sum_pull_sq"] += r["pull"] ** 2
        if r.get("bridge_not_run"):
            counts[k + "bridge_not_run"] += 1
            continue
        counts[k + "secondary_pass"] += int(r["secondary"])
        counts[k + "sum_bridge_dlnz"] += r["bridge_dlnz"]
        counts[k + "sum_bridge_pull"] += r["bridge_pull"]
        counts[k + "sum_bridge_pull_sq"] += r["bridge_pull"] ** 2
    return counts


def verdict(prereg: dict, merged: dict) -> dict:
    rows, fail, inconclusive = [], False, False
    per = prereg["replications_per_model"]
    for m in prereg["models"]:
        g = {f: merged[f"{m['name']}_{f}"] for f in FIELDS}
        n = g["items"]
        ok_n = n - g["errors"]
        br_n = ok_n - g["bridge_not_run"]
        row = {"model": m["name"], "items": n, "primary_pass": g["primary_pass"], "secondary_pass": g["secondary_pass"],
               "bridge_not_run": g["bridge_not_run"], "errors": g["errors"],
               "average_dlnz": g["sum_dlnz"] / ok_n if ok_n else None,
               "rms_pull": math.sqrt(g["sum_pull_sq"] / ok_n) if ok_n else None,
               "average_pull": g["sum_pull"] / ok_n if ok_n else None,
               "bridge_average_dlnz": g["sum_bridge_dlnz"] / br_n if br_n else None,
               "bridge_rms_pull": math.sqrt(g["sum_bridge_pull_sq"] / br_n) if br_n else None}
        if n != per:
            inconclusive = True
        if g["primary_pass"] < ok_n or g["errors"] or g["secondary_pass"] < br_n:
            fail = True
        if g["bridge_not_run"]:
            inconclusive = True
        rows.append(row)
    v = "fail" if fail else ("inconclusive" if inconclusive else "pass")
    return {"study": prereg["study"], "z": prereg["z"], "m": prereg["m"], "rows": rows, "verdict": v}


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
    merged = merged.get("results") or merged.get("merged") or merged
    res = verdict(prereg, merged)
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
