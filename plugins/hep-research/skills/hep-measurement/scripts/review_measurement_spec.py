#!/usr/bin/env python3
"""Draft a verdict-first review of a measurement-spec from the contract validator's findings.

Purpose: the first pass of the review procedure in <plugin root>/skills/hep-measurement/references/review-and-artifacts.md.
It runs contracts/validate.py's rules (strict: the measurement-spec rules of every contract version), ranks the
findings by their impact on the result, and drafts the verdict on the three-value scale: `blocked` (a defect that
changes the result beyond its uncertainty or breaks blinding), `needs-work` (other defects), or
`acceptable-with-open-inputs` (only unresolved inputs, or none). It is a draft: a passing validator checks consistency,
not physics, and a human review still writes the physics judgement and may raise the verdict.

Usage: python3 review_measurement_spec.py SPEC.json [--profiles-from hep-research.project.json] [--markdown]
       [--status S]
Eras (M3): when the spec declares `eras` ([{id, start, end, kind, source, ...}]), four review rules run:
era.bin_straddles_boundary (error: a period or a time-variable bin crosses an era boundary), era.correction_missing
(warning: a correction neither determined for an era nor listed in its shared_corrections), era.correlation_undeclared
(warning: with two or more eras, a systematic without era_correlation) and era.version_mismatch (warning: eras with
different versions where the later era is not a declared software or calibration change). Times are numbers or ISO
dates; values that cannot be compared are not checked. Specs without eras are reviewed as before.
Coupled backgrounds (M4): when the spec declares `coupled_backgrounds` ([{background, species, treatment, source}]),
coupled.fixed_subtraction (warning) flags one subtracted as a fixed amount: the other species is measured at the same
time, so fit them jointly or iterate (references/backgrounds.md, "Coupled species").
Cross-checks: when the spec declares `cross_checks`, two warnings compare outcome and disposition:
crosscheck.passed_folded_into_systematic (a passed check adds nothing to the systematic uncertainty) and
crosscheck.disposition_mismatch (any other pair that does not fit). Values that are missing, unknown or outside the
vocabulary are left to the validator.
Method validation: when the spec declares `method_validation_plan`, methodval.threshold_missing (error) reports an entry
with no threshold, and methodval.injection_plan_missing (warning) a blinded spec whose plan has no signal-injection,
chain-closure or blinding-compatibility test (references/analysis-validation.md, "Injection and method closure").
Extrapolated corrections: sfextrap.range_undeclared (error) reports a `corrections[].extrapolation` without `start` or
`max_range` (references/correction-chain.md, "Extrapolating a correction factor").
Covariance schemes: covscheme.model_invalid (warning) reports a `systematics[].proposed_scheme` list with
a model that build_covariance.py does not have, a parameter that is missing or belongs to another model, or variance
fractions that do not add up to 1. Parameter values are left to build_covariance.py; a text is not checked.
Proxy species: when a correction declares `proxy_species` (species with a control sample that stand in for a signal
species without one), signal.efficiency_unvalidated (warning) reports one without `evidence_ids`: nothing then shows that
the factor was tested on them (references/rare-signal-efficiency.md).
Radiative level: dis.radiative_level_invalid (error) reports an `observable.radiative_level` that is blank or not one of
born, non-radiative and with-radiation (references/dis-measurements.md, "Radiative level"). `unknown` and `not-provided`
are left to the validator, and so is a value that is no text.
Output: JSON {"status", "verdict", "reason", "defects": [...ranked...], "unresolved": [...], "warnings": [...],
"note"}; --markdown prints the review in the order of assets/measurement-review-template.md instead,
with a section on warnings only when there are any. Warnings change neither the verdict nor the exit code.
Exit codes: 0 verdict acceptable-with-open-inputs; 1 verdict blocked or needs-work (a finding); 2 unreadable or
invalid input (not JSON, not a measurement-spec, a malformed project config or one with errors, such as a
profile that did not load cleanly). Standard library only.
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
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root, also under python3 -I
from contracts.validate import PLACEHOLDER_TOKENS, validate_artifact, without_hidden_values  # noqa: E402
from contracts.vocab import Vocabulary  # noqa: E402

STATUSES = ('failed', 'unvalidated', 'preliminary', 'synthetic', 'asimov', 'observed', 'user-supplied',
            'validated-in-scope', 'projection', 'outside-validated-range',
            'optimization-biased', 'component-unclosed', 'illustrative', 'provisional')  # contracts/vocab/core.json artifact_statuses
# Defects that move the central value beyond its quoted uncertainty or break blinding, in impact order.
BLOCKING = ('measurement.normalization_double_counted', 'measurement.duplicate_correction',
            'measurement.correction_category_repeated', 'measurement.correction_in_observable_and_chain',
            'measurement.blinding_value_given', 'measurement.blinding_mask_missing',
            'measurement.blinding_hidden_parameter_missing', 'measurement.blinding_procedure_missing',
            'measurement.blinded_observed', 'measurement.zero_value',
            'measurement.shape_only_value', 'measurement.ratio_self', 'measurement.ratio_block_missing',
            'measurement.background_constraint_missing', 'measurement.background_estimator_missing',
            'measurement.backgrounds_empty', 'status.conflict', 'status.not_propagated')
OWNER = {'measurement.blinding_mask_missing': 'hep-measurement (mask from the collaboration policy)',
         'measurement.blinding_procedure_missing': 'hep-measurement (procedure from the collaboration)',
         'status.conflict': 'hep-measurement', 'measurement.normalization_double_counted': 'hep-measurement'}
# Dispositions that fit each outcome of a cross-check (references/analysis-validation.md).
CROSS_CHECK_DISPOSITIONS = {
    'passed': ('passed-no-action',),
    'inconclusive': ('inconclusive-recorded', 'investigated-resolved'),
    'failed': ('investigated-resolved', 'real-effect-corrected', 'folded-into-systematic')}
METHOD_TESTS_WHILE_BLINDED = ('signal-injection', 'chain-closure', 'blinding-compatibility')
MISSING_MARKERS = ('unknown', 'not-provided')  # reported by the validator
# models of hep-statistics' build_covariance.py with the key of their parameter
COVARIANCE_MODELS = {'none': None, 'full': None, 'length': 'length', 'log10-gauss': 'length', 'exp-time': 'tau',
                     'ar1': 'rho', 'antisymmetric': 'pivot', 'matrix': 'correlation'}
RADIATIVE_LEVELS = ('born', 'non-radiative', 'with-radiation')
NOTE = ('draft from the contract validator: it checks consistency, not physical validity; a human review writes the '
        'physics judgement and may raise the verdict')


def _reject_constant(token):
    raise ValueError(f'non-finite number {token} in the input')


def _time(value):
    """A comparable time: a number, or an ISO date or date-time string; None otherwise."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return ('n', float(value))
    if isinstance(value, str):
        try:
            return ('d', datetime.fromisoformat(value.replace('Z', '+00:00')).replace(tzinfo=None))
        except ValueError:
            return None
    return None


