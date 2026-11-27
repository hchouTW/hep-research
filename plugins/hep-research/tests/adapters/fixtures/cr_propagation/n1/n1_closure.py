"""N1 (cr-flux-fits) synthetic closure of the shared spline LIS with the Voyager 1 anchor (card step 3, criteria
N1-1 to N1-3), driven through `propagation_fit.py spline-lis`.

  n1_closure.py configs --plugin-root ROOT --out DIR
      writes the toy-set configurations (knot alternatives x with / without the Voyager anchor) into DIR
  n1_closure.py chunk --start A --stop B --seed S [--out OUT]
      builds the set's configuration in memory from this file and this plugin's records (the same as `configs`
      writes), then fits toys [A, B) of the campaign's item list: item i belongs to set i // N_PER_SET, toy i % N_PER_SET; a chunk
      never spans two sets; the toy seeds come from each set's closure.seed and the toy index (toy_seed), so a toy is
      the same whatever the chunking (S is recorded only); the result is printed as one JSON line (the output that
      tools/crflux_job.py tool records) and, with --out, also written there
  n1_closure.py summarize --configs DIR --inputs FILE... --out OUT
      the N1-1 and N1-2 quantities, by the rules committed in VALIDATION.md CRFLUX-N1 before any toy ran

Thread pools are pinned to one before NumPy loads, and nothing touches the file system inside a fit (escalation 28).
Truth (synthetic): ln J_LIS(R) = ln N_s - 2.8 ln R + 1.5 ln(R^2 / (R^2 + R0_s^2)) per GV at the knots, the LIS being
the spline through those knot values (no model error); phi series p1-p4 = 0.45, 0.60, 0.75, 0.90 GV.
"""
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_v] = "1"

import argparse  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

N_PER_SET = 1000
KNOT_RANGE_GV = (0.07, 150.0)
KNOT_COUNTS = (8, 12)            # N1-3: the knot count is a model alternative; 8 is the nominal (N1-1 judged on it)
SPECIES = {"p": {"z": 1, "a": 1, "norm": 1.0e4, "r0": 1.0},
           "he": {"z": 2, "a": 4, "norm": 1.5e3, "r0": 2.0}}
PHI_TRUE = {"p1": 0.45, "p2": 0.60, "p3": 0.75, "p4": 0.90}
PHI_BOUNDS = [0.05, 2.0]
AMS_RANGE_GV = [1.0, 100.0]
SEED = {(8, True): 2611271, (8, False): 2611272, (12, True): 2611273, (12, False): 2611274}
DATASET_DIR = "profiles/experiments/ams-02/datasets/"
AMS = {"p": DATASET_DIR + "proton-flux-2021-review.json", "he": DATASET_DIR + "helium-flux-2021-review.json"}
VOYAGER = {"p": (DATASET_DIR + "voyager1-proton-lis-2016.json", 3), "he": (DATASET_DIR + "voyager1-helium-lis-2016.json", 2)}


def knots(n):
    lo, hi = (math.log(v) for v in KNOT_RANGE_GV)
    return [math.exp(lo + (hi - lo) * k / (n - 1)) for k in range(n)]


def truth_ln_flux(s, r):
    sp = SPECIES[s]
    return math.log(sp["norm"]) - 2.8 * math.log(r) + 1.5 * math.log(r * r / (r * r + sp["r0"] ** 2))


def lowest_ams_lis_rigidity(s):
    """The smallest LIS rigidity the AMS bins reach at the smallest true phi (force field, E' = E + Z phi)."""
    from core.constants.physical import nuclear_mass_gev
    sp = SPECIES[s]
    m = nuclear_mass_gev(sp["z"], sp["a"])
    r_lo = {"p": 1.0, "he": 1.92}[s]
    e = math.sqrt((r_lo * sp["z"]) ** 2 + m * m) - m + sp["z"] * min(PHI_TRUE.values())
    return math.sqrt(e * (e + 2 * m)) / sp["z"]


