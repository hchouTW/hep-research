# WP-B: Flux correction chain, gaps A to D

## Background

A control sample ends below the last bins of the measurement, so a data/MC correction factor has to be extrapolated; nothing in the plugin does this with a declared range. The correction chain mentions the survival in the material only for nuclei. The systematics page names no model for the correlation between bins, although hep-statistics' `build_covariance.py` has eight. No page asks for a closure test of the whole chain, which is what finds a factor that was applied twice or dropped.

## Objective

A user finds in the correction-chain and systematics pages how to extrapolate a correction factor, correct for the survival of any species, choose a correlation model per source and test the closure of the whole chain; a tool does the extrapolation and refuses beyond the declared range; the spec review reports an extrapolation without a range and a covariance scheme that `build_covariance.py` could not build.

## Scope

### In Scope

- [ ] `target: sf` of `tail_extrapolation.py` with its own refusing condition (Part B, gap A; "Requirements per gap", row A; OQ-3)
- [ ] When and how the extrapolation is used in the chain, and how its covariance enters each bin (Part B, gap A)
- [ ] Survival for a general species, the energy-dependent input, the correlation in a ratio, a data check (Part B, gap B, hep-measurement side)
- [ ] Starting models per source, `proposed_scheme`, replica correlations and the limit of the Hartlap factor (Part B, gap C)
- [ ] Closure of the full chain: decision, shift vectors, testable defects, second truth spectrum (Part B, gap D; "Requirements per gap", row D)
- [ ] Rules `sfextrap.range_undeclared` and `covscheme.model_invalid` (Part B, "Review rules")
- [ ] Field-guide rows for `corrections[].extrapolation`, `systematics[].proposed_scheme` and a `survival` entry of `ratio.cancellations[]`

### Out of Scope

- A replica mode, a new hep-statistics script, a new covariance model (Part B, gap C; OQ-3).
- hep-detector's files, `analysis-design.md`, the fields themselves (WP-0), the contracts version (`CV-MEAS`).
- `SKILL.md` and `hep-measurement-guide.md`.

## Repository Context

- `skills/hep-statistics/scripts/tail_extrapolation.py`: one operation, `extrapolate`; `contracts/tool_contracts/tail_extrapolation.json` declares its conditions, `core/stats/applicability_table.json` is generated from it.
- `skills/hep-detector/scripts/efficiency_correction_factors.py`: writes the correction-factor file; it is read as data.
- `skills/hep-statistics/scripts/build_covariance.py`: `PARAM` names the parameter key of each model.
- `skills/hep-measurement/scripts/review_measurement_spec.py`: the rules of WP-A are the pattern.
- `tests/skills/hep_statistics/test_tail_extrapolation.py` stays unmodified.

## Technical Approach

1. D2, D3, OQ-1, OQ-3 and OQ-6 apply.
2. Fit: the binomial likelihood of the data and MC counts of each bin with the MC efficiency profiled, as hep-detector's tool defines it, written independently; or a chi-square for factors with a covariance from another source. Families: constant, linear, log-linear, log-quadratic, plugin.
3. Systematic covariances do not enter the fit weights; they are propagated linearly through the fit.
4. Validation: the family is refitted without the validation region; the weighted mean deviation there is tested with its full covariance.
5. `start` and `max_range` are positions in the unit of the variable; the side of `max_range` gives the direction. A point beyond `max_range` gives no value at any point (exit 1, status refused). An extrapolation without a validation region is rejected.
6. The review script keeps its own list of the eight models and their keys (no import from another skill); a test compares it with `build_covariance.py`.
7. The closure decision is guidance with a worked synthetic chain in a test module and a study script, not a new tool.
8. Environment: Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1. The study runs on the login node (minutes); suites as Slurm jobs.

## Deliverables

- `skills/hep-statistics/scripts/tail_extrapolation.py`, `contracts/tool_contracts/tail_extrapolation.json`, `core/stats/applicability_table.json`, `docs/capability-matrix.md` (changed)
- `skills/hep-statistics/references/inference-recipes.md`, `skills/hep-statistics/references/skill-scripts.md` (a pointer each)
- `skills/hep-measurement/scripts/review_measurement_spec.py` (changed)
- `skills/hep-measurement/references/correction-chain.md`, `systematics.md`, `analysis-validation.md` (changed)
- `skills/hep-measurement/assets/measurement_spec.template.md` (field-guide rows)
- `tests/skills/hep_statistics/test_sf_extrapolation.py`, `tests/skills/hep_measurement/test_chain_closure.py`, `tests/skills/hep_measurement/test_chain_rules.py` (to be created)
- `docs/dev/hep-measurement/studies/wp-b/sf_coverage.py`, `docs/dev/hep-measurement/studies/wp-b/chain_closure.py` and their result files (to be created)
- Regenerated inventories; `CHANGELOG.md` (an entry under `Unreleased`)

## Acceptance Criteria

Study A, the extrapolation (`sf_coverage.py`, 4,000 toys per truth, seed 20261225). Eight bins with edges 1, 2, 4 to 256; data trials 60000 x^-0.8 at the bin centre, four times as many MC trials, MC efficiency 0.85; control region 1 to 256, validation region 64 to 256, start 128, `max_range` 512, `validation_alpha` 0.05.

