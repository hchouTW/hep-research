# Groups in one sample only: rule, conditions and study (addendum to the card of lane N1, unit FIX-2)

## Fault
Only one sample has a group column, and whole groups share a value. When no group of the sample has the value, the spread between the groups is
zero there, and the limit from independent rows takes over: 2,000 rows without a value of 2% are significant, 40 groups without it are not. The
report says `shift` for equal laws in 50 of 120 comparisons (2% of 40 groups), 24 (5% of 40) and 40 (1% of 100) at 5% nominal. The classifier has the
same fault in its test half.

## What is valid, and why
**One sample in groups, the other in single rows.** Take an event A, "the feature is at or below a cut". Group g of G holds the fraction y_g of its rows in
A, between 0 and 1. For equal laws the mean of y_g is the probability p of A, which the single rows measure. The law of y_g is unknown: groups may
agree (independent rows) or be 0 or 1 (a value shared by whole groups). The groups taken show the spread between groups only if none with rare content was missed, and the
single rows cannot show it. So a valid test has to allow every law on [0, 1] with the mean p, also laws with probability on fractions that no group shows.

**Rule.** The likelihood ratio for the mean of a bounded variable, over all laws on [0, 1], does that:
L(p) = max over 0 <= b <= 1/p of sum_g log(1 + b (y_g - p)), plus the binomial term n KL(q, p) of the n single rows with the fraction q in A, minimised over the common p.
- If no group has a value of the fraction h and the single rows are many, exp(-L) is (1 - h)^G, the probability that G groups miss it. The number of rows does not enter.
- If all groups agree, L grows with the square of the difference over the spread seen, as for Student's t, so real shifts of single rows are found.
- exp(-L) is a Chernoff bound: exact for a value that no group shows, an upper limit for fractions 0 or 1, and for a normal mean about a factor sqrt(4 pi L) above the one-sided
  p-value. For other laws, and with p taken from single rows, this is an approximation; the study tests it.
- Cuts: for at most 20 distinct values all of them; otherwise the deciles of both samples together (each with half of the weight) and both sides of
  every value that holds more than 1% of a sample. p-value = min(1, comparisons x exp(-largest L)) (Bonferroni; two directions for a feature, one for the score of the classifier).
- A rejection needs this test **in addition** to the present ones. So `shift` can only become rarer, and no error rate can grow.
- If the present tests reject and this one does not, the test counts as not run: `shift_detected: null` unless the other test rejects, reason `too-few-groups`, and
  the text says which share of unseen groups would explain the difference. Never `shift`, never `no-shift`.
- If the present tests do not reject, the verdict stays as it is.

No constant was fitted. The level is that of the test; 20 values, deciles and 1% are choices of resolution, fixed here before any counted run. Exploration before this card: 20 toys
each of 15 cases with other seeds (first entry 777), used to see that the code runs and that shifts are still found; nothing was changed after it.

**Assumptions.** Groups are independent, and their content does not depend on their size (each group counts once). If groups with the value are larger, the
bound is too optimistic; reported below.

**Both samples in groups.** Each sample shows the spread of its own groups. A value that one sample misses is seen, if at all, in few groups of the other one, whose spread is then as large
as the difference. This holds for similar numbers of groups. It fails when one sample has very many small groups (events of two rows) beside few runs: that is one-sided in
all but name. The output for two grouped samples is not changed in this unit; the rate is measured and reported.
A group column in which every row is its own group counts as no groups.

**No groups in either sample.** Rows are taken as independent. Nothing in the input says otherwise, so only a warning text is possible.

## Where the rule sits
`split_test` (I5) applies it to the scores of its test half, so `generative_report.py` and `correct_inputs.py` get it with the call they have. The keys and the
list of reasons of I5 stay: `status: not-run`, `reason: too-few-groups`, the text in `reason_detail`. `p` is the larger one of the two p-values also when nothing is rejected, because
a caller may compare it with another level (Holm).

