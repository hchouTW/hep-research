"""DOM-9 study recovery: unbiased recovery, pull widths and coverage of the four operations of amplitude_and_angular.py,
and the size of the MC-integration term of the amplitude fit (task spec Part B section 6.8 DOM-9 acceptance; coverage
part of the section 7.1 test set). Development record (source repository only).

Every item is one toy index j. For each configuration c (preregistration order) the toy sample is drawn with
numpy.random.default_rng(toy_ensemble.toy_seed(seed + c, j)) by the generators of
tests/skills/hep_statistics/dom9_synthetic.py (loaded by path), and the tool's library operation runs on it
(op_amplitude_fit, op_time_fit, op_moments, op_tagging; the applicability declarations named in the configuration are
passed as declarations). For calibration configurations the fit receives a calibration measured as
(p0, p1) ~ N(truth, C_p) from the same generator stream, with covariance C_p; the events are generated with the true
calibration. Per configuration and parameter k, counted: runs, failed (an exception, status other than ok, or a
missing estimate), covered (|estimate - truth| <= total error; a failed run does not cover), and over runs not failed
the sums of the pull z = (estimate - truth) / total error and z^2; for amplitude configurations also the stat-only
pull sums, stat-only covered, and the sum of sigma_mc / sigma_stat.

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
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

import numpy as np  # noqa: E402

import amplitude_and_angular as aa  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

_spec = importlib.util.spec_from_file_location("dom9_synthetic",
                                               PLUGIN / "tests" / "skills" / "hep_statistics" / "dom9_synthetic.py")
syn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(syn)

REQUIRED_KEYS = ("study", "items", "chunk_size", "chunks", "seed", "family_alpha", "beta", "coverage_level",
                 "coverage_delta", "binomial_error_max", "bias_tolerance", "width_tolerance", "max_failed_fraction",
                 "mc_effect", "configurations")
KINDS = ("amplitude", "decay", "moments", "moments-sweights", "tagging")


def check_prereg(prereg: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"the preregistration lacks {missing}")
    names = [c["name"] for c in prereg["configurations"]]
    if len(set(names)) != len(names):
        raise SystemExit("configuration names repeat")
    for c in prereg["configurations"]:
        if c["kind"] not in KINDS or not c.get("parameters"):
            raise SystemExit(f"configuration {c['name']}: unknown kind or no parameters")
    if prereg["chunks"] != math.ceil(prereg["items"] / prereg["chunk_size"]):
        raise SystemExit("chunks != ceil(items / chunk_size)")


def _declared(names):
    return {"overrides": [], "declarations": [{"name": n, "justification": "true by construction (synthetic)"}
                                              for n in names], "decision_records": [], "evidence": []}


def _measured_calibration(rng, doc, cfg):
    cov = np.array(cfg["calibration_covariance"], dtype=float)
    truth = np.array([syn.CAL_TRUTH["p0"], syn.CAL_TRUTH["p1"]])
    p = rng.multivariate_normal(truth, cov)
    doc["calibration"] = {"p0": float(p[0]), "p1": float(p[1]), "eta_ref": syn.CAL_TRUTH["eta_ref"],
                          "covariance": cov.tolist()}


def _moments_sweights_sample(rng, cfg):
    """Signal from the moments density (no acceptance), background uniform in (c, phi); discriminating variable m on
    [0, 1]: signal N(0.5, 0.05) truncated to [0, 1] (accept-reject), background uniform; F = the two fixed densities."""
    ns, nb = cfg["signal_events"], cfg["background_events"]
    fmax = 1.2 * (1 + sum(abs(v) for v in syn.MOM_TRUTH.values())) / (4 * math.pi)
    cs, ps = [], []
    while sum(len(a) for a in cs) < ns:
        c, phi = 2 * rng.random(4 * ns) - 1, math.pi * (2 * rng.random(4 * ns) - 1)
        keep = rng.random(c.size) * fmax < syn.moments_density(c, phi)
        cs.append(c[keep])
        ps.append(phi[keep])
    c_s, p_s = np.concatenate(cs)[:ns], np.concatenate(ps)[:ns]
    ms = []
    while sum(len(a) for a in ms) < ns:
        x = rng.normal(0.5, 0.05, 2 * ns)
        ms.append(x[(x >= 0) & (x <= 1)])
    m_s = np.concatenate(ms)[:ns]
    c_b, p_b, m_b = 2 * rng.random(nb) - 1, math.pi * (2 * rng.random(nb) - 1), rng.random(nb)
    c, phi, m = np.concatenate([c_s, c_b]), np.concatenate([p_s, p_b]), np.concatenate([m_s, m_b])
    norm = 0.5 * (math.erf(0.5 / (0.05 * math.sqrt(2))) - math.erf(-0.5 / (0.05 * math.sqrt(2))))
    f_sig = np.exp(-0.5 * ((m - 0.5) / 0.05) ** 2) / (0.05 * math.sqrt(2 * math.pi) * norm)
    F = np.column_stack([f_sig, np.ones_like(m)])
    doc = {"variables": {"c": {"kind": "cos", "values": c.tolist()}, "phi": {"kind": "angle", "values": phi.tolist()}},
           "basis": _BASIS, "weights": {"kind": "sweights", "discriminant": F.tolist(), "component": 0}}
    return doc


def one_toy(cfg, rng):
    """(estimates, total errors, stat errors or None, mc errors or None, truth) for the configuration's parameters;
    raises on a failed run."""
    kind, opts = cfg["kind"], _declared(cfg.get("declarations", []))
    if kind == "amplitude":
        doc, truth = syn.amplitude_sample(rng, cfg["data_events"], cfg["mc_events"])
        out = aa.op_amplitude_fit(doc, opts)
        unc = out.get("uncertainty", {})
        res = out.get("parameters"), unc.get("total"), unc.get("statistical"), unc.get("mc_integration"), truth
    elif kind == "decay":
        doc, truth = syn.decay_sample(rng, cfg["events"], sigma_t=cfg["sigma_t"])
        _measured_calibration(rng, doc, cfg)
        out = aa.op_time_fit(doc, opts)
        unc = out.get("uncertainty", {})
        res = out.get("parameters"), unc.get("total"), unc.get("statistical"), None, truth
    elif kind == "moments":
        doc, truth = syn.moments_sample(rng, cfg["events"])
        if cfg.get("fold"):
            doc["fold"] = cfg["fold"]
        out = aa.op_moments(doc, opts)
        res = out.get("coefficients"), out.get("coefficient_errors"), None, None, _moment_truth()
    elif kind == "moments-sweights":
        doc = _moments_sweights_sample(rng, cfg)
        out = aa.op_moments(doc, opts)
        res = out.get("coefficients"), out.get("coefficient_errors"), None, None, _moment_truth()
    else:
        doc, truth = syn.tagging_sample(rng, cfg["events"], asym=cfg["asymmetry"])
        _measured_calibration(rng, doc, cfg)
        out = aa.op_tagging(doc, opts)
        a = out.get("asymmetry") or {}
        res = ({"A": a.get("value")} if "value" in a else None, {"A": a.get("total")} if "total" in a else None,
               None, None, truth)
    if out.get("status") != "ok" or res[0] is None or res[1] is None:
        raise RuntimeError(f"run not ok: {out.get('status')}")
    return res


_BASIS = syn.moments_sample(np.random.default_rng(0), 1)[0]["basis"]


def _moment_truth():
    _, truth = syn.moments_sample(np.random.default_rng(0), 1)
    return truth


def _fields(cfg):
    f = ["runs"]
    for k in cfg["parameters"]:
        f += [f"{k}:failed", f"{k}:covered", f"{k}:sum_z", f"{k}:sum_z2"]
        if cfg["kind"] == "amplitude":
            f += [f"{k}:covered_stat", f"{k}:sum_zs", f"{k}:sum_zs2", f"{k}:sum_mc_ratio"]
    return f


def run(prereg, start, stop) -> dict:
    counts = {c["name"]: {f: 0 for f in _fields(c)} for c in prereg["configurations"]}
    for ci, cfg in enumerate(prereg["configurations"]):
        cnt = counts[cfg["name"]]
        for j in range(start, stop):
            rng = np.random.default_rng(toy_seed(prereg["seed"] + ci, j))
            cnt["runs"] += 1
            try:
                est, tot, st, mc, truth = one_toy(cfg, rng)
            except Exception:  # noqa: BLE001  (a failed run counts as failed and not covering)
                for k in cfg["parameters"]:
                    cnt[f"{k}:failed"] += 1
                continue
            for k in cfg["parameters"]:
                e, s = est.get(k), tot.get(k)
                if e is None or s is None or not (math.isfinite(e) and math.isfinite(s) and s > 0):
                    cnt[f"{k}:failed"] += 1
                    continue
                z = (e - truth[k]) / s
                cnt[f"{k}:covered"] += int(abs(z) <= 1.0)
                cnt[f"{k}:sum_z"] += z
                cnt[f"{k}:sum_z2"] += z * z
                if cfg["kind"] == "amplitude":
                    zs = (e - truth[k]) / st[k]
                    cnt[f"{k}:covered_stat"] += int(abs(zs) <= 1.0)
                    cnt[f"{k}:sum_zs"] += zs
                    cnt[f"{k}:sum_zs2"] += zs * zs
                    cnt[f"{k}:sum_mc_ratio"] += mc[k] / st[k]
    return {"counts": counts, "items": stop - start}


def _mean_sd(n, s1, s2):
    mean = s1 / n
    var = (s2 - s1 * s1 / n) / (n - 1)
    return mean, math.sqrt(max(var, 0.0))


def verdict(prereg, merged) -> dict:
    """The preregistered rules (prereg keys): per configuration and parameter, (1) bias: |mean z| <= z_b SE with
    z_b = z_(1 - alpha / (2 m_bw)), m_bw = 2 m (the bias and width tests), SE = sd(z) / sqrt(n_ok), and the power
    condition (z_b + z_(1-beta)) SE <= bias_tolerance (else inconclusive); (2) width: |sd(z) - 1| <= z_b SE_w,
    SE_w = sd(z) / sqrt(2 (n_ok - 1)), power (z_b + z_(1-beta)) SE_w <= width_tolerance; (3) coverage (CMB-2
    pattern): covered / runs >= coverage_level - coverage_delta (failed runs in the denominator, not covering;
    2026-12-14 ruling (a)), binomial error <= binomial_error_max; (4) failed fraction <= max_failed_fraction;
    m = the number of (configuration, parameter) pairs. MC effect (amplitude
    configurations named in mc_effect.configurations): mean sigma_mc / sigma_stat >= mc_effect.min_ratio and the
    stat-only pull width >= 1 + mc_effect.min_statonly_width_excess for every parameter; the control configuration's
    mean ratio <= mc_effect.control_max_ratio. The study passes when every test passes."""
    counts = merged["counts"]
    pairs = [(c, k) for c in prereg["configurations"] for k in c["parameters"]]
    m = len(pairs)
    a, beta = prereg["family_alpha"], prereg["beta"]
    zb = NormalDist().inv_cdf(1 - a / (2 * 2 * m))
    zpow = NormalDist().inv_cdf(1 - beta)
    level, delta = prereg["coverage_level"], prereg["coverage_delta"]
    tests, ok_all, inconclusive = [], True, False
    for cfg, k in pairs:
        cnt = counts[cfg["name"]]
        runs, failed = cnt["runs"], cnt[f"{k}:failed"]
        n = runs - failed
        mean, sd = _mean_sd(n, cnt[f"{k}:sum_z"], cnt[f"{k}:sum_z2"])
        se, se_w = sd / math.sqrt(n), sd / math.sqrt(2 * (n - 1))
        cov = cnt[f"{k}:covered"] / runs
        berr = math.sqrt(cov * (1 - cov) / runs)
        row = {"configuration": cfg["name"], "parameter": k, "runs": runs, "failed": failed,
               "failed_fraction": failed / runs, "mean_pull": mean, "pull_width": sd, "coverage": cov,
               "binomial_error": berr}
        row["failed_ok"] = failed / runs <= prereg["max_failed_fraction"]
        row["bias_ok"] = abs(mean) <= zb * se
        row["bias_power"] = (zb + zpow) * se <= prereg["bias_tolerance"]
        row["width_ok"] = abs(sd - 1) <= zb * se_w
        row["width_power"] = (zb + zpow) * se_w <= prereg["width_tolerance"]
        row["coverage_ok"] = cov >= level - delta and berr <= prereg["binomial_error_max"]
        passed = row["failed_ok"] and row["bias_ok"] and row["width_ok"] and row["coverage_ok"]
        power = row["bias_power"] and row["width_power"]
        row["verdict"] = "pass" if passed and power else ("fail" if not passed else "inconclusive")
        ok_all &= row["verdict"] == "pass"
        inconclusive |= row["verdict"] == "inconclusive"
        tests.append(row)
    mc = prereg["mc_effect"]
    mc_rows = []
    for name in mc["configurations"] + [mc["control"]]:
        cfg = next(c for c in prereg["configurations"] if c["name"] == name)
        cnt = counts[name]
        for k in cfg["parameters"]:
            n = cnt["runs"] - cnt[f"{k}:failed"]
            ratio = cnt[f"{k}:sum_mc_ratio"] / n
            _, sds = _mean_sd(n, cnt[f"{k}:sum_zs"], cnt[f"{k}:sum_zs2"])
            if name == mc["control"]:
                ok = ratio <= mc["control_max_ratio"]
            else:
                ok = ratio >= mc["min_ratio"] and sds >= 1 + mc["min_statonly_width_excess"]
            mc_rows.append({"configuration": name, "parameter": k, "mean_mc_over_stat": ratio,
                            "statonly_pull_width": sds, "statonly_coverage": cnt[f"{k}:covered_stat"] / cnt["runs"],
                            "ok": ok})
            ok_all &= ok
    return {"study": prereg["study"], "m": m, "z_agreement": zb, "tests": tests, "mc_effect": mc_rows,
            "verdict": "pass" if ok_all else ("inconclusive" if inconclusive and all(r["ok"] for r in mc_rows)
                                              and all(t["verdict"] != "fail" for t in tests) else "fail")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    a = ap.parse_args(argv)
    prereg = json.loads(Path(a.prereg).read_text(encoding="utf-8"))
    check_prereg(prereg)
    if a.cmd == "run":
        if not 0 <= a.start < a.stop <= prereg["items"]:
            raise SystemExit("items outside the preregistered range")
        Path(a.out).write_text(json.dumps(run(prereg, a.start, a.stop)) + "\n", encoding="utf-8")
        return 0
    merged = json.loads(Path(a.merged).read_text(encoding="utf-8"))
    print(json.dumps(verdict(prereg, merged), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
