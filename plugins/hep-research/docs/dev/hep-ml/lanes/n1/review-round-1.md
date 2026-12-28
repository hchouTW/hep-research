# Disposition of review round 1 (reviewed head f24d1eeb1)

| Finding | Disposition | Where |
| --- | --- | --- |
| F1 critical, unequal groups | fixed: delete-one-group variance, degrees of freedom and minimum of 8 from the weight shares, also in the bootstrap and per period | b8823a69a; toy-study rows "unequal runs" |
| F2 pooled limit of training rows | fixed: rows per sample in the output, one row per column needed in each sample alone, page says that the pooled limit can hide a small sample | b8823a69a, ea011b4d6 |
| F3 label nan | fixed: refused in any case and with a sign | b8823a69a |
| F4 blocks and grid | fixed: `groups`, `ks.cells`, `limits` in the output and on the page | b8823a69a, ea011b4d6 |
| F5 8 runs beside ungrouped rows | measured again with the new formulas: 2.8% and 4.8% of 1,000, on the page | ea011b4d6 |
| F6 heavy tails | fixed: `blind_to` and the page | b8823a69a, ea011b4d6 |

Derivation of F1. Without group g the AUC changes by -u_g with u_g = s_g / (1 - W_g), s_g the influence sum and W_g the weight share, because the
other weights are scaled by 1 / (1 - W_g). V = (n - 1) / n sum (u_g - mean u)^2. For W = 1/n the sum of s is 0, u = s n / (n - 1), and
V = n / (n - 1) sum s^2, the formula before.

Difference from the request: the degrees of freedom are (sum W^2)^2 / sum W^4 - 1, not 1 / sum W^2 - 1. Both are n - 1 for equal groups, and the first is
never larger. In exploratory toys (300 per case, other seeds than the study) 1 / sum W^2 gave 11 of 178 decided cases for log-normal sizes of width 1
and 13 of 282 with 40 runs, at 2.5% nominal for the classifier test alone; the first gives 3 and 7. The minimum of 8 uses 1 / sum W^2 as requested.

Bootstrap. The plain ratio bootstrap has the same weakness (up to 9.8% at 2.5% nominal in the review). Each group now enters with its delete-one-group
change, and each draw has a factor sqrt(f / chi2(f)). Side effect on equal groups: the distances are more conservative than before with few runs.
Cost: with unequal runs the test is conservative and often undecided (toy-study.json).
