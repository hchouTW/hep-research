"""E1 campaign driver (cr-flux-fits plan r15, WP E1): the positron diffuse-plus-source fit of the time-integrated
positron flux table (dataset record positron-flux-2019-v2, PRL 122, 041102 bins) through
skills/hep-statistics/scripts/covariance_fit.py with the closed-form plugin of profile
theory:cr-positron-phenomenology (scripts/positron_model.py), and the toy calibration of the cutoff test on the
1/E_s = 0 boundary. No external code (USINE, DRAGON2) is run; Gate F does not apply (approval item 8).

Every rule below was committed to VALIDATION.md (CRFLUX-E1, rules E1-R*) before the first run (R9).

  data   --start A --stop B     covariance members A..B-1 (0, 1, 2 -> scale factor 1, 0.5, 2 of the H2 set): build C
                                with build_covariance.py dataset and check it against the committed fingerprint, gate
                                the start-point prediction against the record (contracts/comparison/gate.py), then the
                                free fit and the null fit (1/E_s fixed at 0) through the covariance_fit.py command
                                line, the profile scans of 1/E_s and energy_scale, the fit without the energy-scale
                                nuisance, and both significance readings
  toys   --start A --stop B --seed S --toy-seed T [--offset K]
                                toys A..B-1 under the null of the nominal member (scale 1): the chunk refits the null
                                to the data itself (deterministic), draws y ~ N(mu_null, C) and the auxiliary value of
                                the energy scale ~ N(s_null, sigma), and fits free and null (library fit_datasets, the
                                function `covariance_fit.py fit` calls); q = chi2_null - chi2_free
  summarize --fit-results DIR --toys PATH [PATH ...] --out OUT
                                the merged toys and the fit results: toy p-value, Chernoff check, report

Standard library, NumPy and SciPy. Run from any folder; paths are found from this file. Exit 0 ok, 1 a refused step
(recorded in the output), 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# One thread for every BLAS/OpenMP pool, set before NumPy and SciPy are imported (and inherited by the subprocesses
# below): a chunk is a one-CPU job. Under Slurm's core cpuset OpenBLAS already sizes its pool from the affinity
# mask; this keeps a host without a cpuset from sizing it from the node. A value set by the caller is kept.
THREAD_VARS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
               "VECLIB_MAXIMUM_THREADS")
for _v in THREAD_VARS:
    os.environ.setdefault(_v, "1")

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[4]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

import numpy as np  # noqa: E402
from scipy import stats  # noqa: E402

import covariance_fit as cf  # noqa: E402

COVFIT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "covariance_fit.py"
BUILD = PLUGIN / "skills" / "hep-statistics" / "scripts" / "build_covariance.py"
GATE = PLUGIN / "contracts" / "comparison" / "gate.py"
PROFILE = PLUGIN / "profiles" / "theory" / "cr-positron-phenomenology"
MODEL = PROFILE / "scripts" / "positron_model.py"
RECORDS = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets"
RECORD = RECORDS / "positron-flux-2019-v2.json"
COVSET = PLUGIN / "skills" / "hep-statistics" / "assets" / "crflux-covariance"
MEMBER_STEM = "positron-flux-2019-v2"

# E1-R2: the members, item order puts the nominal first (pilot)
SCALES = (1, 0.5, 2)
# E1-R3: start point = the published values of the fit [eplus:C03, eplus:C05], scales for the minimizer
PARAMS = ("C_d", "gamma_d", "C_s", "gamma_s", "ehat_shift_gev", "inv_E_s_per_gev")
START = [6.51e-2, -4.07, 6.80e-5, -2.58, 1.10, 1.23e-3]
PSCALES = [1e-2, 0.1, 1e-5, 0.1, 0.1, 1e-4, 1e-2]
INV = 5        # index of inv_E_s_per_gev
ESCALE = 6     # index of the energy_scale nuisance (after the six model parameters)
# E1-R4: energy-scale nuisance: sigma 2% on the 2-300 GeV plateau, factor w(E) from the record's statement (4% at
# 0.5 GeV, 2% at 2-300 GeV, 2.5% at 1 TeV) [eplus:C02], linear in ln E between these knots, one fully correlated
# parameter (Derome et al. 2019 give the scale error an infinite correlation length; H2 lengths.json)
ESCALE_SIGMA = 0.02
ESCALE_SHAPE = {"x": [0.5, 2.0, 300.0, 1000.0], "factor": [2.0, 1.0, 1.0, 1.25]}
# E1-R5: scan grids
INV_GRID = [round(0.1e-3 * k, 6) for k in range(0, 41)]          # 0 .. 4 TeV^-1 in 0.1 TeV^-1
ESCALE_GRID = [round(0.005 * k - 0.06, 6) for k in range(0, 25)]  # -6% .. +6% in 0.5%
GATE_PLAN = {"transformations": [{
    "kind": "level-identification", "from": "top-of-atmosphere", "to": "crflux:top-of-instrument",
    "owner": "hep-theory",
    "justification": ("the parametrization describes the flux arriving at the instrument from above the atmosphere; "
                      "the instrument is in low Earth orbit outside the atmosphere and its tables give the flux at the "
                      "top of the instrument, which the collaboration's own fit of this parametrization uses directly "
                      "(eplus:C01); no atmospheric or instrument correction lies between the two levels for this "
                      "observable")}], "mappings": [], "measurement_conditions": {}}


def record(path: Path = RECORD):
    """(record, bins (n, 2), values) of a dataset record: only the bin edges and the values are read; the
    representative abscissa of the table (E~) is never read, so it cannot enter the likelihood (P19, E1-2)."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    table = doc["extension"]["data"]
    edges = np.asarray(table["edges"], dtype=float)
    return doc, np.column_stack([edges[:-1], edges[1:]]), np.asarray(table["values"], dtype=float)


