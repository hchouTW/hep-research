# Join the pulse asset, its page, the network trainer and the weight fix on the same pulses (join JN-5)

## Background
`waveform_regressor.py` (lane P2) was built beside the trainer of lane D1, its page (P1) takes numbers from it, and the normalization of training weights (fix A) was tested on toys of its own. What the lanes hid from each other shows only when they work on the same pulses.

## Objective
The rows of WP-P hold with the installed trainer, the printed numbers of the page hold for the merged code, weights act as the formulas say in both trainers, and the open points of `jn5-todo.md` are done or answered.

## Scope

### In Scope
- New test module `tests/skills/hep_ml/test_join_pulses.py`; its entries in both backend jobs and in `tools/optional_modules.json`.
- `references/detector-signal-ml.md`: the five minor findings of review 2 of lane P1, with its records (`lanes/p1/numbers-used.json`, `sources-and-claims.json`, `studies/`).
- Help of `waveform_regressor.py`: the coverage of the first amplitude when the second pulse can be absent.

### Out of Scope
- First part of the join: H and K, which the task file lists for it, were parked for the budget. Both were built and merged later; their rows are in the History, second part (2026-12-30).
- BDT training files, scoring tools, `inference.py`, `calibration.py`, `training_data.py`; README, capability matrix and CHANGELOG (T9; texts in `texts-for-other-files.md`).

## Repository Context
- `train_classifier.py`, `training_loop.py`, `waveform_regressor.py`, `train_bdt.py`, `make_grouped_splits.py`, `check_split_integrity.py`; `interfaces.md` I7; cards of lanes p1, p2, d1, a.

## Technical Approach
1. Pulses of the generator of P2 go as a table through the splitting tool and the command line of the trainer of D1, and of `train_bdt.py`.
2. Expected values come from closed forms written in the test: optimal filter, posterior mean of a flat and of an exponential spectrum, likelihood ratio of two known shapes.
3. The study of P2 is repeated at the merged commit with four seeds that were never used (21 to 24, convolutional network) and compared with the page.

## Deliverables
- The test module, the repaired page and records, `studies/`, `state.yaml`, `follow-ups.md`, `changelog.md`, `texts-for-other-files.md`.

