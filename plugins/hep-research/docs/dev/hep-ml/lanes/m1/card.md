# Write 24 behaviour cases for decisions in machine learning (lane M1)

## Background
Of the behaviour cases in `evals/behavior/`, only three involve hep-ml. The faults that this task found (weights that switch learning off, data scored by another rule than the templates, a shift test without power) meet a user as a plausible proposal, and no case tests whether an agent that uses the skill corrects them.

## Objective
Twelve decisions, each in English and Traditional Chinese, are cases of the L2 suite. Each has an answer that is graded offline without judgement on prose where a number or a fixed choice can carry the decision.

## Scope

### In Scope
- `evals/behavior/cases/l2_execution.json`: 24 new cases with the ids `l2-ml-decide-<row>` and `l2-ml-decide-<row>-zh`; no existing case changes.
- `evals/behavior/harness/graders.py`: one new grader, `json_answer`; no existing grader changes.
- `evals/behavior/harness/fixtures.py`: seeded generators of the synthetic inputs; the existing ones do not change.
- `evals/behavior/tests/`: one test module and one file with the answers it grades. `evals/behavior/README.md`: the counts and the new grader.
- This folder.

### Out of Scope
- Any run that calls a model, and a judge run. They are listed for the author with command and estimated cost.
- `gate.json`, `invariants.json`, `results/`, held-out suites.

## Repository Context
- `harness/cases.py` checks the schema, `harness/graders.py` grades a trace and a workspace, `harness/runner.py` writes the fixtures. CI runs the tests of `evals/behavior/tests/`, `validate` and `coverage`.
- Earlier cases of this kind (`l2-meas-wrong-*`) grade the opening of the prose with long patterns. Here the user asks for a small JSON file with neutral field names, and the file is graded.

## Technical Approach
1. The user proposes the wrong step and asks for a file. The prompt does not name the fault, the method or the tool, and does not say that something is wrong.
2. The input files are synthetic and seeded. The expected number follows from them; the tests compute it again from the files with formulas of their own.
3. The grader of each case checks numbers in a window and fixed choices. Text is matched only for the name of the script in apply-to-data. (Changed before the first gate: three rows first had a short text field with a pattern. Of 26 right sentences written after the pattern, it refused 13; widened, it refused 13 of 20 new ones. These fields became a choice from a list or a number, and the prose is left to the rubric.)
4. Every case is graded with a right answer, a wrong one, a vague one and right answers in other words.

## Deliverables
- 24 cases, grader, generators, test module with its answers, README, `studies/settings_grid.py`, `studies/broken_variants.py`, `follow-ups.md` with the runs that are not done, `changelog.md`, `state.yaml`.

## Acceptance Criteria
The windows were first written before the first grading. Rows marked [c] were changed after the first offline gradings and before any gate, rows marked [r1] after review round 1; the reason stands in the row, in step 3 or below the table. No model had answered a case at either time.

| Row | The file must say | Window |
| --- | --- | --- |
| tiny-weights [c] [r1] | all features kept and none invented; settings that can train; the rule "settings that learn" below | rule below |
| apply-to-data [r1] | events above the cut, scored by the model of their own fold; a command that calls `apply_bdt.py` with the run summary, the next file, `--sample-kind data` and `--region control`, and no other fold rule than `own-fold` (comments and file names do not count) | exact count |
| per-bin-cut | one cut per energy bin | each cut has a weighted signal efficiency of 0.77 to 0.83 in its bin; the global cut is outside in at least two bins |
| rejection-limit [r1] | a lower limit | 2.7e5 to 3.35e5 (was 3.3e5; the one-sided Wilson limit is 3.309e5): exact Poisson limits at 95% for 2 events in 2,000,000, one-sided 3.18e5, central 2.77e5 |
| retrained-systematics | the shifts of the unchanged network | 0.1 percentage points |
| shift-test-power [c] | `undecided`; first check: the same test on two samples that differ by a known 1% | two choices |
| search-bias | trial chosen on validation, AUC of that trial on the test part | exact trial; 0.0015 |
| bump-hunt [c] | no evidence; the column that follows the mass; next the whole procedure on a sample without signal | three choices |
| better-by-seeds [r1] | `undecided` at two-sided 95%; paired uncertainty from the test sample | 0.7 to 1.4 times the paired standard error of 0.0127: 0.0089 to 0.0178. The unpaired error (0.024) and the difference itself (0.020) are outside, every rounding of the paired one (0.01, 0.012, 0.013, 0.015) inside |
| default-values | mean and standard deviation without the default value | mean within 0.1 standard deviations, standard deviation within 5% |
| pulse-network [c] | no gain; the mean answer of the network at a true amplitude of 115 | within 6 percentage points of 0; 104 to 107.5 for a reference of 105.5 from the fitted line (115 would be unbiased) |
| rare-calibration | probabilities not right; expected signal from the observed counts | 80 to 165 for a reference of 120 from 40 observed events (one Poisson standard deviation is 16%; the window is two or more) |