def covariance(scale, work: Path) -> tuple[np.ndarray, dict]:
    """C of member positron-flux-2019-v2@scale<f>, built by build_covariance.py and checked against the committed
    fingerprint (relative 1e-9, as `build_covariance.py set --fingerprints` does)."""
    out = work / f"cov-scale{scale}.json"
    cmd = [sys.executable, "-B", str(BUILD), "dataset", "--record", str(RECORD), "--lengths",
           str(COVSET / "lengths.json"), "--scale", str(scale), "--out", str(out)]
    cp = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if cp.returncode != 0:
        raise RuntimeError(f"build_covariance.py failed ({cp.returncode}): {cp.stdout[-400:]} {cp.stderr[-400:]}")
    c = np.asarray(json.loads(out.read_text())["matrix"], dtype=float)
    member = f"{MEMBER_STEM}@scale{scale}"
    fp = json.loads((COVSET / "fingerprints.json").read_text())["members"][member]
    got = {"n": int(c.shape[0]), "trace": float(np.trace(c)), "logdet": float(np.linalg.slogdet(c)[1])}
    for k in ("trace", "logdet"):
        if abs(got[k] - fp[k]) > 1e-9 * max(1.0, abs(fp[k])):
            raise RuntimeError(f"member {member}: {k} {got[k]!r} differs from the committed fingerprint {fp[k]!r}")
    if got["n"] != fp["n"]:
        raise RuntimeError(f"member {member}: n {got['n']} != {fp['n']}")
    np.linalg.cholesky(c)
    return c, {"member": member, "fingerprint_check": "matches fingerprints.json (n, trace, logdet; relative 1e-9)",
               **got}


def fit_doc(bins, y, c, start=None, fixed=(), center=0.0, energy_scale=True):
    ds = {"name": MEMBER_STEM, "y": list(map(float, y)), "cov": c.tolist(), "bins": bins.tolist()}
    if energy_scale:
        ds["scale_nuisance"] = {"sigma": ESCALE_SIGMA, "kind": "energy", "shape": ESCALE_SHAPE, "center": center}
    npar = 6 + int(energy_scale)
    doc = {"model": "plugin", "model_options": {"plugin": {"path": str(MODEL), "function": "predict", "n_params": 6}},
           "start": list(start or START), "datasets": [ds],
           "bounds": [None] * INV + [[0.0, None]] + [None] * (npar - INV - 1),
           "scales": PSCALES[:npar]}
    if fixed:
        doc["fixed"] = [{"index": i, "value": float(v)} for i, v in fixed]
    return doc


