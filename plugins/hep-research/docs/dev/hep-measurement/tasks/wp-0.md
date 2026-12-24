# WP-0: Contract fields for the measurement-design rules

## Background

WP-A, WP-B, WP-E and WP-G of the hep-measurement strengthening task need optional spec fields and two correction effects that the contracts do not have. Without them every spec that uses the fields gets `measurement.unknown_key` warnings, or `measurement.unknown_correction_category` errors. Decision D3 lands all of them first, in one package, without a version change.

## Objective

A measurement-spec can declare the fields below and passes strict validation, while the findings of every existing artifact stay identical.

## Scope

### In Scope

- [ ] `cross_checks[]` (Part B, item 1, proposal 3): enums `kind`, `sigma_delta_method`, `outcome`, `disposition`
- [ ] `method_validation_plan[]` (Part B, item 2, proposal 2): enum `test`
- [ ] `corrections[].extrapolation` (Part B, gap A)
- [ ] `corrections[].proxy_species` (Part B, item 5b, proposal 3)
- [ ] list-valued `systematics[].proposed_scheme` (Part B, row C of "Requirements per gap"), type-only
- [ ] `observable.radiative_level` in `observable_spec` (Part B, item 3, proposal 3), type-only
- [ ] effects `radiative_correction` and `relative_luminosity` in the effect catalog and in `response_corrections`
- [ ] `MEASUREMENT_KEYS` entries and sub-key checks for the four key sets of OQ-5

### Out of Scope

- The review rules that read the fields (WP-A, WP-B, WP-E, WP-G).
- `CONTRACTS_VERSION`, `CORE_VERSION` and `catalog_version` (D3, OQ-6), and the comparison gate (OQ-7).
- Templates, references and other guidance text.

## Repository Context

- `contracts/schemas/ext_measurement_spec.json` and `contracts/schemas/common.json` hold the schemas; the engine is `contracts/schema.py`.
- `contracts/validate.py` holds `MEASUREMENT_KEYS`, `_key_checks` and the loops for `eras` and `coupled_backgrounds` that this package follows.
- `contracts/vocab/effects.json` is checked by `contracts/effect_catalog.py`; `contracts/vocab/core.json` holds `response_corrections`.
- `tests/contracts/test_survival_fragmentation_d4.py` is the precedent for new effects.

## Technical Approach

1. D3: fields first, version last. OQ-5: the sub-keys of the four sets are checked as those of `eras[]`. OQ-6: `catalog_version` stays 1.1.0.
2. Enum fields also list the missing markers `unknown` and `not-provided`, which stay with the existing unresolved-input rule. `radiative_level` and `proposed_scheme` are type-only, so that the later rules alone report a wrong value.
3. A field whose absence a later rule reports (`threshold`, `start`, `max_range`) is not `required` in the schema.
4. Environment: Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1. Static checks and short tests on the login node; suites as Slurm jobs.

## Deliverables

- `contracts/schemas/ext_measurement_spec.json`, `contracts/schemas/common.json` (changed)
- `contracts/validate.py` (changed)
- `contracts/vocab/effects.json`, `contracts/vocab/core.json` (changed)
- `tests/contracts/test_measurement_design_fields.py` (to be created)
- `CHANGELOG.md` (an entry under `Unreleased`)

## Acceptance Criteria

- `CONTRACTS_VERSION` 3.36.0, `CORE_VERSION` 2.6.0 and `catalog_version` 1.1.0 are unchanged.
- C3: identical findings for all 160 files of the branch-point snapshot.
- A probe spec that uses every new field validates strictly with no error, no `measurement.unknown_key` and no `measurement.misspelled_key`.
- In each of the five enum fields, `unknown` and `not-provided` give no `schema.enum` when listed in `unresolved_inputs`; a value outside the vocabulary gives `schema.enum`.
- A `radiative_level` outside the vocabulary and a malformed `proposed_scheme` list give no schema error.
- Corrections in the categories `radiative_correction` and `relative_luminosity` give no `measurement.unknown_correction_category`.
- An unknown sub-key in each of the four key sets gives `measurement.unknown_key`, and a near-miss gives `measurement.misspelled_key`.
- Every test fails on a variant of the code without the part it checks (log of the runs in the execution log).
- Byte allocation: 0 bytes in `SKILL.md` and the guide. No trim is needed.
- Core-hours: no study; at most four C2 runs, 60 core-hours in total.

## Validation

- `tests/contracts/test_measurement_design_fields.py`, then the common gates C1 to C13 of the task file.
- The snapshot tool `docs/dev/hep-measurement/tools/snapshot_reviews.py`, `record` and `compare`.

## Open Questions

- Risk: a new known key can turn an existing `measurement.unknown_key` warning into `measurement.misspelled_key` (difflib cutoff 0.85). C3 would show it; that is a stop.
- Risk: no existing spec uses `proposed_scheme`, so C3 cannot protect it. Typing it `string` or `array` refuses an object value that was accepted before. Part B prescribes this type.

## References

- `docs/dev/hep-measurement/hep-measurement-task.md`: Part A (A8, WP-0; OQ-5, OQ-6), Part B (items 1, 2, 3, 5b; gaps A and C; "Constraints from existing rules"; D3)
- `docs/maintenance.md`, "Schema migration"