## Acceptance Criteria
All tolerances are fixed here, before the first run. sigma_F: standard deviation of the optimal filter. SE: statistical error from the test sample. Pulse and samples as in the page, white noise.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| P1 | WP-P "Optimal case" with the MLP of `train_classifier.py --task regression --loss mse`, flat spectrum: resolution over that of the filter, bins at least 3 sigma_F inside | at most 1.10, not below 1 - 3 SE | information bound |
| P2 | WP-P "Shrinkage" with the same run: bias and spread in the last bin of width sigma_F at both edges | within 0.10 sigma_F of the numerical integration | numerical integration |
| P3 | Falling spectrum exp(-A/2) on 0 to 10, weight = 1 / density, given as `--weight-col`; mean of estimate - truth for true amplitudes 2.4 to 5 | posterior mean of the flat spectrum within 0.10 sigma_F, which is a bias below 0.02 sigma_F; without the weights the posterior mean of the falling spectrum, bias -sigma_F^2 / 2, within 0.10 sigma_F | closed form |
| P4 | The run of P3 with all weights times 2^-13, which is exact in binary numbers | predictions equal within 1e-6 relative; RMS error, bias and loss of the summary within 1e-9 relative | exact |
| P5 | WP-P targets, pulse-shape class: two known shapes of one amplitude, distance 1.5 noise units, spread weights. Weighted AUC of the network, of `train_bdt.py` and of the likelihood ratio on the same events | likelihood ratio within 4 SE of Phi(1.5 / sqrt 2) = 0.8556; network at most 0.01 and trees at most 0.015 below it on the same events; neither above it by more than 0.003 | closed form |
| P5b | Direction that the network of P5 has learned. The log odds of its score are fitted, with the event weights, by a straight line in the two whitened coordinates along the difference of the shapes and along the shift of the signal sample. Learned displacement m = 1.5 x slope across / slope along | 0 within 0.10 noise units. Weights of power p give m = 0.8 (1 - p): 0.40 for the square root, 0.80 without weights | closed form, derived below |
| P6 | Fix A on these pulses: weights times 1e-4 in `train_bdt.py`; and the same with `training_weight_scale` none | scores within 1e-6, same AUC within 1e-9; none: `failed`, or an AUC at least 0.02 lower (control) | invariance, control |
| P7 | AUC, RMS error and bias that the tools print against sums written in the test over the scored files | 1e-9 relative for the network; 1e-6 for the trees | by hand |
| P8 | WP-P "Channels" with the commands of the page: `--group-column channel` and `--group-column run`; the trainer runs its split check on both | no channel, or no run, in two parts; every channel of the test part of the run split is in training; both RMS errors in the summaries. Which one is larger is no condition (see W13 of lane P2) | behavioral |
| P9 | Checkpoint of the pulse asset | `load_model` gives the estimates of `estimate`; `inference.py` refuses it with exit 2, a message, no traceback, and writes nothing | behavioral |
| S1 | Every result of the network on the page against the mean of four new trainings at the merged commit | within 5 s sqrt(1/4 + 1/10) + one unit of the last printed digit, s = scatter of the ten seeds of the page | repetition |
| S2 | Coverage of both amplitudes at `second_pulse.probability` 0.5, targets amplitude and second_amplitude, seeds 21 to 24 | the numbers go into the help; no condition. Known before: 75.5% and 73.8%, and 82% | - |
| R1 | `check_records.py` of lane P1: whole rows and phrases. The exchanged rows, columns and values of finding n1 | each gives exit 1; the page exit 0 | record |
| R2 | Page: findings n2, n3, n4 as worded in the review; 1.5 to 2 KB shorter (n5) | text, tested for n2 to n4 | review |