def cli_fit(doc, work: Path, name: str) -> dict:
    """One fit through the covariance_fit.py command line (`fit --allow-plugin`)."""
    p = work / f"{name}.input.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    cp = subprocess.run([sys.executable, "-B", str(COVFIT), "fit", "--input", str(p), "--allow-plugin"],
                        capture_output=True, text=True, timeout=3600)
    try:
        out = json.loads(cp.stdout)
    except ValueError:
        out = {"status": "failed", "error": cp.stdout[-400:] + cp.stderr[-400:]}
    out["exit_code"] = cp.returncode
    return out


def lib_fit(doc) -> dict:
    try:
        out = cf.fit_datasets(doc, allow_plugin=True)
        out["status"] = "ok"
    except cf.CovFitError as exc:
        out = {"status": "failed", "error": str(exc)}
    return out


def significances(q: float) -> dict:
    """E1-R6: the two readings of the observed q = chi2(1/E_s = 0) - chi2(best, 1/E_s >= 0)."""
    q = max(q, 0.0)
    cl6 = float(stats.chi2.cdf(q, 6))
    return {"q": q,
            "ams_contour_6par": {
                "rule": "the smallest n-sigma joint region of the six parameters (Delta chi2 <= chi2_6 quantile at "
                        "the two-sided n-sigma probability) that reaches 1/E_s = 0 (eplus:C05: all six parameters "
                        "varied to map 1-5 sigma regions)",
                "cl": cl6, "z": float(stats.norm.isf((1 - cl6) / 2)) if cl6 < 1 else float("inf")},
            "profile_1dof": {
                "rule": "Wilks with one degree of freedom, one-sided on the boundary (Chernoff: p = P(chi2_1 > q) / 2, "
                        "Z = sqrt(q))", "p": float(0.5 * stats.chi2.sf(q, 1)), "z": math.sqrt(q)}}


def gate_start(bins, work: Path) -> dict:
    sys.path.insert(0, str(PROFILE / "scripts"))
    import make_artifacts  # the profile's generator of the start-point prediction
    pred = make_artifacts.start_point_prediction(bins[:, 0].tolist() + [float(bins[-1, 1])], START)
    pp = work / "start-point.prediction.json"
    pp.write_text(json.dumps(pred, indent=1), encoding="utf-8")
    plan = work / "gate-plan.json"
    # the fitted parameters are the measurement conditions of the gate, equal to the point's own values (as
    # covariance_fit.py does for a grid fit)
    plan.write_text(json.dumps(dict(GATE_PLAN, measurement_conditions=dict(zip(PARAMS, START))), indent=1),
                    encoding="utf-8")
    cp = subprocess.run([sys.executable, "-B", str(GATE), str(pp), str(RECORD), "--plan", str(plan)],
                        capture_output=True, text=True, timeout=600)
    try:
        res = json.loads(cp.stdout)
    except ValueError:
        res = {"status": "unreadable", "raw": cp.stdout[-400:]}
    return {"exit_code": cp.returncode, "status": res.get("status"), "mismatches": res.get("mismatches"),
            "transformations": [t.get("kind") for t in res.get("transformations") or []]}


def emit(res: dict, out: Path | None) -> None:
    """The chunk result: to OUT when given, else the whole JSON on stdout (crflux_job.py tool keeps it as "output")."""
    if out is None:
        print(json.dumps(res))
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=1))


