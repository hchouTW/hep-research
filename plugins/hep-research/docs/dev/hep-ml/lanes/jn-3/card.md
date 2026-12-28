# Join the network chain on real files: input check, trainer, calibration, inference, templates (join JN-3)

## Background
The lanes D1, D2, O1 and Q2 were built with fixtures of each other. Particle columns in Parquet and ROOT files were never read by the reader of O1 inside the trainer, `inference.py` never applied a multiclass map to a trained network, and nothing tells a user that templates of a network contain its training events.

## Objective
The chain `check_training_inputs.py`, `train_classifier.py`, `calibration.py`, `inference.py`, `score_systematics.py` runs on real files of every format as a user runs it, its numbers agree with a calculation written apart from the tools, and every item of the list of this join is done with a test or not done with a reason.

## Scope

### In Scope
- New tests: `tests/skills/hep_ml/test_join_network_chain.py` with its entries in the torch job of `.github/workflows/tests.yml` and in `tools/optional_modules.json`.
- Repairs, each in the file of its lane and on record with `allow`: `assets/inference.py` (D2), `assets/train_classifier.py`, `assets/training_loop.py`, `assets/training_data.py` (D1), `scripts/check_training_inputs.py`, only the function `matches` (O1), `assets/calibration.py`, only texts (Q2), `scripts/score_systematics.py` (E), their test modules, the sections "Systematic variations as templates" and the one on calibration, `lanes/d1/review-1-answers.md` (one statement).

### Out of Scope
- `train_bdt.py`, `assets/bdt_*.py`, `apply_bdt.py`, the split and manifest tools, `search_hyperparameters.py`, `correct_inputs.py`; the use of `split_test` beyond one run on the tables of this join (JN-6); the GPU check A19 of D1 (no GPU: not run).

## Repository Context
- `interfaces.md`: I1, I3, I7, I8. A new optional key of the sidecar (I3), `training_events`, is allowed as an optional field; its text goes to the owner of `interfaces.md`.

## Technical Approach
1. One toy with runs, signed weights, a default value of -999, integer ids above 2^53 and lists of particles, stored as CSV (flat columns), `.npz`, Parquet and ROOT.
2. Oracles in the test: forward passes in NumPy of the MLP, the PFN and ParT-lite from the stored weights and the raw events; formulas of the maps; loops over events for the templates; AUC by counting pairs.
3. Repairs, each with a test that fails on the base by assertion.

## Deliverables
- The tests and repairs; `studies/broken_variants.py`; `state.yaml`, `changelog.md`, `follow-ups.md`, `not-run.md` only if something could not run.

