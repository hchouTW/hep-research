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

# Round 2: groups in both samples, clearly more of them in one (written before the code and the counted runs)

## Fault
Review 1 (critical): with groups in both samples the condition above is not applied. 2,500 events of 2 rows beside 40 runs, a flag of 2% shared by whole groups: `shift` for equal laws in 146 of 300, 26 of 300 in
0.93.0. It starts well below that ratio: 28 of 150 for 100 beside 20 groups at 5%. The advice in the `inconclusive` result ("a group column for the other sample") leads into it.

## Rule
**Statistic.** The same likelihood ratio, with a free law of the group fractions for each sample: L(p) = max_b sum m_g log(1 + b (y_g - p)) + max_c sum n_h log(1 + c (p - z_h)), 0 <= b <= 1/p,
0 <= c <= 1/(1 - p), minimised over the common p. The slope in p is c sum n - b sum m, and L is convex, so bisection finds the minimum. Same cuts, same Bonferroni factor, same places (distances, chi2, periods, test half of
the classifier), needed in addition to the present tests; when only it does not reject, `inconclusive` with reason too-few-groups. With single rows as groups of one the second sum is the binomial term, so the rule of round 1 is the limit of this one.
**Weights.** m_g is the weight share of the group times the effective number of groups 1 / sum share^2, and per cut not more than the variance of the weighted fraction allows. Events of a simulation carry weights that depend on
their content, so counting each group once would compare the wrong means. The rule of round 1 (one side in groups) is not touched: there each group counts once.

**From which ratio on.** The present tests see the spread of the larger number M of groups. A value of the fraction h that whole groups share, shown there and missed by all G groups of the other sample, is h / sqrt(h (1 - h) / M) = sqrt(h M) standard
errors: a test of the level a rejects from h M = z^2 on, z the two-sided normal limit for a. All G groups miss it with the probability exp(-h G) = exp(-z^2 G / M). This is at most the level a of the test itself when
M / G <= z^2 / ln(1 / a): 1.36, 1.42, 1.49, 1.57 for a = 0.025, 0.0125, 0.005, 0.001. **The condition applies from 1.5 on.** So a missed value alone keeps each test at about its own level below the limit, and not only the sum over all tests at 5%, which two features would allow up to 2.1
and which several flags would exceed. The largest rate over h, from the rejection limits of the script for the flag alone (exploration, exact binomial sums): 20, 40, 100 groups: ratio 1.5: 0.9% to 1.6% at a = 1.25%; 2: 2.0% to 2.7%; 3: 5.2% to 7.0%; at a = 0.5%
0.4% to 0.6%, 0.8% to 1.2%. The limit 3 of the review would leave rates above the level.
M and G are effective numbers (1 / sum share^2), of the whole samples, or of a period and the reference for a period; the classifier uses those of the whole samples, so both tests decide alike.

**Price, known from the exploration** (30 toys, 40 runs of 50, seeds 5551): shift of 0.3 with offsets of 0.3 between runs: 40 beside 40: 28 to 17 (not applied there), 60: 29 to 17, 80: 27 to 20, 120: 30 to 26; shift of 0.5, or 0.3 without offsets: 30 to 29 or 30.
So there is a step at 1.5 for weak shifts. It is not hidden: the text names the condition, both numbers of groups, their ratio and the limit.
**The text for groups in one sample** now asks for the smallest independent unit as group. A user who follows it gets the rule of this round. Merged groups (files) would not: see below.

**Not covered.** Similar numbers of groups of different kinds: a flag in 2% of the rows of every simulation file beside a flag of 2% of the runs. The numbers of groups do not show it, and the output for similar numbers is not to change. The rate is measured; the remedy is to give the
smallest independent unit (events, not files), for which the condition applies.

## Conditions
`studies/both_sided_study.py`, base seed 20261701, pilot + 100000 (not counted). Two features, alpha 0.05; "present" is 6ddf54874 (the same as 9f94bc441 for two grouped samples).

