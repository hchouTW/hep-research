"""R3 campaign driver (cr-flux-fits plan r15, WP R3, §R): reproduction of the AMS positron diffuse-plus-source fit of
PRL 122, 041102 (2019) on its own table (dataset record positron-flux-2019-v2, data 19 May 2011 to 12 November 2017),
with E1's closed-form model (profile theory:cr-positron-phenomenology, scripts/positron_model.py) fitted through
skills/hep-statistics/scripts/covariance_fit.py, under the error treatment the paper states. No external code (USINE,
DRAGON2) is run.

Every rule below was committed to VALIDATION.md (CRFLUX-R3, rules R3-R*) before the first run on observed data (R9).

  data   --out OUT              the reproduction on the observed table (R3-R2 to R3-R7): the comparison gate on the
                                start point, the free and the null fit through the covariance_fit.py command line, an
                                independent second minimizer, the profile of 1/E_s, both readings of the contour
                                method, the attribution variants (R3-R6), and the §R tolerance table
  toys   --start A --stop B --seed S --toy-seed T [--offset K] [--out OUT]
                                toys A+K..B+K-1 under the null (1/E_s = 0) of the R3 error model (R3-R8): each chunk
                                refits the null to the data (deterministic), draws y ~ N(mu_null, diag sigma^2) from
                                numpy.random.default_rng([T, toy index]) and computes q with the toy minimizer
  summarize --data-result PATH --toys PATH [PATH ...] --out OUT
                                the merged toys and the data result: toy p-value, Chernoff check, report
  check  --a PATH --b PATH [--out OUT]
                                the §0.13 subset check of kind r3-toys: the toys present in both chunk results agree
  selftest                      synthetic (Asimov and seeded noise) closure and timing; no observed data are fitted

Standard library, NumPy and SciPy. Run from any folder; paths are found from this file. Exit 0 ok, 1 a refused or
failed step (recorded in the output), 2 bad input.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# One thread for every BLAS/OpenMP pool, set before NumPy and SciPy are imported (escalation 28, E1's fix): a chunk is
# a one-CPU job. A value set by the caller is kept.
THREAD_VARS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
               "VECLIB_MAXIMUM_THREADS")
for _v in THREAD_VARS:
    os.environ.setdefault(_v, "1")

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[4]
for _p in (PLUGIN, PLUGIN / "skills" / "hep-statistics" / "scripts",
           PLUGIN / "profiles" / "theory" / "cr-positron-phenomenology" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np  # noqa: E402
from scipy import optimize, stats  # noqa: E402

import covariance_fit as cf  # noqa: E402
import positron_model as pm  # noqa: E402

COVFIT = PLUGIN / "skills" / "hep-statistics" / "scripts" / "covariance_fit.py"
MODEL = PLUGIN / "profiles" / "theory" / "cr-positron-phenomenology" / "scripts" / "positron_model.py"
RECORD = PLUGIN / "profiles" / "experiments" / "ams-02" / "datasets" / "positron-flux-2019-v2.json"
E1_DRIVER = PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation" / "e1p" / "e1_campaign.py"
SELF = Path(__file__).resolve()

PARAMS = pm.PARAMETERS  # C_d, gamma_d, C_s, gamma_s, ehat_shift_gev, inv_E_s_per_gev (N13)
INV = 5
ESCALE = 6
# §R R3 target row = PRL 122 Table SII (eplus:C03, eplus:C05; Supplemental Material read 2026-11-29): value, sigma,
# in the fit's units (1/E_s in GeV^-1: 1.23 TeV^-1 = 1.23e-3 GeV^-1)
TARGET = {"C_d": (6.51e-2, 0.14e-2), "gamma_d": (-4.07, 0.06), "C_s": (6.80e-5, 0.15e-5), "gamma_s": (-2.58, 0.05),
          "ehat_shift_gev": (1.10, 0.03), "inv_E_s_per_gev": (1.23e-3, 0.34e-3)}
CHI2_TARGET, DOF_TARGET = 50.0, 68
Z_TARGET = 4.07
# §R tolerance rows of R3, copied unchanged (VALIDATION.md CRFLUX-R3)
WINDOW_PARAM_SIGMA = 0.2
WINDOW_CHI2 = 2.0
WINDOW_Z = 0.15
START = [TARGET[k][0] for k in PARAMS]
PSCALES = [1e-2, 0.1, 1e-5, 0.1, 0.1, 1e-4, 1e-2]
# R3-R3: E + ehat_shift_gev must stay positive at the lowest node (0.5 GeV); the bound is never near the data's value
SHIFT_BOUND = [-0.45, None]
NORM_REL = 0.01  # the correlated 1% normalization error subtracted in quadrature (S02 p. 041102-4, Table SI caption)
# R3-R6 variant A4: E1's energy-scale nuisance, unchanged (E1-R4)
ESCALE_SIGMA = 0.02
ESCALE_SHAPE = {"x": [0.5, 2.0, 300.0, 1000.0], "factor": [2.0, 1.0, 1.0, 1.25]}
# R3-R5: profile grid of 1/E_s, GeV^-1 (0 .. 3 TeV^-1 in 0.05 TeV^-1)
INV_GRID = [round(0.05e-3 * k, 7) for k in range(0, 61)]
COVARIANCE_SOURCE = ("third-party: the error treatment stated by the reproduced paper (AMS, PRL 122, 041102, p. "
                     "041102-4 and Supplemental Table SI caption): per bin sigma^2 = sigma_stat^2 + sigma_syst^2 - "
                     "(0.01 Phi)^2, the correlated 1% normalization error subtracted in quadrature from the total "
                     "systematic error; no bin-to-bin correlation (assumption R3-A1: the paper states none)")


# ------------------------------------------------------------------------------------------------------------ data
def record(path: Path = RECORD):
    """(record, bins (n, 2), values, stat, syst_total, energy_mean) of the dataset record. energy_mean (E~) is read
    only for the attribution variant A2 (R3-R6), never for the primary fit (P19)."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    ext = doc["extension"]
    table = ext["data"]
    edges = np.asarray(table["edges"], dtype=float)
    stat = next(u for u in table["uncertainties"] if u["kind"] == "statistical")
    return (doc, np.column_stack([edges[:-1], edges[1:]]), np.asarray(table["values"], dtype=float),
            np.asarray(stat["values"], dtype=float), np.asarray(ext["ams02:systematic_total"]["values"], dtype=float),
            np.asarray(ext["ams02:representative_abscissa"]["values"], dtype=float))


