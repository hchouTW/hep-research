# Results, notes and follow-ups of lane G

**Results** (all limits of the card met at the first full run; all numbers SYNTHETIC)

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

- The widening for outer folds is needed (8 of 60 without it) and conservative here (0 of 60 with it). A gain in a nested search is therefore
  found later than possible. The source of the formula is marked `unverified` on the page: it could not be looked up.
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

**Follow-ups**

- JN-4: batch chunks for both trainers with the merged lanes B2, D1 and O2, and the regression task of the merged network trainer.
- Most of the time of `confirm` on large tables was not profiled; the bootstrap of `compare_model_runs.py` is the first place to look.
