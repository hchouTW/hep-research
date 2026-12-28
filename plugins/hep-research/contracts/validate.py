#!/usr/bin/env python3
"""Validate a hep-research artifact: common envelope + typed extension + semantic rules.

Usage: python3 contracts/validate.py ARTIFACT.json|ARTIFACTS_DIR [--profiles-from PROJECT_CONFIG.json] [--protected]
           [--strict-versions] [--strict] [--gate publication]
Exit codes: 0 valid (and, with --gate, the gate passed), 1 findings with errors (or the gate failed or is unresolved),
2 unreadable input or bad usage. Output: JSON report on stdout.
A valid artifact is self-consistent under the contract; that says nothing about physical validity, and this check is
advisory: it never authorizes a use. --protected switches protected mode on (core.protected.guard: the protected
inputs of the project's authoritative agent_policy must be established, else the run is refused) and with it the
stricter version policy; --strict-versions applies only that version policy (a newer minor contract version is an
error, not a warning), without protected mode. A skill name that is not a current skill (contracts.skill_names) is
an error, except an unknown, not retired, name under an extension 'handoff' key, which is a warning
(skill.unknown_handoff; an ml-artifact under the 2.8.0 ml rules reports it as the error ml.handoff_unknown instead). --strict applies the statistical-result
semantic rules of contracts 2.2.0 (p-values and confidence levels in range, ordered expected bands, typed coverage and global
calibration) and the response semantic rules of contracts 2.4.0 (controlled correction vocabulary, a matrix or
matrix_ref, normalization consistent with what sits inside the matrix, one unit per variable) and the ml-artifact
rules of contracts 2.5.0 (non-blank grouping key, model hash, labels and features; training domain on the features
with lo < hi; split-overlap result; calibration where the output must be calibrated, not evaluated on its fit sample;
domain-shift check; seeds), the theory-spec and prediction rules of contracts 2.6.0 (conventions block, order of a
perturbative argument, limit of an asymptotic one, checks behind a formal proof or analytic derivation, check-result
vocabulary, non-empty validity domain, degenerate directions of a propagation model; no upgraded prediction status,
a linked theory spec, envelope prescription and [min, max] values, truncation method), the measurement-spec rules
of contracts 2.6.0 (an estimand sentence; complete observable with phase space and frame; conditional denominators;
backgrounds with estimator, control region or constraint, and closure; each correction once, from the controlled
categories, not repeating the normalization or the observable's included corrections; no zero standing for unknown;
systematics with applied_via and unique names; every missing marker listed in unresolved_inputs; blinded specs with a
mask (or, for a hidden offset, the hidden parameter) and without observed status; ratio blocks; ordered periods; misspelled keys) and the statistical-result hardening
rules of contracts 2.6.0 (coverage level and interval consistent with the toy counts, at least 200 coverage toys, no
p-value of exactly 0, probability-like results in [0, 1], z consistent with p, construction and test statistic
compatible, expected bands with an observed limit, recorded seeds for toys, a well-formed model_sha256; Bayesian:
improper uniform forms, propriety with an argument and a reference, a prior on every parameter of interest, an ESS
floor of 100 per chain) and the response hardening rules of contracts 2.8.0 (declared intended_use and
underflow_overflow for a matrix, misspelled keys, placement consistent with 'includes', a probability reading, exposure
not listed with the acceptance or live time it contains, flow vectors with explicit bins, correction space, finite-MC
statistics for unfolding, variation shapes, and the numerical check of an inline matrix through
contracts.response_adapter and core/stats/validate_response.py) and the ml-artifact rules of contracts 2.8.0
(calibration sample identity, structured downstream validation, required output semantics, misspelled keys,
task-specific validation blocks, weights and calibration outcomes, domain-shift outcome) to artifacts written under
older contracts, which
otherwise keep their outcome; --strict
never raises a rule's level. Flags may come before or after ARTIFACT.json. --gate publication adds the publication
gate of a statistical-result (publication_gate): passed, unresolved or failed, with reasons (from 2.6.0 a
'synthetic' or 'asimov' result fails it); an archived artifact may be valid and still not pass it. Passing the gate
is a contract-level prerequisite for
reporting a result as validated, not evidence of scientific validity. Given a directory (an artifacts_dir), every
JSON file under it is validated and must be an artifact or a sidecar an artifact there refers to by path; another
JSON file is an error (artifacts_dir.not_artifact), another file a warning; the report lists each file
(validate_directory).
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[1])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import hashlib
import json
import math
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contracts.schema import Report, load_schema, validate  # noqa: E402
from contracts.semver import parse  # noqa: E402
from contracts.vocab import NAMESPACED, Vocabulary  # noqa: E402
from contracts.protected_use import guard_report  # noqa: E402
from core.protected.guard import protected_main  # noqa: E402
from contracts import KNOWN_CAPABILITIES, skill_names  # noqa: E402

EXTENSION_SCHEMAS = {
    "measurement-spec": "ext_measurement_spec.json", "response": "ext_response.json",
    "theory-spec": "ext_theory_spec.json", "prediction": "ext_prediction.json",
    "comparison-spec": "ext_comparison_spec.json", "statistical-result": "ext_statistical_result.json",
    "ml-artifact": "ext_ml_artifact.json", "computational-run": "ext_computational_run.json",
    "communication": "ext_communication.json", "dataset-record": "ext_dataset_record.json",
    "literature-record": "ext_literature_record.json",
    "design-spec": "ext_design_spec.json", "design-candidate": "ext_design_candidate.json",
    "design-evaluation": "ext_design_evaluation.json", "trigger-design": "ext_trigger_design.json",
}
# Statuses that must survive every handoff: a consumer of such an input carries the label.
STICKY_STATUSES = ["failed", "unvalidated", "preliminary", "synthetic", "asimov", "user-supplied",
                   "optimization-biased", "component-unclosed",  # these two since contracts 3.32.0 (R6b), appended
                   "illustrative"]  # since contracts 3.40.0: a structure-only encoding; no evidence clears it
# The two labels of contracts 3.32.0 may be dropped by a consumer only beside the matching evidence item of its
# assumption_ledger (result pass, action none, a resolvable evidence_ref; the publication gate checks the file).
LABEL_EVIDENCE = {"optimization-biased": "optimization-bias", "component-unclosed": "component-closure"}
# Statuses under which a statistical-result is not a result on data: the publication gate fails them (contracts 2.6.0).
NOT_OBSERVED_STATUSES = ("synthetic", "asimov")
NON_GAUSSIAN_KINDS = {"scale-envelope", "model-alternative", "truncation"}
UPGRADED = {"observed", "validated-in-scope"}
SHAPE_ERRORS = {"schema.type", "schema.any_of"}
AUC_ONLY = re.compile(r"^\s*(roc[\s_-]*)?auc(\s*\(?roc\)?)?\s*$", re.I)


def required_statuses(inputs) -> list[str]:
    """Sticky statuses any consumer of these inputs must carry (failed, synthetic, asimov, ...)."""
    found = {s for i in inputs for s in i.get("status", [])}
    return [s for s in STICKY_STATUSES if s in found]
EXPERIMENT_ONLY_FIELDS = {"selections", "backgrounds", "blinding", "detector", "response", "corrections", "period"}


def check_conventions(conv: dict, vocab: Vocabulary, rep: Report, path: str) -> None:
    for key in conv:
        if not (vocab.has("convention_keys", key) or NAMESPACED.match(key)):
            rep.add("warning", f"{path}.{key}", "conventions.unknown_key",
                    f"'{key}' is neither a core convention key nor namespaced '<ns>:<key>'; "
                    "the comparison gate will report it as not comparable unless a mapping is declared")


EDGE_TOL = 1e-12


def check_finite(value, rep: Report, path: str = "$") -> None:
    """NaN and +-Infinity are not numbers a contract can carry (JSON itself has no such values)."""
    if isinstance(value, float) and not math.isfinite(value):
        rep.add("error", path, "number.non_finite", f"{value!r} is not a finite number")
    elif isinstance(value, dict):
        for k, v in value.items():
            check_finite(v, rep, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            check_finite(v, rep, f"{path}[{i}]")


def _same_edges(a, b) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= EDGE_TOL * max(1.0, abs(y)) for x, y in zip(a, b))


def check_binned(b: dict, rep: Report, path: str, obs: dict | None = None) -> None:
    """Binned payload checks. With the observable: the payload's axes, shape and unit must be the observable's.
    One axis: `edges` equal the variable's edges. Several axes: `axes` lists the variable names in the observable's
    order, `values` is flattened row-major (last axis fastest) with one entry per cell, and `edges` repeats the first
    axis. A unit other than the observable's needs `unit_conversion` {from: observable unit, to, factor, justification}."""
    edges, values = b.get("edges", []), b.get("values", [])
    if any(e2 <= e1 for e1, e2 in zip(edges, edges[1:])):
        rep.add("error", f"{path}.edges", "binned.edges_not_increasing", "bin edges must be strictly increasing")
    variables = (obs or {}).get("variables") or []
    n_cells = max(len(edges) - 1, 0)
    if len(variables) > 1:
        names = [v.get("name") for v in variables]
        if "axes" not in b:
            rep.add("error", f"{path}.axes", "binned.axes_missing",
                    f"a {len(variables)}-dimensional observable needs 'axes' naming the payload's axis order {names}")
        elif b["axes"] != names:
            rep.add("error", f"{path}.axes", "binned.axes_mismatch", f"axes {b['axes']} differ from the observable's variables {names}")
        if all("edges" in v for v in variables):
            n_cells = math.prod(len(v["edges"]) - 1 for v in variables)
    if variables and "edges" in variables[0] and not _same_edges(edges, variables[0]["edges"]):
        rep.add("error", f"{path}.edges", "binned.edges_mismatch",
                f"payload edges {edges} differ from the observable's '{variables[0].get('name')}' edges {variables[0]['edges']}")
    if len(values) != n_cells:
        rep.add("error", f"{path}.values", "binned.length", f"{len(values)} values for {n_cells} bins")
    if obs is not None and "unit" in b and b["unit"] != obs.get("unit"):
        conv = b.get("unit_conversion") or {}
        f = conv.get("factor")
        traced = (conv.get("from") == obs.get("unit") and conv.get("to") == b["unit"] and conv.get("justification")
                  and isinstance(f, (int, float)) and not isinstance(f, bool) and math.isfinite(f) and f > 0)
        if not traced:
            rep.add("error", f"{path}.unit", "binned.unit_mismatch",
                    f"payload unit '{b['unit']}' differs from the observable unit '{obs.get('unit')}' without a traceable "
                    "unit_conversion {from, to, factor, justification}")
    for i, u in enumerate(b.get("uncertainties", [])):
        if "values" in u and len(u["values"]) != len(values):
            rep.add("error", f"{path}.uncertainties[{i}]", "binned.uncertainty_length",
                    f"uncertainty '{u.get('name')}' has {len(u['values'])} entries for {len(values)} bins")


def _level_text(text) -> str:
    return " ".join(re.sub(r"[-_]", " ", str(text).lower()).split())


# levels that nothing is unfolded to; "parameter" (3.38.0) is also an ordinary word ("impact parameter") in a definition
NO_UNFOLDING_TARGET = {"unfolded", "detector", "parameter"}


def unfolded_target(obs: dict, vocab: Vocabulary) -> str | None:
    """The target level an 'unfolded' observable declares: a level term (core or profile) outside
    NO_UNFOLDING_TARGET named in phase_space.definition (case, '-', '_' and spaces ignored), or None. The vocabulary says the
    target of 'unfolded' is declared separately; contracts 3.3.0 has no field for it, so the definition carries it."""
    ps = obs.get("phase_space")
    text = _level_text(ps.get("definition", "")) if isinstance(ps, dict) else ""
    for term in sorted(vocab.terms("levels") - NO_UNFOLDING_TARGET):
        if re.search(rf"(?<![a-z0-9]){re.escape(_level_text(term))}(?![a-z0-9])", text):
            return term
    return None


# contracts 3.30.0: the optional observable axis and the unit of its first variable
OBSERVABLE_AXIS_UNITS = {"rigidity": "GV", "ekn": "GeV/n", "energy": "GeV"}


def check_observable(obs: dict, vocab: Vocabulary, rep: Report, path: str) -> None:
    check_conventions(obs.get("conventions", {}), vocab, rep, f"{path}.conventions")
    if obs.get("level") == "unfolded" and unfolded_target(obs, vocab) is None:  # triage T36: a warning, no new field
        targets = ", ".join(sorted(vocab.terms("levels") - NO_UNFOLDING_TARGET))
        rep.add("warning", f"{path}.level", "observable.unfolded_target_undeclared",
                f"level 'unfolded' does not say which level it was unfolded to: name the target level ({targets}) in "
                "phase_space.definition, e.g. 'unfolded to particle-fiducial: ...'")
    for i, v in enumerate(obs.get("variables", [])):
        if "edges" in v and "points" in v:
            rep.add("error", f"{path}.variables[{i}]", "observable.edges_and_points", "give edges or points, not both")
    if obs.get("axis") in OBSERVABLE_AXIS_UNITS:  # contracts 3.30.0: a declared axis and its variable's unit agree
        first = (obs.get("variables") or [{}])[0]
        unit = first.get("unit") if isinstance(first, dict) else None
        if unit != OBSERVABLE_AXIS_UNITS[obs["axis"]]:
            rep.add("error", f"{path}.axis", "observable.axis_unit",
                    f"axis {obs['axis']!r} is measured in {OBSERVABLE_AXIS_UNITS[obs['axis']]}, the first variable is in "
                    f"{unit!r}; a conversion between axes goes through the shared kinematics module (P19)")
    if obs.get("bin_semantics") in ("unknown", "not-applicable", "not-provided"):
        rep.add("unresolved", f"{path}.bin_semantics", "observable.bin_semantics_missing",
                f"bin semantics '{obs['bin_semantics']}': a comparison cannot be made until it is known")
    if obs.get("bin_semantics") == "point" and any("edges" in v for v in obs.get("variables", [])):
        rep.add("warning", path, "observable.point_with_edges",
                "point semantics with bin edges: the comparison gate needs an explicit point-to-bin mapping")
    norm = obs.get("normalization", {})
    if norm.get("kind") in ("integrated-luminosity", "exposure", "protons-on-target", "target-exposure", "live-time") \
            and "value" not in norm and "ref" not in norm:
        rep.add("unresolved", f"{path}.normalization", "normalization.value_missing",
                f"normalization kind '{norm['kind']}' has no value or ref yet")


def _label_evidenced(ext: dict, label: str) -> bool:
    """The single exemption of status.not_propagated (contracts 3.32.0): a consumer drops optimization-biased or
    component-unclosed only with a ledger item optimization-bias / component-closure that passed, with nothing done
    about it and an evidence_ref (ref and sha256) the publication gate resolves; a self-declared item never does."""
    name = LABEL_EVIDENCE.get(label)
    items = ext.get("assumption_ledger") if isinstance(ext, dict) else None
    return bool(name) and isinstance(items, list) and any(
        isinstance(i, dict) and i.get("name") == name and i.get("result") == "pass" and i.get("action") == "none"
        and isinstance(i.get("evidence_ref"), dict) and i["evidence_ref"].get("ref") and i["evidence_ref"].get("sha256")
        for i in items)


def _rules(doc: dict, ext: dict, vocab: Vocabulary, rep: Report, strict: bool = False) -> None:
    t = doc.get("artifact_type")
    status = set(doc.get("status", []))
    inherited = {s for i in doc.get("inputs", []) for s in i.get("status", [])}
    for s in STICKY_STATUSES:
        if s in inherited and s not in status and not _label_evidenced(ext, s):
            rep.add("error", "$.status", "status.not_propagated", f"an input carries '{s}' but this artifact does not")
    if "observed" in status and ({"synthetic", "asimov"} & status):
        rep.add("error", "$.status", "status.conflict", "'observed' cannot be combined with 'synthetic' or 'asimov'")
    if "illustrative" in status and (UPGRADED & status):  # contracts 3.40.0
        rep.add("error", "$.status", "status.conflict", "'illustrative' cannot be combined with 'observed' or 'validated-in-scope'")

    if isinstance(ext.get("observable"), dict):
        check_observable(ext["observable"], vocab, rep, "$.extension.observable")

    if t == "measurement-spec":
        ids = [c.get("effect_id") for c in ext.get("corrections", [])]
        for dup in sorted({x for x in ids if ids.count(x) > 1}):
            rep.add("error", "$.extension.corrections", "measurement.duplicate_correction", f"effect '{dup}' applied twice")
        if strict or _at_least(doc.get("contract_version"), MEASUREMENT_SEMANTICS_FROM):
            _measurement_semantics(doc, ext, vocab, rep)
        _trigger_binding(doc, ext, rep)
    elif t == "response":
        both = set(ext.get("includes", [])) & set(ext.get("applied_separately", []))
        for x in sorted(both):
            rep.add("error", "$.extension", "response.double_counted", f"'{x}' is inside the matrix and applied separately")
        if ext.get("form") == "parametrized" and not ext.get("parametrization"):
            rep.add("error", "$.extension.parametrization", "response.parametrization_missing", "parametrized response needs a parametrization with validity range")
        if ext.get("form", "matrix") == "matrix" and not all(isinstance(ext.get(a), dict) for a in ("truth_axis", "reco_axis")):
            rep.add("error", "$.extension", "response.axes_missing", "a response matrix needs truth and reco axes")
        if ext.get("inefficiency") == "inside_matrix" and "efficiency" in ext.get("applied_separately", []):
            rep.add("error", "$.extension", "response.double_counted", "inefficiency inside the matrix and efficiency applied separately")
        if strict or _at_least(doc.get("contract_version"), RESPONSE_SEMANTICS_FROM):
            _response_semantics(ext, vocab, rep)
        if strict or _at_least(doc.get("contract_version"), RESPONSE_HARDENING_FROM):
            _response_hardening(ext, rep)
    elif t == "theory-spec":
        if doc.get("bindings", {}).get("experiments"):
            rep.add("error", "$.bindings.experiments", "theory.experiment_binding",
                    "a theory spec carries no experiment binding; bind data in a comparison spec")
        check_conventions(ext.get("conventions", {}), vocab, rep, "$.extension.conventions")
        for bad in sorted(EXPERIMENT_ONLY_FIELDS & set(ext)):
            rep.add("error", f"$.extension.{bad}", "theory.experiment_field", f"experiment field '{bad}' in a theory spec")
        if strict or _at_least(doc.get("contract_version"), THEORY_SEMANTICS_FROM):
            _theory_semantics(doc, ext, vocab, rep, strict or _at_least(doc.get("contract_version"), CRPROP_FROM))
    elif t == "prediction":
        for i, u in enumerate(ext.get("uncertainties", [])):
            if u.get("kind") in NON_GAUSSIAN_KINDS and u.get("gaussian") is True:
                rep.add("error", f"$.extension.uncertainties[{i}]", "uncertainty.auto_gaussian",
                        f"'{u['kind']}' must not be treated as Gaussian without a hep-theory prescription")
        if isinstance(ext.get("values"), dict):
            check_binned(ext["values"], rep, "$.extension.values", ext.get("observable"))
        rp: Any = ext.get("representation")
        need = {"numerical": "values", "grid": "values", "symbolic": "expression"}.get(rp)
        if need and not ext.get(need):
            rep.add("error", f"$.extension.{need}", "prediction.payload_missing",
                    f"a {rp} prediction needs '{need}' (numbers kept elsewhere: reference them and use a metadata record)")
        if strict or _at_least(doc.get("contract_version"), THEORY_SEMANTICS_FROM):
            _theory_semantics(doc, ext, vocab, rep)
        if strict or _at_least(doc.get("contract_version"), MODULATION_FROM):
            _modulation_rules(ext, rep)
    elif t == "dataset-record":
        if isinstance(ext.get("data"), dict):
            check_binned(ext["data"], rep, "$.extension.data", ext.get("observable"))
            if ext.get("status") in ("published", "preliminary") and not ext.get("source_evidence_ids"):
                rep.add("error", "$.extension.source_evidence_ids", "dataset.values_without_provenance",
                        "published/preliminary values need source evidence IDs")
        if ext.get("status") == "synthetic":
            if "synthetic" not in status:
                rep.add("error", "$.status", "dataset.synthetic_unlabeled", "synthetic dataset must carry the 'synthetic' status")
            if "synthetic" not in ext.get("dataset_id", ""):
                rep.add("error", "$.extension.dataset_id", "dataset.synthetic_unlabeled", "synthetic dataset id must contain 'synthetic'")
        if ext.get("status") == "simulated":
            _simulated_dataset(doc, ext, status, rep)
        if ext.get("covariance", {}).get("status") == "present" and not ext["covariance"].get("ref"):
            rep.add("error", "$.extension.covariance", "dataset.covariance_ref", "covariance marked present needs a ref")
    elif t == "statistical-result":
        p: Any = ext.get("paradigm")
        needed = {"frequentist": ["test_statistic", "construction", "coverage"],
                "bayesian": ["priors", "sampler", "convergence"]}.get(p, [])
        for k in needed:
            if not ext.get(k):
                rep.add("error", f"$.extension.{k}", "stats.paradigm_incomplete", f"{p} result requires '{k}'")
        wrong = {"frequentist": ["priors", "sampler"], "bayesian": ["construction", "test_statistic"]}.get(p, [])
        for k in wrong:
            if k in ext:
                rep.add("error", f"$.extension.{k}", "stats.paradigm_mislabeled", f"'{k}' does not belong to a {p} result")
        if ext.get("fit_status") == "failed" and "failed" not in status:
            rep.add("error", "$.status", "status.failed_unlabeled", "failed fit must carry the 'failed' status")
        sig = ext.get("significance")
        if isinstance(sig, dict) and isinstance(sig.get("scan"), dict) and sig.get("global_p") is None:
            rep.add("unresolved", "$.extension.significance.global_p", "stats.lee_missing",
                    "a scan reports a local significance only: add the global p-value and its trials_method")
        rhat = _max_rhat(ext.get("convergence"))
        if p == "bayesian" and rhat is not None and rhat > RHAT_MAX and ext.get("fit_status") == "converged":
            # an error from contract 1.1.0 on; a 1.0.0 artifact keeps its old outcome and gets a warning
            level = "error" if _at_least(doc.get("contract_version"), "1.1.0") else "warning"
            rep.add(level, "$.extension.fit_status", "stats.convergence_mismatch",
                    f"declared R-hat {rhat:g} exceeds {RHAT_MAX} but fit_status is 'converged'; use "
                    "'converged-with-warnings' or 'failed'")
    elif t == "computational-run":
        if ext.get("exit_status", 0) != 0 and "failed" not in status:
            rep.add("error", "$.status", "status.failed_unlabeled", "non-zero exit status must carry 'failed'")
        if strict or _at_least(doc.get("contract_version"), GEANT4_UPGRADE_FROM):
            _study_upgrade(doc, ext, status, rep, a1=_geant4_a1(doc, status, strict),
                           b2=strict or _at_least(doc.get("contract_version"), GEANT4_B2_FROM))
        if isinstance(ext.get("simulation"), dict) and (strict or _at_least(doc.get("contract_version"), GEANT4_A1_FROM)):
            _evidence_role(ext["simulation"], rep)
        if "search_summary" in ext and (strict or _at_least(doc.get("contract_version"), SEARCH_SUMMARY_FROM)):
            _search_summary(doc, ext, rep)
    elif t == "ml-artifact":
        if not ext.get("splits", {}).get("grouping_key"):
            rep.add("error", "$.extension.splits.grouping_key", "ml.no_grouping", "splits need a grouping key (leakage control)")
        dv = ext.get("downstream_validation", [])
        if not dv:
            rep.add("unresolved", "$.extension.downstream_validation", "ml.no_downstream_validation",
                    "no downstream validation yet: a model is not usable in an analysis until it is validated there")
        elif all(AUC_ONLY.search(str(v.get("metric", v) if isinstance(v, dict) else v)) for v in dv):
            rep.add("error", "$.extension.downstream_validation", "ml.auc_only",
                    "AUC alone is insufficient: add calibration, working-point efficiency, or data/simulation agreement in the analysis region")
        if ext.get("task") == "surrogate" and not ext.get("training_domain"):
            rep.add("error", "$.extension.training_domain", "ml.no_training_domain", "a surrogate needs its training domain to detect extrapolation")
        if strict or _at_least(doc.get("contract_version"), ML_SEMANTICS_FROM):
            _ml_semantics(ext, rep)
        if strict or _at_least(doc.get("contract_version"), ML_SEMANTICS_V2_FROM):
            _ml_semantics_v2(doc, ext, vocab, rep, native=_at_least(doc.get("contract_version"), ML_SEMANTICS_V2_FROM))
    elif t == "communication":
        from contracts.communication import validate_extension  # lazy: communication imports this module's constants
        validate_extension(doc, vocab, rep)
    elif t == "literature-record":
        _literature_semantics(ext, rep)
    elif t == "trigger-design":  # contracts 3.40.0: rules TD0 to TD13
        from contracts.trigger_design import validate_extension as validate_trigger_design
        validate_trigger_design(doc, rep)


def _literature_semantics(ext: dict, rep: Report) -> None:
    """literature-record (contracts 2.13.0): the record's sources and claims are keyed by their own ids and still pass
    the evidence-ledger check (core.evidence.ledger) they were imported under; dates are judged at the record's
    creation date, so a record does not age into failure."""
    from core.evidence.ledger import check_ledger
    sources, claims = ext.get("sources") or {}, ext.get("claims") or {}
    for kind, table in (("source", sources), ("claim", claims)):
        for key, entry in table.items():
            if isinstance(entry, dict) and entry.get("id") != key:
                rep.add("error", f"$.extension.{kind}s.{key}", f"literature.{kind}_key_mismatch",
                        f"{kind} keyed '{key}' has id {entry.get('id')!r}; a record keys each {kind} by its own id")
    try:
        created = date.fromisoformat(str(ext.get("created")))
    except ValueError:
        created = None
    ledger = check_ledger(list(sources.values()), list(claims.values()), today=created)
    for e in ledger.get("errors", []):
        rep.add("error", f"$.extension ({e.get('where')})", "literature.ledger_invalid",
                f"{e.get('code')}: {e.get('message')} (the evidence-ledger rules of core/evidence/ledger.py)")


RHAT_MAX = 1.01  # [Proposal] threshold for stats.convergence_mismatch
GEANT4_UPGRADE_FROM = "3.1.0"  # Geant4 phase-2 rules (study record upgrade, evidence records) apply from this version
GEANT4_A1_FROM = "3.13.0"  # CV-A1 (Geant4 correctness sci-fix): benchmark table, kind and per-benchmark scope, isolation
# CV-B2 (Geant4 program B2): verification, regression and tracking-reference benchmarks, the regression role, the
# transitive processing chain of simulated tables, the F4 qualification path of detector-level studies (B2.8, D0). It
# shares the unreleased contracts 3.13.0 with CV-A1 and CV-C1 (the number is fixed at release in merge order).
GEANT4_B2_FROM = "3.13.0"
# CV-A1: benchmark -> validation class (the value a record's grade must have), the observable kinds it supports and its
# scope dimensions (categorical or interval). Only reference and setup-matched benchmarks upgrade; the record never
# declares a class, kind or dimension. Entries are added in later contract versions.
_SLAB_SCOPE = (("particle", "categorical"), ("material", "categorical"), ("energy_MeV", "interval"),
               ("thickness_mm", "interval"))
GEANT4_BENCHMARKS: dict[str, dict[str, Any]] = {
    "stopping-power": {"class": "reference", "kinds": ("stopping-power",), "scope": _SLAB_SCOPE},
    "range": {"class": "reference", "kinds": ("range",), "scope": _SLAB_SCOPE},
    "thin-layer-mpv": {"class": "reference", "kinds": ("most-probable-value",), "scope": _SLAB_SCOPE},
    "thin-layer-width": {"class": "sanity", "kinds": ("thin-layer-width",), "scope": _SLAB_SCOPE},
    "multiple-scattering": {"class": "sanity", "kinds": (), "scope": ()},
    "em-shower-shape": {"class": "sanity", "kinds": (), "scope": ()},
    "shower-containment": {"class": "sanity", "kinds": (), "scope": ()},
    "longitudinal-profile": {"class": "setup-matched", "kinds": ("shower-maximum",),
                             "scope": (("particle", "categorical"), ("energy_MeV", "interval"),
                                       ("target_geometry_sha256", "target-hash"))},
    # T-HADBENCH: the mean response of a sampling calorimeter against a published parametrisation of the same setup
    "hadronic-response": {"class": "setup-matched", "kinds": ("hadronic-response",),
                          "scope": (("particle", "categorical"), ("energy_MeV", "interval"),
                                    ("target_geometry_sha256", "target-hash"))},
    "published-data": {"class": "interface", "kinds": (), "scope": ()},
    # CV-B2 (B2.7): verification benchmarks are conditions of the F4 qualification path, never upgrade evidence on
    # their own; each covers the declared-scope key it is matched by (a hash: equality)
    "field-propagation": {"class": "verification", "kinds": (), "scope": (("field_configuration_sha256", "hash"),)},
    "field-propagation-muon": {"class": "sanity", "kinds": (), "scope": ()},
    "material-definition": {"class": "verification", "kinds": (),
                            "scope": (("geometry_sha256", "hash"), ("realization_sha256", "hash"))},
    "reco-closure": {"class": "verification", "kinds": (), "scope": (("reco_spec_sha256", "hash"),)},
    "tof-beta": {"class": "verification", "kinds": (), "scope": ()},
    "tof-layer-consistency": {"class": "verification", "kinds": (), "scope": ()},
    "sampling-fraction": {"class": "sanity", "kinds": (), "scope": ()},
    "multiple-scattering-reference": {"class": "reference", "kinds": ("tracking-resolution",),
                                      "scope": (("particle", "categorical"), ("material", "categorical"),
                                                ("thickness_x0", "interval"), ("rigidity_GV", "interval"))},
    "ms-tail-reference": {"class": "reference", "kinds": ("charge-confusion",),
                          "scope": (("particle", "categorical"), ("material", "categorical"),
                                    ("thickness_x0", "interval"), ("rigidity_GV", "interval"))},
    "regression-comparison": {"class": "regression", "kinds": (), "scope": ()},
}
GEANT4_UPGRADING_CLASSES = ("reference", "setup-matched")
# CV-B2 (B2.8, D0 decided 2026-10-24): a detector-level study of these kinds is upgradable only when every condition
# holds, each matched to the study by its own declared-scope keys: the three verifications passed for the same
# realized geometry, field configuration and reco spec, and the kind's reference benchmark passed with its control
# caught and its scope covering the study's (multiple-scattering-reference qualifies the resolution core only; charge
# confusion needs the tail benchmark, D0-b)
GEANT4_QUALIFICATION = {
    "tracking-resolution": ("material-definition", "field-propagation", "reco-closure", "multiple-scattering-reference"),
    "charge-confusion": ("material-definition", "field-propagation", "reco-closure", "ms-tail-reference"),
}

