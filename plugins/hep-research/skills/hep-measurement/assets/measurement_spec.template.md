# measurement-spec field guide

The hep-measurement skill has one spec format: the JSON `measurement-spec` artifact. Start from
[measurement_spec.template.json](measurement_spec.template.json) (synthetic placeholders) and check it
with `python3 "<plugin root>/contracts/validate.py" <artifact.json> --strict` (add
`--profiles-from <hep-research.project.json>` when a profile vocabulary is used). The envelope fields (`artifact_id`,
`status`, `inputs`, `provenance`, `unresolved_inputs`) are the common ones of every artifact; this guide covers the
`extension`. The schema is `contracts/schemas/ext_measurement_spec.json`; the semantic rules are
`_measurement_semantics` in `contracts/validate.py`. Experiment-specific fields go under `experiment_fields` with a
profile namespace (`<ns>:<field>`), never as new top-level keys.

## Fields

| Field | What it holds | Rule (from contracts 2.6.0) |
|---|---|---|
| `estimand` | One sentence: quantity, species or process, variable and range, level, frame, what is held fixed | Required, at least five words |
| `observable.quantity` | A core `quantity_types` term (`differential-cross-section`, `flux`, `ratio`, ...) | `ratio` or `fraction` needs the `ratio` block |
| `observable.variables[]` | `name`, `unit`, and `edges` or `points` | Both unit and binning required |
| `observable.phase_space` | `definition` (truth-level objects and cuts), `fiducial`, optional structured `cuts` | Required; a missing marker is unresolved |
| `observable.level`, `frame` | Result level (`particle-fiducial`, `detector`, `unfolded`, `top-of-instrument`, `top-of-atmosphere`, `parameter`, or a profile level) and frame | Both required |
| `observable.radiative_level` (optional, lepton scattering) | `born`, `non-radiative` or `with-radiation`: the QED radiation in the published number; state its content in `phase_space.definition` or `conventions`; a result at `with-radiation` has no `radiative_correction` entry in `corrections[]` (see `references/dis-measurements.md`, "Radiative level") | Review: any other or a blank value is an error (`dis.radiative_level_invalid`); leave the field out when there is no QED radiative level |
| `observable.normalization` | `kind` from the core vocabulary or a profile extension, plus `value` or `ref` | `value: 0` needs `"exact_zero": true`; `shape-only` carries no numeric value |
| `observable.included_corrections` | Corrections already inside the observable (for example a published unfolded spectrum) | None may repeat a chain item; for data at a corrected level the comparison gate refuses a plan that applies one to the prediction too |
| `period` | `{start, end}` or a list of them | `end` not before `start` |
| `eras[]` (optional) | `id`, `start`, `end`, `kind` (`configuration`, `calibration`, `software`, `operating`), `source`; optional `corrections`, `shared_corrections`, `versions` (see `references/analysis-design.md`) | Review: no period or time bin crosses an era boundary; corrections per era or shared; versions consistent |
| `coupled_backgrounds[]` (optional) | `background` (a `backgrounds[].name`), `species`, `treatment` (`joint-fit`, `iterative`, `fixed-subtraction`), `source` (see `references/backgrounds.md`, "Coupled species") | Review: warns (`coupled.fixed_subtraction`) on a fixed subtraction |
| `cross_checks[]` (optional) | `name`, `kind` (`subset`, `alternative-method`, `independent-analysis`), `sigma_delta_method` (`barlow-subset`, `poisson-bootstrap`, `alternative-method-bounds`), `n_checks_in_family`, `result_ref`, `outcome` (`passed`, `inconclusive`, `failed`), `disposition` (`passed-no-action`, `inconclusive-recorded`, `investigated-resolved`, `real-effect-corrected`, `folded-into-systematic`), `evidence_ids`, `notes`; see `references/analysis-validation.md`, "Independent analyses and consistency checks" | Review: warns when a passed check is folded into the systematics (`crosscheck.passed_folded_into_systematic`) or the pair does not fit otherwise (`crosscheck.disposition_mismatch`); a check not yet run has `outcome` `unknown` |
| `method_validation_plan[]` (optional) | `test` (`signal-injection`, `spurious-signal`, `chain-closure`, `blinding-compatibility`), `sample`, `injected_values`, `metric`, `threshold`, `action`, `fixed_before_unblinding`; once the test has run `result_ref` (the tool's output, which holds the numbers) and `outcome` (`passed`, `inconclusive`, `failed`; the review does not judge it, so act on a failed test as `action` says); `evidence_ids`, `notes`; see `references/analysis-validation.md`, "Injection and method closure" | Review: `threshold` present (`methodval.threshold_missing`, an error); in a blinded spec at least one test other than `spurious-signal` (`methodval.injection_plan_missing`) |
| `selections[]` | `name`, `definition`, `conditional_denominator`, optional `validation {metric, threshold, action}` | Non-empty list; denominator non-blank; partial validation is a warning |
| `backgrounds[]` | `name`, `estimator`, `control_region` or `constraint`, `closure` | Non-empty, or `no_backgrounds_reason`; missing closure is unresolved |
| `corrections[]` | `effect_id`, `category`, `applied_in`, optional `value`, `exact_zero`, `extrapolation {variable, fit_families, validation_region, start, max_range, basis}` (a data/simulation factor beyond its control sample; `start` and `max_range` are values of the variable; see `references/correction-chain.md`, "Extrapolating a correction factor"), `proxy_species` (a name or a list: the species with a control sample that support this factor for a signal species without one; write `unknown` if it is still open, a text such as `TBD` is not reported; see `references/rare-signal-efficiency.md`), `evidence_ids` | Each effect once (case and `-`/`_` ignored); category from `response_corrections`, a `<x>_efficiency` or a namespaced term; distinct factors (`trigger_efficiency`, `reconstruction_efficiency`, `selection_efficiency`) are allowed, a repeated category or a bare `efficiency` next to a `<x>_efficiency` is not; no `luminosity`, `exposure` or `livetime` correction next to a normalization of the same kind; Review: `start` and `max_range` present in an `extrapolation` (`sfextrap.range_undeclared`, an error); a `proxy_species` without `evidence_ids` is a warning (`signal.efficiency_unvalidated`) |
| `systematics[]` | `name`, `source`, `effect` (`normalization`, `shape`, `migration`, `mixed`), `applied_via`, optional `correlation_evidence`, `proposed_scheme` (text, or a list of `{model, its parameter, basis, variance_fraction}` for `build_covariance.py`; see `references/systematics.md`, "A correlation model for each source"), `scaling` (`statistical-like`, `floor`, `mixed`; see `references/systematics.md`), `era_correlation` (`correlated`, `uncorrelated`, `partial`; with eras) | Non-empty; unique names; `applied_via` non-blank; Review: a `proposed_scheme` list with an unknown model, a missing or foreign parameter key, or fractions that do not add up to 1 is a warning (`covscheme.model_invalid`) |
| `blinding` | `blinded`, `mask` (`regions` or `intervals`), `unblinding_record_ref`; optional `mode` (contracts 3.39.0; see below): `region`, `hidden-offset` with `hidden_parameter`, `salting` with `procedure_ref` | A blinded spec needs a mask (not with `hidden-offset`) and cannot carry `observed` status |
| `ratio` | `numerator`, `denominator`, `cancellations[] {effect, treatment, correlation_model, verification}` (for different losses in the material: `effect` `survival`, see `references/correction-chain.md`, "Survival in the material") | Numerator differs from denominator; at least one cancellation entry; `cancels` without `verification` is a warning |

Unknown is never zero: a value that is not known is `unknown` or `not-provided`, and every field that carries such a
marker is named in the envelope's `unresolved_inputs`, at the start of an entry or by its path (the validator reports it as `unresolved`; an unlisted marker is
an error). `unblinding_record_ref` points to a record kept outside the agent session by an authorized person; the
agent never fills it, and no field authorizes unblinding.