- Derivation of P5b, written before the change of the test and before any run of it. Across the difference of the shapes the background is N(0, 1) and the signal sample N(0.8, 1), with the weight w = exp(0.32 - 0.8 u). The weight w^p turns the signal into N(0.8 (1 - p), 1), and the best log odds of two Gaussians of unit covariance have the slopes of the difference of the means: 1.5 along, 0.8 (1 - p) across. Statistical error for 10,000 training pulses per class: variance of the weighted mean of the signal e^0.64 (1 + 0.64) / 10,000, of the background e^0.25 / 10,000, together 0.021. The tolerance 0.10 is 4.8 of these errors and a quarter of the effect of the square root. The AUC cannot serve: the square root lowers it by 0.008 only, inside the tolerance of P5.
- Broken variants that must be caught: weights left out of the regression loss, of the classification loss (there also their square root), and of the metrics; |w| divided away wrongly (loss not normalized); no normalization in `train_bdt.py`; the generator leaks the truth into a sample; the edge without the integration; composite key instead of the channel; the changed sentences of the page and of the help taken back; every record change of R1.
- Test sizes: at most 60,000 training pulses per run, for P1 and P2 200,000 as in the study of lane P2 (see History); the module at most 3 minutes on one core.
- Gates G1, G2, G3 (torch part; the BDT part rests on the merge train, and the new module runs with xgboost in G2), G4 to G9, ACC.
- Core-hours: 6, hard limit 10.
- At most three fix rounds; then stop and report.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_join_pulses tests.skills.hep_ml.test_lane_p1`; `studies/broken_variants.py`; `studies/page_numbers.py`; `lanes/p1/studies/check_records.py`; G1 to G3 as Slurm jobs.

## History
- First run of the test module (5b98723d7 plus the uncommitted module, login node): every row met except P2. With 60,000 training pulses, 25 epochs, the spread in the edge bins was 0.78 sigma_F, expected 0.56 +- 0.10; the bias was met. Pilots after it, one seed each, spread at the lower and upper edge: 60 epochs 0.68, 0.68; twice the width with batches of 256 and rate 0.01 0.57, 0.64; 200,000 pulses with 25 epochs 0.61, 0.57. Taken: 200,000 pulses, the size of the study of lane P2. The tolerance is unchanged. The page says the same of its own network ("the edges need the most training pulses").
- P5, P7 (trees), P8 and P9 stopped in that run at wrong names of output fields and options in the test; no condition changed.
- P5 made stricter before the gates: in the first version the weights did not depend on the class, so a trainer that ignores them would have passed. Now the signal is drawn around a displaced mean and the weights correct it (AUC without them 0.825). Tolerances unchanged.
- P9: the RMS error of the reloaded model is compared with the report of the run too.
- Review round 1 (bff8fa415, three minor findings). j2: P5b added; P5 itself is unchanged. j1: the page says how to train on recorded pulses. j3: the settings of the examples on the page are compared with the asset. The integration branch was taken in first. Core-hours: at most 9 in all (rule 1.5 times 6).
- P5b in its first run: met. After it, five training seeds each on the same table (login node, nothing changed afterwards): 0.03 to 0.04 with the weights, 0.41 to 0.43 with their square root (closed form 0.40), 0.79 to 0.81 without weights (0.80). In the broken variants only the training loss changes, and the best epoch is still chosen with the right weights: 0.41 and 0.66.

- 2026-12-30, rows of WP-H and WP-K, after both lanes were merged. They are counted rows of those lanes, run with the trainers in use, and are not repeated here. Their numbers were compared with the result files in review 3 of this join; the reviews of the two lanes do not name each row as read:
  - WP-K "Valid method" (row V1 of lane K, `train_bdt.py`, 500 null and 500 reference runs, seed 30101): met. KS p of the calibrated p-values 0.158 (at least 0.01 asked), spread before the calibration 1.114, width of the reference 1.097, verdict `passed`.
    Its second half, a pooled cut at depth 1 is `inconclusive`: row V2 was met with its seed (30102, 500 runs, reason `fold-offset`), but one of five other seeds gave `failed` in review 1 of lane K. V2b and V2c replaced it (`lanes/k/studies/one-cut-result.json`), both met:
    0 of 6 seeds `failed` or `passed`; of 1,000 redrawn tests each with 100, 200 and 500 runs none was `failed` or `passed`.
  - WP-K "Sculpting" (row S of lane K, 100 runs, seed 30105): met. Verdict `failed`, reason `sculpting`; 22% of the p-values below 0.05, 99% lower limit 13%.
  - WP-H with XGBoost, the rows of the task file (`lanes/h/studies/result.json`), all met: Closure A1 and A2, Gaussian B1, Binned limit C1, Acceptance effects D1, Coverage study E1 (200 toys at 3 iteration counts, a study without a coverage claim).
  - WP-H with XGBoost, rows that lane H added: X1 not met (13 of 20 `ok` in one of ten cases, 14 asked; `feature-result.json`); X2 not met with the later rule for small simulations (218 of 371 good results lost, 59%, 35% allowed; 0 of 153 `ok` beyond
    tolerance; `size-rule-result.json`). Before that rule X2 was met (80 of 371 lost, 22%; 7 of 298 `ok` beyond; `feature-result.json`). Reviews 4 and 5 of lane H: the conditions were at fault. X1 has no `ok` beyond tolerance.
  - WP-H with PyTorch: Closure A2-torch and Gaussian B1-torch met (`result.json`); Acceptance effects D1-torch below. Of the added rows X1-torch (18 of 20 `ok`, all 20 within tolerance) and W1-torch met.
  - WP-H with PyTorch, not run, by the ruling of review 3: Binned limit, since the row defines its classifier by trees (200 trees at rate 0.1); Coverage study, since it is a record without a claim and one backend is enough.
  - After the merge the modules of both lanes ran in train 34 (all parts passed).

- 2026-12-30, row D1-torch, asked for by review 3 (JN5-3-M1): WP-H "Acceptance effects" with the PyTorch classifier. **Everything in this entry was written and committed before the first run of it, and is not changed afterwards.**
  - Toys: those of row D1 of lane H (`omnifold_study.py`, `unmatched`) with `backend` torch. 5 toys, seeds 455,000 to 455,004, never used before. Per toy 20,000 simulated events of N(0, 1) and 20,000 of the truth N(0.3, 0.9), smearing 0.5,
    efficiency 0.5 to 0.9; fakes "learned" (a fixed number per matched event at equal r) or "prior" (a fixed density). Six cases: both kinds of fakes, each with the lost events declared "learned", "prior", and with lost and fake events left out.
  - Network: the settings of A2-torch and B1-torch, which are the defaults of the tool: hidden_dim 64, epochs 30, learning_rate 0.002, batch_size 1024, weight_decay 0.0001, patience 5, validation_fraction 0.2; 5 folds, 1 member, 5 iterations, no closure run.
  - Expected: yield and mean of the unfolded sample after each of the 5 iterations from the update rule integrated on a grid (`density_iterations`), as in D1.
  - Condition 1, all cases and iterations: |mean over the toys - expected| at most 0.02 + 3.5 errors of five toys. 0.02 is what B1-torch allows, twice the allowance of the trees, as A2-torch (0.01) allows twice that of A2 (0.005).
    The errors are twice those that the 20 toys of D1 gave (`h/studies/result.json`), fixed in advance, since five toys give their own scatter only to 35%. The limits are 0.025 to 0.032 for the yield and 0.029 to 0.041 for the mean.
  - Condition 2, lost and fake events left out: the yield after 5 iterations is wrong by at least 0.08, as in D1 (expected 0.13 and 0.11).
  - Condition 3, all declared and the lost events "learned": after 5 iterations the yield is within 0.03 and the mean within 0.04 of the truth. D1 has 0.02 and 0.03; the difference is the larger allowance. Expected from the integration: at most 0.008 and 0.018.
  - What it can see: `acceptance_torch.py check` puts the integration of a wrong treatment in the place of the toys. Fakes exchanged, lost events exchanged, and effects left out are each refused in all four declared cases.
  - Runs whose verdict is not `ok` are compared too, as in D1, and counted. A run that does not finish makes the row not met. One run only: if it is not met, that is the result.
  - Hours: one toy with seed 455,900, which is not part of the row, is timed first and its numbers are not printed. Above 0.7 core-hours for the row nothing is run.

- Result of D1-torch, one run at 11b4c4d59 (`studies/acceptance-torch-result.json`): **met, all six cases.** Nothing in the entry above was changed after it.
  - Condition 1: largest difference to the integration 0.007 in the yield (limit there 0.031) and 0.010 in the mean (limit 0.032); no value uses more than 0.32 of its limit.
  - Condition 2, left out: the yield is wrong by -0.134 (fakes "learned") and -0.113 (fakes "prior"), the mean by +0.088 and -0.106.
  - Condition 3, declared, lost events "learned": yield off by 0.000 and +0.004, mean by -0.004 and -0.017.
  - 15 of 30 runs did not have the verdict `ok`; all finished and were compared. 10 are all runs with the effects left out: there the simulation has fewer events than the measured sample, which the size rule refuses. The other 5, one per toy,
    are runs with fakes "prior" that fail the tests at detector level, two of them also not converged (last change 0.0232 and 0.0202, limit 0.02); the record does not name which of the two cases with these fakes. With both groups at the weight of the prior the result is off by construction (see D1 of lane H).
  - Core-hours: 0.16 for the job, and 0.07 on the login node for the timing toy (240 s).

## Open Questions
- None that blocks.

## References
- Task file: "Joins", WP-P, Sections 3.5, 3.6, 4.2; `lanes/p1/card.md`, `lanes/p2/card.md`, `lanes/a/card.md`; the review of round 2 of lane P1.
