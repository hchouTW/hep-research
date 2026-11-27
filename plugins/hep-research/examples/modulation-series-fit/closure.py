"""T1 (cr-flux-fits) synthetic closure of modulation_series_fit.py over the AMS-02 per-rotation period grid (criterion
T1-1, with the tau alternatives of T1-3), by the design committed in VALIDATION.md CRFLUX-T1 before any toy ran.

  closure.py configs --out DIR
      writes the four toy-set configurations (one per tau alternative) and sets.json into DIR
  closure.py chunk --start A --stop B --seed S [--out OUT]
      builds the set's configuration in memory from this file and this plugin's records (as `configs` writes), then
      fits toys [A, B) of the campaign's item list: item i belongs to set i // N_PER_SET, toy i % N_PER_SET; a chunk
      never spans two sets; toy seeds come from the set's closure.seed and the toy index (toy_seed), so a toy is the
      same whatever the chunking (S is recorded only); one JSON line on stdout and, with --out, the same in OUT
  closure.py summarize --inputs FILE... --out OUT
      the T1-1 quantities per set, by the committed rules

Thread pools are pinned to one before NumPy loads, and nothing touches the file system inside a fit (escalation 28).
Truth (synthetic, labelled so): ln J_LIS(R) = ln N_s - 2.8 ln R + 1.5 ln(R^2 / (R^2 + R0_s^2)) per GV at the knots
(the LIS is the spline through them, so no model error), the force field, and phi(BR) of phi_truth below on the union
of the proton and helium rotations (H1 records; each species' missing rotations are masked).
"""
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_v] = "1"

import argparse  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

N_PER_SET = 600                       # >= 500 converged toys needed per set (T1-1)
TAUS = (675.0, 135.0, 27.0, 0.0)      # H2's tau_corr_days, the slowest-coupled first (the pilot chunk is set 0)
SEED = {675.0: 2611281, 135.0: 2611282, 27.0: 2611283, 0.0: 2611284}
KNOT_RANGE_GV = (0.07, 150.0)
N_KNOTS = 8
DATASET_DIR = "profiles/experiments/ams-02/datasets/"
LENGTHS = "skills/hep-statistics/assets/crflux-covariance/lengths.json"
SPECIES = {"p": {"z": 1, "a": 1, "norm": 1.0e4, "r0": 1.0, "record": DATASET_DIR + "proton-flux-br-2025.json",
                 "range": [1.0, 41.9], "derive": True},
           "he": {"z": 2, "a": 4, "norm": 1.5e3, "r0": 2.0, "record": DATASET_DIR + "helium-flux-br-2025.json",
                  "range": [1.92, 21.1], "derive": False}}
PHI_BOUNDS = [0.05, 2.0]
START_KNOT_OFFSET = 0.05              # toys start away from the truth: free knots + 0.05 in ln flux ...
START_PHI_GV = 0.6                    # ... and every phi at 0.6 GV (recorded; never at the truth)


def phi_truth(rotation: int) -> float:
    """A smooth solar-cycle-like series with a short-period ripple, in GV (synthetic)."""
    k = rotation - 2426
    return 0.65 + 0.20 * math.sin(2 * math.pi * k / 148.0 + 0.3) + 0.03 * math.sin(2 * math.pi * k / 7.3)


def knots():
    lo, hi = (math.log(v) for v in KNOT_RANGE_GV)
    return [math.exp(lo + (hi - lo) * k / (N_KNOTS - 1)) for k in range(N_KNOTS)]


def truth_ln_flux(s, r):
    sp = SPECIES[s]
    return math.log(sp["norm"]) - 2.8 * math.log(r) + 1.5 * math.log(r * r / (r * r + sp["r0"] ** 2))


def lowest_probed_lis_rigidity(s, phi_min):
    """The smallest LIS rigidity the series' bins reach at the smallest true phi (force field, E' = E + Z phi)."""
    from core.constants.physical import nuclear_mass_gev
    sp = SPECIES[s]
    m = nuclear_mass_gev(sp["z"], sp["a"])
    r_lo = sp["range"][0]
    e = math.sqrt((r_lo * sp["z"]) ** 2 + m * m) - m + sp["z"] * phi_min
    return math.sqrt(e * (e + 2 * m)) / sp["z"]