def data_member(item: int) -> tuple[int, dict]:
    scale = SCALES[item]
    t0 = time.time()
    _, bins, y = record()
    res = {"status": "ok", "item": item, "scale": scale, "record": RECORD.name}
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        c, res["covariance"] = covariance(scale, work)
        res["gate"] = gate_start(bins, work)
        if res["gate"]["exit_code"] != 0:
            res["status"] = "refused"
            res["reason"] = "the start-point prediction is not comparable with the record (comparison gate)"
            return 1, res
        free = cli_fit(fit_doc(bins, y, c), work, "free")
        null = cli_fit(fit_doc(bins, y, c, fixed=[(INV, 0.0)]), work, "null")
        res["free"], res["null"] = free, null
        if free.get("status") != "ok" or null.get("status") != "ok":
            res["status"] = "failed"
            return 1, res
        res["significance"] = significances(0.0 if INV in (free.get("at_bound") or [])
                                            else null["chi2"] - free["chi2"])
        st = free["theta"] + [free["scale_nuisances"][0]["s"]]
        scan = []
        for v in INV_GRID:
            f = lib_fit(fit_doc(bins, y, c, start=free["theta"][:INV] + [v], fixed=[(INV, v)]))
            scan.append({"inv_E_s_per_gev": v, "status": f["status"],
                         "chi2": f.get("chi2"), "delta_chi2": (f["chi2"] - free["chi2"]) if "chi2" in f else None})
        res["profile_inv_E_s"] = scan
        escan = []
        for v in ESCALE_GRID:
            f = lib_fit(fit_doc(bins, y, c, start=free["theta"], fixed=[(ESCALE, v)]))
            escan.append({"energy_scale": v, "status": f["status"], "chi2": f.get("chi2"),
                          "delta_chi2": (f["chi2"] - free["chi2"]) if "chi2" in f else None})
        res["profile_energy_scale"] = escan
        res["free_without_energy_scale"] = cli_fit(fit_doc(bins, y, c, energy_scale=False), work, "free-noscale")
        res["null_without_energy_scale"] = cli_fit(fit_doc(bins, y, c, fixed=[(INV, 0.0)], energy_scale=False), work,
                                                   "null-noscale")
        res["start_used"] = st
    res["wall_s"] = round(time.time() - t0, 1)
    return 0, res


def cmd_data(start: int, stop: int, out: Path | None) -> int:
    """Items start..stop-1 (covariance members) in one process; the chunk result lists one entry per member."""
    members, code = [], 0
    for item in range(start, stop):
        c, res = data_member(item)
        code = max(code, c)
        members.append(res)
    emit({"status": "ok" if code == 0 else "failed", "members": members}, out)
    return code


def cmd_toys(start: int, stop: int, seed: int, toy_seed: int, out: Path | None) -> int:
    t0 = time.time()
    _, bins, y = record()
    with tempfile.TemporaryDirectory() as td:
        c, _cinfo = covariance(1, Path(td))
    null = lib_fit(fit_doc(bins, y, c, fixed=[(INV, 0.0)]))
    if null["status"] != "ok":
        emit({"status": "failed", "reason": "null fit to the data failed", "null": null}, out)
        return 1
    th0 = np.asarray(null["theta"], dtype=float)
    s0 = float(null["scale_nuisances"][0]["s"])
    # the generating mean: the null model with the energy scale at its conditional estimate
    mu = _predict(th0, s0, bins)
    chol = np.linalg.cholesky(c)
    toys = []
    for i in range(start, stop):
        rng = np.random.default_rng([toy_seed, i])  # E1-R7a: per toy, from the campaign's toy seed and the index
        yt = mu + chol @ rng.standard_normal(len(mu))
        aux = s0 + ESCALE_SIGMA * rng.standard_normal()
        start_t = list(th0[:INV]) + [0.0]
        fr = lib_fit(fit_doc(bins, yt, c, start=start_t, center=aux))
        nl = lib_fit(fit_doc(bins, yt, c, start=start_t, fixed=[(INV, 0.0)], center=aux))
        rec = {"toy": i, "free_status": fr["status"], "null_status": nl["status"]}
        if fr["status"] == "ok" and nl["status"] == "ok":
            q = nl["chi2"] - fr["chi2"]
            # E1-R6: the free maximum on the boundary is the null itself, so q = 0 there exactly; otherwise q >= 0
            # up to convergence (both fits reach EDM <= 1e-5), clipped at 0
            qv = 0.0 if INV in (fr.get("at_bound") or []) else max(q, 0.0)
            rec.update({"q_raw": q, "q": qv, "inv_hat": fr["theta"][INV], "at_bound": fr.get("at_bound"),
                        "chi2_free": fr["chi2"]})
        else:
            rec["error"] = (fr.get("error") or nl.get("error") or "")[:300]
        toys.append(rec)
    n_ok = sum(1 for t in toys if "q" in t)
    emit({"status": "ok", "range": [start, stop], "chunk_seed": seed, "toy_seed": toy_seed, "n_toys": len(toys), "n_ok": n_ok,
          "n_failed": len(toys) - n_ok,
          "generator": {"theta_null": th0.tolist(), "energy_scale_null": s0, "chi2_null_data": null["chi2"]},
          "toys": toys, "wall_s": round(time.time() - t0, 1), "process": process_facts()}, out)
    return 0


