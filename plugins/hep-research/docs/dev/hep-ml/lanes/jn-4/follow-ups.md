# Notes and follow-ups of join JN-4

**What the join found**

- `search_hyperparameters.py` refused `negative_weights: resample`, the policy that B2 added. Repaired; no other gap between the lanes.
- "Domain weights/batches of B2": B2 has no domain weights. It provides `resample`, `resample_scale`, `resample_missing`, `fold_manifest` and
  `fold_group_columns`. The search is tested with the first two. It makes its folds itself and gives them to the trainer by an integer key,
  so `fold_manifest` has no place in `trainer_options`.
- Searches over models of particle sets, and trainer options that need more columns (a protected variable), are not possible: the training
  tables hold the scalar features only. Follow-up, not built.

**C1 is not met in one of four cells: 0.9193, limit 0.93** (network classifier, 1,500 toys). The others: 0.958 (BDT classifier), 0.934 (BDT
regression), 0.946 (network regression). C2 and C3 are met. Number and condition stay as they are. The reviewer judged the condition
wrong (`c1_decision` in `<work root>/lanes/jn-4/review-1/review.json`), and the coordinator confirmed it: the interval is the one that fix N3 prescribes; 93%
in every cell stood in this card only, and nothing supported it for a skewed law with 5 seeds.

- Cause, first part: the AUC of the hardly trained reference (4 epochs at a rate of 0.001) is skewed from training to training, 0.54 to 0.86, skewness of
  the difference 1.2 to 1.4. Student's interval of the trainings alone covers 94.4, 93.5 and 93.4% over all 658,008 choices of 5 of the 40
  trainings (`studies/replica_shape.py`, made after the result). 13,500 further toys gave 0.927 +- 0.002.
- Second part (found by the reviewer): the Welch-Satterthwaite degrees of freedom. A draw without the low tail has a small seed variance; the test
  sample then has more weight and the degrees of freedom rise (median 4.7 in covered toys, 7.0 in misses). With 4 degrees of freedom the
  reviewer's toys cover 93.3 instead of 90.8%.
- My rates are too high for a user: 5 of 40 trainings without replacement scatter less, by 1 - 5/40 in the variance, and more so for 10 and 20. With independent seeds
  the reviewer has 91.5 to 92.3% for these three tables (model), 90.5% for a table of the reviewer's own, about 94% with 20 seeds.
- It is not only understatement. Reviewer's toys, equal mean AUC, stable baseline, skewed variant: false "better" in 8.4% of 3,000 (5 seeds) and
  7.5% of 1,200 (10 seeds) instead of 2.5%. A reference trained further (rate 0.01, 12 epochs): 95.3 to 96.6% coverage.
- The help of `compare_model_runs.py`, the page on ablations and the confirm section say this now, with these numbers.
- Follow-up: fewer degrees of freedom for such cases. It covers too much elsewhere (99% for the trained network).

**Entry for the final report:** JN-4, row C1 not met: the 95% interval of the per-event comparison covers 91.9% for a network classifier against a hardly trained
reference with 5 seeds (limit of the card 93%; condition judged wrong in review 1). The code is unchanged, the limitation is documented.

**Items of the list for JN-4**

| Item | State |
| --- | --- |
| Batch chunks with B2, D1, O2 merged; regression with the trainer of D1 | done: `test_join_search_bdt.py`, `test_join_search_torch.py` |
| Texts for CHANGELOG, README, capability matrix | not done here: unit T9 writes them; texts in `lanes/g/elsewhere.md` and `changelog.md` here |
| Detectable effect of per-event scores follows `--level` | done, two tests; seed scores keep 5% at every level (released behaviour) |
| Review 4 of G, point 1: page and message | done, tests on the messages |
| Review 4 of G, point 2: docstring, card, page | done |
| Review 4 of G, point 2: optional code | done: no table of `cases.py` (20 toys a row) with one row per channel refused, before up to 20 of 20; copies refused as before |