def sigmas(y, stat, syst, subtract_norm=True):
    """R3-R2: sqrt(stat^2 + syst^2 - (0.01 y)^2); A1 (R3-R6) keeps the 1%."""
    v = stat ** 2 + syst ** 2 - ((NORM_REL * y) ** 2 if subtract_norm else 0.0)
    if np.any(v <= 0):
        raise ValueError("a bin has total variance <= 0 after the 1% subtraction")
    return np.sqrt(v)


def point_flux(theta, x):
    """Plugin for variant A2 (R3-R6): the model at the points x (E~), not the bin average."""
    return pm.flux(theta, np.asarray(x, dtype=float))


def fit_doc(y, sig, bins=None, x=None, start=None, fixed=(), energy_scale=False):
    ds = {"name": "positron-flux-2019-v2", "y": list(map(float, y)), "cov": np.diag(sig ** 2).tolist()}
    if bins is not None:
        ds["bins"] = bins.tolist()
        plugin = {"path": str(MODEL), "function": "predict", "n_params": 6}
    else:
        ds["x"] = list(map(float, x))
        plugin = {"path": str(SELF), "function": "point_flux", "n_params": 6}
    if energy_scale:
        ds["scale_nuisance"] = {"sigma": ESCALE_SIGMA, "kind": "energy", "shape": ESCALE_SHAPE}
    npar = 6 + int(energy_scale)
    doc = {"model": "plugin", "model_options": {"plugin": plugin}, "start": list(start or START), "datasets": [ds],
           "bounds": [None, None, None, None, SHIFT_BOUND, [0.0, None]] + [None] * (npar - 6),
           "scales": PSCALES[:npar]}
    if fixed:
        doc["fixed"] = [{"index": i, "value": float(v)} for i, v in fixed]
    return doc


