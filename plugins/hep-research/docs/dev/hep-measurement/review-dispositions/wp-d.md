# WP-D: review findings

Reviewer: a fresh-context agent that did not write the package, on commit `7fa229382`. 0 critical, 3 major, 4 minor. Each was checked against the pages, the tool and the result file before the fix; all were confirmed.

| Finding | Rank | Disposition |
| --- | --- | --- |
| F1 a weight set by the outcome is called right only as an inverse recording probability; the pair SF and (1 - SF eps)/(1 - eps) is right too | major | fixed: both cases named, link to the b-tagging section of hep-detector, the denominator rule limited to a factor on passing events only; the failing weight 1.4 is tested |
| F2 "no cross section or luminosity enters" and the flux formula are wrong for forced interactions, test beams and prescaled collider data | major | fixed: the formula is limited to particles crossing a generation surface with the angular law of the flux; the interaction probability, the beam normalization and the luminosity are stated |
| F3 the diagnostic at Kish's count has no point below 0.6527 among the 54 with spread weights, and the log shows only its over-coverage | major | fixed: both halves in the log; reported in the reference as a diagnostic without a registered criterion, with its condition; no method is recommended |
| F4 unit weights miss the band too, without reference values on the page | minor | fixed: a table with unit-weight rows; few rare events alone cause misses |
| F5 the tests do not check the page as printed | minor | fixed: the printed formulas are evaluated, the table, the range and the 2% come from the result file; numerical test of the flux normalization; every listed variant now fails |
| F6 Kish's count and the default level of the tag-and-probe script | minor | fixed |
| F7 regeneration of `tools/skill_scripts.json` not in the log | minor | fixed |

## Re-review of the fixes (commit `a3fa99f2a`)

All 7 findings resolved; one new minor finding.

| Finding | Disposition |
| --- | --- |
| N1 test-beam formula: place of counting and normalization of t not stated | fixed: both stated on the page and pinned in the test |
