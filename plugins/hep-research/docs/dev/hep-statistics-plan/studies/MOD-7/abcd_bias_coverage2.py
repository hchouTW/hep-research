"""MOD-7 study abcd_bias_coverage2 (supersedes abcd_bias_coverage, unrun; same design at the code fixed after the
step-8 review r1, plus two low-count configurations and descriptive pull widths): bias of the joint ABCD fit with and without signal contamination against the
region-by-region subtraction (negative control), and coverage of the profile-likelihood intervals of
data_driven_background.py (task spec Part B section 6.4 MOD-7 acceptance; coverage part of the section 7.1 test set).
Development record (source repository only).

Every item is one toy index j; its generator is numpy.random.default_rng(toy_ensemble.toy_seed(seed, j)), which draws,
in this order, the data of each configuration of the preregistration:
  A0  ABCD without contamination: n_X ~ Poisson(mu s_X + b_X) (s_B = s_C = s_D = 0), ln kappa_hat ~ N(ln kappa, R^2);
  A1  ABCD with contamination of B, C, D: the same with the preregistered s_X;
  O   ON/OFF: n_on ~ Poisson(s + alpha b), n_off ~ Poisson(b), ln alpha_hat ~ N(ln alpha, R_alpha^2);
  M   matrix method: k_r ~ Bin(m_r, r), k_f ~ Bin(m_f, f), N_T ~ Poisson(r nu_r + f nu_f),
      N_L ~ Poisson((1 - r) nu_r + (1 - f) nu_f);
  F   fake factor: T ~ Poisson(F a), A ~ Poisson(a), N ~ Poisson(nu + p), ln p_hat ~ N(ln p, R_p^2);
  L   ABCD at low counts (as A0, its own yields);
  Q   ON/OFF at low counts (as O, its own yields).
The auxiliary measurements are fluctuated with the main counts (conditional-fluctuated-aux at the true parameters).
Each configuration is analysed exactly as the command line does it: the operation's runner of
skills/hep-statistics/scripts/data_driven_background.py on an argparse namespace (abcd, also with region A blinded for
A0; on-off; matrix-method with --real-counts and --fake-counts; fake-factor with --fake-counts), at the preregistered
confidence level, with the declaration no-signal-contamination for A0.

Counted (additive only): per coverage test runs, failed (an exception, a status other than ok, or a missing estimate:
counted as not covering), covered (the truth inside the interval; an unbounded end counts as infinite), and for the
pull (estimate - truth) / h with h the half-width of the interval (both ends finite, h > 0): pull_n, pull_sum,
pull_sumsq (descriptive only, no decision); per bias
estimator over runs with status ok: n, sum and sum of squares of e = estimate - truth, and failed.

Every tolerance is read from a machine-readable key of the preregistration (REQUIRED_KEYS); a missing key stops the
script before any computation.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import importlib.util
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

from core.stats import applicability as AP  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "data_driven_background_study", PLUGIN / "skills" / "hep-statistics" / "scripts" / "data_driven_background.py")
BACKGROUND_TOOL = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(BACKGROUND_TOOL)

REQUIRED_KEYS = ("study", "items", "chunk_size", "chunks", "seed", "family_alpha", "beta", "cl", "coverage_level",
                 "coverage_delta", "binomial_error_max", "max_failed_fraction", "configurations", "coverage_tests",
                 "bias_tests", "bias_control", "bias_tau_approx")
CONFIGS = ("A0", "A1", "O", "M", "F", "L", "Q")
COVERAGE_TARGETS = {("A0", "mu"), ("A1", "mu"), ("A0", "b_A_blinded"), ("O", "s"), ("M", "fakes"), ("F", "fakes"),
                    ("L", "mu"), ("Q", "s")}
BIAS_TARGETS = {("A0", "joint"), ("A1", "joint"), ("A1", "subtraction")}


def check_prereg(prereg: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"the preregistration lacks {missing}")
    if tuple(prereg["configurations"]) != CONFIGS:
        raise SystemExit(f"configurations are {CONFIGS} in this order")
    for t in prereg["coverage_tests"]:
        if (t["configuration"], t["target"]) not in COVERAGE_TARGETS:
            raise SystemExit(f"coverage test {t['name']}: unknown configuration/target")
        if t.get("family") not in ("main", "low-count"):
            raise SystemExit(f"coverage test {t['name']}: family is main or low-count")
    for t in prereg["bias_tests"] + [prereg["bias_control"]]:
        if (t["configuration"], t["estimator"]) not in BIAS_TARGETS:
            raise SystemExit(f"bias test {t['name']}: unknown configuration/estimator")
    names = [t["name"] for k in ("coverage_tests", "bias_tests") for t in prereg[k]] + [prereg["bias_control"]["name"]]
    if len(set(names)) != len(names):
        raise SystemExit("test names repeat")
    if prereg["chunks"] != math.ceil(prereg["items"] / prereg["chunk_size"]):
        raise SystemExit("chunks != ceil(items / chunk_size)")
    if prereg["coverage_level"] != prereg["cl"]:
        raise SystemExit("the coverage level is the interval's confidence level")


def empty(prereg: dict) -> dict:
    out = {}
    for t in prereg["coverage_tests"]:
        out.update({f"{t['name']}_runs": 0, f"{t['name']}_failed": 0, f"{t['name']}_covered": 0,
                    f"{t['name']}_pull_n": 0, f"{t['name']}_pull_sum": 0.0, f"{t['name']}_pull_sumsq": 0.0})
    for t in prereg["bias_tests"] + [prereg["bias_control"]]:
        out.update({f"{t['name']}_n": 0, f"{t['name']}_failed": 0, f"{t['name']}_sum": 0.0, f"{t['name']}_sumsq": 0.0})
    return out


def _call(op: str, opts: dict, **kw):
    """The operation's runner on a namespace, as main() calls it; None when it raises (a rejected run)."""
    ns = argparse.Namespace(**kw)
    try:
        return BACKGROUND_TOOL.RUNNERS[op](ns, opts)
    except (BACKGROUND_TOOL.BackgroundError, BACKGROUND_TOOL.Incomplete, ValueError, ZeroDivisionError, OverflowError):
        return None


