# Remove the traces of the parked lanes H, K and L and repair the open points of T8 (repair unit FIX-3)

## Background
The lanes H (OmniFold training), K (null and injection tests) and L (quantized model comparison) are parked. Step S1 had registered a stub, a test module, page sections and routes for each. A stub that is never built promises a tool that does not exist. The reviews of lanes G, I, J, M1 and join JN-4 left minor points for T8.

## Objective
No shipped file names a tool of a parked lane or holds a `not-implemented` stub, nothing that a merged lane uses is gone, and every open point of the T8 list is repaired with a test, shown to be done, or left with a reason.

## Scope

### In Scope
- Part A: the three scripts, their test modules, registrations, page sections, routes and shared checks that only these lanes use.
- Part B: the command check of `evals/behavior/harness/graders.py`, the case tiny-weights, the records of lane M1, `sbi_diagnostics.py` (J2-1), `search_hyperparameters.py` (message for a repeated id), the page and help on generated samples (r2-m1), the length of `ml-analysis-training-and-data.md`.

### Out of Scope
- Pages about these methods that are older than the task (33407bfa9). Records below `docs/dev/hep-ml/`.
- Groups in one sample only (after FIX-2). CHANGELOG, README and capability texts of the lanes that were built (T9). Runs with a model.
- `assets/inference.py` until JN-6 has landed: its help names `compare_quantized_scores.py` once.

## Repository Context
- `lanes/s1/`: commit d8136197d made the stubs. `interfaces.md`, I3 and the table of page sections. `lanes/m1/`, `lanes/j/`, `lanes/i/`, `lanes/jn-4/`.

## Technical Approach
1. Remove the files, then every mention found by a search over names, routes and options; write the generated lists again with their tools.
2. A test that no script of hep-ml is a stub, and that every script the pages name exists.
3. Each repair of part B with a test that fails on the version before it; broken variants for the changed lines.

## Deliverables
- The changes, tests, `studies/parked_traces.py`, `studies/broken_variants.py`, `follow-ups.md` (with the way back for each lane), `state.yaml`.

## Acceptance Criteria
Fixed before the first run.

| Id | Check | Expected |
| --- | --- | --- |
| A1 | `studies/parked_traces.py`: search of all tracked files outside `docs/dev/hep-ml/`, `evals/` results and the sections of this task's records, for script names, module names, their class names, options that only these tools have, the headings and anchors of the removed sections, `not-implemented` stubs | nothing, but the one line of `assets/inference.py` until JN-6 is in |
| A2 | The same search on the base | finds the three tools in every registration (control) |
| A3 | Scripts registered in `tools/skill_scripts.json` | three fewer than before, the difference is exactly the three names |
| A4 | The page sections on weak supervision, unfolding and triggers against 33407bfa9 | unchanged by this unit |
| A5 | Routing, wiring, ownership, layering, packaging, naming and inventory checks | no failure that the base does not have |
| A6 | Test modules named in `tests.yml` and `optional_modules.json` | all exist |
| B1 | Command check: every right command of the M1 review 2 (module form, shell variable, `bash -c`, a `;` at the end, short options) | accepted |
| B2 | Its wrong commands: `--fo average`, `echo`, an unknown option, an ambiguous short option, an option without value, another script that gets the name as an argument, `--help` | refused |
| B3 | All answers of `ml_decision_answers.json` | same verdicts as before |
| B4 | The options that the case lists | equal to those of `apply_bdt.py` |
| B5 | tiny-weights: the log states the number of training and test events | half and half, equal to the assumption of the rule; both languages |
| B6 | Report of the settings grid from the stored grid | all 76 accepted points below the bar named |
| B7 | sbi: an unused column with one value per draw, under any name, as array, list column or table with one row per draw | named in `notes`; a column with one value per simulation is not; verdict and exit code unchanged |
| B8 | Split with an id twice in one part | refused, the message names the number, the id and the part |
| B9 | `ml-analysis-training-and-data.md` | at most 24,576 bytes, every table row and number still there |
| B10 | Race of the killed search | the repair of JN-4 is an ancestor and the test counts `all-*.json` |
| V | Broken variants of every changed code line | each one caught |

- Largest input: `sbi_diagnostics.py` reads one unused column at a time; time and peak memory with and without such a column for 20,000 simulations of 500 draws are reported, no limit.
- Gates G1 to G9 and ACC after the last take-in. Core-hours: 6 as a hard limit. At most three fix rounds.

## Validation
- `evals/behavior/tests/`, `run.py validate` and `coverage`, the changed test modules of hep-ml, `tests/skills/test_cli_robustness.py`, `tests/tools/` on the login node in short pieces; G1 to G3 as jobs.

## Open Questions
- The behaviour case `bump-hunt` carries the tag of WP-K. It grades a decision and names no tool; whether it leaves with the parked lane is decided by the orchestrator (`follow-ups.md`).

## References
- Task file: Sections 3.4 (T8), 3.6, 3.8; WP-H, WP-K, WP-L. `lanes/m1/follow-ups.md`.
