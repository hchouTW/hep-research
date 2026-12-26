# Coverage of the weighted efficiency intervals: change and study plan (frozen)

Status: frozen 2026-12-26. The user approved the new default and the study (limit 45 core-hours) on 2026-12-26. This
file, the changed tool and the study script are committed together before the first toy of the registered seed.

## Problem

The WP-D study found the coverage of `efficiency.py weighted` below 0.6527 (nominal 0.6827) in 22 of 78 points and that of
`weighted-bootstrap` in 28 of 78. The routing limit n_eff >= 10 does not detect these points, and it routes to the
bootstrap, which covers less there.

## Change

1. `weighted`: the default method becomes the Clopper-Pearson form at n = min(Kish count, variance-matched n_eff) and
   k = efficiency x n. `ess-wilson`, `ess-jeffreys` and `normal` stay available on request.
2. `weighted` goes to the bootstrap only for signed or zero weights, no longer for n_eff < 10.
3. Both operations warn when the Kish count of the rarer outcome (passing or failing events) is below 10 [Proposal].
4. `turn-on` and its output keys are not touched.

Price: the default interval is 1.04 to 2.8 times as wide as now (exploration), and it over-covers at many points.

## What the exploration showed (streams 990001 and 990002; not evidence, and not reused)

| Interval | Below 0.6527 |
|---|---|
| new default, first set of models | 0 of 104 points |
| new default, harder models | 6 of 192, all with rare, very large weights that a sample often lacks; the warning fires |
| present bootstrap, harder models | 72 of 192 |
| present bootstrap, points where at least 90% of the toys carry no warning | 1 of 68 (0.644 +- 0.011) |

## Study

- Points, each at 100, 300 and 1000 events: the 78 of WP-D (weights independent of the outcome, and two models where both
  depend on x); 18 with weight and outcome correlated (6 models); 21 with rare large weights (7 models); 27 with signed
  weights (negative fraction 0.05, 0.15, 0.3; efficiency 0.05, 0.5, 0.9). Together 144.
- 10,000 toys per point, 2,000 bootstrap replicates, levels 0.6827 and 0.95, seed 20261226. The tool is called as
  released, with its routing and warnings.
- Floor: level - 0.03. The binomial error of a rate is at most 0.005. A rate below the floor counts as below, without an
  allowance. A toy whose total weight is not positive has no interval (the tool refuses it) and counts as not covering.

| Criterion | Must hold at both levels |
|---|---|
| S1 | `weighted` is not below the floor at any of the 96 WP-D and correlated points |
| S2 | where `weighted` is below the floor at one of the 21 large-weight points, at least 50% of the toys carry the warning |
| S3 | `weighted-bootstrap` is not below the floor at any of the 144 points where at least 90% of the toys carry no warning |
| S4 | harness: unit weights give the exact binomial coverage within 4 standard errors |

If a criterion fails, the result is recorded as failed. Limits and points are not changed afterwards; a new design needs
a new seed and a new approval. The exploration was at 0.6827 only, so the 0.95 level is a real test. S3 is the
criterion most likely to fail.

## Cost

Measured: 9, 24 and 77 ms per bootstrap at 100, 300 and 1000 events. 144 points x 10,000 toys x 2 levels is about 30
core-hours. Limit: 45. The pilot (50 toys per point, seed 77) took 530 s, which projects to 29 core-hours; its coverages
were not looked at.
