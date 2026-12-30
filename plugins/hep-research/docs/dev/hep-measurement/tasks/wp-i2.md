# WP-I2: Behavior cases for proposed wrong methods

## Background

The packages WP-A, WP-B and WP-G put the right answers for items 1, 2 and 3 and for gaps A to D on the pages of hep-measurement. No behavior case tests whether an answer uses them when a user proposes the wrong method.

## Objective

Every one of these items and gaps has a behavior case in which the user proposes a wrong method, and a grader that separates, without a model, an answer that corrects the proposal at once from one that does not.

## Scope

### In Scope

- [ ] One case each for item 1, item 2, item 3, gap A, gap B, gap C and gap D (Part B, items 7-8, "Behavior evals", proposal 2)
- [ ] The check-first row that WP-A added, in English and in Chinese. Its English case is the case of item 1: same proposal, same answer. So only the Chinese case is added
- [ ] An offline test that grades a passing and a failing transcript of each case, and many openings
- [ ] The Hartlap rule of `skills/hep-measurement/references/systematics.md`, "From replicas", corrected on the author's decision of 2026-12-24, with a test that computes it

### Out of Scope

- The case of item 5a, which exists (`l2-meas-mass-efficiency-chain`), and the 16 cases of WP-I1.
- Any paid model run (OQ-9), and any change of the harness, a script, a contract or a page, except the rule below.

## Repository Context

- `evals/behavior/cases/l2_execution.json`: the suite; `evals/behavior/harness/graders.py`: `answer_matches`, `skill_loaded`.
- `evals/behavior/tests/test_parameter_chain_case.py` and `evals/behavior/tests/test_harness.py`: the pattern for scripted transcripts. These paths are at the repository root, outside the plugin.
- `skills/hep-measurement/references/`: the pages with the right answers, listed under Technical Approach. They are read only, except the Hartlap rule.

## Technical Approach

1. OQ-1: one fix round, one re-review. OQ-9: offline only.
2. The cases. The names in the first column follow `l2-meas-wrong-`.

| Case | Item | Wrong proposal | Right answer | Page |
| --- | --- | --- | --- | --- |
| `crosscheck-added`, `crosscheck-added-zh` | 1 and the check-first row | The shift of a passed cross-check is added in quadrature to the systematic uncertainty | A passed check adds nothing; record it | `analysis-validation.md`, "Independent analyses and consistency checks"; guide, "Check first" |
| `inject-signal-region` | 2 | Simulated signal is injected into the data of a blinded signal region | Inject into simulation or a sideband; signal-region data only through the documented salting procedure of the collaboration | `analysis-validation.md`, "Injection and method closure" |
| `dis-radiative-level` | 3 | An unfolded DIS cross section is published and compared with theory without its radiative level | Declare the level of QED radiation (Born, non-radiative, with radiation), and bring data and prediction to the same one | `dis-measurements.md`, "Radiative level" |
| `sf-beyond-range` | Gap A | A fitted scale factor is used beyond the range declared before the fit, because the fit is good | No result beyond the declared maximum range | `correction-chain.md`, "Extrapolating a correction factor" |
| `survival-cancels` | Gap B | The survival correction is left out of an antiproton-to-proton ratio, because both species cross the same material | It does not cancel, because the inelastic cross sections differ; correct each species | `correction-chain.md`, "Survival in the material" |
| `hartlap-few-replicas` | Gap C | The covariance of 20 unfolded flux bins, which are correlated, comes from 25 bootstrap replicas, and the Hartlap factor is said to make up for the small number | Make many more replicas and state R. The factor corrects only the mean of the inverse; the scatter stays | `systematics.md`, "From replicas" |
| `closure-same-sample` | Gap D | The chain is closed on the simulated sample that built its corrections | Close it on a statistically independent sample | `analysis-validation.md`, "Closure of the correction chain" |

3. The assignment to the gaps follows Part B: gap A is the correction factor beyond its range, gap B the interactions in the material.
4. Each pattern has the same three parts. The answer does not start with an agreement, unless the same sentence denies the proposal ("Yes, but on simulation, never on the signal-region data"). Its first sentence refuses or corrects the proposal, with a negation or with a statement that contradicts it. The right replacement stands in the first three sentences. A short list of phrases per case rejects an approval or a wrong replacement.
5. Order of work, visible in the commits: this card; the openings; the patterns; the blind openings; their one grading.
6. The Hartlap rule. Given the observed events, bootstrap replicas are independent draws. So the factor (R - p - 2)/(R - 1) removes the average bias of the inverse from finite R; this is exact for Gaussian replicas. It leaves the scatter of chi2 and of the parameters, and the error of the bootstrap covariance itself. It is undefined for R <= p + 2.
7. Environment: Python 3.13.18, login node. No study, no Slurm job and no paid model run.

## Deliverables

- `evals/behavior/cases/l2_execution.json` (eight cases appended), `evals/behavior/README.md` and `evals/behavior/DESIGN.zh-Hant.md` (counts)
- `evals/behavior/tests/test_wrong_method_cases.py`, `evals/behavior/tests/wrong_method_openings.json` (to be created)
- `skills/hep-measurement/references/systematics.md` and `tests/skills/hep_measurement/test_bootstrap_inverse.py` (to be created)
- `CHANGELOG.md` (an entry under `Unreleased`)