# CV-C1 (geant4 program C1.6): the search_summary rules of a search run apply natively from this contract version. The
# number is the placeholder of the stage; it is fixed at release in merge order (all CV-* numbers are >= 3.13.0).
SEARCH_SUMMARY_FROM = "3.13.0"
SEARCH_SEED_RULE_FROM = "3.13.0"  # CV-C2 (Geant4 program C2.6): evaluations never reuse a Geant4 search seed


def _search_summary(doc: dict, ext: dict, rep: Report) -> None:
    """CV-C1: the search_summary of evaluate_design.py search (contracts/schemas/design_search_summary.json) and its
    cross-field rules: every front and finalist index names a point, a finalist is on the record before any expand,
    a points file is listed with its hash in output_hashes, and a search run declares no evaluation of its own."""
    s = ext.get("search_summary")
    if not isinstance(s, dict):
        rep.add("error", "$.extension.search_summary", "search.malformed", "search_summary is an object")
        return
    before = len(rep.errors)
    validate(s, "design_search_summary.json", None, rep, "$.extension.search_summary")
    if len(rep.errors) > before:
        return
    indices = [p["index"] for p in s["points"]]
    if len(set(indices)) != len(indices):
        rep.add("error", "$.extension.search_summary.points", "search.point_duplicate", "point indices are unique")
    pf = s.get("points_file")
    known = set(indices)
    if isinstance(pf, dict):
        if (ext.get("output_hashes") or {}).get(pf["ref"]) != pf["sha256"]:
            rep.add("error", "$.extension.search_summary.points_file", "search.points_file_unlisted",
                    "the points file is listed with its sha256 in output_hashes")
        known |= set(range(pf["count"]))
    for key in ("front", "finalists"):
        for k, item in enumerate(s[key]):
            idx = item["index"] if isinstance(item, dict) else item
            if idx not in known:
                rep.add("error", f"$.extension.search_summary.{key}[{k}]", "search.unknown_point",
                        f"{key} names point {idx}, which the search did not record")
    for k, f in enumerate(s["finalists"]):
        if f["index"] not in set(indices):
            rep.add("error", f"$.extension.search_summary.finalists[{k}]", "search.finalist_not_inline",
                    "a finalist's point is kept in points (expand reads it from there)")
    if any(k in ext for k in ("verdict", "ranking", "pareto")) or any(
            k in s for k in ("verdict", "verdicts", "ranking", "pareto", "recommended")):
        rep.add("error", "$.extension.search_summary", "search.verdict_written",
                "a search proposes candidates only: verdicts, ranking and Pareto fronts are derived by contracts/design.py")


def _bench(name) -> dict[str, Any]:
    """The contracts-table entry of a benchmark name ({} for an unknown or non-string name)."""
    return GEANT4_BENCHMARKS.get(name, {}) if isinstance(name, str) else {}
GEANT4_HASH_SCHEMES = ("spec-v1", "tree-v1")
VACUUM_DENSITY_G_CM3 = 1e-20  # a world material below this density is vacuum (A1.3), like G4_Galactic


