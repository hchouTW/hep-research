# Notes and follow-ups of unit FIX-3

## How a parked lane comes back

L is back since train 31, K since train 32. Commit 16d25efa7 took out the stubs, test modules, registrations, page sections and routes of H, K and L together.

1. On the branch of the lane (new for H and K; `task/hep-ml-l` for L): `git revert --no-commit 16d25efa7`. Ten files conflict (seven before train 27, which added
   `tests.yml`; FIX-4 added the CHANGELOG and the capability matrix):
   - `lanes/fix-3/studies/parked_traces.py`, `docs/reference-inventory.{json,md}`, the README of the skill, `ml-analysis-training-and-data.md` and
     `ml-analysis.md`: take the present text. The old side would bring back the whole search section, which is now a page of its own.
   - `.github/workflows/tests.yml`: take the present text and add the test module of the lane to the job or jobs of the table below.
   - `CHANGELOG.md`, `docs/capability-matrix.md`: take the present text and write the entry and the row of the lane by hand.
   - `tests/skills/hep_ml/test_interfaces.py`: **keep the class `ShippedFiles`**. The commit brought it in, so the revert would take it out. Since train 27 this place
     conflicts, before it was lost without a conflict. Check that `import re` is still there.
2. What merges without a conflict comes back for all three lanes. Take out what belongs to the two other lanes: script, test module, its names in
   `tools/optional_modules.json` and `tests/skills/test_cli_robustness.py`, page section and route, and always `stub_problems` of `interface_checks.py`. The table says what is whose.
3. By hand, because the present text was taken: counts in README and CHANGELOG, the route in `ml-analysis.md`, and for H and K the page section. Then run
   `tools/skill_scripts.py`, `tools/reference_inventory.py` and `tools/capability_map.py --write`.
4. `ShippedFiles` refuses the stub, so the built tool comes in with its registration. A search for the names of the two other tools must find nothing outside
   the records (`studies/parked_traces.py` also lists the lane that is back). Then `check_wiring`, `check_routing_static`, `test_interfaces`, `test_lane_p1`,
   `test_cli_robustness` and the tests of the lane.

Tried once for L in a scratch clone before train 27 (the list of conflicts above is newer: a trial merge on FIX-4, without the later steps), with the script, tests and page of c5dee5e57; 287 registered scripts, no
trace of H and K, the checks of step 4 pass (43 tests of the lane). With the stub in place `test_no_script_is_a_stub` failed, as it must.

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
| JN-6 review 2, `table_reader.py` | Done, both. Integers of 8 bits stay readable next to half precision, which holds them exactly |
| Help of `make_grouped_splits.py` and `inference.py`, docstring of `train_bdt.py` | Done. The name of the parked tool is gone from `assets/inference.py`, and with it both exceptions |
| Q2, empty id cells of a CSV file | Done in `calibration.py`: refused, like an empty cell of `--group-col` |
| I, r2-m1 | Done on the page and in the help |
| I, r2-m2 | Not done in `ACC.txt`: it is the evidence of another lane that the driver points to. The reason stands in the driver, in `lanes/i/state.yaml` and now in `lanes/i/follow-ups.md` |
| I, r2-m3 | Recorded in `lanes/i/follow-ups.md` |
| I, groups in one sample | Left out: needs FIX-2 |

## Open

- **Case `bump-hunt` (tag `package:WP-K`).** Stays; decided by the coordinator after review 1. `lanes/m1/follow-ups.md` lists what goes "if WP-K is left out", and the task file drops cases with a
  *dropped* package; K is *parked*. The case grades a decision, names no tool, and the page it rests on (weak supervision, "no false bump") is older than the task.
- `sbi_diagnostics.py`: a feature table [N, D] with D equal to the number of draws is named as well. This is a note only.
