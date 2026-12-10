"""MOD-5 study injection_recovery2 (supersedes injection_recovery; review r1 B1/B2): recovery of injected signals on
a nonparametric background and coverage of the reported interval with the spurious signal carried (task spec Part B
section 6.4 MOD-5 acceptance; coverage part of the section 7.1 test set). Development record (source repository only).

Every item is one toy index j. For each configuration c (preregistration order: spectrum, method gp or spline,
injected yield S) the toy spectrum is Poisson(b + S s) drawn with
numpy.random.default_rng(toy_ensemble.toy_seed(seed + c, j)); the binned fit core.stats.nonparametric.fit (kind
counts, default settings, the spectrum's signal) gives the yield mu-hat and its error (hyperparameter mixture). The
spurious signal of each (spectrum, method) is measured once per chunk, deterministically, on the Asimov background
template (core.stats.nonparametric.yield_scan, data variance b, the spectrum's scan masses) and judged with
core.stats.spurious_signal against the declared threshold; the reported error is spurious_signal.total_error(error,
record) = sqrt(error^2 + max |S_spur|^2), as the tool reports it. Counted per configuration: runs, failed (an
exception or an unresolved hyperparameter posterior), covered (|mu-hat - S| <= total error; a failed run does not
cover) and, over runs not failed, the sums of d and d^2, d = mu-hat - (S + S_spur(mass)), S_spur(mass) the signed
spurious yield at the signal mass; spurious_below = 1 per chunk when that scan is below the threshold.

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

from core.stats import nonparametric as NP  # noqa: E402
from core.stats import spurious_signal as SS  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

REQUIRED_KEYS = ("study", "items", "chunk_size", "chunks", "seed", "family_alpha", "beta", "coverage_level",
                 "coverage_delta", "binomial_error_max", "power_tolerance_relative", "max_failed_fraction",
                 "spurious_threshold", "spectra", "configurations")
COUNT_FIELDS = ("runs", "failed", "covered", "sum_d", "sum_d2", "spurious_below")


def check_prereg(prereg: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"the preregistration lacks {missing}")
    names = [c["name"] for c in prereg["configurations"]]
    if len(set(names)) != len(names):
        raise SystemExit("configuration names repeat")
    for c in prereg["configurations"]:
        if c["spectrum"] not in prereg["spectra"] or c["method"] not in NP.METHODS:
            raise SystemExit(f"configuration {c['name']}: unknown spectrum or method")
    if prereg["chunks"] != math.ceil(prereg["items"] / prereg["chunk_size"]):
        raise SystemExit("chunks != ceil(items / chunk_size)")


def setup(sp: dict):
    """(edges, b, s, signal) of one preregistered spectrum: b_i = norm (1 - z)^p1 / z^(p2 + p3 ln z) at the bin
    centre, z = x / z_scale; s the unit Gaussian signal integrated over each bin."""
    import numpy as np
    edges = [sp["lo"] + sp["bin_width"] * i for i in range(sp["bins"] + 1)]
    c = np.array([0.5 * (a + b) for a, b in zip(edges, edges[1:])])
    z = c / sp["z_scale"]
    b = sp["norm"] * (1 - z) ** sp["p1"] / z ** (sp["p2"] + sp.get("p3", 0.0) * np.log(z))
    sig = {"mass": float(sp["signal"]["mass"]), "width": float(sp["signal"]["width"])}
    return edges, b, NP.gaussian_template(edges, sig["mass"], sig["width"]), sig


def scan_masses(sp: dict) -> list:
    sc = sp["spurious_scan"]
    n = int(round((sc["stop"] - sc["start"]) / sc["step"])) + 1
    return [sc["start"] + sc["step"] * i for i in range(n)]


def spurious(prereg: dict, sp: dict, method: str) -> dict:
    edges, b, _, sig = setup(sp)
    template = NP.Spectrum(edges, b.tolist(), b.tolist(), kind="values")
    scan = NP.yield_scan(template, method, scan_masses(sp), sig["width"], NP.Settings(), b.tolist())
    rec = SS.verdict(scan["rows"], SS.threshold(prereg["spurious_threshold"]))
    at = [r["yield"] for r in scan["rows"] if abs(r["mass"] - sig["mass"]) < 1e-9]
    if len(at) != 1:
        raise SystemExit("the signal mass is not one of the scan masses")
    return {"record": rec, "at_signal_mass": at[0]}


def run(prereg: dict, start: int, stop: int) -> dict:
    import numpy as np
    check_prereg(prereg)
    confs = prereg["configurations"]
    spectra = {k: setup(v) for k, v in prereg["spectra"].items()}
    spur = {(c["spectrum"], c["method"]): None for c in confs}
    for key in spur:
        spur[key] = spurious(prereg, prereg["spectra"][key[0]], key[1])
    out = {}
    for conf in confs:
        n = conf["name"]
        out.update({f"{n}_runs": 0, f"{n}_failed": 0, f"{n}_covered": 0, f"{n}_sum_d": 0.0, f"{n}_sum_d2": 0.0,
                    f"{n}_spurious_below": int(spur[(conf["spectrum"], conf["method"])]["record"]["verdict"]
                                               == "below-threshold")})
    for j in range(start, stop):
        for c, conf in enumerate(confs):
            n, S = conf["name"], float(conf["injected"])
            edges, b, s, sig = spectra[conf["spectrum"]]
            sp = spur[(conf["spectrum"], conf["method"])]
            rng = np.random.default_rng(toy_seed(prereg["seed"] + c, j))
            y = rng.poisson(b + S * s).astype(float)
            out[f"{n}_runs"] += 1
            try:
                res = NP.fit(NP.Spectrum(edges, y.tolist(), kind="counts"), conf["method"], sig)
                ok = bool(res["hyperparameters"]["resolved"])
            except NP.NonparametricError:
                ok = False
            if not ok:
                out[f"{n}_failed"] += 1
                continue
            mu = float(res["signal"]["yield"])
            tot = SS.total_error(float(res["signal"]["error"]), sp["record"])
            out[f"{n}_covered"] += int(abs(mu - S) <= tot)
            d = mu - (S + sp["at_signal_mass"])
            out[f"{n}_sum_d"] += d
            out[f"{n}_sum_d2"] += d * d
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    """Coverage: section 7.1 rule (CMB-2 pattern), per configuration covered / runs >= C - delta (coverage_level,
    coverage_delta); failed runs count as not covering; the binomial error at the nominal level must be <=
    binomial_error_max (a design requirement on the run count, so a coverage far below nominal still fails).
    Recovery: the R1 agreement rule, for each configuration with injected > 0, |mean d| <= z_(1 - alpha / (2 m))
    sigma_comb, sigma_comb = sd(d) / sqrt(n), valid only when (z + z_(1 - beta)) sigma_comb <=
    power_tolerance_relative x injected. Coverage (m = all configurations, z_(1 - alpha / m)) and recovery (m = the
    injected configurations) are two families, each at family_alpha."""
    check_prereg(prereg)
    confs, n_req, a = prereg["configurations"], prereg["items"], prereg["family_alpha"]
    C, delta = prereg["coverage_level"], prereg["coverage_delta"]
    if abs(delta - min(0.03, 0.3 * (1.0 - C))) > 1e-12:
        raise SystemExit("coverage_delta is not min(0.03, 0.3 (1 - C))")
    rec_confs = [c for c in confs if c["injected"] > 0]
    m_rec = len(rec_confs)
    z_rec = NormalDist().inv_cdf(1 - a / (2 * m_rec)) if m_rec else float("nan")
    z_beta = NormalDist().inv_cdf(1 - prereg["beta"])
    rows, ok, reasons = [], True, []
    for conf in confs:
        name = conf["name"]
        n, f, k = (merged.get(f"{name}_{x}", 0) for x in ("runs", "failed", "covered"))
        below = merged.get(f"{name}_spurious_below", 0)
        if n != n_req:
            reasons.append(f"{name}: {n} runs, {n_req} preregistered")
        if f > prereg["max_failed_fraction"] * n:
            reasons.append(f"{name}: {f} failed runs")
        if below != prereg["chunks"]:
            reasons.append(f"{name}: spurious scan below threshold in {below} chunks")
        cov = k / n if n else float("nan")
        berr = math.sqrt(cov * (1 - cov) / n) if n else float("nan")
        berr_nominal = math.sqrt(C * (1 - C) / n) if n else float("nan")   # the design requirement, at C
        if not berr_nominal <= prereg["binomial_error_max"]:
            reasons.append(f"{name}: binomial error at the nominal level {berr_nominal:.4g}")
        row = {"configuration": name, "spectrum": conf["spectrum"], "method": conf["method"],
               "injected": conf["injected"], "seen_before_prereg": conf.get("seen_before_prereg"), "runs": n,
               "failed": f, "covered": k, "coverage": cov, "nominal": C, "delta": delta, "binomial_error": berr,
               "coverage_pass": bool(n and cov >= C - delta)}
        ok &= row["coverage_pass"]
        if conf["injected"] > 0:
            nn = n - f
            mean = merged.get(f"{name}_sum_d", 0.0) / nn if nn else float("nan")
            var = (merged.get(f"{name}_sum_d2", 0.0) - nn * mean * mean) / (nn - 1) if nn > 1 else float("nan")
            sig_c = math.sqrt(max(var, 0.0) / nn) if nn else float("nan")
            tol = prereg["power_tolerance_relative"] * conf["injected"]
            powered = bool((z_rec + z_beta) * sig_c <= tol)
            if not powered:
                reasons.append(f"{name}: power condition fails")
            row.update({"mean_d": mean, "sd_d": math.sqrt(max(var, 0.0)), "sigma_comb": sig_c, "z": z_rec,
                        "recovery_bound": z_rec * sig_c, "power_tolerance": tol, "power_condition": powered,
                        "recovery_pass": bool(abs(mean) <= z_rec * sig_c)})
            ok &= row["recovery_pass"]
        rows.append(row)
    return {"study": prereg["study"], "m_coverage": len(confs),
            "z_coverage": NormalDist().inv_cdf(1 - a / len(confs)), "m_recovery": m_rec, "rows": rows,
            "inconclusive_reasons": reasons,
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