def cli_fit(doc, work: Path, name: str) -> dict:
    """One fit through the covariance_fit.py command line (`fit --allow-plugin`), as E1."""
    p = work / f"{name}.input.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    cp = subprocess.run([sys.executable, "-B", str(COVFIT), "fit", "--input", str(p), "--allow-plugin"],
                        capture_output=True, text=True, timeout=3600)
    try:
        out = json.loads(cp.stdout)
    except ValueError:
        out = {"status": "failed", "error": cp.stdout[-400:] + cp.stderr[-400:]}
    out["exit_code"] = cp.returncode
    if cp.returncode != 0 and out.get("status") == "ok":
        out["status"] = "failed"
    return out


def lib_fit(doc) -> dict:
    try:
        out = cf.fit_datasets(doc, allow_plugin=True)
        out["status"] = "ok"
    except cf.CovFitError as exc:
        out = {"status": "failed", "error": str(exc)}
    return out


# ------------------------------------------------------------------------------------- R3-R4: the second minimizer
class Chi2:
    """The diagonal chi2 of the bin-averaged model with precomputed Gauss-Legendre nodes (the same quadrature as
    positron_model.bin_average: NODES nodes per bin in ln E). Used by the toys and as the independent check of the
    data fit; it needs no Hessian, so a toy never fails on a flat direction."""

    def __init__(self, bins, sig):
        t, w = np.polynomial.legendre.leggauss(pm.NODES)
        lo, hi = np.log(bins[:, 0]), np.log(bins[:, 1])
        half = 0.5 * (hi - lo)
        self.e = np.exp(0.5 * (hi + lo)[:, None] + half[:, None] * t[None, :])
        self.weights = (half[:, None] * w[None, :] * self.e) / (bins[:, 1] - bins[:, 0])[:, None]
        self.inv_sig = 1.0 / sig
        self.param_scales = np.asarray(PSCALES[:6])

    def mean(self, th):
        c_d, g_d, c_s, g_s, shift, inv_es = th
        eh = self.e + shift
        if np.any(eh <= 0):
            return None
        f = (self.e / eh) ** 2 * (c_d * (eh / pm.E1_GEV) ** g_d + c_s * (eh / pm.E2_GEV) ** g_s * np.exp(-eh * inv_es))
        return np.sum(self.weights * f, axis=1)

    def chi2(self, th, y):
        m = self.mean(th)
        if m is None or not np.all(np.isfinite(m)):
            return 1e300
        r = (y - m) * self.inv_sig
        return float(r @ r)

    def minimize(self, y, starts, null=False):
        """Best of L-BFGS-B runs from each start (scaled coordinates), each polished once from its own end point;
        null fixes 1/E_s = 0. Returns (chi2, theta)."""
        best = (math.inf, None)
        idx = [0, 1, 2, 3, 4] if null else [0, 1, 2, 3, 4, 5]
        bnds = [(None, None)] * 4 + [(SHIFT_BOUND[0] / self.param_scales[4], None)] + ([] if null else [(0.0, None)])
        for s0 in starts:
            base = np.asarray(s0, dtype=float).copy()
            if null:
                base[INV] = 0.0

            def fun(u):
                th = base.copy()
                th[idx] = u * self.param_scales[idx]
                return self.chi2(th, y)
            u = base[idx] / self.param_scales[idx]
            for _ in range(2):
                res = optimize.minimize(fun, u, method="L-BFGS-B", bounds=bnds,
                                        options={"ftol": 1e-15, "gtol": 1e-10, "maxiter": 20000})
                u = res.x
            th = base.copy()
            th[idx] = u * self.param_scales[idx]
            v = self.chi2(th, y)
            if v < best[0]:
                best = (v, th)
        return best


