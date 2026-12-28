# Results, notes and follow-ups of lane G

**Results before review 1** (commit c1e6fd13c; all limits of the card met; all numbers SYNTHETIC)

| Id | Result |
|---|---|
| N1 | nested performance 0.4955 +- 0.0051 over 60 null toys (expected 0.5) |
| N2 | best objective minus nested performance 0.0427 +- 0.0050 (8.5 errors); best objective minus 0.5: 0.0382 +- 0.0057 (6.8 errors) |
| N3 | 0 of 60 `better` or `worse`; all 60 `inconclusive`: 300 groups cannot show a gain of 0.01 in AUC |
| N3, interval not widened (no limit) | 8 of 60 intervals exclude zero, against 3 expected |
| E1 | 1 of 40 `better`, 0 `worse`, 39 `no-better-than-reference` |
| P1 | 20 of 20 `better` |
| Broken variants | 45 of 45 killed |
| Largest table (no limit) | 1,000,000 rows searched and as many unused, 10 features, 2 replicas, one core: plan 5 s, two trials 95 s, confirm 878 s; peak 2.3 GB |

**Notes**

- The widening for outer folds is conservative. In the reviewer's toys (600 to 1,500 groups) 19 of 1,400 intervals exclude zero without it (0.4% to 1.7%
  by case, 5% nominal), none with it. In the 60 null toys above (300 groups) 8 do without it, none with it. It costs sensitivity.
- Two of the 12,000 null trials failed. The one examined (toy 3) had a large `min_child_weight`, and `train_bdt.py` refuses a model without any split. It
  was recorded with this reason, and the seed reproduces it.
- The pilot ran on 2 toys of E1; the pilots of N and P1 were repeated outside Slurm, one toy each, because the disk of their node hung.
  Four own jobs on that node were cancelled.
- The first broken-variant run left two of 45 alive: "ties split into cuts" (the defect as written changed nothing) and "group in two splits
  accepted" (another check refused the test's input). The first defect was rewritten and gets a test with tied scores; the second gets a manifest without the group column.
- The first static and lane-test runs failed on generic names, calls without a time limit in the tests, and a path into `adapters/`. All were fixed in this lane's
  files. The path was only printed; it is now the text `<plugin root>/...`.
- The toy studies and the largest table ran on commit c1e6fd13c. The product files changed after it only in local names, the printed path and
  time limits in the tests.

**Results after review 1** (limits of the card and of its amendment)

| Id | Result |
|---|---|
| C1a | True gain equal to `smallest_effect`, 1,000 toys each, `no-better` at the level 0.9, 0.95, 0.99, 0.999: 46, 31, 6, 0 (limits 75, 44, 17, 7); with four times the events 0 at every level. The former rule with the right detectable effect: 110, 105, 104, 102 |
| C1b | Same toys, `better`: 79.1%, 77.9%, 79.5%, 82.1% (80% promised) |
| C1c | True gain zero, four times the events, `no-better`: 90.1%, 95.9%, 98.6%, 99.9% |
| C1d | True gain half of `smallest_effect`: no `no-better` whose interval contains `smallest_effect` |
| N1, N2 | Same numbers as before review 1 to the last digit: the wanted models did not change |
| N3 | 0 of 60 `better` or `worse`; 1 `no-better`, 59 `inconclusive` |
| E1, P1 | 1 of 40 `better`, 39 `no-better`; 20 of 20 `better` |
| K1 to K4 | met, in the test module |
| Broken variants | 62 of 62 killed. In the first run two survived ("scores of the other fold model", whose test had lost its target with the copies, and "chunk size forgotten"); both tests were sharpened |
| Large table (no limit) | 300,000 rows searched and as many unused, 10 features, 2 replicas, one core: plan 1 s, two trials 22 s, confirm 184 s, peak 1.1 GB. The 1,000,000 rows above were measured before `confirm` trained on copies as well; expect more memory now, not measured |

E1, P1 and C1 ran on commit 579bc3563; only three local names and two tests changed after it. The null toys, the variants and the large table ran on the head.

**Notes on review 1**

- `confirm` now trains the unneeded second BDT on copies of the searched events. This costs time, and `trial_timeout_s` is doubled for that call.
- The rule for copied rows of this round and the open point on deleted records were replaced after review 2.

**Results after review 2** (all numbers SYNTHETIC)