def _inside(lo, b, hi) -> bool:
    return lo is not None and hi is not None and b is not None and lo[0] == b[0] == hi[0] and lo[1] < b[1] < hi[1]


def era_findings(ext: dict) -> list[tuple[str, str, str, str]]:
    """(severity, code, field, message) of the M3 era rules; empty when the spec declares no eras."""
    eras = ext.get('eras')
    if not isinstance(eras, list) or not eras:
        return []
    eras = [e for e in eras if isinstance(e, dict)]
    out = []
    bounds = sorted({(e.get('start'), e.get('id')) for e in eras[1:]} | {(e.get('end'), e.get('id')) for e in eras[:-1]},
                    key=str)
    intervals = []
    periods = ext.get('period')
    for i, per in enumerate(periods if isinstance(periods, list) else [periods]):
        if isinstance(per, dict):
            intervals.append((f'$.extension.period[{i}]', per.get('start'), per.get('end')))
    obs = ext.get('observable') if isinstance(ext.get('observable'), dict) else {}
    for j, var in enumerate(obs.get('variables') or []):
        if isinstance(var, dict) and 'time' in str(var.get('name', '')).lower() and isinstance(var.get('edges'), list):
            edges = var['edges']
            for k, (a, b) in enumerate(zip(edges, edges[1:])):
                intervals.append((f'$.extension.observable.variables[{j}].edges[{k}]', a, b))
    for field, a, b in intervals:
        for bound, era_id in bounds:
            if _inside(_time(a), _time(bound), _time(b)):
                out.append(('error', 'era.bin_straddles_boundary', field,
                            f'[{a}, {b}] crosses the boundary {bound} of era {era_id}: split it at the boundary so '
                            'that each bin belongs to one era'))
    effects = [c.get('effect_id') for c in ext.get('corrections') or [] if isinstance(c, dict) and c.get('effect_id')]
    if len(eras) > 1:
        for i, e in enumerate(eras):
            covered = set(e.get('corrections') or []) | set(e.get('shared_corrections') or [])
            for eff in effects:
                if eff not in covered:
                    out.append(('warning', 'era.correction_missing', f'$.extension.eras[{i}]',
                                f"correction '{eff}' is neither determined for era {e.get('id')} (corrections) nor "
                                'declared valid across eras (shared_corrections)'))
        for i, syst in enumerate(ext.get('systematics') or []):
            if isinstance(syst, dict) and not syst.get('era_correlation'):
                out.append(('warning', 'era.correlation_undeclared', f'$.extension.systematics[{i}]',
                            f"systematic '{syst.get('name')}' does not say how it is correlated across the "
                            f'{len(eras)} eras (era_correlation: correlated, uncorrelated or partial)'))
        for i, (prev, cur) in enumerate(zip(eras, eras[1:]), start=1):
            pv, cv = prev.get('versions') or {}, cur.get('versions') or {}
            changed = sorted(k for k in set(pv) & set(cv) if pv[k] != cv[k])
            if changed and cur.get('kind') not in ('software', 'calibration'):
                out.append(('warning', 'era.version_mismatch', f'$.extension.eras[{i}].versions',
                            f"era {cur.get('id')} uses other {', '.join(changed)} versions than era {prev.get('id')} "
                            f"but is a '{cur.get('kind')}' era: reprocess, or declare the software or calibration change"))
    return out


