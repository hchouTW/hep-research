"""R2 study independent_seeds: coverage of the existing tools and of toy_ensemble.run_model on the same model agrees
with independent seeds (task spec Part B section 4 R2 acceptance, the R1 agreement rule). Development record (source
repository only).

For each preregistered comparison: old = the existing tool's own toy path (its generator and evaluator, its seeds),
new = toy_ensemble.run_model on the model-spec/1 adapter of the same model with the same procedure; the two use
distinct seeds. Comparisons (the prereg lists them):
  counting-on-off           examples/stats-benchmarks/coverage-grid/run.py: toy_ensemble.run with counting_draw and
                            asymptotic_profile_limit (profile_coverage's construction), plug-in, at its eight points;
  likelihood-limits-shape   toy_ensemble.run with shape_toy_generator and shape_q_evaluator, q-tilde_1 <= z_0.95^2
                            counted as covering, in each of the four ensembles;
  modulation-series         modulation_series_fit.run_closure (toys first .. first + n, the tool's own seeds) on a
                            four-period synthetic configuration, covering = converged and |x - truth| <= sigma;
  template-fit              template_fit.bb_toys (sequential stream, one seed per chunk), Barlow-Beeston pulls,
                            covering = |pull| <= 1 among the toys with a pull (as bb_toys reports coverage_1sigma).

  run --prereg P --start A --stop B --out F   toys A <= i < B of every comparison (A and B on the chunk grid, run
                                              chunk by chunk);
                                              additive counts only, the full key set in every chunk
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
Thread pools are pinned to one before NumPy loads (one CPU per job). All inputs SYNTHETIC.

Post-study note (2026-12-07, added after the verdict; the rule was applied as preregistered): the agreement bound uses
the binomial sigma of the observed coverages, which is 0 at a coverage of exactly 0 or 1, so the rule is undefined
there in substance: c01 and c02 covered in every toy on both sides and "agree" only by exact equality (bound 0).
Future studies should use a boundary-safe sigma (Wilson, or the worst case p(1 - p) <= 1/4 at the planned N) or leave
out points that cover in every toy by construction, such as c01.
"""
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_v] = "1"

import argparse  # noqa: E402
import copy  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402
from statistics import NormalDist  # noqa: E402

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-measurement" / "scripts"))
sys.path.insert(0, str(PLUGIN / "examples" / "stats-benchmarks" / "coverage-grid"))

from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import model_adapters  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from core.stats import template_fit as tf  # noqa: E402
from core.stats import toy_ensemble as te  # noqa: E402

IMPLS = ("old", "new")
WHATS = ("n", "k", "failed")
Q_95 = NormalDist().inv_cdf(0.95) ** 2


def key(cmp_id: str, impl: str, what: str) -> str:
    return f"{cmp_id}|{impl}|{what}"


def all_keys(prereg: dict) -> list:
    return [key(c["id"], impl, w) for c in prereg["comparisons"] for impl in IMPLS for w in WHATS]


def seeds(prereg: dict, index: int) -> dict:
    return {"old": prereg["seed"] + 100 * (index + 1), "new": prereg["seed"] + 100 * (index + 1) + 50}


