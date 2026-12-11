"""MOD-2 study template_coverage: coverage of mu_hat +- sigma_mu (Hessian, 68.27%) from fits of template sets built by
skills/hep-statistics/scripts/syst_templates.py (task spec Part B section 6.4 MOD-2; coverage part of the section 7.1
test set). Development record (source repository only).

Model A (two eras, built by the tool's decorrelate from the preregistered input) and model B (one channel) are the
truths. Every item is one toy i, generated in the conditional-fluctuated-aux ensemble at the truth (mu_true, theta = 0):
Poisson counts at the expected yields, auxiliary data redrawn from N(0, C) with C the constraint correlation of the
model. Model A uses the python-random stream toy_ensemble.toy_seed(seed_a, i), model B toy_seed(seed_b, i). Tests:
  declared  model A fitted with the declared scheme (jes partial rho, lumi uncorrelated, tiny correlated);
  pruned    the set adopted by the tool's prune (decision on the Asimov data set at mu = 1, impact threshold 0.05)
            fitted on the same toys as declared (generated from the full model);
  smoothed  model B fitted with the jes templates smoothed by the tool's smooth (poly, degree 1) from the noisy MC
            templates of the preregistration; toys from the truth templates;
  raw       model B fitted with the noisy MC templates unsmoothed (the comparison without smoothing).
mu is bounded below by the preregistered poi_lower (-3: interior fits; mu s + b stays positive since b >= 5 s in every
bin). A fit that is not ok (not converged, no positive-definite Hessian, mu_hat on the bound, or an expected yield
<= 0 at an evaluated point) counts as failed and as not covered.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import copy
import importlib.util
import json
import math
import os
import random
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats._linalg import cholesky  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

TESTS = ("declared", "pruned", "smoothed", "raw")


def _tool():
    spec = importlib.util.spec_from_file_location("syst_templates_study",
                                                  PLUGIN / "skills" / "hep-statistics" / "scripts" / "syst_templates.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T = _tool()


def build(prereg: dict) -> dict:
    """The template sets of the study (deterministic: no random numbers)."""
    a_doc = prereg["model_a"]
    schemes = {s["name"]: s["era_correlation"] for s in a_doc["systematics"]}
    declared = T.build_eras(a_doc, schemes)
    run = T.Run("prune")
    pr = T.prune(run, copy.deepcopy(declared), prereg["prune_impact_threshold"], "asimov")
    b = prereg["model_b"]
    truth_b = {"bins": b["bins"], "nuisances": b["truth_nuisances"]}
    raw_b = {"bins": b["bins"], "nuisances": b["mc_nuisances"]}
    run_s = T.Run("smooth")
    sm = T.smooth(run_s, copy.deepcopy(raw_b), [b["smoothed_nuisance"]], "poly", b["smoothing_degree"], 1.0)
    return {"declared": declared, "pruned": pr["shape_input"], "pruned_names": pr["pruned"],
            "smoothed": sm["shape_input"], "smoothing_adopted": sm["nuisances"][0]["adopted"],
            "raw": raw_b, "truth_b": truth_b}


class Truth:
    """Expected counts at (mu_true, theta = 0) and the constraint correlation of a template set."""

    def __init__(self, doc: dict, mu: float) -> None:
        ts = T.TemplateSet(T._clean(doc))
        self.names = ts.names
        self.mean = ts.model.expected(mu, [0.0] * ts.k)
        corr = doc.get("correlation") or [[1.0 if i == j else 0.0 for j in range(ts.k)] for i in range(ts.k)]
        self.chol = cholesky(corr, "constraint correlation")[0]

    def draw(self, rng: random.Random) -> tuple[list, dict]:
        counts = [float(ll._ppf(rng.random(), m)) for m in self.mean]
        z = [rng.gauss(0.0, 1.0) for _ in self.names]
        aux = [sum(self.chol[i][j] * z[j] for j in range(i + 1)) for i in range(len(self.names))]
        return counts, dict(zip(self.names, aux))


def fit_covers(doc: dict, counts: list, aux_by_name: dict, mu_true: float, poi_lower: float) -> bool | None:
    """True or False when the fit is ok (mu_true inside mu_hat +- sigma_mu), None when it is not."""
    ts = T.TemplateSet(T._clean(doc))
    aux = [aux_by_name[n] for n in ts.names] + ([1.0] * ts.nb if ts.model.mc_rel else [])
    guard = T.Guard(ts, None)
    r = T.fit_set(ts, counts, aux, guard, poi_lower)
    if not r["ok"] or r["sigma_mu"] is None or guard.non_positive:
        return None
    return abs(r["mu_hat"] - mu_true) <= r["sigma_mu"]


def run(prereg: dict, start: int, stop: int) -> dict:
    out = {"toys": 0, "setup_mismatch": 0, **{f"{t}_covered": 0 for t in TESTS},
           **{f"{t}_failed": 0 for t in TESTS}}
    sets = build(prereg)
    if sets["pruned_names"] != prereg["pruned_expected"] or sets["smoothing_adopted"] != "smoothed":
        out["toys"] = stop - start
        out["setup_mismatch"] = stop - start
        for t in TESTS:
            out[f"{t}_failed"] = stop - start
        return out
    mu = prereg["mu_true"]
    truth_a, truth_b = Truth(sets["declared"], mu), Truth(sets["truth_b"], mu)
    for i in range(start, stop):
        out["toys"] += 1
        counts_a, aux_a = truth_a.draw(random.Random(toy_seed(prereg["seed_a"], i)))
        counts_b, aux_b = truth_b.draw(random.Random(toy_seed(prereg["seed_b"], i)))
        for t, doc, counts, aux in (("declared", sets["declared"], counts_a, aux_a),
                                    ("pruned", sets["pruned"], counts_a, aux_a),
                                    ("smoothed", sets["smoothed"], counts_b, aux_b),
                                    ("raw", sets["raw"], counts_b, aux_b)):
            try:
                res = fit_covers(doc, counts, aux, mu, prereg["poi_lower"])
            except (T.TemplateError, ValueError, ArithmeticError):
                res = None
            if res is None:
                out[f"{t}_failed"] += 1
            else:
                out[f"{t}_covered"] += int(res)
    return out


def counts_of(doc) -> dict:
    counts = doc.get("merged") if isinstance(doc, dict) and isinstance(doc.get("merged"), dict) else doc
    keys = {"toys", "setup_mismatch", *(f"{t}_covered" for t in TESTS), *(f"{t}_failed" for t in TESTS)}
    if not isinstance(counts, dict) or not keys <= set(counts):
        raise ValueError(f"no study counts {sorted(keys)} in the merged file")
    return counts


def verdict(prereg: dict, merged: dict) -> dict:
    """Section 7.1 coverage rule (CMB-2 pattern): per test the coverage point estimate (failed toys not covered) is
    >= C - delta, delta = min(0.03, 0.3 (1 - C)); inconclusive when the toy count differs from the preregistered one,
    any setup mismatch occurred, or more than max_failed_fraction of a test's toys failed."""
    n_req, c_nom = prereg["items"], prereg["cl"]
    delta = min(0.03, 0.3 * (1.0 - c_nom))
    n = merged.get("toys", 0)
    inconclusive = n != n_req or merged.get("setup_mismatch", 0) > 0
    rows, ok = [], True
    for t in TESTS:
        k, f = merged.get(f"{t}_covered", 0), merged.get(f"{t}_failed", 0)
        cov = k / n if n else float("nan")
        inconclusive |= f > prereg["max_failed_fraction"] * n
        row = {"test": t, "toys": n, "failed": f, "covered": k, "coverage": cov, "nominal": c_nom, "delta": delta,
               "binomial_error": math.sqrt(cov * (1 - cov) / n) if n else float("nan"), "pass": cov >= c_nom - delta}
        ok &= row["pass"]
        rows.append(row)
    m = len(TESTS)
    return {"study": prereg["study"], "m": m, "z": NormalDist().inv_cdf(1 - prereg["family_alpha"] / m), "rows": rows,
            "verdict": "inconclusive" if inconclusive else ("pass" if ok else "fail")}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    args = parser.parse_args(argv)
    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    if args.command == "run":
        if not 0 <= args.start < args.stop <= prereg["items"]:
            print(f"range [{args.start}, {args.stop}) outside the {prereg['items']} items", file=sys.stderr)
            return 2
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    doc = json.loads(Path(args.merged).read_text(encoding="utf-8"))
    try:
        merged = counts_of(doc)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    res = verdict(prereg, merged)
    if isinstance(doc.get("status"), str):
        res["merge_status"] = doc["status"]
        if doc["status"] != "complete":
            res["verdict"] = "inconclusive"
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
