#!/usr/bin/env python3
"""Two-sample and k-sample tests of unbinned, weighted, multivariate events (energy, MMD, kNN, Anderson-Darling,
Kolmogorov-Smirnov) with resampling-calibrated p-values, and one-sample goodness of fit of a 1D sample against a
declared family (hep-statistics TST-1).

Purpose: decide whether two or more samples (eras, data halves, data and weighted simulation, control and signal
regions) come from the same distribution without binning, or whether one sample follows a declared family. The
statistics and null distributions are those of core/stats/distribution_tests.py; the domain-shift report of hep-ml
(domain_shift_report.py: per-feature distances, classifier test) stays the tool for simulation-versus-data shift.

Subcommands (each is an operation of contracts/tool_contracts/two_sample.json):
  permutation               k-sample test, labels permuted with the (x, w) pairs: exact when the (x, w) pairs of all
                            samples are exchangeable under the null. Weighted samples whose weights are not constant
                            within each sample need the declaration joint-exchangeable (the same weighting of the same
                            kind of events in every sample); otherwise the run routes to bootstrap
                            (weight-exchangeability).
  bootstrap                 k-sample test under the null of equal weighted distributions: each sample's (x, w) pairs
                            are resampled within the sample and the statistic is evaluated on the centered masses (it
                            keeps each sample's weight distribution, for example data versus weighted simulation);
                            asymptotic. Not for knn (refused).
  gof-reference             1D Kolmogorov-Smirnov test against a family with parameters fixed independently of the
                            sample: the exact Kolmogorov distribution (scipy.stats.kstwo). Parameters fitted to the
                            same sample route to gof-parametric-bootstrap (the Lilliefors problem: the Kolmogorov and
                            Anderson-Darling distributions do not apply), and so does --statistic ad.
  gof-parametric-bootstrap  1D KS or AD test against a family by the parametric bootstrap, refitting the parameters in
                            every replicate when they were fitted to the sample.
Every p-value from resampling is (1 + #{T_b >= T_obs}) / (B + 1), never k/B.
Statistics (--statistic): energy (Euclidean energy distance), mmd (Gaussian-kernel MMD^2; --bandwidth median, the
label-free median heuristic of the pooled sample, or a number fixed in advance), knn (Schilling's same-label nearest
neighbour fraction, --neighbours, default 5), ad and ks (one coordinate only). --scale pooled-std (default) divides each
coordinate by its pooled standard deviation (label-free, so permutation invariant); none keeps the units.
Negative weights are rejected (non-negative-weights); there is no signed-weight mode.

Input JSON (--input), two-sample operations: {"samples": [{"id": "data", "events": [x, ...] or [[x1, .., xd], ...],
  "weights": [w, ...] (optional)}, ...]} with k >= 2 samples.
Goodness of fit: {"sample": [x, ...], "family": "gaussian" | "exponential" | "uniform",
  "parameters": {"mu", "sigma"} | {"rate"} | {"low", "high"} (omit to fit gaussian or exponential by maximum
  likelihood), "parameters_source": "external" | "fitted-to-this-sample" (required with parameters)}.
Output JSON: status, label, operation, method_switched_from (after a route), statistic, statistic_observed,
p_value, resamples, exceedances, p_value_rule, smallest_reportable_p, seed, samples [{id, n, n_eff, weighted}],
scale, bandwidth and bandwidth_rule (mmd), neighbours and events_with_tied_kth_neighbour (knn: the events whose k-th
neighbour distance is tied, which share their remaining places; 0 without ties), distinct_values (ad, ks),
assumption_ledger, warnings. The applicability conditions are declared in the tool contract (through
core/stats/applicability_table.json); --applicability FILE
gives overrides and declarations (skills/hep-statistics/references/applicability.md).
Usage:
  python3 two_sample.py permutation --input two.json --statistic energy --resamples 999 --seed 1
  python3 two_sample.py bootstrap --input data_vs_mc.json --statistic ks --resamples 999 --seed 1
  python3 two_sample.py gof-parametric-bootstrap --input sample.json --statistic ad --resamples 999 --seed 1
Exit codes: 0 ok; 1 refused (an applicability condition, for example knn with bootstrap); 2 rejected input;
3 incomplete (NumPy or SciPy missing, the applicability declaration missing).
Requires NumPy and SciPy (not needed for --help).
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import json
import math
import sys
from pathlib import Path

ENTRY = "skills/hep-statistics/scripts/two_sample.py"  # key of the declarations in the applicability table
LABEL = "[General method]"
OPERATIONS = ("permutation", "bootstrap", "gof-reference", "gof-parametric-bootstrap")
STATISTICS = ("energy", "mmd", "knn", "ad", "ks")
GOF_STATISTICS = ("ks", "ad")
FAMILIES = ("gaussian", "exponential", "uniform")
SOURCES = ("external", "fitted-to-this-sample")
DEFAULT_RESAMPLES = 999
MIN_RESAMPLES = 99
MAX_RESAMPLES = 100_000
MIN_BOOTSTRAP_N_EFF = 100.0  # smallest effective sample size of the centered bootstrap's validated range (o):
#                              below it only with the override, output labeled outside-validated-range (TST-1, A4 #5)
MAX_PAIRWISE = 5_000       # pooled events of the matrix statistics (energy, mmd, knn): validated runtime and memory
MAX_POOLED = 100_000       # pooled events of the 1D statistics and of a goodness-of-fit sample


class TwoSampleError(ValueError):
    """A rejected input (exit 2)."""


def _plugin_import(name: str):
    """core.stats.<name>, imported when first used (the plugin root is added to sys.path only if needed)."""
    import importlib
    try:
        return importlib.import_module(f"core.stats.{name}")
    except ImportError:
        root = str(Path(__file__).resolve().parents[3])
        if root not in sys.path:
            sys.path.insert(0, root)
        return importlib.import_module(f"core.stats.{name}")


def _no_duplicate_keys(pairs):
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise TwoSampleError(f"repeated key(s) in the input: {', '.join(dup)}")
    return dict(pairs)


def read_json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh, object_pairs_hook=_no_duplicate_keys)
    except OSError as exc:
        raise TwoSampleError(f"cannot read {path}: {exc}") from None
    except ValueError as exc:
        raise TwoSampleError(f"cannot parse {path}: {exc}") from None


def _number_list(v, name: str) -> bool:
    return isinstance(v, list) and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
                                       for x in v)


def load_samples(doc) -> dict:
    """{ids, events, weights} of a two-sample input; TwoSampleError when malformed."""
    if not isinstance(doc, dict) or set(doc) != {"samples"}:
        raise TwoSampleError('the input is {"samples": [{"id", "events", "weights"?}, ...]}')
    samples = doc["samples"]
    if not isinstance(samples, list) or len(samples) < 2:
        raise TwoSampleError("give at least two samples")
    ids, events, weights = [], [], []
    for s in samples:
        if not isinstance(s, dict) or set(s) - {"id", "events", "weights"} or not isinstance(s.get("id"), str) \
                or not s["id"]:
            raise TwoSampleError("every sample is {id (text), events, weights (optional)}")
        if s["id"] in ids:
            raise TwoSampleError(f"duplicate sample id {s['id']!r}")
        ev = s.get("events")
        if not isinstance(ev, list) or len(ev) < 2:
            raise TwoSampleError(f"sample {s['id']}: events must be a list of at least 2 events")
        if not (_number_list(ev, "events") or (all(_number_list(e, "event") and e for e in ev)
                                                and len({len(e) for e in ev}) == 1)):
            raise TwoSampleError(f"sample {s['id']}: events are finite numbers or equal-length lists of finite numbers")
        if "weights" in s and not (_number_list(s["weights"], "weights") and len(s["weights"]) == len(ev)):
            raise TwoSampleError(f"sample {s['id']}: weights must be {len(ev)} finite numbers")
        ids.append(s["id"])
        events.append(ev)
        weights.append(s.get("weights"))
    return {"ids": ids, "events": events, "weights": weights}


def load_gof(doc) -> dict:
    dt = _plugin_import("distribution_tests")
    if not isinstance(doc, dict) or set(doc) - {"sample", "family", "parameters", "parameters_source"}:
        raise TwoSampleError("the input is {sample, family, parameters (optional), parameters_source}")
    x = doc.get("sample")
    if not (_number_list(x, "sample") and len(x) >= 5):
        raise TwoSampleError("sample must be a list of at least 5 finite numbers")
    family = doc.get("family")
    if family not in FAMILIES:
        raise TwoSampleError(f"family must be one of {', '.join(FAMILIES)}")
    if len(set(x)) < 2:
        raise TwoSampleError("every value of the sample is the same")
    if "parameters" in doc:
        if doc.get("parameters_source") not in SOURCES:
            raise TwoSampleError("parameters_source is required with parameters: external (fixed independently of "
                                 "this sample) or fitted-to-this-sample; there is no default")
        try:
            params = dt.family_parameters(family, doc["parameters"])
        except dt.DistributionTestError as exc:
            raise TwoSampleError(str(exc)) from None
        source = doc["parameters_source"]
    else:
        if "parameters_source" in doc:
            raise TwoSampleError("parameters_source without parameters: omit both to fit the parameters")
        if family not in dt.FITTABLE:
            raise TwoSampleError(f"give the parameters of {family}: fitted uniform endpoints sit on the sample "
                                 "extremes")
        if family == "exponential" and min(x) < 0:
            raise TwoSampleError("an exponential sample has no negative values")
        params = {k: float(v) for k, v in dt.fit_family(family, x).items()}
        source = "fitted-to-this-sample"
    return {"sample": [float(v) for v in x], "family": family, "parameters": params, "parameters_source": source}


# ----------------------------------------------------------------------------- runs
class Run:
    """One CLI run: the options and one applicability context per operation it executes (a route adds one)."""

    def __init__(self, args, options: dict):
        self.args, self.options = args, options
        self.contexts: list = []
        self.used: set[str] = set()

    def context(self, op: str):
        ap = _plugin_import("applicability")
        decl = ap.load(ENTRY, op)
        own = {c["id"] for c in decl.get("conditions", [])}
        self.used |= own
        opts = dict(self.options, overrides=[o for o in self.options["overrides"] if o["condition"] in own])
        ctx = ap.Context(decl, opts, error=TwoSampleError)
        self.contexts.append(ctx)
        return ctx

    def declared(self, name: str) -> bool:
        return any(d["name"] == name for d in self.options["declarations"])

    def check_overrides(self) -> None:
        unknown = sorted({o["condition"] for o in self.options["overrides"]} - self.used)
        if unknown:
            raise TwoSampleError(f"override of {unknown}: no such applicability condition of the operations run")


def _resamples(v) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v < MIN_RESAMPLES:
        raise TwoSampleError(f"--resamples must be an integer >= {MIN_RESAMPLES}")
    if v > MAX_RESAMPLES:
        _plugin_import("_caps").refuse("resamples", v, MAX_RESAMPLES, TwoSampleError,
                                       f"--resamples must be at most {MAX_RESAMPLES}", "partitioning")
    return v


def _pooled(run: Run, doc: dict, ctx, unit_weights: bool = False):
    dt, caps = _plugin_import("distribution_tests"), _plugin_import("_caps")
    args = run.args
    weights = None if unit_weights else doc["weights"]
    try:
        pooled = dt.Pooled(doc["events"], weights, args.scale)
    except dt.DistributionTestError as exc:
        raise TwoSampleError(str(exc)) from None
    negative = pooled.negative_weights()
    ctx.check("non-negative-weights", negative == 0, evidence={"negative_weights": negative},
              message=f"{negative} negative weight(s): the tests need w >= 0 (no signed-weight mode is implemented); "
                      "resolve negative weights before testing (for example by reweighting to positive weights)")
    if any(t <= 0 for t in pooled.totals()):
        raise TwoSampleError("every sample needs a positive total weight")
    if args.statistic in dt.ONE_DIMENSIONAL:
        if pooled.n > MAX_POOLED:
            caps.exceed("pooled events", pooled.n, MAX_POOLED, TwoSampleError,
                        f"at most {MAX_POOLED} pooled events for {args.statistic}")
    elif pooled.n > MAX_PAIRWISE:
        caps.exceed("pairwise events", pooled.n, MAX_PAIRWISE, TwoSampleError,
                    f"at most {MAX_PAIRWISE} pooled events for {args.statistic} (an N x N matrix)")
    return pooled


def _statistic(run: Run, pooled):
    dt = _plugin_import("distribution_tests")
    args = run.args
    try:
        return dt.Statistic(args.statistic, pooled, bandwidth=args.bandwidth, neighbours=args.neighbours)
    except dt.DistributionTestError as exc:
        raise TwoSampleError(str(exc)) from None


def _sample_rows(doc, pooled):
    ne = pooled.n_eff()
    return [{"id": i, "n": n, "n_eff": e, "weighted": w}
            for i, n, e, w in zip(doc["ids"], pooled.sizes, ne, pooled.weighted)]


def _common(run: Run, ctx, b: int) -> None:
    ctx.check("reference-not-fitted", message="no sample is assumed to come from a model fitted or tuned to another "
                                              "of the samples; otherwise the p-value is conservative (calibrate with a "
                                              "parametric bootstrap that repeats the fit); declare reference-not-fitted")
    ctx.check("enough-resamples", b, message=f"{b} resamples: the Monte Carlo error of small p-values is large")


def op_permutation(run: Run, doc: dict) -> dict:
    import numpy as np
    dt = _plugin_import("distribution_tests")
    args = run.args
    ctx = run.context("permutation")
    seed, b = args.seed, _resamples(args.resamples)
    pooled = _pooled(run, doc, ctx)
    unweighted = not any(pooled.weighted)
    constant = pooled.constant_weights()
    joint = run.declared("joint-exchangeable")
    item = ctx.check("weight-exchangeability", unweighted or constant or joint,
                     evidence={"weighted": not unweighted, "constant_within_samples": constant,
                               "joint_exchangeable_declared": joint},
                     message="weighted samples with weights that vary within a sample: permuting the (x, w) pairs "
                             "tests equal joint (x, w) distributions, not equal weighted distributions; the run "
                             "switches to the centered bootstrap (declare joint-exchangeable when every sample is the "
                             "same kind of weighted events)")
    if item.get("action") == "method-switched":
        return _switch(run, "bootstrap", doc, "permutation")
    if constant and not unweighted:
        pooled = _pooled(run, doc, ctx, unit_weights=True)  # constant weights within each sample: the ECDFs are the
    ctx.check("exchangeable-under-null",                     # unweighted ones
              message="the events are assumed independent and, under the null, exchangeable between the samples "
                      "(the same distribution, not only the same mean); declare exchangeable-under-null")
    _common(run, ctx, b)
    stat = _statistic(run, pooled)
    res = dt.permutation_null(stat, b, np.random.default_rng(seed))
    return {"operation": "permutation", "statistic": args.statistic, "seed": seed,
            "samples": _sample_rows(doc, pooled), "scale": pooled.scale, **stat.info, **res,
            "null": "labels permuted with the (x, w) pairs" + (" (constant weights within each sample: unweighted)"
                                                             if constant and not unweighted else "")}


def op_bootstrap(run: Run, doc: dict) -> dict:
    import numpy as np
    dt = _plugin_import("distribution_tests")
    args = run.args
    ctx = run.context("bootstrap")
    seed, b = args.seed, _resamples(args.resamples)
    item = ctx.check("mass-statistic", args.statistic not in dt.LABEL_STATISTICS,
                     evidence={"statistic": args.statistic},
                     message="knn is a statistic of the labels: the centered bootstrap does not apply; use permutation "
                             "with exchangeable (x, w) pairs, or energy, mmd, ad, ks")
    if item.get("result") == "fail" and ctx.fired.get("mass-statistic") == "refuse":
        return {"operation": "bootstrap", "statistic": args.statistic, "p_value": None, "seed": seed}
    pooled = _pooled(run, doc, ctx)
    ctx.check("independent-events", message="within each sample the (x, w) pairs are assumed to be independent "
                                            "draws of one distribution; declare independent-events")
    n_eff = pooled.n_eff()
    ctx.check("validated-sample-size", min(n_eff), evidence={"min_n_eff": min(n_eff)},
              message=f"smallest effective sample size {min(n_eff):.4g}: the centered bootstrap is asymptotic and its "
                      "size was validated only above the threshold (two-sample.md)")
    if min(n_eff) < MIN_BOOTSTRAP_N_EFF:  # a lower bound: the cap is crossed from below
        _plugin_import("_caps").exceed("bootstrap smallest effective sample size", float(min(n_eff)),
                                       MIN_BOOTSTRAP_N_EFF, TwoSampleError,
                                       f"smallest effective sample size {min(n_eff):.4g} is below "
                                       f"{MIN_BOOTSTRAP_N_EFF:g}, where the centered bootstrap's size is validated")
    _common(run, ctx, b)
    stat = _statistic(run, pooled)
    res = dt.bootstrap_null(stat, b, np.random.default_rng(seed))
    return {"operation": "bootstrap", "statistic": args.statistic, "seed": seed,
            "samples": _sample_rows(doc, pooled), "scale": pooled.scale, **stat.info, **res,
            "null": "centered bootstrap of equal weighted distributions: (x, w) pairs resampled within each sample"}


def _gof_rows(doc) -> dict:
    return {"family": doc["family"], "parameters": doc["parameters"], "parameters_source": doc["parameters_source"],
            "n": len(doc["sample"])}


def _gof_size(doc) -> None:
    if len(doc["sample"]) > MAX_POOLED:
        _plugin_import("_caps").exceed("pooled events", len(doc["sample"]), MAX_POOLED, TwoSampleError,
                                       f"at most {MAX_POOLED} values")


TIES_MESSAGE = ("tied values: every family offered is continuous, and ties (rounded or discretized values) distort "
                "the test by an amount that grows with n and with the grid in units of the width: for N(0, 1) values "
                "on a grid of 0.25 the rejection rate of the correct model at alpha 0.05 is 0.03 at n = 10 "
                "(conservative), 0.09 at n = 20, 0.20 at n = 100 and 0.40 at n = 200 with the Kolmogorov reference, "
                "and 0.25 (KS) or 0.12 (AD) at n = 50 with the parametric bootstrap; at small n the error can go "
                "either way. A rejection may come from the finite resolution alone: model the resolution, or compare "
                "with model events rounded the same way by a two-sample permutation test")


def _check_ties(ctx, x) -> None:
    ctx.check("no-ties", len(set(x)) == len(x), evidence={"distinct": len(set(x)), "n": len(x)}, message=TIES_MESSAGE)


def op_gof_reference(run: Run, doc: dict) -> dict:
    dt = _plugin_import("distribution_tests")
    args = run.args
    ctx = run.context("gof-reference")
    _gof_size(doc)
    item = ctx.check("reference-distribution-known", args.statistic == "ks", evidence={"statistic": args.statistic},
                     message=f"no reference distribution of {args.statistic} is implemented: the parametric bootstrap "
                             "calibrates it")
    if item.get("action") == "method-switched":
        return _switch(run, "gof-parametric-bootstrap", doc, "gof-reference")
    item = ctx.check("parameters-independent-of-sample", doc["parameters_source"] == "external",
                     evidence={"parameters_source": doc["parameters_source"]},
                     message="parameters fitted to the same sample: the Kolmogorov distribution does not apply (the "
                             "Lilliefors problem; the p-value would be far too large); the parametric bootstrap "
                             "refits every replicate")
    if item.get("action") == "method-switched":
        return _switch(run, "gof-parametric-bootstrap", doc, "gof-reference")
    x = doc["sample"]
    _check_ties(ctx, x)
    ctx.check("independent-events", message="the values are assumed to be independent draws; declare "
                                            "independent-events")
    d = float(dt.gof_statistic("ks", doc["family"], doc["parameters"], x))
    return {"operation": "gof-reference", "statistic": "ks", **_gof_rows(doc), "statistic_observed": d,
            "p_value": dt.kolmogorov_p(d, len(x)), "reference": "exact Kolmogorov distribution (scipy.stats.kstwo)"}


def op_gof_bootstrap(run: Run, doc: dict) -> dict:
    import numpy as np
    dt = _plugin_import("distribution_tests")
    args = run.args
    ctx = run.context("gof-parametric-bootstrap")
    _gof_size(doc)
    if args.statistic not in GOF_STATISTICS:
        raise TwoSampleError("goodness of fit takes --statistic ks or ad")
    if args.seed is None:
        raise TwoSampleError("--seed is required: every resampling run records its seed")
    seed, b = args.seed, _resamples(args.resamples)
    refit = doc["parameters_source"] == "fitted-to-this-sample"
    _check_ties(ctx, doc["sample"])
    ctx.check("independent-events", message="the values are assumed to be independent draws; declare "
                                            "independent-events")
    ctx.check("enough-resamples", b, message=f"{b} resamples: the Monte Carlo error of small p-values is large")
    res = dt.parametric_bootstrap(args.statistic, doc["family"], doc["parameters"], doc["sample"], refit, b,
                                  np.random.default_rng(seed))
    return {"operation": "gof-parametric-bootstrap", "statistic": args.statistic, **_gof_rows(doc), "seed": seed,
            "refit_each_replicate": refit, **res}


RUNNERS = {"permutation": op_permutation, "bootstrap": op_bootstrap, "gof-reference": op_gof_reference,
           "gof-parametric-bootstrap": op_gof_bootstrap}


def _switch(run: Run, target: str, doc: dict, source: str) -> dict:
    out = RUNNERS[target](run, doc)
    out["method_switched_from"] = source
    return out


def finish(run: Run, result: dict) -> dict:
    """The ledgers of every operation run (the routing one first), the warnings and the worst status."""
    ledger, warnings, status, reasons = [], [], "ok", []
    for ctx in run.contexts:
        part = ctx.finish({"status": "ok"})
        ledger += part["assumption_ledger"]
        warnings += [w for w in part.get("warnings", []) if w not in warnings]
        status = ctx.status(status)
        reasons += [r for r in part.get("incomplete_reasons", []) if r not in reasons]
    result["status"] = status
    result["assumption_ledger"] = ledger
    if warnings:
        result["warnings"] = warnings
    if reasons:
        result["incomplete_reasons"] = reasons
    return result


def execute(args, doc_raw, options: dict) -> dict:
    """Run one operation on a parsed input document (importable; split_consistency.py --mode unbinned uses it).
    Raises TwoSampleError for a rejected input and DeclarationMissing when the declaration is missing."""
    run = Run(args, options)
    if args.command in ("permutation", "bootstrap"):
        if args.statistic not in STATISTICS:
            raise TwoSampleError(f"--statistic must be one of {', '.join(STATISTICS)}")
        if args.seed is None:
            raise TwoSampleError("--seed is required: every resampling run records its seed")
        doc = load_samples(doc_raw)
    else:
        doc = load_gof(doc_raw)
    result = RUNNERS[args.command](run, doc)
    run.check_overrides()
    out = finish(run, result)
    out.update(_plugin_import("_caps").report())
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    helps = {"permutation": "k-sample permutation test (exchangeable (x, w) pairs)",
             "bootstrap": "k-sample centered bootstrap test (equal weighted distributions)",
             "gof-reference": "1D KS goodness of fit, exact Kolmogorov distribution (external parameters)",
             "gof-parametric-bootstrap": "1D KS or AD goodness of fit by the parametric bootstrap"}
    for name in OPERATIONS:
        g = sub.add_parser(name, help=helps[name], allow_abbrev=False)
        g.add_argument("--input", required=True, help="JSON input (module --help)")
        gof = name.startswith("gof")
        g.add_argument("--statistic", required=True, choices=GOF_STATISTICS if gof else STATISTICS)
        if name != "gof-reference":
            g.add_argument("--resamples", type=int, default=DEFAULT_RESAMPLES,
                           help=f"resamples B (default {DEFAULT_RESAMPLES}; {MIN_RESAMPLES} to {MAX_RESAMPLES})")
        if name == "gof-reference":
            g.add_argument("--seed", type=int, default=None, help="seed, needed only if a route runs the bootstrap")
        else:
            g.add_argument("--seed", type=int, required=True, help="seed of the resampling (recorded)")
        if not gof:
            g.add_argument("--scale", choices=("pooled-std", "none"), default="pooled-std",
                           help="divide each coordinate by its pooled standard deviation (default) or keep units")
            g.add_argument("--bandwidth", default="median",
                           help="mmd kernel width: median (label-free median heuristic, default) or a positive number")
            g.add_argument("--neighbours", type=int, default=5, help="knn: neighbours per event (default 5)")
        _plugin_import("_caps").add_argument(g)
        _plugin_import("applicability").add_argument(g)
    return p


def _defaults(args) -> None:
    for k, v in (("resamples", DEFAULT_RESAMPLES), ("scale", "none"), ("bandwidth", "median"), ("neighbours", 5)):
        if not hasattr(args, k):
            setattr(args, k, v)
    if args.bandwidth not in (None, "median"):
        try:
            args.bandwidth = float(args.bandwidth)
        except (TypeError, ValueError):
            raise TwoSampleError("--bandwidth is median or a positive number") from None


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    caps = _plugin_import("_caps")
    ap = _plugin_import("applicability")
    caps.allow_outside(args.allow_outside_validated_range)
    try:
        import numpy  # noqa: F401
        import scipy  # noqa: F401
    except ImportError:
        print(json.dumps({"label": LABEL, "status": "incomplete",
                          "error": "NumPy and SciPy are required: pip install numpy scipy"}))
        return 3
    try:
        _defaults(args)
        options = ap.read_options(args.applicability, TwoSampleError)
        out = execute(args, read_json(args.input), options)
    except ap.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}))
        return 3
    except TwoSampleError as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}))
        return 2
    print(json.dumps({"label": LABEL, **out}, indent=1))
    from core.status import exit_code
    return exit_code(out["status"])


if __name__ == "__main__":
    sys.exit(main())