# ---------------------------------------------------------------------------------------------- R3-R5 significance
def significances(q: float) -> dict:
    """R3-R5: the compared reading (a 6D region at n sigma is Delta chi2 <= n^2, so the region that first reaches
    1/E_s = 0 is at Z = sqrt(q)) and the recorded alternative (chi2_6 quantile thresholds)."""
    q = max(q, 0.0)
    cl6 = float(stats.chi2.cdf(q, 6))
    return {"q": q,
            "ams_contour_n2": {"rule": "6D region at n sigma = {Delta chi2 <= n^2} (R3-R5; S02 Fig. 4 insert: the 1 "
                               "sigma region's projection on 1/E_s matches the quoted +-0.34 TeV^-1); Z = sqrt(q)",
                               "z": math.sqrt(q)},
            "alt_chi2_6": {"rule": "6D region at n sigma = {Delta chi2 <= chi2_6 quantile at the two-sided n-sigma "
                           "probability}; recorded, not compared", "cl": cl6,
                           "z": float(stats.norm.isf((1 - cl6) / 2)) if cl6 < 1 else float("inf")},
            "chernoff_1dof": {"rule": "asymptotic one-sided boundary p = P(chi2_1 > q) / 2", "p": float(0.5 * stats.chi2.sf(q, 1)),
                              "z": float(stats.norm.isf(0.5 * stats.chi2.sf(q, 1))) if q > 0 else 0.0}}


def crossing(scan, level, side):
    """1/E_s where the profile Delta chi2 crosses level on the given side of the minimum (linear interpolation)."""
    pts = [(p["inv_E_s_per_gev"], p["delta_chi2"]) for p in scan if p.get("delta_chi2") is not None]
    if not pts:
        return None
    i0 = min(range(len(pts)), key=lambda i: pts[i][1])
    rng = range(i0, 0, -1) if side < 0 else range(i0, len(pts) - 1)
    for i in rng:
        j = i - 1 if side < 0 else i + 1
        (x1, d1), (x2, d2) = pts[i], pts[j]
        if (d1 - level) * (d2 - level) <= 0 and d1 != d2:
            return x1 + (level - d1) * (x2 - x1) / (d2 - d1)
    return None


def tolerance_table(free: dict, z: float) -> dict:
    """The §R R3 rows: each parameter within 0.2 sigma of the target, chi2 within +-2 of 50 (68 dof), and the
    contour-method significance within +-0.15 of 4.07."""
    rows = []
    for k, v in zip(PARAMS, free["theta"]):
        c, s = TARGET[k]
        dev = (v - c) / s
        rows.append({"quantity": k, "value": v, "error": free["theta_errors"][PARAMS.index(k)], "target": c,
                     "target_sigma": s, "deviation_sigma": dev, "window_sigma": WINDOW_PARAM_SIGMA,
                     "pass": abs(dev) <= WINDOW_PARAM_SIGMA})
    rows.append({"quantity": "chi2", "value": free["chi2"], "dof": free["dof"], "target": CHI2_TARGET,
                 "target_dof": DOF_TARGET, "window": WINDOW_CHI2,
                 "pass": abs(free["chi2"] - CHI2_TARGET) <= WINDOW_CHI2 and free["dof"] == DOF_TARGET})
    rows.append({"quantity": "Z_contour", "value": z, "target": Z_TARGET, "window": WINDOW_Z,
                 "pass": abs(z - Z_TARGET) <= WINDOW_Z})
    return {"rows": rows, "all_pass": all(r["pass"] for r in rows)}