def coupled_findings(ext: dict) -> list[tuple[str, str, str, str]]:
    """(severity, code, field, message) of the M4 rule; empty when the spec declares no coupled backgrounds."""
    out = []
    for i, cb in enumerate(ext.get('coupled_backgrounds') or []):
        if isinstance(cb, dict) and cb.get('treatment') == 'fixed-subtraction':
            out.append(('warning', 'coupled.fixed_subtraction', f'$.extension.coupled_backgrounds[{i}]',
                        f"background '{cb.get('background')}' comes from {cb.get('species')}, which is measured at the "
                        'same time, but is subtracted as a fixed amount: its uncertainty and its dependence on the '
                        'result are lost; fit the species jointly or iterate'))
    return out


def cross_check_findings(ext: dict) -> list[tuple[str, str, str, str]]:
    """(severity, code, field, message) of the cross-check rules; empty when the spec declares no cross_checks."""
    out = []
    checks = ext.get('cross_checks')
    known = {d for fitting in CROSS_CHECK_DISPOSITIONS.values() for d in fitting}
    for i, check in enumerate(checks if isinstance(checks, list) else []):
        if not isinstance(check, dict):
            continue
        outcome, disposition = check.get('outcome'), check.get('disposition')
        if not (isinstance(outcome, str) and outcome in CROSS_CHECK_DISPOSITIONS
                and isinstance(disposition, str) and disposition in known):
            continue  # absent, a missing marker or out of vocabulary: the validator reports it
        field, name = f'$.extension.cross_checks[{i}]', check.get('name')
        fitting = CROSS_CHECK_DISPOSITIONS[outcome]
        if outcome == 'passed' and disposition == 'folded-into-systematic':
            out.append(('warning', 'crosscheck.passed_folded_into_systematic', field,
                        f"cross-check '{name}' passed, but its difference is added to the systematic uncertainty: a "
                        'passed check is no evidence of an effect; record it with passed-no-action'))
        elif disposition not in fitting:
            out.append(('warning', 'crosscheck.disposition_mismatch', field,
                        f"cross-check '{name}' has outcome '{outcome}' and disposition '{disposition}'; for this outcome "
                        f"the disposition is {' or '.join(fitting)}"))
    return out


