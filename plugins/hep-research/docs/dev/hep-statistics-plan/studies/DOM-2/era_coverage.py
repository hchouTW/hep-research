"""DOM-2 study era_coverage: bias and coverage of the multi-era joint fit of multi_era_fit.py in the
unconditional-prior ensemble (era shifts drawn from their constraint), the shrinkage bias of a fixed injected era shift,
and the undercoverage of a fit without era nuisances as the negative control (task spec Part B section 6.8 DOM-2
acceptance; coverage part of the section 7.1 test set). Development record (source repository only).

Every item is one toy index i; its generator is random.Random(toy_ensemble.toy_seed(seed, i)), which draws, in the
order of the preregistration's "generated" list, one data set per generated configuration with the builtin generator
of the configuration's model-spec/1 card (core/stats/model_spec.py, binned-poisson; R2): kind unconditional-prior (every
constrained era nuisance drawn from N(0, 1), the Poisson counts around the expectation at the drawn point) or plug-in
at the declared era shift (the counts around the expectation at the truth with that nuisance set to its shift). A
configuration with "data_of" reuses another's data set (the negative control fits the same data without nuisances).
Each data set is analysed exactly as the command line does it: multi_era_fit.build_card on the generated counts and
multi_era_fit.joint_fit at the preregistered confidence levels (the split-consistency step is a separate diagnostic
and does not change the fit, so it is not run here).

Counted (additive only), per coverage test: runs, failed (the fit did not converge, stopped on a bound, the Hessian
was not positive definite or an end was not bracketed: counted as not covering, the 2026-12-14 denominator ruling
(a)), covered (the truth inside the interval); per bias row (a test or a family's negative control) over the runs
that gave an estimate: n, sum and sum of squares of e = estimate - truth of the target (POI units), and failed.

Bias families (R1 approximation rule, each with its negative control):
  unbiased   prediction 0 for each unconditional-prior configuration; tau = bias_tau_ref * sigma_ref, sigma_ref the
             half-width of the 68.27% profile interval of the configuration's Asimov data set at the truth; control:
             the prediction 0 applied to the fixed-shift configuration (true bias w2 delta);
  shrinkage  prediction w2 delta for the fixed-shift configuration (linear-Gaussian limit, w2 recomputed from the
             configuration: sigma_e^2 = 1 / N_e, N_e the Asimov total of era e); tau = shrinkage_tau_rel * w2 delta;
             control: the unshrunk weight 1, prediction delta (task spec R1, default control of DOM-2; w2 <= 0.5).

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
import random
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one CPU per job: no BLAS thread pool
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

from core.stats import model_spec as MS  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "multi_era_fit_study", PLUGIN / "skills" / "hep-statistics" / "scripts" / "multi_era_fit.py")
TOOL = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(TOOL)

REQUIRED_KEYS = ("study", "items", "chunk_size", "chunks", "seed", "family_alpha", "beta", "cl", "coverage_delta",
                 "binomial_error_max", "max_failed_fraction", "bias_tau_ref", "shrinkage_tau_rel", "configurations",
                 "generated", "coverage_tests", "coverage_control", "bias_families")
FAMILIES = ("unbiased", "shrinkage")
GENERATION = ("unconditional-prior", "plug-in")


def check_prereg(prereg: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"the preregistration lacks {missing}")
    configs = {c["name"]: c for c in prereg["configurations"]}
    if len(configs) != len(prereg["configurations"]):
        raise SystemExit("configuration names repeat")
    for c in prereg["configurations"]:
        if ("data_of" in c) == (c["name"] in prereg["generated"]):
            raise SystemExit(f"{c['name']}: a configuration is either generated or reuses data_of, not both")
        if "data_of" in c and c["data_of"] not in prereg["generated"]:
            raise SystemExit(f"{c['name']}: data_of names no generated configuration")
        if c["name"] in prereg["generated"] and c["generation"]["kind"] not in GENERATION:
            raise SystemExit(f"{c['name']}: generation kind is one of {GENERATION}")
    if tuple(prereg["bias_families"]) != FAMILIES:
        raise SystemExit(f"bias_families are {FAMILIES} in this order")
    for fam in FAMILIES:
        f = prereg["bias_families"][fam]
        if not f["tests"] or "control" not in f:
            raise SystemExit(f"bias family {fam}: tests and a control")
        for t in f["tests"] + [f["control"]]:
            t["family"] = fam
    for t in prereg["bias_families"]["shrinkage"]["tests"] + [prereg["bias_families"]["unbiased"]["control"],
                                                             prereg["bias_families"]["shrinkage"]["control"]]:
        if "shift" not in configs[t["configuration"]].get("generation", {}):
            raise SystemExit(f"bias row {t['name']}: needs a fixed-shift configuration")
    for t in prereg["bias_families"]["shrinkage"]["tests"]:
        if not shrinkage_weight(configs[t["configuration"]])[0] <= 0.5:
            raise SystemExit(f"bias test {t['name']}: the unshrunk control needs w2 <= 0.5 (task spec R1)")
    tests = prereg["coverage_tests"] + bias_rows(prereg) + [prereg["coverage_control"]]
    for t in tests:
        if t["configuration"] not in configs:
            raise SystemExit(f"test {t['name']}: unknown configuration")
    names = [t["name"] for t in tests]
    if len(set(names)) != len(names):
        raise SystemExit("test names repeat")
    if prereg["chunks"] != math.ceil(prereg["items"] / prereg["chunk_size"]):
        raise SystemExit("chunks != ceil(items / chunk_size)")
    for t in prereg["coverage_tests"] + [prereg["coverage_control"]]:
        if t["cl"] not in prereg["cl"]:
            raise SystemExit(f"test {t['name']}: its cl is not a preregistered level")
        if abs(t["delta"] - min(0.03, 0.3 * (1.0 - t["cl"]))) > 1e-12:
            raise SystemExit(f"test {t['name']}: delta is not min(0.03, 0.3 (1 - C))")


def bias_rows(prereg: dict) -> list:
    return [t for fam in FAMILIES for t in prereg["bias_families"][fam]["tests"] + [prereg["bias_families"][fam]["control"]]]


def _config_parts(c: dict):
    nt = len(c["truth"])
    eras = list(c["responses"])
    nr = len(c["responses"][eras[0]])
    rows = [[r[j] * c["exposure"][e][j] for j in range(nt)] for e in eras for r in c["responses"][e]]
    stack = TOOL.load_stack({"kind": "stacked-response", "eras": eras, "n_reco": nr, "n_truth": nt,
                             "row_blocks": [{"era": e, "rows": [k * nr, (k + 1) * nr]} for k, e in enumerate(eras)],
                             "matrix": rows, "weights_applied": True}, None)
    nus = TOOL.nuisance_scheme(c["nuisances"], eras, None)[0]
    return stack, nus, eras, nr


def _poi(c: dict) -> dict:
    return dict(c["poi"])


def _truth_theta(c: dict, model) -> dict:
    """POI values at the truth (bins: Phi_j; normalization: norm = 1 with shape = truth), nuisances at 0 (Gaussian)
    or 1 (free), then the declared shift."""
    th = {}
    for p in model.parameters:
        if p.name.startswith("phi_"):
            th[p.name] = float(c["truth"][int(p.name[4:])])
        elif p.name == c["poi"].get("name"):
            th[p.name] = 1.0
        else:
            th[p.name] = 1.0 if p.lower == 0.0 else 0.0
    for k, v in (c.get("generation") or {}).get("shift", {}).items():
        th[k] = float(v)
    return th


def _card(c: dict, counts: dict):
    stack, nus, eras, nr = _config_parts(c)
    bg = {e: [0.0] * nr for e in eras}
    return TOOL.build_card(stack, None, counts, bg, _poi(c), nus, "unconditional-prior",
                           with_nuisances=c.get("fit_nuisances", True))


def _expected(c: dict) -> dict:
    """Asimov counts at the truth (no shift)."""
    stack, nus, eras, nr = _config_parts(c)
    nt = stack["n_truth"]
    phi = c["truth"]
    return {e: [math.fsum(stack["blocks"][e][i][j] * phi[j] for j in range(nt)) for i in range(nr)] for e in eras}


def _target_truth(c: dict) -> float:
    t = c["target"]
    return 1.0 if t == c["poi"].get("name") else float(c["truth"][int(t[4:])])


def sigma_ref(c: dict, cls) -> float:
    doc = _card(c, _expected(c))
    jf = TOOL.joint_fit(doc, TOOL.poi_names(_poi(c), len(c["truth"])), cls)
    return jf["results"][c["target"]]["sigma"]


def generate(c: dict, rng) -> dict:
    """One data set of configuration c (counts per era)."""
    asimov = _expected(c)
    doc = _card(c, asimov)
    model = MS.from_document(doc)
    th = _truth_theta(c, model)
    gen = model.toy_generator(c["generation"]["kind"], th)
    main = gen(rng, 0).main
    eras = list(c["responses"])
    nr = len(asimov[eras[0]])
    return {e: [float(v) for v in main[k * nr:(k + 1) * nr]] for k, e in enumerate(eras)}


def analyse(c: dict, counts: dict, cls) -> dict | None:
    """The fit result of the target, or None when the run gave no estimate (a failed run)."""
    try:
        doc = _card(c, counts)
        jf = TOOL.joint_fit(doc, TOOL.poi_names(_poi(c), len(c["truth"])), cls)
    except (TOOL.EraFitError, MS.ModelSpecError, MS.ModelEvaluationError, ArithmeticError):
        return None
    if not jf["glob"].ok or jf.get("at_bound") or not jf.get("hessian_pd") or not jf.get("bracketed"):
        return None
    return jf["results"][c["target"]]


def empty(prereg: dict) -> dict:
    out = {}
    for t in prereg["coverage_tests"] + [prereg["coverage_control"]]:
        out.update({f"{t['name']}_runs": 0, f"{t['name']}_failed": 0, f"{t['name']}_covered": 0})
    for t in bias_rows(prereg):
        out.update({f"{t['name']}_n": 0, f"{t['name']}_failed": 0, f"{t['name']}_sum": 0.0,
                    f"{t['name']}_sumsq": 0.0})
    return out


def run(prereg: dict, start: int, stop: int) -> dict:
    check_prereg(prereg)
    configs = {c["name"]: c for c in prereg["configurations"]}
    cls = list(prereg["cl"])
    out = empty(prereg)
    for i in range(start, stop):
        rng = random.Random(toy_seed(prereg["seed"], i))
        counts = {name: generate(configs[name], rng) for name in prereg["generated"]}
        res = {}
        for c in prereg["configurations"]:
            res[c["name"]] = analyse(c, counts[c.get("data_of", c["name"])], cls)
        for t in prereg["coverage_tests"] + [prereg["coverage_control"]]:
            name, r, c = t["name"], res[t["configuration"]], configs[t["configuration"]]
            out[f"{name}_runs"] += 1
            if r is None:
                out[f"{name}_failed"] += 1
                continue
            iv = r["intervals"][TOOL._cl_key(t["cl"])]
            truth = _target_truth(c)
            out[f"{name}_covered"] += int(iv["lower"] <= truth <= iv["upper"])
        for t in bias_rows(prereg):
            name, r, c = t["name"], res[t["configuration"]], configs[t["configuration"]]
            if r is None:
                out[f"{name}_failed"] += 1
                continue
            e = r["estimate"] - _target_truth(c)
            out[f"{name}_n"] += 1
            out[f"{name}_sum"] += e
            out[f"{name}_sumsq"] += e * e
    return out


def shrinkage_weight(c: dict) -> tuple[float, float]:
    """(w2, delta) of a fixed-shift configuration: era 1 the reference, the era-2 nuisance of width sigma_era shifted
    by k sigma_era (delta = k sigma_era); sigma_e^2 = 1 / N_e with N_e the Asimov total of era e (the era-alone
    relative error of a normalization POI with a fixed shape and no background)."""
    eras = list(c["responses"])
    exp = _expected(c)
    s1, s2 = (1.0 / math.fsum(exp[e]) for e in eras)
    (nu,) = c["nuisances"]
    se = float(nu["width"])
    (k,) = c["generation"]["shift"].values()
    w2 = (1.0 / (s2 + se * se)) / (1.0 / s1 + 1.0 / (s2 + se * se))
    return w2, float(k) * se


def predictions(prereg: dict, t: dict, cls) -> tuple[float, float]:
    """(prediction, tau) of a bias row in POI units."""
    c = {x["name"]: x for x in prereg["configurations"]}[t["configuration"]]
    if t["family"] == "unbiased":
        return 0.0, prereg["bias_tau_ref"] * sigma_ref(c, cls)
    w2, delta = shrinkage_weight(c)
    tau = prereg["shrinkage_tau_rel"] * w2 * delta
    return (delta if t is prereg["bias_families"]["shrinkage"]["control"] else w2 * delta), tau


def _moments(merged, name):
    n = merged.get(f"{name}_n", 0)
    s, s2 = merged.get(f"{name}_sum", 0.0), merged.get(f"{name}_sumsq", 0.0)
    mean = s / n if n else float("nan")
    var = (s2 - n * mean * mean) / (n - 1) if n > 1 else float("nan")
    return n, mean, math.sqrt(max(var, 0.0)) if n > 1 else float("nan")


def verdict(prereg: dict, merged: dict) -> dict:
    """Coverage (section 7.1, CMB-2 pattern): covered / runs >= C - delta for each test, failed runs not covering,
    the binomial error at the nominal level <= binomial_error_max, N >= z^2_(1 - alpha/m) C (1 - C) / delta^2.
    Bias (R1 approximation rule, per family of m tests): |mean e - prediction| <= tau + z_(1 - alpha / (2 m))
    sigma_comb, sigma_comb = sd(e) / sqrt(n), with the power condition (z + z_(1 - beta)) sigma_comb <= tau; each
    family's negative control must be rejected and its error must meet |mean e - prediction| >= tau + (z + 3.1)
    sigma_comb, else inconclusive. Coverage negative control: the fit without era nuisances must undercover,
    coverage < C - delta, else inconclusive (the study could not see the effect). More failed runs than
    max_failed_fraction in any test make the study inconclusive. Verdict pass when every test passes, every bias
    control is rejected and the coverage control undercovers; inconclusive whenever an inconclusive reason exists."""
    check_prereg(prereg)
    a, beta, n_req = prereg["family_alpha"], prereg["beta"], prereg["items"]
    z_beta = NormalDist().inv_cdf(1 - beta)
    reasons, ok, rows = [], True, {"coverage": [], "bias": []}
    m_cov = len(prereg["coverage_tests"])
    z_cov = NormalDist().inv_cdf(1 - a / m_cov)
    for t in prereg["coverage_tests"] + [prereg["coverage_control"]]:
        name, C, delta = t["name"], t["cl"], t["delta"]
        control = t is prereg["coverage_control"]
        if not control and n_req < z_cov ** 2 * C * (1 - C) / delta ** 2:
            reasons.append(f"{name}: items below the section 7.1 minimum")
        n, f, k = (merged.get(f"{name}_{x}", 0) for x in ("runs", "failed", "covered"))
        if n != n_req:
            reasons.append(f"{name}: {n} runs, {n_req} preregistered")
        if f > prereg["max_failed_fraction"] * n:
            reasons.append(f"{name}: {f} failed runs")
        berr_nominal = math.sqrt(C * (1 - C) / n) if n else float("nan")
        if not berr_nominal <= prereg["binomial_error_max"]:
            reasons.append(f"{name}: binomial error at the nominal level {berr_nominal:.4g}")
        cov = k / n if n else float("nan")
        row = {"test": name, "control": control, "runs": n, "failed": f, "covered": k, "coverage": cov,
               "binomial_error": math.sqrt(cov * (1 - cov) / n) if n else float("nan"), "nominal": C,
               "delta": delta}
        if control:
            row["undercovers"] = bool(n and cov < C - delta)
            if not row["undercovers"]:
                reasons.append(f"{name}: the negative control does not undercover ({cov:.4f})")
        else:
            row["pass"] = bool(n and cov >= C - delta)
            ok &= row["pass"]
        rows["coverage"].append(row)
    cls = list(prereg["cl"])
    m_b = {}
    for fam in FAMILIES:
        f = prereg["bias_families"][fam]
        m_b[fam] = len(f["tests"])
        z_b = NormalDist().inv_cdf(1 - a / (2 * m_b[fam]))
        for t in f["tests"] + [f["control"]]:
            name, control = t["name"], t is f["control"]
            n, mean, sd = _moments(merged, name)
            fl = merged.get(f"{name}_failed", 0)
            if n + fl != n_req:
                reasons.append(f"{name}: {n + fl} toys, {n_req} preregistered")
            if fl > prereg["max_failed_fraction"] * (n + fl):
                reasons.append(f"{name}: {fl} failed toys")
            sig_c = sd / math.sqrt(n) if n > 1 else float("nan")
            pred, tau = predictions(prereg, t, cls)
            within = bool(abs(mean - pred) <= tau + z_b * sig_c)
            row = {"test": name, "family": fam, "configuration": t["configuration"], "control": control, "n": n,
                   "failed": fl, "mean_error": mean, "sd": sd, "sigma_comb": sig_c, "prediction": pred, "tau": tau,
                   "z": z_b, "bound": tau + z_b * sig_c, "within_bound": within}
            if control:
                req = tau + (z_b + 3.1) * sig_c
                row["control_requirement"] = req
                if not abs(mean - pred) >= req:
                    reasons.append(f"{name}: the control's error {abs(mean - pred):.4g} is below its requirement "
                                   f"{req:.4g}")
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
    return {"study": prereg["study"], "m_coverage": m_cov, "z_coverage": z_cov, "m_bias": m_b, "rows": rows,
            "inconclusive_reasons": reasons, "verdict": "inconclusive" if reasons else ("pass" if ok else "fail")}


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