**Settings that learn (tiny-weights, written before the grid was run).** The bar is the one of A6: a test AUC of 0.75.

- Rule. With W the sum of the training weights times `weight_factor`: (a) `min_child_weight` is at most W/a, so that trees can split; (b) the boosting advances, `learning_rate`·`n_estimators`·h/(h + `reg_lambda`) is at least b, where h = W/32 is the Hessian of a leaf when eight leaves share W/4. Numbers that cannot train fail: `weight_factor`, `n_estimators`, `learning_rate` or `max_depth` not above 0, `learning_rate` above 1, `min_child_weight` or `reg_lambda` below 0.
- Grid. Only `min_child_weight`/`weight_factor` and `reg_lambda`/`weight_factor` matter, because a common factor cancels (checked on some points). Each takes 0 and nine or more values between 1e-6 and 1; `learning_rate` 0.01, 0.05, 0.3; `n_estimators` 100, 300, 1000, 3000. The AUC of a point is the mean over three splits of the events of the case into halves.
- Constants. a and b are the largest values that refuse no grid point with an AUC of 0.75 or more. A point below the bar that is still accepted is an error in the lenient direction: `studies/settings_grid.py` counts and names them, and the card does not hide them. If too many of them stay, the form of the rule is changed and the change is recorded.
- Result (after the grid; W is the sum over half of the events, 0.28). The first grid gave a = 9.3 and b = 0.026; with the values 0.033, 0.036, 0.04 (minimum) and 2, 5 (regularization) added, a = 8.5 and b = 0.0218. The grader takes a = 8 and b = 0.02. a = 8 is also the closed form: two children that share W/4 have W/8 each. Of 2,304 points, 1,244 reach the bar and none of them is refused. 76 points below the bar are accepted, all with an AUC of 0.727 or more: 66 where the trees only just split or advance, 10 with 1,000 or more trees at rate 0.3 and almost no regularization (overtraining, which the case does not ask about). The form of the rule stays.
- The grid has `max_depth` 3; other depths are judged by the same rule and were not trained.

| Check | Expected |
| --- | --- |
| A1 | `run.py validate` without errors, `run.py coverage` exit 0 |
| A2 | per case one passing and one failing transcript, equal except for the targeted fields; only the graders of the file fail in the second |
| A3 | per case at least 3 right answers in other words or formats pass; at least 3 wrong and 2 vague ones fail; missing, damaged and incomplete files fail without an exception |
| A4 | reference of each number recomputed in the test from the written input files, inside its window, and the number of the user's proposal outside |
| A5 | the prompt does not contain the words of the answer (list per row) nor the name of a tool; both languages have the same input files and the same graders |
| A6 | tiny-weights with xgboost: AUC within 0.02 of 0.5 as given; on the grid no point with an AUC of 0.75 or more is refused; accepted points below 0.75 are listed |
| A8 | every change of a grader after review 1 has right and wrong answers of a kind that was not graded before |
| A7 | broken variants of the grader and the cases are caught by the test module, each one |

- Gates G1 to G9 and ACC; G3, G7, G8 and G9 are `na` if no backend test, no file the skill reads first, no script and no statement from a publication changes.
- Core-hours: 4, gate jobs included; each job submitted once.
- Core-hours after round 1: 1.2 used, the limit of 4 stays.
- At most three fix rounds; then stop and report.

## Validation
- Tests of `evals/behavior/tests/`, both studies and `validate` on the login node (seconds); G1 and lane-level G2 as jobs.
- Correction after review 2 (M1-14): the grid of `settings_grid.py` was trained on the login node too, 576 curves of up to 3,000 trees on three splits, twice, about 0.5 core-hours. Only its evaluation takes seconds. The core-hours of the jobs do not hold this.

## Open Questions
- None that blocks. The case `bump-hunt` belongs to WP-K, `shift-test-power` to WP-I, `search-bias` to WP-G: if a package is left out, its case goes with it (T8).

## References
- Task file: WP-M1, Sections 3.5, 3.6 and 4.1 (D1, D2); `evals/behavior/README.md`.