## Conditions, fixed before the counted runs
Study `studies/one_sided_study.py`, base seed 20261301 (pilot: base + 100000, 1/20 of the toys, not counted), 2 features, alpha 0.05. Each case also gives the verdict of the
present version (9f94bc441) and of release 0.93.0 on the same toys.

| Row | Cases | Toys | Pass |
| --- | --- | --- | --- |
| Shared value, size | flag in 0.5% to 30% of 20 to 200 groups; target or reference in groups; 28 cases | 400 each | `shift` at most 33 (5% + 3 binomial standard deviations) |
| Other shapes, size | rare value of a continuous feature, spike in its middle, rare category among 31, two and five flags, unequal groups (log-normal 0.5 and 1), flag in 80% of the rows of its groups, 300 single rows, weights, BDT; each for 5% of 40 and 2% of 100 groups; offsets 0.3 and 1, heavy-tailed tight groups | 400 each | the same |
| Diagnosed cases | the reviewer's toys, seeds [91, i] | 120 each | at most 13 (5% + 3 standard deviations) |
| Power | 1% to 4% in single rows (either side), loss of 30% (40 groups) and of 10% (100 groups), shift of 0.3 (40 runs of 50, either side), shift of 0.5 with offsets 0.3 (20 runs of 100), correlation 0.5 (40 of 50) and 0.8 with offsets 0.3 (20 of 100) | 200 each | `shift` at least 180 |
| Power, reported | loss of 5% with 40, 100, 200 groups; smaller shifts and correlations; unequal runs; 8 runs; 5 features; a flag shared by 1% against 20% of the groups; BDT | 200 each | no limit |
| Outside the assumptions, reported | groups with the flag twice as large; both samples in groups (40 and 40, 100 and 40, 2,500 events of 2 rows and 40) | 300 each | no limit |
| Unchanged | all cases of `toy_study.py` and `tied_study.py`, 8 toys each, against 9f94bc441 | - | without one-sided groups: output identical, byte by byte. With them: the verdict changes only from `shift` to `inconclusive` |

A row that fails is reported as failed.

**After the pilot, before the counted runs.** The row "1% to 4% in single rows, reference in groups" was written with the change in the wrong sample: the 40 groups have 1%, the
single rows 4%. It was inconclusive in 10 of 10 pilot toys, and has to be: 3% of the groups that hold only the value would explain the difference, and 40 groups miss them with the
probability 0.97^40 = 0.30, so a valid test cannot decide. The row and its limit stay and will count as not met; the intended case (groups 4%, single rows 1%) is added with the
same limit. Nothing else was changed after the pilot.

The formula for L is derived, not quoted: `test_ratio_equals_the_direct_maximum` maximises the likelihood over laws on a fine grid of [0, 1] and has to
give the same number.

## Results (code of b9c889c09, runs at 3b954bcc0; `results.json`)
| Row | Result |
| --- | --- |
| Shared value, size; other shapes, size | met in 53 of 53 cases: `shift` in 0 to 3 of 400; the present version 11 to 336 |
| Diagnosed cases | met: 0, 0, 0 of 120; present 50, 24, 40; release 0.93.0 11, 44, 2 |
| Power | met in 9 of 10 rows, 199 or 200 of 200. **Not met**: "flag 1% to 4% of single rows, reference 40 groups", 1 of 200, as explained above |
| Unchanged | met: 1,456 of 1,456 outputs identical; 800 one-sided ones, 91 changed, all from `shift` to `inconclusive` |
| Outside the assumptions | groups with the flag twice as large: 0 and 0 of 300. Both in groups: 40 and 40: 7, 100 and 40: 12, **2,500 events of 2 rows and 40 runs: 146 and 49 of 300** |

**Open: two grouped samples with very different numbers of groups.** The output there was not to change in this unit. The same likelihood ratio could cover it, with a term sum log(1 + b (y - p)) for
each sample instead of the binomial one. It would need its own study of the power for two samples in runs, because every rejection there would have to pass it.

Broken variants of the new lines: 23 of 23 caught (`studies/broken_variants.py`).
