#!/usr/bin/env python3
"""Toy ensembles with an explicit generation policy, reproducible partitions and complete failure accounting.

A toy study is defined by what it generates from, not only by its seed. EnsembleSpec makes the choice explicit
(no default) among:

  conditional-fluctuated-aux  nuisances at their conditional best fit on the observed data at the tested parameter;
                              auxiliary measurements redrawn around them (the profile construction used by the LHC
                              experiments; Cowan et al. 2011);
  conditional-fixed-aux       nuisances at the conditional best fit; auxiliary measurements fixed at their observed
                              values;
  unconditional-prior         nuisances drawn from their constraint terms read as priors (a prior-predictive,
                              hybrid ensemble; its coverage is an average over the prior, not at a true nuisance);
  plug-in                     nuisances fixed at a supplied point (for example the true point of a coverage study).

Results of different ensembles are labeled with the ensemble and are never pooled: a coverage claim made with one
does not carry over to another.

Seeds: toy i of a study with seed S uses toy_seed(S, i), a SHA-256 derivation of (S, i); the task that runs it
(task_id of n_tasks, contiguous disjoint index ranges from partition()) does not change its data, so a partitioned
run merges to exactly the single-task run, and merge() refuses duplicate or missing indices.

Every generated toy has exactly one outcome: ok, fit_failed, invalid_data, empty_data, timeout or error (counts
always sum to the toys generated). coverage() reports, for a predeclared failure policy, the coverage counting
failures as not covering (C/N), as covering ((C+F)/N) and among successes only (C/(N-F)), each with its exact
binomial interval; the headline follows the policy, so dropping failures can never improve it. There is no retry: a
failed toy stays failed (automatic retries are disabled; the maximum attempt count is 0).

High toy failure rate (hep-statistics R7b): coverage() adds "warnings" when the failed fraction F/N exceeds the
binomial standard error at nominal (the three coverages then differ by more than their statistical error), and
coverage_gate() adds one when a pass under count-as-covering would not pass with the failures counted as not covering.

Random number generators: run() builds the generator of toy i as rng_factory(toy_seed(seed, i)), by default
random.Random (every existing caller); rng_factory="numpy-pcg64" (or any callable seed -> generator) gives
numpy.random.default_rng, the stream of the NumPy tools that seed from toy_seed.

Model specification (hep-statistics R2): run_model(spec, model, theta, evaluate) runs the toys of a model-spec/1
model (core/stats/model_spec.py ModelSpec): generate = model.toy_generator(spec.kind, theta, aux_obs), the generator
named by the model's generator.rng, and the same loop, outcome accounting, partition and merge as run(); evaluate
receives the model's Toy(main, aux, theta_gen). EnsembleSpec is unchanged (its record is the merge key); the result
gains a "model" record (implementation, data hash, rng, theta), which merge() keeps and requires equal across parts.
A model without a generator or without the requested kind, or whose declared ensemble or generator.rng contradicts
the request, is refused (EnsembleError).

Applicability (hep-statistics FIX-R1B-R2-APPLICABILITY): run_model is the operation run-model of the tool contract
contracts/tool_contracts/toy_ensemble.json (read through core/stats/applicability_table.json). Every call evaluates its
conditions: generator-provides-kind, declared-ensemble-matches and generator-rng-matches (reject: EnsembleError, the
refusals above), theta-inside-domain (reject: theta finite, inside the bounds, finite -ln L), toy-failure-rate (warn) and the shared ensemble-consistency condition on the Toy records of the first
50 toys (applicability.ensemble_kinds: the generation scheme the toys show must contain the requested kind, else
status failed; fewer than two toys, or unconditional-prior on a model with no constrained nuisance, cannot show it:
not checked). The result gains "assumption_ledger", "status" and, when a warn fired, "warnings"; merge() keeps, for
each ledger item, the worst outcome across the tasks, except toy-failure-rate, recomputed from the merged counts. applicability= takes the parsed --applicability options
(applicability.read_options). run() and coverage() are unchanged.

CLI: python3 core/stats/toy_ensemble.py run-model --model FILE [--dataset FILE] --ensemble KIND --seed N --toys N
  [--theta JSON] [--task-id I --n-tasks K] [--failure-policy P] [--allow-plugin] [--applicability FILE]
generates the toys of task I of a model-spec/1 document (the adapters of core/stats/model_adapters.py registered) and
prints the ensemble and model records, the outcome counts, one row per toy (index, outcome, main, aux, theta_gen) and
the assumption ledger, labeled [General method]. --theta is a JSON object by parameter name (default: the init column);
--toys is 1 to 100000 (partition beyond).
Exit codes: 0 ok; 1 failed (the toys do not show the requested ensemble's signature); 2 rejected input (a reject
condition fired, the model or an argument is invalid); 3 the applicability declaration is missing.
Standard library only (NumPy is imported only for a numpy-pcg64 model).
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[2])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import hashlib
import math
import random
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import cast

from core.stats.tail_estimation import clopper_pearson

ENSEMBLES = ("conditional-fluctuated-aux", "conditional-fixed-aux", "unconditional-prior", "plug-in")
OUTCOMES = ("ok", "fit_failed", "invalid_data", "empty_data", "timeout", "error")
FAILURE_POLICIES = ("count-as-noncovering", "count-as-covering", "report-bounds")
RNG_NAMES = ("python-random", "numpy-pcg64")


class EnsembleError(ValueError):
    """Raised for an invalid ensemble specification, an inconsistent merge or pooling across ensembles."""


class ToyFailure(Exception):
    """Raised by a generator or evaluator to classify a toy: outcome is one of OUTCOMES other than ok."""

    def __init__(self, outcome: str, message: str = "") -> None:
        if outcome not in OUTCOMES or outcome == "ok":
            raise EnsembleError(f"unknown failure outcome {outcome!r}")
        super().__init__(message or outcome)
        self.outcome = outcome


def toy_seed(seed: int, index: int) -> int:
    """63-bit seed of toy `index` in a study with seed `seed` (independent of how the study is partitioned)."""
    return int.from_bytes(hashlib.sha256(f"hep-research-toy:{seed}:{index}".encode()).digest()[:8], "big") >> 1


def partition(n_toys: int, n_tasks: int) -> list[tuple[int, int]]:
    """Contiguous, disjoint [start, stop) index ranges covering range(n_toys), one per task (sizes differ by <= 1)."""
    if isinstance(n_toys, bool) or not isinstance(n_toys, int) or n_toys < 1:
        raise EnsembleError("n_toys must be a positive integer")
    if isinstance(n_tasks, bool) or not isinstance(n_tasks, int) or not 1 <= n_tasks <= n_toys:
        raise EnsembleError("n_tasks must be an integer in [1, n_toys]")
    q, r = divmod(n_toys, n_tasks)
    out, start = [], 0
    for t in range(n_tasks):
        stop = start + q + (1 if t < r else 0)
        out.append((start, stop))
        start = stop
    return out


@dataclass
class EnsembleSpec:
    kind: str
    seed: int
    n_toys: int
    task_id: int = 0
    n_tasks: int = 1
    failure_policy: str = "count-as-noncovering"
    timeout_s: float | None = None            # a toy that takes longer is classified timeout (not interrupted)
    max_attempts: int = 0                      # retries are disabled; any other value is refused
    notes: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.kind not in ENSEMBLES:
            raise EnsembleError(f"ensemble kind must be one of {ENSEMBLES} (no default), got {self.kind!r}")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise EnsembleError("seed must be an integer")
        if self.failure_policy not in FAILURE_POLICIES:
            raise EnsembleError(f"failure_policy must be one of {FAILURE_POLICIES}")
        if self.max_attempts != 0:
            raise EnsembleError("automatic retries are not configured: max_attempts must be 0")
        parts = partition(self.n_toys, self.n_tasks)
        if not 0 <= self.task_id < self.n_tasks:
            raise EnsembleError("task_id must lie in [0, n_tasks)")
        self.indices = range(*parts[self.task_id])

    def record(self) -> dict:
        return {"kind": self.kind, "seed": self.seed, "n_toys": self.n_toys, "task_id": self.task_id,
                "n_tasks": self.n_tasks, "indices": [self.indices.start, self.indices.stop],
                "seed_derivation": "sha256('hep-research-toy:<seed>:<index>')[:8] >> 1",
                "failure_policy": self.failure_policy, "timeout_s": self.timeout_s, "max_attempts": self.max_attempts}


def rng_factory_for(name: str):
    """The generator factory seed -> rng of a named stream: python-random (random.Random) or numpy-pcg64
    (numpy.random.default_rng, imported here only)."""
    if name == "python-random":
        return random.Random
    if name == "numpy-pcg64":
        try:
            import numpy
        except ImportError as exc:
            raise EnsembleError("a numpy-pcg64 generator needs NumPy, which is not installed") from exc
        return numpy.random.default_rng
    raise EnsembleError(f"unknown random number generator {name!r}: one of {RNG_NAMES}")


def run(spec: EnsembleSpec, generate, evaluate, rng_factory=None) -> dict:
    """Run this task's toys. generate(rng, index) returns toy data; evaluate(data, index) returns a value. Either may
    raise ToyFailure(outcome); any other exception is outcome error. Returns the spec record, outcome counts that sum
    to the toys generated, and one row (index, outcome, value) per toy. rng_factory (default random.Random) builds the
    generator of toy i from toy_seed(seed, i): a callable, or a name of RNG_NAMES."""
    if rng_factory is None:
        make_rng = random.Random
    elif isinstance(rng_factory, str):
        make_rng = rng_factory_for(rng_factory)
    elif callable(rng_factory):
        make_rng = rng_factory
    else:
        raise EnsembleError("rng_factory must be a callable seed -> generator or one of " + str(RNG_NAMES))
    rows = []
    for i in spec.indices:
        rng = make_rng(toy_seed(spec.seed, i))
        t0 = time.perf_counter()
        try:
            value = evaluate(generate(rng, i), i)
            outcome = "ok"
        except ToyFailure as exc:
            value, outcome = None, exc.outcome
        except Exception:  # noqa: BLE001  (recorded as an outcome, never hidden)
            value, outcome = None, "error"
        if outcome == "ok" and spec.timeout_s is not None and time.perf_counter() - t0 > spec.timeout_s:
            value, outcome = None, "timeout"
        rows.append((i, outcome, value))
    counts = Counter(o for _, o, _ in rows)
    outcomes = {o: counts.get(o, 0) for o in OUTCOMES}
    out = {"ensemble": spec.record(), "generated": len(rows), "outcomes": outcomes, "rows": rows}
    if sum(outcomes.values()) != len(rows):
        raise EnsembleError("outcome counts do not sum to the toys generated")
    return out


def merge(parts: list[dict]) -> dict:
    """Merge task results of one study: same ensemble kind, seed and n_toys; every index exactly once; the same
    model record (run_model) in every part, kept in the merged result, and the tasks' assumption ledgers (run_model)
    merged item by item, the worst outcome kept."""
    if not parts:
        raise EnsembleError("nothing to merge")
    keys = {(p["ensemble"]["kind"], p["ensemble"]["seed"], p["ensemble"]["n_toys"], p["ensemble"]["failure_policy"],
             p["ensemble"]["timeout_s"]) for p in parts}
    if len(keys) != 1:
        raise EnsembleError(f"cannot merge different studies or ensembles: {sorted(keys)}")
    rows = sorted((r for p in parts for r in p["rows"]), key=lambda r: r[0])
    idx = [r[0] for r in rows]
    n = parts[0]["ensemble"]["n_toys"]
    if len(set(idx)) != len(idx):
        raise EnsembleError("duplicate toy indices across tasks")
    if idx != list(range(n)):
        missing = sorted(set(range(n)) - set(idx))
        raise EnsembleError(f"missing toy indices: {missing[:10]}{' ...' if len(missing) > 10 else ''}")
    counts = Counter(o for _, o, _ in rows)
    ens = dict(parts[0]["ensemble"], task_id=None, n_tasks=len(parts), indices=[0, n])
    out = {"ensemble": ens, "generated": n, "outcomes": {o: counts.get(o, 0) for o in OUTCOMES}, "rows": rows}
    models = [p.get("model") for p in parts]
    if any(m != models[0] for m in models[1:]):
        raise EnsembleError("cannot merge toys of different models (model records differ)")
    if models[0] is not None:
        out["model"] = models[0]
    _merge_ledgers(parts, out)
    return out


def model_record(model, theta, aux_obs=None) -> dict:
    """What run_model adds to a result: the model's implementation, data hash, generator stream, the parameter point
    (by name) and the auxiliary observables the toys were generated from."""
    doc = model.doc if isinstance(model.doc, dict) else {}
    impl = (doc.get("nll") or {}).get("implementation") or (
        {"kind": "builtin", "ref": "binned-poisson"} if "nll" not in doc and "channels" in doc else {})  # card default
    th = model.theta(theta)
    return {"schema": doc.get("schema", "model-spec/1"), "implementation": {"kind": impl.get("kind"), "ref": impl.get("ref")},
            "data_sha256": model.data_sha256() if model.blocks else None, "rng": model.rng,
            "theta": dict(zip(model.names, th)), "aux_obs": None if aux_obs is None else [float(v) for v in aux_obs]}


ENTRY = "core/stats/toy_ensemble.py"   # the key of run-model's declaration in the applicability table
ENSEMBLE_SAMPLE_TOYS = 50              # toys whose aux and generation points the ensemble check inspects (as intervals)
MAX_CLI_TOYS = 100000                  # toys of one run-model CLI task (partition beyond; not overridable)


def run_model(spec: EnsembleSpec, model, theta, evaluate, aux_obs=None, applicability=None) -> dict:
    """Run this task's toys of a model-spec/1 model (module docstring): toys from model.toy_generator(spec.kind,
    theta, aux_obs) with the model's own generator stream (generator.rng), evaluate(Toy, index) as in run(). The
    applicability conditions of run-model are evaluated on every call: a model without a generator or the kind, or
    whose declared ensemble or generator.rng contradicts the request, is refused (EnsembleError); the result is run()'s,
    plus "model" (model_record), "assumption_ledger", "status" and, when a warn fired, "warnings". applicability: the
    parsed --applicability options (core.stats.applicability.read_options), or None."""
    for attr in ("toy_generator", "theta", "names", "rng", "doc", "blocks"):
        if not hasattr(model, attr):
            raise EnsembleError(f"run_model needs a model-spec ModelSpec (core/stats/model_spec.py); missing {attr!r}")
    from core.stats import applicability as ap
    ctx = ap.Context(ap.load(ENTRY, "run-model"), applicability, error=EnsembleError)
    doc = model.doc if isinstance(model.doc, dict) else {}
    declared = doc.get("ensemble")
    ctx.check("declared-ensemble-matches", declared is None or declared == spec.kind,
              evidence={"declared": declared, "requested": spec.kind},
              message=f"the model declares the ensemble {declared!r}; the request is {spec.kind!r} (results of "
                      "different ensembles are not interchangeable)")
    rng_name = model.rng
    doc_rng = (doc.get("generator") or {}).get("rng") if isinstance(doc.get("generator"), dict) else None
    ctx.check("generator-rng-matches", doc_rng is None or doc_rng == rng_name,
              evidence={"declared": doc_rng, "implementation": rng_name},
              message=f"generator.rng declares {doc_rng!r}, the implementation draws from {rng_name!r}")
    kinds = getattr(model, "generator_kinds", None)
    # a model object without generator_kinds cannot say which kinds it generates: not checked (toy_generator decides)
    ctx.check("generator-provides-kind", None if kinds is None else spec.kind in kinds,
              evidence={"requested": spec.kind, "generates": None if kinds is None else list(kinds)},
              message=(f"this model generates the kinds {list(kinds)}, not {spec.kind!r}" if kinds else
                       "this model provides no toy generator (generator.provides is false, or an opaque model "
                       "given without one)"))
    holds, evidence = _theta_inside_domain(model, theta)
    ctx.check("theta-inside-domain", holds, evidence=evidence)
    make_rng = rng_factory_for(rng_name)
    gen = model.toy_generator(spec.kind, theta, aux_obs)
    sample: list = []

    def generate(rng, index):
        toy = gen(rng, index)
        if len(sample) < ENSEMBLE_SAMPLE_TOYS:
            sample.append(toy)
        return toy
    out = run(spec, generate, evaluate, make_rng)
    out["model"] = model_record(model, theta, aux_obs)
    failed = out["generated"] - out["outcomes"]["ok"]
    ctx.check("toy-failure-rate", failed / max(1, out["generated"]))
    _ensemble_check(ctx, spec.kind, model, sample)
    return ctx.finish(out)


def _theta_inside_domain(model, theta) -> tuple:
    """(holds, evidence) of theta-inside-domain: every value finite and inside the parameter table's bounds, and
    -ln L finite there on the bound data (a negative or zero expectation with events, a NaN value: the generation point
    is outside the model's domain)."""
    try:
        th = model.theta(theta)
    except (TypeError, ValueError) as exc:          # ModelSpecError is a ValueError
        return False, {"error": str(exc)}
    finite = all(math.isfinite(v) for v in th)
    params = getattr(model, "parameters", ())
    inside = finite and all(p.inside(v) for p, v in zip(params, th))
    nll = None
    if inside:
        try:
            nll = model.nll(th)
        except Exception as exc:  # noqa: BLE001  (ModelEvaluationError and an implementation's failure: outside)
            return False, {"theta": th, "error": f"{type(exc).__name__}: {exc}"}
    holds = inside and nll is not None and math.isfinite(nll)
    return holds, {"theta": [v if math.isfinite(v) else None for v in th], "finite": finite, "inside_bounds": inside,
                   "nll": nll if nll is not None and math.isfinite(nll) else None}


def _ensemble_check(ctx, kind: str, model, sample: list) -> None:
    """The shared ensemble-consistency condition on the Toy records of the first toys (applicability.ensemble_kinds).
    The conditional fit point is the generator's own (it refits the nuisances), so it is not passed: the check tells a
    fixed from a varying generation point and fixed from redrawn auxiliary observables."""
    from core.stats import applicability as ap
    if not all(hasattr(t, "aux") and hasattr(t, "theta_gen") for t in sample):
        ctx.ensemble(kind)     # not Toy records: not checked
        return
    if len(sample) < 2:
        ctx.ensemble(kind, undecidable="fewer than two toys were generated in this task: a fixed or varying generation "
                                       "point cannot be told apart")
        return
    aux = [list(t.aux) for t in sample] if any(len(t.aux) for t in sample) else None
    gen_rows = [list(t.theta_gen) for t in sample]
    # a generator that leaves a generation-point entry unknown (None) reports no generation point (as intervals.py)
    gen = None if any(v is None for row in gen_rows for v in row) else gen_rows
    if aux is not None and any(v is None for row in aux for v in row):
        aux = None
    try:
        kinds = ap.ensemble_kinds(aux, gen)
    except (TypeError, ValueError):   # records that are not numbers: not checked
        aux = gen = kinds = None
    if kinds is None:
        ctx.ensemble(kind)
        return
    if kind == "unconditional-prior" and gen is None:
        ctx.ensemble(kind, undecidable="the generator does not report the generation point (theta_gen has unknown "
                                       "entries): a generation point drawn per toy cannot be seen")
        return
    constrained = any(getattr(p, "role", None) == "nuisance" and getattr(p, "constraint", None) is not None
                      for p in getattr(model, "parameters", ()))
    if kind == "unconditional-prior" and kind not in kinds and not constrained:
        ctx.ensemble(kind, undecidable="the model has no constrained nuisance parameter: unconditional-prior draws no "
                                       "generation point, and its toys cannot be told apart from plug-in toys")
        return
    ctx.ensemble(kind, aux, gen)


_LEDGER_RANK = {"pass": 0, "not-checked": 1, "inconclusive": 2, "fail": 3}
_STATUS_RANK = {"ok": 0, "incomplete": 1, "failed": 2, "refused": 3}


def _merge_ledgers(parts: list[dict], out: dict) -> None:
    """The assumption ledgers of run_model tasks: for each (source, name) the worst outcome across the tasks (fail >
    inconclusive > not-checked > pass), with a note when the tasks differ; the worst status; the union of warnings."""
    ledgers = [p.get("assumption_ledger") for p in parts]
    if all(led is None for led in ledgers):
        return
    if any(led is None for led in ledgers):
        raise EnsembleError("cannot merge results with and without an assumption ledger")
    order: list = []
    seen: dict = {}
    for led in ledgers:
        for item in cast(list, led):   # every ledger is present (checked above)
            key = (item["source"], item["name"])
            seen.setdefault(key, []).append(item)
            if key not in order:
                order.append(key)
    merged = []
    for key in order:
        items = seen[key]
        worst = dict(max(items, key=lambda i: _LEDGER_RANK.get(i["result"], 0)))
        if len(items) != len(parts) or any(i != items[0] for i in items[1:]):
            worst["note"] = ((worst["note"] + "; ") if worst.get("note") else "") + (
                f"merged from {len(parts)} tasks whose items differ: the worst outcome is kept")
        merged.append(worst)
    warnings = list(dict.fromkeys(w for p in parts for w in (p.get("warnings") or [])))
    warnings = _merged_failure_rate(merged, out, warnings)
    out["assumption_ledger"] = merged
    statuses = [p.get("status", "ok") for p in parts]
    out["status"] = max(statuses, key=lambda s: _STATUS_RANK.get(s, 0))
    if warnings:
        out["warnings"] = warnings


def _merged_failure_rate(merged: list, out: dict, warnings: list) -> list:
    """toy-failure-rate of the merged study, recomputed from the merged outcome counts with the threshold the tasks
    used (an override included): the study's rate, not the worst task's (review r1 N1). When the tasks' items already
    show the study's rate they stay as written; otherwise the item is replaced (noted) and the tasks'
    toy-failure-rate warnings are replaced by the study's. Returns the warnings."""
    for k, item in enumerate(merged):
        ev = item.get("evidence")
        if item["name"] != "toy-failure-rate" or not item["source"].startswith("applicability:") or not (
                isinstance(ev, dict) and isinstance(ev.get("threshold"), (int, float)) and ev.get("op") in ("<=", "<")):
            continue
        failed = out["generated"] - out["outcomes"]["ok"]
        rate = failed / max(1, out["generated"])
        holds = rate <= ev["threshold"] if ev["op"] == "<=" else rate < ev["threshold"]
        if ev.get("value") == rate and (item["result"] == "pass") == holds:
            continue
        study_item = {key: v for key, v in item.items() if key not in ("result", "action", "note")}
        study_item["evidence"] = dict(ev, value=rate)
        warnings = [w for w in warnings if not w.startswith("toy-failure-rate:")]
        if holds:
            study_item.update(result="pass", action="none", note="recomputed from the merged outcome counts")
        else:
            text = (f"{failed} of {out['generated']} toys failed in the merged study (failed toys are counted, never "
                    "dropped; the coverage depends on the failure policy)")
            study_item.update(result="fail", action="warned", note=f"{text}; recomputed from the merged outcome counts")
            warnings.append(f"toy-failure-rate: {text}")
        merged[k] = study_item
    return warnings


def coverage(result: dict, covered, nominal: float, interval_cl: float = 0.95) -> dict:
    """Coverage of a procedure from an ensemble result; covered(value) says whether one successful toy covered.

    Returns C (covered successes), F (failed toys, every outcome other than ok), N (generated), the three
    coverages C/N, (C+F)/N and C/(N-F) with exact intervals at interval_cl, and the headline chosen by the
    ensemble's failure policy: count-as-noncovering -> C/N; count-as-covering -> (C+F)/N; report-bounds -> the
    interval [C/N, (C+F)/N] with no single value. The ensemble kind travels with the result."""
    n = result["generated"]
    ok_values = [v for _, o, v in result["rows"] if o == "ok"]
    c = sum(1 for v in ok_values if covered(v))
    f = n - len(ok_values)
    policy = result["ensemble"]["failure_policy"]

    def est(k, m):
        return {"value": k / m, "k": k, "n": m, "interval": list(clopper_pearson(k, m, interval_cl))} if m else None
    out = {"ensemble": result["ensemble"]["kind"], "nominal": nominal, "generated": n, "covered": c, "failed": f,
           "outcomes": result["outcomes"], "failure_policy": policy, "interval_cl": interval_cl,
           "failures_as_noncovering": est(c, n), "failures_as_covering": est(c + f, n),
           "conditional_on_success": est(c, n - f),
           "standard_error_at_nominal": math.sqrt(nominal * (1 - nominal) / n)}
    if policy == "count-as-noncovering":
        out["headline"] = out["failures_as_noncovering"]
    elif policy == "count-as-covering":
        out["headline"] = out["failures_as_covering"]
    else:
        out["headline"] = {"bounds": [c / n, (c + f) / n]}
    # high toy failure rate (R7b, plan section 7.4): the rule "failed fraction above the binomial standard error at
    # nominal" is a [Proposal] threshold (the spec gives none)
    if f and f / n > out["standard_error_at_nominal"]:
        out["warnings"] = [f"{f} of {n} toys failed ({f / n:.1%}), more than the binomial standard error at nominal "
                           f"({out['standard_error_at_nominal']:.1%}): the coverage depends on how failures are "
                           "counted (failures_as_noncovering, failures_as_covering, conditional_on_success differ by "
                           "more than their statistical error)"]
    return out


def coverage_gate(cov: dict, max_deficit: float = 0.01, n_tests: int = 1, gate_cl: float = 0.95) -> dict:
    """Undercoverage gate (audit T14), fixed before any result is seen: the procedure passes at this point when the
    one-sided lower confidence bound on the headline coverage (failures counted as not covering unless the policy
    says otherwise) is at least nominal - max_deficit. The bound uses confidence 1 - (1 - gate_cl) / n_tests
    (Bonferroni over the points of a grid). Overcoverage is not a failure. With report-bounds the lower bound of C/N
    is used."""
    from core.stats.tail_estimation import one_sided_lower, one_sided_upper
    h = cov["failures_as_covering"] if cov["failure_policy"] == "count-as-covering" else cov["failures_as_noncovering"]
    level = 1.0 - (1.0 - gate_cl) / n_tests
    lb, ub = one_sided_lower(h["k"], h["n"], level), one_sided_upper(h["k"], h["n"], level)
    threshold = cov["nominal"] - max_deficit
    verdict = "pass" if lb >= threshold else ("fail" if ub < threshold else "insufficient-precision")
    out = {"pass": verdict == "pass", "verdict": verdict, "lower_bound": lb, "upper_bound": ub, "threshold": threshold,
           "bound_cl": level, "n_tests": n_tests, "max_deficit": max_deficit,
           "rule": ("pass: one-sided lower confidence bound on coverage >= nominal - max_deficit; fail: the upper bound "
                    "is below it; otherwise insufficient-precision (more toys needed, not a failure of the method); "
                    "Bonferroni over the grid")}
    if verdict == "pass" and cov["failure_policy"] == "count-as-covering" and cov["failed"]:
        h0 = cov["failures_as_noncovering"]
        if one_sided_lower(h0["k"], h0["n"], level) < threshold:   # R7b: the failed toys decide the pass
            out["warnings"] = [f"the pass relies on counting the {cov['failed']} failed toys as covering: with them "
                               "counted as not covering the lower bound is below the threshold"]
    return out


# ------------------------------------------------------------------------------------------------------- CLI
LABEL = "[General method]"


def build_parser():
    import argparse
    from core.stats import applicability
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("run-model", help="generate the toys of a model-spec/1 model (one task of a study)")
    p.add_argument("--model", required=True, help="model-spec document (JSON)")
    p.add_argument("--dataset", help="JSON object of data blocks overriding the model's")
    p.add_argument("--ensemble", required=True, help=f"the ensemble kind, no default: one of {', '.join(ENSEMBLES)}")
    p.add_argument("--seed", type=int, required=True, help="study seed; toy i uses toy_seed(seed, i)")
    p.add_argument("--toys", type=int, required=True, help=f"toys of the whole study (1 to {MAX_CLI_TOYS})")
    p.add_argument("--theta", help="JSON object: the parameter point by name (default: the init column)")
    p.add_argument("--task-id", type=int, default=0, help="this task, 0 to n-tasks - 1 (default 0)")
    p.add_argument("--n-tasks", type=int, default=1, help="tasks the study is partitioned into (default 1)")
    p.add_argument("--failure-policy", default="count-as-noncovering",
                   help=f"one of {', '.join(FAILURE_POLICIES)} (default count-as-noncovering)")
    p.add_argument("--allow-plugin", action="store_true", help="run a plugin NLL (your Python file)")
    applicability.add_argument(p)
    return parser


def _jsonable(x):
    if hasattr(x, "tolist"):
        return x.tolist()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, tuple):
        return list(x)
    return str(x)