def rotations(root: Path, periods=None):
    out = {}
    for s, sp in SPECIES.items():
        rec = json.loads((root / sp["record"]).read_text(encoding="utf-8"))
        for row in rec["extension"]["ams02:periods"]:
            if periods is None or row["period"] in periods:
                out[row["period"]] = row["bartels_rotation"]
    return out


def config(root: Path, tau: float, periods=None, n=N_PER_SET) -> dict:
    """The configuration of one toy set; periods restricts the grid (tests only)."""
    ks = knots()
    rot = rotations(root, periods)
    truth = {f"lis_{s}_knot_{k}": truth_ln_flux(s, r) for s in SPECIES for k, r in enumerate(ks)}
    truth.update({f"phi_{lab}_gv": phi_truth(br) for lab, br in rot.items()})
    phi_min = min(phi_truth(br) for br in rot.values())
    fixed = {}   # P16: no anchor, so one LIS convention is fixed: the knots below the probed LIS rigidities
    for s in SPECIES:
        r_min = lowest_probed_lis_rigidity(s, phi_min)
        fixed.update({f"lis_{s}_knot_{k}": truth[f"lis_{s}_knot_{k}"] for k, r in enumerate(ks) if r < r_min})
    start = {n_: (v if n_ in fixed else v + START_KNOT_OFFSET) for n_, v in truth.items() if n_.startswith("lis_")}
    start["phi_gv"] = START_PHI_GV
    series = []
    for s, sp in SPECIES.items():
        rec = json.loads((root / sp["record"]).read_text(encoding="utf-8"))
        if periods is not None:
            rec["extension"]["ams02:periods"] = [q for q in rec["extension"]["ams02:periods"] if q["period"] in periods]
        series.append({"name": s, "measurement": rec, "species": s, "range": sp["range"],
                       "derive_time_independent": sp["derive"]})
    return {"status": "synthetic",
            "lis": {"source": "spline", "species": {s: {"z": v["z"], "a": v["a"], "knots_gv": ks}
                                                    for s, v in SPECIES.items()}},
            "series": series,
            "covariance": {"lengths": str(root / LENGTHS), "scale": 1.0, "tau_corr_days": [tau]},
            "modulation": {"model": "force-field", "bounds": {"phi_gv": PHI_BOUNDS}},
            "fixed": fixed,
            "closure": {"truth": truth, "tau_corr_days": tau, "n": n, "seed": SEED[tau], "first": 0, "start": start}}


def set_names():
    return [f"tau{int(t)}d" for t in TAUS]


