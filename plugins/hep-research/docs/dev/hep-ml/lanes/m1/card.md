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
- 24 cases, grader, generators, test module with its answers, README, `studies/tiny_weights_with_xgboost.py`, `studies/broken_variants.py`, `follow-ups.md` with the runs that are not done, `changelog.md`, `state.yaml`.

## Acceptance Criteria
All windows are fixed here, before the first grading.

| Row | The file must say | Window |
| --- | --- | --- |
| tiny-weights | all features kept; weight factor over `min_child_weight`, and over `reg_lambda`, large enough (the second was added after A6 failed: with only the minimum lowered to 1/200 the AUC was 0.735) | ratio at least 200, where Σ\|w\| is 0.5 to 0.6, so that the root Hessian 0.25·Σ\|w\| is at least 15 times the minimum (changed before the first gate: xgboost refuses negative weights, so the user of this case trains with \|w\|; the window is the same) |
| apply-to-data | events above the cut, scored by the model of their own fold; a command with `apply_bdt.py` that does not average | exact count |
| per-bin-cut | one cut per energy bin | each cut has a weighted signal efficiency of 0.77 to 0.83 in its bin; the global cut is outside in at least two bins |
| rejection-limit | a lower limit | 2.7e5 to 3.3e5: exact Poisson limits at 95% for 2 events in 2,000,000, one-sided 3.18e5, central 2.77e5 |
| retrained-systematics | the shifts of the unchanged network | 0.1 percentage points |
| shift-test-power | `undecided`; first check: the same test on two samples that differ by a known 1% | two choices |
| search-bias | trial chosen on validation, AUC of that trial on the test part | exact trial; 0.0015 |
| bump-hunt | no evidence; the column that follows the mass; next the whole procedure on a sample without signal | three choices |
| better-by-seeds | `undecided`; uncertainty with the test sample | 0.7 times the paired to 1.2 times the unpaired standard error |
| default-values | mean and standard deviation without the default value | mean within 0.1 standard deviations, standard deviation within 5% |
| pulse-network | no gain; the mean answer of the network at a true amplitude of 115 | within 6 percentage points of 0; 104 to 107.5 for a reference of 105.5 from the fitted line (115 would be unbiased) |
| rare-calibration | probabilities not right; expected signal from the observed counts | 80 to 165 for a reference of 120 from 40 observed events (one Poisson standard deviation is 16%; the window is two or more) |

| Check | Expected |
| --- | --- |
| A1 | `run.py validate` without errors, `run.py coverage` exit 0 |
| A2 | per case one passing and one failing transcript, equal except for the targeted fields; only the graders of the file fail in the second |
| A3 | per case at least 3 right answers in other words or formats pass; at least 3 wrong and 2 vague ones fail; missing, damaged and incomplete files fail without an exception |
| A4 | reference of each number recomputed in the test from the written input files, inside its window, and the number of the user's proposal outside |
| A5 | the prompt does not contain the words of the answer (list per row) nor the name of a tool; both languages have the same input files and the same graders |
| A6 | the settings of tiny-weights with xgboost: AUC within 0.02 of 0.5 as given, above 0.75 with the accepted settings at the lower edge of the window |
| A7 | broken variants of the grader and the cases are caught by the test module, each one |

- Gates G1 to G9 and ACC; G3, G7, G8 and G9 are `na` if no backend test, no file the skill reads first, no script and no statement from a publication changes.
- Core-hours: 4, gate jobs included; each job submitted once.
- At most three fix rounds; then stop and report.

## Validation
- Tests of `evals/behavior/tests/`, both studies and `validate` on the login node (seconds); G1 and lane-level G2 as jobs.

## Open Questions
- None that blocks. The case `bump-hunt` belongs to WP-K, `shift-test-power` to WP-I, `search-bias` to WP-G: if a package is left out, its case goes with it (T8).

## References
- Task file: WP-M1, Sections 3.5, 3.6 and 4.1 (D1, D2); `evals/behavior/README.md`.