def _fmt(vals) -> str:
    return ",".join(repr(float(v)) if not isinstance(v, str) else v for v in vals)


def draw(prereg: dict, rng) -> dict:
    """The data of every configuration, in the documented order."""
    c = prereg["configurations"]
    d = {}
    for name in ("A0", "A1", "L"):
        a = c[name]
        n = [int(rng.poisson(a["mu"] * a["signal"][k] + a["background"][k])) for k in range(4)]
        kap = math.exp(math.log(a["kappa"]) + a["kappa_rel_unc"] * rng.standard_normal())
        d[name] = {"counts": n, "kappa_hat": kap}
    o = c["O"]
    d["O"] = {"n_on": int(rng.poisson(o["s"] + o["alpha"] * o["b"])), "n_off": int(rng.poisson(o["b"])),
              "alpha_hat": math.exp(math.log(o["alpha"]) + o["alpha_rel_unc"] * rng.standard_normal())}
    m = c["M"]
    d["M"] = {"k_r": int(rng.binomial(m["m_r"], m["r"])), "k_f": int(rng.binomial(m["m_f"], m["f"])),
              "n_t": int(rng.poisson(m["r"] * m["nu_r"] + m["f"] * m["nu_f"])),
              "n_l": int(rng.poisson((1 - m["r"]) * m["nu_r"] + (1 - m["f"]) * m["nu_f"]))}
    f = c["F"]
    d["F"] = {"t": int(rng.poisson(f["fake_factor"] * f["a"])), "a": int(rng.poisson(f["a"])),
              "n": int(rng.poisson(f["nu"] + f["prompt"])),
              "prompt_hat": math.exp(math.log(f["prompt"]) + f["prompt_rel_unc"] * rng.standard_normal())}
    q = c["Q"]
    d["Q"] = {"n_on": int(rng.poisson(q["s"] + q["alpha"] * q["b"])), "n_off": int(rng.poisson(q["b"])),
              "alpha_hat": math.exp(math.log(q["alpha"]) + q["alpha_rel_unc"] * rng.standard_normal())}
    return d