def method_validation_findings(ext: dict) -> list[tuple[str, str, str, str]]:
    """(severity, code, field, message) of the rules on the injection and closure plan; empty without a plan."""
    plan = ext.get('method_validation_plan')
    if not isinstance(plan, list) or not plan:
        return []
    out = []
    for i, entry in enumerate(plan):
        if not isinstance(entry, dict):
            continue
        threshold = entry.get('threshold', '')
        if isinstance(threshold, str) and not threshold.strip():
            out.append(('error', 'methodval.threshold_missing', f'$.extension.method_validation_plan[{i}]',
                        f"test '{entry.get('test')}' has no threshold: state what counts as a pass before unblinding "
                        '(unknown, listed in unresolved_inputs, while it is not decided)'))
    blinding = ext.get('blinding')
    # a test still marked missing may become one of the three: the validator reports the marker
    settled = METHOD_TESTS_WHILE_BLINDED + ('unknown', 'not-provided')
    if isinstance(blinding, dict) and blinding.get('blinded') is True and not any(
            isinstance(e, dict) and e.get('test') in settled for e in plan):
        out.append(('warning', 'methodval.injection_plan_missing', '$.extension.method_validation_plan',
                    'the measurement is blinded and the plan has no signal-injection, chain-closure or '
                    'blinding-compatibility test: nothing shows before unblinding that the method returns a known value'))
    return out


def extrapolation_findings(ext: dict) -> list[tuple[str, str, str, str]]:
    """(severity, code, field, message) of the rule on extrapolated correction factors; empty without one."""
    out = []
    corrections = ext.get('corrections')
    for i, correction in enumerate(corrections if isinstance(corrections, list) else []):
        plan = correction.get('extrapolation') if isinstance(correction, dict) else None
        if not isinstance(plan, dict):
            continue
        absent = [key for key in ('start', 'max_range')
                  if plan.get(key) is None or (isinstance(plan[key], str) and not plan[key].strip())]
        if absent:
            out.append(('error', 'sfextrap.range_undeclared', f'$.extension.corrections[{i}].extrapolation',
                        f"the extrapolated correction '{correction.get('effect_id')}' has no {' and no '.join(absent)}: "
                        'fix where it starts and how far it may reach before the result is seen'))
    return out


def _scheme_problems(blocks: list) -> list[str]:
    """Wrong model names, parameter keys and variance fractions in a proposed_scheme list."""
    if not blocks:
        return ['the list is empty']
    problems, parameters = [], {p for p in COVARIANCE_MODELS.values() if p}
    for block in blocks:
        if not isinstance(block, dict):
            return []  # a shape error of the validator
        model = block.get('model')
        if isinstance(model, str) and model in MISSING_MARKERS:
            continue
        if not isinstance(model, str) or model not in COVARIANCE_MODELS:
            problems.append(f"model {model!r} is not one of {', '.join(COVARIANCE_MODELS)}")
            continue
        needed = COVARIANCE_MODELS[model]
        given = block.get(needed) if needed else None
        if needed and (given is None or (isinstance(given, str) and not given.strip())):
            problems.append(f'model {model} needs {needed}')
        foreign = sorted(k for k in parameters - {needed} if block.get(k) is not None)
        if foreign:
            problems.append(f"model {model} does not take {', '.join(foreign)}")
    fractions = [block.get('variance_fraction') for block in blocks]
    if any(isinstance(f, str) and f in MISSING_MARKERS for f in fractions) or fractions == [None]:
        return problems
    if not all(isinstance(f, (int, float)) and not isinstance(f, bool) and 0 < f <= 1 for f in fractions):
        problems.append('every block needs a variance_fraction above 0 and at most 1')
    elif abs(sum(fractions) - 1) > 1e-6:
        problems.append(f'the variance fractions add up to {sum(fractions):g}, not 1')
    return problems