## Acceptance Criteria
All tolerances are fixed here, before the first run.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| C1 | One table as `.npz`, Parquet and ROOT with particle columns, and as CSV without them: ids, labels, weights, features and particles as the trainer reads them; the check tool reads the same table | exact; ids above 2^53 keep the last digit | by hand |
| C2 | Scores of the scored sample, MLP, PFN and ParT-lite, event features with a declared default value, lists longer than the cut and empty lists | own forward pass, atol 1e-5; the formats among each other, atol 1e-6 | NumPy |
| C3 | Calibration of two classes (Platt with a prior change, temperature) and of three (temperature, vector): map applied by `inference.py` | own formula on the raw score, atol 1e-9 | closed form |
| C4 | Templates of the calibrated score: nominal, moved energy scale up and down, weight variation | loop over own scores, 1e-9 relative, with edges further than 1e-5 from every score | exhaustive |
| C5 | WP-O "Recovery": the check names feature, value and fraction of the 5% default; declared as found, the test AUC from the scores of `inference.py` | fraction exact; within 0.01 of the sample filled with the training mean; without the declaration more than 0.03 lower | by hand, task file |
| C6 | WP-Q "Multiclass": labels of a trained four-class network drawn with a known temperature, map fitted by `calibration.py` | temperature within 0.06; calibrated scores of `inference.py` as C3 | injection |
| C7 | WP-D "Compatibility": pipeline tests of the parent, unmodified; default MLP, 5 seeds, mean test AUC against the parent | pass, file identical to the parent; difference below the standard deviation over seeds | parent |
| T1 | Training events in templates: `inference.py` counts the rows of the training and the validation part with the manifest given or, without one, with the recorded manifest if its hash still fits; count in summary and sidecar | exact counts | by hand |
| T2 | `inference.py --scored-sample` or `--output` with training events | warning with the numbers; none for the test part, for an independent sample with ids of its own, and for validation events (counted only) | behavioral |
| T3 | `score_systematics.py`: a file with training or validation events whose events enter templates | one warning with numbers; none for clean files and for cross-trained models; a single-model file that was not checked gives a warning that says so | behavioral |
| T4 | Overtrained network, reviewer's case r1-m1 of JN-2 | warning for the training part, none for the test part | behavioral |
| M1 | `inference.py` passes on the warnings of a map: outcome biased, worse or inconclusive, map not determined by its fit sample, scores to keep with a prior change, same sample for fit and evaluation; two and more classes; external scores | each text of the file once, with the name of the file; outcome and verdict in the summary | behavioral |
| M2 | A map without warnings and an old file without these keys | no warning | behavioral |
| D1 | DisCo: batches without the penalty | count equal to a count over the batches in the test; share in `run_summary.json`, printed, warning above 10% [Proposal]; complete batches with enough background: 0 and no warning | exhaustive |
| D2 | A refused run leaves `config.json` and checkpoints of the earlier run; a started training removes old checkpoints; `--resume` from the same folder keeps the file it reads until it is written anew | bytes equal; files absent; resumed run equal to the uninterrupted one | behavioral |
| S1 | One rule for sentinels, `training_data.is_sentinel`, used by the check tool and `inference.py`; a sentinel beyond the range of float32 does not match infinity | exact | by hand |
| L1 | Label warning with shared ids names the two samples with the number per pair, and how many events left and entered | exact counts | by hand |
| L2 | Texts: a sample without any row in the varied files (help and page); option names of a prior change; `--disco-lambda` | text | review |
| L3 | Tests of JN-2 with runs that have domain models | pass; the full model checked events in every scored sample | behavioral |
| M3 | Bias left after the map, from real files of `calibration.py`, two and three classes: `inference.py` warns when the log-odds after the map are significantly biased (verdict of that file) and the size matters: a significant offset above a factor of 1.25, a significant bin above a factor of 2, or an ECE above twice its floor [Proposal]; the text names class and size | biased maps (evaluation sample with 3 times the signal, 20,000 events): all warned; 1.5 times: at least 90% | injection |
| M4 | False warnings of M3 and of every other text on a calibration (two texts do not count, because they do not say that the map is wrong: the fixed remark on class fractions that `calibration.py` gives for every temperature, and "does not decide", whose rate is reported apart), for good maps: true odds inside the family of the map, 100 maps for each of 20,000 events, 4,000 events, and 20,000 events with a tenth of signal; Platt, temperature, isotonic (two classes), temperature, vector (three) | at most 5% of the 300 maps of each kind; the rate per sample size is reported | toys |
| T5 | Record of training events: also the numbers in the test part and in no part; "checked" without a single listed id gives a warning that names an independent sample as the good reason; none for declared data | exact counts; train + val + test + unlisted = rows | by hand |
| S2 | `is_sentinel` by the rule of `bdt_inputs.sentinel_forms` (F2): the declared number, its float32 form only within 2^-24 relative, the short decimal form of a float32 number with a fraction | common table of cases, exact; the function of F2 gives the same | by hand |
| R1 | CSV tables that were read before (6 cases of D2) | run, not skipped | behavioral |

- Broken variants for every changed line; each must be caught by a named test.
- Gates G1 to G9 and ACC.
- Core-hours: 15 (G1 1.5, G2 5, G3 1.5, study 1, repeats the rest).
- Budget after review round 1: 32 core-hours in all, a hard limit. Rows M3, M4, T5 and S2 were added then, before their first run.
- Fix rounds: at most three; after that stop and report.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_join_network_chain` and the test modules of the changed files; the broken variants; G1 to G3 as Slurm jobs; the part `compatibility` of `lanes/d1/studies/trainer_study.py` against the parent.

## Open Questions
- None that blocks.

## References
- Task file: WP-D, WP-O, WP-Q, "Joins", Sections 3.5 to 3.7 and 4.2; cards of D1, D2, O1, Q2, E and JN-2.
