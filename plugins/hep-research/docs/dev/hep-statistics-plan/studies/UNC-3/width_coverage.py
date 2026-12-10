"""UNC-3 study width_coverage: coverage of the POI widths reported by
skills/hep-statistics/scripts/uncertainty_breakdown.py breakdown (task spec Part B section 6.5 UNC-3, coverage part of
the section 7.1 test set). Development record (source repository only).

Every item is one toy i: data from the card's builtin generator, kind conditional-fluctuated-aux at theta_true (the
card's observed counts are the expected counts at theta_true and its auxiliary data nominal, so the conditional
generation point is theta_true), stream model.rng seeded toy_ensemble.toy_seed(seed, i). On each toy the tool's
breakdown runs end to end as a library call (Hessian widths, --stat-definition stat-only-fit with the nuisances fixed
at their true values) and two intervals are tested:
  total        mu_hat +- sigma_total covers mu_true;
  statistical  mu_hat_stat_only +- sigma_stat covers mu_true (the statistics-only fit with nuisances at the truth).
A toy whose run is not ok (status failed or refused, a width not computed, or the statistics-only fit stopped on a
bound that was interior in the global fit: no width, refits-interior) counts as failed and as not covered.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node); M is
                                              batch_campaign's merged file {"status", "merged": {counts}, ...} or
                                              the counts themselves; anything else is rejected (exit 2)
All inputs SYNTHETIC.
"""
import argparse
import copy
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

import uncertainty_breakdown as ub  # noqa: E402
from core.stats import applicability as ap  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from core.stats.toy_ensemble import rng_factory_for, toy_seed  # noqa: E402

TESTS = ("total", "statistical")


def evaluate(prereg: dict, model) -> dict:
    """{test: covered (bool)} or None when the run is not ok."""
    eng = ub.Engine(model)
    prefit = ub.prefit_from_card(model)
    for name, centre in prereg["truth_centres"].items():
        prefit[name] = dict(prefit.get(name) or {"sigma": None, "form": "unconstrained"}, centre=centre)
    ctx = ub._ctx("breakdown", ap.read_options(None, ub.BreakdownError))
    out = ctx.finish(ub.breakdown(eng, prefit, prereg["groups"], "hessian", "stat-only-fit", [], ctx))
    total = (out.get("total") or {}).get("symmetric")
    stat = ((out.get("statistical") or {}).get("width") or {}).get("symmetric")
    mu_stat = (out.get("statistical") or {}).get("poi_hat_stat_only")
    if out.get("status") not in ("ok",) or None in (total, stat, mu_stat):
        return None
    mu_true, mu_hat = prereg["mu_true"], out["best_fit"]["poi_hat"]
    return {"total": abs(mu_hat - mu_true) <= total, "statistical": abs(mu_stat - mu_true) <= stat}


def run(prereg: dict, start: int, stop: int) -> dict:
    out = {"toys": 0, "failed": 0, **{f"{t}_covered": 0 for t in TESTS}}
    card = prereg["card"]
    gen_model = ms.from_document(copy.deepcopy(card))
    generate = gen_model.toy_generator(prereg["ensemble"], prereg["theta_true"])
    make_rng = rng_factory_for(gen_model.rng)
    for i in range(start, stop):
        toy = generate(make_rng(toy_seed(prereg["seed"], i)), i)
        model = ms.from_document(copy.deepcopy(card), dataset={"observed": list(toy.main), "aux": list(toy.aux)})
        out["toys"] += 1
        try:
            res = evaluate(prereg, model)
        except (ub.BreakdownError, ms.ModelSpecError, ms.ModelEvaluationError):
            res = None
        if res is None:
            out["failed"] += 1
            continue
        for t in TESTS:
            out[f"{t}_covered"] += int(res[t])
    return out


def counts_of(doc) -> dict:
    """The additive counts of a merged file: batch_campaign merge writes them under "merged" (with "status",
    "problems", ...); a bare counts object is accepted too. Raises ValueError when the counts are missing."""
    counts = doc.get("merged") if isinstance(doc, dict) and isinstance(doc.get("merged"), dict) else doc
    keys = {"toys", "failed", *(f"{t}_covered" for t in TESTS)}
    if not isinstance(counts, dict) or not keys <= set(counts):
        raise ValueError(f"no study counts {sorted(keys)} in the merged file")
    return counts


def verdict(prereg: dict, merged: dict) -> dict:
    """Section 7.1 coverage rule (CMB-2 pattern): per test the coverage point estimate is >= C - delta,
    delta = min(0.03, 0.3 (1 - C)); failed toys count as not covered; inconclusive when the toy count differs from the
    preregistered one or more than max_failed_fraction of the toys failed."""
    n_req, c_nom = prereg["items"], prereg["cl"]
    delta = min(0.03, 0.3 * (1.0 - c_nom))
    n, f = merged.get("toys", 0), merged.get("failed", 0)
    inconclusive = n != n_req or f > prereg["max_failed_fraction"] * n
    rows, ok = [], True
    for t in TESTS:
        k = merged.get(f"{t}_covered", 0)
        cov = k / n if n else float("nan")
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
    if isinstance(doc.get("status"), str):          # batch_campaign merge status: anything but complete is partial
        res["merge_status"] = doc["status"]
        if doc["status"] != "complete":
            res["verdict"] = "inconclusive"
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