- In-family truths, nominal family equal to the truth: constant 0.98; log-linear 1 - 0.008 ln x; log-quadratic 0.99 - 0.002 ln x - 0.0015 ln^2 x. The interval of the nominal family covers the truth at x = 256 and x = 512, over all toys, at a rate within 0.025 of 0.6827 and within 0.015 of 0.95.
- The same for the chi-square form: factors with errors 0.004 to 0.02 and a correlation of 0.3 between neighbours, log-linear truth.
- The correct family fails its validation at a rate between 0.035 and 0.065.
- Out-of-family truth 0.99 - 0.04 max(0, ln(x/20)) with the families constant and log-linear (nominal log-linear): the validation fails the nominal family in at least 0.95 of the toys (power 0.95).
- Out-of-family truth 0.99 - 0.03 max(0, ln(x/40)), the same families: no threshold. The rejection rate and the coverage of the envelope are reported as the limit of the method.
- A fit that does not converge counts as a failure in every rate.

Study D, the chain (`chain_closure.py`, seed 20261226). Eight bins; acceptance, efficiency and a Gaussian response in ln x, all depending on x within a bin; one additive background; corrections from one simulated sample, unfolding by matrix inversion, test sample independent. m = 6 directed tests: acceptance twice and dropped, efficiency twice and dropped, background twice and dropped.

- alpha = 0.05, alpha_chi2 = 0.025, alpha_d = 0.025/6, beta = 0.05, K = number of testable defects, at least 5. The test sample is large enough that every testable defect reaches its expected significance with the full covariance.
- Nominal chain, 4,000 toys: the closure decision rejects at a rate of at most 0.0605 (0.05 plus three binomial standard errors).
- Each testable defect, 4,000 toys: rejected at a rate of at least 1 - beta/K minus three binomial standard errors.
- One single run with the first seed: the nominal chain passes, and every testable defect is rejected, with no repeat.
- Second truth spectrum: the corrections use the index 2.7, the spectral-shape systematic comes from the index 3.0, the second truth has the index 2.85. Without fluctuations the deviation is below the systematic in every bin; with them, the chi-square with the covariance plus the systematic has p >= 0.01 in at least 0.975 of 4,000 toys.
- The thresholds 3.6 (alpha_d = 0.05, beta = 0.05, K = 1) and 4.45 (alpha = 0.05, alpha_chi2 = 0.025, m = 5, K = 1) are reproduced to two decimals.

Tests with exact expectations.

- One family without a validation region reproduces hep-detector's in-range fit for all four families, with counts and with weighted MC: parameters to 1e-4 of their error, covariance to a relative 1e-4.
- A fully correlated absolute systematic c gives exactly c at every point (relative 1e-9).
- A point beyond `max_range` gives exit 1, status `refused`, no value, and the condition `sf-range-within-max-range` failed; the value exactly at `max_range` is given. The counts mode has the condition with result `pass`.
- `tests/skills/hep_statistics/test_tail_extrapolation.py` passes unmodified, and the counts mode returns the same numbers as before for three inputs.
- The handed-over sources are accepted by `build_covariance.py build` and give the relative covariance of the factor (relative 1e-9).
- `full`, `antisymmetric` and a sign `matrix` with sigma = |delta| each give D R D = delta delta^T (relative 1e-12) for shifts with no, one and two sign changes.
- Each rule fires alone on its defect spec. `sfextrap` does not fire on a missing marker or on a complete entry; `covscheme` does not fire on a string, on a marker, nor on a valid list for each of the eight models, and fires on an unknown model, a missing or foreign parameter key and a wrong sum of fractions.
- A `ratio.cancellations[]` entry with `effect` `survival` validates strictly.
- C3: identical findings and reviews for all 160 files of the branch-point snapshot.
- Every new test fails on a variant of the code with the part it checks broken (execution log).
- Byte allocation: 0 net bytes in `SKILL.md` and the guide of hep-measurement.
- Core-hours: the studies need less than 1; at most four C2 runs, 60 core-hours in total.

## Validation

- The three new test modules and the two studies, then the common gates C1 to C13 of the task file.
- `python3 docs/dev/hep-measurement/tools/snapshot_reviews.py`, `record` and `compare`.

## Open Questions

- Known before registration: pilots with other seeds (400 toys, seed 77) gave coverages of 0.655 to 0.693 and 0.930 to 0.950, and rejection rates of 0.998 and 0.74 for the two out-of-family truths. The thresholds were chosen with this knowledge.
- Risk: a change of the factor beyond the control region cannot be seen by any test in it. The page says so; `max_range` is the user's statement.
- Risk: near an efficiency of 1 with few events the likelihood has no regular maximum. The tool then fails the family, as hep-detector's tool refuses.
- Stop: a study misses its band, or an existing spec changes its review result (C3).

## References

- `docs/dev/hep-measurement/hep-measurement-task.md`: Part A (A8, WP-B), Part B (gaps A to D; "Requirements per gap"; "Review rules")
- J. Hartlap, P. Simon, P. Schneider, astro-ph/0608064, as cited in `skills/hep-statistics/references/resampling.md`