def config(root: Path, n_knots: int, anchor: bool) -> dict:
    ks = knots(n_knots)
    truth = {f"lis_{s}_knot_{k}": truth_ln_flux(s, r) for s in SPECIES for k, r in enumerate(ks)}
    truth.update({f"phi_{p}_gv": v for p, v in PHI_TRUE.items()})
    datasets = []
    for s in SPECIES:
        for p in PHI_TRUE:
            datasets.append({"name": f"ams_{s}_{p}", "measurement": str(root / AMS[s]), "species": s, "period": p,
                             "range": AMS_RANGE_GV,
                             "covariance": {"statistical": "uncorrelated", "acceptance": "uncorrelated",
                                            "unfolding": "uncorrelated", "rigidity_scale": "uncorrelated"}})
        if anchor:
            rec, nseg = VOYAGER[s]
            for g in range(nseg):
                datasets.append({"name": f"voyager_{s}_seg{g}", "measurement": str(root / rec),
                                 "payload_path": ["ams02:segments", g, "data"], "species": s, "unmodulated": True,
                                 "covariance": {"statistical_and_point_to_point": "uncorrelated",
                                                "absolute_intensity": "fully-correlated"}})
    fixed = {}
    if not anchor:  # P16: without an anchor one LIS convention is fixed: the knots below the AMS-probed rigidities
        for s in SPECIES:
            r_min = lowest_ams_lis_rigidity(s)
            fixed.update({f"lis_{s}_knot_{k}": truth[f"lis_{s}_knot_{k}"] for k, r in enumerate(ks) if r < r_min})
    return {"status": "synthetic",
            "lis": {"form": "spline", "species": {s: {"z": v["z"], "a": v["a"], "knots_gv": ks} for s, v in SPECIES.items()}},
            "datasets": datasets, "modulation": {"bounds": {f"phi_{p}_gv": PHI_BOUNDS for p in PHI_TRUE}},
            "fixed": fixed, "optimizer": {"max_evaluations": 4000},
            "closure": {"truth": truth, "n": N_PER_SET, "seed": SEED[(n_knots, anchor)], "first": 0}}


def set_names():
    return [f"knots{n}-{'anchor' if a else 'noanchor'}" for n in KNOT_COUNTS for a in (True, False)]


