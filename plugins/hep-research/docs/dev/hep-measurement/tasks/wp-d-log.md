# WP-D execution log

Card: `tasks/wp-d.md`, registered with SHA-256 `8504f4d8393dab5a974942d3a39a0be085f156e963bb4d78035be7936a3fac46` before any run it judges.
Study script at registration: `studies/wp-d/coverage_study.py`, SHA-256 `cf64a85b3779dfd732a843253fe99d024a642fbadd8d3cdc3362c2f51b9107ef`.
Branch point: `c10dfd087`; snapshot `<work root>/wp-d/snapshots/base.json`.

- **Pilot.** One run before the card with seed 991, 60 toys and 20,000 bias toys (23.6 s on 4 processes). It used the design grid. It set the toy count from the run time and no band.
- **Registered run.** Commit `19b329af3`, clean tree, login node, 4 processes, 936 s, exit code 0; Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1. Result `studies/wp-d/coverage_result.json`, SHA-256 `b6ef2169e52d1966602e5bfdb4bf5c9b2bad77c33a6591aaf82678df75d7d2b9`; it holds the hashes of the card, the script and `efficiency.py`. The run was made once.
- **Deviation from the task file.** Section A4 lists this study as a Slurm job. The coordinator assigned it to the login node.

## Study result

Harness check: met at all 18 unit-weight points. Bias: all 10 judged points within the band, and the 2 recorded points too.

| Coverage results | `weighted` | `weighted-bootstrap` |
| --- | --- | --- |
| Part A, unit weights: below the band / all | 4 / 18 | 4 / 18 |
| Part A, spread 0.5 | 2 / 18 | 6 / 18 |
| Part A, spread 1 | 5 / 18 | 8 / 18 |
| Part A, spread 2 | 11 / 18 | 10 / 18 |
| Part B, weight and efficiency depend on x | 0 / 6 | 0 / 6 |
| Lowest coverage | 0.364 (unit weights, 0.01, 100 events); 0.427 (spread 2, 0.01, 300 events) | 0.304 (spread 2, 0.99, 100 events) |

- The band is **not met** at 22 of 78 points for `weighted` and 28 of 78 for `weighted-bootstrap`. No band was changed.
- With unit weights the misses of `weighted` (0.01 and 0.99, 100 and 300 events) are the discreteness of the unmodified Wilson interval; the exact sums give 0.370 and 0.618.
- With spread weights the misses are at few events of the rarer outcome. Where that expected number divided by (1 + s^2) is at least 10 (27 of 54 points), the lowest coverages are 0.653 and 0.651. This reading was made after the run; it is not a registered criterion.
- The route at n_eff below 10 diverted at most 1.7% of the toys at any point, so it does not detect the loss.
- A Wilson interval at Kish's count (no band) covers 0.755 to 0.758 for the example of the paper, where the variance of Eq. 27 is 0.72 of that of Eq. 22.

## Tests

Each test of `test_weight_references.py` failed on a broken variant (11 variants, none committed): a wrong bias number, a wrong study number, a wrong effective count, a wrong ratio and a wrong combination rule in the references; a wrong sign of the bias, a wrong numerator, a sample density without the other sample, a wrong spectral index and a missing prescale in the test code; and the Kish variance in `weighted_summary`.

## Checks before the review, at `fbfb5def3`

Exit code 0 each: `check_layering.py`, `check_naming.py`, `check_wiring.py --since a26d31d9d`, `reference_inventory.py --check`, `check_packaging.py`, `check_routing_static.py`, `skill_scripts.py --check`, `lint_task.py`, and the modules `test_method_references`, `test_reference_links`, `test_one_owner_per_topic_x2`, `test_doc_consistency`, `test_weight_references`, `test_efficiency`, `test_skill_scripts`, `test_reference_overlap_error`. Snapshot: identical, 160 files (`wp-d/snapshots/head.json`). Quick load unchanged at 25,472 bytes. Open: the full suites (C1, C2) and the independent review (C13).

## Fix round after the review

- **Review.** 0 critical, 3 major, 4 minor; all confirmed and fixed in one round (`review-dispositions/wp-d.md`). The card, the study script and the result file are unchanged, and the study was not run again.
- **Diagnostic at Kish's count, both halves.** Part A, spread above 0: 0 of 54 points below 0.6527, range 0.657 to 0.900, against 18 for `weighted` and 24 for `weighted-bootstrap`. Unit weights: identical to `weighted`, 4 of 18 below. Part B, where weight and efficiency depend on x: 0.755 to 0.758 (model `paper`) and 0.694 to 0.708 (model `spectrum`), above the nominal level because its variance ignores the correlation. No criterion was registered for it, so it supports no recommendation.
- **Tests.** The printed formulas are now read from the page and evaluated. 18 broken variants of the two pages, among them all nine listed by the reviewer, fail; none is committed. The conditions of TEfficiency and the words "never both" and "divide" are pinned as text.
- **Regenerated.** `tools/skill_scripts.json`, in the first round and again here, because the references that name scripts gained lines; `docs/reference-inventory.*`.
- **Full run, `257c5ccb4` (jobs 8937170 to 8937172, 5.43 core-hours).** 16,444 tests, 0 failed; 31 static checks pass, 2 host checks skipped. Snapshot identical (160 files).
- **Merge.** `ceaa27371`. Its tree differs from the tested one only in a test and a log of WP-B that were added on the integration branch meanwhile (`1f2d4fb04`); that test was run on its own, and the next full run covers it.
