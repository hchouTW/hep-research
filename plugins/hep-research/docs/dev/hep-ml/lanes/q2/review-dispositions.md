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
| Row S2, `biased` after a map from calibrated input | Not met, condition disputed; for the re-review (S2b, S2c beside it) |