def spec_for(kind: str, seed: int, n_toys: int, chunk: int, start: int, stop: int) -> te.EnsembleSpec:
    """The task of the study's chunk grid that holds toys [start, stop)."""
    if n_toys % chunk or start % chunk or stop - start != chunk:
        raise SystemExit(f"[{start}, {stop}) is not a chunk of the grid (chunk {chunk}, n_toys {n_toys})")
    spec = te.EnsembleSpec(kind, seed, n_toys, task_id=start // chunk, n_tasks=n_toys // chunk)
    if spec.indices != range(start, stop):
        raise SystemExit("partition mismatch")
    return spec


def counts_of(res: dict, covered) -> dict:
    ok = [v for _, o, v in res["rows"] if o == "ok"]
    return {"n": res["generated"], "k": sum(1 for v in ok if covered(v)), "failed": res["generated"] - len(ok)}


# ------------------------------------------------------------------------------------------------- the models
def counting(c: dict, sd: dict, prereg: dict, start: int, stop: int) -> dict:
    import run as grid
    s, b, sig = c["point"]
    out = {}
    old_spec = spec_for("plug-in", sd["old"], prereg["n_toys"], prereg["chunk_size"], start, stop)
    res = te.run(old_spec, lambda rng, i: grid.counting_draw(rng, s, b, sig),
                 lambda d, i: grid.asymptotic_profile_limit(d[0], d[1], sig))
    out["old"] = counts_of(res, lambda ul: ul >= s)
    model = ms.from_document(c["doc"], dataset={"observed": [0], "aux": [b]})
    new_spec = spec_for("plug-in", sd["new"], prereg["n_toys"], prereg["chunk_size"], start, stop)
    res = te.run_model(new_spec, model, [s, b], lambda toy, i: grid.asymptotic_profile_limit(toy.main, toy.aux[0], sig))
    out["new"] = counts_of(res, lambda ul: ul >= s)
    return out


def shape(c: dict, sd: dict, prereg: dict, start: int, stop: int) -> dict:
    kind, mu = c["ensemble"], c["mu"]
    tool = ll._ShapeModel(*ll._load_shape(c["shape_input"]))
    old_spec = spec_for(kind, sd["old"], prereg["n_toys"], prereg["chunk_size"], start, stop)
    res = te.run(old_spec, ll.shape_toy_generator(tool, tool.aux_obs(), mu, kind, [0.0] * tool.k if kind == "plug-in" else None),
                 ll.shape_q_evaluator(tool, mu))
    out = {"old": counts_of(res, lambda q: q <= Q_95)}
    model = model_adapters.shape_spec(c["shape_input"])
    ev = ll.shape_q_evaluator(model._binding.notes["model"], mu)
    new_spec = spec_for(kind, sd["new"], prereg["n_toys"], prereg["chunk_size"], start, stop)
    res = te.run_model(new_spec, model, [mu] + [0.0] * (len(model.names) - 1),
                       lambda toy, i: ev((list(toy.main), list(toy.aux)), i))
    out["new"] = counts_of(res, lambda q: q <= Q_95)
    return out


def _closure_config(c: dict) -> dict:
    """The synthetic closure configuration: a per-period proton record over n_periods Bartels rotations whose values
    are the model's prediction at the truth (as tests/skills/hep_statistics/test_modulation_series_fit.py builds)."""
    import modulation_series_fit as tool
    edges, knots = c["edges"], c["knots_gv"]
    nb = len(edges) - 1

    def ln_flux(r):
        return math.log(1e4) - 2.8 * math.log(r) + 1.5 * math.log(r * r / (r * r + 1.0))
    truth = {f"lis_p_knot_{k}": ln_flux(r) for k, r in enumerate(knots)}
    periods = [{"period": f"br{c['first_rotation'] + k}", "bartels_rotation": c["first_rotation"] + k, "data": {
        "edges": edges, "values": [1.0] * nb, "unit": "m^-2 sr^-1 s^-1 GV^-1", "uncertainties": [
            {"name": "statistical", "kind": "statistical", "values": [0.004] * nb, "ams02:time_class": "statistical (per period)"},
            {"name": "time_dependent", "kind": "systematic", "values": [0.006] * nb, "ams02:time_class": "time-dependent"},
            {"name": "time_independent", "kind": "systematic", "values": [0.01] * nb, "ams02:time_class": "time-independent"}]}}
        for k in range(c["n_periods"])]
    rec = {"status": ["synthetic"], "extension": {
        "dataset_id": "study:proton-series", "ams02:periods": periods,
        "observable": {"quantity": "differential-flux", "species": [{"name": "proton"}],
                       "variables": [{"name": "rigidity", "unit": "GV", "edges": edges}]}}}
    cfg = {"status": "synthetic", "lis": {"source": "spline", "species": {"p": {"z": 1, "a": 1, "knots_gv": knots}}},
           "series": [{"name": "p", "measurement": rec, "species": "p", "range": [edges[0], edges[-1]]}],
           "covariance": {"lengths": c["lengths"], "scale": 1.0, "tau_corr_days": [c["tau_corr_days"]]},
           "modulation": {"model": "force-field", "bounds": {"phi_gv": [0.05, 2.0]}},
           "fixed": {n: truth[n] for n in c["fixed_knots"]}}
    model = tool.SeriesModel(copy.deepcopy(cfg), PLUGIN)
    params = dict(truth)
    params.update({f"phi_{lab}_gv": 0.5 + 0.2 * math.sin(0.3 * (model.rotation[lab] - c["first_rotation"]))
                   for lab in model.grid})
    params.update({n: 0.0 for n in model.nuisance_names})
    lis_p, glob, V, _ = model.unpack(params)
    mean = model.base_mean(model.series[0], model.source.evaluate(lis_p), V, glob)
    for row, mu in zip(periods, mean):
        row["data"]["values"] = mu.tolist()
        for u, frac in zip(row["data"]["uncertainties"], (0.004, 0.006, 0.01)):
            u["values"] = (frac * mu).tolist()
    start = {n: v + c["start_offset"] for n, v in truth.items()}
    start["phi_gv"] = c["start_phi_gv"]
    cfg["closure"] = {"truth": {k: v for k, v in params.items() if k not in model.nuisance_names},
                      "tau_corr_days": c["tau_corr_days"], "n": 1, "first": 0, "seed": 0, "start": start}
    return cfg


def modulation(c: dict, sd: dict, prereg: dict, start: int, stop: int) -> dict:
    import modulation_series_fit as tool
    cfg = _closure_config(c)
    hi = min(stop, prereg["n_toys"])
    cfg_old = copy.deepcopy(cfg)
    cfg_old["closure"].update(n=hi - start, first=start, seed=sd["old"])
    ref = tool.run_closure(cfg_old, PLUGIN)["closure"]
    k = ref["parameters"].index(c["parameter"])
    tr = ref["truth"][c["parameter"]]

    def covered(row):
        return bool(row.get("converged")) and row.get("sigma") is not None and abs(row["x"][k] - tr) <= row["sigma"][k]
    rows = ref["toys"]
    out = {"old": {"n": len(rows), "k": sum(covered(r) for r in rows), "failed": sum(not r.get("converged") for r in rows)}}
    model = tool.closure_model_spec(copy.deepcopy(cfg), PLUGIN)
    stp = model._binding.notes["closure"]
    theta = [stp["truth"][n] for n in model.names]
    spec = spec_for("unconditional-prior", sd["new"], prereg["n_toys"], prereg["chunk_size"], start, stop)

    def ev(toy, i):
        row = tool.closure_fit(stp["model"], stp["tau"], toy.main, stp["weights"], stp["start"])
        if not row.get("converged"):
            raise te.ToyFailure("fit_failed")
        return row
    res = te.run_model(spec, model, theta, ev)
    out["new"] = counts_of(res, covered)
    return out


def _template_doc(c: dict) -> tuple:
    names = list(c["templates"])
    mc = {k: float(sum(v)) for k, v in c["templates"].items()}
    doc = {"poi": names[0], "channels": [{"name": "c", "role": "signal-region", "observed": c["data"]}],
           "samples": [{"name": k, "channel": "c", "yields": [v / mc[k] for v in c["templates"][k]],
                        "modifiers": [{"type": "poi" if j == 0 else "free-normalization", "parameter": k}]}
                       for j, k in enumerate(names)],
           "constraints": [],
           "nll": {"family": "binned-poisson-bb", "implementation": {"kind": "adapter", "ref": "template-fit"},
                   "constants": "theta-free-dropped"}}
    return doc, {"mc_counts": [float(v) for k in names for v in c["templates"][k]]}, names


def template(c: dict, sd: dict, prereg: dict, start: int, stop: int) -> dict:
    names = list(c["templates"])
    j = names.index(c["template"])
    tdoc = {"data": c["data"], "templates": c["templates"], "true_yields": c["true_yields"]}
    old = tf.bb_toys(tdoc, stop - start, te.toy_seed(sd["old"], start))   # one sequential stream per chunk
    used = old["toys_used"]
    row = old["fits"]["barlow_beeston"][c["template"]]
    n_pull = used * (1.0 - row["fraction_without_error"])
    k_cov = (row["coverage_1sigma"] or 0.0) * round(n_pull)
    if abs(n_pull - round(n_pull)) > 1e-6 or abs(k_cov - round(k_cov)) > 1e-6:
        raise SystemExit("bb_toys counts are not integers")
    out = {"old": {"n": round(n_pull), "k": round(k_cov), "failed": stop - start - round(n_pull)}}
    doc, blocks, _ = _template_doc(c)
    model = ms.from_document(doc, dataset=blocks)
    y = [float(c["true_yields"][n]) for n in names]
    nb = len(c["data"])
    mc = [float(sum(c["templates"][n])) for n in names]
    spec = spec_for("plug-in", sd["new"], prereg["n_toys"], prereg["chunk_size"], start, stop)

    def ev(toy, i):   # bb_toys' procedure on one toy: naive fit, then the Barlow-Beeston fit from it
        flat = toy.main["mc_counts"]
        mt = [[int(v) for v in flat[q * nb:(q + 1) * nb]] for q in range(len(names))]
        dt = [int(v) for v in toy.main["observed"]]
        if any(sum(r) == 0 for r in mt) or sum(dt) == 0:
            raise te.ToyFailure("empty_data")
        yn, _, _, _ = tf._fit_yields_full(dt, mt, mc, "naive")
        yb, cb, _, db = tf._fit_bb(dt, mt, mc, yn)
        if db["outcome"] in tf.FAILED_OUTCOMES:
            raise te.ToyFailure("fit_failed")
        if cb is None or cb[j][j] <= 0:
            raise te.ToyFailure("fit_failed")   # no Hessian error: no pull (bb_toys leaves it out of the coverage)
        return (yb[j] - y[j]) / math.sqrt(cb[j][j])
    res = te.run_model(spec, model, y, ev)
    cnt = counts_of(res, lambda pull: abs(pull) <= 1.0)
    out["new"] = {"n": cnt["n"] - cnt["failed"], "k": cnt["k"], "failed": cnt["failed"]}
    return out


RUNNERS = {"counting-on-off": counting, "likelihood-limits-shape": shape, "modulation-series": modulation,
           "template-fit": template}


def run(prereg: dict, start: int, stop: int) -> dict:
    """Counts of toys [start, stop), chunk by chunk of the preregistered grid (so any split into chunk-aligned ranges
    sums to the same counts)."""
    counts = dict.fromkeys(all_keys(prereg), 0)
    chunk = prereg["chunk_size"]
    hi = min(stop, prereg["n_toys"])
    if start >= hi:
        return counts
    if start % chunk or (hi - start) % chunk:
        raise SystemExit(f"[{start}, {stop}) is not aligned to the chunk grid ({chunk})")
    for lo in range(start, hi, chunk):
        for idx, c in enumerate(prereg["comparisons"]):
            got = RUNNERS[c["model"]](c, seeds(prereg, idx), prereg, lo, lo + chunk)
            for impl in IMPLS:
                for w in WHATS:
                    counts[key(c["id"], impl, w)] += int(got[impl][w])
    return counts


def verdict(prereg: dict, merged: dict) -> dict:
    counts = merged["merged"] if isinstance(merged.get("merged"), dict) else merged
    m, alpha, beta, tol = prereg["m"], prereg["alpha"], prereg["beta"], prereg["tolerance"]
    nd = NormalDist()
    z, zb = nd.inv_cdf(1.0 - alpha / (2 * m)), nd.inv_cdf(1.0 - beta)
    rows, agree_all, powered_all, complete = [], True, True, True
    for c in prereg["comparisons"]:
        est = {}
        for impl in IMPLS:
            n, k, f = (counts.get(key(c["id"], impl, w), 0) for w in WHATS)
            generated = n + f if c["denominator"] == "toys-with-a-pull" else n
            complete &= generated == prereg["n_toys"]
            cov = k / n if n else float("nan")
            est[impl] = {"n": n, "k": k, "failed": f, "coverage": cov,
                         "variance": cov * (1.0 - cov) / n if n else float("inf")}
        sig = math.sqrt(est["old"]["variance"] + est["new"]["variance"])
        delta = est["new"]["coverage"] - est["old"]["coverage"]
        agree = abs(delta) <= z * sig
        powered = (z + zb) * sig <= tol
        agree_all &= agree
        powered_all &= powered
        rows.append({"id": c["id"], "model": c["model"], "label": c["label"], "old": est["old"], "new": est["new"],
                     "delta": delta, "sigma_comb": sig, "bound": z * sig, "agree": agree,
                     "power_check": (z + zb) * sig, "powered": powered})
    status = ("inconclusive" if not complete else "fail" if not agree_all
              else "pass" if powered_all else "insufficient-power")
    return {"study": prereg["study"], "m": m, "alpha": alpha, "z": z, "z_beta": zb, "tolerance": tol,
            "verdict": status, "complete": complete, "comparisons": rows}


def main(argv=None) -> int:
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
    if a.cmd == "run":
        if not 0 <= a.start < a.stop:
            print(json.dumps({"status": "rejected", "error": "need 0 <= start < stop"}))
            return 2
        Path(a.out).write_text(json.dumps(run(prereg, a.start, a.stop), sort_keys=True) + "\n", encoding="utf-8")
        return 0
    res = verdict(prereg, json.loads(Path(a.merged).read_text(encoding="utf-8")))
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