- What stays of point 2: rows that follow from one discrete value of their group (29 of 200 tables in `more.py`, as before), and tables with one row for each
  channel of a run when a few rows repeat, or when the runs have a common offset. The last case is from review 1: up to 30 of 60 toys refused
  (5 against 5 runs, 2,000 channels, offsets of 1 to 10 counts), as many or more on the base.
- Way out, run with 10 and 12 such runs that `--confirm-data` refuses: both samples in one table with `nested: true`, or with a `split_manifest` of `train`,
  `test` and `groups` (`test_independent_runs_with_a_common_offset_have_a_way_to_a_confirmation`). A manifest without `groups`, or with an empty `val`, is refused.
- Price of the new code (review 1): at a noise of one count, one copied run of three with one row per channel passes (0 of 6 refused, base 6 of 6).

**First runs, setup of the tests changed, no tolerance changed**

- The confirmation of the BDT classifier was inconclusive with 120 groups: now 240 groups and a label that follows a product.
- The network: 4 replicas in place of 2, and searched widths of 8 and 24 in place of 1 and 24. A network with one hidden unit gave a constant score and an AUC of exactly 0.5
  in both searches, so the control of O1 (other events, other scores) could not see a difference. The searches that leave out the fold were identical.
- The check of the interface file was called without the metric for regression (fault of the test).
- Broken variants: seven survived at first. Six got tests (messages, policy names, repetition in one table only, rows written twice, ranks inside
  an outer fold); for "resample refused" the variant named the wrong test.
- First run of G1 (3b183e06d): failed in `reference_inventory`: inventory not written again, and the page was above 24 KB. The page is shorter now.

**`test_killed_and_resumed_gives_the_same_table` failed once (23 against 22 missing trials)**

- The search is right, the test counts wrongly. `write_whole` writes `trials/.part-<random>.json` and renames it. A kill between the two leaves
  this file, and `Path.glob("*.json")` also finds names that begin with a dot. The test then takes 5 records where 4 are complete.
- Shown without timing: with 4 records and one such file, the glob counts 5, the search reports the trials of 4 records as done, trains the 35 others of 39,
  and gives the table of the whole run.
- Repair: the test counts `trials/all-*.json`, in the loop and in `before`. Made here, because the gates had to be entered again for another reason.
- The product has no such place: `chunks/` of a campaign gets finished results only (a worker writes below `outputs/`), and the
  other searches for files name their beginning.

**A batch job has one thread, a local run what `OMP_NUM_THREADS` says**

- First G3 (59b270af0): `test_chunks_and_local_run_give_the_same_table` failed for both network classes and passed for both BDT classes. The job sets
  `OMP_NUM_THREADS=4`; the local search followed it, the workers did not get it (`env_passthrough`, `--export=NONE`) and used one thread. The
  models then differ (six trials, model hashes only, for the classifier). With one thread on both sides the table is identical on the
  same kind of node; with four threads the test fails there again. On the login node it passed with both.
- So B1 holds for equal numbers of threads. The help of the search says that a batch job does not inherit the setting; the tests set one thread.
- The record of a network trial holds the setting now; `run` and `collect` warn when it differs between trials (review 1). `confirm` does not check it.

**For others**

- `lanes/g/studies/broken_variants.py` replaces two texts that are gone ("effect seen at the level 0.95 only", "sensitivity not widened"); the
  variants for the new code are in `studies/broken_variants.py` here. `lanes/g/studies/copied_rows.py` checks the new message.
- Not repeated: the toys of lane G for nested searches and for the content check (reasons in the card).
- `test_join_search_torch.py` takes 5 minutes on the login node. All torch modules together took 26 minutes in one job and
  14 in the next; the limit of the CI job is 30 minutes. T9 should raise the limit or divide the job.
- Nothing is needed in `train_bdt.py` or in the PyTorch trainer: no entry for JN-6 or JN-7.
- The shared file system added zeros up to 29,360,128 bytes to about 360 files of the fresh worktree. Each was cut back only where the rest had the hash of
  the commit; none was committed.