| Row | Cases | Toys | Pass |
| --- | --- | --- | --- |
| Shared value, size | few side 10, 20, 40, 100 groups; ratio 1.4, 1.6, 3, 12, 60; flag in 1/G or 3/G (1% to 30%), and 0.5% of 100; some with the few side as reference; 40 and 40 | 240 each | `shift` at most 22 (5% + 3 standard deviations) |
| Other shapes, size | ratio 3 and 62.5 beside 40 groups: rare value of a continuous feature, spike, rare category, two and five flags, BDT, unequal groups, flag in 80% of the rows, weights, offsets 0.3 and 1, tight heavy-tailed groups; ratio 1.4 with two and five flags; event weights that depend on the content | 240 each | the same |
| Power | shift 0.5 with offsets 0.3, flag 1% to 4%, loss of 30%, correlation 0.5 for 2,500 events beside 40 runs; the shift and the correlation also for 60 and 120 beside 40; loss of 10% for 5,000 events beside 100 runs; few side as reference; weighted events | 100 each | `shift` at least 90 |
| Power, reported | shift 0.3 with offsets 0.3 at the ratios 1.4, 1.5, 2, 3, 62.5; 20 runs; flag 4% to 1% (undecidable, 0.97^40) | 100 each | no limit |
| Outside the assumptions, reported | groups with the flag 3, 5, 10 times larger, one and two samples in groups; files beside runs | 240 each | no limit |
| Unchanged | the cases of `same_output.py` against 6ddf54874 | 8 per case | identical without the condition (for groups in one sample but for the advice text); otherwise only `shift` to `inconclusive` |

Cost: about 18,000 toys of 0.6 s = 3 h, comparison 0.5 h, broken variants 0.5 h; together at most 5 core-hours.

## Results of round 2 (code of ae01a807d and adb390a9a, the same script but for a help text; `results.json`)
| Row | Result |
| --- | --- |
| Size from a ratio of 1.6 to 62.5 | met in 61 of 61 cases: `shift` in 0 to 3 of 240, 12 of 14,640; present 2 to 197 |
| Size at a ratio of 1 to 1.4, output unchanged | met in 7 of 7 cases: 3 to 12 of 240 (most with five flags), 49 of 1,680 |
| Power | met in 12 of 12 cases: 97 to 100 of 100 |
| Power, reported | shift 0.3 with offsets 0.3 beside 56, 64, 80, 120, 2,500 groups: 97, 58, 68, 80, 91 of 100; present 97, 95, 98, 98, 100. 20 runs, shift 0.5: 98. Flag 4% to 1%: 0, all inconclusive |
| Unchanged | met: 2,221 of 2,221 outputs identical (552 without groups, 800 with one grouped sample but for the advice, 869 with similar numbers); the 35 with a ratio from 1.5 on keep their verdict |
| First cases again, same toys as in round 1 | 2,500 events beside 40 runs: 2% 146 to 2, 5% 49 to 0; 100 beside 40: 12 to 0; 40 beside 40: 7, unchanged; of 300 each |
| Groups with the flag 3, 5, 10 times larger | 5% of the rows: 0 of 240 each. 5% of the groups (added after the run): 15, 17, 16 of 120 beside single rows, 20, 8, 28 beside 2,500 groups |
| **Files beside groups that share the flag, similar numbers** | **116 of 240 (40 beside 40) and 31 (100 beside 100)**; 0.93.0: 16 and 23 |

The step at 1.5 is a loss of power for weak shifts, as the exploration said. The last row is a fault that stays: the numbers of groups do not show it, and the output for similar numbers was not to change. A signal that is there: two
different names of the group columns say that the groups are of different kinds (`same_group_kind=False`). Applying the condition then would repair the case for users who name them, at the price of the power above.

No mark in the output for groups whose size depends on the content: in the cases that go wrong the few groups hold no such group, so nothing in them shows it.

Broken variants: 42 of 42 caught (40 in run 0847; the other two by `test_error_of_the_larger_sample_counts`, written for them, each checked by hand).
The full modules of the callers on task/hep-ml f5ee7c992 with this script (run 0846): test_correct_inputs, test_check_training_inputs 49, test_generative_report 52, all pass.
