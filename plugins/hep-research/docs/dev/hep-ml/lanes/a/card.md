# Fix two scientific defects of the BDT trainer (lane A, WP-A)

## Background
`skills/hep-ml/scripts/train_bdt.py` gives a wrong number with status `ok` in two cases. A1: training weights reach the backend
unscaled, so small weights fall below its fixed hessian limits and no split is made. A2: the Asimov objective evaluates cuts
between events with equal scores, so the row order of the file decides the selected model. A third, separate correction concerns
event numbers above 2^53 and the written form of the event keys. Appendix B of the task file reproduces A1 and A2.

## Objective
A constant factor on all weights, the row order and the written form of the event keys no longer change the result, and a
fold model that learned nothing is reported as `failed`.

## Scope

### In Scope
Four commits, each with its regression tests: class balancing; the rest of fix A1; fix A2; event numbers and key form.
Interface provided: I2 (part of lane A). Interfaces used: none.

### Out of Scope
Ledger entries, advisories, CHANGELOG and VALIDATION (written on the P0 branch; the texts are in this folder); the split of the
script (S2); resampling and further weight options (lane B2).

## Repository Context
Owned files, the only ones edited:
- `skills/hep-ml/scripts/train_bdt.py`
- `tests/skills/hep_ml/test_train_bdt.py`
- `tests/skills/hep_ml/test_train_bdt_extensions.py`
- `skills/hep-ml/references/multivariate-analysis-bdt-nn.md`, section "XGBoost in an analysis"

## Technical Approach
1. `class_balancing`: `none` or `equal-sum`, per fold, training and early-stopping weights only; factors recorded.
2. `training_weight_scale`: `mean-one` or `none`; division by the mean |w| (`math.fsum`), rounding to float32, factor recorded;
   zero or non-finite mean refused; `failed` without a split; warning when the sum of the smaller class is below the limit.
3. `best_asimov` evaluates only at the last event of each group of equal scores; a second function gives cut, s, b and n_eff;
   option `asimov_min_background_neff`.
4. Integers are parsed as integers; one form per key column before both hashes.

## Deliverables
The four commits on `sci-fix/hep-ml-a`; the evidence files of the gates; the record texts for T2 (`records-for-t2.md` and JSON).

## Acceptance Criteria
Tolerances are fixed here before the first run.

- [ ] A1 invariance: both backends, factors 1e-8, 1e-6, 1e-4, 1e-2, 1, 1e3: same selected point, scores equal within 1e-6, unit and
  spread weights. Job study: 60 runs per backend and weight kind (seeds 0 to 59), no failure allowed.
- [ ] A1 starvation: signal to background weight ratio 1e-4 and 1e-5. XGBoost warns or fails; with `equal-sum` its AUC is within 0.015
  of 0.795; scikit-learn is within 0.015 without help and does not warn.
- [ ] A1 negative control, `training_weight_scale: none`. XGBoost: factor 1e-4 `failed`; factor 1e-3 gives the parent's AUC (within
  1e-9) or `failed`. scikit-learn: factor 1e-4 trains, 1e-8 `failed`.
- [ ] A1 analytic: AUC at factor 1e-4 within 0.015 of Phi(sqrt(1.36/2)) = 0.795 (20,000 events: statistical error 0.003; the rest is
  the loss of a finite model).
- [ ] A1 independent: scikit-learn's HistGradientBoostingClassifier called directly on the same folds with unit weights; AUC within
  0.01 of the tool at factor 1e-4.
- [ ] A1 no split: constant features give `failed`, exit 1, and no `run_summary.json`, not even an earlier one.
- [ ] Key form: integer, whole-number float and text-integer keys, single and composite, `.npz` and CSV: identical folds, validation
  parts and scores; leading zeros stay text; integer-key runs equal the parent's.
- [ ] Event numbers: 2^53 + i gives fold (2^53 + i) mod K exactly for K = 2, 3, 4.
- [ ] A2 exhaustive: equal to a brute-force maximum over distinct thresholds, relative 1e-12. In the test: all weak orderings and labels
  up to 5 events, all label sequences and tie patterns up to 7. In the job: all weak orderings and labels up to 7.
- [ ] A2 analytic: s = b = 10,000, all scores tied: Z = 87.90 within 0.005 (the two printed decimals).
- [ ] A2 property: permuted rows give the same Z and cut, exactly.
- [ ] A2 end to end: the two row orders of Appendix B select the same model; Z agrees within 5%.
- [ ] Unchanged: `examples/analysis-to-paper/` output byte-identical; with `--with-bdt` scores and AUC equal the parent's.
- [ ] Every evidence test fails on the parent by an assertion on inputs and keys that the parent has.
- [ ] Only the two approved existing tests change.

## Validation
Oracles, with kind, basis and `expected_from`:

| Fix | Oracle | Kind | Basis | expected_from |
| --- | --- | --- | --- | --- |
| A1 | AUC of two shifted unit Gaussians | analytic | locator | transcribed-formula |
| A1 | HistGradientBoostingClassifier called directly | independent-implementation | third-party | third-party-definition |
| A1 | Scale invariance; `training_weight_scale: none` | invariant; negative control | not counted | general-result |
| A2 | Maximum over distinct thresholds | exhaustive | exhaustive | exhaustive |
| A2 | Z for tied scores with s = b = 10,000 | analytic | locator | transcribed-formula |
| Keys | Integer arithmetic mod K over a range around 2^53 | exhaustive | exhaustive | exhaustive |

Gates G1 to G9 and ACC. Core-hours: 25 (G1 3, G2 16, G3 2, study 4).

### Added after review round 1
The text above is the card fixed before the first run; only this part is new.
- Largest input (A-8): 1,000,000 rows, 4 features, 2 folds, 60 trees of depth 3, objective asimov, 1 core. XGBoost: 33.1 s and 0.77 GB peak
  memory (before the fixes 32.5 s, 0.84 GB); scikit-learn: 16.8 s and 0.72 GB (before 16.6 s, 0.79 GB). Job 0085, commit af39d7fcf.
- Evidence tests (A-2): the row "Every evidence test fails on the parent" holds for the tests listed in `ledger-entries.json`. Six tests are
  regression tests without a parent record: the factor after class balancing (2), the negative controls (2), and two on integer keys that keep
  their folds.

## Open Questions
- None that blocks the work. The maintainer decides whether the commit on event numbers keeps the prefix `sci-fix:`.

## References
Task file: WP-A, Sections 3.5, 3.6 and 4, Appendix B. `docs/maintenance.md`, "Scientific corrections: scope and evidence".
`interfaces.md`, I2.
