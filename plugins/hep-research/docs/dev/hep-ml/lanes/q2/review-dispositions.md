Dispositions of the reviews of lane Q2. Limits: `card.md`, revision 2.

| Finding | Disposition |
| --- | --- |
| Q2-1 critical, false `biased` for rare, well separated signals | Fixed: every sum is judged on the terms that carry it, with the terms that the other class says are missing; 25 needed (card, steps 11 and 12), else not judged. Rows S1 to S3 |
| Q2-2 major, `compatible` without power | Fixed: at least two bins, all judged, a factor of 2 found in each; the output names the largest error that could be missed. Rows S3 and S4 |
| Q2-3 major, OverflowError in an old call | Fixed: no unguarded exponential, sums scaled. Comparison with the parent extended by separated, saturated and rounded scores (row S7) |
| Q2-4 major, `improved` although a class got worse | Fixed: tested per class, one worse class decides, also beside the ECE; `worse_in` and a warning name it |
| Q2-5 major, pair ratios of a density ratio | Fixed: every pair tested on the events of its two classes |
| Q2-6 major, outcome rule changed after the toys | Fixed: two floors replaced by a paired test; rule and power in card, help, page and CHANGELOG; run on seeds not used before, after the rules were frozen in a commit |
| Q2-7 minor, correlated events | Fixed: `--group-col`; repeated ids reported and taken as groups; `log_odds.assumption` |
| Q2-8 minor, tied scores | Fixed: edges halfway between scores that differ by more than 1e-9 |
| Q2-9 minor, fixed class totals | Fixed: in the help and on the page, with the measured size |
| Row S2, `biased` after a map from calibrated input | Not met. Round 2: condition judged wrong by the reviewer (Section 3.8, step 4), the code is right; the row stays unedited |

## Round 2

| Finding | Disposition |
| --- | --- |
| Q2-R2-1 major, a map that the fit sample does not determine is called usable | Fixed: terms of offset and slope counted on the fit sample, warning below 25 in the output and on stderr (card, step 20); "written, not shown to be right" in help, docstring and page; the trap gets worse beyond separation 4. Rows F1 to F3 |
| Q2-R2-2 minor, biased after the map and not before | Fixed: the run says to keep the uncorrected scores (step 21) |
| Q2-R2-3 minor, advice names a mode that does not exist | Fixed: known fractions with `--prior-ratio-change` and `--method temperature`, which always fits a temperature on top. The sentence "do not fit an offset there" was removed in round 3 |
| Q2-R2-4 minor, margin presented as derived | Fixed: called empirical in card, code, help text and page, with cases 37 and 79 |

**Correction of the counts in finding Q2-R2-1.** The scripts of the review passed labels 0 and 1 as whole numbers to the private function `_offset`, which needed booleans, so that `w[y]` and `~y` took wrong events. On the reviewer's own samples (Platt, 10,000 events per class, 40 toys), median count of the offset:

| Prior, separation | Whole numbers (review) | Booleans (right) | Odds error of the map, median and 90% |
| --- | --- | --- | --- |
| 1e-3, 2 | 1,080 | 10.9 | 1.07, 1.15 |
| 1e-3, 3 | 45 | 5.8 | 1.23, 1.45 |
| 1e-3, 5 | 0.003 | 1.1 | 4.1, 46 |
| 1e-5, 5 | 0.026 | 0.025 | 690, 2e5 |
| 1e-2, 3 | 126 | 52 | 1.12, 1.27 |
| 0.5, 3 | 20,000 | 2,110 | 1.06, 1.15 |
| 0.5, 1.2 | 20,000 | 10,300 | 1.02, 1.04 |

The finding stands. The warning therefore also comes at separation 3 with prior 1e-3, inside the trap that row S2 found; the limit of 25 is unchanged (orchestrator). The functions now accept labels as numbers, with a test.

## Round 3 (texts and tests only; the method is accepted)

| Finding | Disposition |
| --- | --- |
| Q2-R3-1 major, "uncorrected scores" are the wrong ones after a prior change | Fixed: with `--prior-ratio-change` or `--class-prior-change` every message, help and page say "keep the scores with the known prior change applied, without the fitted map", and how: `hep_metrics.undo_prior_shift` or ln r on a logit; for classes, each `score_<class>` times its ratio, divided by the sum. A test applies it by hand and gets the table `before`. A sentence is added when the sample does not decide on these scores either; when they are biased after a given change, the advice is to check that change or enrich the background |
| Q2-R3-2 minor, "do not fit an offset there" rests on a wrong number | Fixed: replaced by the fact that an offset alone is less wrong than a Platt map there, but not determined either; no recommendation. The numbers given are those of `studies/fit_sample_terms.py` (100 toys: 1.09 against 1.14 at separation 3 and prior 1e-3, 1.4 against 3.9 at 5); the reviewer's 60 toys gave 1.09 against 1.15 and 1.46 against 5.7 |
| Q2-R3-3 minor, error at large separation in the balanced case not told | Fixed: one sentence in help, docstring and page |
