# Join the BDT chain: split, train, apply, check (join JN-1)

## Background
The split tool (O2), the trainer (B2, C2), the scoring tool (C1) and the reader (O1) were built against fixtures of each other. A training with events without a group (`--null-group-policy own-group`) cannot be applied at all, and the reviews left small faults on a list.

## Objective
The rows of WP-C and the row "Folds" of WP-B hold with the real output of all sides, no training event is scored by a model that saw it, and every item of the list is repaired with a test or answered with a reason.

## Scope

### In Scope
- New tests: `tests/skills/hep_ml/test_join_bdt_chain.py` (with xgboost) and `tests/skills/hep_ml/test_join_bdt_chain_formats.py` (Parquet, ROOT); their entries in the backend job and in `tools/optional_modules.json`.
- `scripts/apply_bdt.py`: events without a group, the statement for group names alone, the tolerance for event keys and ids, the expected flagged fraction. `assets/table_reader.py`: one optional argument for nulls in a group column.
- `assets/bdt_folds.py`: the manifest of the user is never overwritten. `assets/bdt_weights.py`: no refusal for a validation part that nothing uses.
- `scripts/check_split_integrity.py`, `scripts/make_grouped_splits.py`: the three minor findings of review 2 of O2, and a huge number in a record. `scripts/check_training_inputs.py`: the four minor findings of review 3 of O1.
- The pages of these tools, and tests in the modules of the lanes.

### Out of Scope
- `scripts/train_bdt.py`, `assets/bdt_inputs.py`, `assets/bdt_backends.py` (lane F2), `assets/bdt_evaluation.py` (lane B1), `scripts/score_systematics.py` (JN-2). What they need is written down for JN-7.

## Repository Context
- `interfaces.md`: I1, I2, I3, I4, I9. The lanes' own test modules hold the fixtures.

## Technical Approach
1. Run the chain with the installed programs on SYNTHETIC toys. Count from the manifest of the split tool alone which event is in which fold; show by a second training with changed events of one fold that the model of this fold does not depend on them.
2. Each repair: a test that fails on the parent, then the change, then a broken variant.
3. An event without a group is the group `<null>:ID` in the manifest. The scoring tool forms the same name from the same id column, so the rule of the manifest gives a training event its own fold and a new event a fold by the same rule. Without that column, or for a training without such events, the call is refused and names the way out.

## Deliverables
- The tests and repairs; `studies/broken_variants.py`; `state.yaml`, `changelog.md`, `todo-answers.md`.

## Acceptance Criteria
All tolerances are fixed here, before the first run.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| C1 | Identity: training sample through `apply_bdt.py`, hash manifest of one and of two group columns, early stopping on | id, fold and score equal `scores.csv` as text; 0 differences | other tool |
| C2 | Not seen: fold in the output against the manifest of the split tool; score against the saved model of that fold, xgboost alone; training repeated with other values for all events of fold j | 0 events in another fold; scores equal exactly; the file of model j is byte-identical and the others change | manifest, xgboost, intervention |
| C3 | Round trip: new runs, data and simulation; fold against `hashlib` | 0 differences | closed form |
| C4 | `--id-column event`: training events with another run number | refused, exit 1, count exact; unchanged sample accepted | behavioral |
| C5 | Leakage: average of simulated training events refused (exit 1); data events with the same numbers accepted for a run declared as trained on simulation | exit codes | behavioral |
| C6 | Unknown groups with a run-based manifest without a hash: 4,000 new events against 4,000 out-of-fold scores, no shift | Kolmogorov-Smirnov p > 0.001; fold of every new event = SHA-256 of its key mod K | closed form |
| C7 | Key types: training sample written with float run numbers, as CSV, `.npz`, Parquet, ROOT | folds and scores identical as text; mixed keys rejected, exit 2 | behavioral |
| C8 | Bias shown: 2 folds, depth 6, 300 trees, 8,000 training events, target 10%, cut from 100,000 independent signal events, tested on another 100,000 | own fold within 3 standard deviations of both samples; average more than 10 below | independent events |
| C9 | Wrong model: one byte changed gives exit 1; a moved run folder gives the same scores | exact | behavioral |
| F1 | Folds: leaky and altered hash manifests refused; hash manifest of 40 runs, and 10 signal-only and 10 background-only groups in 5 stratified folds, accepted; validation groups by the written rule with `hashlib` | no group in two parts of any fold; exact | closed form |
| N1 | Null groups, `own-group`, one and two group columns, CSV, `.npz`, Parquet, ROOT where the format has them: identity; new events with and without a group | 0 differences; fold = rule of the manifest on `<null>:ID`, exact | closed form |
| N2 | Null groups: id column missing; training without null groups (`drop`); a training event that lost its group | exit 2, 2 and 1, message names the way out, nothing written | behavioral |
| S1 | Every accepted manifest of the chain passes `check_split_integrity.py --strict`; so does the manifest that the run wrote | exit 0 | other tool |
| R1 | Group names alone: statement on stderr and in `not_checked` when `compared_by` is `["group"]`, absent when an id is compared | text | review |
| R2 | Event keys and ids that are time stamps: 100,000 new stamps in the period of 1,000 training stamps, microseconds | accepted (round 2: judged over seeds, R5); before the change rejected. Single-precision copies of the training stamps still rejected | by hand |
| R3 | Manifest of the user at a path that the run writes, also through a link | exit 2, file unchanged byte for byte; the same manifest elsewhere is accepted | behavioral |
| R4 | `class-only` with groups: 60 tables with 5 flags per run that have no relation to the class, 8, 12, 20 and 40 one-class runs | no finding in any; a variable that varies within a run and is filled in one class only is a finding also with 2 runs | by construction |

