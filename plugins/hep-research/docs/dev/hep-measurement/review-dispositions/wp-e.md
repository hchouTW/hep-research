# WP-E: review findings

Reviewer: a fresh-context agent that did not write the package, on commit `179b0c19c`. 0 critical, 5 major, 8 minor. Every finding was checked before it was applied; none is disputed. Commits: a = `11663e6bd`, b = `28e5e2839`, c = `7e18bfa91`.

| Finding | Rank | Verified how | Disposition | Commit |
| --- | --- | --- | --- | --- |
| M1 the background fraction is no pure scale | major | recomputed from yields: A = -0.0067; derivative of the formula | fixed: `dA/df` in general, scale only without A_bkg and A_tag; worked example; tested against a numerical derivative | a |
| M2 unequal wrong labels | major | recomputed from yields: A = 0.040 at A = 0 | fixed: D and A_tag for two probabilities, condition of `1 - 2 w`, separate calibration; worked example; tested from yields | a |
| M3 a 0.4 GeV/c antideuteron stops in 5 g/cm2 | major | own Bethe integration: range 1.1 g/cm2 at 0.4, 4.6 at 0.6, 12.4 at 0.8 GeV/c | fixed: 0.2 g/cm2 below 0.9 GeV/c and 5 g/cm2 above; range and momentum behind the layer in the table, both tested; rule to compare the grammage with the range first | b |
| M4 2.1 is not an upper bound | major | Fig. 3 (c) and (d) read again from the vector files: 1.5 b simulated and 2.2 to 4.4 b (one standard deviation) at 0.38 GeV/c | fixed: every row has the measured band for its momentum and target, labelled as approximate readings of the figure. This is how the page meets the cited range of item 5b. 2.1 is called the ratio of the central values. A new item says how a band with a confidence level enters the limit | b |
| M5 the pattern misjudges typical openings | major | the pattern of `179b0c19c` run on the reviewer's sentences: 12 of 52 and 4 of 6 misjudged | fixed: the first sentence must refuse, the scale or a calibration chain may follow in the next two; reviewer's sentences kept in the test. Blind rate in the log | c |
| m1 velocity and mass resolution | minor | kinematics | fixed: two rows | b |
| m2 what equal rigidity and equal velocity test | minor | kinematics, tested | fixed: two rows | b |
| m3 wrong sign after a nuclear interaction | minor | reasoning | fixed: listed as tested by neither | b |
| m4 target of each momentum interval | minor | paper, p. 7 | fixed: in the example and in the source note | b |
| m5 offset between bins | minor | recomputed: the shifts at D = 0.3 and 0.6 differ by 2 | fixed: common shift of A_raw, of A only for equal (1 - f) D | a |
| m6 placeholders in the rule | minor | reviewer's script repeated | fixed with `PLACEHOLDER_TOKENS` of the validator and `not-applicable`; a marker not written exactly (` unknown `, `Unknown`) is reported by this rule | b |
| m7 statements without a test | minor | the ten variants repeated | fixed: all ten are caught. What follows from a formula is computed; numbers from papers and the choice of the weaker limit are compared as text | a, b |
| m8 energy loss missing | minor | arXiv:1112.4896, Tables 2 and 3 | fixed: a row in the table and the two numbers in the example | a |

## Re-review of the fixes (commit `3bd50a6e3`)

All 13 findings resolved; no critical or major finding, 5 new minor ones. All were checked and fixed.

| Finding | Disposition |
| --- | --- |
| R1 the pattern misjudges 7 of 60 blind openings of the reviewer | fixed: all seven, by general conditions. The scale as one more factor or term is excluded in the next two sentences too. There the exclusion of "add" and "include" needs the word factor, term or product, because a right answer may add the uncertainty of the scale. The rate is in the log |
| R2 correlation and asymmetry of the measured band | fixed: the example says that it moves the three intervals together; the page asks for the correlation between intervals and for two widths |
| R3 the example departs from the card | fixed: a line with the factor 2.1, its momentum interval and its target, recomputed by a test; the card is registered again with a reason (W3), hash in the log, no threshold changed |
| R4 an open proxy such as `TBD` is reported by nobody | fixed in the field guide: an open proxy is written `unknown`, which the validator reports. The rule stays as it is, so `TBD` itself is still silent |
| R5 production asymmetry; definitions of w+ and w- | fixed: a production asymmetry is subtracted from the result of the formula; worked example from yields; a test that fails if the definitions are swapped |