def _hexed(v):
    """Numbers as float.hex() (spec-v1 normal form), recursively; booleans and strings unchanged."""
    if isinstance(v, bool) or isinstance(v, str) or v is None:
        return v
    if isinstance(v, (int, float)):
        return float(v).hex()
    if isinstance(v, dict):
        return {k: _hexed(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_hexed(x) for x in v]
    return v


def geant4_spec_v1(sim: dict, target_slabs) -> dict:
    """CV-A1 (A1.3): configuration and target hash of a layered_sim run from its run record's extension.simulation
    (spec/1 geometry and materials), never from user input. The target is the named slabs (absorbers included); the
    spec-v1 normal form lists the target's placements in order (repeats one by one) with thickness, transverse size,
    material name and declared composition, numbers as float.hex(); the hash is the sha256 of its JSON (sorted keys,
    no whitespace). isolated: the world is vacuum (G4_Galactic or density < 1e-20 g/cm3) and every placement other
    than the world belongs to the target (spec/1 has no field); otherwise embedded. Raises ValueError on a target
    that names no placement."""
    geo = sim.get("geometry") if isinstance(sim, dict) else None
    if not isinstance(geo, dict) or not isinstance(geo.get("layers"), list):
        raise ValueError("the run record has no extension.simulation.geometry.layers (spec/1)")
    mats = {m["name"]: m for m in sim.get("materials") or [] if isinstance(m, dict) and "name" in m}
    placements = [s for layer in geo["layers"] for _ in range(int(layer.get("repeat", 1)))
                  for s in layer.get("slabs") or []]
    names = {s.get("name") for s in placements}
    targets = set(target_slabs or [])
    if not targets or not targets <= names:
        raise ValueError(f"target slabs {sorted(targets)} are not all placements of the run ({sorted(names)})")

    def entry(s):
        comp = {k: v for k, v in mats.get(s.get("material"), {}).items() if k not in ("name", "source")}
        return {"name": s.get("name"), "material": s.get("material"), "thickness_mm": s.get("thickness_mm"),
                "lateral_mm": geo.get("lateral_mm"), "shift_mm": s.get("shift_mm", 0.0), "composition": comp}
    normal = [_hexed(entry(s)) for s in placements if s.get("name") in targets]
    world = (geo.get("world") or {}).get("material")
    vacuum = world == "G4_Galactic" or (world in mats and isinstance(mats[world].get("density_g_cm3"), (int, float))
                                        and mats[world]["density_g_cm3"] < VACUUM_DENSITY_G_CM3)
    isolated = vacuum and names <= targets and not sim.get("field")
    return {"configuration": "isolated" if isolated else "embedded", "hash_scheme": "spec-v1",
            "target_slabs": sorted(targets), "world_material": world,
            "target_geometry_sha256": hashlib.sha256(json.dumps(normal, sort_keys=True, separators=(",", ":"))
                                                     .encode("utf-8")).hexdigest()}


def _sha_json(doc) -> str:
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _geometry_tree(effective_config: dict) -> dict:
    geo = (effective_config.get("geometry") or {}).get("tree") if isinstance(effective_config, dict) else None
    if not isinstance(geo, dict) or not isinstance(geo.get("placements"), list) or not geo["placements"]:
        raise ValueError("the effective config has no geometry tree (geometry.tree with placements; a probe that "
                         "recorded nothing cannot derive a configuration)")
    return geo


def _mat_physics(m: dict | None) -> dict | None:
    """Material physics content (tree-v1): composition and density as resolved, never the material or element name."""
    if m is None:
        return None
    return {"density_g_cm3": m.get("density_g_cm3"), "state": m.get("state"), "temperature_K": m.get("temperature_K"),
            "pressure_Pa": m.get("pressure_Pa"), "mean_excitation_energy_eV": m.get("mean_excitation_energy_eV"),
            "elements": sorted(([e.get("z"), e.get("a_g_mole"), e.get("mass_fraction")] for e in m.get("elements") or []),
                               key=lambda x: json.dumps(x))}


_IDENTITY = ["0x1.0000000000000p+0", "0x0.0p+0", "0x0.0p+0", "0x0.0p+0", "0x1.0000000000000p+0", "0x0.0p+0",
             "0x0.0p+0", "0x0.0p+0", "0x1.0000000000000p+0"]


def _rot(r) -> list[float]:
    return [float.fromhex(x) for x in (r or _IDENTITY)]


def _matmul(a: list[float], b: list[float]) -> list[float]:
    return [sum(a[3 * i + k] * b[3 * k + j] for k in range(3)) for i in range(3) for j in range(3)]


def _apply(r: list[float], v: list[float]) -> list[float]:
    return [sum(r[3 * i + k] * v[k] for k in range(3)) for i in range(3)]


def _transpose(r: list[float]) -> list[float]:
    return [r[3 * j + i] for i in range(3) for j in range(3)]


def geant4_tree_v1(effective_config: dict, target_slabs) -> dict:
    """CV-A1 (A1.3) with A2.4's tree-v1: configuration and target hash of a Geant4 run from its effective config's
    geometry tree (the flat list a g4sim probe records: logical volumes, placements with their mother logical volume,
    materials as resolved; numbers as float.hex() strings). Physics content only: solid type and parameters, material
    composition and density, transform relative to the mother, attached field; volume, material and element names and
    copy numbers are not hashed (they go into naming_sha256). Daughters of one mother are in canonical order (by
    translation, then solid, then material, compared as hex strings; full ties by copy number, counted in
    canonical_ties). The target is the set of placements whose logical volume is named in target_slabs (outermost
    only, each with its subtree), in canonical order, with transforms relative to the first of them in that order
    (quantized to 1 nm and 1e-12, so the rounding of the subtraction cannot matter), so moving the whole target leaves
    the hash unchanged; tree_sha256 hashes the whole tree the same way. isolated: the
    world material is vacuum (density < 1e-20 g/cm3, as G4_Galactic), no field is attached anywhere, and every
    placement other than the world lies in a target subtree; otherwise embedded. With target_slabs None only the tree
    hashes are returned. Raises ValueError on a missing tree or a target that names no placement."""
    geo = _geometry_tree(effective_config)
    lvs = {lv["id"]: lv for lv in geo.get("logical_volumes") or []}
    mats = {m["name"]: m for m in geo.get("materials") or []}
    daughters: dict = {}
    roots = []
    for p in geo["placements"]:
        if p.get("mother_logical") is None:
            roots.append(p)
        else:
            daughters.setdefault(p["mother_logical"], []).append(p)
    if len(roots) != 1:
        raise ValueError(f"the geometry tree needs exactly one world placement, found {len(roots)}")
    targets = set(target_slabs or [])
    names = {lvs[p["logical"]]["name"] for p in geo["placements"] if p.get("mother_logical") is not None}
    if target_slabs is not None and (not targets or not targets <= names):
        raise ValueError(f"target slabs {sorted(targets)} are not all placements of the run ({sorted(names)})")
    ties, counting = [0], [True]

    def lv_physics(p) -> dict:
        lv = lvs[p["logical"]]
        solid = {k: v for k, v in (lv.get("solid") or {}).items() if k != "gap"}
        return {"solid": solid, "material": _mat_physics(mats.get(lv.get("material"))), "field": lv.get("field"),
                "kind": p.get("kind"), "replication": p.get("replication")}

    def ordered(ps: list) -> list:
        def key(p):
            ph = lv_physics(p)
            return (json.dumps(p.get("translation_mm")), json.dumps(ph["solid"], sort_keys=True),
                    json.dumps(ph["material"], sort_keys=True))
        out = sorted(ps, key=lambda p: (key(p), p.get("copy_number", 0)))
        if counting[0]:  # counted once, while the whole tree is built
            ties[0] += sum(1 for a, b in zip(out, out[1:]) if key(a) == key(b))
        return out

    def node(p, translation, rotation) -> dict:
        return {**lv_physics(p), "translation_mm": translation, "rotation": rotation,
                "daughters": [node(d, d.get("translation_mm"), d.get("rotation"))
                              for d in ordered(daughters.get(p["logical"], []))]}

    def naming(p) -> list:
        return [[p.get("name"), p.get("copy_number"), lvs[p["logical"]]["name"]]] + [
            x for d in ordered(daughters.get(p["logical"], [])) for x in naming(d)]

    world = roots[0]
    tree = node(world, world.get("translation_mm"), world.get("rotation"))
    counting[0] = False
    if target_slabs is None:  # the tree hashes only (the effective config's geometry block)
        return {"hash_scheme": "tree-v1", "tree_sha256": _sha_json(tree), "naming_sha256": _sha_json(naming(world)),
                "canonical_ties": ties[0]}
    # target instances with their global transforms (outermost target placements only)
    found, outside = [], [0]

    def walk(p, t, r, inside):
        lp = [float.fromhex(x) for x in p.get("translation_mm") or ["0x0.0p+0"] * 3]
        gt = [a + b for a, b in zip(t, _apply(r, lp))]
        gr = _matmul(r, _rot(p.get("rotation")))
        is_target = p is not world and lvs[p["logical"]]["name"] in targets and not inside
        if is_target:
            found.append((p, gt, gr))
        elif p is not world and not inside:
            outside[0] += 1
        for d in daughters.get(p["logical"], []):
            walk(d, gt, gr, inside or is_target)
    walk(world, [0.0, 0.0, 0.0], _rot(None), False)

    def rel(item, ref) -> dict:
        # quantized (translations to 1 nm, rotation elements to 1e-12) so that the rounding of the subtraction does not
        # make a moved target look different
        p, gt, gr = item
        _, rt, rr = ref
        inv = _transpose(rr)
        t = [float(round(x * 1e6)) / 1e6 + 0.0 for x in _apply(inv, [a - b for a, b in zip(gt, rt)])]
        r = [float(round(x * 1e12)) / 1e12 + 0.0 for x in _matmul(inv, gr)]
        rh = None if [x.hex() for x in r] == _IDENTITY else [x.hex() for x in r]
        return node(p, [x.hex() for x in t], rh)
    # the reference is the target placement with the smallest global translation, compared numerically (an order
    # a common shift of the whole target keeps)
    by_abs = sorted(found, key=lambda it: (tuple(it[1]), it[0].get("copy_number", 0)))
    target_nodes = sorted((rel(it, by_abs[0]) for it in by_abs),
                          key=lambda n: json.dumps(n, sort_keys=True))
    wmat = mats.get(lvs[world["logical"]].get("material")) or {}
    density = float.fromhex(wmat["density_g_cm3"]) if isinstance(wmat.get("density_g_cm3"), str) else None
    vacuum = density is not None and density < VACUUM_DENSITY_G_CM3
    field = bool((geo.get("global_field") or {}).get("present")) or any(
        (lv.get("field") or {}).get("present") for lv in lvs.values())
    isolated = vacuum and outside[0] == 0 and not field
    return {"configuration": "isolated" if isolated else "embedded", "hash_scheme": "tree-v1",
            "target_slabs": sorted(targets), "world_material": wmat.get("name"),
            "target_geometry_sha256": _sha_json(target_nodes), "tree_sha256": _sha_json(tree),
            "naming_sha256": _sha_json(naming(world)), "canonical_ties": ties[0]}


def geant4_tree_thickness_mm(effective_config: dict) -> dict:
    """{logical volume name: thickness along x in mm} of every box placed below the world (twice its x half-length,
    A2.6: the thin-layer rule's minimum thickness from the effective config's geometry tree)."""
    geo = _geometry_tree(effective_config)
    lvs = {lv["id"]: lv for lv in geo.get("logical_volumes") or []}
    out: dict = {}
    for p in geo["placements"]:
        if p.get("mother_logical") is None:
            continue
        lv = lvs[p["logical"]]
        par = (lv.get("solid") or {}).get("parameters") or {}
        if (lv.get("solid") or {}).get("type") == "G4Box" and "half_x_mm" in par:
            out[lv["name"]] = 2 * float.fromhex(par["half_x_mm"])
    return out


def geant4_configuration(sim: dict, target_slabs, hash_scheme: str) -> dict:
    """The configuration of a run record's extension.simulation by the given scheme: spec-v1 from spec/1 (records
    before A2 and every A1 record), tree-v1 from the effective config's geometry (records from adapter 0.2.0)."""
    if hash_scheme == "spec-v1":
        return geant4_spec_v1(sim, target_slabs)
    if hash_scheme == "tree-v1":
        ec = (sim or {}).get("effective_config")
        if not isinstance(ec, dict):
            raise ValueError("the run record has no extension.simulation.effective_config (tree-v1 needs adapter 0.2.0)")
        return geant4_tree_v1(ec, target_slabs)
    raise ValueError(f"unknown hash_scheme {hash_scheme!r} (one of {list(GEANT4_HASH_SCHEMES)})")


def _configuration(b: dict, i: int, rep: Report) -> None:
    """CV-A1 (A1.3): a counted reference benchmark ran on an isolated target with its configuration derived from a
    named run record; a counted setup-matched one also has the target hash and scheme of its measured configuration."""
    where = f"$.extension.study.benchmarks[{i}]"
    basis = b.get("configuration_basis")
    if not isinstance(basis, dict) or not basis.get("artifact_id") or not basis.get("sha256"):
        rep.add("error", f"{where}.configuration_basis", "geant4.configuration_missing",
                f"{b.get('benchmark')} counts for the upgrade but names no run record its configuration is derived from")
        return
    if b.get("configuration") != "isolated":
        rep.add("error", f"{where}.configuration", "geant4.benchmark_not_isolated",
                f"{b.get('benchmark')} counts for the upgrade but its target is {b.get('configuration')!r}, not isolated")
    sha, scheme = b.get("target_geometry_sha256"), b.get("hash_scheme")
    if not (isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{64}", sha)) or scheme not in GEANT4_HASH_SCHEMES:
        rep.add("error", f"{where}.target_geometry_sha256", "geant4.configuration_missing",
                f"{b.get('benchmark')} needs target_geometry_sha256 and a hash_scheme of {list(GEANT4_HASH_SCHEMES)}")
    if _bench(b.get("benchmark")).get("class") == "setup-matched":
        m = b.get("measured_configuration") or {}
        if m.get("target_geometry_sha256") != sha or m.get("hash_scheme") != scheme:
            rep.add("error", f"{where}.measured_configuration", "geant4.setup_mismatch",
                    f"{b.get('benchmark')} is setup-matched: its target hash and scheme ({sha}, {scheme}) must equal "
                    f"the measured configuration's ({m.get('target_geometry_sha256')}, {m.get('hash_scheme')})")


GEANT4_EVIDENCE_ROLES = ("trial", "nominal", "scan", "control", "variation", "calibration",
                         "regression", "search")  # CV-A1; CV-B2 adds regression (B2.7); CV-C2 adds search (C2.2)
GEANT4_SEED_SCHEMES = ("hash-v1", "legacy")


def _evidence_role(sim: dict, rep: Report) -> None:
    """CV-A1 (A1.4): a run record's evidence role is from the enum (the field is evidence_role, not role: a study
    record's evidence_records[].role means something else), and its seed scheme is hash-v1 (with the logical-run seed)
    or legacy."""
    role = sim.get("evidence_role")
    if role is not None and role not in GEANT4_EVIDENCE_ROLES:
        rep.add("error", "$.extension.simulation.evidence_role", "geant4.evidence_role_unknown",
                f"evidence role {role!r} is not one of {list(GEANT4_EVIDENCE_ROLES)}")
    scheme = sim.get("seed_scheme")
    if scheme is not None and scheme not in GEANT4_SEED_SCHEMES:
        rep.add("error", "$.extension.simulation.seed_scheme", "geant4.seed_scheme_unknown",
                f"seed scheme {scheme!r} is not one of {list(GEANT4_SEED_SCHEMES)}")
    group = sim.get("seed_group")  # CV-C2 (C2.1): the declared seed_group whose runs share S
    if group is not None and not (isinstance(group, str) and group and scheme == "hash-v1"):
        rep.add("error", "$.extension.simulation.seed_group", "geant4.seed_scheme_unknown",
                "seed_group is a non-empty string on a hash-v1 run (its runs share the logical-run seed)")
    if scheme == "hash-v1" and not (isinstance(sim.get("logical_run_seed"), int)
                                    and 1 <= sim["logical_run_seed"] <= 2 ** 31 - 1):
        rep.add("error", "$.extension.simulation.logical_run_seed", "geant4.seed_scheme_unknown",
                "seed scheme hash-v1 needs logical_run_seed in [1, 2^31 - 1]")


def _geant4_a1(doc: dict, status: set, strict: bool) -> bool:
    """CV-A1 rules apply natively from GEANT4_A1_FROM; an older record is constrained only under --strict, and then
    only when it carries validated-in-scope."""
    return _at_least(doc.get("contract_version"), GEANT4_A1_FROM) or (strict and "validated-in-scope" in status)


def _benchmark_table(study, rep: Report) -> None:
    """CV-A1 (D2): every embedded benchmark result names a benchmark of GEANT4_BENCHMARKS and its grade (and class,
    when given) is the table's class; a record that declares another is refused."""
    for i, b in enumerate(study.get("benchmarks", []) if isinstance(study, dict) else []):
        if not isinstance(b, dict):
            continue
        name = b.get("benchmark")
        if name not in GEANT4_BENCHMARKS:
            rep.add("error", f"$.extension.study.benchmarks[{i}].benchmark", "geant4.benchmark_unknown",
                    f"benchmark {name!r} is not in the contracts table ({sorted(GEANT4_BENCHMARKS)})")
            continue
        cls = GEANT4_BENCHMARKS[name]["class"]
        for key in ("grade", "class"):
            if (key == "grade" or key in b) and b.get(key) != cls:
                rep.add("error", f"$.extension.study.benchmarks[{i}].{key}", "geant4.benchmark_class_mismatch",
                        f"{name} has the class {cls!r} in the contracts table, not {b.get(key)!r}")


def _upgrading(b: dict, a1: bool) -> bool:
    """Whether a benchmark result can count for an upgrade: by the table's class under CV-A1, else by its own grade."""
    if a1:
        return _bench(b.get("benchmark")).get("class") in GEANT4_UPGRADING_CLASSES
    return b.get("grade") == "reference"


def _scope_inside(declared: dict, bench: dict, benchmark: str | None = None, a1: bool = False) -> list[str]:
    """Where a declared scope leaves a benchmark's scope (particle, material, energy and thickness ranges). CV-A1
    (a1): the declared observable_kind must be one of the kinds the benchmark supports, and every scope dimension of
    the benchmark (GEANT4_BENCHMARKS) must be declared and inside (_scope_dimensions)."""
    out = []
    if a1:
        kinds = _bench(benchmark).get("kinds", ())
        kind = declared.get("observable_kind")
        if kind is None:
            out.append("the declared scope has no observable_kind")
        elif kind not in kinds:
            out.append(f"observable kind {kind!r} is not one {benchmark} supports ({list(kinds)})")
        return out + _scope_dimensions(declared, bench, _bench(benchmark).get("scope", ()))
    for k in ("particle", "material"):
        if declared.get(k) is not None and bench.get(k) is not None and declared[k] != bench[k]:
            out.append(f"{k} {declared[k]!r} is not the benchmark's {bench[k]!r}")
    for k in ("energy_MeV", "thickness_mm"):
        d, b = declared.get(k), bench.get(k)
        if b is None or d is None:
            if d is not None:
                out.append(f"{k}: the benchmark states none")
            continue
        lo, hi = (d, d) if isinstance(d, (int, float)) else (d[0], d[-1])
        blo, bhi = (b, b) if isinstance(b, (int, float)) else (b[0], b[-1])
        if lo < blo * (1 - 1e-9) or hi > bhi * (1 + 1e-9):
            out.append(f"{k} {d} is outside the benchmarked {b}")
    return out


def _interval(v) -> tuple[float, float] | None:
    """A scalar is [v, v]; a list or pair is [first, last]; anything else is no interval."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v), float(v)
    if isinstance(v, (list, tuple)) and v and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        return float(min(v)), float(max(v))
    return None


def _scope_dimensions(declared: dict, bench: dict, dims) -> list[str]:
    """CV-A1: every dimension the benchmark has must be declared and lie inside the benchmark's: categorical by set
    inclusion, interval by interval inclusion (relative slack 1e-9), the target hash by equality with the same
    hash_scheme. A dimension missing from the declaration, or a benchmark that states none, is outside."""
    out = []
    for k, kind in dims:
        d, b = declared.get(k), bench.get(k)
        if d is None:
            out.append(f"the declared scope has no {k} (every dimension of the benchmark is required)")
            continue
        if b is None:
            out.append(f"{k}: the benchmark states none")
            continue
        if kind == "categorical":
            ds = set(d) if isinstance(d, (list, tuple)) else {d}
            bs = set(b) if isinstance(b, (list, tuple)) else {b}
            if not ds <= bs:
                out.append(f"{k} {sorted(map(str, ds - bs))} is not in the benchmark's {sorted(map(str, bs))}")
        elif kind == "interval":
            di, bi = _interval(d), _interval(b)
            if di is None or bi is None:
                out.append(f"{k}: {d!r} or the benchmark's {b!r} is not a number or range")
            elif di[0] < bi[0] - 1e-9 * abs(bi[0]) or di[1] > bi[1] + 1e-9 * abs(bi[1]):
                out.append(f"{k} {d} is outside the benchmarked {b}")
        elif kind == "hash":  # CV-B2: a key matched by equality (a field configuration, reco spec or geometry hash)
            if d != b:
                out.append(f"{k} {d} is not the benchmark's {b}")
        elif d != b or declared.get("hash_scheme") != bench.get("hash_scheme"):
            out.append(f"{k} {d} ({declared.get('hash_scheme')}) is not the benchmark's {b} ({bench.get('hash_scheme')})")
    return out


def qualification_missing(declared: dict, benchmarks: list) -> list[str] | None:
    """CV-B2 (B2.8): None when the declared observable kind has no qualification path (the CV-A1 rule applies), else
    every condition of GEANT4_QUALIFICATION[kind] that does not hold: a missing or failed benchmark, a reference whose
    control was not caught or that is not validation evidence, or a benchmark whose scope keys do not cover the
    declared scope (_scope_dimensions). The single implementation, used by _study_upgrade and check_geant4_study.py."""
    kind = declared.get("observable_kind") if isinstance(declared, dict) else None
    need = GEANT4_QUALIFICATION.get(kind) if isinstance(kind, str) else None
    if need is None:
        return None
    out = []
    by_name: dict = {}
    for b in benchmarks or []:
        if isinstance(b, dict) and isinstance(b.get("benchmark"), str):
            by_name.setdefault(b["benchmark"], []).append(b)
    for name in need:
        cls = _bench(name).get("class")
        cands = by_name.get(name, [])
        if not cands:
            out.append(f"{name}: not present (condition of the {kind} qualification path)")
            continue
        reasons = []
        for b in cands:
            why = []
            if b.get("verdict") != "pass":
                why.append(f"verdict {b.get('verdict')!r}")
            if cls == "reference":
                if (b.get("negative_control") or {}).get("status") != "caught":
                    why.append("negative control not caught")
                if b.get("validation_evidence") is not True:
                    why.append("not validation evidence")
            why += _scope_dimensions(declared, b.get("scope") or {}, _bench(name).get("scope", ()))
            if not why:
                break
            reasons.append("; ".join(why))
        else:
            out.append(f"{name}: " + " | ".join(reasons))
    return out


def qualification_reference(kind, benchmarks) -> dict | None:
    """CV-B2 (D0-c): the passed reference benchmark (validation evidence, control caught) of the kind's qualification
    path in a study's benchmark list, else None. Its total relative tolerance is what the upgrade certifies: an F4
    value of that study cannot be more accurate than it (check_geant4_study.py label adds it to the uncertainty,
    design.py lowers the F4 floor only when it is there)."""
    need = GEANT4_QUALIFICATION.get(kind) if isinstance(kind, str) else None
    for name in need or ():
        if _bench(name).get("class") != "reference":
            continue
        for b in benchmarks or []:
            if (isinstance(b, dict) and b.get("benchmark") == name and b.get("verdict") == "pass"
                    and b.get("validation_evidence") is True
                    and (b.get("negative_control") or {}).get("status") == "caught"
                    and isinstance((b.get("tolerance") or {}).get("total"), (int, float))):
                return b
    return None


def qualified_uncertainty(result: dict, reference: dict) -> dict:
    """CV-B2 (D0-c option (a) with the qualification term): the result with its coverage-0.90 uncertainty widened by
    the qualifying reference's relative tolerance T, h -> sqrt(h^2 + (T |value|)^2) on each side (T read as a 90 %
    half-width: it already holds the reference's published accuracy plus k SE), the term recorded in
    uncertainty_components.qualification. A result without an uncertainty object is returned unchanged."""
    unc, v = result.get("uncertainty"), result.get("value")
    if not isinstance(unc, dict) or not isinstance(v, (int, float)):
        return result
    t = float(reference["tolerance"]["total"])
    q = t * abs(v)
    out = json.loads(json.dumps(result))
    for side in ("minus", "plus"):
        out["uncertainty"][side] = math.hypot(float(unc[side]), q)
    out.setdefault("uncertainty_components", {})["qualification"] = {
        "benchmark": reference["benchmark"], "relative_tolerance": t, "half_width": q,
        "method": "the qualifying reference's total tolerance (published accuracy + k SE) times |value|, combined in "
                  "quadrature with the statistical and replica parts (D0-c)"}
    return out


def scope_outside(declared: dict, bench: dict, benchmark: str) -> list[str]:
    """Where a declared Geant4 study scope leaves a benchmark result's scope under the CV-A1 rules: the single
    implementation, used by contracts (_study_upgrade) and by hep-detector's check_geant4_study.py label."""
    return _scope_inside(declared, bench, benchmark, a1=True)


SIMULATED_LEVELS = ("detector", "particle-fiducial")


def _simulated_dataset(doc: dict, ext: dict, status: set, rep: Report) -> None:
    """3.2.0: a dataset-record with status 'simulated' is a table derived from recorded simulation runs. Its envelope
    inputs are the run records (or a study record) it was derived from, so contracts/dependencies.py checks their
    hashes and carries their labels; it is never 'observed', it keeps 'unvalidated' unless an input study record
    carries 'validated-in-scope', and its level is detector or particle-fiducial."""
    inputs = doc.get("inputs")
    linked = [i for i in inputs if isinstance(i, dict)] if isinstance(inputs, list) else []
    if not linked:
        rep.add("error", "$.inputs", "dataset.simulated_without_runs",
                "a simulated dataset needs its run records or study record as inputs")
    if "observed" in status:
        rep.add("error", "$.status", "dataset.simulated_observed", "a simulated dataset is never 'observed'")
    level = (ext.get("observable") or {}).get("level")
    if level not in SIMULATED_LEVELS:
        rep.add("error", "$.extension.observable.level", "dataset.simulated_level",
                f"a simulated dataset is at level {' or '.join(SIMULATED_LEVELS)}, not {level!r}")
    if not {"unvalidated", "validated-in-scope"} & status:
        rep.add("error", "$.status", "dataset.simulated_unlabeled",
                "a simulated dataset carries 'unvalidated', or 'validated-in-scope' from a study record it uses")
    if "validated-in-scope" in status and not any("validated-in-scope" in (i.get("status") or []) for i in linked):
        rep.add("error", "$.status", "dataset.simulated_upgrade_unlinked",
                "'validated-in-scope' needs an input study record that carries it (a status is never upgraded by hand)")


def _study_upgrade(doc: dict, ext: dict, status: set, rep: Report, a1: bool = False, b2: bool = False) -> None:
    """3.1.0 Geant4 phase 2: evidence records need their capability, and a record with Geant4 study material that
    carries validated-in-scope must show the evidence for it. CV-A1 (a1): classes come from GEANT4_BENCHMARKS, never
    from the record."""
    if a1:
        _benchmark_table(ext.get("study"), rep)
    ev = ext.get("evidence_records")
    if ev and "core:evidence-records" not in (doc.get("required_capabilities") or []):
        rep.add("error", "$.required_capabilities", "evidence.capability_not_declared",
                "an artifact with extension.evidence_records must require core:evidence-records")
    geant4 = any(k in ext for k in ("study", "simulation", "evidence_records"))
    if "validated-in-scope" not in status or not geant4:
        return
    study = ext.get("study")
    if not isinstance(study, dict):
        rep.add("error", "$.extension.study", "geant4.upgrade_without_study",
                "validated-in-scope on a Geant4 record needs the study block of check_geant4_study.py label")
        return
    if "simulation" in ext:
        rep.add("error", "$.extension.simulation", "geant4.run_record_upgraded",
                "a Geant4 run record stays unvalidated; only a study record can be re-issued as validated-in-scope")
    if not ev:
        rep.add("error", "$.extension.evidence_records", "geant4.upgrade_without_evidence_records",
                "the run records behind the study must be referenced in extension.evidence_records")
    if (study.get("convergence") or {}).get("gate") != "pass":
        rep.add("error", "$.extension.study.convergence", "geant4.upgrade_unconverged",
                "validated-in-scope needs a passed convergence gate")
    declared_q = study.get("declared_scope") or {}
    missing_q = qualification_missing(declared_q, study.get("benchmarks", [])) if b2 else None
    if missing_q is not None:  # CV-B2: a detector-level kind upgrades through its qualification path only
        if missing_q:
            rep.add("error", "$.extension.study.benchmarks", "geant4.qualification_incomplete",
                    f"the {declared_q.get('observable_kind')} qualification path is not met: " + "; ".join(missing_q))
        refs = {n for n in GEANT4_QUALIFICATION[declared_q["observable_kind"]] if _bench(n).get("class") == "reference"}
        for i, b in enumerate(study.get("benchmarks", [])):  # A1.3 still applies to the counted reference
            if isinstance(b, dict) and b.get("benchmark") in refs and b.get("verdict") == "pass":
                _configuration(b, i, rep)
        return
    good = [b for b in study.get("benchmarks", []) if isinstance(b, dict) and _upgrading(b, a1)
            and b.get("verdict") == "pass" and b.get("validation_evidence") is True
            and (b.get("negative_control") or {}).get("status") == "caught"]
    if not good:
        rep.add("error", "$.extension.study.benchmarks", "geant4.upgrade_without_reference_benchmark",
                "validated-in-scope needs a passed reference benchmark whose negative control was caught")
        return
    if a1:
        for i, b in enumerate(study.get("benchmarks", [])):
            if any(b is g for g in good):
                _configuration(b, i, rep)
    declared = study.get("declared_scope") or {}
    misses = [_scope_inside(declared, b.get("scope") or {}, b.get("benchmark"), a1) for b in good]
    if not declared or all(misses):
        detail = "; ".join(m for ms in misses for m in ms) or "no declared scope"
        rep.add("error", "$.extension.study.declared_scope", "geant4.upgrade_scope_outside",
                f"the declared scope is not inside a passed benchmark's scope: {detail}")


RESPONSE_SEMANTICS_FROM = "2.4.0"  # response semantic rules apply natively from this contract version
RESPONSE_HARDENING_FROM = "2.8.0"  # response hardening rules (hep-detector audit) apply natively from this version
IMPLIED_CORRECTIONS = {"exposure": {"acceptance", "livetime"}}  # vocab response_corrections: exposure = acceptance x live time
RESPONSE_EFFICIENCY_LIKE = {"efficiency", "acceptance", "fiducial"}  # classes whose correction_space must be stated


def _correction_classes(terms) -> set[str]:
    """Classes of response corrections: every '<x>_efficiency' (namespaced or not) counts as 'efficiency'."""
    out = set()
    for t in terms:
        bare = t.split(":", 1)[-1]
        out.add("efficiency" if bare == "efficiency" or bare.endswith("_efficiency") else bare)
    return out


def _response_semantics(ext: dict, vocab: Vocabulary, rep: Report) -> None:
    """Response rules of contracts 2.4.0 (hep-detector review 2026-10-12). Native for artifacts of contract 2.4.0
    or later; an older artifact gets them only in strict mode, so its promised outcome is unchanged."""
    includes, separate = ext.get("includes", []), ext.get("applied_separately", [])
    for field, terms in (("includes", includes), ("applied_separately", separate)):
        for t in terms:
            if not (vocab.has("response_corrections", t) or NAMESPACED.match(t)
                    or (isinstance(t, str) and re.fullmatch(r"[a-z][a-z0-9_]*_efficiency", t))):
                rep.add("error", f"$.extension.{field}", "response.unknown_correction",
                        f"'{t}' is not a response_corrections term, a '<x>_efficiency' term or a namespaced '<ns>:<term>'")
    inside = _correction_classes(includes)
    if ext.get("inefficiency") == "inside_matrix":
        inside.add("efficiency")
    if ext.get("acceptance") == "inside_matrix":
        inside.add("acceptance")
    for cls in sorted(inside & _correction_classes(separate)):
        if cls == "efficiency" and "efficiency" in separate and ext.get("inefficiency") == "inside_matrix":
            continue  # already reported by the literal check of every version
        if cls in set(includes) & set(separate):
            continue
        rep.add("error", "$.extension", "response.double_counted",
                f"'{cls}' (or a term of its class) is inside the matrix and also applied separately")
    if ext.get("form", "matrix") == "matrix" and not (isinstance(ext.get("matrix"), list) or ext.get("matrix_ref")):
        rep.add("error", "$.extension", "response.matrix_missing", "a response of form 'matrix' needs matrix or matrix_ref")
    norm = ext.get("normalization")
    if norm == "conditional_on_selected":
        for effect in ("inefficiency", "acceptance"):
            if ext.get(effect) == "inside_matrix":
                rep.add("error", f"$.extension.{effect}", "response.normalization_inconsistent",
                        f"'conditional_on_selected' puts {effect} outside the matrix, but it is declared inside")
    if norm == "joint_counts" and ext.get("inefficiency") == "inside_matrix":
        rep.add("error", "$.extension.inefficiency", "response.normalization_inconsistent",
                "'joint_counts' hold selected events only, so the inefficiency cannot be inside them; use "
                "'conditional_on_generated' or declare it outside")
    t_ax, r_ax = ext.get("truth_axis"), ext.get("reco_axis")
    if isinstance(t_ax, dict) and isinstance(r_ax, dict) and t_ax.get("name") == r_ax.get("name") \
            and t_ax.get("unit") != r_ax.get("unit"):
        rep.add("error", "$.extension.reco_axis.unit", "response.unit_mismatch",
                f"'{t_ax.get('name')}' is in {t_ax.get('unit')!r} on the truth axis and {r_ax.get('unit')!r} on the reco axis")



def _truth_bins(ext: dict) -> int | None:
    """Number of truth bins: from the truth-axis edges, else from an inline matrix and its orientation."""
    axis = ext.get("truth_axis")
    if isinstance(axis, dict) and isinstance(axis.get("edges"), list) and len(axis["edges"]) >= 2:
        return len(axis["edges"]) - 1
    m = ext.get("matrix")
    if isinstance(m, list) and m and all(isinstance(row, list) for row in m):
        return len(m[0]) if ext.get("orientation", "rows_reco_cols_truth") == "rows_reco_cols_truth" else len(m)
    return None


def _shape(m) -> tuple[int, ...] | None:
    if isinstance(m, list) and m and all(isinstance(row, list) for row in m):
        return (len(m), *sorted({len(row) for row in m}))
    return None


# Adapter conversion errors that the rules above already report under their own code.
_ADAPTER_FIELDS_REPORTED = {"underflow_overflow", "normalization", "acceptance", "inefficiency", "truth_axis", "reco_axis",
                            "intended_use", "form"}


def _response_hardening(ext: dict, rep: Report) -> None:
    """Response rules of contracts 2.8.0 (hep-detector audit 2026-10-13, DR-WP2-03, rules R1-R10). Native for
    artifacts of contract 2.8.0 or later; an older artifact gets them only in strict mode. R1 a matrix declares
    intended_use and underflow_overflow; R2 misspelled keys (error) and unknown keys (warning); R3 what 'includes'
    holds agrees with where inefficiency and acceptance sit; R4 a matrix has a probability reading and a placement of
    the acceptance; R5 'exposure' already contains acceptance and live time; R6 explicit underflow/overflow bins come
    with their vectors; R7 correction_space names terms of applied_separately, and acceptance or fiducial act in truth
    space; R8 a response for unfolding states its finite-MC statistics (unresolved otherwise); R9 variations and periods
    have the nominal shape and are not repeated; R10 an inline matrix passes core/stats/validate_response.py through
    contracts.response_adapter (a matrix_ref is not opened here: unresolved, run the adapter). 'fakes' inside the
    matrix is a warning (some analyses keep fakes as an extra truth column)."""
    x = "$.extension"
    form = ext.get("form", "matrix")
    is_matrix = form == "matrix"
    # R1
    if is_matrix:
        for key in ("intended_use", "underflow_overflow"):
            if key not in ext:
                rep.add("error", f"{x}.{key}", "response.declaration_missing",
                        f"a response matrix declares '{key}' from contracts {RESPONSE_HARDENING_FROM}")
    # R2
    known = set(load_schema("ext_response.json")["properties"]) | set(load_schema("ext_response_v2_8.json")["properties"])
    _key_checks(ext, known, x, rep, kind="response")
    includes = ext.get("includes", []) if isinstance(ext.get("includes"), list) else []
    separate = ext.get("applied_separately", []) if isinstance(ext.get("applied_separately"), list) else []
    inside_cls = _correction_classes(t for t in includes if isinstance(t, str))
    sep_bare = {t.split(":", 1)[-1] for t in separate if isinstance(t, str)}
    # R3
    if "efficiency" in inside_cls and ext.get("inefficiency") == "outside_matrix":
        rep.add("error", f"{x}.includes", "response.placement_inconsistent",
                "'includes' lists an efficiency, but the inefficiency is declared outside the matrix")
    if "acceptance" in inside_cls and ext.get("acceptance") != "inside_matrix":
        rep.add("error", f"{x}.includes", "response.placement_inconsistent",
                "'includes' lists the acceptance, but the acceptance is not declared inside the matrix")
    if ext.get("normalization") == "conditional_on_generated" and ext.get("inefficiency") == "outside_matrix":
        rep.add("error", f"{x}.inefficiency", "response.normalization_inconsistent",
                "'conditional_on_generated' puts the inefficiency inside the matrix, but it is declared outside")
    if "fakes" in inside_cls:
        rep.add("warning", f"{x}.includes", "response.fakes_inside",
                "fakes are a reco-space vector, not a migration; keep them outside unless they are an explicit extra "
                "truth column, and say so")
    # R4
    if is_matrix and ext.get("normalization") == "unnormalized":
        rep.add("error", f"{x}.normalization", "response.normalization_unusable",
                "an unnormalized matrix has no probability reading: declare conditional_on_selected, "
                "conditional_on_generated or joint_counts")
    if is_matrix and ext.get("acceptance") == "not-applicable":
        rep.add("error", f"{x}.acceptance", "response.placement_missing",
                "a response matrix places the acceptance inside or outside the matrix")
    # R5
    for term, implied in IMPLIED_CORRECTIONS.items():
        if term not in sep_bare:
            continue
        for part in sorted(sep_bare & implied):
            rep.add("error", f"{x}.applied_separately", "response.correction_overlap",
                    f"'{term}' already contains '{part}': list one or the other")
        if "acceptance" in implied and ext.get("acceptance") == "inside_matrix":
            rep.add("error", f"{x}.applied_separately", "response.double_counted",
                    f"'{term}' applied separately contains the acceptance, which is inside the matrix")
    n_truth = _truth_bins(ext)
    # R6
    if ext.get("underflow_overflow") == "explicit_bins" and isinstance(ext.get("matrix"), list):
        vectors = [ext.get(k) for k in ("underflow", "overflow")]
        if not all(isinstance(vec, list) and (n_truth is None or len(vec) == n_truth) for vec in vectors):
            rep.add("error", f"{x}.underflow", "response.flow_vectors_missing",
                    f"'explicit_bins' with an inline matrix needs 'underflow' and 'overflow' with one entry per truth "
                    f"bin ({n_truth})")
    # R7
    space = ext.get("correction_space")
    if isinstance(space, dict):
        for term, spec in space.items():
            if term not in separate:
                rep.add("error", f"{x}.correction_space.{term}", "response.correction_space_unknown_term",
                        f"'{term}' is not in applied_separately")
            elif isinstance(spec, dict) and term.split(":", 1)[-1] in ("acceptance", "fiducial") \
                    and spec.get("space") == "reco":
                rep.add("error", f"{x}.correction_space.{term}", "response.correction_space_inconsistent",
                        f"'{term}' is a truth-level phase-space correction; it cannot act in reco space")
    if isinstance(space, dict) or separate:
        stated = space if isinstance(space, dict) else {}
        for term in separate:
            if isinstance(term, str) and term not in stated and _correction_classes([term]) & RESPONSE_EFFICIENCY_LIKE:
                rep.add("warning", f"{x}.correction_space", "response.correction_space_missing",
                        f"state where '{term}' acts (truth, reco or global) in correction_space")
    # R8
    mc = ext.get("mc_stat")
    if ext.get("intended_use") == "unfolding" and is_matrix and not isinstance(mc, dict):
        rep.add("unresolved", f"{x}.mc_stat", "response.mc_stat_missing",
                "a response for unfolding states its finite-MC statistics (mc_stat): the response uncertainty cannot be "
                "propagated without it")
    if isinstance(mc, dict):
        payload = {"generated_counts": "events_per_truth_bin", "effective_counts": "events_per_truth_bin",
                   "sumw2": "sumw2", "covariance_ref": "ref"}.get(str(mc.get("kind")))
        if payload and payload not in mc:
            rep.add("error", f"{x}.mc_stat.{payload}", "response.mc_stat_payload_missing",
                    f"mc_stat kind '{mc.get('kind')}' carries '{payload}'")
        vec = mc.get("events_per_truth_bin")
        if isinstance(vec, list) and n_truth is not None and len(vec) != n_truth:
            rep.add("error", f"{x}.mc_stat.events_per_truth_bin", "response.mc_stat_payload_missing",
                    f"events_per_truth_bin has {len(vec)} entries for {n_truth} truth bins")
    # R9
    nominal = _shape(ext.get("matrix"))
    seen: set[tuple[Any, Any]] = set()
    variations: list = ext["systematic_variations"] if isinstance(ext.get("systematic_variations"), list) else []
    for i, var in enumerate(v for v in variations if isinstance(v, dict)):
        pair = (var.get("nuisance"), var.get("direction"))
        if pair in seen:
            rep.add("error", f"{x}.systematic_variations[{i}]", "response.variation_duplicate",
                    f"variation {pair} is listed twice")
        seen.add(pair)
        if nominal and _shape(var.get("matrix")) not in (None, nominal):
            rep.add("error", f"{x}.systematic_variations[{i}].matrix", "response.variation_shape",
                    f"variation {pair} has shape {_shape(var.get('matrix'))}, the nominal matrix {nominal}")
    periods: list = ext["periods"] if isinstance(ext.get("periods"), list) else []
    for i, per in enumerate(p for p in periods if isinstance(p, dict)):
        if nominal and _shape(per.get("matrix")) not in (None, nominal):
            rep.add("error", f"{x}.periods[{i}].matrix", "response.variation_shape",
                    f"period '{per.get('id')}' has shape {_shape(per.get('matrix'))}, the nominal matrix {nominal}")
    if periods and not sum(p.get("exposure_weight", 0) for p in periods
                           if isinstance(p, dict) and isinstance(p.get("exposure_weight"), (int, float))) > 0:
        rep.add("error", f"{x}.periods", "response.variation_shape", "the period exposure weights sum to zero")
    # R10
    if not is_matrix:
        return
    if isinstance(ext.get("matrix"), list):
        from contracts.response_adapter import to_validator_input
        from core.stats.validate_response import validate_response
        conv = to_validator_input(ext)
        if not conv["ok"]:
            for e in conv["errors"]:
                if e.get("field") not in _ADAPTER_FIELDS_REPORTED:
                    rep.add("error", f"{x}.{e.get('field')}", "response.not_checkable", e["message"])
            return
        result = validate_response(conv["input"])
        for level, items in (("error", result.get("errors", [])), ("warning", result.get("warnings", []))):
            for item in items:
                rep.add(level, f"{x}.matrix", f"response.numeric.{item['code']}", item["message"])
    elif ext.get("matrix_ref"):
        rep.add("unresolved", f"{x}.matrix_ref", "response.numeric_unchecked",
                "the numbers behind matrix_ref are not checked here (validate.py opens no other file): run "
                "python3 contracts/response_adapter.py <artifact> --validate")


ML_SEMANTICS_FROM = "2.5.0"  # ml-artifact content rules apply natively from this contract version
CALIBRATED_OUTPUTS = {"probability", "density-ratio"}
DOMAIN_SHIFT_TASKS = {"classification", "regression"}


def _feature_names(features) -> set[str]:
    """Feature names from a list of strings or of objects with a 'name'."""
    out = set()
    for f in features if isinstance(features, list) else []:
        name = f.get("name") if isinstance(f, dict) else f
        if isinstance(name, str):
            out.add(name)
    return out


def _blank(v, *, entry_object: bool = False) -> bool:
    """True unless v is a non-blank string. With entry_object (contracts 3.14.0, CRPROP-A2), an object entry such as an
    object-form degenerate direction counts as non-blank when its 'combination' is a non-blank string."""
    if entry_object and isinstance(v, dict):
        return _blank(v.get("combination"))
    return not (isinstance(v, str) and v.strip())


def _ml_semantics(ext: dict, rep: Report) -> None:
    """ml-artifact content rules of contracts 2.5.0 (hep-ml review 2026-10-13). Native for artifacts of contract
    2.5.0 or later; an older artifact gets them only in strict mode, so its promised outcome is unchanged.
    Errors: blank grouping key, empty model_hash, labels or features, training_domain keyed on a variable that is not a
    feature or with a range that is not [lo, hi] with lo < hi, a failed split-overlap check or test groups that are
    not disjoint, a missing or incomplete calibration where the output must be calibrated (output_semantics
    probability or density-ratio, task inference), a calibration evaluated on its fit sample. Unresolved: overlap check
    not run, no domain-shift check for a classifier or regressor with downstream validation. Warnings: no overlap check
    recorded, negative weights dropped, no seeds."""
    splits: Any = ext.get("splits") if isinstance(ext.get("splits"), dict) else {}
    gk = splits.get("grouping_key")
    if isinstance(gk, str) and gk and not gk.strip():
        rep.add("error", "$.extension.splits.grouping_key", "ml.no_grouping", "the grouping key is blank (leakage control)")
    if _blank(ext.get("model_hash")):
        rep.add("error", "$.extension.model_hash", "ml.model_hash_missing", "model_hash is empty: the artifact names no model")
    for key in ("labels", "features"):
        if key == "labels" and ext.get("supervision") == "unsupervised":
            continue  # anomaly detection without labels (2.8.0); its validation block is checked in _ml_semantics_v2
        if not ext.get(key):
            rep.add("error", f"$.extension.{key}", f"ml.{key}_missing",
                    f"{key} is empty" + (": list the targets (class labels, regression targets or generated variables)"
                                         if key == "labels" else ": list the model inputs"))
    names = _feature_names(ext.get("features"))
    # simulation-based inference declares its training domain on the parameters theta too (2.8.0)
    names |= {x for x in ext.get("parameters") or [] if isinstance(x, str)} if isinstance(ext.get("parameters"), list) else set()
    dom: Any = ext.get("training_domain") if isinstance(ext.get("training_domain"), dict) else {}
    for var, rng in dom.items():
        if var not in names:
            rep.add("error", f"$.extension.training_domain.{var}", "ml.training_domain_unknown_feature",
                    f"training_domain names '{var}', which is not a feature {sorted(names)}")
        if not (isinstance(rng, list) and len(rng) == 2 and all(_is_num(x) for x in rng)):
            rep.add("error", f"$.extension.training_domain.{var}", "ml.training_domain_range",
                    f"the range of '{var}' must be [lo, hi] with numbers, got {rng!r}")
        elif rng[0] >= rng[1]:
            rep.add("error", f"$.extension.training_domain.{var}", "ml.training_domain_range",
                    f"the range of '{var}' is [{rng[0]}, {rng[1]}]: lo must be below hi")
    oc: Any = splits.get("overlap_check")
    if not isinstance(oc, dict):
        rep.add("warning", "$.extension.splits.overlap_check", "ml.split_overlap_unchecked",
                "no split-overlap check is recorded: run check_split_integrity.py and record its result")
    elif oc.get("result") == "fail":
        rep.add("error", "$.extension.splits.overlap_check", "ml.split_overlap",
                "the split-overlap check failed: the test metrics measure leakage, not generalization")
    elif oc.get("result") == "not-run":
        rep.add("unresolved", "$.extension.splits.overlap_check", "ml.split_overlap_not_run",
                "the split-overlap check was not run (or ran on incomplete group metadata): leakage is not excluded")
    if splits.get("test_groups_disjoint") is False:
        rep.add("error", "$.extension.splits.test_groups_disjoint", "ml.split_overlap",
                "test groups also appear in training or validation")
    cal: Any = ext.get("calibration")
    needs_cal = ext.get("output_semantics") in CALIBRATED_OUTPUTS or ext.get("task") == "inference"
    if cal is None and needs_cal:
        why = f"output_semantics '{ext['output_semantics']}'" if ext.get("output_semantics") in CALIBRATED_OUTPUTS else "task inference"
        rep.add("error", "$.extension.calibration", "ml.calibration_missing",
                f"{why} is read as calibrated: record the calibration and its validation on a held-out sample")
    elif isinstance(cal, dict):
        val: Any = cal.get("validation") if isinstance(cal.get("validation"), dict) else None
        missing = [k for k in ("method", "fit_sample") if _blank(cal.get(k))]
        if val is None:
            missing.append("validation")
        else:
            missing += [f"validation.{k}" for k in ("metric", "sample") if _blank(val.get(k))]
            missing += ["validation.after"] if "after" not in val else []
        if missing:
            rep.add("error", "$.extension.calibration", "ml.calibration_incomplete",
                    f"calibration needs {', '.join(missing)} ({{method, fit_sample, validation: {{metric, sample, before?, after}}}})")
        if val is not None and not _blank(cal.get("fit_sample")) and cal.get("fit_sample") == val.get("sample"):
            rep.add("error", "$.extension.calibration.validation.sample", "ml.calibration_on_fit_sample",
                    f"calibration evaluated on its fit sample '{cal['fit_sample']}': validate it on a disjoint sample")
    w: Any = ext.get("weights")
    if isinstance(w, dict) and w.get("negative_weight_treatment") == "dropped":
        rep.add("warning", "$.extension.weights.negative_weight_treatment", "ml.negative_weights_dropped",
                "negative weights were dropped: the trained density is biased unless the effect is shown to be negligible")
    env: Any = ext.get("environment")
    if not (isinstance(env, dict) and isinstance(env.get("seeds"), dict) and env["seeds"]):
        rep.add("warning", "$.extension.environment.seeds", "ml.seeds_missing",
                "no seeds recorded: the training run cannot be reproduced or its seed variance estimated")
    ds: Any = ext.get("domain_shift")
    if ext.get("task") in DOMAIN_SHIFT_TASKS and ext.get("downstream_validation"):
        if not isinstance(ds, dict) or ds.get("status") == "not-checked":
            rep.add("unresolved", "$.extension.domain_shift", "ml.domain_shift_missing",
                    "no domain-shift check: a simulation-trained model must be checked on data or control samples before use")
        elif ds.get("status") == "failed":
            rep.add("unresolved", "$.extension.domain_shift", "ml.domain_shift_failed",
                    "the domain-shift check failed: correct or bound the data/simulation difference before use")


ML_SEMANTICS_V2_FROM = "2.8.0"  # ml-artifact rules of the hep-ml audit (PML) apply natively from this version


def _sample_name(value) -> str:
    """Comparison form of a sample name or path: stripped, backslashes as '/', '.' segments ('./x', 'a/./x') and
    repeated or trailing separators removed, case folded; '..' is kept (resolving it needs the file system)."""
    text = str(value).strip().replace("\\", "/")
    parts = [part for part in text.split("/") if part not in ("", ".")]
    return (("/" if text.startswith("/") else "") + "/".join(parts)).casefold()


def _ml_semantics_v2(doc: dict, ext: dict, vocab: Vocabulary, rep: Report, native: bool = True) -> None:
    """ml-artifact rules of contracts 2.8.0 (hep-ml audit, PML): the six SKILL.md invariants are checked as claims,
    not as fields present. Native for artifacts of contract 2.8.0 or later; an older artifact gets them in strict
    mode and at the gate (`native` is False there: rules that only a 2.8.0 field can satisfy are warnings)."""
    cal: Any = ext.get("calibration") if isinstance(ext.get("calibration"), dict) else None
    if cal is not None:
        val: Any = cal.get("validation") if isinstance(cal.get("validation"), dict) else {}
        sc: Any = cal.get("sample_check") if isinstance(cal.get("sample_check"), dict) else {}
        fh, eh = sc.get("fit_sha256"), sc.get("eval_sha256")
        same = None
        if sc.get("disjoint") is False:
            same = "the calibration tool recorded the fit and evaluation samples as not disjoint"
        elif isinstance(fh, str) and isinstance(eh, str) and fh and fh == eh:
            same = f"the fit and evaluation samples have the same sha256 ({fh[:12]}...)"
        elif not (_blank(cal.get("fit_sample")) or _blank(val.get("sample"))) and \
                _sample_name(cal["fit_sample"]) == _sample_name(val["sample"]):
            same = f"'{cal['fit_sample']}' and '{val['sample']}' name the same sample"
        if same and cal.get("fit_sample") != val.get("sample"):  # the exact-name case is reported by the 2.5.0 rule
            rep.add("error", "$.extension.calibration", "ml.calibration_on_fit_sample",
                    f"calibration evaluated on its fit sample: {same}; validate it on a disjoint sample")
    _ml_domain_shift_v2(ext, rep, native)
    _ml_downstream_v2(ext, vocab, rep, native)
    if ext.get("task") in SEMANTICS_REQUIRED_TASKS and "output_semantics" not in ext:
        rep.add("unresolved" if native else "warning", "$.extension.output_semantics", "ml.output_semantics_missing",
                f"a {ext.get('task')} model must say what its output means (probability, score, density-ratio, "
                "regression-value): a consumer cannot tell whether it may read it as a probability")
    _ml_task_blocks_v2(doc, ext, rep, native)
    _ml_weights_calibration_v2(ext, rep, native)
    _key_checks(ext, ML_KEYS["extension"], "$.extension", rep, kind="ml")
    for block in ("splits", "calibration", "domain_shift", "weights", "environment"):
        if isinstance(ext.get(block), dict):
            _key_checks(ext[block], ML_KEYS[block], f"$.extension.{block}", rep, kind="ml")


SEMANTICS_REQUIRED_TASKS = {"classification", "inference", "regression"}
TASK_SEMANTICS = {"classification": {"probability", "score"}, "regression": {"regression-value"},
                  "generation": {"generated-sample"}, "surrogate": {"regression-value", "score", "probability", "density-ratio"},
                  "inference": {"density-ratio", "probability", "score"}, "reweighting": {"density-ratio", "score"}}
# task -> (block, required keys); a key may be satisfied by any of the alternatives in a tuple
TASK_BLOCKS = {
    "regression": ("regression_validation", ("response_vs_truth", "response_vs_reco", "closure_alt_spectrum",
                                             "outlier_fraction")),
    "generation": ("generative_validation", ("observables", "two_sample_test", "conditioning_range")),
    "inference": ("sbi_validation", (("coverage", "sbc", "tarp"), "handoff")),
    "surrogate": ("extrapolation_policy", ("action", "consumer")),
    "reweighting": ("reweighting_validation", ("closure", "prior_dependence", "unmatched_events")),
}
KNOWN_SKILLS = frozenset(skill_names.SKILLS)
MODEL_HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
UNBOUNDED = 1e30
ROW_LEVEL_KEYS = {"row", "row_id", "rowid", "row index", "index", "idx", "entry", "entry_number", "sample_index",
                  "none", "random"}
PRECISIONS = {"fp64", "fp32", "tf32", "bf16", "fp16", "mixed-bf16", "mixed-fp16", "int8"}
DEVICE_RE = re.compile(r"^(cpu|cuda(:\d+)?|mps|xpu(:\d+)?|tpu|gpu(:\d+)?|rocm(:\d+)?)$", re.I)
CALIBRATION_SCOPES = {"top-label", "classwise", "all-classes"}


BALANCING_NONE = {None, "", "none", "no", "unweighted"}


def _ml_weights_calibration_v2(ext: dict, rep: Report, native: bool) -> None:
    """Weights and calibration outcomes (PML-WP1.4: ML-K09, ML-K14, ML-C27)."""
    level = "error" if native else "warning"
    x = "$.extension"
    w: Any = ext.get("weights")
    if isinstance(w, str):
        rep.add(level, f"{x}.weights", "ml.weights_unstructured",
                f"weights {w!r} is free text: declare {{source, negative_weight_treatment, used_in, training, evaluation}}")
    elif isinstance(w, dict):
        used = w.get("used_in") if isinstance(w.get("used_in"), list) else None
        if used is not None and not used:
            rep.add("error", f"{x}.weights.used_in", "ml.weights_used_in_empty",
                    "weights.used_in is empty: say where the weights enter (loss, metrics, calibration, templates)")
        if used:
            cb = w.get("class_balancing")
            balanced = (cb not in BALANCING_NONE if isinstance(cb, str) or cb is None else bool(cb)) or \
                isinstance(w.get("training"), dict)
            if balanced and "loss" not in used:
                rep.add("error", f"{x}.weights.used_in", "ml.weights_used_in_inconsistent",
                        "training weights (class balancing or a training block) are declared but used_in has no 'loss'")
            if "calibration" in used and not isinstance(ext.get("calibration"), dict):
                rep.add("error", f"{x}.weights.used_in", "ml.weights_used_in_inconsistent",
                        "used_in names 'calibration' but the artifact records no calibration")
            if len(set(used)) != len(used):
                rep.add("error", f"{x}.weights.used_in", "ml.weights_used_in_inconsistent", "used_in lists an entry twice")
            if "loss" in used and not (isinstance(w.get("training"), dict) and isinstance(w.get("evaluation"), dict)):
                # hep-ml invariant ML-05: training and evaluation weights are recorded separately
                rep.add("warning", f"{x}.weights", "ml.weights_not_separated",
                        "weights enter the loss: record the training weights and the evaluation weights separately "
                        "(weights.training and weights.evaluation)")
        top = w.get("negative_weight_treatment")
        tr: Any = w.get("training") if isinstance(w.get("training"), dict) else {}
        if top == "none-present" and (tr.get("negative_weight_treatment") not in (None, "none-present", "signed")
                                      or (_is_num(tr.get("n_negative")) and tr["n_negative"] > 0)):
            rep.add("error", f"{x}.weights", "ml.weights_contradiction",
                    "negative_weight_treatment none-present, but the training weights treat or count negative weights")
        if "abs" in (top, tr.get("negative_weight_treatment")):
            rep.add("warning", f"{x}.weights.negative_weight_treatment", "ml.negative_weights_abs",
                    "|w| training biases the learned density where negative weights matter; show the effect is small or "
                    "use a resampling treatment")
        if native and not (isinstance(w.get("training"), dict) and isinstance(w.get("evaluation"), dict)):
            rep.add("warning", f"{x}.weights", "ml.weights_not_split",
                    "record training and evaluation weights separately (weights.training, weights.evaluation)")
    cal: Any = ext.get("calibration")
    if isinstance(cal, dict):
        val: Any = cal.get("validation") if isinstance(cal.get("validation"), dict) else {}
        if "after" in val and not _is_num(val["after"]):
            rep.add("error", f"{x}.calibration.validation.after", "ml.calibration_after_not_numeric",
                    f"calibration.validation.after must be a number, got {val['after']!r}")
        if isinstance(cal.get("fit_sample"), str) and _sample_name(cal["fit_sample"]) in TRAINING_SAMPLE_NAMES:
            rep.add("error", f"{x}.calibration.fit_sample", "ml.calibration_on_training_sample",
                    "calibration fitted on the training sample: fit it on validation (the model is overconfident there)")
        before, after = val.get("before"), val.get("after")
        if _is_num(before) and _is_num(after):
            tol = max([v for v in (val.get("after_uncertainty"), val.get("floor"), 0.0) if _is_num(v)])
            if after > before + tol:
                rep.add("unresolved", f"{x}.calibration.validation", "ml.calibration_not_improving",
                        f"{val.get('metric', 'metric')} after calibration ({after:.4g}) is worse than before ({before:.4g}) "
                        f"by more than its uncertainty or floor ({tol:.4g}): the map does not calibrate on this sample")


def _walk_keys(value, key):
    """Every value stored under `key` anywhere inside value."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k == key:
                yield v
            yield from _walk_keys(v, key)
    elif isinstance(value, list):
        for v in value:
            yield from _walk_keys(v, key)


def _ml_task_blocks_v2(doc: dict, ext: dict, rep: Report, native: bool) -> None:
    """Task-specific validation and claim checks (PML-WP1.3: ML-K10, K08, K07, K12, K16)."""
    level = "error" if native else "warning"
    x = "$.extension"
    task, sem = ext.get("task"), ext.get("output_semantics")
    if task in TASK_SEMANTICS and sem is not None and sem not in TASK_SEMANTICS[task]:
        rep.add("error", f"{x}.output_semantics", "ml.output_semantics_task_mismatch",
                f"output_semantics '{sem}' does not fit task '{task}' (allowed: {sorted(TASK_SEMANTICS[task])})")
    if task in TASK_BLOCKS:
        block, keys = TASK_BLOCKS[task]
        val: Any = ext.get(block)
        if not isinstance(val, dict):
            rep.add(level, f"{x}.{block}", "ml.task_validation_missing",
                    f"a {task} model needs '{block}' ({', '.join('/'.join(k) if isinstance(k, tuple) else k for k in keys)})")
        else:
            missing = [("/".join(k) if isinstance(k, tuple) else k) for k in keys
                       if not any(a in val for a in (k if isinstance(k, tuple) else (k,)))]
            if missing:
                rep.add(level, f"{x}.{block}", "ml.task_validation_incomplete", f"'{block}' lacks {', '.join(missing)}")
            if task == "generation" and isinstance(val.get("two_sample_test"), dict) and \
                    "power" not in val["two_sample_test"]:
                rep.add(level, f"{x}.{block}.two_sample_test", "ml.two_sample_power_missing",
                        "a classifier two-sample test needs its power, measured with an injected distortion: "
                        "AUC 0.5 alone shows nothing")
            if task == "surrogate" and val.get("action") not in (None, "flag", "reject", "bounded"):
                rep.add("error", f"{x}.{block}.action", "ml.extrapolation_policy_action",
                        f"extrapolation_policy.action must be flag, reject or bounded, not {val.get('action')!r}")
    for handoff in _walk_keys(ext, "handoff"):
        if isinstance(handoff, str) and handoff not in KNOWN_SKILLS:
            rep.add("error", f"{x}", "ml.handoff_unknown",
                    f"handoff '{handoff}' is not a skill of this plugin ({sorted(KNOWN_SKILLS)})")
    if ext.get("supervision") == "unsupervised" and not isinstance(ext.get("anomaly_validation"), dict):
        rep.add(level, f"{x}.anomaly_validation", "ml.task_validation_missing",
                "an unsupervised (anomaly-detection) model needs 'anomaly_validation' (background_only, "
                "signal_injection)")
    # training domain covers every feature, with finite bounds
    feats = _feature_names(ext.get("features"))
    dom: Any = ext.get("training_domain")
    if isinstance(dom, dict) and feats:
        if not dom:
            rep.add("unresolved", f"{x}.training_domain", "ml.training_domain_missing",
                    "the training domain is empty: inputs outside it cannot be flagged at inference time")
        else:
            uncovered = sorted(feats - set(dom))
            if uncovered:
                rep.add("unresolved", f"{x}.training_domain", "ml.training_domain_partial",
                        f"the training domain does not cover {uncovered}")
            wide = sorted(k for k, r in dom.items() if isinstance(r, list) and any(_is_num(b) and abs(b) > UNBOUNDED for b in r))
            if wide:
                rep.add("unresolved", f"{x}.training_domain", "ml.training_domain_unbounded",
                        f"the training domain of {wide} is effectively unbounded (|bound| > {UNBOUNDED:g}): declare the "
                        "range the model was trained on")
    mh = ext.get("model_hash")
    if isinstance(mh, str) and mh.strip() and not MODEL_HASH_RE.match(mh):
        rep.add("error", f"{x}.model_hash", "ml.model_hash_malformed",
                f"model_hash {mh!r} is not 'sha256:' and 64 lower-case hex digits")
    # inputs and labels (K16)
    labels: list = ext["labels"] if isinstance(ext.get("labels"), list) else []
    if task == "classification" and len(labels) == 1:
        rep.add("error", f"{x}.labels", "ml.single_label", "a classifier needs at least two classes")
    raw = [f.get("name") if isinstance(f, dict) else f for f in ext.get("features") or []]
    dups = sorted({f for f in raw if isinstance(f, str) and raw.count(f) > 1})
    if dups:
        rep.add("error", f"{x}.features", "ml.duplicate_features", f"features listed twice: {dups}")
    same = sorted({str(lab) for lab in labels if isinstance(lab, str)} & feats)
    if same:
        rep.add("error", f"{x}.labels", "ml.label_is_feature", f"{same} is both a label and a feature (target leakage)")
    for i, step in enumerate(ext.get("preprocessing") or []):
        fit_on = step.get("fit_on") if isinstance(step, dict) else None
        if isinstance(fit_on, str) and _sample_name(fit_on) not in TRAINING_SAMPLE_NAMES:
            rep.add("error", f"{x}.preprocessing[{i}].fit_on", "ml.preprocessing_not_on_train",
                    f"preprocessing fitted on '{fit_on}': fit it on the training split only, or the held-out metrics "
                    "leak information from the samples they judge")
    units: Any = ext.get("units")
    if isinstance(units, dict) and feats:
        extra = sorted(set(units) - feats - {p for p in ext.get("parameters") or [] if isinstance(p, str)})
        if extra:
            rep.add("error", f"{x}.units", "ml.units_unknown_feature", f"units given for {extra}, which are not features")
    if any(isinstance(v, str) and _sample_name(v) == "test" for v in _walk_keys(ext.get("metrics"), "threshold_from")):
        rep.add("error", f"{x}.metrics", "ml.threshold_from_test",
                "a working-point threshold fixed on the test split: fix it on validation and apply it unchanged to test")
    # splits (M06, M07)
    splits: Any = ext.get("splits") if isinstance(ext.get("splits"), dict) else {}
    gk = splits.get("grouping_key")
    if isinstance(gk, str) and _sample_name(gk) in ROW_LEVEL_KEYS:
        rep.add("unresolved", f"{x}.splits.grouping_key", "ml.grouping_row_level",
                f"grouping key '{gk}' is row-level: rows of one run, event, period or seed are correlated; group by "
                "that unit, or state why rows are independent")
    oc: Any = splits.get("overlap_check")
    if isinstance(oc, dict) and oc.get("result") == "pass" and _blank(oc.get("report")):
        rep.add("unresolved", f"{x}.splits.overlap_check", "ml.split_check_unverified",
                f"a split-overlap 'pass' from '{oc.get('tool')}' with no report behind it is a claim, not a check")
    # environment (M32, M33)
    env: Any = ext.get("environment")
    if isinstance(env, dict):
        if _blank(env.get("torch_version")) and _blank(env.get("framework")):
            rep.add("warning", f"{x}.environment", "ml.framework_version_missing",
                    "no framework and version recorded (torch_version or framework)")
        prec, dev = env.get("precision"), env.get("device")
        if isinstance(prec, str) and prec.lower() not in PRECISIONS:
            rep.add("warning", f"{x}.environment.precision", "ml.precision_free_text",
                    f"precision {prec!r} is not one of {sorted(PRECISIONS)}")
        if isinstance(dev, str) and not DEVICE_RE.match(dev.strip()):
            rep.add("warning", f"{x}.environment.device", "ml.device_free_text",
                    f"device {dev!r} is not cpu, cuda[:n], mps, xpu, tpu or gpu")
    # multiclass calibration (M59)
    cal: Any = ext.get("calibration")
    if isinstance(cal, dict) and task == "classification" and len(labels) > 2 and \
            cal.get("scope") not in CALIBRATION_SCOPES:
        rep.add(level, f"{x}.calibration.scope", "ml.multiclass_calibration_scope",
                f"a {len(labels)}-class model calibrated without a scope: say whether the top label, each class or "
                "all classes were calibrated and validated (one binary metric does not cover the others)")
    # status claims (K12)
    status = set(doc.get("status") or [])
    observed_inputs = any("observed" in (i.get("status") or []) for i in doc.get("inputs") or [] if isinstance(i, dict))
    if "observed" in status and not observed_inputs:
        rep.add(level, "$.status", "ml.status_unsupported",
                "'observed' on an ml-artifact needs an input that carries 'observed' (the model was trained, "
                "calibrated or validated on data listed in inputs); a simulation-only model is not a result on data")
    if "validated-in-scope" in status:
        good = [d for d in ext.get("downstream_validation") or [] if isinstance(d, dict)
                and d.get("metric") not in PURE_ML_METRICS and d.get("passed") is True]
        if not (good and isinstance(splits.get("overlap_check"), dict) and splits["overlap_check"].get("result") == "pass"):
            rep.add(level, "$.status", "ml.status_unsupported",
                    "'validated-in-scope' needs a passed split check and at least one passed physics downstream item")

ML_KEYS = {
    "extension": {"task", "labels", "features", "splits", "training_domain", "preprocessing", "weights", "model_hash",
                  "calibration", "downstream_validation", "domain_shift", "environment", "output_semantics",
                  "source_files", "units", "metrics", "parameters", "supervision", "regression_validation",
                  "generative_validation", "sbi_validation", "extrapolation_policy", "anomaly_validation",
                  "reweighting_validation", "notes"},
    "splits": {"grouping_key", "overlap_check", "manifest", "test_groups_disjoint", "roles", "temporal"},
    "calibration": {"method", "params", "fit_sample", "validation", "sample_check", "outcome", "scope", "warnings"},
    "domain_shift": {"control_sample", "method", "result", "status", "outcome", "nuisance"},
    "weights": {"source", "negative_weight_treatment", "class_balancing", "used_in", "training", "evaluation"},
    "environment": {"torch_version", "framework", "device", "precision", "seeds"},
}


PURE_ML_METRICS = {"roc-auc", "accuracy", "loss", "calibration-ece"}
ML_ONLY_TEXT = re.compile(r"\b(auc|roc|accuracy|acc|loss|cross[ -]?entropy|log[ -]?loss|f1|precision|recall|ece|brier)\b", re.I)
BARE_TEXT = re.compile(r"^\s*(validated|valid|pass(ed)?|ok|done|yes|true|checked|good)\s*$", re.I)
DOWNSTREAM_KEYS = ("quantity_affected", "value", "criterion", "passed")
CRITERION_RE = re.compile(r"^\s*(abs\s*)?(<=|>=|<|>|==)\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*$")
CRITERION_RANGE_RE = re.compile(r"^\s*(abs\s+)?in\s*\[\s*([-+]?[\d.eE+-]+)\s*,\s*([-+]?[\d.eE+-]+)\s*\]\s*$")


def _criterion_holds(value, criterion):
    """True/False when a numeric value and a criterion such as '>= 0.68', 'abs < 0.001' or 'in [0.9, 1.1]' can be
    compared, else None (the criterion is text, or the value is not a number)."""
    if not _is_num(value) or not isinstance(criterion, str):
        return None
    m = CRITERION_RE.match(criterion)
    if m:
        v, op, t = (abs(value) if m.group(1) else value), m.group(2), float(m.group(3))
        return {"<=": v <= t, ">=": v >= t, "<": v < t, ">": v > t, "==": v == t}[op]
    m = CRITERION_RANGE_RE.match(criterion)
    if m:
        try:
            lo, hi = float(m.group(2)), float(m.group(3))
        except ValueError:
            return None
        v = abs(value) if m.group(1) else value
        return lo <= v <= hi
    return None


def _ml_downstream_v2(ext: dict, vocab: Vocabulary, rep: Report, native: bool) -> None:
    """Structured downstream validation (PML-WP1.1, ML-K02): items {metric, quantity_affected, value, uncertainty?,
    criterion, passed, ref}, metric a term of ml_downstream_metrics. Errors: every item an ML metric or a bare pass
    (any contract version, under --strict), a 'passed' that contradicts a numeric value and criterion. Free-text items
    are errors from 2.8.0 and warnings for older artifacts under --strict."""
    dv: Any = ext.get("downstream_validation")
    if not isinstance(dv, list) or not dv:
        return
    p = "$.extension.downstream_validation"
    level = "error" if native else "warning"
    terms = vocab.core("ml_downstream_metrics")
    evidence = 0
    for i, item in enumerate(dv):
        metric = item.get("metric") if isinstance(item, dict) else item
        if isinstance(item, dict) and isinstance(metric, str) and metric in terms:
            if metric not in PURE_ML_METRICS:
                evidence += 1
            missing = [k for k in DOWNSTREAM_KEYS if k not in item]
            if missing:
                rep.add(level, f"{p}[{i}]", "ml.downstream_incomplete",
                        f"downstream item '{metric}' lacks {', '.join(missing)} ({{metric, quantity_affected, value, "
                        "uncertainty?, criterion, passed, ref}})")
            holds = _criterion_holds(item.get("value"), item.get("criterion"))
            if holds is not None and isinstance(item.get("passed"), bool) and holds != item["passed"]:
                rep.add("error", f"{p}[{i}]", "ml.downstream_passed_contradicts",
                        f"'{metric}' is marked passed={item['passed']}, but value {item['value']} "
                        f"{'meets' if holds else 'fails'} the criterion '{item['criterion']}'")
            continue
        text = " ".join(str(v) for v in item.values()) if isinstance(item, dict) else str(item)
        if not (ML_ONLY_TEXT.search(str(metric)) or BARE_TEXT.match(str(metric))):
            evidence += 1
        rep.add(level, f"{p}[{i}]", "ml.downstream_unstructured",
                f"downstream item {text[:60]!r} is free text: give {{metric (a term of ml_downstream_metrics), "
                "quantity_affected, value, criterion, passed, ref}")
    if not evidence:
        rep.add("error", p, "ml.downstream_ml_only",
                "every downstream item is an ML metric (AUC, accuracy, loss, ECE) or a bare pass: validate the effect "
                "on the physics result (efficiency at the working point, expected limit or uncertainty, closure, "
                "coverage, data/simulation agreement)")


TRAINING_SAMPLE_NAMES = {"train", "training", "train split", "training split", "train sample", "training sample",
                         "training set", "train set"}


def _ml_domain_shift_v2(ext: dict, rep: Report, native: bool) -> None:
    """Domain-shift record (PML-WP0.6, ML-K05): 'checked' says the check ran, outcome says what was done about it."""
    ds: Any = ext.get("domain_shift")
    if not isinstance(ds, dict):
        return
    p = "$.extension.domain_shift"
    if "status" not in ds:
        rep.add("unresolved", f"{p}.status", "ml.domain_shift_status_missing",
                "the domain-shift record has no status: say whether the check ran (checked, not-checked, failed)")
    control = ds.get("control_sample")
    if isinstance(control, str) and _sample_name(control) in TRAINING_SAMPLE_NAMES:
        rep.add("unresolved", f"{p}.control_sample", "ml.domain_shift_on_training_sample",
                f"the control sample '{control}' is the training sample: a domain-shift check compares the model's "
                "inputs or outputs on data (or a data-like control sample) with simulation")
    outcome = ds.get("outcome")
    if ds.get("status") == "checked" and outcome is None:
        rep.add("unresolved" if native else "warning", f"{p}.outcome", "ml.domain_shift_outcome_missing",
                "the check ran but its outcome is not recorded: no-shift, corrected, bounded-by-nuisance or uncorrected")
    if outcome in ("bounded-by-nuisance", "uncorrected") and not ds.get("nuisance"):
        rep.add("unresolved", f"{p}.nuisance", "ml.domain_shift_uncorrected",
                f"outcome {outcome} without a nuisance: a shift that is neither corrected nor carried by a nuisance "
                "parameter in the downstream likelihood biases the result")


THEORY_SEMANTICS_FROM = "2.6.0"  # theory-spec and prediction rules apply natively from this contract version
# CV-CRPROP (cr-propagation r4, one gating constant for the campaign; A2 sets it, C1 reuses it): the object-form
# degenerate_directions rules (_degeneracy_entries) apply natively from this unreleased contract version, an older
# artifact gets them only under --strict. The number is fixed at release.
CRPROP_FROM = "3.14.0"
# Provider-side modulation (contracts 3.15.0, cr-propagation decision B1.1, work package K2): the cr-provider/1
# declaration's optional modulation block (schema cr_provider.json; checked by core/provider) and the prediction rule
# _modulation_rules apply natively from this version; an older prediction gets the rule only under --strict.
MODULATION_FROM = "3.15.0"
# Conformance tied to the provider version (contracts 3.16.0, cr-propagation decision B1.3, work package L2): from this
# version the cr-provider/1 declaration's modulation.conformance.result names the provider version it was obtained at
# and core/provider refuses a declaration whose provider version differs. Declarations carry no contract_version, so the
# constant gates no artifact rule; it records the version from which the field is required (cr_provider.json).
CONFORMANCE_VERSION_FROM = "3.16.0"
MODULATION_PARAMETER = re.compile(r"^phi_[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*_gv$")
STRONG_STATUSES = {"formal-proof", "analytic-derivation"}


def _theory_semantics(doc: dict, ext: dict, vocab: Vocabulary, rep: Report, crprop_rules: bool = False) -> None:
    """theory-spec and prediction rules of contracts 2.6.0 (hep-theory audit 2026-10-13). Native for artifacts of
    contract 2.6.0 or later; an older artifact gets them only in strict mode, at the same level, so its promised outcome
    is unchanged.
    theory-spec: errors for a perturbative argument without an order, an asymptotic argument without a limit, a
    formal proof or analytic derivation with no check run, a check result outside check_results, an empty validity
    domain, and a cosmic-ray-propagation model without degenerate_directions; a warning for each core convention key
    that is neither given (a value or 'not-applicable') nor listed in 'inapplicable'.
    prediction: errors for 'observed', for 'validated-in-scope' without a linked theory-spec input that carries it,
    and for a scale envelope without an envelope_prescriptions term or with values that are not [min, max] (bounds
    per bin for a binned envelope); unresolved when neither theory_spec_ref nor derivation_status links the
    prediction to its derivation; a warning for a truncation without a truncation_methods term.
    With crprop_rules (contracts 3.14.0, CRPROP_FROM, or --strict): errors for an object-form degenerate direction
    without evidence, with evidence outside degeneracy_evidence, or without the range where it holds, and for a
    transport diffusion break that is half-specified or of an unknown kind (CRPROP-B1X)."""
    if doc.get("artifact_type") == "theory-spec":
        _theory_spec_rules(ext, vocab, rep, crprop_rules)
    else:
        _prediction_rules(doc, ext, vocab, rep)


def _term_ok(vocab: Vocabulary, name: str, term) -> bool:
    return isinstance(term, str) and (vocab.has(name, term) or bool(NAMESPACED.match(term)))


def _theory_spec_rules(ext: dict, vocab: Vocabulary, rep: Report, crprop_rules: bool = False) -> None:
    conv: Any = ext.get("conventions") if isinstance(ext.get("conventions"), dict) else {}
    listed = set(ext.get("inapplicable") or [])
    # conditional keys (contracts 3.10.0) are required only by the module that names them, not by every derivation
    core_keys = sorted(vocab.core("convention_keys") - vocab.core("conditional_convention_keys"))
    absent = [k for k in core_keys if k not in listed and (conv.get(k) is None or (isinstance(conv.get(k), str)
                                                                                  and not conv[k].strip()))]
    if absent:
        rep.add("warning", "$.extension.conventions", "theory.conventions_incomplete",
                f"core convention keys {absent} are neither given nor marked 'not-applicable' (or listed in "
                "'inapplicable'): a conventions block travels with every derivation")
    status = ext.get("derivation_status")
    if status == "perturbative-argument" and _blank(ext.get("order")):
        rep.add("error", "$.extension.order", "theory.order_missing",
                "a perturbative argument states its order")
    if status == "asymptotic-argument" and _blank(ext.get("limit")):
        rep.add("error", "$.extension.limit", "theory.limit_missing",
                "an asymptotic argument states the limit it holds in ('limit')")
    checks = ext.get("checks_run") or []
    if status in STRONG_STATUSES and not checks:
        rep.add("error", "$.extension.checks_run", "theory.unchecked_strong_status",
                f"'{status}' with no check run: list the checks (units, limits, symmetries, ...) or lower the status")
    for i, c in enumerate(checks):
        if isinstance(c, dict) and not (isinstance(c.get("result"), str) and vocab.has("check_results", c["result"])):
            rep.add("error", f"$.extension.checks_run[{i}].result", "theory.check_result_vocab",
                    f"check result {c.get('result')!r} is not one of {sorted(vocab.core('check_results'))}")
    if ext.get("validity_domain") == {}:
        rep.add("error", "$.extension.validity_domain", "theory.validity_empty",
                "the validity domain is empty: state where the result holds")
    model: Any = ext.get("model") if isinstance(ext.get("model"), dict) else {}
    if model.get("family") == "cosmic-ray-propagation" and not any(
            not _blank(d, entry_object=True) for d in ext.get("degenerate_directions") or []):
        rep.add("error", "$.extension.degenerate_directions", "theory.degeneracy_missing",
                "a cosmic-ray propagation model lists the parameter combinations the data cannot separate "
                "(degenerate_directions, e.g. 'D0/L')")
    if crprop_rules:
        _degeneracy_entries(ext, vocab, rep)
        _transport_breaks(ext, rep)


def _degeneracy_entries(ext: dict, vocab: Vocabulary, rep: Report) -> None:
    """Object-form degenerate directions (contracts 3.14.0, CRPROP_FROM; cr-propagation plan r3 section 5.4, rule P7):
    each object records the evidence behind it, a core degeneracy_evidence term (a Fisher screen is a local linear
    screen; a conclusion needs a profile scan or posterior samples), and the parameter range where it holds. A string
    entry keeps its meaning and is not checked here."""
    entries = ext.get("degenerate_directions")
    for i, d in enumerate(entries if isinstance(entries, list) else []):
        if not isinstance(d, dict):
            continue
        p = f"$.extension.degenerate_directions[{i}]"
        evidence = d.get("evidence")
        if _blank(evidence):
            rep.add("error", f"{p}.evidence", "theory.degeneracy_evidence_missing",
                    f"degenerate direction {d.get('combination')!r} states its evidence, one of "
                    f"{sorted(vocab.core('degeneracy_evidence'))}")
        elif evidence not in vocab.core("degeneracy_evidence"):  # core terms only: no profile extension
            rep.add("error", f"{p}.evidence", "theory.degeneracy_evidence_unknown",
                    f"evidence {evidence!r} is not one of {sorted(vocab.core('degeneracy_evidence'))}")
        ranges = d.get("valid_range")
        if not isinstance(ranges, dict) or not ranges or not all(
                isinstance(r, dict) and ("min" in r or "max" in r) for r in ranges.values()):
            rep.add("error", f"{p}.valid_range", "theory.degeneracy_range_missing",
                    f"degenerate direction {d.get('combination')!r} records the parameter range where it holds "
                    "(valid_range, e.g. {'L_kpc': {'min': 2, 'max': 6}})")


# Diffusion breaks of the transport block (contracts 3.14.0, CRPROP_FROM; cr-propagation decision A1.7, work package
# B1X): kind -> the fields that fix the break (rigidity, slope on the far side of the break, smoothness).
TRANSPORT_BREAK_FIELDS = {"low": ("R_break_gv", "delta_below", "s"), "high": ("R_break_gv", "delta_above", "s")}


def _transport_breaks(ext: dict, rep: Report) -> None:
    """transport.diffusion.breaks (contracts 3.14.0, CRPROP_FROM): a low break states R_break_gv, delta_below and s, a
    high break R_break_gv, delta_above and s; a break with only some of them, or with the slope of the other kind, is
    half-specified and refused (theory.transport_break_incomplete), and a kind other than low or high is refused
    (theory.transport_break_kind_unknown). The schema cannot make a field depend on kind, hence this rule."""
    transport = ext.get("transport")
    diffusion = transport.get("diffusion") if isinstance(transport, dict) else None
    breaks = diffusion.get("breaks") if isinstance(diffusion, dict) else None
    for i, brk in enumerate(breaks if isinstance(breaks, list) else []):
        if not isinstance(brk, dict):
            continue
        p = f"$.extension.transport.diffusion.breaks[{i}]"
        kind = brk.get("kind")
        if kind not in TRANSPORT_BREAK_FIELDS:
            rep.add("error", f"{p}.kind", "theory.transport_break_kind_unknown",
                    f"break kind {kind!r} is not one of {sorted(TRANSPORT_BREAK_FIELDS)}")
            continue
        missing = [k for k in TRANSPORT_BREAK_FIELDS[kind] if not isinstance(brk.get(k), (int, float))
                   or isinstance(brk.get(k), bool)]
        other = {f for fields in TRANSPORT_BREAK_FIELDS.values() for f in fields} - set(TRANSPORT_BREAK_FIELDS[kind])
        foreign = sorted(k for k in other if k in brk)
        if missing or foreign:
            rep.add("error", p, "theory.transport_break_incomplete",
                    f"a {kind} break is fixed by {list(TRANSPORT_BREAK_FIELDS[kind])}"
                    + (f"; missing {missing}" if missing else "")
                    + (f"; {foreign} belong to the other kind of break" if foreign else ""))


def _prediction_rules(doc: dict, ext: dict, vocab: Vocabulary, rep: Report) -> None:
    status = set(doc.get("status", []))
    if "observed" in status:
        rep.add("error", "$.status", "prediction.status_upgraded", "a prediction is not 'observed'")
    if "validated-in-scope" in status:
        ref = ext.get("theory_spec_ref")
        linked = [i for i in doc.get("inputs", []) if isinstance(i, dict) and i.get("artifact_type") == "theory-spec"
                  and (ref is None or ref in (i.get("ref"), i.get("artifact_id")))]
        if not any("validated-in-scope" in (i.get("status") or []) for i in linked):
            rep.add("error", "$.status", "prediction.status_upgraded",
                    "'validated-in-scope' needs a linked theory-spec input that carries it (a status is never upgraded "
                    "when a result is reused)")
    if _blank(ext.get("theory_spec_ref")) and _blank(ext.get("derivation_status")):
        rep.add("unresolved", "$.extension", "prediction.spec_unlinked",
                "no theory_spec_ref and no derivation_status: the prediction is not linked to its derivation")
    vals: Any = ext.get("values") if isinstance(ext.get("values"), dict) else {}
    n_bins = len(vals.get("values") or [])
    for i, u in enumerate(ext.get("uncertainties", [])):
        path = f"$.extension.uncertainties[{i}]"
        if u.get("kind") == "scale-envelope":
            if not _term_ok(vocab, "envelope_prescriptions", u.get("prescription")):
                rep.add("error", f"{path}.prescription", "prediction.envelope_prescription",
                        f"a scale envelope names its prescription, one of "
                        f"{sorted(vocab.core('envelope_prescriptions'))} or a namespaced '<ns>:<term>'; "
                        f"got {u.get('prescription')!r}")
            ev = u.get("values")
            if ev is not None and not (len(ev) == 2 and ev[0] <= ev[1]):
                rep.add("error", f"{path}.values", "prediction.envelope_prescription",
                        f"envelope values must be one [min, max] pair with min <= max, got {ev}; a binned envelope "
                        "uses bounds {lower, upper} with one entry per bin")
            b: Any = u.get("bounds")
            if isinstance(b, dict):
                lo, hi = b.get("lower") or [], b.get("upper") or []
                if len(lo) != len(hi) or (n_bins and len(lo) != n_bins) or any(x > y for x, y in zip(lo, hi)):
                    rep.add("error", f"{path}.bounds", "prediction.envelope_prescription",
                            f"bounds need lower <= upper bin by bin and one entry per bin ({n_bins} bins); "
                            f"got {len(lo)} lower and {len(hi)} upper")
        if u.get("kind") == "truncation" and not _term_ok(vocab, "truncation_methods", u.get("method")):
            rep.add("warning", f"{path}.method", "prediction.truncation_method",
                    f"a truncation estimate names its method, one of "
                    f"{sorted(vocab.core('truncation_methods'))}; got {u.get('method')!r}")


def _modulation_rules(ext: dict, rep: Report) -> None:
    """A prediction is modulated once, at the force-field potential of one period (contracts 3.15.0, MODULATION_FROM):
    an error when its parameter_point carries more than one nonzero phi_<period>_gv (modulated twice, or a mixture of
    periods that no single potential describes)."""
    point = ext.get("parameter_point")
    if not isinstance(point, dict):
        return
    phis = sorted(k for k, v in point.items() if isinstance(k, str) and MODULATION_PARAMETER.match(k)
                  and isinstance(v, (int, float)) and not isinstance(v, bool) and v != 0)
    if len(phis) > 1:
        rep.add("error", "$.extension.parameter_point", "prediction.modulated_twice",
                f"the parameter point carries the force-field potentials {phis}: a prediction is modulated once, at "
                "the potential of one data period")


MEASUREMENT_SEMANTICS_FROM = "2.6.0"  # measurement-spec semantic rules apply natively from this contract version
MISSING_MARKERS = ("unknown", "not-provided")  # 'not-applicable' is a statement, not an open input
NORMALIZATION_CORRECTIONS = {"luminosity": "integrated-luminosity", "exposure": "exposure", "livetime": "live-time"}
ESTIMAND_MIN_WORDS = 5
MEASUREMENT_KEYS = {
    "extension": {"estimand", "observable", "species_or_process", "period", "selections", "backgrounds", "corrections",
                  "systematics", "blinding", "experiment_fields", "ratio", "no_backgrounds_reason", "notes", "eras",
                  "coupled_backgrounds", "cross_checks", "method_validation_plan"},
    "selections": {"name", "id", "definition", "conditional_denominator", "validation", "efficiency", "evidence_ids",
                   "notes", "status", "order", "applied_in", "variable", "value", "unit", "ref", "region"},
    "backgrounds": {"name", "id", "estimator", "control_region", "constraint", "closure", "normalization", "shape",
                    "evidence_ids", "notes", "status", "processes", "method", "ref", "uncertainty", "value", "unit",
                    "transfer_factor", "template"},
    "corrections": {"effect_id", "category", "applied_in", "value", "unit", "exact_zero", "ref", "evidence_ids",
                    "source", "notes", "uncertainty", "status", "conditional_denominator", "method", "definition",
                    "name", "factor_of", "extrapolation", "proxy_species"},
    "systematics": {"name", "source", "effect", "applied_via", "affected_processes", "correlation_key", "payload",
                    "validation", "magnitude", "evidence_ids", "notes", "status", "correlation_evidence",
                    "proposed_scheme", "ref", "periods", "regions", "value", "unit", "scaling", "era_correlation"},
    "eras": {"id", "start", "end", "kind", "source", "corrections", "shared_corrections", "versions", "evidence_ids",
             "notes"},
    "coupled_backgrounds": {"background", "species", "treatment", "source", "evidence_ids", "notes"},
    "cross_checks": {"name", "kind", "sigma_delta_method", "n_checks_in_family", "result_ref", "outcome", "disposition",
                     "evidence_ids", "notes"},
    "method_validation_plan": {"test", "sample", "injected_values", "metric", "threshold", "action",
                               "fixed_before_unblinding", "result_ref", "outcome", "evidence_ids", "notes"},
    "extrapolation": {"variable", "fit_families", "validation_region", "start", "max_range", "basis"},
    "blinding": {"blinded", "mask", "unblinding_record_ref", "mode", "hidden_parameter", "procedure_ref"},
    "proposed_scheme": {"model", "length", "tau", "rho", "pivot", "correlation", "basis", "variance_fraction"},
}
# v6.3 D05a: correction keys of a measurement-spec, known only when the spec declares the capability (an older reader
# refuses such a spec through contract.unknown_capability; without it the keys stay measurement.unknown_key warnings).
# The R4 keys follow contracts/schemas/recipe.json (correction_key); application_id names a recipe step_id.
CORRECTION_KEYS_CAPABILITY = "measurement:correction-keys-v1"
CORRECTION_KEY_PATTERNS = {"target_scope": r"[A-Za-z0-9][A-Za-z0-9_.:/+-]{0,127}", "calibration_digest": r"[0-9a-f]{64}|none",
                           "variation_id": r"[a-z0-9][a-z0-9_-]{0,63}", "stage": r"[a-z0-9][a-z0-9_-]{0,63}",
                           "application_id": r"[a-z0-9][a-z0-9_-]{0,63}"}
# contracts 3.40.0: the binding of a measurement-spec to a trigger-design, known only with the capability. Without it the
# keys are an error (not a warning, as for the correction keys), so no reader ignores the binding.
TRIGGER_DESIGN_CAPABILITY = "measurement:trigger-design-v1"
TRIGGER_BINDING_FROM = "3.40.0"  # the rule on what a bound measurement-spec carries applies from this version
_ISO_DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?([T ].*)?$")


def _norm_id(text) -> str:
    """Comparison form of an identifier: case, '-', '_' and spaces ignored."""
    return re.sub(r"[\s_-]+", "", str(text)).lower()


KEY_CHECK_NOUNS = {"measurement": ("measurement-spec", " (profile fields go under experiment_fields)"),
                   "ml": ("ml-artifact", " (namespaced keys '<ns>:<key>' are allowed for extra fields)"),
                   "response": ("response", " (namespaced '<ns>:<key>' fields are accepted)")}


def _key_checks(item, known: set[str], path: str, rep: Report, kind: str = "measurement") -> None:
    """Unknown keys are warnings; a near-miss of a known key is an error (the field it should fill is missing).
    `kind` names the artifact family: codes are <kind>.misspelled_key and <kind>.unknown_key."""
    import difflib
    if not isinstance(item, dict):
        return
    noun, hint = KEY_CHECK_NOUNS.get(kind, (kind, ""))
    for key in sorted(item):
        if key in known or NAMESPACED.match(key):
            continue
        near = difflib.get_close_matches(key, sorted(known), n=1, cutoff=0.85)
        if near:
            rep.add("error", f"{path}.{key}", f"{kind}.misspelled_key",
                    f"'{key}' is not a {noun} field; did you mean '{near[0]}'?")
        else:
            rep.add("warning", f"{path}.{key}", f"{kind}.unknown_key",
                    f"'{key}' is not a {noun} field: no rule or consumer reads it{hint}")


def _markers(value, path: str):
    """(path, marker) for every string equal to a missing marker inside value."""
    if isinstance(value, str) and value in MISSING_MARKERS:
        yield path, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _markers(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _markers(v, f"{path}[{i}]")


def _listed(path: str, unresolved) -> bool:
    """An unresolved_inputs entry names this field: it contains the field's key (or its path)."""
    key = re.sub(r"\[\d+\]", "", path.rsplit(".", 1)[-1])
    rel = path.replace("$.extension.", "")
    entries = [str(e) for e in unresolved] if isinstance(unresolved, list) else []
    return any(rel in e or re.search(rf"(^|[^A-Za-z0-9_]){re.escape(key)}([^A-Za-z0-9_]|$)", e) for e in entries)


def _named(path: str, unresolved: list) -> bool:
    """An entry names this field and not only a word like its key: it starts with the key (after an optional [tag]) or
    holds the end of the path from at least the parent on."""
    parts = path.replace("$.extension.", "").split(".")
    key = re.sub(r"\[\d+\]", "", parts[-1])
    start = re.compile(rf"\W*(\[[^\]]*\]\s*)?(extension\.)?{re.escape(key)}([^A-Za-z0-9_]|$)")
    tail = ".".join(parts[-2:]) if len(parts) > 1 else None
    return any(start.match(str(e)) or (tail is not None and tail in str(e)) for e in unresolved)


def _is_zero(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0


# Strings that fill a required text field without stating anything (triage T11, T12). A missing marker ('unknown',
# 'not-provided') is not one of them: it goes through the unresolved_inputs rule.
PLACEHOLDER_TOKENS = frozenset({"n/a", "na", "none", "null", "tbd", "todo", "-", "--", "?", "..."})


def _placeholder(v) -> bool:
    """A non-blank string that is only a placeholder token (case and surrounding space ignored)."""
    return isinstance(v, str) and v.strip().lower() in PLACEHOLDER_TOKENS


def _mask_names_something(mask: dict) -> bool:
    """A blinding mask with a non-blank region name or an interval dict with a non-blank variable (triage T14)."""
    regions, intervals = mask.get("regions"), mask.get("intervals")
    return any(not _blank(r) for r in (regions if isinstance(regions, list) else [])) or \
        any(isinstance(iv, dict) and not _blank(iv.get("variable")) for iv in (intervals if isinstance(intervals, list) else []))


def _trigger_binding(doc: dict, ext: dict, rep: Report) -> None:
    """contracts 3.40.0: trigger_design_ref (the trigger-design file, relative to the project root) and
    corrections[].trigger_plan_ref (the efficiency_plan entry that measures the correction). They need the capability
    measurement:trigger-design-v1 in a spec of any version. A bound spec lists the design in inputs[] with its sha256, and its
    trigger_efficiency correction names its plan entry; a plan entry without a design is an error.
    contracts/trigger_design.py check resolves both."""
    x = "$.extension"
    corrections = [c for c in ext.get("corrections", []) if isinstance(c, dict)] if isinstance(ext.get("corrections"), list) else []
    used = [(f"{x}.trigger_design_ref", ext["trigger_design_ref"])] if "trigger_design_ref" in ext else []
    used += [(f"{x}.corrections[{i}].trigger_plan_ref", c["trigger_plan_ref"])
             for i, c in enumerate(corrections) if "trigger_plan_ref" in c]
    for path, value in used:
        if TRIGGER_DESIGN_CAPABILITY not in (doc.get("required_capabilities") or []):
            rep.add("error", path, "measurement.trigger_design_capability_missing",
                    f"declare '{TRIGGER_DESIGN_CAPABILITY}' in required_capabilities, so that a reader without it refuses the spec")
        if _blank(value) or not isinstance(value, str):
            rep.add("error", path, "measurement.bad_trigger_design_ref", f"{value!r} is not a reference")
    ref = ext.get("trigger_design_ref")
    if ref is None and used:
        rep.add("error", f"{x}.corrections", "measurement.trigger_design_ref_missing",
                "trigger_plan_ref names a plan of the design in trigger_design_ref: give both")
    if ref is None or not _at_least(doc.get("contract_version"), TRIGGER_BINDING_FROM):
        return
    if not any(i.get("ref") == ref and i.get("artifact_type") == "trigger-design" and i.get("sha256") for i in doc.get("inputs", [])):
        rep.add("error", "$.inputs", "measurement.trigger_design_input_missing",
                f"list the trigger-design '{ref}' in inputs[] with artifact_type trigger-design and its sha256")
    triggers = [c for c in corrections if _norm_id(str(c.get("category", "")).split(":", 1)[-1]) == "triggerefficiency"]
    if not triggers or any("trigger_plan_ref" not in c for c in triggers):
        rep.add("error", f"{x}.corrections", "measurement.trigger_plan_ref_missing",
                "a spec bound to a trigger-design has a trigger_efficiency correction whose trigger_plan_ref names the "
                "efficiency plan entry that measures it")


# blinding.mode (contracts 3.39.0). A hidden value (offset, seed, salt) is looked for only while the spec is blinded and
# states a mode other than region. The search is by pattern and partial: numbers written in words, for example, are not found.
_OFFSET_WORD = re.compile(r"offset|shift", re.I)
_UNIT = r"(?:[munpfkMGT]?eV|%|per ?cent|[munpf]?s|[mcku]?m)(?![A-Za-z])"
# digits that belong to a name, a date or a pointer. Order matters: the general word with digits comes last.
_NAME_WITH_DIGITS = re.compile(
    r"\b\d{4}-\d\d-\d\d\b|\b(?:in|since) (?:19|20)\d\d\b"
    r"|\b(?:[Ss]ec(?:tion|\.)?|[Rr]un|[Pp]eriod|[Ee]ra|[Pp]hase|[Tt]able|[Ff]ig(?:ure|\.)?|[Ee]q\.?|[Pp]age|[Vv]ersion) ?\d+\b"
    r"|\(g ?[-−] ?2\)/2\b|\bg ?[-−] ?2\b|\bT_?1/2\b|\b[A-Za-z]+_?\{\d/\d\}"                                             # g-2, T_1/2, tau_{1/2}
    r"|(?<![\w.+−-])[02] ?(?:ν|nu|v)(?:ββ|bb|betabeta)?(?!\w)"                                       # 0vbb, 2nubb
    r"|(?<![\w.+−-])\d ?(?:theta|beta|phi|gamma)(?:_\{?\w+\}?)?(?![A-Za-z])"                         # 2theta_13, 2 gamma
    r"|(?<![\w.])[A-Z][a-z]?-\d{1,3}m?\b(?!\.\d)|\b3 ?\+ ?[123]\b(?= (?:sterile|neutrino|flavou?r|model|scheme))"    # Xe-136, 3+1
    r"|\bat \d+(?:\.\d+)? ?TeV\b|\b\d+(?:\.\d+)? ?TeV(?= (?:data|collisions|run)\b)"                   # at 13 TeV
    r"|(?<![\w.+−-])\d[- ](?:lepton|muon|electron|photon|neutrino|pion|kaon|jet|prong|track|body|flavou?r)s?\b"
    r"|(?<![\w.+−-])(?<![=:] )\^?\{?\d{1,3}m?\}?(?!Hz|Pa)(?:[A-Z][a-z]|[HBCNOFPSK])(?![A-Za-z])"     # 76Ge, ^{136}Xe, 14C
    r"|(?<![\w.+−-])\d+(?:\.\d+)? ?[MGT]eV (?:Higgs|scalar|boson|resonance)\b"                       # 125 GeV Higgs
    r"|[^\W\d_][\w*']*(?:\(\d+[A-Za-z]*\)\d*)?(?:\^\{?\d\}?)?|_\{?\w+\}?")                           # X(3872), m^2_{21}
_DESIGN_KEYS = ("procedure", "custodians", "unblinding_criteria")  # their numbers belong to the design, unless tied to the value
_BOUNDS = ("low", "high", "min", "max", "range", "edges")
_WORD_THEN_NUMBER = re.compile(r"(?:offset|shift|value|scale|seed|salt)s?[\W_]*\d", re.I)
_VALUE_ASSIGNED = re.compile(r"(?:offset|shift|value|seed|salt)s?(?:\s*(?:=|:|\bis\b|\bof\b)\s*|\s+)[+−-]?\.?\d"
                             r"|\d\s+(?:salt|fake|injected)\s+(?:signal\s+)?events?\b", re.I)
# Outside the blinding block (white space and '_' collapsed to one blank first, so that no run of blanks is searched twice)
_HIDDEN_NAME = (r"(?:(?<![A-Za-z])(?:blind(?:ing|ed)?|hidden|secret)[ -](?:[A-Za-z0-9]+[ -]){0,2}?(?:offset|shift|seed|value)s?(?![A-Za-z])"
                r"|(?<![A-Za-z])salt(?:ed)? events?(?![A-Za-z]))")
_NUMBER = r"[+−-]? ?\.?\d"
_NUMBER_AS_VALUE = r"[+−-]? ?(?:\d+\.\d|\.\d|\d{1,30} ?" + _UNIT + ")"
_HIDDEN_VALUE_NAME = re.compile(_HIDDEN_NAME, re.I)
_HIDDEN_VALUE = re.compile(
    _HIDDEN_NAME + r"(?: ?(?:(?:[=:~≈±]|of|by|is|was|are|were|equals?|about|approximately|around) ?){1,4}" + _NUMBER
    + r"| ?[(,]? ?" + _NUMBER_AS_VALUE + "| " + _NUMBER + r"\d{0,30}(?=$|[.,;)])"
    + r"|[^.;\d]{0,60}(?:=| is| was| equals) ?" + _NUMBER + r"|[^.;\d]{0,60} (?:of|by|to) (?:about )?" + _NUMBER_AS_VALUE + ")"
    r"|\d (?:(?:injected|fake|hidden|added|synthetic) )?salt(?:ed)? events?\b", re.I)


def _one_blank(text: str) -> str:
    return re.sub(r"[\s_]+", " ", text)


def _leaves(value, path: str, key: str = ""):
    """(path, last dict key, scalar) of every scalar inside value."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _leaves(v, f"{path}.{k}", str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _leaves(v, f"{path}[{i}]", key)
    else:
        yield path, key, value


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _gives_number(v) -> bool:
    """A number, or a text with a number that is not part of a name such as X(3872)."""
    if isinstance(v, str):
        return bool(_WORD_THEN_NUMBER.search(v) or re.search(r"\d", _NAME_WITH_DIGITS.sub(" ", v)))
    return _is_number(v)


def _hidden_values(doc: dict, bl: dict):
    """(path, text) where a blinded spec gives the value that its mode hides; text is the entry or the key that holds it, and
    the path of a key is that of its parent. In the blinding block every number counts, except in the design texts, the bounds of a
    mask that is not about a hidden offset, references, dates and names; elsewhere only a number tied to words such as 'hidden offset',
    'blinding seed' or 'salt events'."""
    x = "$.extension.blinding"
    if isinstance(bl.get("mode"), str) and _gives_number(bl["mode"]):
        yield f"{x}.mode", bl["mode"]

    def keys(value, path):
        if isinstance(value, dict):
            for k, v in value.items():
                if _gives_number(str(k)):
                    yield path, str(k)
                yield from keys(v, f"{path}.{k}")
        elif isinstance(value, list):
            for i, v in enumerate(value):
                yield from keys(v, f"{path}[{i}]")
    yield from keys(bl, x)
    for key, block in bl.items():
        if key in ("blinded", "mode", "mask"):
            continue
        for path, last, leaf in _leaves(block, f"{x}.{key}", key):
            if key in _DESIGN_KEYS or last.endswith(("_ref", "_ids")):  # a reference has digits of its own
                found = isinstance(leaf, str) and bool(_VALUE_ASSIGNED.search(leaf))
            else:
                found = _gives_number(leaf)
            if found:
                yield path, str(leaf)
    mask: Any = bl.get("mask") if isinstance(bl.get("mask"), dict) else {}
    for kind, entries in mask.items():
        for i, entry in enumerate(entries if isinstance(entries, list) else [entries]):
            about_offset = bl.get("mode") == "hidden-offset" and any(isinstance(leaf, str) and _OFFSET_WORD.search(leaf) for _, _, leaf in _leaves(entry, ""))
            for path, last, leaf in _leaves(entry, f"{x}.mask.{kind}[{i}]", kind):
                if about_offset or (_is_number(leaf) and last not in _BOUNDS):
                    found = _gives_number(leaf)
                else:
                    found = isinstance(leaf, str) and bool(_VALUE_ASSIGNED.search(leaf))
                if found:
                    yield path, str(leaf)

    def walk(value, path, named=False):
        """named: a key or name above says that the numbers here are those of a hidden value."""
        if isinstance(value, dict):
            own = any(isinstance(value.get(k), str) and _HIDDEN_VALUE_NAME.search(_one_blank(value[k]))
                      for k in ("name", "id", "effect_id", "source", "parameter"))
            for k, v in value.items():
                if path == "$.extension" and k == "blinding":
                    continue
                key = _one_blank(str(k))
                if _HIDDEN_VALUE.search(key):
                    yield path, str(k)
                yield from walk(v, f"{path}.{k}", named or bool(_HIDDEN_VALUE_NAME.search(key))
                                or (own and k in ("value", "magnitude", "offset", "shift")))
        elif isinstance(value, list):
            for i, v in enumerate(value):
                yield from walk(v, f"{path}[{i}]", named)
        elif (named and _gives_number(value)) or (isinstance(value, str) and _HIDDEN_VALUE.search(_one_blank(value))):
            yield path, str(value)
    yield from walk(doc, "$")


def _hides_a_value(bl) -> bool:
    return isinstance(bl, dict) and bl.get("blinded") is True and bl.get("mode") not in (None, "region")


_NUMBER_TOKEN = re.compile(r"(?<![\d.])\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?")


def _same_number(token: str) -> str:
    """One spelling for 3.25, 3,25, 3.250 and 325e-2 (six significant digits)."""
    return f"{float(token.replace(',', '.')):.5e}"


def _number_forms(token: str) -> set[str]:
    """The number, and with a decimal part also as a percentage and as a fraction."""
    value = float(token.replace(",", "."))
    return {f"{v:.5e}" for v in ((value, value * 100, value / 100) if value % 1 else (value,))}


def without_hidden_values(doc, findings: list[tuple]) -> list[tuple]:
    """(severity, code, path, message) findings of a measurement-spec, with no hidden value in a path or message: a finding of
    another rule on the same entry would repeat it."""
    ext: Any = doc.get("extension") if isinstance(doc, dict) else None
    if not isinstance(ext, dict) or doc.get("artifact_type") != "measurement-spec" or not _hides_a_value(ext.get("blinding")):
        return findings
    texts = {text for _, text in _hidden_values(doc, ext["blinding"])}
    if not texts:
        return findings
    numbers: set[str] = set()
    for text in texts:
        for token in _NUMBER_TOKEN.findall(text):
            if len(token) > 1 or text.strip(" +−-") == token:
                numbers.update(_number_forms(token))
    phrases = [text for text in texts if not _NUMBER_TOKEN.fullmatch(text.strip(" +−-"))]

    def first(text: str) -> int:
        """Where the first hidden text or number starts, -1 without one. Numbers are compared by value."""
        hits = [text.find(phrase) for phrase in phrases if phrase in text]
        hits += [m.start() for m in _NUMBER_TOKEN.finditer(text) if _same_number(m.group()) in numbers][:1]
        return min(hits, default=-1)
    out = []
    for severity, code, path, message in findings:
        start = first(re.sub(r"\[\d+\]", lambda m: "[" + " " * (len(m.group()) - 2) + "]", path))  # a list index is no value
        if start >= 0:
            path = re.sub(r"[.\[][^.\[]*$", "", path[:start]) or "$"
        if first(message) >= 0:
            message = "text withheld: it may repeat the value that the blinding hides"
        out.append((severity, code, path, message))
    return out


def _names_something(v) -> bool:
    """A text that states something, or a missing marker (left to the unresolved_inputs rule)."""
    return isinstance(v, str) and (v in MISSING_MARKERS or not (
        _blank(v) or _placeholder(v) or v.strip().lower() in ("not-applicable", *MISSING_MARKERS)))


def _blinding_mode_rules(doc: dict, bl: dict, rep: Report) -> None:
    """Rules of a blinded spec with a mode other than region, next to the mask rule and the 'observed' rule."""
    x, mode = "$.extension.blinding", bl.get("mode")
    if mode == "hidden-offset" and not _names_something(bl.get("hidden_parameter")):
        rep.add("error", f"{x}.hidden_parameter", "measurement.blinding_hidden_parameter_missing",
                "name the parameter or the offset that is hidden, never its value")
    if mode == "salting" and not _names_something(bl.get("procedure_ref")):
        rep.add("error", f"{x}.procedure_ref", "measurement.blinding_procedure_missing",
                "salting needs a reference to the collaboration's procedure (injection, population, removal)")
    for path in sorted({path for path, _ in _hidden_values(doc, bl)}):  # the message never repeats the value
        rep.add("error", path, "measurement.blinding_value_given",
                "this entry looks like the value that the blinding hides (offset, seed or salt): remove it from the "
                "spec, keep only the name, and report that it was seen")
    _key_checks(bl, MEASUREMENT_KEYS["blinding"], x, rep)


def _measurement_semantics(doc: dict, ext: dict, vocab: Vocabulary, rep: Report) -> None:
    """measurement-spec rules of contracts 2.6.0 (hep-measurement audit 2026-10-13): the SKILL.md invariants. Native for
    artifacts of contract 2.6.0 or later; an older artifact gets them only in strict mode, so its promised outcome is
    unchanged. Errors: no estimand sentence; a variable without unit and binning, no phase_space or frame; no
    selection, or a blank conditional denominator; no background without no_backgrounds_reason, a background without
    estimator or without control_region/constraint; a correction repeated (case and separators ignored), a category
    outside response_corrections / '<x>_efficiency' / '<ns>:<term>', a repeated category or a bare 'efficiency' next to
    a '<x>_efficiency', a chain item also in observable.included_corrections, a luminosity/exposure/livetime
    correction next to the normalization of the same kind; a zero normalization or correction value without
    exact_zero, a shape-only normalization with a numeric value; no systematic, a blank applied_via, a repeated
    systematic name; a missing marker not named in unresolved_inputs; a blinded spec without mask (except
    mode hidden-offset), or blinded with 'observed' status; a blinded spec with a mode whose hidden_parameter or
    procedure_ref is missing, or that gives the hidden value; a ratio quantity without ratio block, a ratio of a quantity to itself, no cancellation entry; a
    period ending before it starts; a misspelled key. Unresolved: a listed missing marker, a background without
    closure. Warnings: partial selection validation, a 'cancels' entry without verification, unknown keys; a conditional
    denominator that is not a string or is a placeholder ('n/a', 'none', 'tbd', ...), a placeholder
    no_backgrounds_reason, a blinding mask that names nothing (triage 2026-10-22: warnings, so older specs keep their
    outcome)."""
    obs: Any = ext.get("observable") if isinstance(ext.get("observable"), dict) else {}
    x = "$.extension"
    est = ext.get("estimand")
    if not (isinstance(est, str) and est.strip()):
        rep.add("error", f"{x}.estimand", "measurement.estimand_missing",
                "state the estimand in one sentence: quantity, species or process, variable and range, level, frame, "
                "what is held fixed")
    elif est not in MISSING_MARKERS and len(est.split()) < ESTIMAND_MIN_WORDS:
        rep.add("error", f"{x}.estimand", "measurement.estimand_not_a_sentence",
                f"'{est}' is not an estimand sentence (quantity, species or process, variable, range, level)")
    for i, var in enumerate(obs.get("variables", []) if isinstance(obs.get("variables"), list) else []):
        if isinstance(var, dict) and not (str(var.get("unit", "")).strip() and ("edges" in var or "points" in var)):
            rep.add("error", f"{x}.observable.variables[{i}]", "measurement.variable_incomplete",
                    f"variable '{var.get('name')}' needs a unit and edges or points")
    for key in ("phase_space", "frame"):
        if key not in obs:
            rep.add("error", f"{x}.observable.{key}", f"measurement.{key}_missing",
                    f"the observable needs '{key}' (or a missing marker listed in unresolved_inputs)")
    sels: Any = ext.get("selections")
    if isinstance(sels, list) and not sels:
        rep.add("error", f"{x}.selections", "measurement.selections_empty", "a measurement needs at least one selection")
    for i, s in enumerate(sels if isinstance(sels, list) else []):
        if not isinstance(s, dict):
            continue
        den = s.get("conditional_denominator")
        if isinstance(den, str) and not den.strip():
            rep.add("error", f"{x}.selections[{i}].conditional_denominator", "measurement.denominator_blank",
                    f"selection '{s.get('name')}' needs its conditional denominator")
        elif not isinstance(den, str) or _placeholder(den):  # a warning: older specs with these values stay valid
            rep.add("warning", f"{x}.selections[{i}].conditional_denominator", "measurement.denominator_placeholder",
                    f"selection '{s.get('name')}': conditional denominator {den!r} names no sample; state what the "
                    "selection is conditional on, or write a missing marker listed in unresolved_inputs")
        val = s.get("validation")
        if isinstance(val, dict) and not all(not _blank(val.get(k)) for k in ("metric", "threshold", "action")):
            rep.add("warning", f"{x}.selections[{i}].validation", "measurement.selection_validation_partial",
                    "selection validation needs metric, threshold and action")
        _key_checks(s, MEASUREMENT_KEYS["selections"], f"{x}.selections[{i}]", rep)
    bkgs: Any = ext.get("backgrounds")
    if isinstance(bkgs, list) and not bkgs and _blank(ext.get("no_backgrounds_reason")):
        rep.add("error", f"{x}.backgrounds", "measurement.backgrounds_empty",
                "no background listed: give each background, or state why there is none in no_backgrounds_reason")
    elif isinstance(bkgs, list) and not bkgs and _placeholder(ext.get("no_backgrounds_reason")):
        rep.add("warning", f"{x}.no_backgrounds_reason", "measurement.no_backgrounds_reason_placeholder",
                f"no_backgrounds_reason {ext.get('no_backgrounds_reason')!r} states no reason: say why the "
                "measurement has no background")
    for i, b in enumerate(bkgs if isinstance(bkgs, list) else []):
        if not isinstance(b, dict):
            continue
        p = f"{x}.backgrounds[{i}]"
        if _blank(b.get("estimator")):
            rep.add("error", f"{p}.estimator", "measurement.background_estimator_missing",
                    f"background '{b.get('name')}' needs an estimator")
        if _blank(b.get("control_region")) and _blank(b.get("constraint")):
            rep.add("error", p, "measurement.background_constraint_missing",
                    f"background '{b.get('name')}' needs a control_region or a constraint")
        if _blank(b.get("closure")):
            rep.add("unresolved", f"{p}.closure", "measurement.background_closure_missing",
                    f"background '{b.get('name')}' has no closure test yet")
        _key_checks(b, MEASUREMENT_KEYS["backgrounds"], p, rep)
    corrs = [c for c in ext.get("corrections", []) if isinstance(c, dict)] if isinstance(ext.get("corrections"), list) else []
    seen: dict[str, str] = {}
    for c in corrs:
        eid = c.get("effect_id")
        if isinstance(eid, str) and _norm_id(eid) in seen and seen[_norm_id(eid)] != eid:
            rep.add("error", f"{x}.corrections", "measurement.duplicate_correction",
                    f"'{eid}' and '{seen[_norm_id(eid)]}' are the same correction (case and separators ignored)")
        elif isinstance(eid, str):
            seen.setdefault(_norm_id(eid), eid)
    cats = [str(c.get("category", "")) for c in corrs]
    for i, cat in enumerate(cats):
        if not (vocab.has("response_corrections", cat) or NAMESPACED.match(cat)
                or re.fullmatch(r"[a-z][a-z0-9_]*_efficiency", cat)):
            rep.add("error", f"{x}.corrections[{i}].category", "measurement.unknown_correction_category",
                    f"'{cat}' is not a response_corrections term, a '<x>_efficiency' term or a namespaced '<ns>:<term>'")
    normed = [_norm_id(cat) for cat in cats]
    for cat in sorted({c for c in normed if normed.count(c) > 1}):
        rep.add("error", f"{x}.corrections", "measurement.correction_category_repeated",
                f"category '{cat}' appears twice: name each factor once (trigger_efficiency, selection_efficiency, ...)")
    bare = [c.split(":", 1)[-1] for c in cats]
    if "efficiency" in bare and any(c.endswith("_efficiency") for c in bare):
        rep.add("error", f"{x}.corrections", "measurement.correction_category_repeated",
                "a bare 'efficiency' next to a '<x>_efficiency' factor counts the efficiency twice")
    elif len({n for n, b in zip(normed, bare) if b == "efficiency"}) > 1 and len(set(normed)) == len(normed):
        # The same total efficiency under two namespaces ('efficiency' and '<ns>:efficiency'): _correction_classes
        # folds both into one class, but the error above needs a '_efficiency' suffix and the repeated-category error
        # keeps the namespace. A warning, not an error, so no artifact changes outcome (an error would be a contracts
        # major, docs/maintenance.md "Schema migration").
        both = sorted({c for c, b in zip(cats, bare) if b == "efficiency"})
        rep.add("warning", f"{x}.corrections", "measurement.efficiency_counted_twice_namespaced",
                f"categories {both} are the same efficiency under different namespaces: it is counted twice; keep one, "
                "or factorize it (trigger_efficiency, selection_efficiency, ...)")
    included = obs.get("included_corrections") if isinstance(obs.get("included_corrections"), list) else []
    chain = {_norm_id(c.get("effect_id", "")) for c in corrs} | set(normed)
    for item in included:
        if _norm_id(item) in chain:
            rep.add("error", f"{x}.observable.included_corrections", "measurement.correction_in_observable_and_chain",
                    f"'{item}' is already inside the observable and is applied again in the chain")
    norm: Any = obs.get("normalization") if isinstance(obs.get("normalization"), dict) else {}
    for i, cat in enumerate(bare):
        if NORMALIZATION_CORRECTIONS.get(cat) == norm.get("kind"):
            rep.add("error", f"{x}.corrections[{i}]", "measurement.normalization_double_counted",
                    f"a '{cat}' correction next to a '{norm.get('kind')}' normalization applies it twice")
    if _is_zero(norm.get("value")) and norm.get("exact_zero") is not True:
        rep.add("error", f"{x}.observable.normalization.value", "measurement.zero_value",
                "a normalization value of 0 needs \"exact_zero\": true; an unknown value is 'unknown', never 0")
    if norm.get("kind") == "shape-only" and isinstance(norm.get("value"), (int, float)) and not isinstance(norm.get("value"), bool):
        rep.add("error", f"{x}.observable.normalization.value", "measurement.shape_only_value",
                "a shape-only normalization carries no absolute value")
    for i, c in enumerate(corrs):
        if _is_zero(c.get("value")) and c.get("exact_zero") is not True:
            rep.add("error", f"{x}.corrections[{i}].value", "measurement.zero_value",
                    f"correction '{c.get('effect_id')}' has value 0 without \"exact_zero\": true")
        keyed = CORRECTION_KEYS_CAPABILITY in (doc.get("required_capabilities") or [])
        _key_checks(c, MEASUREMENT_KEYS["corrections"] | {"trigger_plan_ref"} | (set(CORRECTION_KEY_PATTERNS) if keyed else set()),
                    f"{x}.corrections[{i}]", rep)
        _key_checks(c.get("extrapolation"), MEASUREMENT_KEYS["extrapolation"], f"{x}.corrections[{i}].extrapolation", rep)
        if keyed:
            for key, pattern in CORRECTION_KEY_PATTERNS.items():
                if key in c and not (isinstance(c[key], str) and re.fullmatch(pattern, c[key])):
                    rep.add("error", f"{x}.corrections[{i}].{key}", "measurement.bad_correction_key",
                            f"{key} {c[key]!r} does not match {pattern} (the recipe correction-key form)")
    syst: Any = ext.get("systematics")
    if isinstance(syst, list) and not syst:
        rep.add("error", f"{x}.systematics", "measurement.systematics_empty",
                "no systematic listed: every measurement has at least one source (state its physical effect)")
    names = []
    for i, s in enumerate(syst if isinstance(syst, list) else []):
        if not isinstance(s, dict):
            continue
        if _blank(s.get("applied_via")):
            rep.add("error", f"{x}.systematics[{i}].applied_via", "measurement.applied_via_missing",
                    f"systematic '{s.get('name')}' needs applied_via (how the variation reaches the result)")
        if _norm_id(s.get("name", "")) in names:
            rep.add("error", f"{x}.systematics[{i}].name", "measurement.duplicate_systematic",
                    f"systematic '{s.get('name')}' is listed twice")
        names.append(_norm_id(s.get("name", "")))
        _key_checks(s, MEASUREMENT_KEYS["systematics"], f"{x}.systematics[{i}]", rep)
        scheme = s.get("proposed_scheme")  # free text, or a list with one entry per covariance block
        for k, block in enumerate(scheme if isinstance(scheme, list) else []):
            _key_checks(block, MEASUREMENT_KEYS["proposed_scheme"], f"{x}.systematics[{i}].proposed_scheme[{k}]", rep)
    for path, marker in _markers(ext, x):
        if _listed(path, doc.get("unresolved_inputs")):
            rep.add("unresolved", path, "measurement.input_unresolved", f"'{marker}': listed in unresolved_inputs")
            if not _named(path, doc["unresolved_inputs"]):
                rep.add("warning", path, "measurement.unresolved_entry_ambiguous",
                        "an entry of unresolved_inputs only mentions this field's key as a word: start the entry with the "
                        "field or its path, for example 'period: not provided yet'")
        else:
            rep.add("error", path, "measurement.unresolved_not_listed",
                    f"'{marker}' is not named in unresolved_inputs: list every open input explicitly")
    bl: Any = ext.get("blinding")
    if isinstance(bl, dict) and bl.get("blinded") is True:
        mask: Any = bl.get("mask")
        mode = bl.get("mode")
        if mode == "hidden-offset" and mask is None:
            pass  # hidden_parameter says what is hidden; a missing marker as mode keeps the mask rule
        elif mode != "hidden-offset" and not (isinstance(mask, dict) and (mask.get("regions") or mask.get("intervals"))):
            rep.add("error", f"{x}.blinding.mask", "measurement.blinding_mask_missing",
                    "a blinded measurement needs its mask (regions or observable intervals)")
        elif not _mask_names_something(mask):
            rep.add("warning", f"{x}.blinding.mask", "measurement.blinding_mask_empty",
                    "the mask names nothing: give a non-blank region name or an interval with its variable")
        if mode not in (None, "region"):
            _blinding_mode_rules(doc, bl, rep)
        if "observed" in set(doc.get("status", [])):
            rep.add("error", "$.status", "measurement.blinded_observed",
                    "a blinded spec cannot carry 'observed' results: only an authorized person unblinds, outside the "
                    "agent session; label it preliminary or unvalidated until then")
    ratio: Any = ext.get("ratio")
    if obs.get("quantity") in ("ratio", "fraction") and not isinstance(ratio, dict):
        rep.add("error", f"{x}.ratio", "measurement.ratio_block_missing",
                f"a {obs.get('quantity')} needs the ratio block (numerator, denominator, cancellations)")
    if isinstance(ratio, dict):
        if _norm_id(ratio.get("numerator", "")) == _norm_id(ratio.get("denominator", "")):
            rep.add("error", f"{x}.ratio", "measurement.ratio_self", "numerator and denominator are the same quantity")
        canc: Any = ratio.get("cancellations")
        if isinstance(canc, list) and not canc:
            rep.add("error", f"{x}.ratio.cancellations", "measurement.ratio_cancellations_empty",
                    "list each shared effect with its treatment ('independent' for one that does not cancel)")
        for i, c in enumerate(canc if isinstance(canc, list) else []):
            if isinstance(c, dict) and c.get("treatment") == "cancels" and _blank(c.get("verification")):
                rep.add("warning", f"{x}.ratio.cancellations[{i}]", "measurement.cancellation_unverified",
                        f"'{c.get('effect')}' is assumed to cancel without a verification")
    periods: Any = ext.get("period")
    for i, per in enumerate(periods if isinstance(periods, list) else [periods]):
        if isinstance(per, dict) and all(isinstance(per.get(k), str) and _ISO_DATE.match(per[k]) for k in ("start", "end")) \
                and per["end"][:10] < per["start"][:10]:
            rep.add("error", f"{x}.period", "measurement.period_reversed",
                    f"period {i}: end {per['end']} is before start {per['start']}")
    _key_checks(ext, MEASUREMENT_KEYS["extension"] | {"trigger_design_ref"}, x, rep)
    for i, era in enumerate(ext.get("eras") or []):  # M3: the era rules themselves are review rules
        _key_checks(era, MEASUREMENT_KEYS["eras"], f"{x}.eras[{i}]", rep)
    for i, cb in enumerate(ext.get("coupled_backgrounds") or []):  # M4: coupled.fixed_subtraction is a review rule
        _key_checks(cb, MEASUREMENT_KEYS["coupled_backgrounds"], f"{x}.coupled_backgrounds[{i}]", rep)
    for field in ("cross_checks", "method_validation_plan"):  # the pairs and thresholds are judged by review rules
        for i, entry in enumerate(ext.get(field) or []):
            _key_checks(entry, MEASUREMENT_KEYS[field], f"{x}.{field}[{i}]", rep)


STAT_SEMANTICS_FROM = "2.2.0"  # statistical-result semantic rules apply natively from this contract version
BAND_KEYS = ("band_1sigma", "band_2sigma")


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _observable_source(doc: dict, ext: dict, rep: Report) -> None:
    """observable_source kind ml-score names an input of artifact_type ml-artifact (PML-WP0.5, ML-K01)."""
    src: Any = ext.get("observable_source")
    if not (isinstance(src, dict) and src.get("kind") == "ml-score"):
        return
    name = src.get("ml_artifact")
    inp = _ml_input(doc, name)
    if _blank(name) or inp is None:
        rep.add("error", "$.extension.observable_source", "stats.observable_source_unlinked",
                f"the observable is an ML score of '{name}', but no input names that ml-artifact: list it in inputs "
                "(ref, artifact_type ml-artifact, sha256) so the chain can be checked")
    elif inp.get("artifact_type") != "ml-artifact":
        rep.add("error", "$.extension.observable_source", "stats.observable_source_unlinked",
                f"the input '{name}' is declared as {inp.get('artifact_type')!r}, not an ml-artifact")


def _ml_input(doc: dict, name) -> dict | None:
    """The input whose ref or artifact_id is `name` (the ML artifact an observable_source names)."""
    for inp in doc.get("inputs") or []:
        if isinstance(inp, dict) and name is not None and name in (inp.get("ref"), inp.get("artifact_id")):
            return inp
    return None


def _stat_semantics(doc: dict, ext: dict, rep: Report, strict: bool) -> None:
    """Numerical and semantic invariants of a statistical-result (audit F04, T06, T07). They apply natively to
    artifacts of contract 2.2.0 or later; an older artifact gets them only in strict mode, so its promised outcome
    is unchanged (T08). Errors: a p-value or bound outside [0, 1], a confidence level outside (0, 1), a global
    p-value below the local one, expected bands that are not [low, high] pairs ordered -2 <= -1 <= median <= +1 <= +2.
    Unresolved (valid, not usable as a final result): untyped coverage, a scan's global p-value without its
    trials_method, toy calibration without its toy count, a failed fit diagnostic under fit_status converged."""
    if not (strict or _at_least(doc.get("contract_version"), STAT_SEMANTICS_FROM)):
        return
    sig: Any = ext.get("significance") if isinstance(ext.get("significance"), dict) else {}
    for key in ("local_p", "global_p"):
        v = sig.get(key)
        if _is_num(v) and not 0.0 <= v <= 1.0:
            rep.add("error", f"$.extension.significance.{key}", "stats.p_out_of_range", f"{key} = {v} lies outside [0, 1]")
    for key in ("local_p_bound", "global_p_bound"):
        b = sig.get(key)
        if isinstance(b, dict):
            if _is_num(b.get("value")) and not 0.0 <= b["value"] <= 1.0:
                rep.add("error", f"$.extension.significance.{key}.value", "stats.p_out_of_range", f"{key} {b['value']} lies outside [0, 1]")
            if _is_num(b.get("cl")) and not 0.0 < b["cl"] < 1.0:
                rep.add("error", f"$.extension.significance.{key}.cl", "stats.cl_out_of_range", f"{key} cl {b['cl']} lies outside (0, 1)")
            if key[:-6] in sig:
                rep.add("error", f"$.extension.significance.{key}", "stats.p_value_and_bound",
                        f"give {key[:-6]} (an estimate) or {key} (a bound), not both")
    lp: Any = sig.get("local_p", (sig.get("local_p_bound") or {}).get("value") if isinstance(sig.get("local_p_bound"), dict) else None)
    gp: Any = sig.get("global_p")
    if _is_num(lp) and _is_num(gp) and gp < lp - 1e-12 and "local_p_bound" not in sig:
        rep.add("error", "$.extension.significance.global_p", "stats.global_below_local",
                f"global p {gp} is below local p {lp}: a trials correction cannot make a result more significant")
    gof: Any = ext.get("goodness_of_fit")
    if isinstance(gof, dict) and _is_num(gof.get("p_value")) and not 0.0 <= gof["p_value"] <= 1.0:
        rep.add("error", "$.extension.goodness_of_fit.p_value", "stats.p_out_of_range", f"p_value {gof['p_value']} lies outside [0, 1]")
    cov: Any = ext.get("coverage") if isinstance(ext.get("coverage"), dict) else None
    levels: list[tuple[str, Any]] = [("$.extension.cl", ext.get("cl")), ("$.extension.coverage.cl", (cov or {}).get("cl")),
                                     ("$.extension.results.cl", ext["results"].get("cl") if isinstance(ext.get("results"), dict) else None)]
    for path, v in levels:
        if _is_num(v) and not 0.0 < v < 1.0:
            rep.add("error", path, "stats.cl_out_of_range", f"confidence level {v} lies outside (0, 1)")
    if cov is not None and _is_num(cov.get("coverage")) and not 0.0 <= cov["coverage"] <= 1.0:
        rep.add("error", "$.extension.coverage.coverage", "stats.p_out_of_range", f"coverage {cov['coverage']} lies outside [0, 1]")
    exp: Any = ext.get("expected")
    if isinstance(exp, dict):
        _check_bands(exp, rep)
    if ext.get("paradigm") == "frequentist" and cov is not None and cov and "check" not in cov:
        rep.add("unresolved", "$.extension.coverage", "stats.coverage_untyped",
                "coverage has no check: state toys (with n_toys and the result), exact-construction, analytic or "
                "not-checked; a free-text method or note alone is not coverage evidence")
    if cov is not None and cov.get("check") == "toys" and not (_is_num(cov.get("n_toys")) and cov["n_toys"] > 0):
        rep.add("unresolved", "$.extension.coverage.n_toys", "stats.coverage_without_toys", "toy coverage needs its toy count")
    if cov is not None and cov.get("check") == "toys" and not (_is_num(cov.get("coverage")) or cov.get("points")):
        rep.add("unresolved", "$.extension.coverage.coverage", "stats.coverage_value_missing",
                "toy coverage needs the measured coverage (coverage, or points with their values)")
    if cov is not None and cov.get("check") in ("analytic", "exact-construction") and not cov.get("method"):
        rep.add("unresolved", "$.extension.coverage.method", "stats.coverage_justification_missing",
                f"coverage check '{cov.get('check')}' needs its justification in method")
    if sig.get("trials_method") == "toys" and ("global_p" in sig or "global_p_bound" in sig) and not _is_num(sig.get("global_n_toys")):
        rep.add("unresolved", "$.extension.significance.global_n_toys", "stats.global_toys_missing",
                "a toy-calibrated global p-value needs its toy count (global_n_toys)")
    gb: Any = sig.get("global_p_bound")
    if isinstance(gb, dict) and gb.get("kind") == "upper" and _is_num(gb.get("value")) and _is_num(sig.get("local_p")) \
            and gb["value"] < sig["local_p"] - 1e-12:
        rep.add("error", "$.extension.significance.global_p_bound", "stats.global_below_local",
                f"global p upper bound {gb['value']} is below local p {sig['local_p']}")
    if isinstance(sig.get("scan"), dict) and ("global_p" in sig or "global_p_bound" in sig) and not sig.get("trials_method"):
        rep.add("unresolved", "$.extension.significance.trials_method", "stats.trials_method_missing",
                "a global p-value without its trials_method is not an established global significance")
    if ext.get("paradigm") == "bayesian":
        _bayesian_rules(ext, rep, strict or _at_least(doc.get("contract_version"), STAT_HARDENING_FROM))
    lik: Any = ext.get("likelihood")
    if isinstance(lik, dict) and isinstance(lik.get("model_card"), dict):
        _model_card_rules(lik["model_card"], ext.get("paradigm"), rep)
        check_model_spec(lik["model_card"], ext.get("paradigm"), rep, contract_version=doc.get("contract_version") or "0.0.0",
                         required_capabilities=doc.get("required_capabilities"), ext=ext)
    if _at_least(doc.get("contract_version"), STAT_SEMANTICS_FROM) and \
            "stats:result-semantics" not in (doc.get("required_capabilities") or []):
        rep.add("warning", "$.required_capabilities", "stats.capability_not_declared",
                "a 2.2 statistical-result should require stats:result-semantics, so a 2.1 reader refuses it instead of "
                "reading it under the older rules")
    fd: Any = ext.get("fit_diagnostics")
    if isinstance(fd, dict) and fd.get("status") == "failed" and ext.get("fit_status") in ("converged", "converged-with-warnings"):
        rep.add("error", "$.extension.fit_status", "stats.fit_status_mismatch",
                "fit_diagnostics.status is failed but fit_status says converged")
    if strict or _at_least(doc.get("contract_version"), STAT_HARDENING_FROM):
        _stat_hardening(ext, rep)


STAT_HARDENING_FROM = "2.6.0"  # hep-statistics hardening rules (STH-T1) apply natively from this contract version
IDENTIFIED_FROM = "3.31.0"     # the identified result field (hep-statistics R7a) is typed and checked from this version


def _identifiability_rules(ext: dict, rep: Report) -> None:
    """identified: false is a valid result (the profile scan over the declared range is the result, no point
    estimate) but only with its method: without identifiability.method it is unresolved (stats.identifiability_untyped).
    A fit_diagnostics.status ok beside identified: false is not a contradiction (the scan converged); a point estimate
    or its Hessian error in results for a parameter of interest or of identifiability.parameters is
    (stats.unidentified_point_estimate, unresolved)."""
    if ext.get("identified") is False:
        ident: Any = ext.get("identifiability")
        if not (isinstance(ident, dict) and ident.get("method")):
            rep.add("unresolved", "$.extension.identifiability", "stats.identifiability_untyped",
                    "identified: false needs identifiability.method (profile-scan or prior-width): how the "
                    "parameters of interest were found not identified")
        results = ext.get("results")
        names = {p for p in ext.get("parameters_of_interest") or [] if isinstance(p, str)}
        if isinstance(ident, dict) and isinstance(ident.get("parameters"), list):
            names |= {p for p in ident["parameters"] if isinstance(p, str)}
        if isinstance(results, dict) and names:
            lower = {n.lower() for n in names}
            point = sorted(k for k, v in results.items() if isinstance(v, (int, float)) and not isinstance(v, bool)
                           and _point_estimate_bases(k) & lower)
            if point:
                rep.add("unresolved", "$.extension.results", "stats.unidentified_point_estimate",
                        f"identified: false but results carry a point estimate or its error ({', '.join(point)}): an "
                        "unidentified parameter has no point estimate; report the scan (identifiability) instead")
LEDGER_FROM = "3.32.0"         # the assumption ledger (hep-statistics R6b) is typed and checked from this version


def _ledger_rules(ext: dict, rep: Report) -> None:
    """Semantic rules of the assumption ledger (errors): R6a-design 5.2."""
    items = ext.get("assumption_ledger")
    if not isinstance(items, list):
        return
    seen: set = set()
    for k, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        where = f"$.extension.assumption_ledger[{k}]"
        key = (it.get("source"), it.get("name"))
        if key in seen:
            rep.add("error", where, "stats.ledger_duplicate", f"ledger item {key[1]!r} of {key[0]!r} repeats")
        seen.add(key)
        res, act = it.get("result"), it.get("action")
        if act == "declared" and (res != "not-checked" or not it.get("justification")):
            rep.add("error", where, "stats.ledger_declared", "action declared needs result not-checked and a justification")
        if act == "method-switched" and (res not in ("fail", "inconclusive") or not it.get("method_switched_to")):
            rep.add("error", where, "stats.ledger_switch", "action method-switched needs method_switched_to and result "
                    "fail or inconclusive")
        if act == "calibrated" and (res not in ("fail", "inconclusive") or not isinstance(it.get("calibration"), dict)):
            rep.add("error", where, "stats.ledger_calibrated", "action calibrated needs calibration and result fail or "
                    "inconclusive")
        if act == "warned" and res not in ("fail", "inconclusive"):
            rep.add("error", where, "stats.ledger_warned", "action warned needs result fail or inconclusive")
        ov = it.get("override")
        if isinstance(ov, dict) and ((ov.get("kind") == "threshold" and not ("default" in ov and "value" in ov))
                                     or (ov.get("kind") == "assumption" and "holds" not in ov)):
            rep.add("error", f"{where}.override", "stats.ledger_override", "a threshold override needs default and "
                    "value; an assumption override needs holds")
        if it.get("optional") is True and (it.get("source") != "model-spec" or res != "not-checked"):
            rep.add("error", where, "stats.ledger_optional", "optional: true only with source model-spec and result "
                    "not-checked")


COVERAGE_MIN_TOYS = 200        # below this a toy coverage claim is unresolved (binomial sigma <= 0.035 at any level)
COVERAGE_TOLERANCE = 0.01      # undercoverage fails when the Clopper-Pearson upper end is below nominal - 0.01
COVERAGE_INTERVAL_CL = 0.6827  # the central Clopper-Pearson interval the gate computes from the toy counts
COVERAGE_INTERVAL_MAX_CL = 0.9973  # a recorded interval wider than this exact interval does not describe the counts
# Decorations of a results key that names a point estimate or its error (mu, mu_hat, best_fit_mu, mu_err, ...): a key
# that is a parameter of interest or of identifiability.parameters once they are removed is refused beside
# identified: false.
POINT_ESTIMATE_KEY = re.compile(r"^(best_?fit_|hat_)|_(hat|err|error|uncertainty|sigma)$", re.I)
# hep-statistics R7b: decorations are removed one at a time, in any order and stacked (mu_hat_err), case-insensitively
# (MU_HAT), with the prefix forms of an error (sigma_mu, err_mu, error_mu, unc_mu) as well; every stage is a candidate.
POINT_ESTIMATE_PREFIX = re.compile(r"^(best_?fit_|hat_|sigma_|err_|error_|unc_|uncertainty_)", re.I)
POINT_ESTIMATE_SUFFIX = re.compile(r"_(hat|err|error|uncertainty|unc|sigma)$", re.I)


def _point_estimate_bases(key: str) -> set:
    """The key, lower-cased, and every name left by removing its point-estimate or error decorations one at a time."""
    out, todo = set(), [key.lower()]
    while todo:
        k = todo.pop()
        if k in out or not k:
            continue
        out.add(k)
        todo += [POINT_ESTIMATE_PREFIX.sub("", k, count=1), POINT_ESTIMATE_SUFFIX.sub("", k, count=1)]
    return out
Z_P_TOLERANCE = 0.01           # |z - Phi^-1(1 - p)| allowed between a reported z and its p (one-sided)
SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
# Probability-like results keys: exact names, and prefixes (a key that names a limit, bound or band is not one).
PROB_RESULT_KEYS = frozenset({"p0", "p_value", "pvalue", "cls", "clb", "clsb", "cl_s", "cl_b", "cl_sb"})
PROB_RESULT_PREFIXES = ("cls_", "clb_", "clsb_", "p_", "p0_")
NOT_PROB = re.compile(r"(limit|upper|lower|bound|band|_ul\b|^ul_|interval)", re.I)
# Results keys that name an observed upper limit (S95_observed, mu_95, upper_limit, limit_obs, ...).
LIMIT_KEY = re.compile(r"(limit|upper[_ ]?bound|^(s|mu|r|n|sigma|xs)_?\d{2}(_|$)|^ul(_|$)|_ul$)", re.I)
# Test-statistic families recognized in the free-text test_statistic (first match wins; unrecognized text is not
# judged), and the families each construction admits. A construction absent here admits any declared ordering.
STATISTIC_FAMILIES = (("q0", re.compile(r"\bq_?\{?0\}?(?![\d.])|discovery", re.I)),
                      ("q-tilde", re.compile(r"q[-_ ]?tilde|q̃|\\tilde\{?q|qtilde", re.I)),
                      ("q_mu", re.compile(r"\bq_?\{?mu\}?\b|q\(\s*mu\s*\)|q_?μ", re.I)),
                      ("lep", re.compile(r"\blep\b|q_lep|-2\s*ln\s*q\b", re.I)),
                      ("lr", re.compile(r"likelihood[- ]ratio|\blambda\b|\bt_?mu\b|t[-_ ]?tilde|\blr\b|ordering", re.I)),
                      ("chi2", re.compile(r"chi2|chi\^2|chi-squared?|chi squared|χ²", re.I)))
CONSTRUCTION_STATISTICS = {
    "feldman-cousins": frozenset({"lr", "chi2"}),  # the unified ordering is the two-sided likelihood ratio
    "cls": frozenset({"q_mu", "q-tilde", "lep", "lr", "chi2"}),  # a limit statistic, never the discovery q0
    "asymptotic": frozenset({"q0", "q_mu", "q-tilde", "lr", "chi2"}),
    "profile-likelihood-wilks": frozenset({"q0", "q_mu", "q-tilde", "lr", "chi2"}),
}
NO_CLS_RESULTS = frozenset({"neyman", "feldman-cousins"})  # constructions that do not produce CLs/CLb values
TOY_CONSTRUCTIONS = frozenset({"toy-calibrated-profile"})


def statistic_family(text) -> str | None:
    """Family of a free-text test statistic (q0, q-tilde, q_mu, lep, lr, chi2), or None when not recognized."""
    for name, rx in STATISTIC_FAMILIES:
        if isinstance(text, str) and rx.search(text):
            return name
    return None


def _prob_key(key: str) -> bool:
    k = key.lower()
    return (k in PROB_RESULT_KEYS or k.startswith(PROB_RESULT_PREFIXES)) and not NOT_PROB.search(k)


def _z_of_p(p: float, two_sided: bool) -> float:
    from statistics import NormalDist
    return -NormalDist().inv_cdf(p / 2.0 if two_sided else p)


def _toy_based(ext: dict) -> list[str]:
    """Parts of a statistical-result that rest on toys (each needs a recorded seed)."""
    parts = []
    if ext.get("construction") in TOY_CONSTRUCTIONS:
        parts.append(f"construction {ext['construction']}")
    cov: Any = ext.get("coverage")
    if isinstance(cov, dict) and cov.get("check") == "toys":
        parts.append("toy coverage")
    gof: Any = ext.get("goodness_of_fit")
    if isinstance(gof, dict) and gof.get("calibration") == "toys":
        parts.append("toy goodness of fit")
    sig: Any = ext.get("significance")
    if isinstance(sig, dict) and (sig.get("trials_method") == "toys" or sig.get("method") == "toys"):
        parts.append("toy-calibrated significance")
    return parts


def _stat_hardening(ext: dict, rep: Report) -> None:
    """Statistical-result rules of contracts 2.6.0 (hep-statistics hardening STH-T1.1). Native for artifacts of
    contract 2.6.0 or later; an older artifact gets them only in strict mode (and so at the publication gate), so its
    default outcome is unchanged.
    Errors: coverage.cl different from results.cl or extension.cl (stats.coverage_cl_mismatch); a recorded coverage
    interval that is not inside the 99.73% Clopper-Pearson interval of round(coverage x n_toys) of n_toys or does not
    contain the coverage (stats.coverage_interval_inconsistent); a local, global or goodness-of-fit p-value of exactly 0
    (stats.p_zero_without_bound: give the *_p_bound the toys support); a probability-like results value (keys
    PROB_RESULT_KEYS, prefixes PROB_RESULT_PREFIXES) outside [0, 1] (stats.p_out_of_range); a z that disagrees with its
    p by more than Z_P_TOLERANCE under the one-sided convention Phi^-1(1 - p) (significance.convention 'two-sided' uses
    p/2) (stats.z_p_inconsistent); global_z above local_z (stats.global_z_above_local); a recognized test statistic a
    construction does not admit (CONSTRUCTION_STATISTICS), or CLs/CLb results from a Neyman or Feldman-Cousins
    construction (stats.construction_statistic_mismatch); likelihood.model_sha256 that is not 64 hex digits
    (stats.model_sha256_malformed).
    Unresolved: toy coverage with fewer than COVERAGE_MIN_TOYS toys (stats.coverage_toys_too_few); an observed limit
    (construction cls, or a results key matching LIMIT_KEY) without expected.median and both bands
    (stats.expected_bands_missing); global_z without global_p or global_p_bound (stats.global_z_without_p); a toy-based
    construction, coverage, goodness of fit or significance without extension.seeds or coverage.seed
    (stats.seed_missing); toy goodness of fit without n_toys (stats.gof_toys_missing)."""
    results: Any = ext.get("results") if isinstance(ext.get("results"), dict) else {}
    cov: Any = ext.get("coverage") if isinstance(ext.get("coverage"), dict) else None
    if cov is not None and _is_num(cov.get("cl")):
        for path, other in (("$.extension.results.cl", results.get("cl")), ("$.extension.cl", ext.get("cl"))):
            if _is_num(other) and abs(other - cov["cl"]) > 1e-9:
                rep.add("error", "$.extension.coverage.cl", "stats.coverage_cl_mismatch",
                        f"coverage was checked at cl {cov['cl']} but {path[2:]} is {other}: the coverage claim is about another interval")
    if cov is not None and cov.get("check") == "toys":
        n, value = cov.get("n_toys"), cov.get("coverage")
        if _is_num(n) and 0 < n < COVERAGE_MIN_TOYS:
            rep.add("unresolved", "$.extension.coverage.n_toys", "stats.coverage_toys_too_few",
                    f"{n} toys cannot establish coverage: use at least {COVERAGE_MIN_TOYS} (binomial sigma <= 0.035)")
        interval: Any = cov.get("interval")
        if isinstance(n, int) and not isinstance(n, bool) and n > 0 and _is_num(value) and 0.0 <= value <= 1.0 \
                and isinstance(interval, list) and len(interval) == 2 and all(_is_num(x) for x in interval):
            from core.stats.tail_estimation import clopper_pearson
            lo, hi = clopper_pearson(round(value * n), n, COVERAGE_INTERVAL_MAX_CL)
            if interval[0] < lo - 1e-9 or interval[1] > hi + 1e-9 or not interval[0] - 1e-12 <= value <= interval[1] + 1e-12:
                rep.add("error", "$.extension.coverage.interval", "stats.coverage_interval_inconsistent",
                        f"interval {interval} does not describe {round(value * n)} of {n} toys (exact "
                        f"{COVERAGE_INTERVAL_MAX_CL} interval [{lo:.4g}, {hi:.4g}]): a wide interval cannot hide undercoverage")
    sig: Any = ext.get("significance") if isinstance(ext.get("significance"), dict) else {}
    gof: Any = ext.get("goodness_of_fit") if isinstance(ext.get("goodness_of_fit"), dict) else {}
    for path, v in (("significance.local_p", sig.get("local_p")), ("significance.global_p", sig.get("global_p")),
                    ("goodness_of_fit.p_value", gof.get("p_value"))):
        if _is_num(v) and v == 0:
            rep.add("error", f"$.extension.{path}", "stats.p_zero_without_bound",
                    f"{path} = 0 is not an estimate: toys with no exceedance only bound it (record the bound "
                    "{kind, value, cl, convention}, for example from core/stats/tail_estimation.py)")
    for key, v in results.items():
        if not (isinstance(key, str) and _prob_key(key)):
            continue
        vals = v if isinstance(v, list) else [v]
        bad = [x for x in vals if _is_num(x) and not 0.0 <= x <= 1.0]
        if bad:
            rep.add("error", f"$.extension.results.{key}", "stats.p_out_of_range",
                    f"results.{key} = {bad[0]} is a probability outside [0, 1]")
    two_sided = sig.get("convention") == "two-sided"
    for zk, pk in (("local_z", "local_p"), ("global_z", "global_p")):
        z, p = sig.get(zk), sig.get(pk)
        if _is_num(z) and _is_num(p) and 0.0 < p < 1.0 and abs(z - _z_of_p(p, two_sided)) > Z_P_TOLERANCE:
            rep.add("error", f"$.extension.significance.{zk}", "stats.z_p_inconsistent",
                    f"{zk} = {z} but {pk} = {p} gives z = {_z_of_p(p, two_sided):.4g} "
                    f"({'two' if two_sided else 'one'}-sided): one of them is wrong")
    if _is_num(sig.get("global_z")) and _is_num(sig.get("local_z")) and sig["global_z"] > sig["local_z"] + 1e-9:
        rep.add("error", "$.extension.significance.global_z", "stats.global_z_above_local",
                f"global_z {sig['global_z']} exceeds local_z {sig['local_z']}: a trials correction cannot raise a significance")
    if "global_z" in sig and "global_p" not in sig and "global_p_bound" not in sig:
        rep.add("unresolved", "$.extension.significance.global_p", "stats.global_z_without_p",
                "global_z is reported without global_p (or its bound): the global significance is not established")
    cons, fam = ext.get("construction"), statistic_family(ext.get("test_statistic"))
    allowed = CONSTRUCTION_STATISTICS.get(cons) if isinstance(cons, str) else None
    if allowed is not None and fam is not None and fam not in allowed:
        rep.add("error", "$.extension.test_statistic", "stats.construction_statistic_mismatch",
                f"construction {cons} does not use a {fam} test statistic (admits {', '.join(sorted(allowed))})")
    if cons in NO_CLS_RESULTS:
        cls_keys = [k for k in results if isinstance(k, str) and k.lower().startswith(("cls", "clb"))]
        if cls_keys:
            rep.add("error", "$.extension.construction", "stats.construction_statistic_mismatch",
                    f"construction {cons} does not produce CLs/CLb values, but results carry {', '.join(cls_keys)}")
    if ext.get("paradigm") == "frequentist" and (cons == "cls" or any(isinstance(k, str) and LIMIT_KEY.search(k) for k in results)):
        exp: Any = ext.get("expected") if isinstance(ext.get("expected"), dict) else {}
        missing = [k for k in ("median",) + BAND_KEYS if k not in exp]
        if missing:
            rep.add("unresolved", "$.extension.expected", "stats.expected_bands_missing",
                    f"an observed limit needs its expected median and both bands for comparison (missing {', '.join(missing)})")
        if _blank(cons):
            # hep-statistics invariant STAT-02: an approximation is named (asymptotic, Wilks, exact Poisson, toys)
            rep.add("warning", "$.extension.construction", "stats.construction_missing",
                    "a frequentist limit names its construction (asymptotic, profile-likelihood-wilks, neyman, cls, "
                    "toy-calibrated-profile, ...): an approximation that is not named cannot be validated")
    toys = _toy_based(ext)
    seeds: Any = ext.get("seeds")
    if toys and not (isinstance(seeds, dict) and seeds) and not (cov is not None and "seed" in cov):
        rep.add("unresolved", "$.extension.seeds", "stats.seed_missing",
                f"{', '.join(toys)} without a recorded seed (extension.seeds or coverage.seed): the toys cannot be reproduced")
    if gof.get("calibration") == "toys" and not _is_num(gof.get("n_toys")):
        rep.add("unresolved", "$.extension.goodness_of_fit.n_toys", "stats.gof_toys_missing",
                "a toy-calibrated goodness-of-fit p-value needs its toy count (n_toys)")
    lik: Any = ext.get("likelihood") if isinstance(ext.get("likelihood"), dict) else {}
    sha = lik.get("model_sha256")
    if sha is not None and not (isinstance(sha, str) and SHA256.match(sha)):
        rep.add("error", "$.extension.likelihood.model_sha256", "stats.model_sha256_malformed",
                f"model_sha256 {sha!r} is not a SHA-256 digest (64 hexadecimal digits)")


GRADIENT_SAMPLERS = re.compile(r"\b(nuts|hmc|hamiltonian)\b", re.I)
SAMPLER_METADATA = ("warmup", "chains", "draws", "divergences", "e_bfmi_min", "max_treedepth_hits")
IMPROPER_FORMS = re.compile(r"^\s*(flat|improper|uniform\s*\(\s*-?inf|uniform\[\s*-?inf)", re.I)
E_BFMI_MIN = 0.3  # Stan's warning threshold
# contracts 2.6.0 (STH-T1.2): samplers that are gradient-based by default, an infinite bound on either side of a
# uniform form, a propriety argument with a reference, a prior on every parameter of interest, an ESS floor.
GRADIENT_SAMPLERS_2_6 = re.compile(r"\b(nuts|hmc|hamiltonian|stan|cmdstan|pystan|pymc3?|numpyro|blackjax)\b", re.I)
IMPROPER_FORMS_2_6 = re.compile(r"^\s*(flat|improper)|uniform\s*[(\[][^,\])]*\binf\b|uniform\s*[(\[][^,]*,[^\])]*\binf\b", re.I)
ESS_PER_CHAIN = 100  # bulk and tail ESS floor per chain (bayes_diagnostics.py --min-ess-per-chain), order question Q2
ESS_FLOOR_NO_CHAINS = 400  # total floor when the chain count is not recorded (four chains' worth)


def _poi_names(poi: str) -> set[str]:
    """Names a prior may use for a parameter of interest: the full string and its leading identifier
    ('S (signal events in SRB)' -> 'S')."""
    out = {poi.strip()}
    m = re.match(r"\s*([^\s(\[]+)", poi)
    if m:
        out.add(m.group(1))
    return out


def _ess_values(v) -> list[float]:
    if _is_num(v):
        return [float(v)]
    if isinstance(v, dict):
        return [float(x) for x in v.values() if _is_num(x)]
    return []


def _bayesian_hardening(ext: dict, rep: Report) -> None:
    """Bayesian rules of contracts 2.6.0 (STH-T1.2). Unresolved: an improper prior (IMPROPER_FORMS_2_6: flat,
    improper, or an infinite bound on either side of a uniform form) whose propriety is a bare 'yes'/true instead of
    {argument or derivation, ref} (stats.propriety_unsupported); a parameter of interest without a prior, matched by the
    full name or its leading identifier (stats.poi_prior_missing); a bulk or tail ESS below ESS_PER_CHAIN x
    sampler.chains, or below ESS_FLOOR_NO_CHAINS when the chain count is not recorded (stats.ess_too_low), and the
    missing chain count itself (stats.chains_missing)."""
    priors = [pr for pr in ext.get("priors", []) or [] if isinstance(pr, dict)]
    for i, pr in enumerate(priors):
        prop = pr.get("propriety")
        if not IMPROPER_FORMS_2_6.search(str(pr.get("form", ""))) or not prop:
            continue
        supported = isinstance(prop, dict) and not (_blank(prop.get("argument")) and _blank(prop.get("derivation"))) \
            and not _blank(prop.get("ref"))
        if not supported:
            rep.add("unresolved", f"$.extension.priors[{i}].propriety", "stats.propriety_unsupported",
                    f"prior '{pr.get('form')}' on {pr.get('parameter')} is improper and propriety {prop!r} is a claim, not "
                    "an argument: give {argument (or derivation), ref} showing the posterior is proper")
    names = {pr["parameter"] for pr in priors if isinstance(pr.get("parameter"), str)}
    for poi in ext.get("parameters_of_interest", []) or []:
        if isinstance(poi, str) and not (_poi_names(poi) & names):
            rep.add("unresolved", "$.extension.priors", "stats.poi_prior_missing",
                    f"parameter of interest '{poi}' has no prior (priors[].parameter must name it or its leading identifier)")
    smp: Any = ext.get("sampler") if isinstance(ext.get("sampler"), dict) else {}
    conv: Any = ext.get("convergence") if isinstance(ext.get("convergence"), dict) else {}
    chains: Any = smp.get("chains")
    has_chains = _is_num(chains) and chains >= 1
    floor = ESS_PER_CHAIN * chains if has_chains else ESS_FLOOR_NO_CHAINS
    ess_keys = [k for k in ("ess_bulk", "ess_tail", "ess") if k in conv]
    if ess_keys and not has_chains:
        rep.add("unresolved", "$.extension.sampler.chains", "stats.chains_missing",
                f"the chain count is not recorded: the ESS floor is {ESS_PER_CHAIN} per chain ({ESS_FLOOR_NO_CHAINS} total assumed)")
    for k in ess_keys:
        low = [x for x in _ess_values(conv[k]) if x < floor]
        if low:
            rep.add("unresolved", f"$.extension.convergence.{k}", "stats.ess_too_low",
                    f"{k} {min(low):g} is below the floor {floor:g} ({ESS_PER_CHAIN} per chain): the posterior summaries are not established")


def _bayesian_rules(ext: dict, rep: Report, hardening: bool = False) -> None:
    """Bayesian results (audit T25): gradient-based samplers carry their warmup, chains, draws, divergences, E-BFMI and
    tree-depth saturations; divergences or a low E-BFMI under fit_status converged are errors; an improper prior is
    unresolved until the posterior's propriety is shown; SBC is calibration over the prior predictive, so it is not
    reported as frequentist coverage. With hardening (contract 2.6.0 or strict) the sampler and improper-form patterns
    are the 2.6.0 ones and _bayesian_hardening applies."""
    smp: Any = ext.get("sampler")
    conv = ext.get("fit_status") == "converged"
    samplers = GRADIENT_SAMPLERS_2_6 if hardening else GRADIENT_SAMPLERS
    improper = IMPROPER_FORMS_2_6 if hardening else IMPROPER_FORMS
    if isinstance(smp, dict) and samplers.search(str(smp.get("name", "")) + " " + str(smp.get("algorithm", ""))):
        missing = [k for k in SAMPLER_METADATA if k not in smp]
        if missing:
            rep.add("unresolved", "$.extension.sampler", "stats.sampler_metadata_missing",
                    f"a gradient-based sampler needs {', '.join(missing)}")
        dv: Any = smp.get("divergences")
        if _is_num(dv) and dv > 0 and conv:
            rep.add("error", "$.extension.fit_status", "stats.divergences_unreported",
                    f"{dv} divergent transitions but fit_status converged: use converged-with-warnings or failed")
        eb: Any = smp.get("e_bfmi_min")
        if _is_num(eb) and eb < E_BFMI_MIN and conv:
            rep.add("error", "$.extension.fit_status", "stats.low_e_bfmi",
                    f"E-BFMI {eb} below {E_BFMI_MIN} but fit_status converged")
    for i, pr in enumerate(ext.get("priors", []) or []):
        if isinstance(pr, dict) and improper.search(str(pr.get("form", ""))) and not pr.get("propriety"):
            rep.add("unresolved", f"$.extension.priors[{i}]", "stats.improper_prior",
                    f"prior '{pr.get('form')}' on {pr.get('parameter')} is improper: state why the posterior is proper "
                    "(priors[].propriety) or use a proper prior")
    if "coverage" in ext:
        rep.add("error", "$.extension.coverage", "stats.paradigm_mislabeled",
                "a Bayesian result reports calibration (for example SBC) under checks, not frequentist coverage")
    if hardening:
        _bayesian_hardening(ext, rep)


def check_model_card(card: dict, paradigm: str | None, rep: Report, path: str = "$.extension.likelihood.model_card") -> None:
    """Semantic rules of a statistical model card (contracts/schemas/statistical_model.json), audit T15."""
    seen: dict[str, str] = {}
    for i, c in enumerate(card.get("constraints", [])):
        aux, par = c.get("aux_id"), c.get("parameter")
        if aux in seen and seen[aux] != par:
            rep.add("error", f"{path}.constraints[{i}]", "stats.duplicate_auxiliary",
                    f"auxiliary measurement '{aux}' constrains both '{seen[aux]}' and '{par}': one measurement enters the "
                    "likelihood once; share one parameter between the samples or channels it affects")
        elif aux in seen:
            rep.add("error", f"{path}.constraints[{i}]", "stats.duplicate_auxiliary",
                    f"auxiliary measurement '{aux}' appears twice for '{par}': it would be counted twice")
        seen.setdefault(aux, par)
        if paradigm == "frequentist" and c.get("kind") == "prior":
            rep.add("error", f"{path}.constraints[{i}]", "stats.prior_in_frequentist_model",
                    f"'{par}' has a prior in a frequentist model; a constraint must come from an auxiliary measurement")
    channels = {ch.get("name") for ch in card.get("channels", [])}
    params = {c.get("parameter") for c in card.get("constraints", [])}
    for i, smp in enumerate(card.get("samples", [])):
        if smp.get("channel") not in channels:
            rep.add("error", f"{path}.samples[{i}].channel", "stats.model_unknown_channel", f"channel '{smp.get('channel')}' is not defined")
        for m in smp.get("modifiers", []):
            if m.get("type") == "constrained-normalization" and m.get("parameter") not in params:
                rep.add("error", f"{path}.samples[{i}]", "stats.model_unconstrained_parameter",
                        f"constrained parameter '{m.get('parameter')}' has no constraint term")
            if m.get("type") == "poi" and m.get("parameter") != card.get("poi"):
                rep.add("error", f"{path}.samples[{i}]", "stats.model_poi_mismatch", f"'{m.get('parameter')}' is not the poi")
    roles = {ch.get("name"): ch.get("role") for ch in card.get("channels", [])}
    cr_signal = any(roles.get(s.get("channel")) == "control-region" and any(m.get("type") == "poi" for m in s.get("modifiers", []))
                    for s in card.get("samples", []))
    if card.get("signal_contamination") == "modeled" and not cr_signal:
        rep.add("error", f"{path}.signal_contamination", "stats.contamination_not_in_model",
                "signal_contamination says modeled but no control-region sample carries the poi")
    if card.get("signal_contamination") == "not-modeled":
        rep.add("unresolved", f"{path}.signal_contamination", "stats.contamination_not_modeled",
                "signal in the control regions is not modeled: show it is negligible (an injection test) or model it")


_model_card_rules = check_model_card


# model-spec/1 (hep-statistics R1b): the next version of statistical_model.json. The schema has no top-level required:
# the form is chosen here by "schema" (an anyOf would be a shape error and silence every semantic rule), and missing
# fields keep the code, path and message the schema walker gave them before 3.33.0.
MODEL_SPEC_FROM = "3.33.0"     # the spec form and the executable fields of the model card apply from this version
MODEL_SPEC = "model-spec/1"
MODEL_CARD_REQUIRED = ("poi", "channels", "samples", "constraints", "ensemble")
MODEL_SPEC_FIELDS = ("schema", "mode", "parameters", "nll", "generator", "properties", "metadata")


def _model_spec_form(card: dict, contract_version=None) -> bool:
    """Whether the spec form applies: "schema": "model-spec/1", in a standalone document or an artifact of 3.33.0+."""
    return card.get("schema") == MODEL_SPEC and (contract_version is None or _at_least(contract_version, MODEL_SPEC_FROM))


def check_model_form(card: dict, rep: Report, path: str = "$.extension.likelihood.model_card", contract_version=None) -> None:
    """Required fields of each form (R1a D2), reported as schema.required at <path>.<field> as before 3.33.0. Card form
    (no schema key, or an artifact older than 3.33.0): poi, channels, samples, constraints, ensemble. Spec form:
    parameters and nll; ensemble when generator.provides is true; poi and channels when samples is present."""
    if not isinstance(card, dict):
        return
    if _model_spec_form(card, contract_version):
        gen = card.get("generator")
        need = ["parameters", "nll"] + (["ensemble"] if isinstance(gen, dict) and gen.get("provides") is True else [])
        need += ["poi", "channels"] if "samples" in card else []
    else:
        need = list(MODEL_CARD_REQUIRED)
    for key in need:
        if key not in card:
            rep.add("error", f"{path}.{key}", "schema.required", f"missing required field '{key}'")


def _model_spec_used(card: dict) -> bool:
    return any(k in card for k in MODEL_SPEC_FIELDS) or any(
        isinstance(c, dict) and c.get("form") == "user-supplied" for c in card.get("constraints") or [])


def check_model_spec(card: dict, paradigm: str | None, rep: Report, path: str = "$.extension.likelihood.model_card",
                     contract_version=None, required_capabilities=None, ext: dict | None = None) -> None:
    """Semantic rules of the model-spec fields (R1a section 5), after the unchanged check_model_card. contract_version
    None means a standalone document (tool input): every rule applies. In an artifact older than 3.33.0 the new
    fields are an error (stats.model_spec_version, also in strict mode); from 3.33.0 they should be announced with
    the capability stats:model-spec."""
    del paradigm
    if not isinstance(card, dict) or not _model_spec_used(card):
        return
    if contract_version is not None and not _at_least(contract_version, MODEL_SPEC_FROM):
        rep.add("error", path, "stats.model_spec_version",
                f"the model card uses model-spec fields ({', '.join(k for k in MODEL_SPEC_FIELDS if k in card) or 'a user-supplied constraint'}), "
                f"which need contract_version >= {MODEL_SPEC_FROM}; a reader of an older contract would ignore them")
        return
    if contract_version is not None and "stats:model-spec" not in (required_capabilities or []):
        rep.add("warning", "$.required_capabilities", "stats.model_spec_capability_not_declared",
                "a model card with model-spec fields should require stats:model-spec, so an older reader refuses the "
                "artifact instead of ignoring the fields")
    params: list[Any] = [p for p in card.get("parameters") or [] if isinstance(p, dict)]
    by_name: dict = {}
    for i, p in enumerate(params):
        if p.get("name") in by_name:
            rep.add("error", f"{path}.parameters[{i}].name", "stats.model_parameter_duplicate",
                    f"parameter '{p.get('name')}' is listed twice")
        by_name.setdefault(p.get("name"), p)
        lo, hi, init = p.get("lower"), p.get("upper"), p.get("init")
        if _is_num(lo) and _is_num(hi) and lo >= hi:
            rep.add("error", f"{path}.parameters[{i}]", "stats.model_parameter_bounds",
                    f"'{p.get('name')}': lower {lo} is not below upper {hi}")
        elif _is_num(init) and ((_is_num(lo) and init < lo) or (_is_num(hi) and init > hi)):
            rep.add("error", f"{path}.parameters[{i}].init", "stats.model_parameter_bounds",
                    f"'{p.get('name')}': init {init} lies outside [{lo}, {hi}]")
    cons = [c for c in card.get("constraints") or [] if isinstance(c, dict)]
    aux = {c.get("aux_id"): c for c in cons}
    for i, p in enumerate(params):
        cid = p.get("constraint")
        if cid is None:
            continue
        if p.get("role") == "fixed":
            rep.add("error", f"{path}.parameters[{i}].constraint", "stats.model_fixed_constrained",
                    f"'{p.get('name')}' is fixed and cannot carry a constraint")
        if cid not in aux:
            rep.add("error", f"{path}.parameters[{i}].constraint", "stats.model_constraint_unknown",
                    f"constraint '{cid}' of '{p.get('name')}' is not an aux_id of constraints")
        elif aux[cid].get("parameter") != p.get("name"):
            rep.add("error", f"{path}.parameters[{i}].constraint", "stats.model_constraint_parameter_mismatch",
                    f"constraint '{cid}' constrains '{aux[cid].get('parameter')}', not '{p.get('name')}'")
    if params:
        refs = [(f"{path}.samples[{i}]", m.get("parameter")) for i, smp in enumerate(card.get("samples") or [])
                if isinstance(smp, dict) for m in smp.get("modifiers") or [] if isinstance(m, dict)]
        refs += [(f"{path}.constraints[{i}]", c.get("parameter")) for i, c in enumerate(cons)]
        props: Any = card.get("properties") if isinstance(card.get("properties"), dict) else {}
        for key in ("symmetries", "degenerate_directions"):
            for i, d in enumerate(props.get(key) or []):
                if isinstance(d, dict):
                    refs += [(f"{path}.properties.{key}[{i}]", q) for q in d.get("parameters") or []]
        refs += [(f"{path}.properties.boundary_parameters[{i}]", q) for i, q in enumerate(props.get("boundary_parameters") or [])]
        for where, q in refs:
            if q not in by_name:
                rep.add("error", where, "stats.model_unknown_parameter", f"'{q}' is not in parameters")
        for i, q in enumerate(props.get("boundary_parameters") or []):
            p = by_name.get(q)
            if p is not None and not (_is_num(p.get("lower")) or _is_num(p.get("upper"))):
                rep.add("error", f"{path}.properties.boundary_parameters[{i}]", "stats.model_boundary_unbounded",
                        f"boundary parameter '{q}' has no bound")
        pois = [p.get("name") for p in params if p.get("role") == "poi"]
        if "samples" in card and (len(pois) != 1 or pois[0] != card.get("poi")):
            rep.add("error", f"{path}.parameters", "stats.model_poi_role",
                    f"a card with samples has exactly one role poi parameter equal to poi '{card.get('poi')}' (got {pois})")
        poi_list = (ext or {}).get("parameters_of_interest")
        if isinstance(poi_list, list) and set(poi_list) != set(pois):
            rep.add("error", f"{path}.parameters", "stats.model_poi_role",
                    f"parameters_of_interest {sorted(map(str, poi_list))} differ from the role poi parameters {sorted(pois)}")
    nll: Any = card.get("nll") if isinstance(card.get("nll"), dict) else {}
    impl: Any = nll.get("implementation") if isinstance(nll.get("implementation"), dict) else {}
    if any(c.get("form") == "user-supplied" for c in cons) and impl.get("kind") not in ("plugin", "opaque"):
        rep.add("error", f"{path}.nll.implementation.kind", "stats.model_user_constraint_not_executable",
                "a user-supplied constraint form needs a plugin or opaque implementation")
    if card.get("mode") == "opaque" and impl.get("kind") in ("builtin", "adapter"):
        rep.add("error", f"{path}.mode", "stats.model_opaque_kind",
                f"an opaque model cannot have a {impl.get('kind')} implementation")
    if nll and nll.get("constants") in ("theta-free-dropped", "saturated") and not nll.get("dropped_terms"):
        rep.add("unresolved", f"{path}.nll.dropped_terms", "stats.model_dropped_terms_missing",
                f"constants {nll.get('constants')}: name the dropped terms (for example ln n!), so NLL values on different "
                "data can be compared")
    norm: Any = nll.get("normalization") if isinstance(nll.get("normalization"), dict) else {}
    if norm.get("method") == "quadrature" and not _is_num(norm.get("rel_error_bound")):
        rep.add("unresolved", f"{path}.nll.normalization.rel_error_bound", "stats.model_normalization_error_missing",
                "a numerically integrated normalization needs its relative error bound (the R1 tolerance adds it)")


def _gate_model_spec(ext: dict, add) -> None:
    """Publication gate: a spec-form model needs the hash of the data its NLL was evaluated on (R1a D7)."""
    lik: Any = ext.get("likelihood") if isinstance(ext.get("likelihood"), dict) else {}
    card: Any = lik.get("model_card")
    if isinstance(card, dict) and card.get("schema") == MODEL_SPEC and \
            not (isinstance(card.get("nll"), dict) and card["nll"].get("data_sha256")):
        add("unresolved", "stats.model_data_hash_missing", "a model-spec model needs nll.data_sha256 (model-data/1) "
                                                           "of the data its NLL was evaluated on")


def _check_bands(exp: dict, rep: Report) -> None:
    bands = {}
    for key in BAND_KEYS:
        b = exp.get(key)
        if b is None:
            continue
        if not (isinstance(b, list) and len(b) == 2 and all(_is_num(v) for v in b)):
            rep.add("error", f"$.extension.expected.{key}", "stats.band_cardinality",
                    f"{key} must be a [low, high] pair, got {b!r}")
            continue
        bands[key] = b
    chain = []
    if "band_2sigma" in bands:
        chain.append(("-2sigma", bands["band_2sigma"][0]))
    if "band_1sigma" in bands:
        chain.append(("-1sigma", bands["band_1sigma"][0]))
    if _is_num(exp.get("median")):
        chain.append(("median", exp["median"]))
    if "band_1sigma" in bands:
        chain.append(("+1sigma", bands["band_1sigma"][1]))
    if "band_2sigma" in bands:
        chain.append(("+2sigma", bands["band_2sigma"][1]))
    for (n1, v1), (n2, v2) in zip(chain, chain[1:]):
        if v2 < v1:
            rep.add("error", "$.extension.expected", "stats.bands_unordered",
                    f"expected bands must satisfy -2sigma <= -1sigma <= median <= +1sigma <= +2sigma; {n1} = {v1} > {n2} = {v2}")


def publication_gate(doc: dict, vocab: Vocabulary | None = None, base_dir=None) -> dict:
    """Publication gate of a statistical-result (T07): status passed, unresolved or failed, with reasons.

    failed: the artifact has errors under strict validation, carries the 'failed' status, carries 'synthetic' or
    'asimov' (gate.not_observed_data, contracts 2.6.0: nothing makes such a result publishable as data) or 'projection'
    (gate.projection, upgrade plan S2) or 'illustrative' (gate.illustrative, contracts 3.40.0) or 'outside-validated-range' without a valid inline extension.validation_record
    (gate.outside_validated_range, gate.validation_record_invalid, S7), its fit failed
    or was not run, its fit diagnostics failed, or toy coverage is short: the upper end of the 68.27% Clopper-Pearson
    interval of round(coverage x n_toys) of n_toys lies below the nominal level by more than 0.01 (gate.undercoverage;
    without n_toys the recorded interval or value is used). unresolved: anything not yet established: an 'unvalidated' or 'preliminary'
    label, unresolved inputs, fit_status converged-with-warnings, untyped or not-checked coverage (frequentist), a scan
    without a global p-value and its trials_method, a Bayesian result without numeric R-hat and ESS, or no model and
    backend provenance (a non-blank likelihood.backend with a non-blank model_ref or model_sha256). Passing says the contract-level
    prerequisites for reporting the result as validated are present; it is not a scientific validation.

    ML provenance (contracts 2.8.0, hep-ml audit WP0.5): every input of artifact_type ml-artifact, and the one
    extension.observable_source names (kind ml-score), is resolved relative to base_dir (the folder of the artifact;
    a ref may also be relative to up to three of its parent folders, as project-relative refs are), its sha256 is
    checked and it is validated strictly: an error there fails the gate (gate.ml_input_invalid), an unresolved
    finding leaves it unresolved (gate.ml_input_unresolved: for example a failed domain-shift check or a split check
    that was not run). Without base_dir, or when the file cannot be found, the gate is unresolved
    (gate.ml_input_unchecked).

    Assumption ledger (contracts 3.32.0, hep-statistics R6b; skills/hep-statistics/references/applicability.md): a
    statistical-result without extension.assumption_ledger is unresolved (gate.ledger_missing), whatever its version;
    an item that failed and was neither calibrated, switched nor warned (gate.ledger_fail_open), not checked and not
    declared (gate.ledger_not_checked, unless optional), inconclusive and neither calibrated nor switched
    (gate.ledger_inconclusive), an override without a justification (gate.ledger_override_unjustified), an outcome
    override or a declared assumption without an approving hep-review answer (gate.ledger_override_unreviewed,
    gate.ledger_declared_unreviewed; a submission, verification or adjudication record of a plan of tier R1 or higher,
    verdict supported, on an obligation whose assumptions name ledger:<source>#<name>), and the labels
    optimization-biased and component-unclosed (gate.optimization_biased, gate.component_unclosed) are unresolved; a
    review, evidence or decision file that cannot be resolved is unresolved, one whose sha256 differs is failed. The
    output adds ledger_summary: the items that are not a plain pass (warned items do not block, but are listed)."""
    reasons: list[dict] = []

    def add(level, code, msg):
        reasons.append({"level": level, "code": code, "message": msg})
    if not isinstance(doc, dict) or doc.get("artifact_type") != "statistical-result":
        add("failed", "gate.not_statistical_result", "the publication gate applies to statistical-result artifacts")
        return {"gate": "publication", "status": "failed", "reasons": reasons}
    rep = validate_artifact(doc, vocab, strict=True)
    for f in rep.findings:
        if f.severity == "error":
            add("failed", f.code, f.message)
        elif f.severity == "unresolved":
            add("unresolved", f.code, f.message)
    ext: Any = doc.get("extension") if isinstance(doc.get("extension"), dict) else {}
    status = set(doc.get("status", []))
    if "failed" in status:
        add("failed", "gate.failed_label", "the artifact carries the 'failed' status")
    for s in NOT_OBSERVED_STATUSES:
        if s in status:
            add("failed", "gate.not_observed_data", f"the artifact carries '{s}': no further evidence makes a result on "
                                                    "synthetic or Asimov data publishable as a result on data")
    if "projection" in status:
        add("failed", "gate.projection", "the artifact carries 'projection': a projection to another exposure (S2) is "
                                         "never a result")
    if "outside-validated-range" in status:
        rec: Any = ext.get("validation_record")
        if rec is None:
            add("failed", "gate.outside_validated_range", "the artifact carries 'outside-validated-range' (a tool ran "
                "beyond its validated range, S7) and extension.validation_record is missing")
        else:
            from contracts.schema import validate as _schema_validate
            vr = _schema_validate(rec, "validation_record.json") if isinstance(rec, dict) else None
            if vr is None or any(f.severity == "error" for f in vr.findings):
                add("failed", "gate.validation_record_invalid", "extension.validation_record must be an inline "
                    "validation record (contracts/schemas/validation_record.json)")
    if "illustrative" in status:
        add("failed", "gate.illustrative", "the artifact carries 'illustrative': a structure-only encoding, or a result that "
                                           "uses one, is never a result")
    for s in ("unvalidated", "preliminary"):
        if s in status:
            add("unresolved", "gate.status_label", f"the artifact carries '{s}': an archival artifact, not a validated result")
    if doc.get("unresolved_inputs"):
        add("unresolved", "gate.unresolved_inputs", "unresolved inputs are listed")
    fs = ext.get("fit_status")
    if fs in ("failed", "not-run"):
        add("failed", "gate.fit_not_converged", f"fit_status is {fs}")
    elif fs == "converged-with-warnings":
        add("unresolved", "gate.fit_warnings", "fit_status is converged-with-warnings")
    fd: Any = ext.get("fit_diagnostics")
    if isinstance(fd, dict) and fd.get("status") in ("failed", "incomplete"):
        add("failed" if fd["status"] == "failed" else "unresolved", "gate.fit_diagnostics", f"fit_diagnostics.status is {fd['status']}")
    if ext.get("paradigm") == "frequentist":
        cov: Any = ext.get("coverage") if isinstance(ext.get("coverage"), dict) else {}
        if cov.get("check") in (None, "not-checked"):
            add("unresolved", "gate.coverage_not_established", "coverage is not established (check missing or not-checked)")
        nominal: Any = cov.get("cl", (ext.get("results") or {}).get("cl") if isinstance(ext.get("results"), dict) else None)
        value: Any = cov.get("coverage")
        if cov.get("check") == "toys" and _is_num(value) and _is_num(nominal):
            n: Any = cov.get("n_toys")
            if isinstance(n, int) and not isinstance(n, bool) and n > 0 and 0.0 <= value <= 1.0:
                # the exact interval from the counts, not a recorded interval (which could be widened to hide a deficit)
                from core.stats.tail_estimation import clopper_pearson
                upper = clopper_pearson(round(value * n), n, COVERAGE_INTERVAL_CL)[1]
            else:
                interval: Any = cov.get("interval")
                upper = interval[1] if isinstance(interval, list) and len(interval) == 2 and _is_num(interval[1]) else value
            if upper < nominal - COVERAGE_TOLERANCE:
                add("failed", "gate.undercoverage", f"recorded coverage {value} (upper end {upper:.4g}) is below the nominal "
                                                    f"{nominal} by more than {COVERAGE_TOLERANCE}")
        elif cov.get("check") == "toys" and not _is_num(nominal):
            add("unresolved", "gate.coverage_nominal_missing", "toy coverage needs the nominal level (coverage.cl)")
    if ext.get("paradigm") == "bayesian":
        conv: Any = ext.get("convergence") if isinstance(ext.get("convergence"), dict) else {}
        if _max_rhat(conv) is None or not any(k.startswith("ess") for k in conv):
            add("unresolved", "gate.convergence_not_established", "a Bayesian result needs numeric R-hat and ESS")
    sig: Any = ext.get("significance") if isinstance(ext.get("significance"), dict) else {}
    if isinstance(sig.get("scan"), dict) and not (("global_p" in sig or "global_p_bound" in sig) and sig.get("trials_method")):
        add("unresolved", "gate.global_not_established", "a scan needs a global p-value (or bound) with its trials_method")
    lik: Any = ext.get("likelihood") if isinstance(ext.get("likelihood"), dict) else {}
    if _blank(lik.get("backend")) or (_blank(lik.get("model_ref")) and _blank(lik.get("model_sha256"))):
        add("unresolved", "gate.model_provenance_missing", "likelihood.backend and a model_ref or model_sha256 are required")
    _gate_model_spec(ext, add)
    _gate_ml_inputs(doc, ext, vocab, base_dir, add)
    if "optimization-biased" in status:
        add("unresolved", "gate.optimization_biased", "the artifact carries 'optimization-biased': attach the held-out or "
            "full-procedure calibration (a ledger item optimization-bias with an evidence_ref) and drop the label")
    if "component-unclosed" in status:
        add("unresolved", "gate.component_unclosed", "the artifact carries 'component-unclosed': attach the injection-and-"
            "recovery closure (a ledger item component-closure with an evidence_ref) and drop the label")
    summary = _gate_ledger(ext, base_dir, add)
    levels = {r["level"] for r in reasons}
    status_out = "failed" if "failed" in levels else ("unresolved" if levels else "passed")
    return {"gate": "publication", "status": status_out, "reasons": reasons, "ledger_summary": summary}


REVIEW_RECORD_TYPES = ("submission", "verification", "adjudication")  # a response record is the author's, not approval
REVIEW_MIN_TIER = ("R1", "R2", "R3")                                    # R0 is a quick consultation, not a recorded review


def _resolve_ref(base_dir, ref) -> Path | None:
    """A relative ref resolved against base_dir or up to three of its parents (as the ml inputs), or None."""
    if base_dir is None or not isinstance(ref, str) or not ref or Path(ref).is_absolute():
        return None
    base = Path(base_dir).resolve()
    for folder in (base, *list(base.parents)[:3]):
        cand = (folder / ref).resolve()
        if (cand == folder or folder in cand.parents) and cand.is_file():
            return cand
    return None


def _read_ref(base_dir, fref, what: str, add, code_unchecked: str, code_mismatch: str):
    """(document or None, ok): resolve a {ref, sha256} reference and check its hash; adds the gate reason itself."""
    ref = fref.get("ref") if isinstance(fref, dict) else None
    path = _resolve_ref(base_dir, ref)
    if path is None:
        add("unresolved", code_unchecked, f"{what} {ref!r} could not be resolved here (no artifact folder, or the file is "
                                          "missing)")
        return None, False
    raw = path.read_bytes()
    if fref.get("sha256") != hashlib.sha256(raw).hexdigest():
        add("failed", code_mismatch, f"{what} {ref!r} does not match its sha256")
        return None, False
    try:
        return json.loads(raw.decode("utf-8")), True
    except (UnicodeDecodeError, ValueError):
        return None, True


def _review_approves(item: dict, key: str, base_dir, add) -> bool:
    """R6a-design 8.3: the hep-review answer named by item['review'] approves the ledger item `key` (ledger:<source>#<name>)."""
    rv = item.get("review")
    if not isinstance(rv, dict):
        return False
    plan, ok_p = _read_ref(base_dir, rv.get("plan"), "the review plan", add, "gate.ledger_review_unchecked",
                           "gate.ledger_review_hash_mismatch")
    record, ok_r = _read_ref(base_dir, rv.get("record"), "the review record", add, "gate.ledger_review_unchecked",
                             "gate.ledger_review_hash_mismatch")
    if not (ok_p and ok_r):
        return False
    if not isinstance(plan, dict) or not isinstance(record, dict):
        add("unresolved", "gate.ledger_review_unchecked", f"{key}: the review plan or record is not a JSON object")
        return False
    answers = {a.get("id"): a for a in record.get("answers") or [] if isinstance(a, dict)}
    answer: Any = answers.get(rv.get("answer_id"))
    obligations = {o.get("id"): o for o in plan.get("obligations") or [] if isinstance(o, dict)}
    ob = obligations.get(answer.get("obligation_id")) if isinstance(answer, dict) else None
    approved = (record.get("context_id") == plan.get("context_id") and record.get("plan_revision") == plan.get("revision")
                and record.get("type") in REVIEW_RECORD_TYPES and plan.get("target_tier") in REVIEW_MIN_TIER
                and isinstance(ob, dict) and key in (ob.get("assumptions") or []) and answer.get("verdict") == "supported")
    return approved


def _gate_ledger(ext: dict, base_dir, add) -> list:
    """The ledger rules of the publication gate (contracts 3.32.0, R6a-design 8.1) and the ledger_summary (8.2): every
    item that is not a plain pass, carries an override, is optional or asks for the summary."""
    items = ext.get("assumption_ledger")
    if not isinstance(items, list):
        add("unresolved", "gate.ledger_missing", "extension.assumption_ledger is missing: regenerate the result with a "
            "tool that writes the ledger, or write it as skills/hep-statistics/references/applicability.md describes; "
            "an empty list [] is an honest value only for a tool that declares no applicability conditions")
        return []
    summary = []
    for it in items:
        if not isinstance(it, dict):
            continue
        res, act, ov = it.get("result"), it.get("action"), it.get("override")
        key = f"ledger:{it.get('source')}#{it.get('name')}"
        if res != "pass" or act != "none" or isinstance(ov, dict) or it.get("summary") or it.get("optional"):
            summary.append(it)
        if res == "fail" and act not in ("calibrated", "method-switched", "warned"):
            add("unresolved", "gate.ledger_fail_open", f"{key}: result fail with action {act}: the condition failed and "
                "nothing resolved it (calibration not done or failed, or an override left it standing)")
        if res == "not-checked" and act != "declared" and not it.get("optional"):
            add("unresolved", "gate.ledger_not_checked", f"{key}: not checked and not declared")
        if res == "inconclusive" and act not in ("calibrated", "method-switched"):
            add("unresolved", "gate.ledger_inconclusive", f"{key}: inconclusive with action {act}")
        reviewed = None
        if isinstance(ov, dict):
            if not ov.get("justification"):
                add("unresolved", "gate.ledger_override_unjustified", f"{key}: a user override without a justification")
            if ov.get("kind") == "assumption":
                reviewed = _review_approves(it, key, base_dir, add)
                if not reviewed:
                    add("unresolved", "gate.ledger_override_unreviewed", f"{key}: an override of a check's outcome "
                        "needs an approving hep-review answer (review)")
        if act == "declared":
            if not it.get("justification"):
                add("unresolved", "gate.ledger_declared_unreviewed", f"{key}: a declared assumption without a justification")
            elif not (reviewed if reviewed is not None else _review_approves(it, key, base_dir, add)):
                add("unresolved", "gate.ledger_declared_unreviewed", f"{key}: a declared assumption needs an approving "
                    "hep-review answer (review)")
        if isinstance(it.get("evidence_ref"), dict):
            code = "gate.ledger_decision_unbound" if str(it.get("source")) == "shared:flip-flopping" else None
            got, ok = _read_ref(base_dir, it["evidence_ref"], f"{key}: the evidence", add,
                                code or "gate.ledger_evidence_unchecked", code or "gate.ledger_evidence_hash_mismatch")
            if ok and code and not _is_decision_record(got):
                add("unresolved", code, f"{key}: the evidence is not a decision record (contracts/schemas/"
                                        "decision_record.json); bind the sidedness choice with contracts/lineage.py")
            if ok and it.get("name") in LABEL_EVIDENCE.values():
                erep = validate_artifact(got, None, strict=True) if isinstance(got, dict) else None
                if erep is None or any(f.severity == "error" for f in erep.findings):
                    add("unresolved", "gate.ledger_evidence_unchecked", f"{key}: the evidence is not a validating "
                        "artifact (closure or held-out calibration result)")
    return summary


def _is_decision_record(doc) -> bool:
    from contracts.schema import validate as _schema_validate
    return isinstance(doc, dict) and not any(f.severity == "error"
                                             for f in _schema_validate(doc, "decision_record.json").findings)


def _gate_ml_inputs(doc: dict, ext: dict, vocab, base_dir, add) -> None:
    """Resolve and validate the ml-artifact inputs of a statistical result (see publication_gate)."""
    import hashlib
    src: Any = ext.get("observable_source") if isinstance(ext.get("observable_source"), dict) else {}
    wanted = []
    if src.get("kind") == "ml-score":
        inp = _ml_input(doc, src.get("ml_artifact"))
        if inp is not None and inp.get("artifact_type") == "ml-artifact":
            wanted.append(inp)
    wanted += [i for i in doc.get("inputs") or [] if isinstance(i, dict) and i.get("artifact_type") == "ml-artifact"
               and i not in wanted]
    for inp in wanted:
        ref = inp.get("ref")
        path = None
        if base_dir is not None and isinstance(ref, str) and ref and not Path(ref).is_absolute():
            base = Path(base_dir).resolve()
            for folder in (base, *list(base.parents)[:3]):
                cand = (folder / ref).resolve()
                if (cand == folder or folder in cand.parents) and cand.is_file():
                    path = cand
                    break
        if path is None:
            add("unresolved", "gate.ml_input_unchecked",
                f"the ml-artifact input {ref!r} could not be resolved here; check the chain with contracts/dependencies.py")
            continue
        data = path.read_bytes()
        sha = inp.get("sha256")
        if isinstance(sha, str) and sha != hashlib.sha256(data).hexdigest():
            add("failed", "gate.ml_input_hash_mismatch", f"the ml-artifact input {ref!r} does not match its sha256")
            continue
        try:
            mdoc = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            add("failed", "gate.ml_input_invalid", f"the ml-artifact input {ref!r} is not JSON")
            continue
        if not isinstance(mdoc, dict) or mdoc.get("artifact_type") != "ml-artifact":
            add("failed", "gate.ml_input_invalid", f"the input {ref!r} is not an ml-artifact")
            continue
        mrep = validate_artifact(mdoc, vocab, strict=True)
        errors = sorted({f.code for f in mrep.findings if f.severity == "error"})
        unresolved = sorted({f.code for f in mrep.findings if f.severity == "unresolved"})
        if errors:
            add("failed", "gate.ml_input_invalid", f"the ml-artifact {ref!r} the result rests on has errors: {', '.join(errors)}")
        elif unresolved:
            add("unresolved", "gate.ml_input_unresolved",
                f"the ml-artifact {ref!r} the result rests on is not established: {', '.join(unresolved)}")


def _max_rhat(conv):
    """Largest numeric R-hat declared in a convergence block (rhat, rhat_max: a number or a map), else None."""
    if not isinstance(conv, dict):
        return None
    vals = []
    for key in ("rhat", "rhat_max", "r_hat"):
        v = conv.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            vals.append(float(v))
        elif isinstance(v, dict):
            vals += [float(x) for x in v.values() if isinstance(x, (int, float)) and not isinstance(x, bool)]
    return max(vals) if vals else None


def _at_least(version, minimum) -> bool:
    try:
        return parse(str(version)) >= parse(minimum)
    except (TypeError, ValueError):
        return False


def check_contract_version(doc: dict, rep: Report, protected: bool = False) -> None:
    """Version policy (F08, K02). A newer major may carry rules this validator does not know: judging it by the older
    rules would report 'valid' for something never checked, so it is an error (fail closed). A newer minor adds only
    optional fields, so it is a warning, or an error for protected use. versions.contracts must equal
    contract_version (an error from 2.1.0 on, a warning before). Every required capability must be one this reader
    implements. Older versions keep their outcome; rules that changed branch on contract_version (see _at_least)."""
    from contracts import CONTRACTS_VERSION, KNOWN_CAPABILITIES
    cv = doc.get("contract_version")
    try:
        version = parse(str(cv))
    except (TypeError, ValueError):
        return  # the envelope schema reports a malformed version
    supported = parse(CONTRACTS_VERSION)
    if version[0] > supported[0]:
        rep.add("error", "$.contract_version", "contract.unsupported_major",
                f"contract_version {cv} is newer than this validator's contracts {CONTRACTS_VERSION}; "
                "validate it with a plugin that implements that contract")
    elif version[0] == supported[0] and version[1] > supported[1]:
        rep.add("error" if protected else "warning", "$.contract_version", "contract.newer_minor",
                f"contract_version {cv} is newer than this validator's contracts {CONTRACTS_VERSION}: fields it adds "
                "are not checked" + ("; protected use needs a reader that implements it" if protected else ""))
    declared = (doc.get("versions") or {}).get("contracts") if isinstance(doc.get("versions"), dict) else None
    if declared is not None and declared != cv:
        rep.add("error" if _at_least(cv, "2.1.0") else "warning", "$.versions.contracts", "contract.version_mismatch",
                f"versions.contracts {declared} differs from contract_version {cv}")
    caps = doc.get("required_capabilities")
    if isinstance(caps, list):
        for k, cap in enumerate(caps):
            if isinstance(cap, str) and cap not in KNOWN_CAPABILITIES:
                rep.add("error", f"$.required_capabilities[{k}]", "contract.unknown_capability",
                        f"required capability '{cap}' is not implemented by this reader (contracts {CONTRACTS_VERSION})")
    exp = doc.get("data_exposure")
    if (isinstance(exp, dict) and exp.get("basis") == "structured-record" and exp.get("record_ref")
            and "core:exposure-record" not in (caps if isinstance(caps, list) else [])):
        rep.add("warning", "$.required_capabilities", "exposure.capability_not_declared",
                "data_exposure names an exposure record; declare 'core:exposure-record' so that a reader without the "
                "record check refuses the artifact in protected use")


ENVELOPE_KEYS = {"contract_version", "artifact_id", "artifact_type", "objective", "bindings", "versions", "provenance",
                 "inputs", "outputs", "status", "handoff", "unresolved_inputs", "extension", "required_capabilities",
                 "data_exposure"}


def check_unknown_keys(doc: dict, rep: Report) -> None:
    """Unknown top-level keys are accepted but not propagated by any consumer: say so (P02, K03)."""
    for key in sorted(set(doc) - ENVELOPE_KEYS):
        rep.add("warning", f"$.{key}", "envelope.unknown_key",
                f"'{key}' is not an envelope field: no consumer reads or propagates it")


def validate_artifact(doc, vocab: Vocabulary | None = None, protected: bool = False, strict: bool = False, *,
                      context=None, strict_versions: bool = False) -> Report:
    """Schema and semantic rules of one artifact. In protected mode (the project declares agent_policy, or protected is
    true; core.protected.guard) the protected inputs are checked first, a refusal is an error finding, and the stricter
    version policy applies. strict_versions applies only that policy (a newer minor is an error), without protected
    mode. `context` reuses an established protected-use context (core.protected.guard.Context)."""
    vocab = vocab or Vocabulary()
    rep = validate(doc, "envelope.json", vocab)
    ctx = guard_report("contracts.validate.validate_artifact", rep, flag=protected, context=context)
    protected = protected or ctx is None or ctx.protected
    check_finite(doc, rep)
    if not isinstance(doc, dict):
        return rep
    check_contract_version(doc, rep, protected or strict_versions)
    skill_names.check_artifact(doc, rep)  # retired and unknown skill names (contracts 3.0.0)
    check_unknown_keys(doc, rep)
    at = doc.get("artifact_type")
    ext_schema = EXTENSION_SCHEMAS.get(at) if isinstance(at, str) else None  # a wrong type is already a finding
    if at == "communication":
        from contracts.communication import extension_schema  # the capability selects the legacy or traceability schema
        ext_schema = extension_schema(doc)
    ext: Any = doc.get("extension")
    if ext_schema and isinstance(ext, dict):
        validate(ext, ext_schema, vocab, rep, "$.extension")
        if at == "response" and (strict or _at_least(doc.get("contract_version"), RESPONSE_HARDENING_FROM)):
            validate(ext, "ext_response_v2_8.json", vocab, rep, "$.extension")
        # Semantic rules assume the value types the schema guarantees; on a type error report that alone.
        if not any(f.code in SHAPE_ERRORS for f in rep.errors):
            _rules(doc, ext, vocab, rep, strict)
            if at == "statistical-result":
                if strict or _at_least(doc.get("contract_version"), STAT_SEMANTICS_FROM):
                    validate(ext, "ext_statistical_result_v2_2.json", vocab, rep, "$.extension")
                    _lik: Any = ext.get("likelihood") if isinstance(ext.get("likelihood"), dict) else {}
                    check_model_form(_lik.get("model_card"), rep, contract_version=doc.get("contract_version") or "0.0.0")
                if strict or _at_least(doc.get("contract_version"), STAT_HARDENING_FROM):
                    validate(ext, "ext_statistical_result_v2_6.json", vocab, rep, "$.extension")
                if strict or _at_least(doc.get("contract_version"), IDENTIFIED_FROM):
                    validate(ext, "ext_statistical_result_v3_31.json", vocab, rep, "$.extension")
                if strict or _at_least(doc.get("contract_version"), LEDGER_FROM):
                    validate(ext, "ext_statistical_result_v3_32.json", vocab, rep, "$.extension")
                if not any(f.code in SHAPE_ERRORS for f in rep.errors):
                    _stat_semantics(doc, ext, rep, strict)
                    if strict or _at_least(doc.get("contract_version"), IDENTIFIED_FROM):
                        _identifiability_rules(ext, rep)
                    if strict or _at_least(doc.get("contract_version"), LEDGER_FROM):
                        _ledger_rules(ext, rep)
                    if strict or _at_least(doc.get("contract_version"), ML_SEMANTICS_V2_FROM):
                        _observable_source(doc, ext, rep)
    if any(f.code == "ml.handoff_unknown" for f in rep.findings):  # the ml rule already reports the unknown handoff
        rep.findings = [f for f in rep.findings if f.code != skill_names.HANDOFF_CODE]
    if at == "measurement-spec":
        rows = [(f.severity, f.code, f.path, f.message) for f in rep.findings]
        for f, (_, _, path, message) in zip(rep.findings, without_hidden_values(doc, rows)):
            f.path, f.message = path, message
    return rep


def _referenced_paths(doc: Any, root: Path) -> set[Path]:
    """Resolved paths of the strings in an artifact that name a file under root (absolute, or relative to root or to
    the project folder above it)."""
    out: set[Path] = set()
    stack = [doc]
    while stack:
        v = stack.pop()
        if isinstance(v, dict):
            stack.extend(v.values())
        elif isinstance(v, list):
            stack.extend(v)
        elif isinstance(v, str) and 0 < len(v) < 4096 and "\n" not in v:
            p = Path(v)
            for cand in ([p] if p.is_absolute() else [root / p, root.parent / p]):
                try:
                    if cand.is_file():
                        out.add(cand.resolve())
                except (OSError, ValueError):
                    pass
    return out


def validate_directory(root: Path, vocab: Vocabulary, **flags) -> dict:
    """Validate every JSON file under an artifacts_dir (suffix .json in any case): each must be a valid artifact, or a
    sidecar that an artifact in the directory refers to by path (a split report, a model file; listed under
    'sidecars'). An unreferenced JSON file without an artifact_type is an error (artifacts_dir.not_artifact: working
    files and raw tool outputs belong outside artifacts_dir); an unreferenced file of another kind is a warning
    (artifacts_dir.non_json). Hidden files are skipped."""
    top, files, docs, other = Report(), [], {}, []
    paths = sorted(f for f in root.rglob("*") if f.is_file()
                   and not any(part.startswith(".") for part in f.relative_to(root).parts))
    for f in paths:
        rel = f.relative_to(root).as_posix()
        if f.suffix.lower() != ".json":  # bad.JSON is a JSON file too, validated like bad.json
            other.append(f)
            continue
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            top.add("error", rel, "artifacts_dir.unreadable", f"cannot read: {exc}")
            continue
        if isinstance(doc, dict) and "artifact_type" in doc:
            docs[f] = doc
        else:
            other.append(f)
    referenced: set[Path] = set()
    for doc in docs.values():
        referenced |= _referenced_paths(doc, root)
    sidecars = []
    for f in other:
        rel = f.relative_to(root).as_posix()
        if f.resolve() in referenced:
            sidecars.append(rel)
        elif f.suffix.lower() == ".json":
            top.add("error", rel, "artifacts_dir.not_artifact",
                    "no artifact_type and no artifact refers to it: write it as an artifact or move this working file "
                    "out of artifacts_dir")
        else:
            top.add("warning", rel, "artifacts_dir.non_json", "not a JSON artifact and no artifact refers to it")
    for f, doc in docs.items():
        rep = validate_artifact(doc, vocab, **flags)
        files.append({"path": f.relative_to(root).as_posix(), **rep.as_dict()})
    if not paths:
        top.add("warning", ".", "artifacts_dir.empty", "no files in the directory")
    ok = top.ok and all(e["ok"] for e in files)
    return {"ok": ok, "directory": str(root), "findings": [f.as_dict() for f in top.findings], "files": files,
            "sidecars": sidecars}


@protected_main("contracts.validate", keep_flag=True, capabilities=KNOWN_CAPABILITIES)
def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if args else 2
    takes_value = {"--profiles-from", "--gate"}
    positional = [a for k, a in enumerate(args) if not a.startswith("--") and (k == 0 or args[k - 1] not in takes_value)]
    if not positional:
        print(json.dumps({"ok": False, "error": "no artifact path given"}))
        return 2
    target = Path(positional[0])
    if target.is_dir() and "--gate" in args:
        print(json.dumps({"ok": False, "error": "--gate takes one artifact, not a directory"}))
        return 2
    doc: Any = None
    if not target.is_dir():
        try:
            doc = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(json.dumps({"ok": False, "error": f"cannot read {positional[0]}: {exc}"}))
            return 2
    vocab, pre = Vocabulary(), Report()
    if "--profiles-from" in args:
        from contracts.project import load_project
        i = args.index("--profiles-from") + 1
        if i >= len(args):
            print(json.dumps({"ok": False, "error": "--profiles-from needs a project config path"}))
            return 2
        try:
            proj = load_project(Path(args[i]))
        except (OSError, ValueError) as exc:
            print(json.dumps({"ok": False, "error": f"cannot read {args[i]}: {exc}"}))
            return 2
        vocab = Vocabulary.with_profiles(proj.profiles)
        pre.findings += proj.report.findings
        for prob in vocab.problems:
            pre.add("error", "config.profiles", "profile.vocab_namespace", prob)
    gate = None
    if "--gate" in args:
        i = args.index("--gate") + 1
        if i >= len(args) or args[i] != "publication":
            print(json.dumps({"ok": False, "error": "--gate takes 'publication'"}))
            return 2
        gate = publication_gate(doc, vocab, base_dir=Path(positional[0]).resolve().parent)
    flags = {"protected": "--protected" in args, "strict": "--strict" in args,
             "strict_versions": "--strict-versions" in args}
    if doc is None:
        out = validate_directory(target, vocab, **flags)
        out["findings"][:0] = [f.as_dict() for f in pre.findings]
        out["ok"] = out["ok"] and pre.ok
        print(json.dumps(out, indent=1))
        return 0 if out["ok"] else 1
    rep = validate_artifact(doc, vocab, **flags)
    rep.findings[:0] = pre.findings
    out = rep.as_dict()
    if gate is not None:
        out["gate"] = gate
    print(json.dumps(out, indent=1))
    return 0 if rep.ok and (gate is None or gate["status"] == "passed") else 1


if __name__ == "__main__":
    sys.exit(main())