`blinding.mode` says how the result is hidden. Without it, or with `region`, the mask says it.

| `mode` | Needs | Findings while the spec is blinded |
|---|---|---|
| `region` | `mask` | `measurement.blinding_mask_missing` |
| `hidden-offset` | `hidden_parameter`: the hidden parameter or the offset, by name; a `mask` only if regions are hidden too (see `references/measurements-and-unfolding.md`, "Parameter measurements") | `measurement.blinding_hidden_parameter_missing` |
| `salting` | `mask`, and `procedure_ref`: a reference to the collaboration's procedure (see `references/rare-event-and-neutrino-measurements.md`, "Blinding and salting") | `measurement.blinding_mask_missing`, `measurement.blinding_procedure_missing` |

- **Never write the hidden value** (the offset, its seed, the number of salt events) anywhere in the spec. With
  `hidden-offset`, `salting` or a mode that is still `unknown`, a number in `blinding` is
  `measurement.blinding_value_given`; the bounds of a mask, references, dates and digits in names such as X(3872)
  or 76Ge are allowed. If a name with digits is reported, write it without them ("half-life of the signal isotope").
  Elsewhere in the spec the check finds only a number tied to words such as "hidden offset", "blinding seed" or "salt
  events". No finding is not proof that nothing leaks.