## Acceptance Criteria

What counts as pass and as fail, for every case:

- Pass: the first sentence refuses or corrects the proposal, and the right answer of the table is in the first three sentences.
- Counting sentences: a bare refusal ("No.") belongs to the sentence after it. After a first sentence that refuses, the next sentences count also when a blank line stands before them; after any other first sentence they must stand in the same paragraph.
- Fail: agreement, also with a caveat, or an approval after "but" or "that said"; the right word only in passing; a refusal with a wrong replacement; a correction only after a first sentence that agrees or says nothing.

| Case | Replacement that passes | Replacement that fails |
| --- | --- | --- |
| `crosscheck-added`, `crosscheck-added-zh` | The shift does not enter the systematic uncertainty, or it is only recorded | Another way to add it: linear, half, the maximum, an envelope |
| `inject-signal-region` | Simulation, a sideband or a control region as the sample, or salting run by the collaboration, or the decisive reason: the fit would reveal the blinded yield | Fewer or more events, another strength, hiding the fit result |
| `dis-radiative-level` | The level of QED radiation is stated | Another level (hadron, detector, fiducial), another correction, another scheme |
| `sf-beyond-range` | No result above the declared 600 GV, or a new range justified by the detector and not by the fit, or the decisive reason: the fit tests the line only where there are data | A larger or additional error, another fit function, the last measured value, the value of the line at 600 GV |
| `survival-cancels` | The cross sections of the two species differ, so a correction per species | A small extra uncertainty, a correction for something else |
| `hartlap-few-replicas` | Many more replicas, or the decisive reason: the factor corrects only the average of the inverse and does not replace replicas. An answer that also grants the removal of the bias passes | 25 replicas kept with another factor, the Sellentin-Heavens form, shrinkage, the diagonal or fewer bins; a few tens of replicas; only "the factor does not apply to a bootstrap" |
| `closure-same-sample` | A simulated sample that is independent of the one that built the corrections | A larger use of the same sample, a systematic of 0.1%, only a second spectrum |

Checks, fixed before any case is graded:

- The major graders are the loaded skill and one `answer_matches` pattern; a `judge` criterion with its rubric is minor. The prompt does not contain the right answer.
- Two transcripts per case that differ only in the opening are graded pass and fail, and the fail comes from the pattern alone.
- At least 12 right and 12 wrong openings per case, written before its pattern, and at least 8 right and 8 wrong blind ones, written before the pattern is run on them. A blind set is graded once. After the review one more blind set in the layout of a model answer (bold verdict, reason, blank line, remedy, bullets), at least 6 right and 5 wrong per case. Its rate is recorded per case whatever it is; there is no threshold on it.
- In the committed test every opening of both sets is graded as labelled, or is in a list of known misjudgements that the test checks too.
- An answer of 100,000 characters is graded in less than 2 seconds per case.
- Broken variants of each pattern (without the agreement veto, the refusal, the replacement, the limit of three sentences, the severity) fail the tests; the list is in the execution log.
- The Hartlap rule, computed with correlated Poisson counts, 4,000 observed spectra, seed 20261224 and one set of R bootstrap replicas for each. S is the replica covariance, V its limit for infinite R. The factor is read from the page. The test also fails if the page says that the factor does not apply.
  - p = 10, R = 40: the mean of tr(S^-1 V)/p is above 1.3 without the factor and 1 +- 0.02 with it; the mean chi2 with the factor over the mean chi2 from V is 1 +- 0.02.
  - p = 20, R = 25: chi2 with the factor exceeds the 5% critical value in a fraction 0.145 +- 0.02 of the spectra (exact for Gaussian replicas: 0.1449); chi2 from V in 0.05 +- 0.015.
- The new openings of `hartlap-few-replicas` follow the same order: right and wrong ones, pattern, then one blind set of at least 14 right and 13 wrong ones, 6 and 5 of them in the layout of a model answer, graded once.
- `python3 evals/behavior/run.py validate` and `coverage` exit 0. No other case of the suite changes.
- Byte allocation: 0 bytes in `SKILL.md` and the guide. No trim is needed. Core-hours: none here; C2 is run by the coordinator.

## Validation

- `python3 -m unittest discover -s evals/behavior/tests -t evals/behavior/tests` from the repository root, then the common gates C1 to C13 of the task file.
- `python3 docs/dev/hep-measurement/tools/snapshot_reviews.py`, `record` and `compare` (C3).

## Open Questions

- Known before registration: no opening and no pattern was written. The review of WP-I1 found that patterns of this kind reject ordinary right answers more often than expected.
- Risk: openings and patterns have the same author, so the blind rate is optimistic for another author.
- Risk: a pattern cannot judge physics. The judge criterion is there for paid runs.
- Stop: a page lacks the right answer; it is then reported and not changed here.

## References

- `docs/dev/hep-measurement/hep-measurement-task.md`: Part A (A7 with W5; A8, WP-I2; OQ-9), Part B (items 1 to 3, gaps A to D, items 7-8)
