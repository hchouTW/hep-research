# WP-A: Cross-checks, injection tests and null tests in the measurement design

## Background

hep-statistics computes the significance of a cut variation, the correlation of overlapping samples, split consistency, family corrections and the spurious-signal test. hep-measurement does not say which check answers which question, how a check is recorded, or what to do with its outcome. No tool gives Barlow's bounds for two methods on the same data, and none turns the output of the first two tools into the input of `split_consistency.py`.

## Objective

A user who plans a cross-check, an injection test or a null test finds in one place which tool to run, what to record in the spec and what to do with the result, and the spec review reports the two common mistakes: a passed check added to the systematic uncertainty, and a plan without a threshold.

## Scope

### In Scope

- [ ] Section "Independent analyses and consistency checks" (Part B, item 1, proposal 1)
- [ ] `compare_analyses.py` with the modes `bounds` and `convert` (Part B, item 1, proposal 2)
- [ ] Rules `crosscheck.passed_folded_into_systematic` and `crosscheck.disposition_mismatch` (Part B, item 1, proposal 3; "Review rules")
- [ ] Check-first row on passed and failed cross-checks (Part B, item 1, proposal 4)
- [ ] Section "Injection and method closure" with four kinds of test and two cosmic-ray examples (Part B, item 2, proposals 1, 3 and 4)
- [ ] Rules `methodval.injection_plan_missing` and `methodval.threshold_missing` (Part B, item 2, proposal 2; "Review rules")
- [ ] Null-test list (Part B, item 4, "Null-test list")
- [ ] Field-guide rows for `cross_checks[]` and `method_validation_plan[]`
- [ ] README: the "8 KiB" statement and the script count (Part B, "Constraints from existing rules")

### Out of Scope

- Any hep-statistics tool, note or family correction (main has them).
- The fields themselves (WP-0) and the contracts version (`CV-MEAS`, merge preparation).
- The JSON template, the rules of WP-B, WP-E and WP-G, and the behavior cases (WP-I).

## Repository Context

- `skills/hep-measurement/scripts/review_measurement_spec.py`: `era_findings` and `coupled_findings` are the pattern of the new rule functions, each with its toggle in `draft`.
- `skills/hep-statistics/scripts/cutflow_stats.py`, operation `variation`, and `core/stats/poisson_bootstrap.py`, operation `covariance`: the two sources of `convert`; both report their preconditions in `assumption_ledger`.
- `skills/hep-statistics/scripts/split_consistency.py`: the consumer.
- `tests/skills/hep_measurement/test_coupled_backgrounds_m4.py`: the pattern of the rule tests.

## Technical Approach

1. OQ-1 (one fix round, one re-review) and OQ-2 (no hep-statistics note) apply. D3: no version change.
2. `compare_analyses.py` reads JSON files and loads no code of another skill. It uses the standard library only.
3. `bounds` needs the Cramer-Rao error sigma_0. Without it the run is incomplete (exit 3); a sigma_0 above sigma_1 or sigma_2 is refused (exit 1). The difference is given in units of both bounds, without a verdict.
4. `convert` copies the covariance of a Poisson-bootstrap output. A `variation` output states sigma_diff, not a covariance: the cross term is (V_nominal + V_variation - sigma_diff^2)/2, the only value that returns the stated sigma_diff.
5. `convert` refuses (exit 1) an output with a failed precondition in its ledger, also one the user overrode. The entry `shift-consistent-with-statistics` is the outcome of the test, not a precondition. A precondition that was not checked is passed on as a warning.
6. Environment: Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1. Static checks and short tests on the login node; suites as Slurm jobs.

## Deliverables

- `skills/hep-measurement/scripts/compare_analyses.py` (to be created)
- `skills/hep-measurement/scripts/review_measurement_spec.py` (changed)
- `skills/hep-measurement/references/analysis-validation.md`, `hep-measurement-guide.md`, `review-and-artifacts.md`, `systematics.md` (changed)
- `skills/hep-measurement/assets/measurement_spec.template.md`, `skills/hep-measurement/README.md` (changed)
- `tests/skills/hep_measurement/test_compare_analyses.py`, `tests/skills/hep_measurement/test_validation_plan_rules.py` (to be created)
- `tests/skills/hep_measurement/test_cli_contract.py`, `tests/skills/test_cli_robustness.py` (entries for the script)
- Regenerated: `docs/reference-inventory.json`, `docs/reference-inventory.md`, `tools/skill_scripts.json`
- `CHANGELOG.md` (an entry under `Unreleased`)

## Acceptance Criteria

- `bounds`, known case: sigma_1 = 5, sigma_2 = 13, sigma_0 = 3 gives the bounds sqrt(160) - 4 and sqrt(160) + 4 to a relative 1e-12.
- `bounds`, limit: with sigma_1 = sigma_0 the two bounds are equal bit for bit, and equal sqrt(sigma_2^2 - sigma_1^2) to a relative 1e-12.
- `bounds`, independent check: 200 pairs of unbiased linear estimators on the same 6 Gaussian observations (seed 20261224), whose sigma_0 and sigma_Delta are known in closed form: every sigma_Delta lies within the bounds (relative slack 1e-9).
- `convert`, Poisson bootstrap: every variance and cross term equals the source covariance bit for bit.
- `convert`, variation: V_a + V_b - 2 C equals the stated sigma_diff^2 to a relative 1e-12, and for a subset C equals the variance of the full sample to a relative 1e-12.
- `split_consistency.py` accepts both converted files (exit 0) and its pair chi2 equals the square of the source's z to a relative 1e-9.
- `convert` refuses each output with a failed precondition: sigma_sub not above sigma_full, and a covariance with an override that lifted a failure.
- Each of the four rules fires alone on its defect spec. For all 9 pairs of an in-vocabulary `outcome` with a disallowed `disposition`, exactly one `crosscheck.*` rule fires; for the 6 allowed pairs and for missing markers none does.
- `methodval.*` do not fire on `measurement_v26.json`, nor on a threshold that is a missing marker.
- C3: identical findings and reviews for all 160 files of the branch-point snapshot.
- Every new test fails on a variant of the code with the part it checks broken (execution log).
- Byte allocation: at most 150 net bytes in `SKILL.md` plus the guide. Measured draft: 492 bytes added (one check-first row, one script line), 356 trimmed, net 136, quick load 25,472 of 25,600. The trimmed details stay in the scripts' help and go to `review-and-artifacts.md` and `systematics.md`.
- Core-hours: no study; at most four C2 runs, 60 core-hours in total.

## Validation

- The two new test modules, then the common gates C1 to C13 of the task file.
- `python3 docs/dev/hep-measurement/tools/snapshot_reviews.py`, `record` and `compare`.

## Open Questions

- Risk: a trimmed phrase of the guide is pinned by a test. The suites show it; the trim is then replaced, not the test.
- Risk: the thresholds quoted from the three ATLAS papers are examples, not defaults. No rule or script contains them.
- Stop: an existing spec changes its review result (C3).

## References

- `docs/dev/hep-measurement/hep-measurement-task.md`: Part A (A8, WP-A), Part B (items 1, 2 and 4; "Requirements per gap", row 1; "Review rules"; "Constraints from existing rules")
- R. Barlow, hep-ex/0207026, Sec. 4 (full text read)
- ATLAS, arXiv:1606.03833, arXiv:1707.04147, arXiv:2202.00487 (the spurious-signal paragraphs read in the full text)
