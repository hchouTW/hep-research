# Disposition of review round 3 (reviewed head c674a00d4)

| Finding | Disposition |
| --- | --- |
| R3-1 major, no minimum of effective rows for a sample of single rows beside groups | fixed in 321f553d7: 8 effective units for every sample of every test and every period |
| R3-2 minor, which rate the page gives; correlation row for 8 runs | fixed in 8687bb2a4 |
| Sweep over paths and conditions | `conditions.md` |

**Found by the sweep, not by the review.** On c674a00d4 a value in 1% of the rows gave 55 and 38 false alarms in 100 for 8 runs of 10 rows beside 5,000 rows or
20 runs of 100 rows: the small sample often holds none of these values and then shows no spread. A rejection now needs the test for independent rows too.
Reachable critical values are the larger of the two tests.

**Card and order.** The card and `toy_study.py` were frozen before the first run of the study (`studies/frozen.sha256`). The unit tests and a trial of 100 toys
per rare-value case ran on the new code while it was written; no limit changed. `decided.py` was added after the study; it is reported only.

**What the tests show.** The two new oracle tests fail by assertion on c674a00d4. Either defence alone stops the false alarms with dominating rows: without the
minimum the row-level condition still does. So the minimum itself is guarded by `test_every_sample_needs_eight_effective_units`, not by the false-alarm test.

**What the study does not show.** With one row of 60% nothing is decided, and with one run of 20% to 30% the distances never run: there the limit is met without
information. The cases that test the rule are the widths 1 to 3 and one row of 20%. `true` among decided comparisons: 8 runs, offset 2, 2 features 20 of 272,
10 features 18 of 135 (`decided.json`). This is above 5% by construction and stated on the page.

**Behaviour change without groups.** Weighted input below 8 effective rows gave conservative p-values before (`base-weighted-rows.txt`: at most 0.8% at 1.25%
nominal), and gives none now. That is a loss of output, not the repair of an error, so the advisory keeps its scope of grouped data; the changelog names it.

**Open.** A rare condition shared by whole runs, beside a sample without runs, cannot be detected from the numbers. The page says so.

Cost of the round: 5.4 core-hours.
