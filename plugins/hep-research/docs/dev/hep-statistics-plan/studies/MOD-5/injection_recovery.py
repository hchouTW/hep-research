"""MOD-5 study injection_recovery: recovery of injected signals on a nonparametric background and coverage of the
reported interval with the spurious signal carried (task spec Part B section 6.4 MOD-5 acceptance; coverage part of
the section 7.1 test set). Development record (source repository only).

Every item is one toy index j. For each configuration c (preregistration order: method gp or spline, injected yield
S) the toy spectrum is Poisson(b + S s) drawn with numpy.random.default_rng(toy_ensemble.toy_seed(seed + c, j)), and
the binned fit core.stats.nonparametric.fit(kind counts, the default settings, signal at the declared mass and width)
gives the yield mu-hat and its error (hyperparameter mixture). The spurious signal of each method is measured once per
chunk, deterministically, on the Asimov background template (core.stats.nonparametric.yield_scan, data variance b,
the preregistered masses) and judged with core.stats.spurious_signal against the declared threshold; the reported
error is spurious_signal.total_error(error, record) = sqrt(error^2 + max |S_spur|^2), as the tool reports it.
Counted per configuration: runs, failed (an exception or an unresolved hyperparameter posterior), covered
(|mu-hat - S| <= total error; a failed run does not cover) and, over runs not failed, the sums of d and d^2 with
d = mu-hat - (S + S_spur(mass)), S_spur(mass) the signed spurious yield at the signal mass.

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


def setup(prereg: dict):
    import numpy as np
    sp = prereg["spectrum"]
    edges = [sp["lo"] + sp["bin_width"] * i for i in range(sp["bins"] + 1)]
    c = np.array([0.5 * (a + b) for a, b in zip(edges, edges[1:])])
    z = c / sp["z_scale"]
    b = sp["norm"] * (1 - z) ** sp["p1"] / z ** sp["p2"]
    sig = {"mass": prereg["signal"]["mass"], "width": prereg["signal"]["width"]}
    s = NP.gaussian_template(edges, sig["mass"], sig["width"])
    return edges, b, s, sig


def spurious(prereg: dict, method: str, edges, b, sig) -> dict:
    sc = prereg["spurious_scan"]
    masses = [sc["start"] + sc["step"] * i for i in range(int(round((sc["stop"] - sc["start"]) / sc["step"])) + 1)]
    template = NP.Spectrum(edges, b.tolist(), b.tolist(), kind="values")
    scan = NP.yield_scan(template, method, masses, sig["width"], NP.Settings(), b.tolist())
    rec = SS.verdict(scan["rows"], SS.threshold(prereg["spurious_threshold"]))
    at = [r["yield"] for r in scan["rows"] if abs(r["mass"] - sig["mass"]) < 1e-9]
    if len(at) != 1:
        raise SystemExit("the signal mass is not one of the scan masses")
    return {"record": rec, "at_signal_mass": at[0]}


def run(prereg: dict, start: int, stop: int) -> dict:
    import numpy as np
    edges, b, s, sig = setup(prereg)
    confs = prereg["configurations"]
    spur = {m: spurious(prereg, m, edges, b, sig) for m in sorted({c["method"] for c in confs})}
    out = {}
    for conf in confs:
        n = conf["name"]
        out.update({f"{n}_runs": 0, f"{n}_failed": 0, f"{n}_covered": 0, f"{n}_sum_d": 0.0, f"{n}_sum_d2": 0.0,
                    f"{n}_spurious_below": int(spur[conf["method"]]["record"]["verdict"] == "below-threshold")})
    for j in range(start, stop):
        for c, conf in enumerate(confs):
            n, S, sp = conf["name"], float(conf["injected"]), spur[conf["method"]]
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
    """Coverage: section 7.1 rule (CMB-2 pattern), per configuration covered / runs >= C - delta, C = 0.6827,
    delta = min(0.03, 0.3 (1 - C)); failed runs count as not covering. Recovery: the R1 agreement rule, for each
    configuration with injected > 0, |mean d| <= z_(1 - alpha / (2 m)) sigma_comb, sigma_comb = sd(d) / sqrt(n),
    valid only when (z + z_(1 - beta)) sigma_comb <= 0.02 injected."""
    confs, n_req, a = prereg["configurations"], prereg["items"], prereg["family_alpha"]
    C = prereg["coverage_level"]
    delta = min(0.03, 0.3 * (1.0 - C))
    rec_confs = [c for c in confs if c["injected"] > 0]
    m_rec = len(rec_confs)
    z_rec = NormalDist().inv_cdf(1 - a / (2 * m_rec))
    z_beta = NormalDist().inv_cdf(1 - prereg["beta"])
    rows, ok, inconclusive = [], True, False
    for conf in confs:
        name = conf["name"]
        n, f, k = (merged.get(f"{name}_{x}", 0) for x in ("runs", "failed", "covered"))
        below = merged.get(f"{name}_spurious_below", 0)
        if n != n_req or f > prereg["max_failed_fraction"] * n or below != prereg["chunks"]:
            inconclusive = True
        cov = k / n if n else float("nan")
        row = {"configuration": name, "runs": n, "failed": f, "covered": k, "coverage": cov, "nominal": C,
               "delta": delta, "binomial_error": math.sqrt(cov * (1 - cov) / n) if n else float("nan"),
               "coverage_pass": bool(n and cov >= C - delta)}
        ok &= row["coverage_pass"]
        if conf["injected"] > 0:
            nn = n - f
            sd_ = merged.get(f"{name}_sum_d", 0.0)
            mean = sd_ / nn if nn else float("nan")
            var = (merged.get(f"{name}_sum_d2", 0.0) - nn * mean * mean) / (nn - 1) if nn > 1 else float("nan")
            sig_c = math.sqrt(max(var, 0.0) / nn) if nn else float("nan")
            tol = prereg["power_tolerance_relative"] * conf["injected"]
            powered = (z_rec + z_beta) * sig_c <= tol
            if not powered:
                inconclusive = True
            row.update({"mean_d": mean, "sd_d": math.sqrt(max(var, 0.0)), "sigma_comb": sig_c, "z": z_rec,
                        "recovery_bound": z_rec * sig_c, "power_condition": powered,
                        "recovery_pass": bool(abs(mean) <= z_rec * sig_c)})
            ok &= row["recovery_pass"]
        rows.append(row)
    return {"study": prereg["study"], "m_coverage": len(confs), "m_recovery": m_rec, "rows": rows,
            "verdict": "inconclusive" if inconclusive else ("pass" if ok else "fail")}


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
