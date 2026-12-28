# Weighted efficiencies with a declared largest weight: change and study plan

Status: frozen on 2026-12-28 with the commit that adds this file, the changed tool and the study script, before the first toy of
the registered seed. Not yet approved, and not run. Earlier study: `weighted-efficiency-coverage.md`.

## Cause

| Case | What happens | Can a sample-based interval repair it? |
|---|---|---|
| the sample has no event of a rare class with large weights | the estimate and the interval ignore the class. With class probability 0.01 and 100 events this happens in 0.99^100 = 37% of the samples, so the coverage is at most about 0.63 at any level: 0.632 and 0.637 were measured at 0.95 | no; the information is not in the sample |
| the sample has one or two such events | the effective count treats them like many equal events; the interval is somewhat too narrow (0.55 measured at 0.6827, against the limit of 0.63) | yes, a method defect |

A stricter limit on Kish's count does not help: a sample without the rare class can look perfect (all weights equal). For
the point "5% of failing x100", 100 events, the limits 10, 20 and 40 warn in 63%, 83% and 100% of the toys; 40 also warns
in every toy at three of the five points with 1000 events, where the default covers.

## Candidates (exploration, seeds 990101 and 990102; not evidence)

Coverage at 0.6827 / 0.95 for 100 events; in brackets the mean width at 0.6827.

| Candidate | failing x30 (10%) | failing x100 (5%) | Comment |
|---|---|---|---|
| present default | 0.55 / 0.63 (0.28) | 0.62 / 0.63 (0.40) | |
| gamma limits, largest weight of the sample | 0.61 / 0.64 (0.31) | 0.63 / 0.63 (0.41) | no cure; 1.2 times as wide (median) at the 78 WP-D points |
| gamma limits, declared largest weight | 0.97 / 1.00 (0.42) | 1.00 / 1.00 (0.62) | chosen |
| the same, declared 3 times too large | 1.00 / 1.00 (0.63) | 1.00 / 1.00 (0.80) | safe, wide |
| one gamma limit per declared weight class, combined | 0.98 / 1.00 (0.41) | 1.00 / 1.00 (0.61) | the same quality, but needs all classes declared |

Exact sums over all outcomes of 10, 20 and 40 events of two weights (ratios 2, 5, 10, 30, 100; 704 sets of class
probabilities; two levels): the chosen interval was never below the level (lowest 0.770 and 0.970), the default fell to
0.001 and 0.10.

## Change

1. `weighted --max-weight W` selects the method `gamma-max-weight`. W is the largest weight that any event of the population
   can have. A declared W below a weight in the sample, a weight that is not positive, or another `--method` is rejected.
2. The passing and the failing weight sums get the gamma limits of Fay and Feuer (Stat. Med. 16 (1997) 791, Eq. 11): mean y
   and variance v for the lower limit, y + W and v + W^2 for the upper one. Each end of the efficiency combines the lower
   gamma of one sum with the upper gamma of the other, as melded intervals do (Fay and Hunsberger, arXiv:1904.05416, section
   7). With all weights equal to W this is Clopper-Pearson. Coverage is a conjecture in both sources, not a theorem. The
   use for one weighted efficiency is ours.
3. The default without `--max-weight` keeps its numbers, because W cannot be guessed from the sample. It now warns in every
   run (`largest-weight-declared`) and names the tested region.

## Study

`studies/weighted-efficiency/max_weight_study.py`, seed 20261228, levels 0.6827 and 0.95.

- 148 toy points: 37 models at 30, 150, 700 and 3000 events, 20,000 toys each. 3 models have unit weights and 5 are those of
  the tables above; the other 29 were not used for the choice: 18 with a rare class (probability 0.002 to 0.03, weights 20
  to 250 times the others), 11 with a wide spread (three classes, power law up to 300, uniform, x^-2 correlated with the
  pass probability).
- 7 exact points: all outcomes of 12 and 25 events of two weights (ratio 3, 20, 200) and of 9 events of three weights (1, 6,
  80), each for 60 seeded sets of class probabilities, half of them sparse.
- Every toy is judged with the default, with the true W, with 3 W and with W/2. For W/2 the tool refuses samples that hold a
  larger weight; the coverage of the rest is reported and not judged.
- Floor: level - 0.01. The standard error of a toy coverage is at most 0.0035. No further allowance is made.

| Criterion | Must hold at both levels |
|---|---|
| M1 | true W: not below the floor at any of the 148 toy points |
| M2 | 3 W: the same |
| M3 | exact points, true W: not below the floor for any of the 420 sets; the probabilities sum to 1 within 1e-9 |
| M4 | price: the median ratio of the mean widths, true W to default, over the non-unit models at 700 and 3000 events is at most 1.5 |
| M5 | harness: with unit weights the coverage equals the exact Clopper-Pearson coverage within 4 standard errors |
| M6 | negative control: the default is more than 0.05 below the level at 3 or more of the 72 rare-class points, else the grid does not test the problem |

A failed criterion is recorded as failed; limits and points are not changed afterwards. If M1 or M3 fails, the option must
not be described as covering, and its text is changed before a release. If only M4 fails, the option stays and the price is
reported. A new design needs a new seed and a new approval.

## Cost

A timing pilot (20 toys per point, seed 78, coverages not looked at) took 26 s, which projects to 2.0 core-hours; the
longest point needs about 90 s. Limit: 6 core-hours. 31 array tasks of 5 points each, at most 10 min each expected, time
limit 1 h, one core, 2 GB. The job script and the submit command are in the records of this change.
