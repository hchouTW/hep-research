# WP-B: review findings

Reviewer: a fresh-context agent that did not write the package, on commit `e5c5bb7f4`. 0 critical, 3 major, 7 minor.

| Finding | Rank | Disposition |
| --- | --- | --- |
| B-1 bins without a factor at the end of the control region hide an extrapolation | major | fixed: the control region must begin and end with a bin that has a factor, otherwise the input is rejected; tested at both ends |
| B-2 the goodness of fit ignores systematics and leaves no trace in the ledger | major | fixed: p-value of the residuals with their full covariance; condition `sf-fit-describes-factors` (warn); the page says what the validation cannot see. It is no failure condition: the registered criterion is the validation, and the 0.01 is a convention of the tool |
| B-3 tests miss real mistakes; no record of the broken variants | major | fixed: exact error of the validation with counts, bins where every event passes, a failed family outside the envelope, exact covariance of the check sample; variants in the log |
| B-4 shift vectors hold only after the unfolding | minor | fixed: condition and the general recipe. Part B has the same omission; it is not changed |
| B-5 study example misdescribed | minor | fixed: where the bend starts |
| B-6 `covscheme.model_invalid` promises more than it checks | minor | fixed: described as what it checks; a blank parameter counts as missing. Parameter values stay with `build_covariance.py` |
| B-7 antiparticles in general | minor | fixed: antiprotons and antinuclei |
| B-8 bin positions for log families | minor | fixed: said in the script and on the page |
| B-9 "background estimate" for a correction factor | minor | fixed |
| B-10 wording; pointer in a page of hep-detector | minor | wording fixed; the pointer is a follow-up |

## Re-review of the fixes (commit `1ef72432c`)

All 10 findings resolved; no critical or major finding, 3 new minor ones.

| Finding | Disposition |
| --- | --- |
| R-1 a validation with few events passes and shows nothing | fixed: the page says to compare its `sigma` with the deviation that matters |
| R-2 `statistic` and `p_value` do not belong together with systematics | fixed: the statistic is the one that gave the p-value |
| R-3 three variants of the goodness of fit not caught | fixed: values against an independent formula, zero degrees of freedom |
