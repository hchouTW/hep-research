"""MOD-8 study mem_closure: unbiased recovery of the matrix element method on Monte Carlo with known parameters
(closure of the acceptance normalization), with the fit that ignores the acceptance correction as the negative
control (task spec Part B section 6.4 MOD-8 acceptance). Development record (source repository only).

Every item is one toy index j. For each preregistered configuration c (model document as matrix_element_likelihood.py
reads it, truth = the model's init values, n events) the toy is exactly what `matrix_element_likelihood.py closure`
computes for index j: core.stats.matrix_element.closure(spec, truth, n, j, j + 1, seed + offset_c) generates n events
with numpy.random.default_rng(toy_seed(seed + offset_c, j)), draws the integration seed from the same generator and
fits with the preregistered integration points and replicas. The control fits the same toy (same events, same
integration points: its model has the same parameters and truth, so generation and the integration seed are
identical) with the configuration's control_model and acceptance=False (normalization by the total integral, the
acceptance correction ignored). The control model fixes the transfer-function nuisances and the fractions, so that
the acceptance-ignored fit has a finite pseudo-true value inside the bounds instead of running to a boundary.

Counted (additive only), per test and per control: runs; failed (no converged fit with a positive-definite
Hessian); over converged fits n, the sum and sum of squares of e = estimate - truth of the POI, the sum and sum of
squares of the Wald pull, and the number of Wald intervals covering the truth (descriptive only).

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

from core.stats import matrix_element as me  # noqa: E402

REQUIRED_KEYS = ("study", "items", "chunk_size", "chunks", "seed", "family_alpha", "beta", "max_failed_fraction",
                 "tau_relative", "control_margin_z", "points", "replicas", "cl", "configurations")
FIELDS = ("runs", "failed", "n", "e_sum", "e_sumsq", "pull_sum", "pull_sumsq", "covered")


def check_prereg(prereg: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"the preregistration lacks {missing}")
    if prereg["chunk_size"] * prereg["chunks"] != prereg["items"]:
        raise SystemExit("chunk_size x chunks != items")
    offsets = [c["seed_offset"] for c in prereg["configurations"].values()]
    if len(set(offsets)) != len(offsets):
        raise SystemExit("configuration seed offsets repeat")
    for name, c in prereg["configurations"].items():
        spec, control = me.Spec(c["model"]), me.Spec(c["control_model"])
        if spec.poi != c["poi"] or control.poi != c["poi"]:
            raise SystemExit(f"{name}: the POI is not {c['poi']} in both models")
        if spec.names != control.names or spec.init() != control.init():
            raise SystemExit(f"{name}: the control model must have the parameters and truth of the model")


def names(prereg: dict) -> list:
    return [(f"{c}_test", c, True) for c in prereg["configurations"]] + \
           [(f"{c}_control", c, False) for c in prereg["configurations"]]


def empty(prereg: dict) -> dict:
    return {f"{name}_{f}": 0 for name, _, _ in names(prereg) for f in FIELDS}


def run(prereg: dict, start: int, stop: int) -> dict:
    check_prereg(prereg)
    out = empty(prereg)
    specs = {(c, True): me.Spec(d["model"]) for c, d in prereg["configurations"].items()}
    specs.update({(c, False): me.Spec(d["control_model"]) for c, d in prereg["configurations"].items()})
    for j in range(start, stop):
        for name, c, acceptance in names(prereg):
            d, spec = prereg["configurations"][c], specs[(c, acceptance)]
            truth = spec.init()
            p = spec.index[spec.poi]
            out[f"{name}_runs"] += 1
            try:
                rec = me.closure(spec, truth, d["n_events"], j, j + 1, prereg["seed"] + d["seed_offset"],
                                 points=prereg["points"], replicas=prereg["replicas"], cl=prereg["cl"],
                                 acceptance=acceptance)[0]
            except Exception:  # an uncontrolled numerical failure counts as a failed run (denominator rule (a))
                rec = {"ok": False}
            if not rec["ok"]:
                out[f"{name}_failed"] += 1
                continue
            e = rec["estimate"] - truth[p]
            out[f"{name}_n"] += 1
            out[f"{name}_e_sum"] += e
            out[f"{name}_e_sumsq"] += e * e
            out[f"{name}_pull_sum"] += rec["pull"]
            out[f"{name}_pull_sumsq"] += rec["pull"] ** 2
            out[f"{name}_covered"] += int(rec["covered"])
    return out


def _moments(merged, name, key="e"):
    n = merged.get(f"{name}_n", 0)
    s, s2 = merged.get(f"{name}_{key}_sum", 0.0), merged.get(f"{name}_{key}_sumsq", 0.0)
    mean = s / n if n else float("nan")
    var = (s2 - n * mean * mean) / (n - 1) if n > 1 else float("nan")
    return n, mean, math.sqrt(max(var, 0.0)) if n > 1 else float("nan")


def verdict(prereg: dict, merged: dict) -> dict:
    """R1 approximation rule, approximation 'the estimate is unbiased' (reference = the truth), per configuration:
    pass when |mean e| <= tau + z sigma_comb, tau = tau_relative x sd(e) of that configuration's test fits,
    sigma_comb = sd(e) / sqrt(n), z = z_(1 - alpha / (2 m)), m = number of configurations; power condition
    (z + z_(1 - beta)) sigma_comb <= tau. Failed runs: every run is in the denominator; a test with more than
    max_failed_fraction failed runs fails (an uncontrolled numerical failure counts against the tool). Negative
    control (acceptance ignored, same toys): rejected when |mean e| > tau + z sigma_comb (tau of its configuration);
    its error must meet |mean e| >= tau + (z + control_margin_z) sigma_comb, and at most max_failed_fraction of its
    runs may fail, else the study is inconclusive. Verdict pass when every test passes and every control is rejected,
    inconclusive when a power, run-count or control condition fails, fail otherwise."""
    check_prereg(prereg)
    a, beta, n_req = prereg["family_alpha"], prereg["beta"], prereg["items"]
    confs = list(prereg["configurations"])
    m = len(confs)
    z = NormalDist().inv_cdf(1 - a / (2 * m))
    z_beta = NormalDist().inv_cdf(1 - beta)
    reasons, ok, rows = [], True, []
    taus = {}
    for name, c, is_test in sorted(names(prereg), key=lambda t: not t[2]):
        runs, failed = merged.get(f"{name}_runs", 0), merged.get(f"{name}_failed", 0)
        n, mean, sd = _moments(merged, name)
        _, pull_mean, pull_sd = _moments(merged, name, "pull")
        if runs != n_req or n + failed != runs:
            reasons.append(f"{name}: {runs} runs ({n} converged, {failed} failed), {n_req} preregistered")
        sig_c = sd / math.sqrt(n) if n else float("nan")
        if is_test:
            taus[c] = prereg["tau_relative"] * sd
        tau = taus.get(c, float("nan"))
        within = bool(abs(mean) <= tau + z * sig_c)
        row = {"test": name, "configuration": c, "control": not is_test, "runs": runs, "failed": failed, "n": n,
               "mean_error": mean, "sd": sd, "sigma_comb": sig_c, "tau_approx": tau, "z": z,
               "bound": tau + z * sig_c, "within_bound": within, "pull_mean": pull_mean, "pull_sd": pull_sd,
               "wald_coverage": merged.get(f"{name}_covered", 0) / n if n else float("nan")}
        too_many_failed = failed > prereg["max_failed_fraction"] * runs
        if is_test:
            powered = bool((z + z_beta) * sig_c <= tau)
            row["power_condition"] = powered
            if not powered:
                reasons.append(f"{name}: power condition fails")
            row["pass"] = bool(within and not too_many_failed)
            ok &= row["pass"]
        else:
            req = tau + (z + prereg["control_margin_z"]) * sig_c
            row["control_requirement"] = req
            if not abs(mean) >= req:
                reasons.append(f"{name}: the control's error {abs(mean):.4g} is below its requirement {req:.4g}")
            if too_many_failed:
                reasons.append(f"{name}: {failed} failed control runs")
            row["rejected"] = not within
            ok &= row["rejected"]
        rows.append(row)
    return {"study": prereg["study"], "m": m, "z": z, "rows": rows, "inconclusive_reasons": reasons,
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
