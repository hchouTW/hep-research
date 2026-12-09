"""INF-4 studies boundary_mixture and davies_negative: the null distribution of the nested likelihood ratio q of
skills/hep-statistics/scripts/model_comparison.py (task spec Part B section 6.2 INF-4, acceptance). Development record
(source repository only).

One script serves both preregistrations (boundary_mixture.prereg.json, davies_negative.prereg.json). Every item is
one toy index j; each configuration c (preregistration order) draws its toy with the model's own generator at the
true null point theta_true, generator stream model.rng seeded toy_ensemble.toy_seed(seed + c, j), and evaluates q with
the tool's own code (model_comparison.Nested.statistic: the null and alternative fits with their convergence verdicts,
and with a scan the maximum over the grid). A configuration counts, per threshold u, the toys with q >= u; a toy whose
fits do not converge or whose q is negative beyond the tolerance is counted failed (and in the tail).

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

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one CPU per job: no BLAS thread pool
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

import model_comparison as mc  # noqa: E402
from core.stats.toy_ensemble import rng_factory_for, toy_seed  # noqa: E402


def threshold_key(k: int) -> str:
    return f"u{k}"


def build(conf: dict):
    """The model and the nested problem of a configuration."""
    entry = {"model": conf["model"], "data": conf["data"]}
    if "generator" in conf:
        entry["generator"] = conf["generator"]
    model = mc.load_model(entry, conf["name"], True, HERE)
    davies = list(conf.get("scan", {}))
    return model, mc.Nested(model, conf["tested"], davies, conf.get("scan"))


def run(prereg: dict, start: int, stop: int) -> dict:
    out = {}
    for conf in prereg["configurations"]:
        out[f"{conf['name']}_toys"] = 0
        out[f"{conf['name']}_failed"] = 0
        for k in range(len(prereg["thresholds"])):
            out[f"{conf['name']}_{threshold_key(k)}"] = 0
    built = [build(conf) for conf in prereg["configurations"]]
    for j in range(start, stop):
        for c, (conf, (model, problem)) in enumerate(zip(prereg["configurations"], built)):
            rng = rng_factory_for(model.rng)(toy_seed(prereg["seed"] + c, j))
            toy = model.toy_generator("plug-in", conf["theta_true"])(rng, j)
            try:
                st = problem.statistic(mc.toy_dataset(model, toy))
                ok = st["converged"] and st["nests"]
            except mc.FitFailed:
                ok = False
            out[f"{conf['name']}_toys"] += 1
            if not ok:
                out[f"{conf['name']}_failed"] += 1
            for k, t in enumerate(prereg["thresholds"]):
                out[f"{conf['name']}_{threshold_key(k)}"] += int((not ok) or st["q"] >= t["u"])
    return out


def mixture_p(u: float, weights, offset: int) -> float:
    return mc.mixture_sf(u, weights, offset)


def verdict(prereg: dict, merged: dict) -> dict:
    """Approximation rule (R1): per tested comparison |p_approx / p_toy - 1| <= tau + z sigma_rel; a negative
    control must give |p_control / p_toy - 1| > tau + z sigma_rel; the Davies trials factor TF = p_toy / p_local must
    be >= tf_min where the preregistration asks for it."""
    tau, n_req = prereg["tau_approx"], prereg["toys_per_configuration"]
    m = prereg["m"]
    z = NormalDist().inv_cdf(1.0 - prereg["family_alpha"] / (2 * m))
    rows, ok, inconclusive = [], True, False
    for conf in prereg["configurations"]:
        n = merged.get(f"{conf['name']}_toys", 0)
        f = merged.get(f"{conf['name']}_failed", 0)
        if n != n_req or f > prereg["max_failed_fraction"] * n:
            inconclusive = True
        for k, t in enumerate(prereg["thresholds"]):
            kk = merged.get(f"{conf['name']}_{threshold_key(k)}", 0)
            p_toy = kk / n if n else float("nan")
            sigma_rel = math.sqrt(p_toy * (1 - p_toy) / n) / p_toy if n and kk else float("inf")
            bound = tau + z * sigma_rel
            for ref in conf["references"]:
                p_ref = mixture_p(t["u"], ref["weights"], ref["dof_offset"])
                dev = p_ref / p_toy - 1.0 if p_toy else float("inf")
                row = {"configuration": conf["name"], "threshold": t["u"], "label": t.get("label"),
                       "reference": ref["name"], "role": ref["role"], "toys": n, "failed": f, "tail_count": kk,
                       "p_toy": p_toy, "p_reference": p_ref, "relative_deviation": dev, "sigma_rel": sigma_rel,
                       "bound": bound}
                if ref["role"] == "tested":   # no toy in the tail: no comparison, never a pass (step-8 r1 N2)
                    row["pass"] = kk > 0 and abs(dev) <= bound
                elif ref["role"] == "negative-control":
                    row["pass"] = abs(dev) > bound
                    if "tf_min" in ref:   # the control is wrong enough only with TF >= tf_min: else no verdict
                        row["trials_factor"] = p_toy / p_ref if p_ref else float("inf")
                        row["tf_min"] = ref["tf_min"]
                        row["design_valid"] = row["trials_factor"] >= ref["tf_min"]
                        inconclusive |= not row["design_valid"]
                ok &= row.get("pass", True)
                rows.append(row)
    res = {"study": prereg["study"], "m": m, "z": z, "tau_approx": tau, "rows": rows,
           "verdict": "inconclusive" if inconclusive else ("pass" if ok else "fail")}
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
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