| Id | Result |
|---|---|
| K5, K6 | 126 rows (6 laws, 7 pairs of sizes; same law, other law, 3 rows for each event), 300 toys each: 3 of 37,800 independent tables refused, never more than 1 of 300 in a row (limit 3) |
| K7 | 81 rows, 100 toys each: 8,100 of 8,100 tables with copies refused (all rows, or a tenth of either table) |
| K8 to K10 | met, in the test module |
| Broken variants | 81. In the first run 79 were killed; "rounding to single precision not recognized" and "every copied row counted, not every value" survived. The tests were sharpened and kill both |
| Large table (no limit) | 300,000 rows searched and as many unused, 10 features, 2 replicas, one core: confirm 247 s, peak 1.1 GB. The node was slower: the trials, whose code did not change, took 26 s instead of 22 s. The content check itself takes 5 s here and 19 s for 1,000,000 rows |

The studies, the first run of the variants and the large table ran on commit 4ee9f73cf. After it only two tests and two sentences (time and memory in the help and on the page) changed;
the two surviving variants were run again on c2c515b9b.

**Not run again:** N1 to N3, E1, P1, C1a to C1d. No line of the search, training, replicas, comparison and `judge` changed. The integration branch
brought other `bdt_folds.py` and `bdt_weights.py`, so this was checked: four nested searches (AUC and Asimov, two weight treatments, 16 trials each) with the
code before and after give the same objectives, model hashes, difference, interval and performance to the last digit.

**Notes on review 2**

- The rule of this round for identical rows was changed after review 3.
- The key of a confirmation holds the hash of the file. The same events stored again in another file or order are therefore a new confirmation with a stricter
  level: counted too often, never too rarely.
- Someone who deletes both the record and the folder of a confirmation, or plans the same search in another folder, hides it. The page says both.

**Results after review 3** (commit ef8954041; all numbers SYNTHETIC)

| Id | Result |
|---|---|
| K5, K6 | 126 rows, 300 toys each: 3 of 37,800 independent tables refused, never more than 1 of 300 in a row (limit 3) |
| K7 | 81 rows, 100 toys each: 8,100 of 8,100 tables with copies refused |
| K12 | 110 rows (11 sets of runs, 5 laws, the same law in all runs or another one in each), 100 toys each: 0 of 11,000 refused |
| K11, K13 | met, in the test module |
| Broken variants, changed lines | 24 of 24 killed. Before that, "one neighbour only" survived as first written (it offered only the neighbour that the first comparison leaves out); it now offers the one of the old code |

**Notes on review 3**

- Fewer than ten copied events, fewer than about 100 of one run, and copies in tables whose rows repeat inside groups are reported, not refused. The limit 0.001 and
  the cut at 10 values of the same groups are [Proposal].
- The PyTorch part of G3 was not repeated on this head; it is left to the merge train.
- The large table was not run again: the content check takes 16 s for 1,000,000 against 1,000,000 rows, 19 s before.

**Found in `compare_model_runs.py`** (not a file of this lane; not changed)

`minimum_detectable_effect` is that of the level 0.95 (5% two-sided, 80% power) whatever `--level` says, in both modes: per-seed scores
(`minimum_detectable_effect()`, in 0.11.0 and still in 0.92.1) and per-event scores (`compare_events`, line 527, on the integration branch only, not released).
The line "Detectable effect" says "5% two-sided". The verdict sentence next to an interval of another level does not: "With this many seeds the smallest reliably
detectable effect is ...". Reproduction: `compare_model_runs.py --baseline 0.80 0.81 0.805 0.79 0.8 --variant 0.802 0.813 0.80 0.795 0.803 --level L` prints 0.006469 for
L = 0.95 and for L = 0.999. In toys whose true difference is the stated effect (10 paired seeds, 3,000 toys) the interval lies above
zero in 95% at L = 0.8, 81% at 0.95, 49% at 0.99 and 15% at 0.999. The interval and "Supported" / "Not supported" are right at every level. The level 0.999 is
printed as "100% interval".

**Follow-ups**

- JN-4: batch chunks for both trainers with the merged lanes B2, D1 and O2, and the regression task of the merged network trainer.
- Most of the time of `confirm` on large tables was not profiled; the bootstrap of `compare_model_runs.py` is the first place to look.