def covariance_scheme_findings(ext: dict) -> list[tuple[str, str, str, str]]:
    """(severity, code, field, message) of the rule on proposed_scheme lists; a text is not checked."""
    out = []
    systematics = ext.get('systematics')
    for i, source in enumerate(systematics if isinstance(systematics, list) else []):
        scheme = source.get('proposed_scheme') if isinstance(source, dict) else None
        problems = _scheme_problems(scheme) if isinstance(scheme, list) else []
        if problems:
            out.append(('warning', 'covscheme.model_invalid', f'$.extension.systematics[{i}].proposed_scheme',
                        f"the scheme of '{source.get('name')}' does not fit build_covariance.py: " + '; '.join(problems)))
    return out


def _named(value) -> list[str]:
    """The texts in a text or a list of texts that state something: no blank, no placeholder, no 'not-applicable'."""
    texts = [t for t in (value if isinstance(value, list) else [value]) if isinstance(t, str)]
    return [t for t in texts if t.strip() and t.strip().lower() not in PLACEHOLDER_TOKENS | {'not-applicable'}]


def proxy_species_findings(ext: dict) -> list[tuple[str, str, str, str]]:
    """(severity, code, field, message) of the rule on factors that rest on a proxy species; empty without one."""
    out = []
    corrections = ext.get('corrections')
    for i, correction in enumerate(corrections if isinstance(corrections, list) else []):
        if not isinstance(correction, dict):
            continue
        # The validator reports a missing marker written exactly; ' unknown ' or 'Unknown' is reported here.
        species = [n.strip() for n in _named(correction.get('proxy_species')) if n not in MISSING_MARKERS]
        evidence = [e for e in _named(correction.get('evidence_ids'))
                    if e in MISSING_MARKERS or e.strip().lower() not in MISSING_MARKERS]
        if species and not evidence:
            out.append(('warning', 'signal.efficiency_unvalidated', f'$.extension.corrections[{i}]',
                        f"the correction '{correction.get('effect_id')}' rests on {', '.join(species)} but names no "
                        'evidence_ids: cite the study that tested this factor on them'))
    return out


def radiative_level_findings(ext: dict) -> list[tuple[str, str, str, str]]:
    """(severity, code, field, message) of the rule on observable.radiative_level; empty when it is not declared."""
    observable = ext.get('observable')
    level = observable.get('radiative_level') if isinstance(observable, dict) else None
    if not isinstance(level, str) or level in RADIATIVE_LEVELS or level in MISSING_MARKERS:
        return []
    return [('error', 'dis.radiative_level_invalid', '$.extension.observable.radiative_level',
             f"the radiative level {level!r} is not one of {', '.join(RADIATIVE_LEVELS)}: without it the result cannot "
             'be compared with a prediction; leave the field out when the measurement has no QED radiative level')]


def draft(doc: dict, vocab: Vocabulary | None = None, era_checks: bool = True, coupled_checks: bool = True,
          cross_check_checks: bool = True, method_validation_checks: bool = True,
          extrapolation_checks: bool = True, covariance_scheme_checks: bool = True,
          proxy_species_checks: bool = True, radiative_level_checks: bool = True) -> dict:
    if not isinstance(doc, dict) or doc.get('artifact_type') != 'measurement-spec':
        raise ValueError('input is not a measurement-spec artifact')
    rep = validate_artifact(doc, vocab, strict=True)
    found = [(f.severity, f.code, f.path, f.message) for f in rep.findings]
    if era_checks and isinstance(doc.get('extension'), dict):
        found += era_findings(doc['extension'])
    if coupled_checks and isinstance(doc.get('extension'), dict):
        found += coupled_findings(doc['extension'])
    if cross_check_checks and isinstance(doc.get('extension'), dict):
        found += cross_check_findings(doc['extension'])
    if method_validation_checks and isinstance(doc.get('extension'), dict):
        found += method_validation_findings(doc['extension'])
    if extrapolation_checks and isinstance(doc.get('extension'), dict):
        found += extrapolation_findings(doc['extension'])
    if covariance_scheme_checks and isinstance(doc.get('extension'), dict):
        found += covariance_scheme_findings(doc['extension'])
    if proxy_species_checks and isinstance(doc.get('extension'), dict):
        found += proxy_species_findings(doc['extension'])
    if radiative_level_checks and isinstance(doc.get('extension'), dict):
        found += radiative_level_findings(doc['extension'])
    found = without_hidden_values(doc, found)  # a blinded spec: no finding repeats the hidden value
    rank = {c: i for i, c in enumerate(BLOCKING)}
    errors = sorted((f for f in found if f[0] == 'error'), key=lambda f: (rank.get(f[1], len(BLOCKING)), f[2]))
    defects = [{'rank': i + 1, 'code': c, 'evidence': p, 'why': m,
                'blocking': c in rank, 'owner': OWNER.get(c, 'hep-measurement')} for i, (_, c, p, m) in enumerate(errors)]
    unresolved = [{'code': c, 'field': p, 'message': m} for sev, c, p, m in found if sev == 'unresolved']
    warnings = [{'code': c, 'field': p, 'message': m} for sev, c, p, m in found if sev == 'warning']
    if any(d['blocking'] for d in defects):
        verdict = 'blocked'
        reason = f"{defects[0]['code']} at {defects[0]['evidence']}: {defects[0]['why']}"
    elif defects:
        verdict = 'needs-work'
        reason = f"{len(defects)} defect(s), none moving the central value beyond its uncertainty by itself"
    else:
        verdict = 'acceptable-with-open-inputs'
        reason = (f"no defect; {len(unresolved)} unresolved input(s) remain" if unresolved
                  else 'no defect and no unresolved input found by the validator')
    return {'verdict': verdict, 'reason': reason, 'defects': defects, 'unresolved': unresolved,
            'warnings': warnings, 'note': NOTE}