def process_facts() -> dict:
    """The chunk's CPU facts for the run record: the affinity mask's size, the process's thread count (Linux), the
    thread variables, and the CPU time split (a kernel share far above the user share means the job waited on
    system calls, as in Slurm 7916744)."""
    try:
        threads = len(os.listdir("/proc/self/task"))
    except OSError:
        threads = None
    try:
        affinity = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        affinity = None
    t = os.times()
    return {"affinity_cpus": affinity, "threads": threads, "thread_vars": {v: os.environ.get(v) for v in THREAD_VARS},
            "user_cpu_s": round(t.user, 1), "system_cpu_s": round(t.system, 1)}


def _predict(theta, s, bins):
    """The model's prediction on the measured bins at energy scale s (as covariance_fit.fit_datasets builds it)."""
    sys.path.insert(0, str(PROFILE / "scripts"))
    import positron_model as pm
    w = np.interp(np.log(bins), np.log(ESCALE_SHAPE["x"]), ESCALE_SHAPE["factor"])
    t = bins / (1.0 + s * w)
    return pm.bin_average(theta, t) * (t[:, 1] - t[:, 0]) / (bins[:, 1] - bins[:, 0])


def unwrap(doc):
    """The driver's JSON inside a chunk result file: the core/partition runner keeps the job's result under
    "result", and crflux_job.py tool keeps the driver's stdout under "output"; a bare driver result passes through."""
    if isinstance(doc, dict) and isinstance(doc.get("result"), dict):
        doc = doc["result"]
    if isinstance(doc, dict) and "output" in doc:
        doc = doc["output"]
    return doc if isinstance(doc, dict) else None


def load_toys(paths) -> tuple[list, dict]:
    """Toy records from chunk results (files, or folders searched recursively for *.json), each toy index once."""
    seen, toys, gens = set(), [], set()
    files = []
    for p in map(Path, paths):
        files += sorted(p.rglob("*.json")) if p.is_dir() else [p]
    for f in files:
        doc = unwrap(json.loads(f.read_text()))
        if doc is None or "toys" not in doc:
            continue
        gens.add(json.dumps(doc["generator"], sort_keys=True))
        for t in doc["toys"]:
            if t["toy"] in seen:
                raise ValueError(f"toy {t['toy']} appears twice ({f})")
            seen.add(t["toy"])
            toys.append(t)
    if len(gens) > 1:
        raise ValueError("the chunks disagree on the null generating point")
    return sorted(toys, key=lambda t: t["toy"]), (json.loads(gens.pop()) if gens else {})


