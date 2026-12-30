# WP-G: Lepton-scattering measurements and polarization asymmetries

## Background

hep-detector, hep-theory and the EIC profile hand the selections, the backgrounds and the state of the radiative corrections of a DIS measurement to hep-measurement, which has no page on them. hep-theory says that predictions are at Born level, but not what a generator with QED radiation contains or how uncertain it is. The field `observable.radiative_level` exists since WP-0, and nothing judges its value.

## Objective

A user finds in one reference how to declare the radiative level, where the radiative correction stands in the chain, how to bin, which backgrounds to estimate and close, how to normalize, and how to measure a beam-polarization asymmetry. hep-theory says what QED radiation in a generator covers. The spec review reports a radiative level that means nothing.

## Scope

### In Scope

- [ ] New reference with the radiative level, the place of the correction, binning, backgrounds and normalization (Part B, item 3, proposal 1; D1)
- [ ] Section "Beam-polarization asymmetries" in it (Part B, item 3, proposal 2)
- [ ] Rule `dis.radiative_level_invalid` (Part B, item 3, proposal 3; "Review rules")
- [ ] Cross-test with the convention checker of the EIC profile (Part B, item 3, proposal 4)
- [ ] hep-theory section on QED radiation in generators, and its one-line pointer (Part B, D1; OQ-10)
- [ ] Each `to-verify` statement of item 3 resolved from the full text, or kept marked (Part B, item 3, "Basis")
- [ ] Field-guide row and registration of the reference (Part B, "Constraints from existing rules")

### Out of Scope

- Files of hep-detector, hep-statistics and the profiles; `analysis-design.md`; contracts, vocabulary, versions and the comparison gate (OQ-7).
- The behavior case for this item (WP-I2) and any tool that computes a radiative correction.

## Repository Context

- `skills/hep-measurement/scripts/review_measurement_spec.py`: the rules of WP-A and WP-B are the pattern.
- `contracts/schemas/common.json`: `radiative_level` is type-only, so the rule alone reports a wrong text.
- `skills/hep-detector/references/dis-kinematic-reconstruction.md`: owner of reconstruction methods, purity and stability.
- `skills/hep-theory/references/dis-structure-functions.md`, `skills/hep-theory/references/polarized-dis.md`, `skills/hep-theory/references/nuclear-parton-effects.md`: owners of the formulas.
- `skills/hep-theory/scripts/structure_functions_lo.py`: second implementation of the reduced cross section.
- `profiles/experiments/eic/scripts/check_eic_conventions.py` and `profiles/experiments/eic/tests/fixtures/measurement_spec_positive.json`: read and run, not changed.

## Technical Approach

1. D1 (ownership), D3, OQ-1, OQ-6, OQ-7, OQ-8 and OQ-10 apply.
2. Sources are read in full or in the full relevant sections before a statement is written. A statement without a source is derived on the page's own terms and says so.
3. The rule judges a text only. A value of another type is a schema error, and a missing marker belongs to the validator.
4. The DIS spec of the cross-test is built inside the test module, so the snapshot set does not change.
5. Experiment names stand only in example blocks.
6. Environment: Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1; login node, at most 4 processes. No study and no toys: every expectation is exact.

## Deliverables

- `skills/hep-measurement/references/dis-measurements.md` (to be created)
- `skills/hep-measurement/references/hep-measurement-guide.md`, `skills/hep-measurement/README.md`, `skills/hep-measurement/assets/measurement_spec.template.md`
- `skills/hep-measurement/scripts/review_measurement_spec.py`
- `skills/hep-theory/references/event-generation.md`, `skills/hep-theory/references/dis-structure-functions.md`, `skills/hep-theory/references/hadron-structure-essentials.md` (a link)
- `tests/skills/hep_measurement/test_dis_measurements.py` (to be created)
- Regenerated inventories; `CHANGELOG.md` (an entry under `Unreleased`)

## Acceptance Criteria

Rule, exact:

- Each of an unknown word, `not-applicable`, a wrong case, an empty text and a blank text adds exactly `dis.radiative_level_invalid` (error) to the review of a valid spec, and the verdict becomes `needs-work`.
- `born`, `non-radiative`, `with-radiation` and an absent field add nothing. `unknown` and `not-provided`, listed in `unresolved_inputs`, add only `measurement.input_unresolved`.
- Values of other types and an `observable` that is no object do not crash the review, and the rule does not fire on them.
- Every measurement-spec under the plugin root has the same review with and without the rule.

Cross-test, exact:

- One synthetic DIS spec has exit code 0 in the convention checker of the EIC profile and in the review. With an invalid and with a blank level the review has exit code 1 and this one defect.
- The EIC fixture keeps its review result.

Formulas and numbers, read from the page and recomputed:

- Relative luminosity: the exact shift of the printed formula equals the difference of two direct evaluations of the asymmetry within a relative 1e-9, for raw asymmetries from -0.9 to 0.9 and relative shifts from -0.1 to 0.1. The approximation agrees with the exact shift within a relative (raw asymmetry)^2 + |shift|, which is the condition the page states.
- The shift from a monitor process with its own double-spin asymmetry and the bias from single-spin asymmetries with unequal state luminosities agree with a calculation from the four state yields within the order the page states.
- Reduced cross section: the printed factor times the differential cross section of `structure_functions_lo.py` equals its reduced cross section within a relative 1e-9 at three points.
- Every other printed number is reproduced to its last printed digit.
- The minimum of the true momentum transfer in event-generation.md is reproduced by a scan of the allowed momentum fractions within 1e-3.
- Every JSON example of the page validates strictly inside a valid spec.
- Each test fails on a broken variant of the page or the code (execution log).

Limits:

- Byte allocation: at most 50 net bytes in `SKILL.md` plus the guide (planned: one routing row of 48 bytes, no trim); the new reference below 24,576 bytes; no new size warning.
- Snapshot identical to the branch point for measurement-spec, prediction and dataset-record files.
- Core-hours: none for this card before the review; at most four C2 runs, 60 core-hours in total.

## Validation

- The new test module, the reference, routing, wiring and packaging checks, then the common gates C1 to C13 of the task file.
- `python3 docs/dev/hep-measurement/tools/snapshot_reviews.py`, `record` and `compare`.

## Open Questions

- Risk: `born` is used with different contents in the literature (running coupling, weak corrections). The page asks for the content in words beside the value.
- Risk: a pointer from hep-detector's page would help, but its files are not edited here (D2); reported to the coordinator.
- Stop: a source contradicts a normative statement of Part B, or an existing spec changes its review result.

## References

- `docs/dev/hep-measurement/hep-measurement-task.md`: Part A (A8, WP-G), Part B (D1; item 3; "Review rules")
- arXiv:1302.5058, 2403.10109, 2405.18136, 1206.7007, 2409.03691, 2604.04765, 2607.07811, 2008.02895, 2306.14578, 1906.02740, 1012.1173, 1209.3278, 1503.08935, 2103.05419