def e1_module():
    spec = importlib.util.spec_from_file_location("e1_campaign", E1_DRIVER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def converged(f: dict) -> bool:
    """R3-R4: covariance_fit's verdict (EDM <= 2e-5, positive-definite Hessian on the parameters off their bounds)."""
    return f.get("status") == "ok" and f.get("edm") is not None and f["edm"] <= cf.EDM_MAX


def cmd_data(out: Path | None) -> int:
    t0 = time.time()
    doc, bins, y, stat, syst, emean = record()
    sig = sigmas(y, stat, syst)
    res = {"status": "ok", "record": RECORD.name, "record_status": doc.get("status"),
           "covariance": {"source": COVARIANCE_SOURCE, "n": int(len(y)), "diagonal": True}}
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        res["gate"] = e1_module().gate_start(bins, work)
        if res["gate"]["exit_code"] != 0:
            res.update(status="refused", reason="the start-point prediction is not comparable with the record")
            emit(res, out)
            return 1
        free = cli_fit(fit_doc(y, sig, bins=bins), work, "free")
        null = cli_fit(fit_doc(y, sig, bins=bins, fixed=[(INV, 0.0)]), work, "null")
    res["free"], res["null"] = free, null
    if not (converged(free) and converged(null)):
        res.update(status="not-converged", reason="R3-R4: a primary fit did not converge; nothing is compared (R-3)")
        emit(res, out)
        return 1
    q = 0.0 if INV in (free.get("at_bound") or []) else null["chi2"] - free["chi2"]
    res["significance"] = significances(q)
    # R3-R4: the independent minimizer from two starts must agree within 1e-6 in chi2
    c2 = Chi2(bins, sig)
    f2 = c2.minimize(y, [START, free["theta"]])
    n2 = c2.minimize(y, [START, null["theta"]], null=True)
    res["second_minimizer"] = {"chi2_free": f2[0], "chi2_null": n2[0], "theta_free": f2[1].tolist(),
                               "d_chi2_free": f2[0] - free["chi2"], "d_chi2_null": n2[0] - null["chi2"],
                               "agree": abs(f2[0] - free["chi2"]) <= 1e-6 and abs(n2[0] - null["chi2"]) <= 1e-6}
    if not res["second_minimizer"]["agree"]:
        res.update(status="not-converged", reason="R3-R4: the second minimizer disagrees by more than 1e-6 in chi2")
        emit(res, out)
        return 1
    scan = []
    for v in INV_GRID:
        f = lib_fit(fit_doc(y, sig, bins=bins, start=free["theta"][:INV] + [v], fixed=[(INV, v)]))
        scan.append({"inv_E_s_per_gev": v, "status": f["status"], "chi2": f.get("chi2"),
                     "delta_chi2": (f["chi2"] - free["chi2"]) if "chi2" in f else None})
    res["profile_inv_E_s"] = scan
    res["profile_interval_inv_E_s"] = {
        f"{n}sigma": [crossing(scan, n * n, -1), crossing(scan, n * n, +1)] for n in (1, 2, 3, 4)}
    res["tolerance"] = tolerance_table(free, res["significance"]["ams_contour_n2"]["z"])
    # R3-R6 attribution variants (no window; each a free and a null fit)
    variants = {}
    sig_a1 = sigmas(y, stat, syst, subtract_norm=False)
    for name, kw, sg in (("A1_keep_1pct_normalization", {"bins": bins}, sig_a1),
                         ("A2_model_at_E_tilde", {"x": emean}, sig),
                         ("A4_energy_scale_nuisance", {"bins": bins, "energy_scale": True}, sig)):
        fr = lib_fit(fit_doc(y, sg, **kw))
        st = list(fr["theta"]) if fr["status"] == "ok" else None
        nl = lib_fit(fit_doc(y, sg, **kw, start=(st[:INV] + [0.0]) if st else None, fixed=[(INV, 0.0)]))
        v = {"free": {k: fr.get(k) for k in ("status", "error", "theta", "theta_errors", "chi2", "dof", "edm",
                                              "at_bound", "scale_nuisances")},
             "null": {k: nl.get(k) for k in ("status", "error", "chi2", "edm")}}
        if fr["status"] == "ok" and nl["status"] == "ok":
            qa = 0.0 if INV in (fr.get("at_bound") or []) else nl["chi2"] - fr["chi2"]
            v["q"] = qa
            v["z_contour_n2"] = math.sqrt(max(qa, 0.0))
            v["shift_from_primary_sigma"] = {k: (a - b) / TARGET[k][1]
                                             for k, a, b in zip(PARAMS, fr["theta"], free["theta"])}
        variants[name] = v
    res["variants"] = variants
    res["wall_s"] = round(time.time() - t0, 1)
    res["process"] = process_facts()
    emit(res, out)
    return 0


# -------------------------------------------------------------------------------------------------------- R3-R8 toys
def null_generator(bins, y, sig):
    """The generating point: the null fit to the data (covariance_fit, library call; deterministic)."""
    nl = lib_fit(fit_doc(y, sig, bins=bins, fixed=[(INV, 0.0)]))
    if nl["status"] != "ok":
        return None, nl
    return np.asarray(nl["theta"], dtype=float), nl


def toy_q(c2: Chi2, yt, th0, free_start):
    """q of one toy: the null from the generating point; the free from the generating point (1/E_s = 0) and from the
    data's free point; if the free minimum is above the null one (not possible at the true minima, since the null is
    a feasible point of the free fit), the free fit is restarted from the null solution."""
    cn, tn = c2.minimize(yt, [th0], null=True)
    cfr, tf = c2.minimize(yt, [th0, free_start])
    if cfr > cn:
        cfr2, tf2 = c2.minimize(yt, [tn])
        if cfr2 < cfr:
            cfr, tf = cfr2, tf2
    return cn, cfr, tn, tf


def cmd_toys(start: int, stop: int, seed: int, toy_seed: int, out: Path | None) -> int:
    t0 = time.time()
    _, bins, y, stat, syst, _ = record()
    sig = sigmas(y, stat, syst)
    th0, nl = null_generator(bins, y, sig)
    if th0 is None:
        emit({"status": "failed", "reason": "null fit to the data failed", "null": nl}, out)
        return 1
    c2 = Chi2(bins, sig)
    fs = list(th0[:INV]) + [START[INV]]
    mu = c2.mean(th0)
    toys = []
    for i in range(start, stop):
        rng = np.random.default_rng([toy_seed, i])
        yt = mu + sig * rng.standard_normal(len(mu))
        rec = {"toy": i}
        try:
            cn, cfr, _tn, tf = toy_q(c2, yt, th0, fs)
            if not (math.isfinite(cn) and math.isfinite(cfr)) or cn >= 1e299 or cfr >= 1e299:
                raise FloatingPointError("non-finite chi2")
            rec.update({"status": "ok", "chi2_null": cn, "chi2_free": cfr, "q_raw": cn - cfr,
                        "q": max(cn - cfr, 0.0), "inv_hat": float(tf[INV])})
        except Exception as exc:  # recorded per toy (§0.13: a failed toy fit is an output, not a failed chunk)
            rec.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:300]})
        toys.append(rec)
    n_ok = sum(1 for t in toys if t["status"] == "ok")
    emit({"status": "ok", "range": [start, stop], "chunk_seed": seed, "toy_seed": toy_seed, "n_toys": len(toys),
          "n_ok": n_ok, "n_failed": len(toys) - n_ok,
          "generator": {"theta_null": th0.tolist(), "chi2_null_data": nl["chi2"]},
          "toys": toys, "wall_s": round(time.time() - t0, 1), "process": process_facts()}, out)
    return 0