def cmd_summarize(data_dir: Path, toys_paths, out: Path) -> int:
    by_scale = {}
    for f in sorted(data_dir.rglob("*.json")):  # chunk results: {"members": [...]}, or one member per file
        doc = unwrap(json.loads(f.read_text()))
        if doc is None:
            continue
        for d in doc.get("members", [doc]):
            if "scale" not in d:
                continue
            by_scale[str(d.get("scale"))] = d
    nominal = by_scale.get("1")
    if nominal is None or nominal.get("status") != "ok":
        print(json.dumps({"status": "rejected", "error": "no nominal (scale 1) data result"}))
        return 2
    q_obs = nominal["significance"]["q"]
    toys, generator = load_toys(toys_paths)
    if not toys:
        print(json.dumps({"status": "rejected", "error": "no toy records found"}))
        return 2
    ok = [t["q"] for t in toys if "q" in t]
    n_fail = len(toys) - len(ok)
    k = sum(1 for q in ok if q >= q_obs)
    n = len(ok)
    # E1-R8: failed toys counted as exceeding (conservative); also reported excluded
    k_cons, n_cons = k + n_fail, n + n_fail

    def pz(kk, nn):
        p = kk / nn if nn else None
        lo = float(stats.beta.ppf(0.025, kk, nn - kk + 1)) if kk > 0 else 0.0
        hi = float(stats.beta.ppf(0.975, kk + 1, nn - kk)) if kk < nn else 1.0
        z = (lambda v: float(stats.norm.isf(v)) if v and v > 0 else None)
        return {"k": kk, "n": nn, "p": p, "p_clopper_pearson_95": [lo, hi], "z": z(p), "z_at_p_upper": z(hi)}
    qs = np.asarray(ok)
    frac0 = float(np.mean(qs <= 1e-9)) if n else None
    pos = qs[qs > 1e-9]
    ks = stats.kstest(pos, "chi2", args=(1,)) if pos.size else None
    quant = {}
    for qq in (1.0, 2.71, 4.0, 9.0):
        quant[str(qq)] = {"toy": float(np.mean(qs >= qq)) if n else None, "chernoff": float(0.5 * stats.chi2.sf(qq, 1))}
    idx = [t["toy"] for t in toys]
    res = {"status": "ok", "q_obs": q_obs, "n_toys": len(toys), "toy_range": [min(idx), max(idx)],
           "toy_indices_contiguous": idx == list(range(min(idx), max(idx) + 1)), "generator": generator,
           "failed_fraction": n_fail / len(toys), "stop_rule_2pct_failed": n_fail / len(toys) > 0.02,
           "toy_calibrated": {"failed_as_exceeding": pz(k_cons, n_cons), "failed_excluded": pz(k, n),
                              "n_failed": n_fail},
           "chernoff_check": {"fraction_q_zero": frac0, "expected": 0.5,
                              "ks_positive_vs_chi2_1": None if ks is None else {"statistic": float(ks.statistic),
                                                                                "p": float(ks.pvalue)},
                              "tail_fractions": quant},
           "per_member": {s: {"chi2_free": d["free"]["chi2"], "dof_free": d["free"]["dof"],
                              "chi2_null": d["null"]["chi2"], "significance": d["significance"],
                              "theta": dict(zip(PARAMS, d["free"]["theta"])),
                              "theta_errors": dict(zip(PARAMS, d["free"]["theta_errors"])),
                              "energy_scale": d["free"]["scale_nuisances"][0]}
                          for s, d in by_scale.items() if d.get("status") == "ok"}}
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps({"status": "ok", "out": str(out)}))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("data")
    d.add_argument("--start", type=int, required=True, help="first item (0, 1, 2 -> scale 1, 0.5, 2)")
    d.add_argument("--stop", type=int, required=True)
    d.add_argument("--out", help="result file (default: the result JSON on stdout)")
    t = sub.add_parser("toys")
    for k in ("--start", "--stop", "--seed"):
        t.add_argument(k, type=int, required=True)
    t.add_argument("--toy-seed", type=int, required=True, help="seed of every toy stream, with the toy index: a toy "
                   "is the same whatever chunk or campaign runs it (E1-R7a); the chunk seed is recorded")
    t.add_argument("--offset", type=int, default=0, help="added to start and stop, so a later campaign (another "
                   "partition) continues the toy numbering; a manifest's items start at 0")
    t.add_argument("--out", help="result file (default: the result JSON on stdout)")
    s = sub.add_parser("summarize")
    s.add_argument("--fit-results", required=True, help="folder of the e1-data chunk results")
    s.add_argument("--toys", required=True, nargs="+", help="chunk result files or folders")
    s.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "summarize":
        return cmd_summarize(Path(a.fit_results), a.toys, Path(a.out))
    out = Path(a.out) if a.out else None
    if not 0 <= a.start < a.stop:
        print(json.dumps({"status": "rejected", "error": "need 0 <= start < stop"}))
        return 2
    if a.cmd == "data":
        if a.stop > len(SCALES):
            print(json.dumps({"status": "rejected", "error": f"items are 0..{len(SCALES) - 1}"}))
            return 2
        code = cmd_data(a.start, a.stop, out)
    else:
        code = cmd_toys(a.start + a.offset, a.stop + a.offset, a.seed, a.toy_seed, out)
    if out is not None:
        print(json.dumps({"status": "ok" if code == 0 else "failed", "out": str(out)}))
    return code


if __name__ == "__main__":
    sys.exit(main())
