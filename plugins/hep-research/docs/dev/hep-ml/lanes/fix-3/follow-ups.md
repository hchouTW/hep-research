# Notes and follow-ups of unit FIX-3

## How a parked lane comes back

Commit 16d25efa7 took out the stubs, test modules, registrations, page sections and routes of H, K and L together.

1. On the branch of the lane (new for H and K; `task/hep-ml-l` for L): `git revert --no-commit 16d25efa7`; keep `lanes/fix-3/`, which the commit touches too.
2. Take out again what belongs to the two other lanes: script, test module, its names in `.github/workflows/tests.yml`, `tools/optional_modules.json`,
   `tests/skills/test_cli_robustness.py`, `docs/capability-matrix.md`, CHANGELOG, README of the skill, page section and route. The table says what is whose.
3. Expect conflicts in the module lists, the README counts and the generated lists: take the present text, add the lane, and run `tools/skill_scripts.py`,
   `tools/reference_inventory.py` and `tools/capability_map.py --write`.
4. `studies/parked_traces.py` with the two other tools must find nothing. `tests/skills/hep_ml/test_interfaces.py` refuses a stub, so the tool and its
   registration come in together.

| Lane | Script and test module | Page section and route | Also |
| --- | --- | --- | --- |
| H | `omnifold_train` | "OmniFold training tool" in `ml-analysis-training-and-data.md`; row "Reweighting and ML unfolding" of `ml-analysis.md` | extras of xgboost and torch: both backend jobs |
| K | `weak_supervision_tests` | "Null and injection tests" in `ml-analysis-training-and-data.md`; row "Anomaly detection and weak supervision" | backend job of xgboost |
| L | `compare_quantized_scores` | "Comparing a quantized model" in `ml-analysis-validation-and-deployment.md`; row "Validation"; link in the section "Deployment" of `detector-signal-ml.md` | `score_pair_problems` with its test and the fixture `scored_sample_other_tool.csv` (I3); the help of `assets/inference.py` |

L is built on its branch: revert there after the integration branch is taken in, then keep its own versions of script, test and page section.

## Points of the T8 list

| Point | State |
| --- | --- |
| M1-10, M1-11 | Done. A command that runs another script first and `apply_bdt.py` after it still passes (`lanes/m1/follow-ups.md`) |
| M1-12 | Done: `train.log` states 2,000 training and 2,000 test events; the model answers and the note say 0.28 for the training half |
| M1-13 | Done: the report from the stored grid names all 76 |
| M1-14 | Done: one line in the card of M1, `core_hours_login_node` in its state |
| G, killed search | Was done in JN-4: 8ac3f68c7 is an ancestor; loop and `before` count `all-*.json` |
| J2-1 | Done as a note. No reason for `inconclusive`: columns such as the log-probability of the draws have this shape too |
| Page of 25.8 KB | Done by a split: `hyperparameter-search.md`, text unchanged |
| JN-4, id twice in one split | Done |
| I, r2-m1 | Done on the page and in the help |
| I, r2-m2 | Not done in `ACC.txt`: it is the evidence of another lane that the driver points to. The reason stands in the driver, in `lanes/i/state.yaml` and now in `lanes/i/follow-ups.md` |
| I, r2-m3 | Recorded in `lanes/i/follow-ups.md` |
| I, groups in one sample | Left out: needs FIX-2 |

## Open

- **Case `bump-hunt` (tag `package:WP-K`).** Not removed. `lanes/m1/follow-ups.md` lists what goes "if WP-K is left out", and the task file drops cases with a
  *dropped* package; K is *parked*. The case grades a decision, names no tool, and the page it rests on (weak supervision, "no false bump") is older than the task.
- **`assets/inference.py`, line 64** names `compare_quantized_scores.py`. The file belongs to JN-6; the name goes after the take-in, with `KNOWN` in `studies/parked_traces.py`.
- `sbi_diagnostics.py`: a feature table [N, D] with D equal to the number of draws is named as well. This is a note only.
