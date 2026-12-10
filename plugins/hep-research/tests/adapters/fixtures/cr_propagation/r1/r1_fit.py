#!/usr/bin/env python3
"""cr-flux-fits R1: reproduce the review's smooth-break fit of the proton flux (ams02:C78) by rule R1-R1.

Usage: r1_fit.py --out DIR [--plugin-root ROOT]

Reads H1's record profiles/experiments/ams-02/datasets/proton-flux-2021-review.json, fits the review's own form
(plugin review_smooth_break.py, beside this file) with skills/hep-statistics/scripts/covariance_fit.py (the CLI for
the fit of record, its fit_datasets function for the profile scans and studies), and writes into DIR:
  inputs/*.json (covariance_fit inputs), fit-of-record.json (the CLI output), summary.json (verdict, intervals,
  convergence, studies; relative paths only). Prints the summary's verdict as JSON with a "status" key.
Exit 0 when the rule ran (whatever the verdict), 1 when a fit failed or did not converge, 2 on bad input.
Closed form, deterministic, no external code; seconds of CPU.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy import optimize

HERE = Path(__file__).resolve().parent
PLUGIN = HERE / "review_smooth_break.py"
NAMES = ["C", "gamma", "dgamma", "s", "R0_gv"]
COMPARED = [1, 2, 3, 4]
# ams02:C78 (plan §R R1 row): value, +error, -error (fit), as printed
PUBLISHED = {"gamma": (-2.853, 0.002, 0.003), "dgamma": (0.22, 0.03, 0.02), "s": (0.09, 0.03, 0.02),
             "R0_gv": (331.0, 51.0, 37.0)}
PUBLISHED_C = 0.447
CHI2_PUB, DOF_PUB = 25.0, 26
START = [0.42, -2.85, 0.22, 0.09, 330.0]
BOUNDS = [[1e-3, 10.0], [-4.0, -1.5], [1e-3, 2.0], [1e-3, 5.0], [20.0, 20000.0]]
SCALES = [0.003, 0.003, 0.03, 0.03, 40.0]
R_MIN_GV = 45.0


def load(plugin_root):
    path = plugin_root / "profiles/experiments/ams-02/datasets/proton-flux-2021-review.json"
    raw = path.read_bytes()
    rec = json.loads(raw)
    ext = rec["extension"]
    flux_table = ext["data"]
    edges = np.asarray(flux_table["edges"], dtype=float)
    comp = {u["name"]: np.asarray(u["values"], dtype=float) for u in flux_table["uncertainties"]}
    sel = np.where(edges[:-1] >= R_MIN_GV)[0]
    bins = np.stack([edges[sel], edges[sel + 1]], axis=1)
    return {"record": str(path.relative_to(plugin_root)), "sha256": hashlib.sha256(raw).hexdigest(),
            "status": rec["status"], "bins": bins, "y": np.asarray(flux_table["values"], dtype=float)[sel],
            "comp": {k: v[sel] for k, v in comp.items()},
            "sys_total": np.asarray(ext["ams02:systematic_total"]["values"], dtype=float)[sel]}


def doc_for(d, sigma2, function="bin_average", x=None, fixed=None, start=None, multistart=None):
    ds = {"name": "proton-flux-2021-review", "y": d["y"].tolist(), "cov": np.diag(sigma2).tolist()}
    if x is None:
        ds["bins"] = d["bins"].tolist()
    else:
        ds["x"] = list(map(float, x))
    doc = {"model": "plugin",
           "model_options": {"plugin": {"path": str(PLUGIN), "function": function, "n_params": 5}},
           "datasets": [ds], "start": list(start or START), "bounds": BOUNDS, "scales": SCALES}
    if fixed:
        doc["fixed"] = [{"index": i, "value": v} for i, v in fixed.items()]
    if multistart is not None:
        doc["multistart"] = multistart
    return doc


def run_fit(cf, doc):
    return cf.fit_datasets(doc, allow_plugin=True, base_dir=HERE)


def chi2_fn(d, sigma2, function="bin_average", x=None):
    sys.path.insert(0, str(HERE))
    import review_smooth_break as m
    f = getattr(m, function)
    arg = d["bins"] if x is None else np.asarray(x)

    def chi2(theta):
        r = d["y"] - f(theta, arg)
        return float(np.sum(r * r / sigma2))
    return chi2


def convergence(chi2, theta):
    """Rule R1-R1 (4): sigma_f, then the verdict in whitened coordinates on -ln L = chi2 / 2."""
    nll = lambda t: 0.5 * chi2(t)
    t0 = np.asarray(theta, dtype=float)
    rng = np.random.default_rng(20261129)
    f0 = nll(t0)
    h = 1e-4 * np.asarray(SCALES)
    # Hessian of -ln L in the parameter coordinates (central differences, steps 1e-4 of the scales)
    k = len(t0)
    hess = np.zeros((k, k))
    for i in range(k):
        for j in range(i, k):
            def at(si, sj):
                z = t0.copy()
                z[i] += si * h[i]
                z[j] += sj * h[j]
                return nll(z)
            hess[i, j] = hess[j, i] = (at(1, 1) - at(1, -1) - at(-1, 1) + at(-1, -1)) / (4 * h[i] * h[j])
    lchol = np.linalg.cholesky(hess)  # raises if not positive definite
    # sigma_f: 20 evaluations at 1e-9 relative displacements, minus their quadratic prediction
    dev = []
    for _ in range(20):
        dt = t0 * 1e-9 * rng.standard_normal(k)
        dev.append(nll(t0 + dt) - f0 - 0.5 * dt @ hess @ dt)
    sigma_f = float(np.sqrt(np.mean(np.square(dev))))
    # whitened coordinates u = L^T (t - t0): t = t0 + L^-T u; unit Hessian there
    linv_t = np.linalg.inv(lchol.T)
    g = np.zeros(k)
    hu = 1e-3
    hess_u = np.zeros((k, k))
    fu = lambda u: nll(t0 + linv_t @ u)
    for i in range(k):
        e = np.zeros(k)
        e[i] = hu
        g[i] = (fu(e) - fu(-e)) / (2 * hu)
    for i in range(k):
        for j in range(i, k):
            ei, ej = np.zeros(k), np.zeros(k)
            ei[i], ej[j] = hu, hu
            hess_u[i, j] = hess_u[j, i] = (fu(ei + ej) - fu(ei - ej) - fu(-ei + ej) + fu(-ei - ej)) / (4 * hu * hu)
    np.linalg.cholesky(hess_u)
    edm = float(0.5 * g @ np.linalg.solve(hess_u, g))
    thr = max(1e-5, sigma_f)
    vif = np.diag(np.linalg.inv(hess)) * np.diag(hess)
    return {"sigma_f_nll": sigma_f, "threshold_nll": thr, "edm_whitened_nll": edm, "converged": edm <= thr,
            "hessian_whitened_max_offdiag": float(np.max(np.abs(hess_u - np.diag(np.diag(hess_u))))),
            "hessian_whitened_diag": np.diag(hess_u).tolist(), "variance_inflation": vif.tolist()}


def profile_interval(cf, d, sigma2, best, k, chi2_min):
    """Rule R1-R1 (5): Delta chi2 = 1 crossings of the profile in parameter k (others refitted)."""
    cache = {}

    def prof(v):
        key = float(v)
        if key not in cache:
            start = list(best["theta"])
            start[k] = key
            # a profile refit starts from the fit of record, which covariance_fit already multistarted (all five
            # parameters are bounded): a single start is enough here, and its single-start warning is expected and
            # not read (only chi2 is used). Multistarting every brentq point cost 13x the runtime (FIX-MULTISTART r1)
            out = run_fit(cf, doc_for(d, sigma2, fixed={k: key}, start=start, multistart=False))
            if out.get("at_bound"):
                raise RuntimeError(f"profile fit of {NAMES[k]} at {key}: parameters at a bound {out['at_bound']}")
            cache[key] = out["chi2"] - chi2_min - 1.0
        return cache[key]

    v0 = best["theta"][k]
    step = best["theta_errors"][k]
    sides = {}
    for sign, name in ((+1, "plus"), (-1, "minus")):
        a, b = v0, v0 + sign * step
        n = 0
        while prof(b) < 0.0:
            a, b = b, b + sign * step
            n += 1
            if n > 30:
                raise RuntimeError(f"no crossing for {NAMES[k]} on the {name} side")
        root = optimize.brentq(prof, min(a, b), max(a, b), xtol=1e-12 * max(1.0, abs(v0)), rtol=1e-12)
        sides[name] = abs(root - v0)
        sides[name + "_check_delta_chi2"] = prof(root) + 1.0
    return sides


def verdict(fit, intervals):
    rows = {}
    ok = True
    ok_fb = True
    for k in COMPARED:
        nm = NAMES[k]
        val, ep, em = PUBLISHED[nm]
        v = fit["theta"][k]
        dev = v - val
        sig = ep if dev > 0 else em
        npull = abs(dev) / sig
        fp, fm = intervals[nm]["plus"] / ep, intervals[nm]["minus"] / em
        c_ok = npull <= 0.3
        e_ok = 0.8 <= fp <= 1.25 and 0.8 <= fm <= 1.25
        rows[nm] = {"fitted": v, "published": val, "deviation": dev, "sigma_side": sig, "deviation_in_sigma": npull,
                    "central_within_0.3sigma": c_ok, "fallback_within_0.5sigma": npull <= 0.5,
                    "error_plus": intervals[nm]["plus"], "error_minus": intervals[nm]["minus"],
                    "published_plus": ep, "published_minus": em, "factor_plus": fp, "factor_minus": fm,
                    "errors_within_0.8_1.25": e_ok}
        ok = ok and c_ok and e_ok
        ok_fb = ok_fb and npull <= 0.5
    chi2_ok = abs(fit["chi2"] - CHI2_PUB) <= 2.0 and fit["dof"] == DOF_PUB
    rows["chi2"] = {"fitted": fit["chi2"], "dof": fit["dof"], "published": CHI2_PUB, "published_dof": DOF_PUB,
                    "within_2": chi2_ok}
    return rows, ok and chi2_ok, ok_fb


def rtilde(bins, index=-2.7):
    lo, hi = bins[:, 0], bins[:, 1]
    a = index + 1.0
    mean = (hi ** a - lo ** a) / (a * (hi - lo))
    return mean ** (1.0 / index)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--plugin-root", default=str(HERE.parents[4]))
    a = ap.parse_args(argv)
    root = Path(a.plugin_root).resolve()
    out = Path(a.out)
    (out / "inputs").mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(root / "skills/hep-statistics/scripts"))
    import covariance_fit as cf

    d = load(root)
    if len(d["y"]) != 31:
        print(json.dumps({"status": "rejected", "error": f"expected 31 bins above 45 GV, got {len(d['y'])}"}))
        return 2
    c = d["comp"]
    sig_fit = c["statistical"] ** 2 + c["acceptance"] ** 2

    # fit of record through the CLI
    doc = doc_for(d, sig_fit)
    inp = out / "inputs/fit-of-record.json"
    inp.write_text(json.dumps(doc, indent=1))
    cmd = [sys.executable, str(root / "skills/hep-statistics/scripts/covariance_fit.py"), "fit", "--input", str(inp),
           "--allow-plugin"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    (out / "fit-of-record.json").write_text(proc.stdout)
    best = json.loads(proc.stdout)
    if proc.returncode != 0 or best.get("status") not in (None, "ok") or best.get("at_bound"):
        print(json.dumps({"status": "failed", "error": "fit of record failed", "cli": best}))
        return 1
    same = run_fit(cf, doc)
    chi2 = chi2_fn(d, sig_fit)
    conv = convergence(chi2, best["theta"])
    chi2_64 = chi2_fn(d, sig_fit, "bin_average_64")(best["theta"])
    nodes_ok = abs(chi2_64 - best["chi2"]) < 1e-6
    if not conv["converged"] or not nodes_ok:
        print(json.dumps({"status": "failed", "error": "not converged or node check failed", "convergence": conv,
                          "chi2_64_nodes": chi2_64}))
        return 1
    intervals = {NAMES[k]: profile_interval(cf, d, sig_fit, best, k, best["chi2"]) for k in COMPARED}
    rows, passed, passed_fb = verdict(best, intervals)

    # attribution studies, rule R1-R1 (7)
    def study(sigma2, **kw):
        o = run_fit(cf, doc_for(d, sigma2, **kw))
        return {"theta": dict(zip(NAMES, o["theta"])), "chi2": o["chi2"], "dof": o["dof"], "edm": o["edm"],
                "at_bound": o.get("at_bound"), "hessian_errors": dict(zip(NAMES, o["theta_errors"]))}
    studies = {
        "a_representative_abscissa_R_tilde_index_-2.7": study(sig_fit, function="at_abscissa", x=rtilde(d["bins"])),
        "b_statistical_only": study(c["statistical"] ** 2),
        "c_statistical_plus_total_systematic_diagonal": study(c["statistical"] ** 2 + d["sys_total"] ** 2),
    }
    s_core = best["theta"][3] / best["theta"][2]
    summary = {
        "status": "ok", "wp": "R1", "rule": "R1-R1 (VALIDATION.md CRFLUX-R1)",
        "data": {"record": d["record"], "sha256": d["sha256"], "labels": d["status"], "n_bins": len(d["y"]),
                 "range_gv": [float(d["bins"][0, 0]), float(d["bins"][-1, 1])]},
        "error_model": {"label": "model-supplied",
                        "definition": "diagonal, sigma^2 = statistical^2 + acceptance^2 (C79 (fit) = stat + "
                                      "uncorrelated sys; acceptance = uncorrelated part by H1's reading by elimination, [I])"},
        "model": {"plugin": "tests/adapters/fixtures/cr_propagation/r1/review_smooth_break.py", "function": "bin_average",
                  "form": "Phi = C (R/45 GV)^gamma [1 + (R/R0)^(dgamma/s)]^s (ams02:C78), bin averages, 32 GL nodes"},
        "command": "covariance_fit.py fit --input inputs/fit-of-record.json --allow-plugin",
        "fit": {"theta": dict(zip(NAMES, best["theta"])), "hessian_errors": dict(zip(NAMES, best["theta_errors"])),
                "chi2": best["chi2"], "dof": best["dof"], "p_value": best["p_value"],
                "covariance_fit_edm_m2lnl": best["edm"], "at_bound": best["at_bound"],
                "cli_vs_function_max_abs_theta_diff": float(np.max(np.abs(np.subtract(same["theta"], best["theta"]))))},
        "node_check": {"chi2_32": best["chi2"], "chi2_64": chi2_64, "passed": nodes_ok},
        "convergence": conv,
        "profile_intervals": intervals,
        "comparison": rows,
        "verdict": {"primary_rows_pass": passed, "fallback_row_central_within_0.5sigma": passed_fb},
        "normalization_C": {"fitted": best["theta"][0], "printed": PUBLISHED_C,
                            "note": "not a compared quantity; ams02:C78 advises against quoting its printed error"},
        "mapping_to_core_broken_power_law": {"s_core = s/dgamma": s_core,
                                              "note": "reference only; the fit is in the review's convention"},
        "studies": studies,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({"status": "ok", "verdict": summary["verdict"], "chi2": best["chi2"], "dof": best["dof"],
                      "theta": summary["fit"]["theta"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