def process_facts() -> dict:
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


def emit(res: dict, out: Path | None) -> None:
    if out is None:
        print(json.dumps(res))
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=1))


def unwrap(doc):
    """The driver's JSON inside a chunk result file (core/partition keeps it under "result", crflux_job.py tool under
    "output"; a driver result written with --out is read as it is)."""
    if isinstance(doc, dict) and isinstance(doc.get("result"), dict):
        doc = doc["result"]
    if isinstance(doc, dict) and isinstance(doc.get("output"), dict):
        doc = doc["output"]
    return doc if isinstance(doc, dict) else None


def load_toys(paths) -> tuple[list, dict]:
    seen, toys, gens, files = set(), [], set(), []
    for p in map(Path, paths):
        files += sorted(p.rglob("*.json")) if p.is_dir() else [p]
    for f in files:
        try:
            doc = unwrap(json.loads(f.read_text()))
        except ValueError:
            continue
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


def find_data(path: Path) -> dict | None:
    files = sorted(path.rglob("*.json")) if path.is_dir() else [path]
    for f in files:
        try:
            doc = unwrap(json.loads(f.read_text()))
        except ValueError:
            continue
        if doc and "tolerance" in doc:
            return doc
    return None


def cmd_summarize(data_path: Path, toys_paths, out: Path) -> int:
    data_result = find_data(data_path)
    if data_result is None or data_result.get("status") != "ok":
        print(json.dumps({"status": "rejected", "error": "no converged R3 data result"}))
        return 2
    q_obs = data_result["significance"]["q"]
    toys, generator = load_toys(toys_paths)
    if not toys:
        print(json.dumps({"status": "rejected", "error": "no toy records found"}))
        return 2
    ok = np.asarray([t["q"] for t in toys if t["status"] == "ok"])
    n_fail = len(toys) - ok.size
    k = int(np.sum(ok >= q_obs))

    def pz(kk, nn):
        p = kk / nn if nn else None
        lo = float(stats.beta.ppf(0.025, kk, nn - kk + 1)) if kk > 0 else 0.0
        hi = float(stats.beta.ppf(0.975, kk + 1, nn - kk)) if kk < nn else 1.0
        z = (lambda v: float(stats.norm.isf(v)) if v and v > 0 else None)
        return {"k": kk, "n": nn, "p": p, "p_clopper_pearson_95": [lo, hi], "z": z(p), "z_at_p_upper": z(hi)}
    pos = ok[ok > 1e-9]
    ks = stats.kstest(pos, "chi2", args=(1,)) if pos.size else None
    idx = [t["toy"] for t in toys]
    res = {"status": "ok", "q_obs": q_obs, "n_toys": len(toys), "toy_range": [min(idx), max(idx)],
           "toy_indices_contiguous": idx == list(range(min(idx), max(idx) + 1)), "generator": generator,
           "failed_fraction": n_fail / len(toys), "stop_rule_1pct_failed": n_fail / len(toys) > 0.01,
           "toy_calibrated": {"failed_as_exceeding": pz(k + n_fail, ok.size + n_fail), "failed_excluded": pz(k, ok.size),
                              "n_failed": n_fail},
           "chernoff_check": {"fraction_q_zero": float(np.mean(ok <= 1e-9)) if ok.size else None, "expected": 0.5,
                              "ks_positive_vs_chi2_1": None if ks is None else {"statistic": float(ks.statistic),
                                                                                "p": float(ks.pvalue)},
                              "tail_fractions": {str(v): {"toy": float(np.mean(ok >= v)),
                                                          "chernoff": float(0.5 * stats.chi2.sf(v, 1))}
                                                 for v in (1.0, 2.71, 4.0, 9.0, 16.0)}},
           "data": {"tolerance": data_result["tolerance"], "significance": data_result["significance"],
                    "profile_interval_inv_E_s": data_result.get("profile_interval_inv_E_s"),
                    "variants": {n: {kk: v.get(kk) for kk in ("q", "z_contour_n2", "shift_from_primary_sigma")}
                                 | {"chi2": v["free"].get("chi2")} for n, v in data_result["variants"].items()}}}
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps({"status": "ok", "out": str(out)}))
    return 0


