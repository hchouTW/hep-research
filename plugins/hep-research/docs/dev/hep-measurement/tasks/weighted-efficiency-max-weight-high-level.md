# `weighted --max-weight` above the level 0.95: method and study plan

Status: written and committed on 2026-12-28 before the method is implemented and before any coverage of it was computed by the
author of this plan. Until the study is judged, a level above 0.95 stays refused. Earlier study (levels 0.6827 and 0.95):
`weighted-efficiency-max-weight.md`.

## Problem and method

Above 0.95 the present interval covers less than its level (0.9954 at 0.9973 for 3000 events, 0.9888 at 0.99 for 10,000). With many light
events the weight sum is nearly a constant plus W times a Poisson number. The gamma with mean y + W and variance v + W^2, which
pulls an end outwards, is then nearly Gaussian and has a shorter upper tail than the Poisson number.

For levels above 0.95 the outward side is computed twice, and the wider limit is taken:

1. as now, the gamma with mean y + W and variance v + W^2;
2. the shifted gamma y - v/W + W Gamma(v/W^2 + 1). It has the same mean and variance and a longer tail. The shift is never
   negative, because no weight exceeds W. If all weights are W, the shift is 0 and both are the same (Clopper-Pearson).

The inward side keeps its gamma. At levels up to 0.95 nothing changes, bit for bit. The method is ours; no source or proof is known.
At a level just above 0.95 the interval may be wider by a step; it stays nested, because the wider limit is taken.

## What is already known (exploration of the first review, script a9.py; not evidence)

n events: light ones of weight 1 pass with 0.5; a class of weight W, on average m events, always fails. Two-sided, present / wider limit:

- 10,000 events, W 250: m 4.2 at 0.99; m 4.6 at 0.9973; m 4.0 at 0.95 and at 0.6827;
- 10,000 events, W 1000: m 4.75 at 0.9973.

The review reports for the wider limit "at least the level at the five points, equal at 0.6827, up to 14% wider". These numbers were used
to choose the method. No coverage of one end alone is known, and none with more than 10,000 events. Known for the present method: the
failures at 0.99 and 0.9973, one end alone up to about 0.05 at 0.95, two-sided 0.949 to 0.946 at 0.95 with 1e7 to 1e10 events.

## Points

Judged levels: 0.97, 0.99, 0.9973. Control levels: 0.6827, 0.95.

| Set | Points | How |
|---|---|---|
| A | the 26 models of the first study with one or two weights, at 30, 150, 700, 3000 events (104 points) | exact sum |
| B | the 11 other models of the first study (three weights, power law, uniform, x^-2), same events (44 points) | toys, 200,000 each |
| C | the 7 enumerations of the first study (9, 12, 25 events), 60 sets of class probabilities each (420 sets) | all outcomes |
| D | 1e4, 1e5, 1e6, 1e7, 1e8 events; W = n^0.4, n^0.5, n^0.6, n^0.7; mean number of rare heavy events 0.5, 1, 2, 3, 3.7, 4.2, 4.7, 5.3, 6.6, 8, 10, 15 | exact sum |

Set D has nine populations: light events pass with 0.1, 0.5, 0.9, 0.99 and the rare heavy ones always fail (four), or pass with 0.5
(four); and 0.8 of the events have weight W and pass, the others weight 1 and fail, and rare ones of weight W fail (one). That is 2160
points. Seeds: 20261229 for the toys of set B and the class probabilities of set C.

Exact sum: the numbers of rare events are enumerated (outcomes of total probability below 1e-10 are left out and counted as misses). For each,
the number of passing events of the two large classes is binomial, and both ends rise with it, so the number at which an end crosses the
true efficiency is found by bisection and the probability of a miss is a binomial tail. Whether an end is beyond the truth is decided by
the tail probability of the tool's own function at the truth. The rise is checked at random numbers.

## Criteria

miss = 1 - level. "Below" and "above" are the misses of one end alone; their nominal value is miss/2. Exact sums have no Monte Carlo error.
For toys an allowance of 3 standard errors, sqrt(x (1 - x)/200,000) at the limit x, is added: 0.00035 at 0.9973 and 0.00067 at 0.99.

| Criterion | Must hold, for each judged level |
|---|---|
| H1 | two-sided miss at most 1.02 (1 - level) at every point of sets A, B, C, D (toys: plus the allowance) |
| H2 | miss of each end alone at most 1.02 (1 - level)/2 at the same points (toys: plus the allowance) |
| H3 | control levels: every interval evaluated is equal, bit for bit, to that of the present method |
| H4 | numerics: probabilities sum to 1 within 1e-8; at each crossing the limit from the solver lies on the side the tail probability says; no fall of an end is seen in the rise check |
| H5 | negative control: the present method fails H1 at 20 or more points of set D at 0.99 and at 0.9973 |

The factor 1.02 allows a relative excess of 2% of the miss probability (0.0002 at 0.99); points between 1.00 and 1.02 are counted and reported.
Also reported, not judged: median and largest width relative to the present method per number of events; coverage of the control levels; the
control level 0.95 with the wider limit, for a separate decision.

## Consequences, fixed now

- H3, H4 or H5 fails: the study is not valid. Nothing is opened. A repair of the harness needs a new commit and a full new run.
- H1 holds at 0.97, 0.99 and 0.9973: levels up to 0.9973 are opened; higher ones stay refused. H1 fails at a level: that level and all above it stay
  refused, and the highest judged level below it at which H1 holds, with all lower ones, becomes the limit. H1 fails at 0.97: 0.95 stays the limit.
- H2 fails where H1 holds: the level is opened for the two-sided interval only, and the texts keep "do not quote one end alone" with the largest
  miss found. H2 holds: the texts may say so for the opened levels above 0.95, and only for them.
- Points, factor and seeds are not changed after the first run. The wider limit at 0.95 or below is not part of this change.

## Cost

One tail probability takes a few tenths of a millisecond (to be measured before submission). Limit 50 core-hours, at most 2 h per job. Exploration after this
commit uses points outside the sets A to D and is reported as such.
