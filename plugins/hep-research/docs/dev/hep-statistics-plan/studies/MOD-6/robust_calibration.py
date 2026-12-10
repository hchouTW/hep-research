"""MOD-6 study robust_calibration: coverage of the toy-calibrated robust and errors-in-variables intervals, agreement
of the robust estimates with the chi2 estimate on clean Gaussian data, and the bias under one-sided outliers against
the chi2 negative control (task spec Part B section 6.4 MOD-6 acceptance and correctness condition; coverage part of
the section 7.1 test set). Development record (source repository only).

Every item is one toy index j; the toy's generator is numpy.random.default_rng(toy_ensemble.toy_seed(seed, j)) and
draws, in the preregistration's order, the data of each configuration:
  G  line y = c0 + c1 (x - x0) at the preregistered x, errors N(0, sigma^2);
  M  the same with the symmetric mixture (a fraction of the points with error N(0, (width sigma)^2));
  A  the same with the one-sided mixture (a fraction of the points with error N(shift sigma, sigma^2));
  E  errors in variables: x = xi + sigma_x e1, y = c0 + c1 (xi - x0) + sigma_y e2.
Fits are core.stats.robust as robust_fit.py runs them: fit (default start policy) and calibrate (studentized
parametric bootstrap with the preregistered calibration toy count, contamination as declared for the configuration,
calibration seed = toy_seed(seed + 1, j) + configuration offset) for G and M with huber and student-t; eiv_fit and
eiv_calibrate for E; fit with gauss, huber and student-t for G (agreement) and A (bias).

Counted (additive only): per coverage test runs, failed (the fit not converged, or no calibrated interval: counted as
not covering), covered (the truth inside the calibrated interval); per agreement test over toys where all its fits
converged: n, sum and sum of squares of the paired difference d = estimate(robust) - estimate(gauss); per bias
estimator over converged fits: n, sum and sum of squares of e = estimate - truth; failed counts of both.

Every tolerance is read from a machine-readable key of the preregistration (REQUIRED_KEYS); a missing key stops the
script before any computation.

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
sys.path.insert(0, str(PLUGIN))

from core.stats import robust as R  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

REQUIRED_KEYS = ("study", "items", "chunk_size", "chunks", "seed", "family_alpha", "beta", "coverage_level",
                 "coverage_delta", "binomial_error_max", "power_tolerance_relative", "max_failed_fraction",
                 "calibration_toys", "huber_k", "nu", "line", "eiv", "configurations", "coverage_tests",
                 "agreement_tests", "bias_tests", "bias_tau_approx", "bias_control")
LOSS_OFFSET = {"huber": 0, "student-t": 1}


def check_prereg(prereg: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"the preregistration lacks {missing}")
    confs = prereg["configurations"]
    if set(confs) != {"G", "M", "A", "E"}:
        raise SystemExit("configurations are G, M, A and E")
    for t in prereg["coverage_tests"]:
        if t["configuration"] not in ("G", "M", "E") or t["parameter"] not in (0, 1):
            raise SystemExit(f"coverage test {t['name']}: bad configuration or parameter")
        if t["configuration"] != "E" and t["loss"] not in LOSS_OFFSET:
            raise SystemExit(f"coverage test {t['name']}: loss is huber or student-t")
    for t in prereg["agreement_tests"]:
        if t["loss"] not in LOSS_OFFSET or t["parameter"] not in (0, 1):
            raise SystemExit(f"agreement test {t['name']}: bad loss or parameter")
    for t in prereg["bias_tests"] + [prereg["bias_control"]]:
        if t["loss"] not in R.LOSSES or t["parameter"] not in (0, 1):
            raise SystemExit(f"bias test {t['name']}: bad loss or parameter")
    names = [t["name"] for k in ("coverage_tests", "agreement_tests", "bias_tests") for t in prereg[k]]
    names.append(prereg["bias_control"]["name"])
    if len(set(names)) != len(names):
        raise SystemExit("test names repeat")
    if prereg["chunks"] != math.ceil(prereg["items"] / prereg["chunk_size"]):
        raise SystemExit("chunks != ceil(items / chunk_size)")


def designs(prereg: dict):
    import numpy as np
    ln, ev = prereg["line"], prereg["eiv"]
    x = np.linspace(ln["x_lo"], ln["x_hi"], ln["n"])
    xi = np.linspace(ev["x_lo"], ev["x_hi"], ev["n"])
    return x, xi


def contamination(prereg: dict, conf: str) -> dict:
    return R.check_contamination(prereg["configurations"][conf]["contamination"])


def empty(prereg: dict) -> dict:
    out = {}
    for t in prereg["coverage_tests"]:
        out.update({f"{t['name']}_runs": 0, f"{t['name']}_failed": 0, f"{t['name']}_covered": 0})
    for t in prereg["agreement_tests"] + prereg["bias_tests"] + [prereg["bias_control"]]:
        out.update({f"{t['name']}_n": 0, f"{t['name']}_failed": 0, f"{t['name']}_sum": 0.0, f"{t['name']}_sumsq": 0.0})
    return out


def _add(out, name, value):
    out[f"{name}_n"] += 1
    out[f"{name}_sum"] += value
    out[f"{name}_sumsq"] += value * value


def toy(prereg: dict, j: int, out: dict) -> None:
    """One item: draws the four data sets from toy_seed(seed, j) and adds its counts to out."""
    import numpy as np
    ln, ev, k, nu, b = prereg["line"], prereg["eiv"], prereg["huber_k"], prereg["nu"], prereg["calibration_toys"]
    x, xi = designs(prereg)
    rng = np.random.default_rng(toy_seed(prereg["seed"], j))
    cal_base = toy_seed(prereg["seed"] + 1, j)
    model = R.Model("polynomial", order=1, x0=ln["x0"])
    truth = np.array(ln["truth"])
    sig = np.full(ln["n"], ln["sigma"])
    mu = model.f(truth, x)
    toy_y = {}
    for conf in ("G", "M", "A"):
        toy_y[conf] = mu + sig * R.draw_errors(rng, contamination(prereg, conf), ln["n"])
    emodel = R.Model("polynomial", order=1, x0=ev["x0"])
    etruth = np.array(ev["truth"])
    sx, sy = np.full(ev["n"], ev["sigma_x"]), np.full(ev["n"], ev["sigma_y"])
    ex, ey = xi + sx * rng.standard_normal(ev["n"]), emodel.f(etruth, xi) + sy * rng.standard_normal(ev["n"])

    fits = {}

    def get_fit(conf, loss):
        if (conf, loss) not in fits:
            r = R.fit(model, x, toy_y[conf], sig, loss, k=k, nu=nu)
            fits[(conf, loss)] = r if r["converged"] and r.get("se") is not None else None
        return fits[(conf, loss)]

    cals = {}
    for t in prereg["coverage_tests"]:
        name, conf, p = t["name"], t["configuration"], t["parameter"]
        out[f"{name}_runs"] += 1
        if conf == "E":
            key = ("E", "eiv")
            if key not in cals:
                r = R.eiv_fit(emodel, ex, ey, sx, sy)
                cals[key] = (R.eiv_calibrate(emodel, ex, sx, sy, r, n_toys=b, seed=cal_base + 2,
                                             cl=prereg["coverage_level"])
                             if r["converged"] and r.get("se") is not None else None)
            tv = etruth[p]
        else:
            key = (conf, t["loss"])
            if key not in cals:
                r = get_fit(conf, t["loss"])
                off = 10 * (1 + ["G", "M"].index(conf)) + LOSS_OFFSET[t["loss"]]
                cals[key] = (R.calibrate(model, x, sig, r, contamination(prereg, conf), loss=t["loss"], n_toys=b,
                                         seed=cal_base + off, k=k, nu=nu, cl=prereg["coverage_level"])
                             if r is not None else None)
            tv = truth[p]
        cal = cals[key]
        iv = cal["interval"][p] if cal is not None and cal["interval"] is not None else None
        if iv is None:
            out[f"{name}_failed"] += 1
            continue
        out[f"{name}_covered"] += int(iv[0] <= tv <= iv[1])
    for t in prereg["agreement_tests"]:
        rob, ls = get_fit("G", t["loss"]), get_fit("G", "gauss")
        if rob is None or ls is None:
            out[f"{t['name']}_failed"] += 1
            continue
        _add(out, t["name"], float(rob["theta"][t["parameter"]] - ls["theta"][t["parameter"]]))
    for t in prereg["bias_tests"] + [prereg["bias_control"]]:
        r = get_fit("A", t["loss"])
        if r is None:
            out[f"{t['name']}_failed"] += 1
            continue
        _add(out, t["name"], float(r["theta"][t["parameter"]] - truth[t["parameter"]]))


def run(prereg: dict, start: int, stop: int) -> dict:
    check_prereg(prereg)
    out = empty(prereg)
    for j in range(start, stop):
        toy(prereg, j, out)
    return out


def _moments(merged, name):
    n = merged.get(f"{name}_n", 0)
    s, s2 = merged.get(f"{name}_sum", 0.0), merged.get(f"{name}_sumsq", 0.0)
    mean = s / n if n else float("nan")
    var = (s2 - n * mean * mean) / (n - 1) if n > 1 else float("nan")
    return n, mean, math.sqrt(max(var, 0.0)) if n > 1 else float("nan")


def verdict(prereg: dict, merged: dict) -> dict:
    """Coverage (section 7.1, CMB-2 pattern): covered / runs >= C - delta for each test, failures not covering, the
    binomial error at the nominal level <= binomial_error_max, N >= z^2_(1 - alpha/m) C (1 - C) / delta^2.
    Agreement (R1 agreement rule): |mean d| <= z_(1 - alpha / (2 m)) sigma_comb, sigma_comb = sd(d) / sqrt(n), with the
    power condition (z + z_(1 - beta)) sigma_comb <= power_tolerance_relative x |truth of the parameter|.
    Bias (R1 approximation rule with its negative control): |mean e| <= tau + z_(1 - alpha / (2 m)) sigma_comb for
    each robust estimator; the chi2 control must be rejected (|mean e| > tau + z sigma_comb), and its error must
    meet |mean e| >= tau + (z + 3.1) sigma_comb (the control's requirement), else the comparison is inconclusive;
    power condition (z + z_(1 - beta)) sigma_comb <= tau. Each family at family_alpha; failed fits above
    max_failed_fraction make the study inconclusive. Verdict pass when every test passes and the control is
    rejected."""
    check_prereg(prereg)
    a, beta, n_req = prereg["family_alpha"], prereg["beta"], prereg["items"]
    C, delta = prereg["coverage_level"], prereg["coverage_delta"]
    if abs(delta - min(0.03, 0.3 * (1.0 - C))) > 1e-12:
        raise SystemExit("coverage_delta is not min(0.03, 0.3 (1 - C))")
    z_beta = NormalDist().inv_cdf(1 - beta)
    reasons, ok, rows = [], True, {"coverage": [], "agreement": [], "bias": []}
    m_cov = len(prereg["coverage_tests"])
    z_cov = NormalDist().inv_cdf(1 - a / m_cov)
    if n_req < z_cov ** 2 * C * (1 - C) / delta ** 2:
        reasons.append("items below the section 7.1 minimum")
    for t in prereg["coverage_tests"]:
        name = t["name"]
        n, f, k = (merged.get(f"{name}_{x}", 0) for x in ("runs", "failed", "covered"))
        if n != n_req:
            reasons.append(f"{name}: {n} runs, {n_req} preregistered")
        if f > prereg["max_failed_fraction"] * n:
            reasons.append(f"{name}: {f} failed runs")
        berr_nominal = math.sqrt(C * (1 - C) / n) if n else float("nan")
        if not berr_nominal <= prereg["binomial_error_max"]:
            reasons.append(f"{name}: binomial error at the nominal level {berr_nominal:.4g}")
        cov = k / n if n else float("nan")
        row = {"test": name, "runs": n, "failed": f, "covered": k, "coverage": cov,
               "binomial_error": math.sqrt(cov * (1 - cov) / n) if n else float("nan"), "nominal": C,
               "delta": delta, "pass": bool(n and cov >= C - delta)}
        ok &= row["pass"]
        rows["coverage"].append(row)
    m_ag = len(prereg["agreement_tests"])
    z_ag = NormalDist().inv_cdf(1 - a / (2 * m_ag))
    for t in prereg["agreement_tests"]:
        name = t["name"]
        n, mean, sd = _moments(merged, name)
        f = merged.get(f"{name}_failed", 0)
        if n + f != n_req:
            reasons.append(f"{name}: {n + f} toys, {n_req} preregistered")
        if f > prereg["max_failed_fraction"] * (n + f):
            reasons.append(f"{name}: {f} failed toys")
        sig_c = sd / math.sqrt(n) if n else float("nan")
        tol = prereg["power_tolerance_relative"] * abs(prereg["line"]["truth"][t["parameter"]])
        powered = bool((z_ag + z_beta) * sig_c <= tol)
        if not powered:
            reasons.append(f"{name}: power condition fails")
        row = {"test": name, "n": n, "failed": f, "mean_d": mean, "sd_d": sd, "sigma_comb": sig_c, "z": z_ag,
               "bound": z_ag * sig_c, "power_tolerance": tol, "power_condition": powered,
               "pass": bool(abs(mean) <= z_ag * sig_c)}
        ok &= row["pass"]
        rows["agreement"].append(row)
    m_b = len(prereg["bias_tests"])
    z_b = NormalDist().inv_cdf(1 - a / (2 * m_b))
    tau = prereg["bias_tau_approx"]
    for t in prereg["bias_tests"] + [prereg["bias_control"]]:
        name = t["name"]
        control = t is prereg["bias_control"]
        n, mean, sd = _moments(merged, name)
        f = merged.get(f"{name}_failed", 0)
        if n + f != n_req:
            reasons.append(f"{name}: {n + f} toys, {n_req} preregistered")
        if f > prereg["max_failed_fraction"] * (n + f):
            reasons.append(f"{name}: {f} failed toys")
        sig_c = sd / math.sqrt(n) if n else float("nan")
        within = bool(abs(mean) <= tau + z_b * sig_c)
        row = {"test": name, "loss": t["loss"], "control": control, "n": n, "failed": f, "mean_error": mean,
               "sd": sd, "sigma_comb": sig_c, "tau_approx": tau, "z": z_b, "bound": tau + z_b * sig_c,
               "within_bound": within}
        if control:
            req = tau + (z_b + 3.1) * sig_c
            row["control_requirement"] = req
            if not abs(mean) >= req:
                reasons.append(f"{name}: the control's error {abs(mean):.4g} is below its requirement {req:.4g}")
            row["rejected"] = not within
            ok &= row["rejected"]
        else:
            powered = bool((z_b + z_beta) * sig_c <= tau)
            row["power_condition"] = powered
            if not powered:
                reasons.append(f"{name}: power condition fails")
            row["pass"] = within
            ok &= within
        rows["bias"].append(row)
    return {"study": prereg["study"], "m_coverage": m_cov, "z_coverage": z_cov, "m_agreement": m_ag,
            "m_bias": m_b, "rows": rows, "inconclusive_reasons": reasons,
            "verdict": "inconclusive" if reasons else ("pass" if ok else "fail")}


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
    check_prereg(prereg)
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