### Round 2, limits fixed before its first run

After a pilot with 4 seeds, which had no near miss in the burst case, only the sizes of that case were changed: with 1,000 training stamps the training holds two events of one burst, so `t` is tiny and nothing is tested.

After the first full run (commit 34f76648d, no refusal in 700 samples) the rule for rounded forms was made stricter and the whole-second case was added: single precision has a spacing of
128 s at present-day stamps, so whole seconds can equal the rounded form of a training stamp by chance, with nothing beside it. A form now counts only where its spacing is at most the smallest step.

Second full run (commit b98482b12): R5 failed for one case, bursts 100/100,000 in whole seconds, with 35 refusals in 100; all other cases had none. Events of one burst then have one name, so the
new names are never within `t` of each other and estimate 2 sees no bursts; the study had also dropped the repeated names. Now repetitions count as near pairs when the new names are coarser than `t`,
except when most new names are near misses, as in a copy of the training sample; the study keeps the repeated names. The limits are unchanged.

Third full run (commit b1e2c608c, the same cases, seeds and limits): R5 passed, no refusal in 700 samples and none in the same 700 in whole seconds; near misses in 13, 54 and 15 of 100 for the uniform cases.
R6 passed. The rule was changed after the failure in the second run, on the same case and seeds; so for that case this run is a check of the repair, not an independent test.

Names of events that are nearly a training number (R2, R5, R6). `t` is 0.001 of the smallest step between the `n` training numbers, `m` the number of new names.

- **What chance gives.** For stamps that are uniform over a period T the smallest step is about T/n^2, so about 2 t m n / T = 0.002 m/n training numbers have a new one within t: 0.2, 0.8 and 0.16 for the three sizes of R5. Within runs or spills the density is higher than m/T and this formula is too small. So it is not used; two estimates from the sample replace it:
  1. *Beside.* Within half a step (500 t) of a training number lies no other one. With an even density over this short range each number there is within t with probability 1/500, whatever the runs and spills do. The count of near misses given all numbers within half a step is binomial with share 1/500.
  2. *Among themselves.* Events in bursts can be closer than any even density says. If new and training events come from one process, there are 2 n m pairs across for every m^2 + n^2 within the samples; the training has none within t by the choice of t. So the near misses, given them and the near pairs of the new names, are binomial with odds 2 n m / (m^2 + n^2).
- **Limit.** Refused when both give a probability below 1e-4 for at least as many near misses. Otherwise the count, examples and the larger expectation are a warning and stand in `not_checked`. One near miss is never refused (its probability is at least 1/500). A number equal to a training number in another spelling is refused at once, as before.
- **What is given up.** A few training events with noise in their names among many new ones are a warning only; so is a sample of fewer than about 14 names when the training has as few.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| R5 | Honest new stamps, 100 seeds for each case: uniform with n/m = 1,000/100,000, 1,000/400,000, 5,000/400,000; milliseconds; spills (5 s every 100 s); bursts (three events within 0.3 ms on average, 100/100,000 and 300/300,000); each also with the new stamps cut to whole seconds | at most 1 refusal in 100 for every case; the uniform cases with near misses in at least 5 of 100 samples, else the check says nothing | simulation of known origin |
| R6 | The training names with noise of up to 0.0009 of the smallest step, all of them alone and all of them among the new stamps of R5, 100 seeds; 50 of them alone. Samples whose noise is below the resolution of the stamps do not count. Among bursts chance hides the noise, so there only the first and the last | refused in all | by construction |

- Repairs without a row here have a test each; the list is in `todo-answers.md`.
- Every changed line that decides something has a broken variant that a named test kills, and an unchanged copy passes.
- A call that worked in the parent still works, except: a manifest that would be overwritten (R3).
- Gates G1 to G9 and ACC. Core-hours: 15 (G1 1.5, G2 6, G3 1.5, variants 2, repeats the rest).

## Validation
- The two new modules, the modules of the changed tools, the broken variants, and G1 to G3 as Slurm jobs.

## Open Questions
- None that blocks.

## References
- Task file: Joins, WP-B "Folds", WP-C, WP-O, D1. Reviews: C1 round 4, B2 round 1, O1 round 3, O2 round 2.