def analyse(prereg: dict, d: dict) -> dict:
    """{(configuration, target): (estimate, interval) or None} and {(configuration, estimator): estimate or None}."""
    c, cl = prereg["configurations"], prereg["cl"]
    plain = AP.read_options(None)
    declared = AP.parse_options({"declarations": [{"name": "no-signal-contamination",
                                                   "justification": "study configuration A0: no signal in B, C, D"}]})
    cov, est = {}, {}

    def ok(out):
        return out is not None and out.get("status") == "ok"
    for name in ("A0", "A1", "L"):
        a = c[name]
        opts = plain if name == "A1" else declared
        common = dict(signal=_fmt(a["signal"]), kappa=d[name]["kappa_hat"], kappa_rel_unc=a["kappa_rel_unc"],
                      kappa_source="mc", blind_mu=0.0, cl=cl, applicability=None)
        out = _call("abcd", opts, counts=",".join(str(v) for v in d[name]["counts"]), **common)
        cov[(name, "mu")] = (out["mu"]["estimate"], out["mu"]["interval"]) if ok(out) else None
        est[(name, "joint")] = out["mu"]["estimate"] if ok(out) else None
        rr = out.get("region_by_region", {}) if out is not None else {}
        est[(name, "subtraction")] = rr.get("estimate") if ok(out) else None
        if name == "A0":
            counts = "blind," + ",".join(str(v) for v in d[name]["counts"][1:])
            out = _call("abcd", opts, counts=counts, **common)
            cov[(name, "b_A_blinded")] = ((out["background_A"]["estimate"], out["background_A"]["interval"])
                                          if ok(out) else None)
    for name in ("O", "Q"):
        o = c[name]
        out = _call("on-off", plain, n_on=d[name]["n_on"], n_off=d[name]["n_off"], alpha=d[name]["alpha_hat"],
                    alpha_rel_unc=o["alpha_rel_unc"], cl=cl, applicability=None)
        cov[(name, "s")] = (out["signal"]["estimate"], out["signal"]["interval"]) if ok(out) else None
    m = c["M"]
    out = _call("matrix-method", plain, n_tight=d["M"]["n_t"], n_loose_not_tight=d["M"]["n_l"], real_eff=None,
                real_counts=f"{d['M']['k_r']}/{m['m_r']}", fake_eff=None, fake_counts=f"{d['M']['k_f']}/{m['m_f']}",
                cl=cl, applicability=None)
    cov[("M", "fakes")] = (out["likelihood"]["estimate"], out["likelihood"]["interval"]) if ok(out) else None
    f = c["F"]
    out = _call("fake-factor", plain, n_anti=d["F"]["n"], fake_factor=None, fake_factor_rel_unc=None,
                fake_counts=f"{d['F']['t']},{d['F']['a']}", prompt=d["F"]["prompt_hat"],
                prompt_rel_unc=f["prompt_rel_unc"], cl=cl, applicability=None)
    cov[("F", "fakes")] = (out["likelihood"]["estimate"], out["likelihood"]["interval"]) if ok(out) else None
    return cov, est


def truth(prereg: dict, conf: str, target: str) -> float:
    c = prereg["configurations"][conf]
    if target == "mu":
        return c["mu"]
    if target == "b_A_blinded":
        return c["background"][0]
    if target == "s":
        return c["s"]
    if conf == "M":
        return c["f"] * c["nu_f"]
    return c["fake_factor"] * c["nu"]