def _plain(x):
    """Toy data as JSON values (tuples to lists, NumPy values to Python, non-finite floats to null)."""
    if hasattr(x, "tolist"):
        x = x.tolist()
    if isinstance(x, dict):
        return {str(k): _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def _read_json(path, what: str):
    import json
    from pathlib import Path
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise EnsembleError(f"cannot read the {what} file: {exc}") from exc
    except ValueError as exc:
        raise EnsembleError(f"the {what} file is not JSON: {exc}") from exc


def run_model_cli(args) -> dict:
    import json
    from pathlib import Path

    from core.stats import applicability
    from core.stats import model_adapters  # noqa: F401  (registers the core adapters)
    from core.stats import model_spec as ms
    options = applicability.read_options(args.applicability, EnsembleError)
    if not 1 <= args.toys <= MAX_CLI_TOYS:
        raise EnsembleError(f"--toys must be 1 to {MAX_CLI_TOYS} (partition the study beyond)")
    if args.ensemble not in ENSEMBLES:
        raise EnsembleError(f"--ensemble must be one of {', '.join(ENSEMBLES)} (no default), got {args.ensemble!r}")
    spec = EnsembleSpec(args.ensemble, args.seed, args.toys, task_id=args.task_id, n_tasks=args.n_tasks,
                        failure_policy=args.failure_policy)
    doc = _read_json(args.model, "model")
    blocks = _read_json(args.dataset, "dataset") if args.dataset else None
    if blocks is not None and not isinstance(blocks, dict):
        raise EnsembleError("--dataset must be a JSON object of data blocks")
    model = ms.from_document(doc, allow_plugin=args.allow_plugin, base_dir=Path(args.model).resolve().parent,
                             dataset=blocks)
    if args.theta is None:
        theta = model.init()
    else:
        try:
            theta = json.loads(args.theta)
        except ValueError as exc:
            raise EnsembleError(f"--theta is not JSON: {exc}") from exc
        if not isinstance(theta, dict):
            raise EnsembleError("--theta must be a JSON object by parameter name")
        try:
            theta = model.theta(theta)
        except (TypeError, ValueError) as exc:   # a non-numeric value (review r1 B1): rejected, never a traceback
            raise EnsembleError(f"--theta: {exc}") from exc
    res = run_model(spec, model, theta, lambda toy, i: toy, applicability=options)
    toys = [{"index": i, "outcome": o, "main": _plain(t.main) if t is not None else None,
             "aux": _plain(t.aux) if t is not None else None, "theta_gen": _plain(t.theta_gen) if t is not None else None}
            for i, o, t in res["rows"]]
    out = {"label": LABEL, "status": res["status"], "operation": "run-model", "ensemble": res["ensemble"],
           "generated": res["generated"], "outcomes": res["outcomes"], "model": res["model"], "toys": toys,
           "assumption_ledger": res["assumption_ledger"] + [i for i in model.ledger_items()
                                                             if i not in res["assumption_ledger"]]}
    if res.get("warnings"):
        out["warnings"] = res["warnings"]
    return out


def main(argv=None) -> int:
    import json

    from core import trace
    from core.stats import applicability
    from core.stats import model_spec as ms
    from core.status import exit_code
    args = build_parser().parse_args(argv)
    try:
        result = run_model_cli(args)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=2))
        return 3
    except (EnsembleError, ms.ModelSpecError, ms.ModelEvaluationError) as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=2))
        return 2
    print(json.dumps({**result, "trace": trace.provenance()}, indent=2, default=_jsonable))
    return exit_code(result["status"])


if __name__ == "__main__":
    import sys
    from core.stats import toy_ensemble as _te   # the package module: its EnsembleError is the one model_spec raises
    sys.exit(_te.main())