def cmd_configs(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    names = []
    for n in KNOT_COUNTS:
        for a in (True, False):
            name = f"knots{n}-{'anchor' if a else 'noanchor'}"
            (out / f"{name}.json").write_text(json.dumps(config(Path(args.plugin_root), n, a), indent=1) + "\n")
            names.append(name)
    (out / "sets.json").write_text(json.dumps({"sets": names, "n_per_set": N_PER_SET}, indent=1) + "\n")
    print(json.dumps({"written": names}))
    return 0


def cmd_chunk(args):
    import propagation_fit as fit_tool
    import numpy as np
    sets = set_names()
    k = args.start // N_PER_SET
    if (args.stop - 1) // N_PER_SET != k or k >= len(sets):
        raise SystemExit("a chunk must lie inside one toy set")
    n_knots, anchor = KNOT_COUNTS[k // 2], k % 2 == 0
    cfg = config(PLUGIN, n_knots, anchor)    # the records are read once, when the model is built
    cfg["closure"]["first"] = args.start - k * N_PER_SET
    cfg["closure"]["n"] = args.stop - args.start
    res = fit_tool.run_spline_lis(cfg, PLUGIN)
    res["set"], res["manifest_seed"] = sets[k], args.seed
    res["process"] = {"affinity": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
                      "thread_vars": {v: os.environ.get(v) for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS")},
                      "user_s": os.times().user, "system_s": os.times().system}
    text = json.dumps(fit_tool._jsonable(res))
    if args.out:
        Path(args.out).write_text(text + "\n")
    print(text)
    return 0


def _ks_normal(x):
    from scipy import stats
    return float(stats.kstest(x, "norm").pvalue)


def summarize(results: list, sets_cfg: dict) -> dict:
    """N1-1 and N1-2 per the committed rules: bias_j = mean(x_j - t_j) / std(x_j) over converged toys, parameter-
    averaged |bias| <= 0.1; mean pulls sqrt(n) mean(pull_j) KS against N(0, 1) across parameters, p > 0.01; each
    parameter's pulls KS against N(0, 1), p > 0.01; correlation of the toy estimates, max |corr(phi, knot)| over the
    free parameters, with a 500-resample bootstrap spread (seed 2611275)."""
    import numpy as np
    by = {}
    for r in results:
        by.setdefault(r["set"], []).append(r)
    out = {}
    for name, parts in sorted(by.items()):
        names = parts[0]["parameters"]
        truth = parts[0]["closure"]["truth"]
        toys = sorted((t for p in parts for t in p["closure"]["toys"]), key=lambda t: t["index"])
        idx = [t["index"] for t in toys]
        if len(set(idx)) != len(idx):
            raise SystemExit(f"{name}: duplicate toys")
        ok = [t for t in toys if t["converged"]]
        x = np.array([t["x"] for t in ok])
        s = np.array([t["sigma"] for t in ok])
        t0 = np.array([truth[n] for n in names])
        pulls = (x - t0) / s
        n = len(ok)
        bias = (x - t0).mean(axis=0) / x.std(axis=0, ddof=1)
        zmean = pulls.mean(axis=0) * math.sqrt(n)
        per = {nm: {"bias_sigma": float(b), "mean_pull": float(pulls[:, j].mean()),
                    "pull_width": float(pulls[:, j].std(ddof=1)), "ks_p": _ks_normal(pulls[:, j])}
               for j, (nm, b) in enumerate(zip(names, bias))}
        corr = np.corrcoef(x, rowvar=False)
        phis = [j for j, nm in enumerate(names) if nm.startswith("phi_")]
        kn = [j for j, nm in enumerate(names) if nm.startswith("lis_")]

        def mx(c):
            return float(np.max(np.abs(c[np.ix_(phis, kn)])))
        rng = np.random.default_rng(2611275)
        boot = [mx(np.corrcoef(x[rng.integers(0, n, n)], rowvar=False)) for _ in range(500)]
        j_phi, j_kn = np.unravel_index(np.argmax(np.abs(corr[np.ix_(phis, kn)])), (len(phis), len(kn)))
        out[name] = {"n_toys": len(toys), "n_converged": n, "failed_fraction": 1 - n / len(toys),
                     "failed_reasons": sorted({str(t.get("reason")) for t in toys if not t["converged"]}),
                     "parameters": names, "per_parameter": per,
                     "parameter_averaged_abs_bias_sigma": float(np.mean(np.abs(bias))),
                     "mean_pull_ks_p": _ks_normal(zmean), "min_pull_ks_p": float(min(v["ks_p"] for v in per.values())),
                     "max_abs_corr_phi_knot": mx(corr), "max_abs_corr_pair": [names[phis[j_phi]], names[kn[j_kn]]],
                     "max_abs_corr_bootstrap_std": float(np.std(boot, ddof=1)),
                     "correlation": corr.tolist()}
    verdict = {}
    for nk in KNOT_COUNTS:
        a, b = out.get(f"knots{nk}-anchor"), out.get(f"knots{nk}-noanchor")
        if a:
            verdict[f"knots{nk}"] = {
                "N1-1": {"bias": a["parameter_averaged_abs_bias_sigma"] <= 0.1, "mean_pulls": a["mean_pull_ks_p"] > 0.01,
                         "widths": a["min_pull_ks_p"] > 0.01, "n": a["n_toys"] >= 1000,
                         "failed_fraction_ok": a["failed_fraction"] <= 0.02}}
            if b:
                verdict[f"knots{nk}"]["N1-2"] = {
                    "anchor_below_0.9": a["max_abs_corr_phi_knot"] < 0.9,
                    "at_least_0.1_lower": b["max_abs_corr_phi_knot"] - a["max_abs_corr_phi_knot"] >= 0.1,
                    "n_without_anchor": b["n_toys"] >= 1000,
                    "failed_fraction_ok": a["failed_fraction"] <= 0.02 and b["failed_fraction"] <= 0.02}
    return {"sets": out, "verdict": verdict, "nominal_knots": KNOT_COUNTS[0]}


def cmd_summarize(args):
    results = []
    for f in args.inputs:
        doc = json.loads(Path(f).read_text())
        for key in ("result", "output"):   # unwrap crflux_job / runner envelopes
            while isinstance(doc, dict) and key in doc and "closure" not in doc:
                doc = doc[key]
        results.append(doc)
    res = summarize(results, json.loads((Path(args.configs) / "sets.json").read_text()))
    Path(args.out).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res["verdict"], indent=1))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("configs")
    c.add_argument("--plugin-root", required=True)
    c.add_argument("--out", required=True)
    k = sub.add_parser("chunk")
    k.add_argument("--start", type=int, required=True)
    k.add_argument("--stop", type=int, required=True)
    k.add_argument("--seed", type=int, required=True)
    k.add_argument("--out")
    s = sub.add_parser("summarize")
    s.add_argument("--configs", required=True)
    s.add_argument("--inputs", nargs="+", required=True)
    s.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    return {"configs": cmd_configs, "chunk": cmd_chunk, "summarize": cmd_summarize}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