def toy(prereg: dict, j: int, out: dict) -> None:
    import numpy as np
    rng = np.random.default_rng(toy_seed(prereg["seed"], j))
    cov, est = analyse(prereg, draw(prereg, rng))
    for t in prereg["coverage_tests"]:
        name, res = t["name"], cov.get((t["configuration"], t["target"]))
        out[f"{name}_runs"] += 1
        if res is None or res[0] is None:
            out[f"{name}_failed"] += 1
            continue
        lo, hi = res[1]
        lo = -math.inf if lo is None else lo
        hi = math.inf if hi is None else hi
        tv = truth(prereg, t["configuration"], t["target"])
        if lo <= tv <= hi:
            out[f"{name}_covered"] += 1
        h = 0.5 * (hi - lo)
        if math.isfinite(h) and h > 0:
            pull = (res[0] - tv) / h
            out[f"{name}_pull_n"] += 1
            out[f"{name}_pull_sum"] += pull
            out[f"{name}_pull_sumsq"] += pull * pull
    for t in prereg["bias_tests"] + [prereg["bias_control"]]:
        name, val = t["name"], est.get((t["configuration"], t["estimator"]))
        if val is None:
            out[f"{name}_failed"] += 1
            continue
        e = val - prereg["configurations"][t["configuration"]]["mu"]
        out[f"{name}_n"] += 1
        out[f"{name}_sum"] += e
        out[f"{name}_sumsq"] += e * e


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
    Bias (R1 approximation rule with its negative control): |mean e| <= tau + z_(1 - alpha / (2 m)) sigma_comb for
    each joint-fit estimator, sigma_comb = sd(e) / sqrt(n); the region-by-region subtraction (the control) must be
    rejected (|mean e| > tau + z sigma_comb) and its error must meet |mean e| >= tau + (z + 3.1) sigma_comb (the
    control's requirement), else the comparison is inconclusive; power condition (z + z_(1 - beta)) sigma_comb <= tau.
    More failed runs than max_failed_fraction in any test make the study inconclusive. Verdict pass when every test
    passes and the control is rejected; inconclusive whenever an inconclusive reason exists."""
    check_prereg(prereg)
    a, beta, n_req = prereg["family_alpha"], prereg["beta"], prereg["items"]
    C, delta = prereg["coverage_level"], prereg["coverage_delta"]
    if abs(delta - min(0.03, 0.3 * (1.0 - C))) > 1e-12:
        raise SystemExit("coverage_delta is not min(0.03, 0.3 (1 - C))")
    z_beta = NormalDist().inv_cdf(1 - beta)
    reasons, ok, rows = [], True, {"coverage": [], "bias": []}
    fams = {}
    for t in prereg["coverage_tests"]:
        fams.setdefault(t["family"], []).append(t)
    m_fam = {f: len(ts) for f, ts in fams.items()}
    z_fam = {f: NormalDist().inv_cdf(1 - a / m) for f, m in m_fam.items()}
    m_cov, z_cov = m_fam.get("main"), z_fam.get("main")
    for f, z in z_fam.items():
        if n_req < z ** 2 * C * (1 - C) / delta ** 2:
            reasons.append(f"items below the section 7.1 minimum of family {f}")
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
        pn, pm, psd = _moments({"x_n": merged.get(f"{name}_pull_n", 0), "x_sum": merged.get(f"{name}_pull_sum", 0.0),
                                "x_sumsq": merged.get(f"{name}_pull_sumsq", 0.0)}, "x")
        row = {"test": name, "family": t["family"], "runs": n, "failed": f, "covered": k, "coverage": cov,
               "pull_n": pn, "pull_mean": pm, "pull_sd": psd, "pull_note": "descriptive only (half-width pulls)",
               "binomial_error": math.sqrt(cov * (1 - cov) / n) if n else float("nan"), "nominal": C,
               "delta": delta, "pass": bool(n and cov >= C - delta)}
        ok &= row["pass"]
        rows["coverage"].append(row)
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
        row = {"test": name, "configuration": t["configuration"], "estimator": t["estimator"], "control": control,
               "n": n, "failed": f, "mean_error": mean, "sd": sd, "sigma_comb": sig_c, "tau_approx": tau, "z": z_b,
               "bound": tau + z_b * sig_c, "within_bound": within}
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
    joint = {r["configuration"]: r for r in rows["bias"] if r["estimator"] == "joint"}
    ctrl = next(r for r in rows["bias"] if r["control"])
    smaller = (abs(joint["A1"]["mean_error"]) < abs(ctrl["mean_error"])) if "A1" in joint else None
    return {"study": prereg["study"], "m_coverage": m_cov, "z_coverage": z_cov, "m_coverage_families": m_fam,
            "z_coverage_families": z_fam, "m_bias": m_b, "rows": rows,
            "joint_bias_smaller_than_subtraction_A1": smaller, "inconclusive_reasons": reasons,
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