def cmd_configs(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for t, name in zip(TAUS, set_names()):
        cfg = config(PLUGIN, t)
        for entry, (s, sp) in zip(cfg["series"], SPECIES.items()):
            entry["measurement"] = str(PLUGIN / sp["record"])     # by path in the written file
        (out / f"{name}.json").write_text(json.dumps(cfg, indent=1) + "\n")
    (out / "sets.json").write_text(json.dumps({"sets": set_names(), "taus": list(TAUS), "n_per_set": N_PER_SET},
                                              indent=1) + "\n")
    print(json.dumps({"written": set_names()}))
    return 0


def run_chunk(start: int, stop: int, seed: int, periods=None, n_per_set=N_PER_SET) -> dict:
    import modulation_series_fit as tool
    k = start // n_per_set
    if (stop - 1) // n_per_set != k or k >= len(TAUS):
        raise SystemExit("a chunk must lie inside one toy set")
    cfg = config(PLUGIN, TAUS[k], periods)          # the records are read once, when the model is built
    cfg["closure"]["first"] = start - k * n_per_set
    cfg["closure"]["n"] = stop - start
    res = tool.run_closure(cfg, PLUGIN)
    res["set"], res["manifest_seed"] = set_names()[k], seed
    res["process"] = {"affinity": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
                      "thread_vars": {v: os.environ.get(v) for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS")},
                      "user_s": os.times().user, "system_s": os.times().system}
    return res


def cmd_chunk(args):
    import propagation_fit as pf_tool
    res = run_chunk(args.start, args.stop, args.seed)
    text = json.dumps(pf_tool._jsonable(res))
    if args.out:
        Path(args.out).write_text(text + "\n")
    print(text)
    return 0


def _ks_normal(x):
    from scipy import stats
    return float(stats.kstest(x, "norm").pvalue)


def summarize(results: list) -> dict:
    """T1-1 per set (committed rules): over converged toys, per period bias_p = mean(phi_hat - phi_true) /
    std(phi_hat); the period-averaged |bias| <= 0.1 (and the signed mean reported); mean pulls m_p = mean over toys of
    (phi_hat - phi_true) / sigma_hat, sqrt(n) m_p KS against N(0, 1) across periods, p > 0.01; n_converged >= 500;
    failed toys within the 99.9% Poisson quantile of the pilot-based expected count (committed in VALIDATION)."""
    import numpy as np
    by = {}
    for r in results:
        by.setdefault(r["set"], []).append(r)
    out = {}
    for name, parts in sorted(by.items()):
        cl = parts[0]["closure"]
        names = cl["parameters"]
        truth = cl["truth"]
        toys = sorted((t for p in parts for t in p["closure"]["toys"]), key=lambda t: t["index"])
        idx = [t["index"] for t in toys]
        if len(set(idx)) != len(idx):
            raise SystemExit(f"{name}: duplicate toys")
        ok = [t for t in toys if t["converged"]]
        phis = [j for j, n in enumerate(names) if n.startswith("phi_")]
        x = np.array([[t["x"][j] for j in phis] for t in ok])
        s = np.array([[t["sigma"][j] for j in phis] for t in ok])
        t0 = np.array([truth[names[j]] for j in phis])
        n = len(ok)
        bias = (x - t0).mean(axis=0) / x.std(axis=0, ddof=1)
        pulls = (x - t0) / s
        mean_pull = pulls.mean(axis=0)
        out[name] = {"n_toys": len(toys), "n_converged": n, "n_failed": len(toys) - n,
                     "failed_reasons": sorted({str(t.get("reason")) for t in toys if not t["converged"]}),
                     "n_periods": len(phis),
                     "period_averaged_abs_bias_sigma": float(np.mean(np.abs(bias))),
                     "period_averaged_signed_bias_sigma": float(np.mean(bias)),
                     "max_abs_bias_sigma": float(np.max(np.abs(bias))),
                     "mean_pull_ks_p": _ks_normal(mean_pull * math.sqrt(n)),
                     "pull_width_mean": float(pulls.std(axis=0, ddof=1).mean()),
                     "per_period": {names[j]: {"bias_sigma": float(b), "mean_pull": float(mp)}
                                    for j, b, mp in zip(phis, bias, mean_pull)},
                     "outer_iterations_max": max((t.get("outer_iterations") or 0) for t in toys),
                     "sweeps_max": max((t.get("max_sweeps") or 0) for t in toys),
                     "start_equals_truth": cl["start_equals_truth"]}
        out[name]["T1-1"] = {"periods_at_least_100": len(phis) >= 100, "n_at_least_500": n >= 500,
                             "bias": out[name]["period_averaged_abs_bias_sigma"] <= 0.1,
                             "mean_pulls_ks": out[name]["mean_pull_ks_p"] > 0.01}
    return {"sets": out}


def cmd_summarize(args):
    results = []
    for f in args.inputs:
        doc = json.loads(Path(f).read_text())
        for key in ("result", "output"):   # unwrap crflux_job / runner envelopes
            while isinstance(doc, dict) and key in doc and "closure" not in doc:
                doc = doc[key]
        results.append(doc)
    res = summarize(results)
    Path(args.out).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: v["T1-1"] for k, v in res["sets"].items()}, indent=1))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("configs")
    c.add_argument("--out", required=True)
    k = sub.add_parser("chunk")
    k.add_argument("--start", type=int, required=True)
    k.add_argument("--stop", type=int, required=True)
    k.add_argument("--seed", type=int, required=True)
    k.add_argument("--out")
    s = sub.add_parser("summarize")
    s.add_argument("--inputs", nargs="+", required=True)
    s.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    return {"configs": cmd_configs, "chunk": cmd_chunk, "summarize": cmd_summarize}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
