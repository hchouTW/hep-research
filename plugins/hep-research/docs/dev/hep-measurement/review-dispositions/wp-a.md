# WP-A: review findings

Reviewer: a fresh-context agent that did not write the package, on commit `848cad94e`. 0 critical, 4 major, 12 minor. Each was checked against the code and the sources before the fix.

| Finding | Rank | Disposition |
| --- | --- | --- |
| M1 `convert` refuses a valid output with several variations and no scan | major | fixed: `trend-available` is no precondition; the refusal quotes the reason of the source tool |
| M2 a threshold loosened by the user passes without a word | major | fixed: refused; tested with real overrides |
| M3 "by the resolution" for an evaluation of a systematic | major | fixed: by the calibration uncertainty, with the link to the preferred method |
| M4 sigma_0 and the errors of `bounds` not defined | major | fixed in the reference, the help and the refusal message |
| m1 broken variants not caught | minor | fixed: all relations, two bins, `correlate`, second entries, severity |
| m2 `multiple_testing.py` takes p-values, not their number | minor | fixed |
| m3 record of a null test | minor | fixed |
| m4 trigger-path parts share events | minor | fixed |
| m5 `--mode unbinned` needs equal exposure and response | minor | fixed |
| m6 garbled sentence | minor | fixed |
| m7 decision in sigma, tool gives p-values | minor | fixed |
| m8 "measurements" for two searches | minor | fixed |
| m9 warning about a condition that does not apply | minor | fixed |
| m10 singular joint covariance converted | minor | fixed: refused |
| m11 tracebacks and non-finite output on extreme input | minor | fixed |
| m12 rule fires on a test marked `unknown` | minor | fixed: left to the validator |

## Re-review of the fixes (commit `7c0f32dbb`)

All 16 findings resolved; no critical or major finding, 6 new minor ones.

| Finding | Disposition |
| --- | --- |
| n1 threshold direction and the inner sum of the decomposition not tested | fixed: a real `replicas-converged` override, matrices of three measurements |
| n2 a check known by its bounds has no p-value | fixed: the p-value of `z_min` enters the family |
| n3 "efficiency ratio is better" too broad | fixed: for the efficiency of the cut |
| n4 non-finite covariance near the overflow limit | fixed: refused |
| n5 help silent on `mc_correction` `fixed` | fixed |
| n6 wording and line lengths | fixed, except the message "has no assumption_ledger" for an entry without a text name |