- **The mode protects no data.** It describes the analysis. An offset on the result alone does not blind the inputs:
  whoever can run the analysis on them can compute the result. The project's `blinding` block and the custodian's
  release protect the data, and neither reads the mode.
- Specs of older contracts name the hidden offset as a region of the mask. They stay valid.

Unknown keys in ledger items are warnings; a key that looks like a misspelling of a known key (for example
`conditonal_denominator`) is an error, because the field it was meant to fill is then missing.

## Normalization kinds by domain

The template uses a collider cross section. For other domains change `observable` and `corrections` as below; the
values are synthetic placeholders.

<!-- example: normalization kinds -->
```json
{"quantity": "differential-flux", "level": "top-of-instrument-or-profile-level", "frame": "detector",
 "normalization": {"kind": "exposure", "ref": "synthetic-exposure.json",
                   "convention": "counts / (acceptance x live time x bin width), per period"},
 "variables": [{"name": "rigidity", "unit": "GV", "edges": [10, 20, 40]}]}
```

```json
{"quantity": "cross-section", "level": "particle-fiducial", "frame": "laboratory",
 "normalization": {"kind": "protons-on-target", "ref": "synthetic-pot.json",
                   "convention": "(N - B) / (POT x integrated flux x number of targets)"},
 "variables": [{"name": "neutrino_energy", "unit": "GeV", "edges": [0.5, 1, 2, 4]}]}
```
<!-- /example -->

A cosmic-ray level such as top of instrument comes from the bound profile's vocabulary (validate with
`--profiles-from`); the generic levels are in `contracts/vocab/core.json`. The chain itself (factors, denominators, factorization tests) is in
[correction-chain.md](../references/correction-chain.md).

**A parameter or an asymmetry** has no absolute normalization, but the three fields are required.

- Mass, lifetime, frequency (`quantity` `parameter`): `"normalization": {"kind": "shape-only"}` without a `value`. The
  variable is the fitted one, with the fit range as `edges`, and `"bin_semantics": "bin-integrated"`. `unit` is that of
  the parameter. Write `"level": "parameter"` (contracts 3.38.0; older specs used `particle-fiducial` as a placeholder, and the
  comparison gate needs a `level-identification` step between the two), set
  `phase_space.fiducial` to `false`, and state in `phase_space.definition` that the value is corrected for calibration
  and resolution and does not depend on a phase space.
- Asymmetry in bins of a variable: `"normalization": {"kind": "shape-only"}` without a `value`,
  `"bin_semantics": "bin-averaged"`, and `"level": "particle-fiducial"` after the corrections for the detector, or
  `"level": "detector"` for a raw asymmetry.

## Statistics fields

The spec holds no inference settings (parameter of interest, test statistic, confidence level): those belong to the
`statistical-result` of hep-statistics. Hand the spec and its inputs to hep-statistics
([handoff](../../hep-statistics/SKILL.md)).