def _one_line(text) -> str:
    """User text for a Markdown line: a line break in a name must not start a heading or a table row."""
    return ' '.join(str(text).split())


def _cell(text) -> str:
    return _one_line(text).replace('|', '\\|')


def markdown(review: dict, name: str, status: str) -> str:
    lines = [f'# Measurement review: {_one_line(name)}', '', f'Status of the reviewed material: {status}.', '', '## Verdict', '',
             f"`{review['verdict']}` - {review['reason']}.", '', '## Defects, largest impact first', '',
             '| # | Evidence | Why it moves the result | Owner |', '|---|---|---|---|']
    lines += [f"| {d['rank']} | `{_cell(d['evidence'])}` ({d['code']}) | {_cell(d['why'])} | {_cell(d['owner'])} |" for d in review['defects']]
    if review['warnings']:  # they do not change the verdict; the section is left out when there are none
        lines += ['', '## Warnings', '']
        lines += [f"- `{_one_line(w['field'])}` ({w['code']}): {_one_line(w['message'])}" for w in review['warnings']]
    lines += ['', '## Unresolved inputs', '']
    lines += [f"- `{_one_line(u['field'])}`: {_one_line(u['message'])}" for u in review['unresolved']] or ['- none']
    lines += ['', '## Not reviewed', '', f"- {review['note']}", '']
    return '\n'.join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('spec', type=Path, help='measurement-spec JSON artifact')
    ap.add_argument('--profiles-from', type=Path, dest='profiles_from', help='project config whose profiles extend the vocabulary')
    ap.add_argument('--markdown', action='store_true', help='print the review as Markdown')
    ap.add_argument('--status', choices=STATUSES, default='unvalidated', help='status label, echoed as status')
    args = ap.parse_args(argv)
    try:
        doc = json.loads(args.spec.read_text(encoding='utf-8'), parse_constant=_reject_constant)
        vocab = None
        if args.profiles_from:
            from contracts.project import load_project
            proj = load_project(args.profiles_from)
            if not proj.report.ok:  # a profile that did not load cleanly must not shape the review
                raise ValueError('invalid project config: ' + '; '.join(f'{f.code}: {f.message}' for f in proj.report.errors))
            vocab = Vocabulary.with_profiles(proj.profiles)
        review = draft(doc, vocab)
    except (OSError, ValueError) as exc:
        print(f'review_measurement_spec.py: error: {exc}', file=sys.stderr)
        return 2
    if args.markdown:
        print(markdown(review, doc.get('artifact_id', args.spec.name), args.status))
    else:
        print(json.dumps({'status': args.status, **review}, indent=1))
    return 0 if review['verdict'] == 'acceptable-with-open-inputs' else 1


if __name__ == '__main__':
    sys.exit(main())
