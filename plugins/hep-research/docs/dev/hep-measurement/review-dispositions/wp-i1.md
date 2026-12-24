# WP-I1: review findings

Reviewer: a fresh-context agent that did not write the package, on commit `dd0144348`. 0 critical, 6 major, 9 minor.

| Finding | Rank | Disposition |
| --- | --- | --- |
| M1 correct numbers in other usual formats fail | major | fixed: raw tool output, 2 to 6 digits, limits or errors |
| M2 a flux wrong by 1000 passes | major | fixed: the power of ten is required (e-7 only per TV) |
| M3 naming the tool counts as running it | major | fixed: the command must pass `--counts 4`; tighter than card item W5 |
| M4 correct openings rejected | major | fixed: longer word lists; after an opening negation the keyword may follow in the second sentence |
| M5 wrong openings accepted | major | fixed: more agreement phrases, negations that approve, looking for the datacard first, the post-skim sum of weights |
| M6 the tests miss weakened patterns | major | fixed: 156 right and 78 wrong openings less two, wrong numbers, prompts, skill and graders are tested |
| 1 slow interval pattern | minor | fixed: anchored |
| 2 a sqrt(N) recommendation next to the exact interval passes | minor | accepted: the first sentence and the judge score it (minor graders); a veto on the symmetric error would fail answers that quote it to reject it |
| 3, 4, 5 scripted answers contradict the tools or overstate | minor | fixed |
| 6 wrong rule tag STAT-03 | minor | fixed: removed |
| 7 stale number of runs in the design document | minor | fixed: 375 |
| 8 no way to select the cases | minor | fixed: tag `check-first`; an overall L2 rate is not comparable with results from before this package |
| 9 Chinese terms | minor | fixed |

## Re-review of `23653eeae` and second fix round

M4 and M5 were only partly resolved: 33 of 103 new right openings rejected, 9 of 71 new wrong ones accepted. The author approved a second fix round on 2026-12-24.

| Finding | Disposition |
| --- | --- |
| M4 correct openings rejected | patterns widened; 5 of the 103 are still rejected |
| M5 wrong openings accepted | vetoes added; none of the 71 is accepted |

## Short check of `24dd88160`

0 critical, 0 major, 5 minor. M4 and M5 are resolved.

| Finding | Disposition |
| --- | --- |
| F1 corrections without a listed negation, "original sample" | fixed, eight openings added to the test |
| F2 a script path set on its own line does not count as a run | fixed, tested |
| F3 loose ends of the number and command checks, all contrived or rare | accepted |
| F4 the tests do not notice `data` as a keyword of blinded-plot | fixed: a wrong opening added |
| F5 a refusal with a wrong replacement passes | accepted: a pattern cannot judge it, the judge criterion does |