def cmd_check(a: Path, b: Path, out: Path | None) -> int:
    """§0.13 / R3-R9: the toys present in both results agree exactly in status and within 1e-9 in q."""
    ta, ga = load_toys([a])
    tb, gb = load_toys([b])
    da, db = {t["toy"]: t for t in ta}, {t["toy"]: t for t in tb}
    common = sorted(set(da) & set(db))
    worst, mism = 0.0, []
    for i in common:
        x, y = da[i], db[i]
        if x["status"] != y["status"]:
            mism.append(i)
        elif x["status"] == "ok":
            worst = max(worst, abs(x["q"] - y["q"]), abs(x["q_raw"] - y["q_raw"]))
    res = {"status": "ok", "common_toys": len(common), "generator_equal": ga == gb, "status_mismatches": mism,
           "max_abs_dq": worst, "tolerance": 1e-9,
           "pass": bool(common) and ga == gb and not mism and worst <= 1e-9}
    emit(res, out)
    return 0 if res["pass"] else 1


# ------------------------------------------------------------------------------------------ selftest (synthetic)
def cmd_selftest() -> int:
    """Synthetic only: (1) the fast mean equals positron_model.bin_average; (2) an Asimov table at the target point
    with the R3 sigmas is refitted to the target (chi2 ~ 0) by covariance_fit and by the second minimizer; (3) on
    five seeded noise tables the second minimizer's chi2 equals covariance_fit's within 1e-6 (free and null); (4) the
    time per toy. Status label: synthetic."""
    t0 = time.time()
    _, bins, y_obs, stat, syst, _ = record()
    sig = sigmas(y_obs, stat, syst)  # the error model's sizes; the observed values are not fitted
    c2 = Chi2(bins, sig)
    th = np.asarray(START)
    d_mean = float(np.max(np.abs(c2.mean(th) / pm.bin_average(th, bins) - 1)))
    asimov = pm.bin_average(th, bins)
    fa = lib_fit(fit_doc(asimov, sig, bins=bins))
    sa = c2.minimize(asimov, [START])
    rel = [abs(a / b - 1) for a, b in zip(fa["theta"], START)] if fa["status"] == "ok" else None
    rows = []
    for s in range(5):
        yt = asimov + sig * np.random.default_rng([12345, s]).standard_normal(len(asimov))
        f = lib_fit(fit_doc(yt, sig, bins=bins))
        n = lib_fit(fit_doc(yt, sig, bins=bins, fixed=[(INV, 0.0)]))
        a = c2.minimize(yt, [START])
        b = c2.minimize(yt, [START], null=True)
        rows.append({"seed": s, "covfit_free": f.get("chi2"), "covfit_null": n.get("chi2"), "own_free": a[0],
                     "own_null": b[0], "covfit_status": [f["status"], n["status"]]})
    t1 = time.time()
    m0 = np.array(START)
    m0[INV] = 0.0
    mu0 = c2.mean(m0)
    for i in range(10):
        toy_q(c2, mu0 + sig * np.random.default_rng([999, i]).standard_normal(len(mu0)), m0, START)
    per_toy = (time.time() - t1) / 10
    ok_free = all(r["covfit_free"] is not None and r["own_free"] - r["covfit_free"] <= 1e-6 for r in rows)
    ok_null = all(r["covfit_null"] is not None and r["own_null"] - r["covfit_null"] <= 1e-6 for r in rows)
    res = {"status": "ok", "label": "synthetic", "mean_max_rel_diff": d_mean,
           "asimov": {"covfit_chi2": fa.get("chi2"), "covfit_max_rel_param_diff": max(rel) if rel else None,
                      "own_chi2": sa[0]}, "noise_tables": rows,
           "own_not_worse_than_covfit": {"free": ok_free, "null": ok_null}, "seconds_per_toy": round(per_toy, 3),
           "wall_s": round(time.time() - t0, 1), "process": process_facts()}
    res["pass"] = bool(d_mean < 1e-12 and fa.get("chi2") is not None and fa["chi2"] < 1e-8 and sa[0] < 1e-8
                       and ok_free and ok_null)
    print(json.dumps(res, indent=1))
    return 0 if res["pass"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("data")
    d.add_argument("--out")
    t = sub.add_parser("toys")
    for k in ("--start", "--stop", "--seed", "--toy-seed"):
        t.add_argument(k, type=int, required=True)
    t.add_argument("--offset", type=int, default=0)
    t.add_argument("--out")
    s = sub.add_parser("summarize")
    s.add_argument("--data-result", required=True)
    s.add_argument("--toys", required=True, nargs="+")
    s.add_argument("--out", required=True)
    c = sub.add_parser("check")
    c.add_argument("--a", required=True)
    c.add_argument("--b", required=True)
    c.add_argument("--out")
    sub.add_parser("selftest")
    a = ap.parse_args(argv)
    if a.cmd == "selftest":
        return cmd_selftest()
    if a.cmd == "summarize":
        return cmd_summarize(Path(a.data_result), a.toys, Path(a.out))
    if a.cmd == "check":
        return cmd_check(Path(a.a), Path(a.b), Path(a.out) if a.out else None)
    out = Path(a.out) if a.out else None
    if a.cmd == "data":
        code = cmd_data(out)
    else:
        if not 0 <= a.start < a.stop:
            print(json.dumps({"status": "rejected", "error": "need 0 <= start < stop"}))
            return 2
        code = cmd_toys(a.start + a.offset, a.stop + a.offset, a.seed, a.toy_seed, out)
    if out is not None:
        print(json.dumps({"status": "ok" if code == 0 else "failed", "out": str(out)}))
    return code


if __name__ == "__main__":
    sys.exit(main())
